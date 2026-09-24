# LangChain_Example

A minimal RAG pipeline: SQLite (IT-helpdesk FAQ) -> embeddings + in-memory vector store -> LM Studio (`openai/gpt-oss-20b`).

## Run

1. In LM Studio, load `openai/gpt-oss-20b` and `text-embedding-nomic-embed-text-v1.5` and start the local server (default `http://localhost:1234/v1`).
2. `pip install -r requirements.txt`
3. `python init_db.py` — creates `helpdesk.db` (gitignored) with sample data.
4. `python rag.py` — or `python rag.py "your question"`.

Retrieval embeds each row with `text-embedding-nomic-embed-text-v1.5` (also loaded in LM Studio) into an in-memory vector store, so matching is semantic rather than keyword-based.
