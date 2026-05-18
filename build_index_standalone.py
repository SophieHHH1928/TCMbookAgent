#!/usr/bin/env python3
"""
独立的索引构建脚本
不依赖 FastAPI，可以直接运行
"""
import os
import re
import sqlite3
from pathlib import Path
from typing import List, Dict, Tuple
import logging

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 配置路径
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data" / "raw" / "books"
CHROMA_PATH = BASE_DIR / "storage" / "chroma"
METADATA_DB_PATH = BASE_DIR / "storage" / "metadata.db"


def parse_book_metadata(content: str, filename: str) -> Dict[str, str]:
    """解析古籍元数据"""
    metadata = {
        "book_name": filename.replace(".txt", ""),
        "author": None,
        "dynasty": None,
        "year": None
    }

    # 提取书名
    book_name_match = re.search(r'书名[：:](.*?)(?:\n|作者)', content)
    if book_name_match:
        metadata["book_name"] = book_name_match.group(1).strip()

    # 提取作者
    author_match = re.search(r'作者[：:](.*?)(?:\n|朝代)', content)
    if author_match:
        metadata["author"] = author_match.group(1).strip()

    # 提取朝代
    dynasty_match = re.search(r'朝代[：:](.*?)(?:\n|年份)', content)
    if dynasty_match:
        metadata["dynasty"] = dynasty_match.group(1).strip()

    # 提取年份
    year_match = re.search(r'年份[：:](.*?)(?:\n|<)', content)
    if year_match:
        metadata["year"] = year_match.group(1).strip()

    return metadata


def extract_chapters(content: str) -> List[Tuple[str, str]]:
    """提取章节内容"""
    chapters = []

    # 分割章节
    chapter_pattern = r'<篇名>(.*?)\n内容[：:](.*?)(?=<篇名>|$)'
    matches = re.finditer(chapter_pattern, content, re.DOTALL)

    for match in matches:
        chapter_name = match.group(1).strip()
        chapter_content = match.group(2).strip()

        # 清理内容
        chapter_content = re.sub(r'<.*?>', '', chapter_content)
        chapter_content = re.sub(r'\\x.*?\\x', '', chapter_content)
        chapter_content = re.sub(r'\s+', ' ', chapter_content)

        if chapter_content and len(chapter_content) > 50:
            chapters.append((chapter_name, chapter_content))

    # 如果没有找到章节，尝试提取整体内容
    if not chapters:
        content_match = re.search(r'<目录>.*?内容[：:](.*)', content, re.DOTALL)
        if content_match:
            main_content = content_match.group(1).strip()
            main_content = re.sub(r'<.*?>', '', main_content)
            main_content = re.sub(r'\\x.*?\\x', '', main_content)
            main_content = re.sub(r'\s+', ' ', main_content)

            if main_content and len(main_content) > 50:
                chapters.append(("正文", main_content))

    return chapters


def load_books(data_dir: Path) -> List[Dict]:
    """加载所有古籍文件"""
    documents = []

    logger.info(f"开始加载古籍文件: {data_dir}")

    txt_files = list(data_dir.glob("*.txt"))
    logger.info(f"找到 {len(txt_files)} 个古籍文件")

    for idx, file_path in enumerate(txt_files):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            metadata = parse_book_metadata(content, file_path.name)
            chapters = extract_chapters(content)

            if not chapters:
                logger.warning(f"文件 {file_path.name} 没有提取到有效内容")
                continue

            for chapter_name, chapter_content in chapters:
                doc = {
                    "text": chapter_content,
                    "book_name": metadata["book_name"],
                    "chapter": chapter_name,
                    "dynasty": metadata["dynasty"],
                    "author": metadata["author"],
                    "year": metadata["year"]
                }
                documents.append(doc)

            if (idx + 1) % 50 == 0:
                logger.info(f"已加载 {idx + 1}/{len(txt_files)} 个文件")

        except Exception as e:
            logger.error(f"加载文件 {file_path.name} 失败: {e}")
            continue

    logger.info(f"加载完成，共 {len(documents)} 个文档片段")
    return documents


def build_index_simple(documents: List[Dict]):
    """构建简单索引（不使用 LlamaIndex）"""
    logger.info("开始构建索引...")

    # 确保目录存在
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    METADATA_DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 构建元数据数据库
    logger.info(f"构建元数据数据库: {METADATA_DB_PATH}")
    conn = sqlite3.connect(str(METADATA_DB_PATH))
    cursor = conn.cursor()

    # 创建表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS book_metadata (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_name TEXT NOT NULL,
            chapter TEXT,
            dynasty TEXT,
            author TEXT,
            year TEXT,
            chunk_id TEXT UNIQUE NOT NULL,
            text TEXT NOT NULL
        )
    """)

    # 插入数据
    logger.info("插入元数据...")
    for idx, doc in enumerate(documents):
        chunk_id = f"chunk_{idx}"
        cursor.execute("""
            INSERT OR REPLACE INTO book_metadata
            (book_name, chapter, dynasty, author, year, chunk_id, text)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            doc["book_name"],
            doc["chapter"],
            doc["dynasty"],
            doc["author"],
            doc["year"],
            chunk_id,
            doc["text"]
        ))

    conn.commit()
    conn.close()

    logger.info("元数据数据库构建完成")
    logger.info(f"索引构建完成:")
    logger.info(f"  - 文档数: {len(documents)}")


def build_index_with_llamaindex(documents: List[Dict]):
    """使用 LlamaIndex 构建完整索引"""
    try:
        import chromadb
        from llama_index.core import Document, VectorStoreIndex, StorageContext, Settings
        from llama_index.vector_stores.chroma import ChromaVectorStore
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding

        logger.info("使用 LlamaIndex 构建向量索引...")

        # 初始化嵌入模型
        logger.info("初始化嵌入模型: BAAI/bge-m3")
        embed_model = HuggingFaceEmbedding(
            model_name="BAAI/bge-m3",
            cache_folder=str(BASE_DIR / "models"),
            trust_remote_code=True
        )

        Settings.embed_model = embed_model
        Settings.chunk_size = 512
        Settings.chunk_overlap = 50

        # 初始化 ChromaDB
        logger.info(f"初始化 ChromaDB: {CHROMA_PATH}")
        chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))

        try:
            chroma_client.delete_collection("tcm_books")
            logger.info("删除旧的向量集合")
        except Exception:
            pass

        chroma_collection = chroma_client.create_collection("tcm_books")
        vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
        storage_context = StorageContext.from_defaults(vector_store=vector_store)

        # 转换为 LlamaIndex Document
        llama_docs = []
        for doc in documents:
            llama_doc = Document(
                text=doc["text"],
                metadata={
                    "book_name": doc["book_name"],
                    "chapter": doc["chapter"],
                    "dynasty": doc["dynasty"],
                    "author": doc["author"],
                    "year": doc["year"]
                }
            )
            llama_docs.append(llama_doc)

        # 创建索引
        logger.info("构建向量索引...")
        index = VectorStoreIndex.from_documents(
            llama_docs,
            storage_context=storage_context,
            show_progress=True
        )

        logger.info("向量索引构建完成")

        # 构建元数据数据库
        logger.info(f"构建元数据数据库: {METADATA_DB_PATH}")
        conn = sqlite3.connect(str(METADATA_DB_PATH))
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS book_metadata (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_name TEXT NOT NULL,
                chapter TEXT,
                dynasty TEXT,
                author TEXT,
                year TEXT,
                chunk_id TEXT UNIQUE NOT NULL
            )
        """)

        nodes = index.docstore.docs
        logger.info("插入元数据...")
        for node_id, node in nodes.items():
            metadata = node.metadata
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
                node_id
            ))

        conn.commit()
        conn.close()

        logger.info("元数据数据库构建完成")
        logger.info(f"索引构建完成:")
        logger.info(f"  - 文档数: {len(llama_docs)}")
        logger.info(f"  - 节点数: {len(nodes)}")

        return True

    except ImportError as e:
        logger.warning(f"LlamaIndex 依赖未安装: {e}")
        logger.info("将使用简单索引模式")
        return False


def main():
    """主函数"""
    logger.info("=" * 60)
    logger.info("TCM 古籍索引构建工具")
    logger.info("=" * 60)

    # 检查数据目录
    if not DATA_DIR.exists():
        logger.error(f"数据目录不存在: {DATA_DIR}")
        return

    # 加载古籍
    documents = load_books(DATA_DIR)

    if not documents:
        logger.error("没有加载到任何文档")
        return

    # 尝试使用 LlamaIndex 构建完整索引
    success = build_index_with_llamaindex(documents)

    # 如果失败，使用简单索引
    if not success:
        build_index_simple(documents)

    logger.info("=" * 60)
    logger.info("索引构建完成！")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
