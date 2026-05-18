"""
合成 Agent
生成最终回答，确保可溯源和合规
"""
import logging
from typing import List, Dict

from ..state import TCMState

# 配置日志
logger = logging.getLogger(__name__)

# 免责声明
DISCLAIMER = "\n\n**【注意】** 本内容仅为古籍文献参考，请在执业医师指导下使用。"

# 个人健康警告
PERSONAL_HEALTH_WARNING = "⚠️ **本系统不提供诊疗服务。** 如有健康问题，请咨询执业医师。\n\n"

# 敏感内容回复
SENSITIVE_RESPONSE = "抱歉，您的问题包含不当内容，无法回答。"

# 一般性问题回复
GENERAL_RESPONSE_TEMPLATE = """您的问题似乎与中医古籍无关。

对于一般性问题（如"{query}"），建议您：
- 使用搜索引擎查询
- 咨询相关领域的专业人士

本系统专注于中医古籍知识解读，如有中医相关问题，欢迎继续提问。"""


def format_source(translation: Dict[str, str], index: int) -> str:
    """
    格式化单个来源

    Args:
        translation: 翻译结果
        index: 索引

    Returns:
        格式化的来源文本
    """
    book_name = translation.get("book_name", "未知")
    chapter = translation.get("chapter")
    dynasty = translation.get("dynasty")
    original = translation.get("original", "")
    translated = translation.get("translated", "")

    # 构建书籍信息
    book_info = f"《{book_name}》"
    if chapter:
        book_info += f"·{chapter}"
    if dynasty:
        book_info += f"（{dynasty}）"

    # 格式化输出
    result = f"\n### 来源 {index + 1}：{book_info}\n\n"
    result += f"**【原文】** {original}\n\n"
    result += f"**【白话】** {translated}\n"

    return result


def synthesize_agent(state: TCMState) -> TCMState:
    """
    合成 Agent

    生成最终回答，确保：
    1. 所有内容基于检索到的古籍原文
    2. 包含完整的出处信息
    3. 添加免责声明
    4. 对个人健康问题添加警告

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    query = state["query"]
    intent = state.get("intent", "theory")
    is_personal_health = state.get("is_personal_health", False)
    is_sensitive = state.get("is_sensitive", False)
    translations = state.get("translations") or []
    explanation = state.get("explanation")
    kg_results = state.get("kg_results")
    error = state.get("error")

    logger.info(f"合成 Agent 开始处理: intent={intent}, translations={len(translations)}, kg_results={kg_results is not None}")

    # 处理敏感问题
    if is_sensitive or intent == "sensitive":
        state["final_answer"] = SENSITIVE_RESPONSE
        logger.info("生成敏感内容回复")
        return state

    # 处理一般性问题
    if intent == "general":
        state["final_answer"] = GENERAL_RESPONSE_TEMPLATE.format(query=query)
        logger.info("生成一般性问题回复")
        return state

    # 处理错误情况
    if error:
        state["final_answer"] = f"抱歉，处理您的问题时出现错误：{error}\n\n请稍后重试或联系管理员。"
        logger.error(f"生成错误回复: {error}")
        return state

    # 处理无检索结果的情况
    if not translations:
        state["final_answer"] = (
            f"抱歉，未在所载古籍中找到关于「{query}」的相关记载。\n\n"
            "可能的原因：\n"
            "- 该内容不在当前古籍库中\n"
            "- 问题表述与古籍用语差异较大\n\n"
            "建议：\n"
            "- 尝试使用更传统的中医术语重新提问\n"
            "- 咨询专业中医师获取更准确的信息"
        )
        logger.warning("无检索结果，生成默认回复")
        return state

    # 构建最终回答
    answer_parts = []

    # 添加个人健康警告（如果需要）
    if is_personal_health:
        answer_parts.append(PERSONAL_HEALTH_WARNING)

    # 添加问题回应
    answer_parts.append(f"关于「{query}」，古籍中有以下记载：\n")

    # 添加所有来源
    for idx, translation in enumerate(translations):
        answer_parts.append(format_source(translation, idx))

    # 添加知识图谱结果（如果有）
    if kg_results and kg_results.get("formatted_text"):
        answer_parts.append(kg_results["formatted_text"])

    # 添加深度解释（如果有）
    if explanation:
        answer_parts.append(f"\n### 补充说明\n\n{explanation}\n")

    # 添加免责声明
    answer_parts.append(DISCLAIMER)

    final_answer = "".join(answer_parts)

    state["final_answer"] = final_answer

    logger.info(f"合成完成，回答长度: {len(final_answer)} 字符")

    return state
