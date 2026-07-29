import csv
import os
import glob
import chromadb
from chromadb.utils import embedding_functions
from config import OPENAI_API_KEY

DATA_DIR = "Data/General_Banking"
PERSIST_DIR = "vectorstore"
COLLECTION_NAME = "banking_faqs"

ISSUE_KB_PATH = "Data/issue_resolution_kb.csv"
ISSUE_KB_COLLECTION_NAME = "issue_resolution_kb"


STRUCTURED_SUFFIX = "_structured.csv"


def load_all_csvs(data_dir: str) -> list[dict]:

    records = []
    csv_paths = [
        p for p in glob.glob(os.path.join(data_dir, "*.csv"))
        if not p.endswith(STRUCTURED_SUFFIX)
    ]

    for path in csv_paths:
        filename = os.path.basename(path)
        print(f"Reading {filename} (legacy Q&A format)...")

        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            for i, row in enumerate(reader, start=2):
                q_key = next((k for k in row.keys() if k and "question" in k.lower()), None)
                a_key = next((k for k in row.keys() if k and "answer" in k.lower()), None)

                if not q_key or not a_key:
                    continue

                question = (row[q_key] or "").strip()
                answer = (row[a_key] or "").strip()

                if not question or not answer:
                    continue

                records.append({
                    "id": f"{filename}_{i}",
                    "document": f"Question: {question}\nAnswer: {answer}",
                    "metadata": {"source": filename, "question": question},
                })

    return records


def load_all_structured_csvs(data_dir: str) -> list[dict]:
 
    records = []
    csv_paths = glob.glob(os.path.join(data_dir, f"*{STRUCTURED_SUFFIX}"))

    for path in csv_paths:
        filename = os.path.basename(path)
        print(f"Reading {filename} (structured format)...")

        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            for i, row in enumerate(reader, start=2):
                row_id = (row.get("id") or f"{filename}_{i}").strip()

                search_text = row.get("search_text", "").strip()

                metadata = {"source": filename, "row_id": row_id, "is_structured": "true"}
                for key, val in row.items():
                    if key in ("id", "search_text"):
                        continue
                    metadata[key] = (val or "").strip()

                records.append({
                    "id": f"{filename}_{row_id}_{i}",
                    "document": search_text,
                    "metadata": metadata,
                })

    return records


def load_issue_kb_records(kb_path: str) -> list[dict]:
    records = []

    with open(kb_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)

        for i, row in enumerate(reader, start=2):
            pattern = (row.get("error_text_pattern") or "").strip().lower()
            issue_class = (row.get("issue_class") or "unknown_error").strip()

            if not pattern:
                continue

            records.append({
                "id": f"issue_kb_{i}",
                "document": pattern,
                "metadata": {
                    "issue_class": issue_class,
                    "priority": int((row.get("priority") or "999").strip()),
                },
            })

    return records


def get_client() -> chromadb.PersistentClient:
    return chromadb.PersistentClient(path=PERSIST_DIR)


def get_embedding_fn():
    return embedding_functions.OpenAIEmbeddingFunction(
        api_key=OPENAI_API_KEY,
        model_name="text-embedding-3-small",
    )


def rebuild_collection(client, name: str, records: list[dict]) -> None:
    try:
        client.delete_collection(name=name)
    except Exception:
        pass

    collection = client.get_or_create_collection(
        name=name,
        embedding_function=get_embedding_fn(),
    )

    if records:
        collection.add(
            ids=[r["id"] for r in records],
            documents=[r["document"] for r in records],
            metadatas=[r["metadata"] for r in records],
        )

    print(f"Rebuilt collection '{name}' with {len(records)} records.")


def ingest_banking_faqs(client) -> None:
    csv_records = load_all_csvs(DATA_DIR)
    structured_records = load_all_structured_csvs(DATA_DIR)
    records = csv_records + structured_records

    print(
        f"Loaded {len(csv_records)} legacy Q&A records and "
        f"{len(structured_records)} structured-fact records from {DATA_DIR}"
    )

    rebuild_collection(client, COLLECTION_NAME, records)


def ingest_issue_resolution_kb(client) -> None:
    records = load_issue_kb_records(ISSUE_KB_PATH)
    print(f"Loaded {len(records)} issue-resolution KB patterns from {ISSUE_KB_PATH}")

    rebuild_collection(client, ISSUE_KB_COLLECTION_NAME, records)


def main():
    client = get_client()
    ingest_banking_faqs(client)
    ingest_issue_resolution_kb(client)


if __name__ == "__main__":
    main()