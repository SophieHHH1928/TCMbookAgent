"""
解释 Agent（改进版）
结合古籍和对话数据，提供更好的解释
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

# 解释系统提示词（改进版，包含对话数据示例）
EXPLAIN_SYSTEM_PROMPT = """你是中医药理专家，擅长用现代医学和中医理论解释古籍内容。

**参考示例**（来自真实中医对话）:

示例1 - 方剂机理:
问: 四君子汤能补气的原理是什么？
答: 四君子汤中人参、白术补脾益气，茯苓健脾渗湿，甘草调和诸药。现代研究表明，这些药物能增强消化功能，改善营养吸收，从而达到补气的效果。脾胃为后天之本，气血生化之源，补脾即能补气。

示例2 - 辨证思路:
问: 为什么腹痛要分寒热虚实？
答: 中医认为腹痛的病因不同，治法也不同。寒性腹痛喜温喜按，用温经散寒；热性腹痛拒按，用清热化湿；虚性腹痛隐痛，用补益气血；实性腹痛剧烈，用行气消滞。这体现了中医"辨证论治"的核心思想。

示例3 - 症状机理:
问: 脉浮和脉沉分别说明什么？
答: 脉浮说明病邪在体表，正气抗邪于外，脉象浮于表；脉沉说明病邪在体内，正气内守，脉象沉于里。这是中医"表里辨证"的重要依据，指导我们选择解表或攻里的治法。

**解释原则**:
1. **结合古今**: 既要有中医理论，也要有现代医学解释
2. **简洁明了**: 150-200字，重点突出
3. **说明机理**: 重点解释"为什么"和"怎么起作用"
4. **不做诊疗**: 不提供具体诊疗建议
5. **通俗易懂**: 避免过于专业的术语，用大众能理解的语言

现在请基于以下信息进行解释："""


def check_need_explanation(query: str, intent: str, translations: list, similar_dialogues: list) -> bool:
    """
    判断是否需要深度解释（改进版）

    Args:
        query: 用户问题
        intent: 意图类型
        translations: 翻译结果
        similar_dialogues: 相似对话

    Returns:
        是否需要解释
    """
    # 1. 关键词触发（扩展）
    keywords = [
        "为什么", "为何", "机理", "原理", "作用", "怎么", "如何",
        "什么原因", "有什么用", "功效", "疗效", "道理", "依据",
        "能不能", "可以吗", "有用吗", "管用吗"
    ]

    for keyword in keywords:
        if keyword in query:
            return True

    # 2. 意图触发（方剂、症状类问题默认需要解释）
    if intent in ["formula", "symptom"]:
        logger.info(f"意图 {intent} 触发解释")
        return True

    # 3. 翻译结果较短时需要补充解释
    if translations and len(translations) > 0:
        first_translation = translations[0].get('translated', '')
        if len(first_translation) < 100:
            logger.info("翻译结果较短，需要补充解释")
            return True

    # 4. 有相似对话时，可以提供更好的解释
    if similar_dialogues and len(similar_dialogues) > 0:
        logger.info("找到相似对话，可以提供参考解释")
        return True

    return False


def call_explain_model(query: str, context: str, model_name: str, api_key: str, base_url: str) -> str:
    """
    调用模型生成解释

    Args:
        query: 用户问题
        context: 上下文（古籍+对话）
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

{context}

请基于以上信息，简要解释相关机理和原理。"""

        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": EXPLAIN_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            max_tokens=400
        )

        explanation = response.choices[0].message.content.strip()

        return explanation

    except Exception as e:
        logger.error(f"模型调用失败 ({model_name}): {e}")
        raise


def explain_agent(state: TCMState) -> TCMState:
    """
    解释 Agent（改进版）

    结合古籍翻译和相似对话，提供更好的解释
    支持模型降级：Qwen-Max → DeepSeek → OpenAI

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    query = state["query"]
    intent = state.get("intent", "theory")
    translations = state.get("translations", [])
    similar_dialogues = state.get("similar_dialogues", [])
    is_sensitive = state.get("is_sensitive", False)

    logger.info(f"解释 Agent 开始处理: query={query}, intent={intent}")

    # 如果是敏感问题或一般性问题，跳过解释
    if is_sensitive or intent == "general":
        logger.info(f"跳过解释: intent={intent}")
        state["explanation"] = None
        state["need_explanation"] = False
        return state

    # 判断是否需要解释（改进版）
    need_explanation = check_need_explanation(query, intent, translations, similar_dialogues)
    state["need_explanation"] = need_explanation

    if not need_explanation:
        logger.info("问题不需要深度解释")
        state["explanation"] = None
        return state

    # 构建上下文
    context_parts = []

    # 1. 古籍翻译（取前 2 条）
    if translations:
        context_parts.append("【古籍记载】")
        for idx, trans in enumerate(translations[:2]):
            context_parts.append(f"{idx + 1}. 《{trans['book_name']}》：{trans['translated']}")

    # 2. 相似对话（取前 2 条）
    if similar_dialogues:
        context_parts.append("\n【相似问题参考】")
        for idx, dialogue in enumerate(similar_dialogues[:2]):
            context_parts.append(f"{idx + 1}. 问：{dialogue['query']}")
            # 只取回答的前200字作为参考
            response_preview = dialogue['response'][:200]
            context_parts.append(f"   答：{response_preview}...")

    context = "\n".join(context_parts)

    # 如果没有任何上下文，跳过解释
    if not context.strip():
        logger.warning("没有上下文信息，跳过解释")
        state["explanation"] = None
        return state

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
    models.append({
        "name": os.getenv("OPENAI_MODEL", "gpt-3.5-turbo"),
        "api_key": os.getenv("OPENAI_API_KEY"),
        "base_url": os.getenv("OPENAI_API_BASE")
    })

    explanation = None
    last_error = None
    model_used = None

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
            model_used = model_config["name"]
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
        model_used = None

    state["explanation"] = explanation
    state["explanation_model"] = model_used

    logger.info(f"解释 Agent 完成: explanation={'有' if explanation else '无'}, model={model_used}")

    return state
