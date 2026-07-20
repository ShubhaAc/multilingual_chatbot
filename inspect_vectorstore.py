"""
Diagnostic: inspect exactly what's stored in the live vectorstore for the
banking-hours structured facts, bypassing the app entirely.

Run this from your project root (same place you run ingestion/ingest.py):

    python inspect_vectorstore.py

It answers three questions directly, no guessing:
1. Is a Hattisar row (weekend/holiday hours) present in the collection at all?
2. Does it have is_structured="true" set correctly?
3. What does retrieve_documents() actually hand to the LLM for the exact
   Sunday-banking query -- i.e. reproduce the real context_block.
"""
import asyncio
import chromadb
from chromadb.utils import embedding_functions
from config import OPENAI_API_KEY

PERSIST_DIR = "vectorstore"
COLLECTION_NAME = "banking_faqs"


def get_collection():
    client = chromadb.PersistentClient(path=PERSIST_DIR)
    embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
        api_key=OPENAI_API_KEY,
        model_name="text-embedding-3-small",
    )
    return client.get_collection(name=COLLECTION_NAME, embedding_function=embedding_fn)


def main():
    collection = get_collection()

    print(f"Total records in collection: {collection.count()}\n")

    # 1. Every row whose metadata marks it as structured, no similarity
    #    search involved -- this is the ground truth for what ingest.py put in.
    structured = collection.get(
        where={"is_structured": "true"},
        include=["documents", "metadatas"],
    )
    ids = structured.get("ids", [])
    metadatas = structured.get("metadatas", [])
    print(f"Structured rows found (is_structured='true'): {len(ids)}\n")

    hattisar_rows = []
    for doc_id, meta in zip(ids, metadatas):
        branch = meta.get("branch", "")
        days = meta.get("days", "")
        print(f"  id={doc_id}")
        print(f"    branch={branch!r}  days={days!r}  open={meta.get('open_time')!r}  close={meta.get('close_time')!r}")
        print(f"    source={meta.get('source')!r}  row_id={meta.get('row_id')!r}")
        if "hattisar" in branch.lower():
            hattisar_rows.append((doc_id, meta))

    print(f"\n--- Hattisar rows specifically: {len(hattisar_rows)} found ---")
    for doc_id, meta in hattisar_rows:
        print(f"  {doc_id}: days={meta.get('days')!r} open={meta.get('open_time')!r} close={meta.get('close_time')!r} notes={meta.get('notes')!r}")

    if not hattisar_rows:
        print(
            "\n*** No Hattisar row found via is_structured metadata filter. ***\n"
            "This means either:\n"
            "  (a) the vectorstore is stale -- banking_hours_structured.csv has\n"
            "      the Hattisar weekend row, but ingestion/ingest.py hasn't been\n"
            "      re-run since it was added/last changed, or\n"
            "  (b) is_structured got set to something other than the string\n"
            "      'true' for that row at ingest time (check for a stray space\n"
            "      or capitalization difference in the CSV/ingest code).\n"
            "Re-run: python ingestion/ingest.py   -- then run this script again."
        )
    else:
        weekend_row = [r for r in hattisar_rows if "sunday" in r[1].get("days", "").lower()]
        if not weekend_row:
            print(
                "\n*** A Hattisar row exists, but none of them list 'Sunday' in "
                "their days field. Check the days column for that row in "
                "banking_hours_structured.csv and re-run ingest.py if it's wrong. ***"
            )
        else:
            print(
                "\nHattisar's Sunday row IS present and correctly tagged. If the "
                "chatbot still isn't mentioning it, the bug is downstream of "
                "retrieval -- in what generation_node.py builds as context, or "
                "in the LLM not following generation_prompt.py's rules. Run the "
                "second check below to see the exact context block sent to the LLM."
            )

    # 2. Reproduce exactly what retrieve_documents() would send to generation
    #    for this specific query, so we can see the real context_block.
    print("\n" + "=" * 70)
    print("Reproducing retrieval for the actual failing query")
    print("=" * 70)

    from src.nodes.retrieval_node import retrieve_documents
    from src.nodes.generation_node import _format_context

    fake_state = {
        "user_query": "कुन शाखाहरूमा आइतबार बैंकिङ सेवा उपलब्ध छ?",
        "detected_language": "ne_devanagari",
        "english_search_query": "Which branches offer Sunday banking service?",
    }

    result_state = asyncio.run(retrieve_documents(fake_state))
    retrieved = result_state.get("retrieved_documents", [])
    print(f"\nretrieve_documents() returned {len(retrieved)} documents. error={result_state.get('error')!r}\n")

    for doc in retrieved:
        print(f"  source={doc.get('source')}  score={doc.get('score'):.3f}  structured={bool(doc.get('structured_facts'))}")
        if doc.get("structured_facts"):
            print(f"    facts={doc['structured_facts']}")

    print("\n--- Exact context_block that would be sent to the LLM ---\n")
    print(_format_context(retrieved))


if __name__ == "__main__":
    main()