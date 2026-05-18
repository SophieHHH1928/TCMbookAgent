#!/usr/bin/env python3
"""
修复 Embedding 维度不匹配问题

问题：向量数据库中的 embedding 维度与当前使用的模型不匹配
解决：重建向量索引
"""
import os
import sys
import shutil
from pathlib import Path

def main():
    print("="*60)
    print("修复 Embedding 维度不匹配问题")
    print("="*60)

    # 检查问题
    chroma_path = Path("storage/chroma")

    if not chroma_path.exists():
        print("\n✓ 向量数据库不存在，无需修复")
        return 0

    print(f"\n检测到向量数据库: {chroma_path}")
    print("\n问题说明:")
    print("  当前 embedding 模型维度: 1024 (HuggingFace BGE-M3)")
    print("  数据库中的 embedding 维度: 1536 (OpenAI)")
    print("  → 维度不匹配，需要重建索引")

    # 询问用户
    print("\n解决方案:")
    print("  1. 删除现有向量数据库")
    print("  2. 使用当前 embedding 模型重建索引")

    response = input("\n是否继续？(y/n): ").strip().lower()

    if response != 'y':
        print("\n已取消")
        return 1

    # 备份现有数据库
    backup_path = Path("storage/chroma_backup")
    if backup_path.exists():
        print(f"\n删除旧备份: {backup_path}")
        shutil.rmtree(backup_path)

    print(f"\n备份现有数据库到: {backup_path}")
    shutil.copytree(chroma_path, backup_path)
    print("✓ 备份完成")

    # 删除现有数据库
    print(f"\n删除现有数据库: {chroma_path}")
    shutil.rmtree(chroma_path)
    print("✓ 删除完成")

    # 重建索引
    print("\n开始重建索引...")
    print("这可能需要 10-30 分钟，请耐心等待...\n")

    try:
        import subprocess
        result = subprocess.run(
            [sys.executable, "scripts/build_index.py"],
            check=True
        )

        print("\n" + "="*60)
        print("✓ 索引重建完成！")
        print("="*60)
        print("\n现在可以重启服务:")
        print("  python start_local.py")
        print("\n备份位置:")
        print(f"  {backup_path}")
        print("  (如果不需要，可以手动删除)")

        return 0

    except subprocess.CalledProcessError as e:
        print("\n" + "="*60)
        print("✗ 索引重建失败")
        print("="*60)
        print(f"\n错误: {e}")
        print("\n恢复备份:")
        print(f"  mv {backup_path} {chroma_path}")

        return 1

if __name__ == "__main__":
    sys.exit(main())
