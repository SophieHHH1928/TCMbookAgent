#!/usr/bin/env python3
"""
从 ChromaDB 重建 metadata 数据库（向量索引已存在时）
"""
import sqlite3
import chromadb
import logging
from pathlib import Path
import os
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent.parent
_embedding_provider = os.getenv("EMBEDDING_PROVIDER", "qwen").lower()
CHROMA_PATH = BASE_DIR / "storage" / f"chroma_{_embedding_provider}"
METADATA_DB_PATH = BASE_DIR / "storage" / f"metadata_{_embedding_provider}.db"

logger.info(f"ChromaDB 路径: {CHROMA_PATH}")
logger.info(f"Metadata DB 路径: {METADATA_DB_PATH}")

# 连接 ChromaDB
client = chromadb.PersistentClient(path=str(CHROMA_PATH))
try:
    col = client.get_collection("tcm_books")
    count = col.count()
    logger.info(f"ChromaDB 集合记录数: {count}")
except Exception as e:
    logger.error(f"集合不存在: {e}")
    exit(1)

if count == 0:
    logger.error("集合为空，无法重建 metadata")
    exit(1)

# 重建 metadata 数据库
conn = sqlite3.connect(str(METADATA_DB_PATH))
cursor = conn.cursor()

cursor.execute("DROP TABLE IF EXISTS book_metadata")
cursor.execute("""
    CREATE TABLE book_metadata (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        book_name TEXT NOT NULL,
        chapter TEXT,
        dynasty TEXT,
        author TEXT,
        year TEXT,
        chunk_id TEXT UNIQUE NOT NULL
    )
""")

# 分批从 ChromaDB 读取 metadata
batch_size = 500
offset = 0
total_inserted = 0

while offset < count:
    results = col.get(
        limit=batch_size,
        offset=offset,
        include=["metadatas"]
    )

    for i, chunk_id in enumerate(results["ids"]):
        metadata = results["metadatas"][i]
        cursor.execute("""
            INSERT INTO book_metadata (book_name, chapter, dynasty, author, year, chunk_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            metadata.get("book_name", "未知"),
            metadata.get("chapter"),
            metadata.get("dynasty"),
            metadata.get("author"),
            metadata.get("year"),
            chunk_id
        ))

    inserted = len(results["ids"])
    total_inserted += inserted
    offset += inserted
    logger.info(f"已处理 {total_inserted}/{count} 条...")

conn.commit()
conn.close()
logger.info(f"✅ Metadata 数据库重建完成: {total_inserted} 条记录")
