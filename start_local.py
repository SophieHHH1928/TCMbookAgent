#!/usr/bin/env python3
"""
中医古籍智能解读系统 - 本地启动脚本

使用方法：
    python start_local.py

功能：
    - 自动检查环境和依赖
    - 启动 Redis 服务
    - 启动 RAG 服务 (Port 8001)
    - 启动 Agent 服务 (Port 8000)
    - 自动打开浏览器访问前端
    - 支持 Ctrl+C 优雅停止所有服务
"""

import os
import sys
import time
import subprocess
import signal
import webbrowser
from pathlib import Path

# 颜色输出
class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BLUE = '\033[94m'
    RESET = '\033[0m'
    BOLD = '\033[1m'

def print_info(msg):
    print(f"{Colors.BLUE}ℹ {msg}{Colors.RESET}")

def print_success(msg):
    print(f"{Colors.GREEN}✓ {msg}{Colors.RESET}")

def print_warning(msg):
    print(f"{Colors.YELLOW}⚠ {msg}{Colors.RESET}")

def print_error(msg):
    print(f"{Colors.RED}✗ {msg}{Colors.RESET}")

def print_header(msg):
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{msg:^60}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.RESET}\n")

# 全局变量存储进程
processes = []
redis_started_by_us = False

def cleanup(signum=None, frame=None):
    """清理所有启动的进程"""
    print_info("\n正在停止所有服务...")

    for proc in processes:
        try:
            proc.terminate()
            proc.wait(timeout=5)
            print_success(f"已停止进程 PID: {proc.pid}")
        except subprocess.TimeoutExpired:
            proc.kill()
            print_warning(f"强制终止进程 PID: {proc.pid}")
        except Exception as e:
            print_error(f"停止进程失败: {e}")

    # 只停止我们启动的 Redis
    if redis_started_by_us:
        try:
            subprocess.run(["redis-cli", "shutdown"],
                          stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL)
            print_success("Redis 已停止")
        except:
            pass

    print_success("所有服务已停止")
    sys.exit(0)

# 注册信号处理
signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)

def check_python_version():
    """检查 Python 版本"""
    print_info("检查 Python 版本...")
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 9):
        print_error(f"需要 Python 3.9+，当前版本: {version.major}.{version.minor}")
        return False
    print_success(f"Python 版本: {version.major}.{version.minor}.{version.micro}")
    return True

def check_redis():
    """检查 Redis 是否运行"""
    try:
        import redis
        r = redis.Redis(host='localhost', port=6379, decode_responses=True)
        r.ping()
        return True
    except:
        return False

def start_redis():
    """启动 Redis"""
    global redis_started_by_us
    print_info("检查 Redis...")

    if check_redis():
        print_success("Redis 已在运行")
        return True

    print_info("Redis 未运行，尝试启动...")

    # 尝试多种方式启动 Redis
    commands = [
        ["redis-server", "--daemonize", "yes"],
        ["brew", "services", "start", "redis"],
    ]

    for cmd in commands:
        try:
            subprocess.run(cmd, check=False, capture_output=True)
            time.sleep(2)
            if check_redis():
                print_success("Redis 启动成功")
                redis_started_by_us = True
                return True
        except FileNotFoundError:
            continue

    print_error("Redis 启动失败")
    print_info("请手动安装并启动 Redis:")
    print_info("  macOS: brew install redis && brew services start redis")
    print_info("  Ubuntu: sudo apt-get install redis-server")
    return False

def check_dependencies():
    """检查 Python 依赖"""
    print_info("检查 Python 依赖...")
    required = ["fastapi", "uvicorn", "redis", "llama_index", "chromadb"]
    missing = []

    for package in required:
        try:
            __import__(package)
        except ImportError:
            missing.append(package)

    if missing:
        print_error(f"缺少依赖: {', '.join(missing)}")
        print_info("请运行: pip install -r requirements.txt")
        return False

    print_success("所有依赖已安装")
    return True

def check_index():
    """检查索引是否已构建"""
    print_info("检查向量索引...")
    chroma_dir = Path("storage/chroma")

    if not chroma_dir.exists() or not any(chroma_dir.iterdir()):
        print_warning("向量索引未构建")
        print_info("首次运行需要构建索引（约需 10-30 分钟）")
        response = input("是否现在构建索引？(y/n): ").strip().lower()

        if response == 'y':
            print_info("开始构建索引...")
            try:
                result = subprocess.run(
                    [sys.executable, "scripts/build_index.py"],
                    check=True
                )
                print_success("索引构建完成")
                return True
            except subprocess.CalledProcessError:
                print_error("索引构建失败")
                return False
        else:
            print_warning("跳过索引构建，服务可能无法正常工作")
            return True

    print_success("向量索引已存在")
    return True

def start_rag_service():
    """启动 RAG 服务"""
    print_info("启动 RAG 服务 (Port 8001)...")

    try:
        # 启动 uvicorn
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "services.rag.app:app",
             "--host", "0.0.0.0", "--port", "8001"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        processes.append(proc)

        # 等待服务启动（RAG 服务需要加载 embedding 模型，可能需要较长时间）
        print_info("等待 RAG 服务启动（首次启动可能需要 10-30 秒加载模型）...")

        max_wait = 60  # 最多等待 60 秒
        wait_interval = 2  # 每 2 秒检查一次

        for i in range(0, max_wait, wait_interval):
            time.sleep(wait_interval)

            # 检查进程是否还在运行
            if proc.poll() is not None:
                print_error("RAG 服务进程已退出")
                # 打印错误日志
                stderr = proc.stderr.read() if proc.stderr else ""
                if stderr:
                    print_error(f"错误信息: {stderr[:500]}")
                return False

            # 检查服务是否正常
            try:
                import urllib.request
                response = urllib.request.urlopen("http://localhost:8001/health", timeout=5)
                if response.status == 200:
                    print_success(f"RAG 服务启动成功 (http://localhost:8001) - 耗时 {i + wait_interval} 秒")
                    return True
            except Exception as e:
                # 继续等待
                if i + wait_interval < max_wait:
                    print_info(f"等待中... ({i + wait_interval}/{max_wait} 秒)")
                continue

        print_warning("RAG 服务启动超时，但进程仍在运行")
        print_info("服务可能仍在初始化，请稍后手动检查 http://localhost:8001/health")
        return True

    except Exception as e:
        print_error(f"RAG 服务启动失败: {e}")
        return False

def start_agent_service():
    """启动 Agent 服务"""
    print_info("启动 Agent 服务 (Port 8000)...")

    try:
        # 启动 uvicorn
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "services.agent.main:app",
             "--host", "0.0.0.0", "--port", "8000"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        processes.append(proc)

        # 等待服务启动
        print_info("等待 Agent 服务启动...")
        time.sleep(5)

        # 检查服务是否正常
        try:
            import urllib.request
            response = urllib.request.urlopen("http://localhost:8000/health", timeout=5)
            if response.status == 200:
                print_success("Agent 服务启动成功 (http://localhost:8000)")
                return True
        except:
            pass

        print_warning("Agent 服务可能未完全启动，继续等待...")
        return True

    except Exception as e:
        print_error(f"Agent 服务启动失败: {e}")
        return False

def open_browser():
    """打开浏览器"""
    print_info("打开浏览器...")
    time.sleep(2)

    try:
        # 尝试打开现代化界面
        webbrowser.open("http://localhost:8000")
        print_success("浏览器已打开")
    except Exception as e:
        print_warning(f"无法自动打开浏览器: {e}")
        print_info("请手动访问: http://localhost:8000")

def main():
    """主函数"""
    print_header("中医古籍智能解读系统 - 本地启动")

    # 检查当前目录
    if not Path("services").exists():
        print_error("请在项目根目录运行此脚本")
        sys.exit(1)

    # 1. 环境检查
    print_header("步骤 1/6: 环境检查")
    if not check_python_version():
        sys.exit(1)

    if not check_dependencies():
        sys.exit(1)

    # 2. 索引检查
    print_header("步骤 2/6: 索引检查")
    if not check_index():
        sys.exit(1)

    # 3. 启动 Redis
    print_header("步骤 3/6: 启动 Redis")
    if not start_redis():
        response = input("\n是否跳过 Redis 继续启动? (y/n): ").strip().lower()
        if response != 'y':
            sys.exit(1)

    # 4. 启动 RAG 服务
    print_header("步骤 4/6: 启动 RAG 服务")
    if not start_rag_service():
        cleanup()
        sys.exit(1)

    # 5. 启动 Agent 服务
    print_header("步骤 5/6: 启动 Agent 服务")
    if not start_agent_service():
        cleanup()
        sys.exit(1)

    # 6. 打开浏览器
    print_header("步骤 6/6: 打开浏览器")
    open_browser()

    # 显示服务信息
    print_header("服务已启动")
    print_success("所有服务已成功启动！")
    print()
    print(f"{Colors.BOLD}访问地址：{Colors.RESET}")
    print(f"  • 前端界面: {Colors.GREEN}http://localhost:8000{Colors.RESET}")
    print(f"  • Agent API 文档: {Colors.GREEN}http://localhost:8000/docs{Colors.RESET}")
    print(f"  • RAG API 文档: {Colors.GREEN}http://localhost:8001/docs{Colors.RESET}")
    print()
    print(f"{Colors.YELLOW}按 Ctrl+C 停止所有服务{Colors.RESET}")
    print()

    # 保持运行
    try:
        while True:
            time.sleep(1)
            # 检查进程是否还在运行
            for proc in processes:
                if proc.poll() is not None:
                    print_error(f"进程 {proc.pid} 已退出")
                    cleanup()
                    sys.exit(1)
    except KeyboardInterrupt:
        cleanup()

if __name__ == "__main__":
    main()