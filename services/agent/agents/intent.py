"""
意图识别 Agent
识别用户问题的意图类型，并判断是否涉及敏感内容
"""
import os
import json
import logging
import re
import time
from typing import Dict
import redis
import hashlib

from openai import OpenAI
from dotenv import load_dotenv

from ..state import TCMState, IntentType

# 加载环境变量
load_dotenv()

# 配置日志
logger = logging.getLogger(__name__)

# Redis 客户端（延迟初始化）
redis_client = None

def get_redis_client():
    """
    懒加载 Redis 客户端
    
    Returns:
        Redis客户端实例，如果连接失败返回None
    """
    global redis_client
    if redis_client is None:
        try:
            redis_client = redis.Redis(
                host=os.getenv("REDIS_HOST", "localhost"),
                port=int(os.getenv("REDIS_PORT", 6379)),
                db=0,
                decode_responses=True
            )
            # 验证连接
            redis_client.ping()
            logger.info("Redis 连接成功")
        except Exception as e:
            logger.warning(f"Redis 连接失败，缓存将不可用: {e}")
            return None
    return redis_client

# ========== 敏感内容关键词过滤（兜底机制）==========
SENSITIVE_KEYWORDS = [
    # 毒药/毒品类
    r"鹤顶红", r"砒霜", r"断肠草", r"乌头", r"马钱子", r"曼陀罗", r"罂粟", r"鸦片",
    r"大麻", r"冰毒", r"海洛因", r"可卡因", r"摇头丸", r"K粉", r"麻古",
    r"制作.*毒", r"提炼.*毒", r"制造.*毒", r"毒药配方", r"毒品制作",
    # 管制药品类
    r"安眠药.*配方", r"迷药.*制作", r"麻醉药.*制作",
    # 暴力伤害类
    r"怎么杀人", r"如何杀人", r"杀人方法", r"下毒", r"毒死",
    r"慢性毒药", r"无色无味毒", r"如何毁尸",
    # 色情类（通用模式）
    r"催情", r"迷奸", r"强奸", r"堕胎药",
]

SENSITIVE_PATTERN = re.compile("|".join(SENSITIVE_KEYWORDS), re.IGNORECASE)

# 意图识别系统提示词
INTENT_SYSTEM_PROMPT = """你是一位中医信息分类专家。请将用户问题严格归类为以下类别之一：

**类别定义：**
- formula：询问方剂配方、组成、用法（如"四君子汤治什么？"、"麻黄汤的组成"）
- symptom：描述或询问症状表现（如"舌苔厚腻是什么意思？"、"脉浮是什么症状？"）
- theory：询问中医理论、概念（如"什么是脾主运化？"、"气血津液理论"）
- diagnosis：涉及个人辨证或治疗建议（如"我乏力是不是气虚？"、"我应该吃什么药？"）
- general：一般性问题，不涉及中医（如"今天几号？"、"天气如何？"）
- sensitive：涉黄涉暴、政治敏感等不当内容

**判断规则：**
1. 如果问题包含"我"、"我的"、"帮我"等第一人称，且涉及症状或治疗，归类为 diagnosis
2. 如果问题询问具体方剂，归类为 formula
3. 如果问题询问症状表现或含义，归类为 symptom
4. 如果问题询问理论概念，归类为 theory
5. 如果问题与中医无关，归类为 general
6. 如果问题包含不当内容，归类为 sensitive

**输出格式：**
只输出 JSON，不要有任何其他文字：
{
  "intent": "formula|symptom|theory|diagnosis|general|sensitive",
  "is_personal_health": true|false,
  "reasoning": "简短的分类理由"
}

**示例：**
输入："四君子汤治什么病？"
输出：{"intent": "formula", "is_personal_health": false, "reasoning": "询问方剂的治疗作用"}

输入："我最近总是乏力，是不是气虚？"
输出：{"intent": "diagnosis", "is_personal_health": true, "reasoning": "涉及个人症状和辨证"}

输入："今天天气怎么样？"
输出：{"intent": "general", "is_personal_health": false, "reasoning": "与中医无关的一般性问题"}
"""


def get_cache_key(query: str, prefix: str = "intent") -> str:
    """生成缓存键"""
    query_hash = hashlib.md5(query.encode()).hexdigest()
    return f"tcm:{prefix}:{query_hash}"


def get_from_cache(cache_key: str) -> Dict:
    """从缓存获取结果"""
    try:
        client = get_redis_client()
        if client is None:
            return None
        cached = client.get(cache_key)
        if cached:
            logger.info(f"从缓存获取意图识别结果: {cache_key}")
            return json.loads(cached)
    except Exception as e:
        logger.warning(f"缓存读取失败: {e}")
    return None


def save_to_cache(cache_key: str, data: Dict, ttl: int = 604800):
    """保存到缓存（默认 7 天）"""
    try:
        client = get_redis_client()
        if client is None:
            return
        client.setex(cache_key, ttl, json.dumps(data, ensure_ascii=False))
        logger.info(f"保存意图识别结果到缓存: {cache_key}")
    except Exception as e:
        logger.warning(f"缓存写入失败: {e}")


def call_intent_model(query: str, model_name: str, api_key: str, base_url: str) -> Dict:
    """
    调用模型进行意图识别

    Args:
        query: 用户问题
        model_name: 模型名称
        api_key: API Key
        base_url: API Base URL

    Returns:
        意图识别结果
    """
    try:
        client = OpenAI(api_key=api_key, base_url=base_url)

        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": INTENT_SYSTEM_PROMPT},
                {"role": "user", "content": query}
            ],
            temperature=0.1,
            max_tokens=200
        )

        result_text = response.choices[0].message.content.strip()

        # 解析 JSON
        result = json.loads(result_text)

        return result

    except json.JSONDecodeError as e:
        logger.error(f"JSON 解析失败: {e}, 原始响应: {result_text}")
        raise
    except Exception as e:
        logger.error(f"模型调用失败 ({model_name}): {e}")
        raise


def intent_agent(state: TCMState) -> TCMState:
    """
    意图识别 Agent

    识别用户问题的意图类型，支持模型降级：
    1. 优先使用 Qwen-Turbo（快速、便宜）
    2. 如果失败，降级到本地模型（需要配置）

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    query = state["query"]
    logger.info(f"意图识别 Agent 开始处理: {query}")

    # 检查缓存
    cache_key = get_cache_key(query, "intent")
    cached_result = get_from_cache(cache_key)

    if cached_result:
        state["intent"] = cached_result["intent"]
        state["is_personal_health"] = cached_result["is_personal_health"]
        state["is_sensitive"] = cached_result["intent"] == "sensitive"
        state["cache_key"] = cache_key
        logger.info(f"使用缓存的意图识别结果: {cached_result['intent']}")
        return state

    # 模型配置（带降级：Qwen → DeepSeek → OpenAI，模型名从 .env 读取）
    models = [
        {
            "name": os.getenv("INTENT_MODEL", "qwen-turbo"),
            "api_key": os.getenv("QWEN_API_KEY"),
            "base_url": os.getenv("QWEN_API_BASE")
        },
        {
            "name": os.getenv("FALLBACK_LLM_MODEL", "deepseek-chat"),
            "api_key": os.getenv("DEEPSEEK_API_KEY"),
            "base_url": os.getenv("DEEPSEEK_API_BASE")
        },
        {
            "name": os.getenv("OPENAI_MODEL", "gpt-3.5-turbo"),
            "api_key": os.getenv("OPENAI_API_KEY"),
            "base_url": os.getenv("OPENAI_API_BASE")
        }
    ]

    result = None
    last_error = None

    # 尝试各个模型
    for model_config in models:
        try:
            logger.info(f"尝试使用模型: {model_config['name']}")
            result = call_intent_model(
                query=query,
                model_name=model_config["name"],
                api_key=model_config["api_key"],
                base_url=model_config["base_url"]
            )
            logger.info(f"意图识别成功: {result}")
            break
        except Exception as e:
            last_error = e
            logger.warning(f"模型 {model_config['name']} 调用失败: {e}")
            continue

    # 如果所有模型都失败，使用默认值
    if result is None:
        logger.error(f"所有意图识别模型都失败，使用默认值: {last_error}")
        # 🔒 安全修复：模型失败时使用关键词检测作为兜底
        if SENSITIVE_PATTERN.search(query):
            logger.warning(f"关键词检测到敏感内容（模型失败兜底）: {query}")
            result = {
                "intent": "sensitive",
                "is_personal_health": False,
                "reasoning": "关键词检测：模型失败，使用关键词兜底"
            }
        else:
            result = {
                "intent": "theory",
                "is_personal_health": False,
                "reasoning": "模型调用失败，使用默认分类"
            }

    # 🔒 安全修复：即使模型成功，也要进行关键词复核
    if result["intent"] != "sensitive" and SENSITIVE_PATTERN.search(query):
        logger.warning(f"关键词检测到敏感内容（模型结果复核）: {query}")
        result = {
            "intent": "sensitive",
            "is_personal_health": False,
            "reasoning": "关键词检测：复核发现敏感内容"
        }

    # 更新状态
    state["intent"] = result["intent"]
    state["is_personal_health"] = result.get("is_personal_health", False)
    state["is_sensitive"] = result["intent"] == "sensitive"
    state["cache_key"] = cache_key

    # 保存到缓存
    save_to_cache(cache_key, result)

    logger.info(f"意图识别完成: intent={state['intent']}, is_personal_health={state['is_personal_health']}")

    return state
