from functools import lru_cache

import chromadb
from chromadb.utils import embedding_functions
from fastapi import HTTPException
from rapidfuzz import fuzz, process

from config import OPENAI_API_KEY
from src.services.issue_resolution import load_issue_resolution_kb

PERSIST_DIR = "vectorstore"
COLLECTION_NAME = "issue_resolution_kb"

TOP_K = 5
FUZZY_MIN_SCORE = 70


@lru_cache(maxsize=None)
def get_embedding_fn():
    return embedding_functions.OpenAIEmbeddingFunction(
        api_key=OPENAI_API_KEY,
        model_name="text-embedding-3-small",
    )


@lru_cache(maxsize=None)
def get_issue_kb_collection():
    client = chromadb.PersistentClient(path=PERSIST_DIR)

    try:
        return client.get_collection(
            name=COLLECTION_NAME,
            embedding_function=get_embedding_fn(),
        )
    except Exception:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Collection '{COLLECTION_NAME}' not found. "
                "Run `python ingestion/ingest.py` before serving requests."
            ),
        )


def exact_match(normalized_text: str, kb_rows: list[dict]) -> dict | None:
    for row in kb_rows:
        pattern = row["error_text_pattern"]
        if pattern and pattern in normalized_text:
            return {
                "issue_class": row["issue_class"],
                "matched_pattern": pattern,
                "score": 1.0,
                "method": "exact",
            }
    return None


def fuzzy_candidates(normalized_text: str, kb_rows: list[dict], top_k: int = TOP_K) -> list[dict]:
    patterns = [row["error_text_pattern"] for row in kb_rows if row["error_text_pattern"]]
    if not patterns or not normalized_text:
        return []

    matches = process.extract(
        normalized_text,
        patterns,
        scorer=fuzz.token_set_ratio,
        limit=top_k,
    )

    pattern_to_row = {row["error_text_pattern"]: row for row in kb_rows}

    candidates = []
    for pattern, score, _ in matches:
        if score < FUZZY_MIN_SCORE:
            continue
        row = pattern_to_row[pattern]
        candidates.append(
            {
                "issue_class": row["issue_class"],
                "matched_pattern": pattern,
                "score": score / 100.0,
                "method": "fuzzy",
            }
        )
    return candidates


def vector_candidates(normalized_text: str, top_k: int = TOP_K) -> list[dict]:
    if not normalized_text:
        return []

    collection = get_issue_kb_collection()
    results = collection.query(query_texts=[normalized_text], n_results=top_k)

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    candidates = []
    for doc, meta, dist in zip(documents, metadatas, distances):
        candidates.append(
            {
                "issue_class": meta.get("issue_class", "unknown_error"),
                "matched_pattern": doc,
                "score": 1 - dist,
                "method": "vector",
            }
        )
    return candidates


GENERIC_CATCHALL_CLASSES = {"unknown_error"}


def get_candidates(normalized_text: str, top_k: int = TOP_K) -> dict:
    kb_rows = load_issue_resolution_kb()

    exact = exact_match(normalized_text, kb_rows)
    if exact and exact["issue_class"] not in GENERIC_CATCHALL_CLASSES:
        return {"exact_match": exact, "candidates": [exact]}

    fuzzy = fuzzy_candidates(normalized_text, kb_rows, top_k)
    vector = vector_candidates(normalized_text, top_k)
    candidates = fuzzy + vector

    if exact:
        candidates.append(exact)

    return {"exact_match": None, "candidates": candidates}