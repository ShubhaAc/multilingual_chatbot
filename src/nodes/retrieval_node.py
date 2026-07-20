import asyncio
import chromadb
from chromadb.utils import embedding_functions
from functools import lru_cache

from src.state import AgentState
from config import OPENAI_API_KEY


PERSIST_DIR = "vectorstore"
COLLECTION_NAME = "banking_faqs"

# General query against the whole collection (legacy Q&A + structured facts).
TOP_K = 5



LIST_FIELDS = ["days", "branch_list"]
STRUCTURED_FIELDS = ["branch", "days", "period_label", "open_time", "close_time", "branch_list", "notes"]


MIN_SIMILARITY_SCORE = 0.3

# Structured facts are pulled by an explicit metadata filter
# (is_structured="true"), not by relevance -- they're not being judged
# against the rest of the collection, so a low raw similarity score to
# the search query is not evidence of irrelevance the way it is for the
# general query. Applying the same MIN_SIMILARITY_SCORE cutoff to them
# risks silently dropping a structured row for the same reason the old
# STRUCTURED_TOP_K did: a row can be the correct answer while still being
# a mediocre embedding match for the exact query wording. Structured rows
# are exempted from the similarity floor; the generation prompt's scoping
# rules are what decide relevance for these, not distance.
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
    """
    Fetch every structured-fact row directly by metadata filter. Deliberately
    a plain get(), not a query() -- there is no relevance ranking to do here,
    we always want the complete table (currently 7 rows), and get() has no
    n_results/ANN mechanics that could fail. search_query is intentionally
    not used for this call.
    """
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
    """
    Parses a collection.get() response (flat lists, no nested batch dimension,
    no distances -- get() is an exact filter fetch, not a similarity query).
    Every row here is exempt from MIN_SIMILARITY_SCORE (see retrieve_documents),
    so the score value itself is never used to decide inclusion -- it exists
    only so these entries sort sensibly alongside the general-query results.
    """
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
    """
    Retrieves relevant documents from the ChromaDB collection.

    Two independent sources, on purpose:
    - General query: needs english_search_query (from the language node's
      translation step) since it's a similarity search.
    - Structured facts: a metadata-filtered get(), no search text involved
      at all -- it must run even if translation failed or returned empty,
      since it doesn't depend on it. Gating this behind the search_query
      check (as an earlier version of this function did) meant a translation
      hiccup on the Devanagari path silently produced an empty retrieval and
      a customer-facing "I don't have that information" answer, even though
      the structured facts needed to answer the question were sitting in the
      collection the whole time, unrelated to whatever went wrong upstream.
    """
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

        # Merge, deduping by id. If the same row shows up in both queries,
        # keep the structured-query copy -- it carries is_structured=True,
        # which exempts it from the similarity floor below. Order matters:
        # structured entries go first so they win the dedupe.
        merged_by_id = {}
        for entry in structured_entries + general_entries:
            if entry["id"] not in merged_by_id:
                merged_by_id[entry["id"]] = entry

        retrieved = sorted(merged_by_id.values(), key=lambda e: e["score"], reverse=True)

        print("RETRIEVAL DEBUG:", [(d["source"], round(d["score"], 3), bool(d.get("structured_facts")), d["is_structured"]) for d in retrieved])

        # Structured rows (fetched by exact metadata filter, not by
        # relevance ranking) are exempt from the similarity floor -- see
        # APPLY_MIN_SIMILARITY_TO_STRUCTURED above. Only legacy Q&A rows
        # retrieved by general similarity search get filtered by score.
        retrieved = [
            doc for doc in retrieved
            if doc["score"] >= MIN_SIMILARITY_SCORE
            or (doc["is_structured"] and not APPLY_MIN_SIMILARITY_TO_STRUCTURED)
        ]

        # Drop internal bookkeeping fields before handing entries to generation.
        for doc in retrieved:
            doc.pop("id", None)
            doc.pop("is_structured", None)

        # Update the state with retrieved documents. A general-query problem
        # is reported but does not wipe out structured facts already found.
        return {
            **state,
            "retrieved_documents": retrieved,
            "error": general_query_error,
        }


    except Exception as e:
        # Handle retrieval errors and update the state accordingly
        return {
            **state,
            "retrieved_documents": [],
            "error": f"retrieval_failed: {str(e)}",
        }