"""
对话检索 Agent
从对话数据中检索相似问题的回答作为参考
"""
import os
import logging
from typing import List, Dict
from pathlib import Path

import chromadb
from llama_index.core import VectorStoreIndex, StorageContext, Settings
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.core.retrievers import VectorIndexRetriever
from dotenv import load_dotenv

from ..state import TCMState

# 加载环境变量
load_dotenv()

# 配置日志
logger = logging.getLogger(__name__)

# 配置路径
BASE_DIR = Path(__file__).parent.parent.parent
CHROMA_PATH = BASE_DIR / "storage" / "chroma_dialogues"

# 全局变量
dialogue_index = None


def init_dialogue_index():
    """初始化对话索引"""
    global dialogue_index

    if dialogue_index is not None:
        return dialogue_index

    try:
        logger.info("初始化对话索引...")

        # 检查索引是否存在
        if not CHROMA_PATH.exists():
            logger.warning(f"对话索引不存在: {CHROMA_PATH}")
            return None

        # 初始化嵌入模型
        embedding_provider = os.getenv("EMBEDDING_PROVIDER", "openai").lower()

        if embedding_provider == "openai":
            openai_api_key = os.getenv("OPENAI_API_KEY")
            openai_api_base = os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")
            openai_embedding_model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

            embed_model = OpenAIEmbedding(
                model=openai_embedding_model,
                api_key=openai_api_key,
                api_base=openai_api_base
            )
        else:
            local_model_path = "/Users/hxy/.cache/modelscope/hub/models/BAAI/bge-m3"
            if os.path.exists(local_model_path):
                embed_model = HuggingFaceEmbedding(
                    model_name=local_model_path,
                    trust_remote_code=True
                )
            else:
                embed_model = HuggingFaceEmbedding(
                    model_name="BAAI/bge-m3",
                    trust_remote_code=True
                )

        Settings.embed_model = embed_model

        # 初始化 ChromaDB
        chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        chroma_collection = chroma_client.get_collection("tcm_dialogues")

        vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
        storage_context = StorageContext.from_defaults(vector_store=vector_store)

        # 创建索引
        dialogue_index = VectorStoreIndex.from_vector_store(
            vector_store=vector_store,
            storage_context=storage_context
        )

        logger.info("✓ 对话索引初始化成功")
        return dialogue_index

    except Exception as e:
        logger.error(f"对话索引初始化失败: {e}")
        return None


def retrieve_similar_dialogues(query: str, top_k: int = 3) -> List[Dict]:
    """
    检索相似对话

    Args:
        query: 用户问题
        top_k: 返回结果数量

    Returns:
        相似对话列表
    """
    try:
        # 初始化索引
        index = init_dialogue_index()

        if index is None:
            logger.warning("对话索引不可用")
            return []

        # 创建检索器
        retriever = VectorIndexRetriever(
            index=index,
            similarity_top_k=top_k
        )

        # 执行检索
        nodes = retriever.retrieve(query)

        # 构建结果
        results = []
        for node in nodes:
            metadata = node.metadata
            results.append({
                "query": metadata.get("query", ""),
                "response": metadata.get("response", ""),
                "source": metadata.get("source", ""),
                "score": node.score if hasattr(node, 'score') else 0.0
            })

        logger.info(f"检索到 {len(results)} 条相似对话")
        return results

    except Exception as e:
        logger.error(f"对话检索失败: {e}")
        return []


def dialogue_retrieve_agent(state: TCMState) -> TCMState:
    """
    对话检索 Agent

    从对话数据中检索相似问题的回答作为参考

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    query = state["query"]
    intent = state.get("intent", "theory")
    is_sensitive = state.get("is_sensitive", False)

    logger.info(f"对话检索 Agent 开始处理: query={query}")

    # 如果是敏感问题或一般性问题，跳过对话检索
    if is_sensitive or intent == "general":
        logger.info(f"跳过对话检索: intent={intent}")
        state["similar_dialogues"] = []
        return state

    # 检索相似对话
    similar_dialogues = retrieve_similar_dialogues(query, top_k=3)

    state["similar_dialogues"] = similar_dialogues

    logger.info(f"对话检索完成，找到 {len(similar_dialogues)} 条相似对话")

    return state
