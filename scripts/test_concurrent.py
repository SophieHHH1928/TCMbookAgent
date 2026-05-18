"""
并发压力测试
模拟多用户同时查询，测试翻译步骤在并发下的表现
"""
import os
import sys
import time
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict
import requests

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()

AGENT_URL = "http://localhost:8002"
RAG_URL = "http://localhost:8001"

# API 端点
ASK_ENDPOINT = "/ask"
HEALTH_ENDPOINT = "/health"

# 测试查询（混合类型）
TEST_QUERIES = [
    "四君子汤的组成",
    "什么是阴阳",
    "脉浮是什么意思",
    "太阳中风的症状",
    "桂枝汤治什么病",
    "脾胃虚弱怎么调理",
    "针灸有什么作用",
    "气血不足的表现",
    "伤寒论的主要观点",
    "肝主疏泄的含义"
]


def test_single_query(query: str, timeout: int = 60) -> Dict:
    """测试单次查询"""
    start = time.time()
    try:
        response = requests.post(
            f"{AGENT_URL}{ASK_ENDPOINT}",
            json={"query": query},
            timeout=timeout
        )
        elapsed = time.time() - start

        if response.status_code == 200:
            data = response.json()
            return {
                "query": query,
                "success": True,
                "status_code": response.status_code,
                "time": round(elapsed, 2),
                "intent": data.get("intent", "unknown"),
                "answer_length": len(data.get("answer", "")),
                "error": None
            }
        else:
            return {
                "query": query,
                "success": False,
                "status_code": response.status_code,
                "time": round(elapsed, 2),
                "intent": None,
                "answer_length": 0,
                "error": f"HTTP {response.status_code}"
            }
    except requests.exceptions.Timeout:
        return {
            "query": query,
            "success": False,
            "status_code": None,
            "time": timeout,
            "intent": None,
            "answer_length": 0,
            "error": "Timeout"
        }
    except Exception as e:
        return {
            "query": query,
            "success": False,
            "status_code": None,
            "time": round(time.time() - start, 2),
            "intent": None,
            "answer_length": 0,
            "error": str(e)[:100]
        }


def run_concurrent_test(num_users: int, queries_per_user: int = 1):
    """运行并发测试"""
    print(f"\n{'='*70}")
    print(f"并发压力测试: {num_users} 用户同时查询")
    print(f"{'='*70}")

    # 准备查询列表
    all_queries = []
    for i in range(num_users):
        query = TEST_QUERIES[i % len(TEST_QUERIES)]
        all_queries.append((i, query))

    results = []
    start_time = time.time()

    # 并发执行
    with ThreadPoolExecutor(max_workers=num_users) as executor:
        future_to_user = {
            executor.submit(test_single_query, query): (user_id, query)
            for user_id, query in all_queries
        }

        for future in as_completed(future_to_user):
            user_id, query = future_to_user[future]
            try:
                result = future.result()
                result["user_id"] = user_id
                results.append(result)
                status = "✓" if result["success"] else "✗"
                print(f"  用户 {user_id}: {status} {query[:20]}... ({result['time']}s)")
            except Exception as e:
                print(f"  用户 {user_id}: ✗ 异常: {e}")
                results.append({
                    "user_id": user_id,
                    "query": query,
                    "success": False,
                    "error": str(e)
                })

    total_time = time.time() - start_time

    # 统计
    success_count = sum(1 for r in results if r.get("success"))
    failed_count = len(results) - success_count
    avg_time = sum(r.get("time", 0) for r in results) / len(results) if results else 0
    max_time = max(r.get("time", 0) for r in results) if results else 0
    min_time = min(r.get("time", 0) for r in results) if results else 0

    print(f"\n{'-'*70}")
    print(f"测试结果统计:")
    print(f"  总查询数: {len(results)}")
    print(f"  成功: {success_count} ({success_count/len(results)*100:.1f}%)")
    print(f"  失败: {failed_count}")
    print(f"  总耗时: {total_time:.2f}s")
    print(f"  平均响应: {avg_time:.2f}s")
    print(f"  最快: {min_time:.2f}s")
    print(f"  最慢: {max_time:.2f}s")
    print(f"  吞吐量: {len(results)/total_time:.2f} 请求/秒")

    # 错误详情
    errors = [r for r in results if not r.get("success")]
    if errors:
        print(f"\n  错误详情:")
        for e in errors[:5]:
            print(f"    - 用户 {e.get('user_id')}: {e.get('error', 'Unknown')}")

    return {
        "num_users": num_users,
        "total_queries": len(results),
        "success_count": success_count,
        "failed_count": failed_count,
        "success_rate": success_count / len(results) if results else 0,
        "total_time": round(total_time, 2),
        "avg_time": round(avg_time, 2),
        "max_time": round(max_time, 2),
        "min_time": round(min_time, 2),
        "throughput": round(len(results) / total_time, 2) if total_time > 0 else 0,
        "results": results
    }


def main():
    """主函数"""
    print("=" * 70)
    print("TCMbookAgent 并发压力测试")
    print("=" * 70)

    # 检查服务状态
    print("\n检查服务状态...")
    try:
        rag_resp = requests.get(f"{RAG_URL}{HEALTH_ENDPOINT}", timeout=5)
        print(f"  RAG服务: {'✓ 正常' if rag_resp.status_code == 200 else '✗ 异常'}")
    except:
        print(f"  RAG服务: ✗ 无法连接 ({RAG_URL})")

    try:
        agent_resp = requests.get(f"{AGENT_URL}{HEALTH_ENDPOINT}", timeout=5)
        print(f"  Agent服务: {'✓ 正常' if agent_resp.status_code == 200 else '✗ 异常'}")
    except:
        print(f"  Agent服务: ✗ 无法连接 ({AGENT_URL})")
        print("\n⚠️ Agent服务未启动，请先启动服务:")
        print("  python services/agent/main.py")
        return

    # 运行不同并发级别的测试
    all_results = {}
    for num_users in [1, 3, 5]:
        result = run_concurrent_test(num_users)
        all_results[f"concurrent_{num_users}"] = result
        time.sleep(2)  # 间隔避免过载

    # 保存结果
    output_file = "results/concurrent_test.json"
    os.makedirs("results", exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"\n结果已保存: {output_file}")

    # 总结
    print(f"\n{'='*70}")
    print("并发测试总结")
    print(f"{'='*70}")
    print(f"{'并发数':<10} {'成功率':<10} {'平均耗时':<10} {'吞吐量':<10}")
    print(f"{'-'*40}")
    for key, result in all_results.items():
        concurrent = result["num_users"]
        success_rate = result["success_rate"] * 100
        avg_time = result["avg_time"]
        throughput = result["throughput"]
        print(f"{concurrent:<10} {success_rate:<10.1f}% {avg_time:<10.2f}s {throughput:<10.2f}")


if __name__ == "__main__":
    main()
