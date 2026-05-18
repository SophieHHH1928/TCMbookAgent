"""
混合检索模块 - BM25 + Vector + RRF融合

支持：
1. BM25检索（基于词频的传统检索）
2. 向量检索（基于语义的深度学习检索）
3. RRF融合（Reciprocal Rank Fusion，将两种检索结果融合）
"""

import os
import math
from typing import List, Dict, Tuple, Optional, Any
from collections import OrderedDict
import logging

logger = logging.getLogger(__name__)

try:
    from rank_bm25 import BM25Okapi
    import jieba
except ImportError:
    logger.warning("rank_bm25 或 jieba 未安装，BM25检索功能将不可用")
    BM25Okapi = None
    jieba = None


class BM25Retriever:
    """BM25检索器"""

    def __init__(self):
        self.bm25 = None
        self.corpus = []
        self.metadata_list = []
        self.is_initialized = False

    def initialize(self, corpus: List[str], metadata_list: List[Dict]):
        """
        初始化BM25检索器

        Args:
            corpus: 文档文本列表
            metadata_list: 文档元数据列表
        """
        if BM25Okapi is None or jieba is None:
            logger.error("BM25依赖未安装，请先安装: pip install rank_bm25 jieba")
            return

        self.corpus = corpus
        self.metadata_list = metadata_list

        # 使用jieba进行中文分词
        tokenized_corpus = [list(jieba.cut(doc)) for doc in corpus]
        self.bm25 = BM25Okapi(tokenized_corpus)
        self.is_initialized = True
        logger.info(f"BM25检索器初始化完成，共 {len(corpus)} 个文档")

    def retrieve(self, query: str, top_k: int = 5) -> List[Tuple[int, float]]:
        """
        执行BM25检索

        Args:
            query: 查询文本
            top_k: 返回数量

        Returns:
            [(文档索引, BM25分数), ...]
        """
        if not self.is_initialized:
            logger.warning("BM25检索器未初始化")
            return []

        # 对查询进行分词
        tokenized_query = list(jieba.cut(query))
        
        # 获取BM25分数
        scores = self.bm25.get_scores(tokenized_query)
        
        # 获取top_k结果
        results = []
        for idx in scores.argsort()[-top_k:][::-1]:
            results.append((idx, float(scores[idx])))
        
        return results


def reciprocal_rank_fusion(
    bm25_results: List[Tuple[int, float]],
    vector_results: List[Tuple[int, float]],
    k: int = 60,
    bm25_weight: float = 0.5,
    vector_weight: float = 0.5
) -> List[Tuple[int, float]]:
    """
    RRF（Reciprocal Rank Fusion）融合算法

    Args:
        bm25_results: BM25检索结果 [(文档索引, 分数), ...]
        vector_results: 向量检索结果 [(文档索引, 分数), ...]
        k: RRF参数，通常设为60
        bm25_weight: BM25权重
        vector_weight: 向量检索权重

    Returns:
        融合后的结果 [(文档索引, 融合分数), ...]
    """
    # 创建排名字典
    bm25_ranks = {idx: i + 1 for i, (idx, _) in enumerate(bm25_results)}
    vector_ranks = {idx: i + 1 for i, (idx, _) in enumerate(vector_results)}

    # 收集所有文档索引
    all_indices = set(bm25_ranks.keys()).union(set(vector_ranks.keys()))

    # 计算融合分数
    fused_scores = {}
    for idx in all_indices:
        bm25_rank = bm25_ranks.get(idx, float('inf'))
        vector_rank = vector_ranks.get(idx, float('inf'))

        # RRF公式
        bm25_score = bm25_weight * (1.0 / (k + bm25_rank)) if bm25_rank != float('inf') else 0
        vector_score = vector_weight * (1.0 / (k + vector_rank)) if vector_rank != float('inf') else 0

        fused_scores[idx] = bm25_score + vector_score

    # 按分数排序
    sorted_results = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)
    return sorted_results


class HybridRetriever:
    """混合检索器 - 整合BM25和向量检索"""

    def __init__(self):
        self.bm25_retriever = BM25Retriever()
        self.vector_retriever = None
        self.corpus = []
        self.metadata_list = []
        self.node_id_to_idx = {}  # node_id -> corpus索引映射

    def initialize(
        self,
        corpus: List[str],
        metadata_list: List[Dict],
        vector_retriever=None,
        ids: List[str] = None
    ):
        """
        初始化混合检索器

        Args:
            corpus: 文档文本列表
            metadata_list: 文档元数据列表
            vector_retriever: 向量检索器实例
            ids: ChromaDB文档ID列表，用于建立node_id到corpus索引的映射
        """
        self.corpus = corpus
        self.metadata_list = metadata_list
        self.vector_retriever = vector_retriever

        # 建立node_id到corpus索引的映射
        if ids and len(ids) == len(corpus):
            self.node_id_to_idx = {doc_id: i for i, doc_id in enumerate(ids)}
        else:
            self.node_id_to_idx = {}

        # 初始化BM25检索器
        self.bm25_retriever.initialize(corpus, metadata_list)

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        retrieval_mode: str = "hybrid",  # "bm25", "vector", "hybrid"
        rrf_k: int = 60,
        bm25_weight: float = 0.5,
        vector_weight: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        执行混合检索

        Args:
            query: 查询文本
            top_k: 返回数量
            retrieval_mode: 检索模式: "bm25", "vector", "hybrid"
            rrf_k: RRF参数
            bm25_weight: BM25权重
            vector_weight: 向量检索权重

        Returns:
            检索结果列表，每个结果包含:
            - text: 文档文本
            - metadata: 文档元数据
            - score: 融合分数
            - source: 来源 ("bm25", "vector", "hybrid")
        """
        results = []

        if retrieval_mode == "bm25":
            # 仅使用BM25检索
            bm25_results = self.bm25_retriever.retrieve(query, top_k)
            for idx, score in bm25_results:
                results.append({
                    "text": self.corpus[idx],
                    "metadata": self.metadata_list[idx],
                    "score": score,
                    "source": "bm25"
                })

        elif retrieval_mode == "vector":
            # 仅使用向量检索
            if self.vector_retriever is None:
                logger.error("向量检索器未设置")
                return []

            vector_nodes = self.vector_retriever.retrieve(query)
            for node in vector_nodes:
                results.append({
                    "text": node.text,
                    "metadata": node.metadata if hasattr(node, 'metadata') else {},
                    "score": node.score if hasattr(node, 'score') else 0.0,
                    "source": "vector"
                })

        elif retrieval_mode == "hybrid":
            # 混合检索 + RRF融合
            bm25_results = self.bm25_retriever.retrieve(query, top_k=top_k * 3)
            
            if self.vector_retriever is None:
                # 如果没有向量检索器，仅返回BM25结果
                for idx, score in bm25_results[:top_k]:
                    results.append({
                        "text": self.corpus[idx],
                        "metadata": self.metadata_list[idx],
                        "score": score,
                        "source": "bm25"
                    })
                return results

            # 获取向量检索结果（retriever初始化时已设置similarity_top_k=20）
            vector_nodes = self.vector_retriever.retrieve(query)
            
            # 将向量结果转换为与BM25相同的格式 [(corpus索引, 分数), ...]
            vector_results = []
            for node in vector_nodes:
                node_id = node.node_id if hasattr(node, 'node_id') else None
                if node_id and node_id in self.node_id_to_idx:
                    corpus_idx = self.node_id_to_idx[node_id]
                    score = node.score if hasattr(node, 'score') else 0.0
                    vector_results.append((corpus_idx, score))

            # 使用RRF融合
            fused_results = reciprocal_rank_fusion(
                bm25_results,
                vector_results,
                k=rrf_k,
                bm25_weight=bm25_weight,
                vector_weight=vector_weight
            )

            # 获取前top_k结果
            used_indices = set()
            for idx, fused_score in fused_results[:top_k]:
                if 0 <= idx < len(self.corpus):
                    used_indices.add(idx)
                    results.append({
                        "text": self.corpus[idx],
                        "metadata": self.metadata_list[idx],
                        "score": fused_score,
                        "source": "hybrid"
                    })

            # 如果融合结果不足，补充BM25或向量结果
            if len(results) < top_k:
                # 从BM25结果中补充
                for idx, score in bm25_results:
                    if idx not in used_indices and 0 <= idx < len(self.corpus):
                        used_indices.add(idx)
                        results.append({
                            "text": self.corpus[idx],
                            "metadata": self.metadata_list[idx],
                            "score": score,
                            "source": "bm25"
                        })
                        if len(results) >= top_k:
                            break

        else:
            logger.error(f"未知的检索模式: {retrieval_mode}")
            return []

        return results


def build_bm25_index_from_chroma(chroma_client, collection_name: str = "tcm_books"):
    """
    从ChromaDB构建BM25索引

    Args:
        chroma_client: ChromaDB客户端
        collection_name: 集合名称

    Returns:
        (corpus, metadata_list, ids)
    """
    try:
        collection = chroma_client.get_collection(collection_name)
        all_data = collection.get(limit=100000, include=["documents", "metadatas"])
        
        corpus = all_data.get("documents", [])
        metadatas = all_data.get("metadatas", [])
        ids = all_data.get("ids", [])
        
        # 确保元数据是字典列表
        metadata_list = []
        for meta in metadatas:
            if isinstance(meta, dict):
                metadata_list.append(meta)
            else:
                metadata_list.append({})
        
        logger.info(f"从ChromaDB加载了 {len(corpus)} 个文档用于BM25索引")
        return corpus, metadata_list, ids
    
    except Exception as e:
        logger.error(f"从ChromaDB构建BM25索引失败: {e}")
        return [], [], []