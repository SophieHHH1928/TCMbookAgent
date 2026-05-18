#!/usr/bin/env python3
"""
黄金测试集评估脚本
使用 30 个典型中医病案测试 RAG 服务，记录详细结果
支持切换检索模式（vector/hybrid）和别名映射开关
"""
import json
import time
import sys
import requests
from pathlib import Path
from datetime import datetime

# 配置
RAG_URL = "http://localhost:8001"
GOLDEN_SET_PATH = Path(__file__).parent.parent / "data" / "golden_test_set.json"
RESULTS_DIR = Path(__file__).parent.parent / "results"
TOP_K = 5  # 每次检索返回 top-5 结果

# 通过环境变量或命令行参数控制
RETRIEVAL_MODE = "vector"  # "vector" 或 "hybrid"
USE_ALIAS = True  # 是否启用书名别名映射

# 书名别名映射：同一系列/注释本包含原文内容，应视为命中
# key = 原始书名, value = 等价命中书名列表（含自身）
BOOK_ALIASES = {
    "伤寒论": ["伤寒论", "伤寒论类方", "伤寒悬解"],
    "黄帝内经素问": ["黄帝内经素问", "黄帝内经素问集注", "类经", "黄帝内经太素", "医经原旨"],
    "黄帝内经灵枢": ["黄帝内经灵枢集注", "类经", "黄帝内经太素", "医经原旨"],
    "黄帝内经灵枢集注": ["黄帝内经灵枢集注", "类经", "黄帝内经太素", "医经原旨"],
    "类经": ["类经", "黄帝内经素问", "黄帝内经素问集注", "黄帝内经灵枢集注", "黄帝内经太素", "医经原旨"],
}

def expand_expected_books(expected_books):
    """将期望书籍展开为包含别名的完整集合"""
    expanded = set()
    for book in expected_books:
        if book in BOOK_ALIASES:
            expanded.update(BOOK_ALIASES[book])
        else:
            expanded.add(book)
    return expanded

def load_golden_set():
    with open(GOLDEN_SET_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def query_rag(query, intent="theory", top_k=TOP_K, retrieval_mode=RETRIEVAL_MODE):
    """调用 RAG 服务检索"""
    try:
        payload = {
            "query": query,
            "intent": intent,
            "top_k": top_k,
            "retrieval_mode": retrieval_mode
        }
        resp = requests.post(
            f"{RAG_URL}/retrieve",
            json=payload,
            timeout=30
        )
        if resp.status_code == 200:
            return resp.json()
        else:
            return {"error": f"HTTP {resp.status_code}", "results": []}
    except Exception as e:
        return {"error": str(e), "results": []}

def evaluate_single(test_case, rag_response, use_alias=USE_ALIAS):
    """评估单条测试结果"""
    results = rag_response.get("results", [])
    
    # 1. 书籍命中率：期望书籍（含别名）在 top-K 结果中出现的比例
    expected_books_raw = set(test_case["expected_books"])
    if use_alias:
        expected_books = expand_expected_books(expected_books_raw)
    else:
        expected_books = expected_books_raw
    found_books = set()
    found_books_raw = set()  # 记录实际命中的原始期望书名
    for r in results:
        book = r.get("book_name", "")
        if book in expected_books:
            found_books.add(book)
            # 回溯：这个命中属于哪个原始期望书名
            if use_alias:
                for raw_book in expected_books_raw:
                    if book in (BOOK_ALIASES.get(raw_book, [raw_book])):
                        found_books_raw.add(raw_book)
            else:
                if book in expected_books_raw:
                    found_books_raw.add(book)
    book_hit = len(found_books_raw) / len(expected_books_raw) if expected_books_raw else 0
    
    # 2. 关键词覆盖率：期望关键词在检索文本中出现的比例
    expected_keywords = test_case["expected_keywords"]
    found_keywords = set()
    for r in results:
        text = r.get("text", "")
        for kw in expected_keywords:
            if kw in text:
                found_keywords.add(kw)
    keyword_coverage = len(found_keywords) / len(expected_keywords) if expected_keywords else 0
    
    # 3. Top-1 命中：第一条结果是否来自期望书籍（含别名）
    top1_hit = False
    if results:
        top1_hit = results[0].get("book_name") in expected_books
    
    # 4. Top-3 命中：前三条结果中是否有期望书籍（含别名）
    top3_hit = False
    for r in results[:3]:
        if r.get("book_name") in expected_books:
            top3_hit = True
            break
    
    # 5. 相似度分数统计
    scores = [r.get("score", 0) for r in results]
    avg_score = sum(scores) / len(scores) if scores else 0
    max_score = max(scores) if scores else 0
    min_score = min(scores) if scores else 0
    
    return {
        "book_hit_rate": round(book_hit, 3),
        "keyword_coverage": round(keyword_coverage, 3),
        "top1_hit": top1_hit,
        "top3_hit": top3_hit,
        "found_books": list(found_books),  # 实际命中的书名（含别名展开后的）
        "found_books_raw": list(found_books_raw),  # 命中的原始期望书名
        "expected_books_expanded": list(expected_books),  # 展开后的期望书名全集
        "found_keywords": list(found_keywords),
        "missed_keywords": [kw for kw in expected_keywords if kw not in found_keywords],
        "avg_score": round(avg_score, 4),
        "max_score": round(max_score, 4),
        "min_score": round(min_score, 4),
        "num_results": len(results)
    }

def run_evaluation(retrieval_mode=RETRIEVAL_MODE, use_alias=USE_ALIAS):
    golden_set = load_golden_set()
    
    print("=" * 70)
    print("TCM RAG 黄金测试集评估")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"测试用例数: {len(golden_set)}")
    print(f"Top-K: {TOP_K}")
    print(f"检索模式: {retrieval_mode}")
    print(f"别名映射: {'启用' if use_alias else '禁用'}")
    print("=" * 70)
    
    # 检查 RAG 服务
    try:
        health = requests.get(f"{RAG_URL}/health", timeout=5).json()
        stats = requests.get(f"{RAG_URL}/stats", timeout=5).json()
        print(f"\nRAG 服务状态: {health['status']}")
        print(f"索引状态: 已加载={health['index_loaded']}, DB={health['db_connected']}")
        print(f"古籍数量: {stats['total_books']}, 文档块: {stats['total_chunks']}")
    except Exception as e:
        print(f"❌ RAG 服务不可用: {e}")
        return
    
    all_results = []
    total_time = 0
    
    for i, tc in enumerate(golden_set):
        start_time = time.time()
        rag_resp = query_rag(tc["query"], tc["intent"], TOP_K, retrieval_mode=retrieval_mode)
        elapsed = time.time() - start_time
        total_time += elapsed
        
        eval_result = evaluate_single(tc, rag_resp, use_alias=use_alias)
        
        result = {
            "id": tc["id"],
            "query": tc["query"],
            "category": tc["category"],
            "intent": tc["intent"],
            "expected_books": tc["expected_books"],
            "expected_keywords": tc["expected_keywords"],
            "elapsed_sec": round(elapsed, 3),
            **eval_result
        }
        all_results.append(result)
        
        # 实时输出
        book_hit_icon = "✅" if eval_result["book_hit_rate"] >= 0.5 else "⚠️" if eval_result["book_hit_rate"] > 0 else "❌"
        kw_icon = "✅" if eval_result["keyword_coverage"] >= 0.5 else "⚠️" if eval_result["keyword_coverage"] > 0 else "❌"
        print(f"\n[{tc['id']:2d}/{len(golden_set)}] {tc['query']}")
        print(f"  书籍命中{book_hit_icon} {eval_result['book_hit_rate']:.0%} | 关键词覆盖{kw_icon} {eval_result['keyword_coverage']:.0%} | Top1={eval_result['top1_hit']} Top3={eval_result['top3_hit']} | {elapsed:.2f}s")
        # 显示别名命中详情
        alias_note = ""
        if eval_result["found_books"] != eval_result.get("found_books_raw", eval_result["found_books"]):
            alias_only = set(eval_result["found_books"]) - set(tc["expected_books"])
            if alias_only:
                alias_note = f" (别名命中: {list(alias_only)})"
        print(f"  命中书籍: {eval_result['found_books']}{alias_note} | 覆盖关键词: {eval_result['found_keywords']}")
        if eval_result["missed_keywords"]:
            print(f"  缺失关键词: {eval_result['missed_keywords']}")
        if rag_resp.get("error"):
            print(f"  ❌ 错误: {rag_resp['error']}")
    
    # ====== 汇总统计 ======
    print("\n" + "=" * 70)
    print("评估汇总")
    print("=" * 70)
    
    total = len(all_results)
    book_hits = [r["book_hit_rate"] for r in all_results]
    kw_coverages = [r["keyword_coverage"] for r in all_results]
    top1_hits = sum(1 for r in all_results if r["top1_hit"])
    top3_hits = sum(1 for r in all_results if r["top3_hit"])
    avg_scores = [r["avg_score"] for r in all_results]
    
    print(f"\n📊 整体指标:")
    print(f"  平均书籍命中率: {sum(book_hits)/total:.1%}")
    print(f"  平均关键词覆盖率: {sum(kw_coverages)/total:.1%}")
    print(f"  Top-1 命中率: {top1_hits}/{total} = {top1_hits/total:.1%}")
    print(f"  Top-3 命中率: {top3_hits}/{total} = {top3_hits/total:.1%}")
    print(f"  平均相似度: {sum(avg_scores)/total:.4f}")
    print(f"  平均检索耗时: {total_time/total:.2f}s")
    
    # 按类别统计
    print(f"\n📊 分类指标:")
    categories = {}
    for r in all_results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(r)
    
    for cat, items in sorted(categories.items()):
        n = len(items)
        cat_book = sum(r["book_hit_rate"] for r in items) / n
        cat_kw = sum(r["keyword_coverage"] for r in items) / n
        cat_top1 = sum(1 for r in items if r["top1_hit"]) / n
        cat_top3 = sum(1 for r in items if r["top3_hit"]) / n
        print(f"  {cat:6s} (n={n:2d}): 书籍命中={cat_book:.0%} 关键词覆盖={cat_kw:.0%} Top1={cat_top1:.0%} Top3={cat_top3:.0%}")
    
    # 失败案例
    failed = [r for r in all_results if r["book_hit_rate"] == 0]
    if failed:
        print(f"\n❌ 完全未命中书籍的用例 ({len(failed)}个):")
        for r in failed:
            print(f"  [{r['id']}] {r['query']} → 返回书籍: 无期望书籍")
    
    # 保存详细结果
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    alias_tag = "alias" if use_alias else "noalias"
    result_file = RESULTS_DIR / f"golden_eval_{retrieval_mode}_{alias_tag}_{timestamp}.json"
    
    report = {
        "timestamp": datetime.now().isoformat(),
        "config": {
            "rag_url": RAG_URL,
            "top_k": TOP_K,
            "num_test_cases": total,
            "retrieval_mode": retrieval_mode,
            "use_alias": use_alias,
            "embedding_model": "text-embedding-v3",
            "embedding_dim": 1024
        },
        "summary": {
            "avg_book_hit_rate": round(sum(book_hits)/total, 3),
            "avg_keyword_coverage": round(sum(kw_coverages)/total, 3),
            "top1_hit_rate": round(top1_hits/total, 3),
            "top3_hit_rate": round(top3_hits/total, 3),
            "avg_similarity_score": round(sum(avg_scores)/total, 4),
            "avg_latency_sec": round(total_time/total, 3)
        },
        "by_category": {
            cat: {
                "count": len(items),
                "avg_book_hit_rate": round(sum(r["book_hit_rate"] for r in items)/len(items), 3),
                "avg_keyword_coverage": round(sum(r["keyword_coverage"] for r in items)/len(items), 3),
                "top1_hit_rate": round(sum(1 for r in items if r["top1_hit"])/len(items), 3),
                "top3_hit_rate": round(sum(1 for r in items if r["top3_hit"])/len(items), 3)
            }
            for cat, items in categories.items()
        },
        "details": all_results
    }
    
    with open(result_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    print(f"\n📁 详细结果已保存: {result_file}")
    return report

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="TCM RAG Golden Test Evaluation")
    parser.add_argument("--mode", choices=["vector", "hybrid"], default="vector",
                        help="检索模式: vector 或 hybrid")
    parser.add_argument("--alias", action="store_true", default=True,
                        help="启用别名映射")
    parser.add_argument("--no-alias", action="store_false", dest="alias",
                        help="禁用别名映射")
    args = parser.parse_args()
    
    run_evaluation(retrieval_mode=args.mode, use_alias=args.alias)
