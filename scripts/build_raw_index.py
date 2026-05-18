#!/usr/bin/env python3
"""
核心古籍索引构建脚本
只处理 raw/ 目录下的 16 本核心中医古籍
"""
import sys
from pathlib import Path
import os

# 设置 Hugging Face 镜像源
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 修改数据目录为 workspace 根目录下的 raw/（与 TCMbookAgent 同级）
workspace_root = project_root.parent  # /Users/hxy/TCM
os.environ['TCM_DATA_DIR'] = str(workspace_root / "raw")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="构建 TCM 古籍向量索引")
    parser.add_argument("--force", action="store_true", help="强制重建，删除已有数据")
    args = parser.parse_args()
    
    # 延迟导入，确保路径已设置
    from services.rag.index_builder import main
    main(force=args.force)
