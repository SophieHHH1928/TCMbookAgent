"""
LangGraph 工作流
定义多智能体协作流程
"""
import logging
from typing import Dict, Any

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from .state import TCMState
from .agents.intent import intent_agent
from .agents.retrieve import retrieve_agent_sync
from .agents.translate_optimized import translate_agent
from .agents.explain import explain_agent
from .agents.synthesize import synthesize_agent
from .agents.kg import kg_agent

# 配置日志
logger = logging.getLogger(__name__)


def should_retrieve(state: TCMState) -> str:
    """
    决策函数：是否需要检索

    Args:
        state: 当前状态

    Returns:
        下一个节点名称
    """
    intent = state.get("intent")
    is_sensitive = state.get("is_sensitive", False)

    # 敏感问题或一般性问题直接跳到合成
    if is_sensitive or intent == "general":
        logger.info(f"跳过检索和翻译: intent={intent}, is_sensitive={is_sensitive}")
        return "synthesize"

    # 其他情况需要检索
    return "retrieve"


def should_explain(state: TCMState) -> str:
    """
    决策函数：是否需要深度解释

    Args:
        state: 当前状态

    Returns:
        下一个节点名称
    """
    need_explanation = state.get("need_explanation", False)

    if need_explanation:
        logger.info("需要深度解释")
        return "explain"
    else:
        logger.info("不需要深度解释，直接合成")
        return "synthesize"


def create_workflow() -> StateGraph:
    """
    创建 LangGraph 工作流

    工作流程：
    1. intent_agent: 识别意图
    2. retrieve_agent: 检索古籍（条件）
    3. kg_agent: 查询知识图谱（并行）
    4. translate_agent: 翻译文言文（条件）
    5. explain_agent: 深度解释（条件）
    6. synthesize_agent: 合成最终回答

    Returns:
        StateGraph 实例
    """
    logger.info("创建 LangGraph 工作流")

    # 创建状态图
    workflow = StateGraph(TCMState)

    # 添加节点
    workflow.add_node("intent", intent_agent)
    workflow.add_node("retrieve", retrieve_agent_sync)
    workflow.add_node("kg", kg_agent)
    workflow.add_node("translate", translate_agent)
    workflow.add_node("explain", explain_agent)
    workflow.add_node("synthesize", synthesize_agent)

    # 设置入口点
    workflow.set_entry_point("intent")

    # 添加条件边：意图识别 -> 检索 or 合成
    workflow.add_conditional_edges(
        "intent",
        should_retrieve,
        {
            "retrieve": "retrieve",
            "synthesize": "synthesize"
        }
    )

    # 添加边：检索 -> 知识图谱（并行查询）
    workflow.add_edge("retrieve", "kg")

    # 添加边：知识图谱 -> 翻译
    workflow.add_edge("kg", "translate")

    # 添加条件边：翻译 -> 解释 or 合成
    workflow.add_conditional_edges(
        "translate",
        should_explain,
        {
            "explain": "explain",
            "synthesize": "synthesize"
        }
    )

    # 添加边：解释 -> 合成
    workflow.add_edge("explain", "synthesize")

    # 添加边：合成 -> 结束
    workflow.add_edge("synthesize", END)

    logger.info("LangGraph 工作流创建完成")

    return workflow


def compile_workflow() -> Any:
    """
    编译工作流

    Returns:
        编译后的工作流
    """
    workflow = create_workflow()

    # 使用内存检查点（可选，用于调试）
    memory = MemorySaver()

    # 编译工作流
    app = workflow.compile(checkpointer=memory)

    logger.info("LangGraph 工作流编译完成")

    return app


# 创建全局工作流实例
tcm_workflow = compile_workflow()


def run_workflow(query: str) -> Dict[str, Any]:
    """
    运行工作流

    Args:
        query: 用户问题

    Returns:
        最终状态
    """
    logger.info(f"开始运行工作流: {query}")

    # 初始化状态
    initial_state: TCMState = {
        "query": query,
        "intent": None,
        "is_personal_health": False,
        "is_sensitive": False,
        "retrieved_docs": None,
        "translations": None,
        "explanation": None,
        "kg_results": None,
        "final_answer": "",
        "error": None,
        "need_explanation": False,
        "cache_key": None
    }

    try:
        # 运行工作流
        config = {"configurable": {"thread_id": "default"}}
        final_state = tcm_workflow.invoke(initial_state, config)

        logger.info("工作流运行完成")

        return final_state

    except Exception as e:
        logger.error(f"工作流运行失败: {e}")
        return {
            **initial_state,
            "error": str(e),
            "final_answer": f"抱歉，处理您的问题时出现错误：{str(e)}"
        }
