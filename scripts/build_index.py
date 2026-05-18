#!/usr/bin/env python3
"""
索引构建脚本入口
"""
import sys
from pathlib import Path
import os

# 设置 Hugging Face 镜像源
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

# 可选：禁用模型下载缓存检查（加快速度）
os.environ['HF_HUB_OFFLINE'] = '0'
os.environ['TRANSFORMERS_OFFLINE'] = '0'
# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 直接导入 index_builder 模块，避免导入整个 services.rag
if __name__ == "__main__":
    # 延迟导入，确保路径已设置
    from services.rag.index_builder import main
    main()
