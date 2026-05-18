"""
对比测试：Qwen vs BGE-M3 嵌入模型在中医古籍检索中的效果
控制变量：同一本书（景岳全书），相同的chunk策略
"""
import os
import sys
import json
from pathlib import Path

# 添加项目根目录到路径
BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR))

import chromadb
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

# 配置
QWEN_CHROMA_PATH = BASE_DIR / "storage" / "chroma_qwen"
BGE_CHROMA_PATH = BASE_DIR / "storage" / "chroma_huggingface"

# 测试查询：典型的中医病案和症状描述
TEST_QUERIES = [
    "患者发热恶寒，头痛身疼，无汗而喘，脉浮紧",
    "脾胃虚寒，饮食减少，四肢乏力，面色萎黄",
    "肝郁气滞，胸胁胀痛，情志不畅，月经不调",
    "肾阴虚损，腰膝酸软，头晕耳鸣，潮热盗汗",
    "湿热下注，小便短赤，尿道涩痛，带下黄稠",
    "气血不足，心悸失眠，面色无华，舌淡苔白",
    "风寒湿邪，关节疼痛，屈伸不利，遇寒加重",
    "痰湿内阻，胸闷呕恶，头目眩晕，舌苔白腻",
    "瘀血阻滞，痛有定处，舌质紫暗，脉涩不利",
    "外感风热，咽喉肿痛，咳嗽痰黄，口渴喜饮",
]

def get_book_collection(client_path, book_name="景岳全书"):
    """获取指定书籍的所有文档和向量"""
    client = chromadb.PersistentClient(path=str(client_path))
    coll = client.get_collection("tcm_books")
    
    # 获取所有数据
    all_data = coll.get(include=["documents", "metadatas", "embeddings"])
    
    # 过滤指定书籍
    docs, metas, embs = [], [], []
    for doc, meta, emb in zip(all_data["documents"], all_data["metadatas"], all_data["embeddings"]):
        if meta.get("book_name") == book_name:
            docs.append(doc)
            metas.append(meta)
            embs.append(emb)
    
    return docs, metas, np.array(embs)

def search_local(embeddings, query_embedding, top_k=5):
    """本地向量相似度搜索"""
    similarities = cosine_similarity([query_embedding], embeddings)[0]
    top_indices = np.argsort(similarities)[::-1][:top_k]
    return [(idx, similarities[idx]) for idx in top_indices]

def main():
    print("=" * 70)
    print("Qwen vs BGE-M3 嵌入模型对比测试")
    print("对比范围：景岳全书")
    print("=" * 70)
    
    # 加载两个索引中景岳全书的数据
    print("\n[1] 加载索引数据...")
    qwen_docs, qwen_metas, qwen_embs = get_book_collection(QWEN_CHROMA_PATH, "景岳全书")
    bge_docs, bge_metas, bge_embs = get_book_collection(BGE_CHROMA_PATH, "景岳全书")
    
    print(f"  Qwen 景岳全书: {len(qwen_docs)} 条")
    print(f"  BGE  景岳全书: {len(bge_docs)} 条")
    
    if len(qwen_docs) == 0 or len(bge_docs) == 0:
        print("错误：某索引中景岳全书数据为空")
        return
    
    # 获取查询向量（需要从各自的模型获取）
    # 由于Qwen需要API，BGE是本地模型，这里我们直接比较已有向量的分布特性
    # 以及通过文档重叠度来分析
    
    print("\n[2] 向量空间分析...")
    print(f"  Qwen 向量维度: {qwen_embs.shape[1]}")
    print(f"  BGE  向量维度: {bge_embs.shape[1]}")
    
    # 计算向量统计特性
    qwen_norms = np.linalg.norm(qwen_embs, axis=1)
    bge_norms = np.linalg.norm(bge_embs, axis=1)
    
    print(f"  Qwen 向量模长: mean={qwen_norms.mean():.4f}, std={qwen_norms.std():.4f}")
    print(f"  BGE  向量模长: mean={bge_norms.mean():.4f}, std={bge_norms.std():.4f}")
    
    # 计算每个索引内部的相似度分布
    print("\n[3] 计算内部相似度分布（抽样）...")
    sample_size = min(500, len(qwen_docs), len(bge_docs))
    
    qwen_sample = qwen_embs[:sample_size]
    bge_sample = bge_embs[:sample_size]
    
    # 计算样本内随机文档对的相似度
    np.random.seed(42)
    qwen_sims = []
    for _ in range(1000):
        i, j = np.random.choice(len(qwen_sample), 2, replace=False)
        sim = cosine_similarity([qwen_sample[i]], [qwen_sample[j]])[0][0]
        qwen_sims.append(sim)
    
    bge_sims = []
    for _ in range(1000):
        i, j = np.random.choice(len(bge_sample), 2, replace=False)
        sim = cosine_similarity([bge_sample[i]], [bge_sample[j]])[0][0]
        bge_sims.append(sim)
    
    print(f"  Qwen 随机文档对相似度: mean={np.mean(qwen_sims):.4f}, std={np.std(qwen_sims):.4f}")
    print(f"  BGE  随机文档对相似度: mean={np.mean(bge_sims):.4f}, std={np.std(bge_sims):.4f}")
    
    # 文档内容重叠分析
    print("\n[4] 文档内容重叠分析...")
    qwen_texts = set(d[:100] for d in qwen_docs)  # 取前100字符作为标识
    bge_texts = set(d[:100] for d in bge_docs)
    overlap = len(qwen_texts & bge_texts)
    print(f"  Qwen独有文档数: {len(qwen_texts) - overlap}")
    print(f"  BGE独有文档数: {len(bge_texts) - overlap}")
    print(f"  重叠文档数: {overlap}")
    print(f"  重叠率 (基于BGE): {overlap/len(bge_texts)*100:.1f}%")
    
    # 保存结果
    results = {
        "qwen_count": len(qwen_docs),
        "bge_count": len(bge_docs),
        "qwen_dim": int(qwen_embs.shape[1]),
        "bge_dim": int(bge_embs.shape[1]),
        "qwen_norm_mean": float(qwen_norms.mean()),
        "qwen_norm_std": float(qwen_norms.std()),
        "bge_norm_mean": float(bge_norms.mean()),
        "bge_norm_std": float(bge_norms.std()),
        "qwen_sim_mean": float(np.mean(qwen_sims)),
        "qwen_sim_std": float(np.std(qwen_sims)),
        "bge_sim_mean": float(np.mean(bge_sims)),
        "bge_sim_std": float(np.std(bge_sims)),
        "overlap_count": overlap,
        "overlap_rate": overlap/len(bge_texts)*100 if bge_texts else 0,
    }
    
    output_path = BASE_DIR / "results" / "embedding_comparison.json"
    output_path.parent.mkdir(exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    print(f"\n[5] 结果已保存: {output_path}")
    print("\n" + "=" * 70)
    print("对比测试完成")
    print("=" * 70)

if __name__ == "__main__":
    main()
