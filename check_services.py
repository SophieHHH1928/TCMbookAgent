#!/usr/bin/env python3
"""
快速检查服务状态
"""

import requests
import redis
import sys

# 颜色输出
class Colors:
    GREEN = '\033[0;32m'
    RED = '\033[0;31m'
    YELLOW = '\033[1;33m'
    NC = '\033[0m'

def print_color(text, color):
    print(f"{color}{text}{Colors.NC}")

def check_redis():
    """检查 Redis"""
    try:
        r = redis.Redis(host='localhost', port=6379, decode_responses=True)
        r.ping()
        print_color("✓ Redis: 运行中 (localhost:6379)", Colors.GREEN)
        return True
    except Exception as e:
        print_color(f"✗ Redis: 未运行 - {e}", Colors.RED)
        return False

def check_service(name, url):
    """检查服务"""
    try:
        response = requests.get(url, timeout=2)
        if response.status_code == 200:
            data = response.json()
            print_color(f"✓ {name}: 运行中 ({url})", Colors.GREEN)
            if isinstance(data, dict):
                for key, value in data.items():
                    print_color(f"    {key}: {value}", Colors.YELLOW)
            return True
    except requests.exceptions.ConnectionError:
        print_color(f"✗ {name}: 未运行 ({url})", Colors.RED)
    except Exception as e:
        print_color(f"✗ {name}: 错误 - {e}", Colors.RED)
    return False

def main():
    print_color("=" * 60, Colors.GREEN)
    print_color("TCM 古籍智能体 - 服务状态检查", Colors.GREEN)
    print_color("=" * 60, Colors.GREEN)
    print()

    results = []

    # 检查 Redis
    results.append(check_redis())
    print()

    # 检查 RAG 服务
    results.append(check_service("RAG 服务", "http://localhost:8001/health"))
    print()

    # 检查 Agent 服务
    results.append(check_service("Agent 服务", "http://localhost:8000/health"))
    print()

    # 总结
    print_color("=" * 60, Colors.GREEN)
    if all(results):
        print_color("✓ 所有服务运行正常", Colors.GREEN)
        sys.exit(0)
    else:
        print_color("✗ 部分服务未运行", Colors.RED)
        print()
        print_color("启动服务:", Colors.YELLOW)
        print_color("  python start_local.py", Colors.YELLOW)
        print_color("或手动启动:", Colors.YELLOW)
        print_color("  cd services/rag && python -m uvicorn app:app --port 8001", Colors.YELLOW)
        print_color("  cd services/agent && python -m uvicorn main:app --port 8000", Colors.YELLOW)
        sys.exit(1)

if __name__ == "__main__":
    main()
