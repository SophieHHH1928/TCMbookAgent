"""
Knowledge Graph Agent
查询知识图谱，提供实体关系信息
"""
import logging
from typing import List, Dict, Optional
import re

from ..state import TCMState
from services.kg.neo4j_client import neo4j_client

# 配置日志
logger = logging.getLogger(__name__)


def extract_entities_from_query(query: str) -> List[str]:
    """
    从用户问题中提取可能的实体名称

    Args:
        query: 用户问题

    Returns:
        实体名称列表
    """
    entities = []

    # 常见方剂模式
    formula_pattern = r'[\u4e00-\u9fa5]{2,8}[汤丸散膏丹饮]'
    formulas = re.findall(formula_pattern, query)
    entities.extend(formulas)

    # 常见药材（简单匹配）
    common_herbs = [
        "人参", "黄芪", "当归", "白术", "茯苓", "甘草", "川芎", "熟地",
        "生地", "麦冬", "五味子", "山药", "山茱萸", "泽泻", "牡丹皮"
    ]
    for herb in common_herbs:
        if herb in query:
            entities.append(herb)

    # 常见病症
    common_diseases = [
        "脾虚", "气虚", "血虚", "阳虚", "阴虚", "肾虚", "肝郁", "痰湿"
    ]
    for disease in common_diseases:
        if disease in query:
            entities.append(disease)

    return list(set(entities))


def format_kg_results(kg_data: Dict) -> str:
    """
    格式化知识图谱查询结果

    Args:
        kg_data: 知识图谱数据

    Returns:
        格式化的文本
    """
    if not kg_data:
        return ""

    output = []

    # 方剂详情
    if kg_data.get("formula_details"):
        details = kg_data["formula_details"]
        output.append(f"\n### 📋 方剂信息：{details['formula_name']}")

        if details.get("herbs"):
            output.append("\n**组成药材：**")
            for herb in details["herbs"]:
                if herb.get("dosage"):
                    output.append(f"- {herb['name']} ({herb['dosage']})")
                else:
                    output.append(f"- {herb['name']}")

        if details.get("treats"):
            output.append(f"\n**治疗病症：** {', '.join(details['treats'])}")

        if details.get("books"):
            output.append(f"\n**古籍来源：** {', '.join(details['books'])}")

    # 相关实体
    if kg_data.get("related_entities"):
        output.append("\n### 🔗 相关知识：")

        # 按类型分组
        by_type = {}
        for entity in kg_data["related_entities"][:10]:  # 限制数量
            label = entity["label"]
            if label not in by_type:
                by_type[label] = []
            by_type[label].append(entity)

        type_names = {
            "Formula": "相关方剂",
            "Herb": "相关药材",
            "Disease": "相关病症",
            "Symptom": "相关症状",
            "Theory": "相关理论"
        }

        for entity_type, entities in by_type.items():
            if entity_type in type_names:
                names = [e["name"] for e in entities[:5]]
                output.append(f"- **{type_names[entity_type]}：** {', '.join(names)}")

    # 实体路径
    if kg_data.get("paths"):
        output.append("\n### 🛤️ 知识关联路径：")
        for idx, path in enumerate(kg_data["paths"][:3], 1):
            nodes = path["nodes"]
            rels = path["relationships"]

            path_str = nodes[0]["name"]
            for i, rel in enumerate(rels):
                path_str += f" → [{rel}] → {nodes[i+1]['name']}"

            output.append(f"{idx}. {path_str}")

    return "\n".join(output)


def kg_agent(state: TCMState) -> TCMState:
    """
    Knowledge Graph Agent

    查询知识图谱，提供实体关系信息

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    query = state["query"]
    intent = state.get("intent", "theory")
    retrieved_docs = state.get("retrieved_docs", [])

    logger.info(f"KG Agent 开始处理: query={query}, intent={intent}")

    # 检查 Neo4j 连接
    if not neo4j_client.verify_connection():
        logger.warning("Neo4j 未连接，跳过知识图谱查询")
        state["kg_results"] = None
        return state

    try:
        # 1. 从问题中提取实体
        entities = extract_entities_from_query(query)
        logger.info(f"提取到实体: {entities}")

        if not entities:
            logger.info("未提取到实体，跳过知识图谱查询")
            state["kg_results"] = None
            return state

        # 2. 查询知识图谱
        kg_data = {}

        # 查询第一个实体的详细信息
        main_entity = entities[0]

        # 如果是方剂，查询方剂详情
        if intent == "formula" or any(suffix in main_entity for suffix in ["汤", "丸", "散", "膏", "丹", "饮"]):
            formula_details = neo4j_client.query_formula_details(main_entity)
            if formula_details:
                kg_data["formula_details"] = formula_details
                logger.info(f"查询到方剂详情: {main_entity}")

        # 查询相关实体
        related_entities = neo4j_client.query_related_entities(
            entity_name=main_entity,
            max_depth=2
        )
        if related_entities:
            kg_data["related_entities"] = related_entities
            logger.info(f"查询到 {len(related_entities)} 个相关实体")

        # 如果有多个实体，查询它们之间的路径
        if len(entities) >= 2:
            paths = neo4j_client.query_path_between(
                entity1_name=entities[0],
                entity2_name=entities[1],
                max_depth=4
            )
            if paths:
                kg_data["paths"] = paths
                logger.info(f"查询到 {len(paths)} 条路径")

        # 3. 格式化结果
        if kg_data:
            formatted_result = format_kg_results(kg_data)
            state["kg_results"] = {
                "raw_data": kg_data,
                "formatted_text": formatted_result
            }
            logger.info("知识图谱查询完成")
        else:
            state["kg_results"] = None
            logger.info("未查询到知识图谱数据")

    except Exception as e:
        logger.error(f"知识图谱查询失败: {e}")
        state["kg_results"] = None

    return state
