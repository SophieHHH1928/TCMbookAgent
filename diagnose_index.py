#!/usr/bin/env python3
"""
诊断当前索引和配置
"""

import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# 颜色输出
class Colors:
    GREEN = '\033[0;32m'
    RED = '\033[0;31m'
    YELLOW = '\033[1;33m'
    BLUE = '\033[0;34m'
    NC = '\033[0m'

def print_color(text, color):
    print(f"{color}{text}{Colors.NC}")

def print_header(text):
    print_color("=" * 60, Colors.BLUE)
    print_color(text, Colors.BLUE)
    print_color("=" * 60, Colors.BLUE)

def check_config():
    """检查配置"""
    print_header("配置检查")

    provider = os.getenv("EMBEDDING_PROVIDER", "huggingface")
    print_color(f"Embedding Provider: {provider}", Colors.YELLOW)

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "")
        api_base = os.getenv("OPENAI_API_BASE", "")
        model = os.getenv("OPENAI_EMBEDDING_MODEL", "")
        print_color(f"  模型: {model}", Colors.GREEN)
        print_color(f"  API Base: {api_base}", Colors.GREEN)
        print_color(f"  API Key: {api_key[:20]}...", Colors.GREEN)
        print_color(f"  向量维度: 1536", Colors.GREEN)
    else:
        local_path = "/Users/hxy/.cache/modelscope/hub/models/BAAI/bge-m3"
        exists = Path(local_path).exists()
        print_color(f"  本地模型: {local_path}", Colors.GREEN if exists else Colors.RED)
        print_color(f"  模型存在: {'是' if exists else '否'}", Colors.GREEN if exists else Colors.RED)
        print_color(f"  向量维度: 1024", Colors.GREEN)

    print()

def check_index():
    """检查索引"""
    print_header("索引检查")

    chroma_path = Path("storage/chroma")
    metadata_path = Path("storage/metadata.db")

    # 检查文件
    if chroma_path.exists():
        size = sum(f.stat().st_size for f in chroma_path.rglob('*') if f.is_file())
        size_mb = size / (1024 * 1024)
        print_color(f"✓ ChromaDB 索引存在: {size_mb:.1f} MB", Colors.GREEN)
    else:
        print_color("✗ ChromaDB 索引不存在", Colors.RED)
        return

    if metadata_path.exists():
        size_mb = metadata_path.stat().st_size / (1024 * 1024)
        print_color(f"✓ 元数据数据库存在: {size_mb:.1f} MB", Colors.GREEN)
    else:
        print_color("✗ 元数据数据库不存在", Colors.RED)
        return

    # 检查元数据
    try:
        conn = sqlite3.connect(str(metadata_path))
        cursor = conn.cursor()

        # 统计书籍数量
        cursor.execute("SELECT COUNT(DISTINCT book_name) FROM book_metadata")
        book_count = cursor.fetchone()[0]

        # 统计文档块数量
        cursor.execute("SELECT COUNT(*) FROM book_metadata")
        chunk_count = cursor.fetchone()[0]

        # 获取一些示例
        cursor.execute("SELECT book_name, COUNT(*) as cnt FROM book_metadata GROUP BY book_name LIMIT 5")
        samples = cursor.fetchall()

        conn.close()

        print_color(f"  书籍数量: {book_count}", Colors.YELLOW)
        print_color(f"  文档块数量: {chunk_count}", Colors.YELLOW)

        if samples:
            print_color("  示例书籍:", Colors.YELLOW)
            for book, cnt in samples:
                print_color(f"    - {book}: {cnt} 个片段", Colors.GREEN)
    except Exception as e:
        print_color(f"✗ 读取元数据失败: {e}", Colors.RED)

    print()

def check_dimension_match():
    """检查维度匹配"""
    print_header("维度匹配检查")

    provider = os.getenv("EMBEDDING_PROVIDER", "huggingface")

    chroma_path = Path("storage/chroma/chroma.sqlite3")
    if not chroma_path.exists():
        print_color("✗ ChromaDB 文件不存在", Colors.RED)
        return

    try:
        import sqlite3
        conn = sqlite3.connect(str(chroma_path))
        cursor = conn.cursor()

        # 尝试获取向量维度
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()

        print_color(f"ChromaDB 表: {[t[0] for t in tables]}", Colors.YELLOW)

        # 尝试从 embeddings 表获取维度
        try:
            cursor.execute("SELECT embedding FROM embeddings LIMIT 1")
            result = cursor.fetchone()
            if result:
                import json
                embedding = json.loads(result[0]) if isinstance(result[0], str) else result[0]
                actual_dim = len(embedding) if isinstance(embedding, list) else "未知"
                print_color(f"实际向量维度: {actual_dim}", Colors.YELLOW)

                expected_dim = 1536 if provider == "openai" else 1024
                print_color(f"期望向量维度: {expected_dim}", Colors.YELLOW)

                if actual_dim == expected_dim:
                    print_color("✓ 维度匹配！", Colors.GREEN)
                else:
                    print_color("✗ 维度不匹配！", Colors.RED)
                    print_color("  需要重建索引", Colors.YELLOW)
        except Exception as e:
            print_color(f"无法读取向量维度: {e}", Colors.YELLOW)

        conn.close()
    except Exception as e:
        print_color(f"✗ 检查失败: {e}", Colors.RED)

    print()

def give_recommendation():
    """给出建议"""
    print_header("建议")

    provider = os.getenv("EMBEDDING_PROVIDER", "huggingface")
    metadata_path = Path("storage/metadata.db")

    if not metadata_path.exists():
        print_color("📝 索引不存在，需要构建索引:", Colors.YELLOW)
        print_color("  python scripts/build_index.py", Colors.GREEN)
        return

    # 检查文档数量
    try:
        conn = sqlite3.connect(str(metadata_path))
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM book_metadata")
        chunk_count = cursor.fetchone()[0]
        conn.close()

        if chunk_count == 0:
            print_color("📝 索引为空，需要重建索引:", Colors.YELLOW)
            print_color("  python scripts/build_index.py", Colors.GREEN)
        else:
            print_color(f"✓ 索引包含 {chunk_count} 个文档片段", Colors.GREEN)
            print_color(f"✓ 当前使用: {provider}", Colors.GREEN)

            if provider == "openai":
                print_color("\n💡 如果想切换到本地 BGE-M3:", Colors.YELLOW)
                print_color("  1. 修改 .env: EMBEDDING_PROVIDER=huggingface", Colors.GREEN)
                print_color("  2. 删除索引: rm -rf storage/chroma storage/metadata.db", Colors.GREEN)
                print_color("  3. 重建索引: python scripts/build_index.py", Colors.GREEN)
            else:
                print_color("\n💡 如果想切换到 OpenAI:", Colors.YELLOW)
                print_color("  1. 修改 .env: EMBEDDING_PROVIDER=openai", Colors.GREEN)
                print_color("  2. 删除索引: rm -rf storage/chroma storage/metadata.db", Colors.GREEN)
                print_color("  3. 重建索引: python scripts/build_index.py", Colors.GREEN)
    except Exception as e:
        print_color(f"✗ 检查失败: {e}", Colors.RED)

def main():
    print_color("\n🔍 TCM 古籍智能体 - 索引诊断工具\n", Colors.BLUE)

    check_config()
    check_index()
    check_dimension_match()
    give_recommendation()

    print()

if __name__ == "__main__":
    main()
