"""
检索 Agent
调用 RAG 服务检索相关古籍内容
"""
import os
import logging
import asyncio
import time
from typing import List
import httpx

from ..state import TCMState, RetrievedDocument

# 配置日志
logger = logging.getLogger(__name__)

# RAG 服务地址
RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://localhost:8001")

# 查询长度限制（字符数）
MAX_QUERY_LENGTH = int(os.getenv("MAX_QUERY_LENGTH", "500"))


def validate_query_length(query: str) -> tuple[bool, str]:
    """
    验证查询长度

    Args:
        query: 用户查询

    Returns:
        (是否有效, 错误信息)
    """
    if len(query) > MAX_QUERY_LENGTH:
        return False, f"查询过长（{len(query)}字），请限制在{MAX_QUERY_LENGTH}字以内"
    return True, ""


async def retrieve_agent(state: TCMState) -> TCMState:
    """
    检索 Agent

    调用 RAG 服务检索相关古籍内容

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    query = state["query"]
    intent = state.get("intent", "theory")
    is_sensitive = state.get("is_sensitive", False)

    # 查询长度验证
    is_valid, error_msg = validate_query_length(query)
    if not is_valid:
        logger.warning(f"查询长度验证失败: {error_msg}")
        state["retrieved_docs"] = []
        state["error"] = error_msg
        return state

    logger.info(f"检索 Agent 开始处理: query={query}, intent={intent}")

    # 如果是敏感问题或一般性问题，跳过检索
    if is_sensitive or intent == "general":
        logger.info(f"跳过检索: intent={intent}")
        state["retrieved_docs"] = []
        return state

    # 重试配置
    max_retries = 3
    retry_delay = 2  # 秒

    for attempt in range(max_retries):
        try:
            # 调用 RAG 服务（增加超时时间，支持长时间的 embedding 计算）
            timeout = httpx.Timeout(
                connect=30.0,  # 连接超时
                read=120.0,    # 读取超时（embedding 可能需要较长时间）
                write=30.0,    # 写入超时
                pool=30.0      # 连接池超时
            )

            async with httpx.AsyncClient(timeout=timeout) as client:
                logger.info(f"调用 RAG 服务 (尝试 {attempt + 1}/{max_retries})")

                response = await client.post(
                    f"{RAG_SERVICE_URL}/retrieve",
                    json={
                        "query": query,
                        "intent": intent,
                        "top_k": 5
                    }
                )

                if response.status_code != 200:
                    logger.error(f"RAG 服务调用失败: {response.status_code} - {response.text}")

                    # 如果是 503 (服务不可用)，可能是索引未加载，尝试重试
                    if response.status_code == 503 and attempt < max_retries - 1:
                        logger.warning(f"服务不可用，{retry_delay} 秒后重试...")
                        await asyncio.sleep(retry_delay)
                        continue

                    state["retrieved_docs"] = []
                    state["error"] = f"检索服务异常: {response.status_code}"
                    return state

                result = response.json()
                results = result.get("results", [])

                # 转换为 RetrievedDocument
                retrieved_docs = [
                    RetrievedDocument(
                        text=doc["text"],
                        book_name=doc["book_name"],
                        chapter=doc.get("chapter"),
                        dynasty=doc.get("dynasty"),
                        score=doc.get("score", 0.0)
                    )
                    for doc in results
                ]

                state["retrieved_docs"] = retrieved_docs

                logger.info(f"检索完成，获得 {len(retrieved_docs)} 条结果")

                # 如果没有检索到结果
                if not retrieved_docs:
                    logger.warning("未检索到相关古籍内容")

                # 成功，跳出重试循环
                break

        except httpx.TimeoutException as e:
            logger.error(f"RAG 服务调用超时 (尝试 {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                logger.warning(f"{retry_delay} 秒后重试...")
                await asyncio.sleep(retry_delay)
                continue
            else:
                state["retrieved_docs"] = []
                state["error"] = "检索服务超时，请稍后重试"

        except httpx.RemoteProtocolError as e:
            logger.error(f"RAG 服务连接断开 (尝试 {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                logger.warning(f"{retry_delay} 秒后重试...")
                await asyncio.sleep(retry_delay)
                continue
            else:
                state["retrieved_docs"] = []
                state["error"] = "检索服务连接异常，请检查 RAG 服务状态"

        except Exception as e:
            logger.error(f"检索失败 (尝试 {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                logger.warning(f"{retry_delay} 秒后重试...")
                await asyncio.sleep(retry_delay)
                continue
            else:
                state["retrieved_docs"] = []
                state["error"] = f"检索失败: {str(e)}"

    return state


# 同步版本（用于非异步环境）
def retrieve_agent_sync(state: TCMState) -> TCMState:
    """
    检索 Agent（同步版本）

    Args:
        state: 当前状态

    Returns:
        更新后的状态
    """
    query = state["query"]
    intent = state.get("intent", "theory")
    is_sensitive = state.get("is_sensitive", False)

    # 查询长度验证
    is_valid, error_msg = validate_query_length(query)
    if not is_valid:
        logger.warning(f"查询长度验证失败: {error_msg}")
        state["retrieved_docs"] = []
        state["error"] = error_msg
        return state

    logger.info(f"检索 Agent 开始处理: query={query}, intent={intent}")

    # 如果是敏感问题或一般性问题，跳过检索
    if is_sensitive or intent == "general":
        logger.info(f"跳过检索: intent={intent}")
        state["retrieved_docs"] = []
        return state

    # 重试配置
    max_retries = 3
    retry_delay = 2  # 秒

    for attempt in range(max_retries):
        try:
            # 调用 RAG 服务（同步，增加超时时间）
            timeout = httpx.Timeout(
                connect=30.0,  # 连接超时
                read=120.0,    # 读取超时（embedding 可能需要较长时间）
                write=30.0,    # 写入超时
                pool=30.0      # 连接池超时
            )

            with httpx.Client(timeout=timeout) as client:
                logger.info(f"调用 RAG 服务 (尝试 {attempt + 1}/{max_retries})")

                response = client.post(
                    f"{RAG_SERVICE_URL}/retrieve",
                    json={
                        "query": query,
                        "intent": intent,
                        "top_k": 5
                    }
                )

                if response.status_code != 200:
                    logger.error(f"RAG 服务调用失败: {response.status_code} - {response.text}")

                    # 如果是 503 (服务不可用)，可能是索引未加载，尝试重试
                    if response.status_code == 503 and attempt < max_retries - 1:
                        logger.warning(f"服务不可用，{retry_delay} 秒后重试...")
                        time.sleep(retry_delay)
                        continue

                    state["retrieved_docs"] = []
                    state["error"] = f"检索服务异常: {response.status_code}"
                    return state

                result = response.json()
                results = result.get("results", [])

                # 转换为 RetrievedDocument
                retrieved_docs = [
                    RetrievedDocument(
                        text=doc["text"],
                        book_name=doc["book_name"],
                        chapter=doc.get("chapter"),
                        dynasty=doc.get("dynasty"),
                        score=doc.get("score", 0.0)
                    )
                    for doc in results
                ]

                state["retrieved_docs"] = retrieved_docs

                logger.info(f"检索完成，获得 {len(retrieved_docs)} 条结果")

                # 如果没有检索到结果
                if not retrieved_docs:
                    logger.warning("未检索到相关古籍内容")

                # 成功，跳出重试循环
                break

        except httpx.TimeoutException as e:
            logger.error(f"RAG 服务调用超时 (尝试 {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                logger.warning(f"{retry_delay} 秒后重试...")
                time.sleep(retry_delay)
                continue
            else:
                state["retrieved_docs"] = []
                state["error"] = "检索服务超时，请稍后重试"

        except httpx.RemoteProtocolError as e:
            logger.error(f"RAG 服务连接断开 (尝试 {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                logger.warning(f"{retry_delay} 秒后重试...")
                time.sleep(retry_delay)
                continue
            else:
                state["retrieved_docs"] = []
                state["error"] = "检索服务连接异常，请检查 RAG 服务状态"

        except Exception as e:
            logger.error(f"检索失败 (尝试 {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                logger.warning(f"{retry_delay} 秒后重试...")
                time.sleep(retry_delay)
                continue
            else:
                state["retrieved_docs"] = []
                state["error"] = f"检索失败: {str(e)}"

    return state
