#!/usr/bin/env python3
"""
对话数据索引构建脚本
从 ChatMed 对话数据构建向量索引，用于检索相似问题
"""

import os
import json
import logging
from pathlib import Path
from typing import List, Dict
import chromadb
from llama_index.core import Document, VectorStoreIndex, StorageContext, Settings
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from dotenv import load_dotenv
import sqlite3

# 加载环境变量
load_dotenv()

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 配置路径
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data" / "raw" / "jsonltext"
CHROMA_PATH = BASE_DIR / "storage" / "chroma_dialogues"
METADATA_DB_PATH = BASE_DIR / "storage" / "dialogue_metadata.db"


def load_dialogue_data(file_path: Path) -> List[Dict]:
    """
    加载对话数据

    Args:
        file_path: JSON 文件路径

    Returns:
        对话列表
    """
    logger.info(f"加载对话数据: {file_path}")

    dialogues = []

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            # 逐行读取 JSON（JSONL 格式）
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue

                try:
                    data = json.loads(line)

                    # 提取问题和回答
                    query = data.get("query", "").strip()
                    response = data.get("response", "").strip()

                    if query and response:
                        dialogues.append({
                            "query": query,
                            "response": response,
                            "source": file_path.name,
                            "line_num": line_num
                        })

                except json.JSONDecodeError as e:
                    logger.warning(f"解析第 {line_num} 行失败: {e}")
                    continue

                if line_num % 1000 == 0:
                    logger.info(f"已加载 {line_num} 行，有效对话 {len(dialogues)} 条")

    except Exception as e:
        logger.error(f"加载文件失败: {e}")
        return []

    logger.info(f"加载完成，共 {len(dialogues)} 条有效对话")
    return dialogues


def create_documents(dialogues: List[Dict]) -> List[Document]:
    """
    将对话转换为 Document 对象

    Args:
        dialogues: 对话列表

    Returns:
        Document 列表
    """
    logger.info("创建文档对象...")

    documents = []

    for idx, dialogue in enumerate(dialogues):
        # 将问题和回答组合作为文档内容
        # 这样可以同时检索问题和回答
        text = f"问题：{dialogue['query']}\n\n回答：{dialogue['response']}"

        doc = Document(
            text=text,
            metadata={
                "query": dialogue["query"],
                "response": dialogue["response"],
                "source": dialogue["source"],
                "line_num": dialogue["line_num"],
                "doc_type": "dialogue"
            }
        )

        documents.append(doc)

        if (idx + 1) % 1000 == 0:
            logger.info(f"已创建 {idx + 1}/{len(dialogues)} 个文档")

    logger.info(f"文档创建完成，共 {len(documents)} 个")
    return documents


def build_dialogue_index(documents: List[Document]):
    """
    构建对话向量索引

    Args:
        documents: 文档列表
    """
    logger.info("开始构建对话向量索引...")

    # 确保目录存在
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    METADATA_DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 初始化嵌入模型
    embedding_provider = os.getenv("EMBEDDING_PROVIDER", "openai").lower()

    if embedding_provider == "openai":
        logger.info("使用 OpenAI 嵌入模型: text-embedding-3-small")
        openai_api_key = os.getenv("OPENAI_API_KEY")
        openai_api_base = os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")
        openai_embedding_model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

        embed_model = OpenAIEmbedding(
            model=openai_embedding_model,
            api_key=openai_api_key,
            api_base=openai_api_base
        )
        logger.info(f"✓ OpenAI 嵌入模型初始化成功")
    else:
        logger.info("使用 HuggingFace 嵌入模型: BAAI/bge-m3")
        local_model_path = "/Users/hxy/.cache/modelscope/hub/models/BAAI/bge-m3"
        if os.path.exists(local_model_path):
            logger.info(f"使用本地模型: {local_model_path}")
            embed_model = HuggingFaceEmbedding(
                model_name=local_model_path,
                trust_remote_code=True
            )
        else:
            embed_model = HuggingFaceEmbedding(
                model_name="BAAI/bge-m3",
                trust_remote_code=True
            )
        logger.info("✓ HuggingFace 嵌入模型初始化成功")

    # 设置全局配置
    Settings.embed_model = embed_model
    Settings.chunk_size = 512
    Settings.chunk_overlap = 50

    # 初始化 ChromaDB
    logger.info(f"初始化 ChromaDB: {CHROMA_PATH}")
    chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))

    # 删除旧集合（如果存在）
    try:
        chroma_client.delete_collection("tcm_dialogues")
        logger.info("删除旧的对话向量集合")
    except Exception:
        pass

    # 创建新集合
    chroma_collection = chroma_client.create_collection("tcm_dialogues")
    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    # 创建索引
    logger.info("构建向量索引...")
    index = VectorStoreIndex.from_documents(
        documents,
        storage_context=storage_context,
        show_progress=True
    )

    logger.info("向量索引构建完成")

    # 构建元数据数据库
    logger.info(f"构建元数据数据库: {METADATA_DB_PATH}")
    conn = sqlite3.connect(str(METADATA_DB_PATH))
    cursor = conn.cursor()

    # 创建表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS dialogue_metadata (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT NOT NULL,
            response TEXT NOT NULL,
            source TEXT NOT NULL,
            line_num INTEGER,
            chunk_id TEXT UNIQUE NOT NULL
        )
    """)

    # 获取所有节点
    nodes = index.docstore.docs

    # 插入元数据
    logger.info("插入元数据...")
    for node_id, node in nodes.items():
        metadata = node.metadata
        cursor.execute("""
            INSERT OR REPLACE INTO dialogue_metadata
            (query, response, source, line_num, chunk_id)
            VALUES (?, ?, ?, ?, ?)
        """, (
            metadata.get("query", ""),
            metadata.get("response", ""),
            metadata.get("source", ""),
            metadata.get("line_num", 0),
            node_id
        ))

    conn.commit()
    conn.close()

    logger.info("元数据数据库构建完成")

    # 统计信息
    logger.info(f"对话索引构建完成:")
    logger.info(f"  - 对话数: {len(documents)}")
    logger.info(f"  - 节点数: {len(nodes)}")


def main():
    """主函数"""
    logger.info("=" * 60)
    logger.info("TCM 对话数据索引构建工具")
    logger.info("=" * 60)

    # 检查数据目录
    if not DATA_DIR.exists():
        logger.error(f"数据目录不存在: {DATA_DIR}")
        return

    # 加载所有对话数据
    all_dialogues = []

    # 处理的文件列表
    dialogue_files = [
        "ChatMed_TCM-v0.2.json",
        "ChatMed_Consult-v0.3.json",
        "伤寒论.json"
    ]

    for filename in dialogue_files:
        file_path = DATA_DIR / filename
        if file_path.exists():
            dialogues = load_dialogue_data(file_path)
            all_dialogues.extend(dialogues)
            logger.info(f"✓ {filename}: {len(dialogues)} 条对话")
        else:
            logger.warning(f"✗ 文件不存在: {filename}")

    if not all_dialogues:
        logger.error("没有加载到任何对话数据")
        return

    logger.info(f"\n总计: {len(all_dialogues)} 条对话")

    # 创建文档
    documents = create_documents(all_dialogues)

    # 构建索引
    build_dialogue_index(documents)

    logger.info("=" * 60)
    logger.info("对话索引构建完成！")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
