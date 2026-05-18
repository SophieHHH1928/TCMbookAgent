#!/usr/bin/env python3
"""
修复元数据数据库
从 ChromaDB 中读取数据并填充到 metadata.db
"""

import sqlite3
import chromadb
from pathlib import Path

# 路径
CHROMA_PATH = Path("/Users/hxy/TCM/TCMbookAgent/storage/chroma")
METADATA_DB_PATH = Path("/Users/hxy/TCM/TCMbookAgent/storage/metadata.db")

print("连接到 ChromaDB...")
client = chromadb.PersistentClient(path=str(CHROMA_PATH))
collection = client.get_collection("tcm_books")

print(f"ChromaDB 中的文档数: {collection.count()}")

# 获取所有数据
print("获取所有文档...")
results = collection.get(include=["metadatas"])

print(f"获取到 {len(results['ids'])} 个文档")

# 连接数据库
print("连接到元数据数据库...")
conn = sqlite3.connect(str(METADATA_DB_PATH))
cursor = conn.cursor()

# 清空旧数据
cursor.execute("DELETE FROM book_metadata")

# 插入数据
print("插入元数据...")
for i, (doc_id, metadata) in enumerate(zip(results['ids'], results['metadatas'])):
    if metadata:
        cursor.execute("""
            INSERT OR REPLACE INTO book_metadata
            (book_name, chapter, dynasty, author, year, chunk_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            metadata.get("book_name", "未知"),
            metadata.get("chapter"),
            metadata.get("dynasty"),
            metadata.get("author"),
            metadata.get("year"),
            doc_id
        ))

    if (i + 1) % 1000 == 0:
        print(f"  已处理 {i + 1}/{len(results['ids'])} 个文档")

conn.commit()

# 验证
cursor.execute("SELECT COUNT(*) FROM book_metadata")
count = cursor.fetchone()[0]
print(f"\n✓ 元数据数据库中的记录数: {count}")

cursor.execute("SELECT COUNT(DISTINCT book_name) FROM book_metadata")
book_count = cursor.fetchone()[0]
print(f"✓ 书籍数量: {book_count}")

conn.close()

print("\n✓ 元数据修复完成！")
