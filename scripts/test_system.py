#!/usr/bin/env python3
"""
测试脚本 - 验证系统各个组件
"""
import sys
import requests
import json
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


def test_redis():
    """测试 Redis 连接"""
    print("测试 Redis 连接...")
    try:
        import redis
        client = redis.Redis(host='localhost', port=6379, db=0)
        client.ping()
        print("✓ Redis 连接成功")
        return True
    except Exception as e:
        print(f"✗ Redis 连接失败: {e}")
        return False


def test_rag_service():
    """测试 RAG 服务"""
    print("\n测试 RAG 服务...")
    try:
        # 健康检查
        response = requests.get("http://localhost:8001/health", timeout=5)
        if response.status_code == 200:
            print("✓ RAG 服务健康检查通过")
        else:
            print(f"✗ RAG 服务健康检查失败: {response.status_code}")
            return False

        # 统计信息
        response = requests.get("http://localhost:8001/stats", timeout=5)
        if response.status_code == 200:
            stats = response.json()
            print(f"✓ RAG 服务统计信息:")
            print(f"  - 古籍数量: {stats.get('total_books', 0)}")
            print(f"  - 文档块数量: {stats.get('total_chunks', 0)}")
            print(f"  - 索引状态: {'已加载' if stats.get('index_loaded') else '未加载'}")
        else:
            print(f"✗ 获取统计信息失败: {response.status_code}")
            return False

        # 测试检索
        print("\n测试检索功能...")
        response = requests.post(
            "http://localhost:8001/retrieve",
            json={"query": "四君子汤", "intent": "formula", "top_k": 3},
            timeout=30
        )
        if response.status_code == 200:
            result = response.json()
            print(f"✓ 检索成功，返回 {result.get('total', 0)} 条结果")
            if result.get('results'):
                first_result = result['results'][0]
                print(f"  - 第一条结果来自: 《{first_result.get('book_name', '未知')}》")
        else:
            print(f"✗ 检索失败: {response.status_code}")
            return False

        return True

    except requests.exceptions.ConnectionError:
        print("✗ 无法连接到 RAG 服务 (http://localhost:8001)")
        return False
    except Exception as e:
        print(f"✗ RAG 服务测试失败: {e}")
        return False


def test_agent_service():
    """测试 Agent 服务"""
    print("\n测试 Agent 服务...")
    try:
        # 健康检查
        response = requests.get("http://localhost:8000/health", timeout=5)
        if response.status_code == 200:
            print("✓ Agent 服务健康检查通过")
        else:
            print(f"✗ Agent 服务健康检查失败: {response.status_code}")
            return False

        # 测试问答
        print("\n测试问答功能...")
        test_queries = [
            "四君子汤治什么病？",
            "今天天气怎么样？",
            "我最近总是乏力，是不是气虚？"
        ]

        for query in test_queries:
            print(f"\n问题: {query}")
            response = requests.post(
                "http://localhost:8000/ask",
                json={"query": query},
                timeout=60
            )

            if response.status_code == 200:
                result = response.json()
                print(f"✓ 回答成功")
                print(f"  - 意图: {result.get('intent', '未知')}")
                print(f"  - 警告: {result.get('warning', '无')}")
                print(f"  - 回答长度: {len(result.get('answer', ''))} 字符")
            else:
                print(f"✗ 回答失败: {response.status_code}")
                print(f"  错误信息: {response.text}")

        return True

    except requests.exceptions.ConnectionError:
        print("✗ 无法连接到 Agent 服务 (http://localhost:8000)")
        return False
    except Exception as e:
        print(f"✗ Agent 服务测试失败: {e}")
        return False


def test_index_exists():
    """测试索引是否存在"""
    print("\n检查索引文件...")
    chroma_path = project_root / "storage" / "chroma"
    metadata_path = project_root / "storage" / "metadata.db"

    if chroma_path.exists():
        print(f"✓ ChromaDB 索引存在: {chroma_path}")
    else:
        print(f"✗ ChromaDB 索引不存在: {chroma_path}")
        print("  请运行: python scripts/build_index.py")
        return False

    if metadata_path.exists():
        print(f"✓ 元数据数据库存在: {metadata_path}")
    else:
        print(f"✗ 元数据数据库不存在: {metadata_path}")
        print("  请运行: python scripts/build_index.py")
        return False

    return True


def main():
    """主函数"""
    print("=" * 60)
    print("TCM Ancient Text Interpreter - 系统测试")
    print("=" * 60)

    results = {
        "索引文件": test_index_exists(),
        "Redis": test_redis(),
        "RAG 服务": test_rag_service(),
        "Agent 服务": test_agent_service()
    }

    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)

    for name, result in results.items():
        status = "✓ 通过" if result else "✗ 失败"
        print(f"{name}: {status}")

    all_passed = all(results.values())

    print("\n" + "=" * 60)
    if all_passed:
        print("✓ 所有测试通过！系统运行正常。")
    else:
        print("✗ 部分测试失败，请检查上述错误信息。")
    print("=" * 60)

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
