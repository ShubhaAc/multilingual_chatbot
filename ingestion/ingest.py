import csv
import os
import glob
import chromadb
from chromadb.utils import embedding_functions
from config import OPENAI_API_KEY

DATA_DIR = "Data/General_Banking"
PERSIST_DIR = "vectorstore"
COLLECTION_NAME = "banking_faqs"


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


def main():
    csv_records = load_all_csvs(DATA_DIR)
    structured_records = load_all_structured_csvs(DATA_DIR)
    records = csv_records + structured_records

    print(
        f"Loaded {len(csv_records)} legacy Q&A records and "
        f"{len(structured_records)} structured-fact records from {DATA_DIR}"
    )

    client = chromadb.PersistentClient(path=PERSIST_DIR)
    embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
        api_key=OPENAI_API_KEY,
        model_name="text-embedding-3-small",
    )

    # Recreate the collection so stale entries don't linger alongside new ones.
    try:
        client.delete_collection(name=COLLECTION_NAME)
    except Exception:
        pass

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_fn,
    )

    collection.add(
        ids=[r["id"] for r in records],
        documents=[r["document"] for r in records],
        metadatas=[r["metadata"] for r in records],
    )



if __name__ == "__main__":
    main()