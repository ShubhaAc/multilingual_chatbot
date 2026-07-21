import asyncio
import chromadb
from chromadb.utils import embedding_functions
from functools import lru_cache

from src.state import AgentState
from config import OPENAI_API_KEY


PERSIST_DIR = "vectorstore"
COLLECTION_NAME = "banking_faqs"

TOP_K = 5



LIST_FIELDS = ["days", "branch_list"]
STRUCTURED_FIELDS = ["branch", "days", "period_label", "open_time", "close_time", "branch_list", "notes"]


MIN_SIMILARITY_SCORE = 0.3


APPLY_MIN_SIMILARITY_TO_STRUCTURED = False

@lru_cache(maxsize=None)
def get_collection():
    """
    Get or create the ChromaDB collection for banking FAQs.
    Uses LRU caching to avoid repeated initialization.
    """
    client = chromadb.PersistentClient(path=PERSIST_DIR)
    embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
        api_key=OPENAI_API_KEY,
        model_name="text-embedding-3-small",
    )

    return client.get_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_fn,
    )


def _query_chroma_sync(search_query: str) -> dict:
    # General query across the whole collection.
    collection = get_collection()
    return collection.query(
        query_texts=[search_query],
        n_results=TOP_K,
    )


def _get_structured_sync() -> dict:

    collection = get_collection()
    return collection.get(
        where={"is_structured": "true"},
        include=["documents", "metadatas"],
    )


def _general_entries_from_query(results: dict) -> list[dict]:
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]
    ids = results.get("ids", [[]])[0]

    entries = []
    for doc_id, doc, meta, dist in zip(ids, documents, metadatas, distances):
        entry = {
            "id": doc_id,
            "content": doc,
            "source": meta.get("source", "unknown"),
            "score": 1 - dist,
            "is_structured": False,
        }
        if meta.get("branch"):
            facts = {}
            for field in STRUCTURED_FIELDS:
                val = meta.get(field, "")
                if not val:
                    continue
                facts[field] = val.split("|") if field in LIST_FIELDS else val
            entry["structured_facts"] = facts
        entries.append(entry)
    return entries


def _structured_entries_from_get(results: dict) -> list[dict]:

    documents = results.get("documents", [])
    metadatas = results.get("metadatas", [])
    ids = results.get("ids", [])

    entries = []
    for doc_id, doc, meta in zip(ids, documents, metadatas):
        entry = {
            "id": doc_id,
            "content": doc,
            "source": meta.get("source", "unknown"),
            "score": 1.0,
            "is_structured": True,
        }
        if meta.get("branch"):
            facts = {}
            for field in STRUCTURED_FIELDS:
                val = meta.get(field, "")
                if not val:
                    continue
                facts[field] = val.split("|") if field in LIST_FIELDS else val
            entry["structured_facts"] = facts
        entries.append(entry)
    return entries


async def retrieve_documents(state: AgentState) -> AgentState:

    search_query = state.get("english_search_query")

    try:
        structured_results = await asyncio.to_thread(_get_structured_sync)
        structured_entries = _structured_entries_from_get(structured_results)

        general_entries = []
        general_query_error = None
        if search_query:
            try:
                general_results = await asyncio.to_thread(_query_chroma_sync, search_query)
                general_entries = _general_entries_from_query(general_results)
            except Exception as e:
                # Don't let a general-query failure blank out structured
                # facts we already have in hand.
                general_query_error = str(e)
        else:
            general_query_error = "Empty English search query received."


        merged_by_id = {}
        for entry in structured_entries + general_entries:
            if entry["id"] not in merged_by_id:
                merged_by_id[entry["id"]] = entry

        retrieved = sorted(merged_by_id.values(), key=lambda e: e["score"], reverse=True)

        print("RETRIEVAL DEBUG:", [(d["source"], round(d["score"], 3), bool(d.get("structured_facts")), d["is_structured"]) for d in retrieved])


        retrieved = [
            doc for doc in retrieved
            if doc["score"] >= MIN_SIMILARITY_SCORE
            or (doc["is_structured"] and not APPLY_MIN_SIMILARITY_TO_STRUCTURED)
        ]

        # Drop internal bookkeeping fields before handing entries to generation.
        for doc in retrieved:
            doc.pop("id", None)
            doc.pop("is_structured", None)

        # Update the state with retrieved documents. 
        return {
            **state,
            "retrieved_documents": retrieved,
            "error": general_query_error,
        }


    except Exception as e:
        return {
            **state,
            "retrieved_documents": [],
            "error": f"retrieval_failed: {str(e)}",
        }