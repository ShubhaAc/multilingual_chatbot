import csv
import os
import glob
import chromadb
from chromadb.utils import embedding_functions
from config import OPENAI_API_KEY

DATA_DIR = "Data/General_Banking"
PERSIST_DIR = "vectorstore"
COLLECTION_NAME = "banking_faqs"

# Structured CSVs (atomic fact rows) are named "*_structured.csv" so the
# ingester can tell them apart from legacy Q&A CSVs without guessing from
# column headers.
STRUCTURED_SUFFIX = "_structured.csv"


def load_all_csvs(data_dir: str) -> list[dict]:
    """
    Loads legacy Q&A-pair CSVs. Each row's Q&A text is embedded directly, so
    the LLM receives it as a paragraph to parse and re-render -- this is the
    format we are migrating AWAY from for facts involving days/times/lists,
    since parsing-then-reconstructing prose is where translation errors crept
    in (e.g. "Monday to Friday" silently becoming "Monday to Thursday").
    Fine to keep for genuinely simple, single-fact answers (e.g. branch
    contact numbers) that don't have this problem.
    """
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
    """
    Loads structured "*_structured.csv" files: atomic fact rows with real
    columns (branch, days, open_time, close_time, ...) plus a "search_text"
    column containing several natural-language variations of how a customer
    might ask this question (newline-separated within the quoted CSV cell).

    A single narrow question per row can't compete for retrieval against
    files like LaxmiSunriseFAQs.csv, which have many organically-varied real
    questions to match against. Giving each row multiple paraphrases closes
    that gap -- more surface area for the embedding to match a customer's
    actual wording (e.g. "office timing", "when does the bank open",
    "khulne samaya") instead of relying on one exact phrasing.

    Two separate representations per row:
    - "document" (embedded for search): the search_text block, several
      natural variations -- this is what Chroma searches against.
    - "metadata": the atomic fields (branch, days, open_time, ...), NOT the
      search_text -- this is what retrieval_node.py hands to generation, so
      the LLM states exact days/times instead of parsing/reconstructing
      prose. Richer search text does not reintroduce the original problem,
      since generation never sees the search_text, only the atomic fields.
    """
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

                # Metadata keeps pipe-delimited lists as-is (compact, no JSON overhead);
                # non-list fields pass through directly. This is what generation sees,
                # NOT the search_text above.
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

    print(f"✅ Successfully ingested {len(records)} records into Chroma!")


if __name__ == "__main__":
    main()