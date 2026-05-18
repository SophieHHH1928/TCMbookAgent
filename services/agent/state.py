"""
LangGraph State 定义
定义多智能体工作流的状态类型
"""
from typing import TypedDict, List, Optional, Dict, Literal
from pydantic import BaseModel, Field


# 意图类型
IntentType = Literal["formula", "symptom", "theory", "diagnosis", "general", "sensitive"]


class RetrievedDocument(BaseModel):
    """检索到的文档"""
    text: str = Field(..., description="古籍原文")
    book_name: str = Field(..., description="书名")
    chapter: Optional[str] = Field(default=None, description="章节")
    dynasty: Optional[str] = Field(default=None, description="朝代")
    score: float = Field(..., description="相似度分数")


class TCMState(TypedDict):
    """
    TCM Agent 工作流状态

    这个状态会在各个 Agent 之间传递和更新
    """
    # 用户输入
    query: str  # 用户问题

    # 意图识别结果
    intent: Optional[IntentType]  # 识别的意图类型
    is_personal_health: bool  # 是否涉及个人健康问题
    is_sensitive: bool  # 是否为敏感问题

    # 检索结果
    retrieved_docs: Optional[List[RetrievedDocument]]  # 检索到的古籍文档

    # 翻译结果
    translations: Optional[List[Dict[str, str]]]  # 文言文翻译结果 [{"original": "...", "translated": "..."}]

    # 深度解释（可选）
    explanation: Optional[str]  # 联网补充的深度解释

    # 知识图谱结果
    kg_results: Optional[Dict]  # 知识图谱查询结果

    # 最终回答
    final_answer: str  # 生成的最终回答

    # 错误信息
    error: Optional[str]  # 如果出错，记录错误信息

    # 元数据
    need_explanation: bool  # 是否需要深度解释
    cache_key: Optional[str]  # Redis 缓存键


class UserRequest(BaseModel):
    """用户请求"""
    query: str = Field(..., description="用户问题", min_length=1, max_length=500)


class AgentResponse(BaseModel):
    """Agent 响应"""
    answer: str = Field(..., description="回答内容")
    intent: Optional[str] = Field(default=None, description="识别的意图")
    sources: Optional[List[Dict[str, str]]] = Field(default=None, description="引用来源")
    warning: Optional[str] = Field(default=None, description="警告信息")
