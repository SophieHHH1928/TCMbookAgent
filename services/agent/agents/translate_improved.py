"""
翻译 Agent（改进版）
支持多模型降级：BianCang → Qwen-Max → DeepSeek

⚠️ 已废弃：请使用 translate_optimized.py（优化版）
优化版特性：
- 默认 qwen-turbo（成本降低 80%+）
- 并行翻译（速度提升 2-3 倍）
- 单条超时 10 秒
"""
import os
import logging
from typing import List, Dict, Optional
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
try:
    redis_client = redis.Redis(
        host=os.getenv("REDIS_HOST", "localhost"),
        port=int(os.getenv("REDIS_PORT", 6379)),
        db=0,
        decode_responses=True
    )
    redis_client.ping()
    REDIS_AVAILABLE = True
except:
    logger.warning("Redis 不可用，翻译缓存将被禁用")
    REDIS_AVAILABLE = False

# 翻译模型配置（按优先级排序，模型名从 .env 读取）
TRANSLATION_MODELS = []

# 1. 本地 BianCang 模型（需自行部署 SWIFT 服务，默认禁用）
_biancang_model = os.getenv("BIANCANG_MODEL")
if _biancang_model:
    TRANSLATION_MODELS.append({
        "name": "biancang",
        "display_name": "BianCang-Qwen2.5-7B",
        "api_base": os.getenv("BIANCANG_API_BASE", "http://localhost:8090/v1"),
        "api_key": os.getenv("BIANCANG_API_KEY", "EMPTY"),
        "model": _biancang_model,
        "priority": 1,
        "专业性": "高"
    })

# 2. Qwen 主模型（从 .env 读取，默认 qwen-max）
TRANSLATION_MODELS.append({
    "name": "qwen-primary",
    "display_name": "Qwen-Primary",
    "api_base": os.getenv("QWEN_API_BASE"),
    "api_key": os.getenv("QWEN_API_KEY"),
    "model": os.getenv("TRANSLATE_MODEL", os.getenv("PRIMARY_LLM_MODEL", "qwen-max")),
    "priority": 2,
    "专业性": "中"
})

# 3. Qwen 兜底模型（从 .env 读取）
_fallback = os.getenv("FALLBACK_LLM_MODEL")
if _fallback:
    TRANSLATION_MODELS.append({
        "name": "qwen-fallback",
        "display_name": "Qwen-Fallback",
        "api_base": os.getenv("QWEN_API_BASE"),
        "api_key": os.getenv("QWEN_API_KEY"),
        "model": _fallback,
        "priority": 3,
        "专业性": "中"
    })

# 4. DeepSeek 兜底
TRANSLATION_MODELS.append({
    "name": "deepseek-chat",
    "display_name": "DeepSeek-Chat",
    "api_base": os.getenv("DEEPSEEK_API_BASE"),
    "api_key": os.getenv("DEEPSEEK_API_KEY"),
    "model": "deepseek-chat",
    "priority": 4,
    "专业性": "中"
})

# 5. OpenAI 兜底
TRANSLATION_MODELS.append({
    "name": "openai",
    "display_name": "OpenAI",
    "api_base": os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1"),
    "api_key": os.getenv("OPENAI_API_KEY"),
    "model": os.getenv("OPENAI_MODEL", "gpt-3.5-turbo"),
    "priority": 5,
    "专业性": "中"
})

# 翻译系统提示词（改进版）
TRANSLATE_SYSTEM_PROMPT = """你是专业的中医古籍翻译专家，精通文言文和现代汉语。

**翻译原则**:
1. **准确性第一**: 准确传达原文含义，不增不减
2. **保留术语**: 保留所有中医专业术语（方剂名、药材名、病症名、脉象等）
3. **现代表达**: 使用现代汉语，流畅易懂，符合现代阅读习惯
4. **不加解释**: 只翻译，不添加任何解释、注释或额外信息
5. **保持结构**: 保持原文的逻辑结构和层次

**翻译示例**:

示例1:
原文: 太阳之为病，脉浮，头项强痛而恶寒。
译文: 太阳病的特征是：脉象浮，头部和颈项强直疼痛，并且怕冷。

示例2:
原文: 四君子汤：人参、白术、茯苓、甘草，治脾胃虚弱。
译文: 四君子汤由人参、白术、茯苓、炙甘草组成，用于治疗脾胃气虚证。

示例3:
原文: 脉浮者，病在表也；脉沉者，病在里也。
译文: 脉象浮的，说明病邪在体表；脉象沉的，说明病邪在体内。

现在请翻译以下古籍原文："""


def get_cache_key(text: str, prefix: str = "translate") -> str:
    """生成缓存键"""
    text_hash = hashlib.md5(text.encode()).hexdigest()
    return f"tcm:{prefix}:{text_hash}"


def get_from_cache(cache_key: str) -> Optional[Dict]:
    """从缓存获取翻译结果"""
    if not REDIS_AVAILABLE:
        return None

    try:
        cached = redis_client.get(cache_key)
        if cached:
            logger.info(f"从缓存获取翻译结果: {cache_key}")
            return json.loads(cached)
    except Exception as e:
        logger.warning(f"缓存读取失败: {e}")
    return None


def save_to_cache(cache_key: str, translation_data: Dict, ttl: int = 604800):
    """保存到缓存（默认 7 天）"""
    if not REDIS_AVAILABLE:
        return

    try:
        redis_client.setex(cache_key, ttl, json.dumps(translation_data, ensure_ascii=False))
        logger.info(f"保存翻译结果到缓存: {cache_key}")
    except Exception as e:
        logger.warning(f"缓存写入失败: {e}")


def translate_with_model(text: str, model_config: Dict) -> Optional[str]:
    """
    使用指定模型翻译

    Args:
        text: 古籍原文
        model_config: 模型配置

    Returns:
        翻译后的白话文，失败返回 None
    """
    try:
        client = OpenAI(
            api_key=model_config["api_key"],
            base_url=model_config["api_base"]
        )

        response = client.chat.completions.create(
            model=model_config["model"],
            messages=[
                {"role": "system", "content": TRANSLATE_SYSTEM_PROMPT},
                {"role": "user", "content": text}
            ],
            temperature=0.3,
            max_tokens=1024,
            timeout=30
        )

        translation = response.choices[0].message.content.strip()
        logger.info(f"✓ 使用 {model_config['display_name']} 翻译成功")

        return translation

    except Exception as e:
        logger.warning(f"✗ {model_config['display_name']} 翻译失败: {e}")
        return None


def translate_text(text: str) -> Dict:
    """
    翻译单个文本（带降级机制）

    Args:
        text: 古籍原文

    Returns:
        {
            "translated": "翻译文本",
            "model_used": "使用的模型",
            "success": True/False,
            "fallback_level": 降级级别
        }
    """
    # 检查缓存
    cache_key = get_cache_key(text)
    cached_result = get_from_cache(cache_key)

    if cached_result:
        return cached_result

    # 按优先级尝试各个模型
    for idx, model_config in enumerate(TRANSLATION_MODELS):
        logger.info(f"尝试使用 {model_config['display_name']} 翻译...")

        translation = translate_with_model(text, model_config)

        if translation:
            result = {
                "translated": translation,
                "model_used": model_config["display_name"],
                "success": True,
                "fallback_level": idx
            }

            # 保存到缓存
            save_to_cache(cache_key, result)

            return result

    # 所有模型都失败，返回原文
    logger.error("所有翻译模型都失败，返回原文")
    result = {
        "translated": text,
        "model_used": "原文（翻译失败）",
        "success": False,
        "fallback_level": len(TRANSLATION_MODELS)
    }

    return result


def translate_agent(state: TCMState) -> TCMState:
    """
    翻译 Agent（改进版）

    将检索到的古籍原文翻译为现代白话文
    支持多模型降级，确保始终有输出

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
    translation_stats = {
        "total": len(retrieved_docs),
        "success": 0,
        "failed": 0,
        "models_used": {}
    }

    # 翻译每个文档
    for idx, doc in enumerate(retrieved_docs):
        try:
            logger.info(f"翻译文档 {idx + 1}/{len(retrieved_docs)}: {doc.book_name}")

            # 翻译原文（带降级）
            translation_result = translate_text(doc.text)

            # 统计
            if translation_result["success"]:
                translation_stats["success"] += 1
            else:
                translation_stats["failed"] += 1

            model_used = translation_result["model_used"]
            translation_stats["models_used"][model_used] = \
                translation_stats["models_used"].get(model_used, 0) + 1

            translations.append({
                "original": doc.text,
                "translated": translation_result["translated"],
                "book_name": doc.book_name,
                "chapter": doc.chapter,
                "dynasty": doc.dynasty,
                "translation_model": model_used,
                "translation_success": translation_result["success"],
                "fallback_level": translation_result["fallback_level"]
            })

        except Exception as e:
            logger.error(f"翻译文档 {idx + 1} 失败: {e}")
            # 如果翻译失败，使用原文
            translations.append({
                "original": doc.text,
                "translated": doc.text,
                "book_name": doc.book_name,
                "chapter": doc.chapter,
                "dynasty": doc.dynasty,
                "translation_model": "原文（异常）",
                "translation_success": False,
                "fallback_level": 999
            })
            translation_stats["failed"] += 1

    state["translations"] = translations
    state["translation_stats"] = translation_stats

    logger.info(f"翻译完成: 成功 {translation_stats['success']}/{translation_stats['total']}")
    logger.info(f"使用模型统计: {translation_stats['models_used']}")

    return state
