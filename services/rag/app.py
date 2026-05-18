"""
RAG 服务 - 独立的 FastAPI 服务
提供古籍检索功能，使用 LlamaIndex + ChromaDB + SQLite
支持混合检索（BM25 + Vector + RRF融合）
"""
import os
import sys
from typing import List, Dict, Optional
from pathlib import Path
import warnings
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 忽略 Pydantic 的 validate_default 警告
warnings.filterwarnings("ignore", category=UserWarning, module="pydantic._internal._generate_schema")

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import chromadb
from llama_index.core import VectorStoreIndex, StorageContext, Settings
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.embeddings.openai import OpenAIEmbedding
import dashscope
from llama_index.core.retrievers import VectorIndexRetriever
import sqlite3
import logging
import os

# 导入混合检索器
from .hybrid_retriever import HybridRetriever, build_bm25_index_from_chroma

# 只在需要时导入HuggingFaceEmbedding
HuggingFaceEmbedding = None
if os.getenv("EMBEDDING_PROVIDER", "huggingface").lower() == "huggingface":
    try:
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding
    except ImportError:
        logging.warning("HuggingFaceEmbedding导入失败，将使用Qwen模型")

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# 自定义 DashScope 嵌入类
class DashScopeEmbedding:
    def __init__(self, api_key: str, model: str = None, dimensions: int = None):
        dashscope.api_key = api_key
        self.model = model or os.getenv("QWEN_EMBEDDING_MODEL", "text-embedding-v3")
        # v3/v4 支持 dimensions 参数，v2 不支持（会被忽略）
        default_dim = 1024 if "v3" in self.model else (1536 if "v4" in self.model else 1536)
        self.dimensions = dimensions or default_dim
        
    def get_text_embedding(self, text: str):
        """获取文本嵌入向量"""
        try:
            response = dashscope.TextEmbedding.call(
                model=self.model,
                input=text,
                dimensions=self.dimensions
            )
            
            if response.status_code == 200:
                embedding = response.output['embeddings'][0]['embedding']
                return embedding
            else:
                logger.error(f"DashScope embedding request failed: {response.code}, {response.message}")
                raise Exception(f"DashScope API error: {response.message}")
        except Exception as e:
            logger.error(f"Error getting embedding from DashScope: {e}")
            raise
    
    def get_text_embeddings(self, texts: List[str]):
        """批量获取文本嵌入向量"""
        embeddings = []
        for text in texts:
            embedding = self.get_text_embedding(text)
            embeddings.append(embedding)
        return embeddings


# 初始化 FastAPI
app = FastAPI(title="TCM RAG Service", version="2.0.0", description="支持混合检索的中医古籍检索服务")

# 全局变量
index: Optional[VectorStoreIndex] = None
db_conn: Optional[sqlite3.Connection] = None
hybrid_retriever: Optional[HybridRetriever] = None

# 配置路径
BASE_DIR = Path(__file__).parent.parent.parent

# 根据嵌入模型 provider 选择独立的存储路径，与 index_builder.py 保持一致
_embedding_provider = os.getenv("EMBEDDING_PROVIDER", "qwen").lower()
_provider_suffix = _embedding_provider
CHROMA_PATH = BASE_DIR / "storage" / f"chroma_{_provider_suffix}"
METADATA_DB_PATH = BASE_DIR / "storage" / f"metadata_{_provider_suffix}.db"
logger.info(f"当前嵌入模型: {_embedding_provider}, ChromaDB路径: {CHROMA_PATH}, 元数据DB: {METADATA_DB_PATH}")


class RetrieveRequest(BaseModel):
    """检索请求"""
    query: str = Field(..., description="用户查询")
    intent: str = Field(default="theory", description="意图类型: formula/symptom/theory/diagnosis")
    top_k: int = Field(default=5, description="返回结果数量")
    filters: Optional[Dict[str, str]] = Field(default=None, description="元数据过滤条件")
    retrieval_mode: str = Field(default="hybrid", description="检索模式: bm25/vector/hybrid")
    rrf_k: int = Field(default=60, description="RRF融合参数")
    bm25_weight: float = Field(default=0.5, description="BM25权重")
    vector_weight: float = Field(default=0.5, description="向量检索权重")


class RetrieveResult(BaseModel):
    """单个检索结果"""
    text: str = Field(..., description="古籍原文片段")
    book_name: str = Field(..., description="书名")
    chapter: Optional[str] = Field(default=None, description="章节")
    dynasty: Optional[str] = Field(default=None, description="朝代")
    score: float = Field(..., description="相似度分数")
    source: str = Field(default="hybrid", description="检索来源: bm25/vector/hybrid")


class RetrieveResponse(BaseModel):
    """检索响应"""
    results: List[RetrieveResult] = Field(..., description="检索结果列表")
    total: int = Field(..., description="结果总数")
    retrieval_mode: str = Field(..., description="使用的检索模式")


def init_embedding_model():
    """初始化嵌入模型（带兜底机制）"""
    embedding_provider = os.getenv("EMBEDDING_PROVIDER", "huggingface").lower()
    embed_model = None
    last_error = None

    if embedding_provider == "openai":
        logger.info("尝试使用 OpenAI 嵌入模型")
        openai_api_key = os.getenv("OPENAI_API_KEY")
        openai_api_base = os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")
        openai_embedding_model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")  # 使用1536维度模型

        if openai_api_key:
            try:
                embed_model = OpenAIEmbedding(
                    model=openai_embedding_model,
                    api_key=openai_api_key,
                    api_base=openai_api_base
                )
                # 测试模型是否可用
                test_embedding = embed_model.get_text_embedding("测试")
                logger.info(f"✓ OpenAI 嵌入模型初始化成功: {openai_embedding_model}")
            except Exception as e:
                last_error = e
                logger.warning(f"OpenAI 嵌入模型初始化失败: {e}")
                embed_model = None
        else:
            logger.warning("未设置 OPENAI_API_KEY")

    elif embedding_provider == "qwen":
        logger.info("尝试使用 Qwen 嵌入模型")
        qwen_api_key = os.getenv("QWEN_API_KEY")
        
        if qwen_api_key:
            try:
                # 使用自定义的 DashScope 嵌入类
                from llama_index.core.embeddings import BaseEmbedding
                from llama_index.core.bridge.pydantic import PrivateAttr
                
                _qwen_embed_model = os.getenv("QWEN_EMBEDDING_MODEL", "text-embedding-v3")
                _qwen_dim = 1024 if "v3" in _qwen_embed_model else (1536 if "v4" in _qwen_embed_model else 1536)
                
                class QwenEmbedding(BaseEmbedding):
                    _dashscope_embedding: DashScopeEmbedding = PrivateAttr()
                    
                    def __init__(self, api_key: str):
                        super().__init__()
                        self._dashscope_embedding = DashScopeEmbedding(api_key=api_key, model=_qwen_embed_model, dimensions=_qwen_dim)
                        
                    def _get_query_embedding(self, query: str):
                        return self._dashscope_embedding.get_text_embedding(query)
                        
                    def _get_text_embedding(self, text: str):
                        return self._dashscope_embedding.get_text_embedding(text)
                        
                    def _get_text_embeddings(self, texts: List[str]):
                        return self._dashscope_embedding.get_text_embeddings(texts)
                        
                    async def _aget_query_embedding(self, query: str):
                        return self._dashscope_embedding.get_text_embedding(query)
                        
                    async def _aget_text_embedding(self, text: str):
                        return self._dashscope_embedding.get_text_embedding(text)
                        
                    async def _aget_text_embeddings(self, texts: List[str]):
                        return self._dashscope_embedding.get_text_embeddings(texts)
                
                embed_model = QwenEmbedding(api_key=qwen_api_key)
                # 测试模型是否可用
                test_embedding = embed_model.get_text_embedding("测试")
                logger.info(f"✓ Qwen 嵌入模型初始化成功: {_qwen_embed_model} (via DashScope API)")
            except Exception as e:
                last_error = e
                logger.warning(f"Qwen 嵌入模型初始化失败: {e}")
                embed_model = None
        else:
            logger.warning("未设置 QWEN_API_KEY")

    # 如果指定了 OpenAI 或 Qwen 但都失败了，或者配置为使用 HuggingFace，则使用本地模型
    if embed_model is None:
        if HuggingFaceEmbedding is not None:
            logger.info("使用 HuggingFace 嵌入模型: BAAI/bge-m3")
            # 直接使用本地模型 snapshot 路径（支持本地和 Docker 环境）
            # 优先使用用户指定的 ModelScope 本地缓存路径
            user_modelscope_path = "/Users/hxy/.cache/modelscope/hub/models/BAAI/bge-m3"
            local_snapshot_path = str(BASE_DIR / "models" / "models--BAAI--bge-m3" / "snapshots" / "5617a9f61b028005a4858fdac845db406aefb181")
            docker_snapshot_path = "/app/models/models--BAAI--bge-m3/snapshots/5617a9f61b028005a4858fdac845db406aefb181"
            
            if os.path.exists(user_modelscope_path):
                snapshot_path = user_modelscope_path
            elif os.path.exists(local_snapshot_path):
                snapshot_path = local_snapshot_path
            else:
                snapshot_path = docker_snapshot_path
            
            if os.path.exists(snapshot_path):
                logger.info(f"使用本地模型: {snapshot_path}")
                embed_model = HuggingFaceEmbedding(
                    model_name=snapshot_path,
                    cache_folder=str(BASE_DIR / "models"),
                    trust_remote_code=True,
                    local_files_only=True
                )
            else:
                logger.info("本地模型不存在，从 HuggingFace 下载")
                # 检查是否设置了跳过下载的环境变量，以避免在网络受限环境下重复尝试下载
                skip_hf_download = os.getenv("SKIP_HF_DOWNLOAD", "false").lower() == "true"
                if skip_hf_download:
                    logger.warning("跳过 HuggingFace 模型下载，使用最小化配置")
                    # 使用一个简单的替代方案，避免下载
                    embed_model = HuggingFaceEmbedding(
                        model_name="BAAI/bge-m3",
                        cache_folder=str(BASE_DIR / "models"),
                        trust_remote_code=True,
                        local_files_only=True
                    )
                else:
                    embed_model = HuggingFaceEmbedding(
                        model_name="BAAI/bge-m3",
                        cache_folder=str(BASE_DIR / "models"),
                        trust_remote_code=True,
                        local_files_only=True
                    )
            logger.info("✓ HuggingFace 嵌入模型初始化成功")
        else:
            logger.error("HuggingFaceEmbedding导入失败，无法使用本地模型")
            raise Exception("无法初始化任何嵌入模型，请检查环境配置")

    # 设置全局配置
    Settings.embed_model = embed_model
    Settings.chunk_size = 512
    Settings.chunk_overlap = 50

    return embed_model


def init_vector_store():
    """初始化向量存储"""
    global index

    logger.info(f"初始化向量存储: {CHROMA_PATH}")

    # 确保目录存在
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)

    # 初始化 ChromaDB
    chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))

    # 获取或创建集合
    try:
        chroma_collection = chroma_client.get_collection("tcm_books")
        logger.info("加载现有向量集合")
    except Exception:
        logger.warning("向量集合不存在，需要先构建索引")
        chroma_collection = chroma_client.create_collection("tcm_books")

    # 创建向量存储
    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    # 创建索引
    try:
        index = VectorStoreIndex.from_vector_store(
            vector_store=vector_store,
            storage_context=storage_context
        )
        logger.info("向量索引加载成功")
    except Exception as e:
        logger.error(f"向量索引加载失败: {e}")
        index = None


def init_hybrid_retriever():
    """初始化混合检索器"""
    global hybrid_retriever

    logger.info("初始化混合检索器...")

    try:
        # 从ChromaDB加载文档用于BM25索引
        chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        corpus, metadata_list, ids = build_bm25_index_from_chroma(chroma_client, "tcm_books")

        if not corpus:
            logger.warning("没有找到文档，跳过BM25索引构建")
            hybrid_retriever = None
            return

        # 创建向量检索器
        vector_retriever = None
        if index is not None:
            vector_retriever = VectorIndexRetriever(
                index=index,
                similarity_top_k=20  # 为融合准备更多候选
            )

        # 初始化混合检索器
        hybrid_retriever = HybridRetriever()
        hybrid_retriever.initialize(
            corpus=corpus,
            metadata_list=metadata_list,
            vector_retriever=vector_retriever,
            ids=ids
        )

        logger.info("✓ 混合检索器初始化成功")
    except Exception as e:
        logger.error(f"混合检索器初始化失败: {e}")
        hybrid_retriever = None


def init_metadata_db():
    """初始化元数据数据库连接"""
    global db_conn

    logger.info(f"连接元数据数据库: {METADATA_DB_PATH}")

    # 确保目录存在
    METADATA_DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 连接数据库
    db_conn = sqlite3.connect(str(METADATA_DB_PATH), check_same_thread=False)
    db_conn.row_factory = sqlite3.Row

    # 创建表（如果不存在）
    db_conn.execute("""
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
    db_conn.commit()

    logger.info("元数据数据库初始化完成")


@app.on_event("startup")
async def startup_event():
    """服务启动时初始化"""
    logger.info("RAG 服务启动中...")

    try:
        # 初始化嵌入模型
        init_embedding_model()

        # 初始化向量存储
        init_vector_store()

        # 初始化混合检索器
        init_hybrid_retriever()

        # 初始化元数据数据库
        init_metadata_db()

        logger.info("RAG 服务启动完成")
    except Exception as e:
        logger.error(f"RAG 服务启动失败: {e}")
        raise


@app.on_event("shutdown")
async def shutdown_event():
    """服务关闭时清理"""
    global db_conn

    if db_conn:
        db_conn.close()
        logger.info("数据库连接已关闭")


@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "index_loaded": index is not None,
        "db_connected": db_conn is not None,
        "hybrid_retriever_ready": hybrid_retriever is not None
    }


@app.post("/retrieve", response_model=RetrieveResponse)
async def retrieve(request: RetrieveRequest):
    """
    检索古籍相关内容（支持混合检索）

    Args:
        request: 检索请求

    Returns:
        检索结果列表
    """
    if index is None:
        raise HTTPException(
            status_code=503,
            detail="向量索引未加载，请先运行索引构建脚本"
        )

    if db_conn is None:
        raise HTTPException(
            status_code=503,
            detail="元数据数据库未连接"
        )

    try:
        logger.info(f"检索请求: query={request.query}, intent={request.intent}, "
                    f"top_k={request.top_k}, mode={request.retrieval_mode}")

        # 根据检索模式执行检索
        if request.retrieval_mode == "hybrid" and hybrid_retriever is not None:
            # 使用混合检索器
            results = hybrid_retriever.retrieve(
                query=request.query,
                top_k=request.top_k,
                retrieval_mode=request.retrieval_mode,
                rrf_k=request.rrf_k,
                bm25_weight=request.bm25_weight,
                vector_weight=request.vector_weight
            )

            # 构建响应结果
            retrieve_results = []
            for res in results:
                book_name = res["metadata"].get("book_name", "未知")
                chapter = res["metadata"].get("chapter")
                dynasty = res["metadata"].get("dynasty")

                retrieve_results.append(RetrieveResult(
                    text=res["text"],
                    book_name=book_name,
                    chapter=chapter,
                    dynasty=dynasty,
                    score=res["score"],
                    source=res["source"]
                ))

        else:
            # 使用传统向量检索或BM25检索
            # 创建向量检索器
            retriever = VectorIndexRetriever(
                index=index,
                similarity_top_k=request.top_k
            )

            # 执行检索
            nodes = retriever.retrieve(request.query)

            # 构建结果
            retrieve_results = []
            for node in nodes:
                # 优先从 node.metadata 中获取书籍信息
                node_metadata = node.node.metadata if hasattr(node, 'node') else node.metadata

                # 尝试从 node 的 metadata 中获取信息
                book_name = node_metadata.get("book_name")
                chapter = node_metadata.get("chapter")
                dynasty = node_metadata.get("dynasty")

                # 如果 metadata 中没有信息，再尝试从数据库查询
                if not book_name or book_name == "未知":
                    chunk_id = node.node_id
                    cursor = db_conn.execute(
                        "SELECT book_name, chapter, dynasty FROM book_metadata WHERE chunk_id = ?",
                        (chunk_id,)
                    )
                    row = cursor.fetchone()

                    if row:
                        book_name = row["book_name"]
                        chapter = row["chapter"]
                        dynasty = row["dynasty"]
                    else:
                        book_name = book_name or "未知"

                retrieve_results.append(RetrieveResult(
                    text=node.text,
                    book_name=book_name or "未知",
                    chapter=chapter,
                    dynasty=dynasty,
                    score=node.score if hasattr(node, 'score') else 0.0,
                    source="vector" if request.retrieval_mode == "vector" else "bm25"
                ))

        logger.info(f"检索完成，返回 {len(retrieve_results)} 条结果")

        return RetrieveResponse(
            results=retrieve_results,
            total=len(retrieve_results),
            retrieval_mode=request.retrieval_mode
        )

    except Exception as e:
        logger.error(f"检索失败: {e}")
        raise HTTPException(status_code=500, detail=f"检索失败: {str(e)}")


@app.get("/stats")
async def get_stats():
    """获取统计信息"""
    try:
        chunk_count = 0
        book_count = 0

        try:
            chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))
            chroma_collection = chroma_client.get_collection("tcm_books")
            chunk_count = chroma_collection.count()

            if chunk_count > 0:
                all_metadatas = chroma_collection.get(limit=100000, include=["metadatas"])
                if all_metadatas and "metadatas" in all_metadatas:
                    book_names = set()
                    for meta in all_metadatas["metadatas"]:
                        if meta and "book_name" in meta:
                            book_names.add(meta["book_name"])
                    book_count = len(book_names)
        except Exception as e:
            logger.warning(f"从 ChromaDB 统计失败: {e}")

        return {
            "total_books": book_count,
            "total_chunks": chunk_count,
            "index_loaded": True,
            "hybrid_retriever_ready": hybrid_retriever is not None
        }
    except Exception as e:
        logger.error(f"获取统计信息失败: {e}")
        return {
            "total_books": 0,
            "total_chunks": 0,
            "index_loaded": False,
            "hybrid_retriever_ready": False
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)