#!/usr/bin/env python3
"""
知识图谱构建脚本
从古籍文本中抽取实体和关系，构建 Neo4j 知识图谱
"""
import os
import sys
import logging
from pathlib import Path
from typing import Dict, List
from dotenv import load_dotenv

# 添加项目根目录到路径
BASE_DIR = Path(__file__).parent.parent.parent
sys.path.insert(0, str(BASE_DIR))

from services.kg.neo4j_client import neo4j_client
from services.kg.entity_extractor import EntityExtractor, RuleBasedExtractor

load_dotenv()

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 数据目录
DATA_DIR = BASE_DIR / "data" / "raw" / "books"


def load_book_content(file_path: Path) -> tuple[str, str]:
    """
    加载古籍内容

    Args:
        file_path: 文件路径

    Returns:
        (书名, 内容)
    """
    # 尝试多种编码读取
    content = None
    for encoding in ['utf-8', 'gbk', 'gb2312', 'gb18030']:
        try:
            with open(file_path, 'r', encoding=encoding) as f:
                content = f.read()
            break
        except UnicodeDecodeError:
            continue

    if content is None:
        raise ValueError(f"无法识别文件编码: {file_path}")

    # 提取书名
    import re
    book_name_match = re.search(r'书名[：:](.*?)(?:\n|作者)', content)
    if book_name_match:
        book_name = book_name_match.group(1).strip()
    else:
        book_name = file_path.stem

    return book_name, content


def build_knowledge_graph(
    use_llm: bool = True,
    max_books: int = None,
    clear_existing: bool = False
):
    """
    构建知识图谱

    Args:
        use_llm: 是否使用 LLM 抽取（True）或规则抽取（False）
        max_books: 最大处理书籍数量（None 表示全部）
        clear_existing: 是否清空现有数据
    """
    logger.info("=" * 60)
    logger.info("TCM 知识图谱构建工具")
    logger.info("=" * 60)

    # 1. 验证 Neo4j 连接
    if not neo4j_client.verify_connection():
        logger.error("Neo4j 连接失败，请检查配置")
        return

    logger.info("✓ Neo4j 连接成功")

    # 2. 清空现有数据（可选）
    if clear_existing:
        logger.warning("清空现有数据...")
        neo4j_client.clear_all()

    # 3. 创建索引
    logger.info("创建索引...")
    neo4j_client.create_indexes()

    # 4. 初始化抽取器
    if use_llm:
        logger.info("使用 LLM 抽取器（Qwen-Max）")
        extractor = EntityExtractor()
    else:
        logger.info("使用规则抽取器（快速但不够准确）")
        extractor = RuleBasedExtractor()

    # 5. 加载古籍文件
    if not DATA_DIR.exists():
        logger.error(f"数据目录不存在: {DATA_DIR}")
        return

    txt_files = list(DATA_DIR.glob("*.txt"))
    if max_books:
        txt_files = txt_files[:max_books]

    logger.info(f"找到 {len(txt_files)} 个古籍文件")

    # 6. 处理每本书
    total_entities = 0
    total_relations = 0

    for idx, file_path in enumerate(txt_files):
        try:
            logger.info(f"\n[{idx + 1}/{len(txt_files)}] 处理: {file_path.name}")

            # 加载内容
            book_name, content = load_book_content(file_path)
            logger.info(f"  书名: {book_name}")

            # 创建书籍节点
            neo4j_client.create_node("Book", {"name": book_name})

            # 分段处理（避免文本过长）
            # 将内容按章节分割
            import re
            chapters = re.split(r'<篇名>', content)

            for chapter_idx, chapter in enumerate(chapters[:10]):  # 限制每本书处理前10章
                if len(chapter.strip()) < 100:
                    continue

                logger.info(f"  处理章节 {chapter_idx + 1}/{min(10, len(chapters))}")

                # 抽取实体和关系
                entities, relations = extractor.extract_from_text(chapter, book_name)

                # 创建实体节点
                for entity_type, entity_list in entities.items():
                    label = entity_type.rstrip('s').capitalize()  # formulas -> Formula
                    for entity_name in entity_list:
                        neo4j_client.create_node(label, {"name": entity_name})
                        total_entities += 1

                # 创建关系
                for relation in relations:
                    success = neo4j_client.create_relationship(
                        from_label=relation["from_type"],
                        from_name=relation["from"],
                        to_label=relation["to_type"],
                        to_name=relation["to"],
                        rel_type=relation["relation"],
                        properties=relation.get("properties", {})
                    )
                    if success:
                        total_relations += 1

            logger.info(f"  ✓ 完成")

        except Exception as e:
            logger.error(f"  ✗ 处理失败: {e}")
            continue

    # 7. 统计信息
    logger.info("\n" + "=" * 60)
    logger.info("构建完成！")
    logger.info("=" * 60)
    logger.info(f"总实体数: {total_entities}")
    logger.info(f"总关系数: {total_relations}")

    stats = neo4j_client.get_statistics()
    logger.info("\n图谱统计:")
    for label, count in stats.items():
        logger.info(f"  {label}: {count}")


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="构建中医知识图谱")
    parser.add_argument(
        "--method",
        choices=["llm", "rule"],
        default="rule",
        help="抽取方法：llm（准确但慢）或 rule（快速但简单）"
    )
    parser.add_argument(
        "--max-books",
        type=int,
        default=None,
        help="最大处理书籍数量（用于测试）"
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="清空现有数据"
    )

    args = parser.parse_args()

    build_knowledge_graph(
        use_llm=(args.method == "llm"),
        max_books=args.max_books,
        clear_existing=args.clear
    )


if __name__ == "__main__":
    main()
