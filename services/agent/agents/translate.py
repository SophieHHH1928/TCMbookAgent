"""
翻译 Agent
调用 BianCang-Qwen2.5-7B-Instruct 将古籍文言文翻译为现代白话文
"""
import os
import logging
from typing import List, Dict
import redis
import hashlib
import json

from openai import OpenAI
from dotenv import load_dotenv

from ..state import TCMState, RetrievedDocument

# 加载环境变量
load_dotenv()

# 配置日志
logger = logging.getLogger(__name__)

# Redis 客户端
redis_client = redis.Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    db=0,
    decode_responses=True
)

# BianCang 服务地址（通过 SWIFT 部署）
BIANCANG_API_BASE = os.getenv("BIANCANG_API_BASE", "http://localhost:8090/v1")
BIANCANG_API_KEY = os.getenv("BIANCANG_API_KEY", "EMPTY")  # SWIFT 默认不需要 API Key

# 翻译系统提示词
TRANSLATE_SYSTEM_PROMPT = """你是一位中医古籍翻译专家。任务：将文言文古籍原文准确译为现代白话文。

**翻译要求：**
1. 保留所有专业术语（如"甘草"、"脉浮"、"气虚"等），不要替换或解释
2. 准确传达原文含义，不增不减
3. 使用现代汉语表达，流畅易懂
4. 不要添加任何解释、注释或额外信息
5. 保持原文的结构和逻辑

**示例：**
输入：四君子汤：人参、白术、茯苓、甘草，治脾胃虚弱。
输出：四君子汤由人参、白术、茯苓、炙甘草组成，用于治疗脾胃气虚证。

输入：脉浮者，病在表也。
输出：脉象浮的，说明病邪在体表。

现在请翻译以下古籍原文："""


def get_cache_key(text: str, prefix: str = "translate") -> str:
    """生成缓存键"""
    text_hash = hashlib.md5(text.encode()).hexdigest()
    return f"tcm:{prefix}:{text_hash}"


def get_from_cache(cache_key: str) -> str:
    """从缓存获取翻译结果"""
    try:
        cached = redis_client.get(cache_key)
        if cached:
            logger.info(f"从缓存获取翻译结果: {cache_key}")
            return cached
    except Exception as e:
        logger.warning(f"缓存读取失败: {e}")
    return None


def save_to_cache(cache_key: str, translation: str, ttl: int = 604800):
    """保存到缓存（默认 7 天）"""
    try:
        redis_client.setex(cache_key, ttl, translation)
        logger.info(f"保存翻译结果到缓存: {cache_key}")
    except Exception as e:
        logger.warning(f"缓存写入失败: {e}")


def translate_text(text: str) -> str:
    """
    翻译单个文本

    Args:
        text: 古籍原文

    Returns:
        翻译后的白话文
    """
    # 检查缓存
    cache_key = get_cache_key(text)
    cached_translation = get_from_cache(cache_key)

    if cached_translation:
        return cached_translation

    try:
        # 调用 BianCang 模型
        # TODO: Replace with real SWIFT client
        # 这里使用 OpenAI 兼容接口调用 SWIFT 部署的 BianCang
        client = OpenAI(
            api_key=BIANCANG_API_KEY,
            base_url=BIANCANG_API_BASE
        )

        response = client.chat.completions.create(
            model="biancang-qwen2.5-7b-instruct",  # SWIFT 部署的模型名
            messages=[
                {"role": "system", "content": TRANSLATE_SYSTEM_PROMPT},
                {"role": "user", "content": text}
            ],
            temperature=0.3,
            max_tokens=1024
        )

        translation = response.choices[0].message.content.strip()

        # 保存到缓存
        save_to_cache(cache_key, translation)

        return translation

    except Exception as e:
        logger.error(f"翻译失败: {e}")
        # 如果翻译失败，返回原文
        return text


def translate_agent(state: TCMState) -> TCMState:
    """
    翻译 Agent

    将检索到的古籍原文翻译为现代白话文

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    retrieved_docs = state.get("retrieved_docs", [])
    is_sensitive = state.get("is_sensitive", False)
    intent = state.get("intent", "theory")

    logger.info(f"翻译 Agent 开始处理，文档数量: {len(retrieved_docs)}")

    # 如果是敏感问题或一般性问题，跳过翻译
    if is_sensitive or intent == "general":
        logger.info(f"跳过翻译: intent={intent}")
        state["translations"] = []
        return state

    # 如果没有检索到文档，跳过翻译
    if not retrieved_docs:
        logger.warning("没有检索到文档，跳过翻译")
        state["translations"] = []
        return state

    translations = []

    # 翻译每个文档
    for idx, doc in enumerate(retrieved_docs):
        try:
            logger.info(f"翻译文档 {idx + 1}/{len(retrieved_docs)}: {doc.book_name}")

            # 翻译原文
            translated_text = translate_text(doc.text)

            translations.append({
                "original": doc.text,
                "translated": translated_text,
                "book_name": doc.book_name,
                "chapter": doc.chapter,
                "dynasty": doc.dynasty
            })

        except Exception as e:
            logger.error(f"翻译文档 {idx + 1} 失败: {e}")
            # 如果翻译失败，使用原文
            translations.append({
                "original": doc.text,
                "translated": doc.text,
                "book_name": doc.book_name,
                "chapter": doc.chapter,
                "dynasty": doc.dynasty
            })

    state["translations"] = translations

    logger.info(f"翻译完成，共 {len(translations)} 条")

    return state
