#!/usr/bin/env python3
"""
TCMbookAgent 性能测试脚本
包含：并发压力测试、响应时间基准、内存/CPU监控
"""
import json
import time
import statistics
import concurrent.futures
import psutil
import requests
from datetime import datetime
from pathlib import Path

# 配置
AGENT_URL = "http://localhost:8000"
RAG_URL = "http://localhost:8001"
RESULTS_DIR = Path(__file__).parent.parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

# 测试查询集
TEST_QUERIES = [
    "四君子汤治什么病？",
    "什么是脾主运化？",
    "舌苔厚腻是什么意思？",
    "风寒感冒怎么治疗？",
    "肾阴虚有什么症状？",
    "气血不足怎么调理？",
    "什么是六淫？",
    "肝郁气滞怎么调理？",
    "脾胃虚弱吃什么好？",
    "针灸治疗头痛的穴位？",
]

def get_process_info():
    """获取当前进程资源信息"""
    proc = psutil.Process()
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "memory_mb": proc.memory_info().rss / 1024 / 1024,
        "memory_percent": proc.memory_percent(),
    }

def benchmark_api(endpoint, method="GET", payload=None, iterations=10):
    """基准测试API响应时间"""
    times = []
    errors = 0

    for i in range(iterations):
        start = time.time()
        try:
            if method == "GET":
                resp = requests.get(endpoint, timeout=10)
            else:
                resp = requests.post(endpoint, json=payload, timeout=60)

            if resp.status_code == 200:
                times.append(time.time() - start)
            else:
                errors += 1
        except Exception:
            errors += 1

    if not times:
        return {"avg": 0, "min": 0, "max": 0, "median": 0, "p95": 0, "errors": errors}

    times.sort()
    p95_idx = int(len(times) * 0.95)

    return {
        "avg": statistics.mean(times),
        "min": min(times),
        "max": max(times),
        "median": statistics.median(times),
        "p95": times[min(p95_idx, len(times)-1)],
        "errors": errors,
        "success": len(times)
    }

def concurrent_test(endpoint, payload, concurrency_levels=[1, 5, 10, 20]):
    """并发压力测试"""
    results = []

    for concurrency in concurrency_levels:
        print(f"  测试并发数: {concurrency}...")

        def make_request(i):
            start = time.time()
            try:
                if payload:
                    resp = requests.post(endpoint, json=payload, timeout=60)
                else:
                    resp = requests.get(endpoint, timeout=10)
                return {
                    "status": resp.status_code,
                    "time": time.time() - start,
                    "success": resp.status_code == 200
                }
            except Exception as e:
                return {"status": 0, "time": time.time() - start, "success": False, "error": str(e)}

        start_all = time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [executor.submit(make_request, i) for i in range(concurrency)]
            responses = [f.result() for f in concurrent.futures.as_completed(futures)]
        total_time = time.time() - start_all

        success_count = sum(1 for r in responses if r["success"])
        times = [r["time"] for r in responses if r["success"]]

        results.append({
            "concurrency": concurrency,
            "total_requests": concurrency,
            "success": success_count,
            "failed": concurrency - success_count,
            "success_rate": success_count / concurrency * 100,
            "total_time": total_time,
            "avg_time": statistics.mean(times) if times else 0,
            "max_time": max(times) if times else 0,
            "throughput_rps": concurrency / total_time if total_time > 0 else 0,
        })

    return results

def test_rag_retrieval_performance():
    """测试RAG检索性能 - 不同top_k"""
    print("\n[RAG检索性能 - 不同Top-K]")
    results = []

    for top_k in [5, 10, 20, 50]:
        times = []
        for _ in range(5):
            start = time.time()
            try:
                resp = requests.post(f"{RAG_URL}/retrieve",
                    json={"query": "脾胃气虚", "top_k": top_k}, timeout=30)
                if resp.status_code == 200:
                    times.append(time.time() - start)
            except Exception:
                pass

        if times:
            results.append({
                "top_k": top_k,
                "avg_time": statistics.mean(times),
                "min_time": min(times),
                "max_time": max(times),
            })
            print(f"  Top-K={top_k}: avg={statistics.mean(times)*1000:.1f}ms")

    return results

def test_query_with_different_complexity():
    """测试不同复杂度查询的性能"""
    print("\n[查询复杂度对比]")
    queries = {
        "简单(短句)": "四君子汤",
        "中等(问句)": "四君子汤治什么病？",
        "复杂(多症状)": "患者发热恶寒，头痛身疼，无汗而喘，脉浮紧，这是什么病症？",
        "复杂(长描述)": "脾胃虚寒导致饮食减少，四肢乏力，面色萎黄，大便溏薄，舌淡苔白，脉细弱，应该如何调理和治疗？",
    }

    results = {}
    for name, query in queries.items():
        times = []
        for _ in range(3):
            start = time.time()
            try:
                resp = requests.post(f"{AGENT_URL}/ask", json={"query": query}, timeout=120)
                if resp.status_code == 200:
                    times.append(time.time() - start)
            except Exception:
                pass

        if times:
            results[name] = {
                "query_length": len(query),
                "avg_time": statistics.mean(times),
                "min_time": min(times),
                "max_time": max(times),
            }
            print(f"  {name} ({len(query)}字): avg={statistics.mean(times):.1f}s")

    return results

def monitor_during_test(test_func, duration=30):
    """在测试期间监控系统资源"""
    metrics = []
    start = time.time()

    def collect():
        while time.time() - start < duration:
            metrics.append({
                "time": time.time() - start,
                "cpu": psutil.cpu_percent(interval=0.5),
                "memory_mb": psutil.virtual_memory().used / 1024 / 1024,
                "memory_percent": psutil.virtual_memory().percent,
            })

    import threading
    monitor_thread = threading.Thread(target=collect)
    monitor_thread.daemon = True
    monitor_thread.start()

    # 执行测试
    test_func()

    time.sleep(1)
    return metrics

def generate_report(all_results):
    """生成性能测试报告"""
    report_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = RESULTS_DIR / f"performance_report_{report_time}.md"

    report = f"""# TCMbookAgent 性能测试报告

**测试时间**: {datetime.now().isoformat()}
**执行环境**: 本地开发环境 (macOS)

---

## 1. API 基准测试

### 1.1 Agent 服务 /health

| 指标 | 数值 |
|------|------|
| 平均响应 | {all_results['health_agent']['avg']*1000:.1f} ms |
| 最小响应 | {all_results['health_agent']['min']*1000:.1f} ms |
| 最大响应 | {all_results['health_agent']['max']*1000:.1f} ms |
| P95 | {all_results['health_agent']['p95']*1000:.1f} ms |
| 成功率 | {(all_results['health_agent']['success']/(all_results['health_agent']['success']+all_results['health_agent']['errors'])*100):.1f}% |

### 1.2 RAG 服务 /health

| 指标 | 数值 |
|------|------|
| 平均响应 | {all_results['health_rag']['avg']*1000:.1f} ms |
| 最小响应 | {all_results['health_rag']['min']*1000:.1f} ms |
| 最大响应 | {all_results['health_rag']['max']*1000:.1f} ms |
| P95 | {all_results['health_rag']['p95']*1000:.1f} ms |
| 成功率 | {(all_results['health_rag']['success']/(all_results['health_rag']['success']+all_results['health_rag']['errors'])*100):.1f}% |

### 1.3 RAG 检索 /retrieve

| 指标 | 数值 |
|------|------|
| 平均响应 | {all_results['retrieve']['avg']*1000:.1f} ms |
| 最小响应 | {all_results['retrieve']['min']*1000:.1f} ms |
| 最大响应 | {all_results['retrieve']['max']*1000:.1f} ms |
| P95 | {all_results['retrieve']['p95']*1000:.1f} ms |
| 成功率 | {(all_results['retrieve']['success']/(all_results['retrieve']['success']+all_results['retrieve']['errors'])*100):.1f}% |

### 1.4 Agent 查询 /ask

| 指标 | 数值 |
|------|------|
| 平均响应 | {all_results['ask']['avg']:.1f} s |
| 最小响应 | {all_results['ask']['min']:.1f} s |
| 最大响应 | {all_results['ask']['max']:.1f} s |
| P95 | {all_results['ask']['p95']:.1f} s |
| 成功率 | {(all_results['ask']['success']/(all_results['ask']['success']+all_results['ask']['errors'])*100):.1f}% |

---

## 2. 并发压力测试

### 2.1 RAG 检索并发

| 并发数 | 总请求 | 成功 | 失败 | 成功率 | 总耗时 | 平均响应 | 最大响应 | 吞吐量(QPS) |
|--------|--------|------|------|--------|--------|----------|----------|-------------|
"""

    for r in all_results['concurrent_retrieve']:
        report += f"| {r['concurrency']} | {r['total_requests']} | {r['success']} | {r['failed']} | {r['success_rate']:.1f}% | {r['total_time']:.2f}s | {r['avg_time']*1000:.0f}ms | {r['max_time']*1000:.0f}ms | {r['throughput_rps']:.1f} |\n"

    report += """
### 2.2 Agent 查询并发

| 并发数 | 总请求 | 成功 | 失败 | 成功率 | 总耗时 | 平均响应 | 最大响应 | 吞吐量(QPS) |
|--------|--------|------|------|--------|--------|----------|----------|-------------|
"""

    for r in all_results['concurrent_ask']:
        report += f"| {r['concurrency']} | {r['total_requests']} | {r['success']} | {r['failed']} | {r['success_rate']:.1f}% | {r['total_time']:.2f}s | {r['avg_time']:.1f}s | {r['max_time']:.1f}s | {r['throughput_rps']:.2f} |\n"

    report += """
---

## 3. RAG 检索 - 不同 Top-K 性能

| Top-K | 平均耗时 | 最小耗时 | 最大耗时 |
|-------|----------|----------|----------|
"""

    for r in all_results['top_k_performance']:
        report += f"| {r['top_k']} | {r['avg_time']*1000:.1f}ms | {r['min_time']*1000:.1f}ms | {r['max_time']*1000:.1f}ms |\n"

    report += """
---

## 4. 查询复杂度对比

| 复杂度 | 查询长度 | 平均耗时 | 最小耗时 | 最大耗时 |
|--------|----------|----------|----------|----------|
"""

    for name, r in all_results['complexity'].items():
        report += f"| {name} | {r['query_length']}字 | {r['avg_time']:.1f}s | {r['min_time']:.1f}s | {r['max_time']:.1f}s |\n"

    report += f"""
---

## 5. 原始数据

```json
{json.dumps(all_results, ensure_ascii=False, indent=2, default=str)}
```

---
*报告由性能测试脚本自动生成*
"""

    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)

    print(f"\n📄 性能测试报告已保存: {report_path}")
    return report_path

def main():
    print("="*60)
    print("TCMbookAgent 性能测试")
    print("="*60)

    all_results = {}

    # 1. 基准测试
    print("\n[1/5] API 基准测试...")
    print("  - Agent /health (10次)...")
    all_results['health_agent'] = benchmark_api(f"{AGENT_URL}/health", iterations=10)
    print(f"    avg={all_results['health_agent']['avg']*1000:.1f}ms")

    print("  - RAG /health (10次)...")
    all_results['health_rag'] = benchmark_api(f"{RAG_URL}/health", iterations=10)
    print(f"    avg={all_results['health_rag']['avg']*1000:.1f}ms")

    print("  - RAG /retrieve (10次)...")
    all_results['retrieve'] = benchmark_api(
        f"{RAG_URL}/retrieve", method="POST",
        payload={"query": "脾胃", "top_k": 5}, iterations=10)
    print(f"    avg={all_results['retrieve']['avg']*1000:.1f}ms")

    print("  - Agent /ask (5次)...")
    all_results['ask'] = benchmark_api(
        f"{AGENT_URL}/ask", method="POST",
        payload={"query": "四君子汤治什么病？"}, iterations=5)
    print(f"    avg={all_results['ask']['avg']:.1f}s")

    # 2. 并发测试
    print("\n[2/5] 并发压力测试...")
    print("  - RAG检索并发...")
    all_results['concurrent_retrieve'] = concurrent_test(
        f"{RAG_URL}/retrieve",
        {"query": "脾胃", "top_k": 5},
        concurrency_levels=[1, 5, 10, 20])

    print("  - Agent查询并发...")
    all_results['concurrent_ask'] = concurrent_test(
        f"{AGENT_URL}/ask",
        {"query": "什么是脾主运化？"},
        concurrency_levels=[1, 3, 5])

    # 3. Top-K 性能
    print("\n[3/5] RAG Top-K 性能测试...")
    all_results['top_k_performance'] = test_rag_retrieval_performance()

    # 4. 复杂度对比
    print("\n[4/5] 查询复杂度对比...")
    all_results['complexity'] = test_query_with_different_complexity()

    # 5. 生成报告
    print("\n[5/5] 生成报告...")
    report_path = generate_report(all_results)

    # 摘要
    print("\n" + "="*60)
    print("性能测试摘要")
    print("="*60)
    print(f"Agent /health:     {all_results['health_agent']['avg']*1000:.1f}ms (avg)")
    print(f"RAG /health:       {all_results['health_rag']['avg']*1000:.1f}ms (avg)")
    print(f"RAG /retrieve:     {all_results['retrieve']['avg']*1000:.1f}ms (avg)")
    print(f"Agent /ask:        {all_results['ask']['avg']:.1f}s (avg)")
    print(f"RAG 并发20:        {all_results['concurrent_retrieve'][-1]['success_rate']:.0f}% 成功率, {all_results['concurrent_retrieve'][-1]['throughput_rps']:.1f} QPS")

    return report_path

if __name__ == "__main__":
    main()
