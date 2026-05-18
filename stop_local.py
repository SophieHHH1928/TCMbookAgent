#!/usr/bin/env python3
"""
TCM 古籍智能体 - Python 停止脚本
"""

import os
import sys
import signal
from pathlib import Path

# 颜色输出
class Colors:
    GREEN = '\033[0;32m'
    RED = '\033[0;31m'
    YELLOW = '\033[1;33m'
    NC = '\033[0m'

def print_color(text, color):
    print(f"{color}{text}{Colors.NC}")

def print_header(text):
    print_color("=" * 60, Colors.GREEN)
    print_color(text, Colors.GREEN)
    print_color("=" * 60, Colors.GREEN)

def stop_service(name, pid_file):
    """停止服务"""
    if not pid_file.exists():
        print_color(f"✗ {name}: PID 文件不存在", Colors.YELLOW)
        return False

    try:
        with open(pid_file, "r") as f:
            pid = int(f.read().strip())

        # 检查进程是否存在
        try:
            os.kill(pid, 0)  # 不发送信号，只检查进程是否存在
        except OSError:
            print_color(f"✗ {name}: 进程不存在 (PID: {pid})", Colors.YELLOW)
            pid_file.unlink()
            return False

        # 终止进程
        print_color(f"停止 {name} (PID: {pid})...", Colors.YELLOW)
        os.kill(pid, signal.SIGTERM)

        # 删除 PID 文件
        pid_file.unlink()

        print_color(f"✓ {name} 已停止", Colors.GREEN)
        return True

    except Exception as e:
        print_color(f"✗ {name}: 停止失败 - {e}", Colors.RED)
        return False

def cleanup_processes():
    """清理残留进程"""
    print_color("清理残留进程...", Colors.YELLOW)

    import subprocess

    # 查找并杀死 uvicorn 进程
    commands = [
        ["pkill", "-f", "uvicorn.*app:app.*8001"],
        ["pkill", "-f", "uvicorn.*main:app.*8000"],
    ]

    for cmd in commands:
        try:
            subprocess.run(cmd, check=False, capture_output=True)
        except:
            pass

def main():
    """主函数"""
    print_header("停止 TCM 古籍智能体服务")

    log_dir = Path("logs")

    # 停止 Agent 服务
    agent_pid = log_dir / "agent_服务.pid"
    stop_service("Agent 服务", agent_pid)

    # 停止 RAG 服务
    rag_pid = log_dir / "rag_服务.pid"
    stop_service("RAG 服务", rag_pid)

    # 清理残留进程
    cleanup_processes()

    print_header("所有服务已停止")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print_color("\n✗ 操作被中断", Colors.RED)
        sys.exit(1)
    except Exception as e:
        print_color(f"\n✗ 停止失败: {e}", Colors.RED)
        sys.exit(1)
