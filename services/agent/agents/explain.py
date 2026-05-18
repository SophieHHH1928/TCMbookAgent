"""
解释 Agent
联网补充深度解释（仅当问题涉及机理时），支持模型降级
"""
import os
import logging
from typing import Optional

from openai import OpenAI
from dotenv import load_dotenv

from ..state import TCMState

# 加载环境变量
load_dotenv()

# 配置日志
logger = logging.getLogger(__name__)

# 解释系统提示词
EXPLAIN_SYSTEM_PROMPT = """你是一位中医药理专家。任务：为用户提供简洁、准确的中医药理解释。

**解释要求：**
1. 基于现代医学和中医理论，解释药物或方剂的作用机理
2. 语言简洁明了，避免过于专业的术语
3. 不超过 200 字
4. 不要提供诊疗建议
5. 如果不确定，说明"相关机理尚需进一步研究"

**示例：**
问题：为什么四君子汤能补气？
回答：四君子汤中人参、白术补脾益气，茯苓健脾渗湿，甘草调和诸药。现代研究表明，这些药物能增强消化功能，改善营养吸收，从而达到补气的效果。

现在请回答用户的问题："""


def check_need_explanation(query: str, intent: str) -> bool:
    """
    判断是否需要深度解释

    Args:
        query: 用户问题
        intent: 意图类型

    Returns:
        是否需要解释
    """
    # 包含"为什么"、"机理"、"原理"等关键词时需要解释
    keywords = ["为什么", "为何", "机理", "原理", "作用", "怎么", "如何"]

    for keyword in keywords:
        if keyword in query:
            return True

    return False


def call_explain_model(query: str, context: str, model_name: str, api_key: str, base_url: str) -> str:
    """
    调用模型生成解释

    Args:
        query: 用户问题
        context: 古籍上下文
        model_name: 模型名称
        api_key: API Key
        base_url: API Base URL

    Returns:
        解释内容
    """
    try:
        client = OpenAI(api_key=api_key, base_url=base_url)

        # 构建提示
        user_prompt = f"""用户问题：{query}

古籍记载：
{context}

请基于古籍记载和现代医学知识，简要解释相关机理。"""

        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": EXPLAIN_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            max_tokens=300
        )

        explanation = response.choices[0].message.content.strip()

        return explanation

    except Exception as e:
        logger.error(f"模型调用失败 ({model_name}): {e}")
        raise


def explain_agent(state: TCMState) -> TCMState:
    """
    解释 Agent

    联网补充深度解释，支持模型降级：
    1. 优先使用 Qwen-Max（高质量）
    2. 如果失败，降级到 DeepSeek-R1
    3. 如果仍失败，降级到本地 Qwen3-8B（需要配置）

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    query = state["query"]
    intent = state.get("intent", "theory")
    translations = state.get("translations", [])
    is_sensitive = state.get("is_sensitive", False)

    logger.info(f"解释 Agent 开始处理: query={query}, intent={intent}")

    # 如果是敏感问题或一般性问题，跳过解释
    if is_sensitive or intent == "general":
        logger.info(f"跳过解释: intent={intent}")
        state["explanation"] = None
        state["need_explanation"] = False
        return state

    # 判断是否需要解释
    need_explanation = check_need_explanation(query, intent)
    state["need_explanation"] = need_explanation

    if not need_explanation:
        logger.info("问题不需要深度解释")
        state["explanation"] = None
        return state

    # 如果没有翻译结果，跳过解释
    if not translations:
        logger.warning("没有翻译结果，跳过解释")
        state["explanation"] = None
        return state

    # 构建上下文（取前 3 条翻译结果）
    context_parts = []
    for idx, trans in enumerate(translations[:3]):
        context_parts.append(f"{idx + 1}. 《{trans['book_name']}》：{trans['translated']}")

    context = "\n".join(context_parts)

    # 模型配置（带降级，模型名从 .env 读取）
    models = [
        {
            "name": os.getenv("EXPLAIN_MODEL", os.getenv("PRIMARY_LLM_MODEL", "qwen-max")),
            "api_key": os.getenv("QWEN_API_KEY"),
            "base_url": os.getenv("QWEN_API_BASE")
        }
    ]
    # 如果有兜底模型，加入降级链
    _fallback = os.getenv("FALLBACK_LLM_MODEL")
    if _fallback:
        models.append({
            "name": _fallback,
            "api_key": os.getenv("QWEN_API_KEY"),
            "base_url": os.getenv("QWEN_API_BASE")
        })
    models.append({
        "name": "deepseek-chat",
        "api_key": os.getenv("DEEPSEEK_API_KEY"),
        "base_url": os.getenv("DEEPSEEK_API_BASE")
    })

    explanation = None
    last_error = None

    # 尝试各个模型
    for model_config in models:
        try:
            logger.info(f"尝试使用模型: {model_config['name']}")
            explanation = call_explain_model(
                query=query,
                context=context,
                model_name=model_config["name"],
                api_key=model_config["api_key"],
                base_url=model_config["base_url"]
            )
            logger.info(f"解释生成成功: {explanation[:100]}...")
            break
        except Exception as e:
            last_error = e
            logger.warning(f"模型 {model_config['name']} 调用失败: {e}")
            continue

    # 如果所有模型都失败，不提供解释
    if explanation is None:
        logger.error(f"所有解释模型都失败: {last_error}")
        explanation = None

    state["explanation"] = explanation

    logger.info(f"解释 Agent 完成: explanation={'有' if explanation else '无'}")

    return state
