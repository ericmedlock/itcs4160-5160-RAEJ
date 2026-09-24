"""Simple RAG with LangChain: SQLite -> embeddings + vector store -> LM Studio (openai/gpt-oss-20b).

Prereqs: LM Studio running its local server (default http://localhost:1234/v1) with
the models "openai/gpt-oss-20b" and "text-embedding-nomic-embed-text-v1.5" loaded, and `python init_db.py` already run.

Usage:
    python rag.py                      # runs a few sample questions
    python rag.py "How do I use VPN?"  # ask your own question
"""

import sqlite3
import sys
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

DB_PATH = Path(__file__).parent / "helpdesk.db"
LMSTUDIO_BASE_URL = "http://localhost:1234/v1"
MODEL = "openai/gpt-oss-20b"
EMBEDDING_MODEL = "text-embedding-nomic-embed-text-v1.5"


def load_documents() -> list[Document]:
    """Read every row from the SQLite documents table into LangChain Documents."""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, title, content FROM documents").fetchall()
    conn.close()
    return [
        Document(page_content=f"{title}: {content}", metadata={"id": id_, "title": title})
        for id_, title, content in rows
    ]


def format_docs(docs: list[Document]) -> str:
    return "\n\n".join(d.page_content for d in docs)


def build_chain():
    embeddings = OpenAIEmbeddings(
        base_url=LMSTUDIO_BASE_URL,
        api_key="lm-studio",
        model=EMBEDDING_MODEL,
        check_embedding_ctx_length=False,  # send raw text; LM Studio doesn't accept token arrays
    )
    store = InMemoryVectorStore.from_documents(load_documents(), embeddings)
    retriever = store.as_retriever(search_kwargs={"k": 3})
    llm = ChatOpenAI(base_url=LMSTUDIO_BASE_URL, api_key="lm-studio", model=MODEL, temperature=0)
    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an IT helpdesk assistant. Answer using ONLY the context below. "
                   "If the answer is not in the context, say you don't know.\n\nContext:\n{context}"),
        ("human", "{question}"),
    ])
    return (
        {"context": retriever | format_docs, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )


def main() -> None:
    if not DB_PATH.exists():
        sys.exit("helpdesk.db not found. Run `python init_db.py` first.")
    chain = build_chain()
    questions = sys.argv[1:] or [
        "How do I connect to the VPN?",
        "What are the IT helpdesk hours?",
        "My laptop was stolen, what should I do?",
    ]
    for q in questions:
        print(f"\nQ: {q}\nA: {chain.invoke(q)}")


if __name__ == "__main__":
    main()
