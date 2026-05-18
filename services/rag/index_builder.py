"""
索引构建脚本
从古籍文本文件构建 ChromaDB 向量索引和 SQLite 元数据
"""
import os
import re
import sqlite3
from pathlib import Path
from typing import List, Dict, Tuple
import logging
import warnings
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 忽略 Pydantic 的 validate_default 警告
warnings.filterwarnings("ignore", category=UserWarning, module="pydantic._internal._generate_schema")

import chromadb
from llama_index.core import Document, VectorStoreIndex, StorageContext, Settings
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.core.node_parser import SentenceSplitter
import dashscope
import os

# 只在需要时导入HuggingFaceEmbedding
HuggingFaceEmbedding = None
if os.getenv("EMBEDDING_PROVIDER", "huggingface").lower() == "huggingface":
    try:
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding
    except ImportError:
        logging.warning("HuggingFaceEmbedding导入失败，将使用Qwen模型")

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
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

# 配置路径
BASE_DIR = Path(__file__).parent.parent.parent  # 项目根目录
# 支持通过环境变量指定数据目录，默认使用 data/raw（核心古籍数据库）
_data_dir_env = os.getenv("TCM_DATA_DIR")
if _data_dir_env:
    DATA_DIR = Path(_data_dir_env)
else:
    DATA_DIR = BASE_DIR / "data" / "raw"  # 核心古籍文件目录（15个古籍）

# 根据嵌入模型 provider 选择独立的存储路径，避免不同模型生成的向量互相覆盖
# qwen → storage/chroma_qwen/ + metadata_qwen.db
# huggingface → storage/chroma_local/ + metadata_local.db
# openai → storage/chroma_openai/ + metadata_openai.db
_embedding_provider = os.getenv("EMBEDDING_PROVIDER", "qwen").lower()
_provider_suffix = _embedding_provider  # qwen / huggingface / openai
CHROMA_PATH = BASE_DIR / "storage" / f"chroma_{_provider_suffix}"
METADATA_DB_PATH = BASE_DIR / "storage" / f"metadata_{_provider_suffix}.db"
logger.info(f"当前嵌入模型: {_embedding_provider}, ChromaDB路径: {CHROMA_PATH}, 元数据DB: {METADATA_DB_PATH}")


def parse_book_metadata(content: str, filename: str) -> Dict[str, str]:
    """
    解析古籍元数据

    Args:
        content: 文件内容
        filename: 文件名

    Returns:
        元数据字典
    """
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
    """
    提取章节内容

    Args:
        content: 文件内容

    Returns:
        (章节名, 章节内容) 列表
    """
    chapters = []

    # 分割章节 - 支持 "内容：" 和 "属性：" 两种格式
    # 优先匹配 "内容："，如果没有则匹配 "属性："
    chapter_pattern = r'<篇名>(.*?)\n(?:内容|属性)[：:](.*?)(?=<篇名>|$)'
    matches = re.finditer(chapter_pattern, content, re.DOTALL)

    for match in matches:
        chapter_name = match.group(1).strip()
        chapter_content = match.group(2).strip()

        # 清理内容
        chapter_content = re.sub(r'<.*?>', '', chapter_content)  # 移除 XML 标签
        chapter_content = re.sub(r'\\x.*?\\x', '', chapter_content)  # 移除特殊标记
        chapter_content = re.sub(r'\s+', ' ', chapter_content)  # 规范化空白

        if chapter_content and len(chapter_content) > 50:  # 过滤太短的内容
            chapters.append((chapter_name, chapter_content))

    # 如果没有找到章节，尝试提取整体内容
    if not chapters:
        # 移除元数据部分 - 支持两种格式
        content_match = re.search(r'<目录>.*?(?:内容|属性)[：:](.*)', content, re.DOTALL)
        if content_match:
            main_content = content_match.group(1).strip()
            main_content = re.sub(r'<.*?>', '', main_content)
            main_content = re.sub(r'\\x.*?\\x', '', main_content)
            main_content = re.sub(r'\s+', ' ', main_content)

            if main_content and len(main_content) > 50:
                chapters.append(("正文", main_content))

    return chapters


def load_books(data_dir: Path) -> List[Document]:
    """
    加载所有古籍文件

    Args:
        data_dir: 数据目录

    Returns:
        Document 列表
    """
    documents = []
    book_metadata_list = []

    logger.info(f"开始加载古籍文件: {data_dir}")

    # 遍历所有 txt 文件
    txt_files = list(data_dir.glob("*.txt"))
    logger.info(f"找到 {len(txt_files)} 个古籍文件")

    for idx, file_path in enumerate(txt_files):
        try:
            # 尝试多种编码读取文件
            content = None
            for encoding in ['utf-8', 'gbk', 'gb2312', 'gb18030']:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        content = f.read()
                    break
                except UnicodeDecodeError:
                    continue

            if content is None:
                logger.error(f"文件 {file_path.name} 无法识别编码")
                continue

            # 解析元数据
            metadata = parse_book_metadata(content, file_path.name)

            # 提取章节
            chapters = extract_chapters(content)

            if not chapters:
                logger.warning(f"文件 {file_path.name} 没有提取到有效内容")
                continue

            # 为每个章节创建 Document
            for chapter_name, chapter_content in chapters:
                doc_metadata = {
                    "book_name": metadata["book_name"],
                    "chapter": chapter_name,
                    "dynasty": metadata["dynasty"],
                    "author": metadata["author"],
                    "year": metadata["year"]
                }

                doc = Document(
                    text=chapter_content,
                    metadata=doc_metadata
                )
                documents.append(doc)
                book_metadata_list.append(doc_metadata)

            if (idx + 1) % 50 == 0:
                logger.info(f"已加载 {idx + 1}/{len(txt_files)} 个文件")

        except Exception as e:
            logger.error(f"加载文件 {file_path.name} 失败: {e}")
            continue

    logger.info(f"加载完成，共 {len(documents)} 个文档片段")
    return documents, book_metadata_list


def build_index(documents: List[Document], book_metadata_list: List[Dict], force=False):
    """
    构建向量索引和元数据数据库

    Args:
        documents: 文档列表
        book_metadata_list: 元数据列表
        force: 是否强制重建（删除已有数据）
    """
    logger.info("开始构建向量索引...")

    # 确保目录存在
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    
    # 先初始化 ChromaDB 客户端检查已有数据
    chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    existing_count = 0
    try:
        existing_collection = chroma_client.get_collection("tcm_books")
        existing_count = existing_collection.count()
    except Exception:
        pass
    
    if existing_count > 0 and not force:
        logger.warning(f"⚠️  发现已有 {existing_count} 条向量记录")
        logger.warning(f"   集合路径: {CHROMA_PATH}")
        logger.warning("   如需强制重建，请设置环境变量 FORCE_REBUILD=1 或传入 force=True")
        logger.warning("   跳过构建，保留已有数据。")
        return
    
    if existing_count > 0 and force:
        logger.warning(f"⚠️  强制重建模式：将删除已有的 {existing_count} 条记录")
    METADATA_DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 初始化嵌入模型
    embedding_provider = os.getenv("EMBEDDING_PROVIDER", "huggingface").lower()

    if embedding_provider == "openai":
        logger.info("使用 OpenAI 嵌入模型: text-embedding-3-small")
        openai_api_key = os.getenv("OPENAI_API_KEY")
        openai_api_base = os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")
        openai_embedding_model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

        if not openai_api_key:
            raise ValueError("使用 OpenAI embeddings 需要设置 OPENAI_API_KEY")

        embed_model = OpenAIEmbedding(
            model=openai_embedding_model,
            api_key=openai_api_key,
            api_base=openai_api_base
        )
        logger.info(f"✓ OpenAI 嵌入模型初始化成功 ({openai_embedding_model})")
    elif embedding_provider == "qwen":
            _qwen_embed_model = os.getenv("QWEN_EMBEDDING_MODEL", "text-embedding-v3")
            # 根据模型自动选择默认维度
            _qwen_dim = 1024 if "v3" in _qwen_embed_model else (1536 if "v4" in _qwen_embed_model else 1536)
            logger.info(f"使用 Qwen 嵌入模型: {_qwen_embed_model} ({_qwen_dim} 维度)")
            qwen_api_key = os.getenv("QWEN_API_KEY")
            qwen_api_base = os.getenv("QWEN_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1")

            if not qwen_api_key:
                raise ValueError("使用 Qwen embeddings 需要设置 QWEN_API_KEY")

            # 使用自定义的 QwenEmbedding 类
            from llama_index.core.embeddings import BaseEmbedding
            from llama_index.core.bridge.pydantic import PrivateAttr
            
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
            logger.info(f"✓ Qwen 嵌入模型初始化成功 ({_qwen_embed_model}, {_qwen_dim} 维度)")
    else:
        logger.info("使用 HuggingFace 嵌入模型: BAAI/bge-m3")
        # 优先使用本地模型路径
        local_model_path = "/Users/hxy/.cache/modelscope/hub/models/BAAI/bge-m3"
        if os.path.exists(local_model_path):
            logger.info(f"使用本地模型: {local_model_path}")
            embed_model = HuggingFaceEmbedding(
                model_name=local_model_path,
                cache_folder=str(BASE_DIR / "models"),
                trust_remote_code=True
            )
        else:
            logger.info("本地模型不存在，从 HuggingFace 下载")
            embed_model = HuggingFaceEmbedding(
                model_name="BAAI/bge-m3",
                cache_folder=str(BASE_DIR / "models"),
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

    # 删除旧集合（如果存在且强制重建）
    try:
        chroma_client.delete_collection("tcm_books")
        if existing_count > 0:
            logger.info("✓ 已删除旧的向量集合")
    except Exception:
        pass

    # 创建新集合
    chroma_collection = chroma_client.create_collection("tcm_books")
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

    # 获取所有节点
    nodes = index.docstore.docs

    # 插入元数据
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

    # 统计信息
    logger.info(f"索引构建完成:")
    logger.info(f"  - 文档数: {len(documents)}")
    logger.info(f"  - 节点数: {len(nodes)}")


def main(force=None):
    """主函数
    
    Args:
        force: 是否强制重建。None 时从环境变量 FORCE_REBUILD 读取
    """
    if force is None:
        force = os.getenv("FORCE_REBUILD", "0").lower() in ("1", "true", "yes")
    
    logger.info("=" * 60)
    logger.info("TCM 古籍索引构建工具")
    logger.info("=" * 60)
    if force:
        logger.warning("⚠️  强制重建模式已开启")

    # 检查数据目录
    if not DATA_DIR.exists():
        logger.error(f"数据目录不存在: {DATA_DIR}")
        return

    # 加载古籍
    documents, book_metadata_list = load_books(DATA_DIR)

    if not documents:
        logger.error("没有加载到任何文档")
        return

    # 构建索引
    build_index(documents, book_metadata_list, force=force)

    logger.info("=" * 60)
    logger.info("索引构建完成！")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
