"""
TCMbookAgent 监控模块
提供 Prometheus 指标暴露和系统监控功能
"""
from .metrics import (
    init_metrics,
    metrics_endpoint,
    record_retrieve_metrics,
    record_workflow_metrics,
    HTTP_REQUESTS_TOTAL,
    HTTP_REQUEST_DURATION,
    RAG_RETRIEVE_TOTAL,
    RAG_RETRIEVE_DURATION,
    AGENT_WORKFLOW_TOTAL,
    AGENT_WORKFLOW_DURATION,
    BOOKS_INDEXED,
    CHUNKS_INDEXED,
)

__all__ = [
    "init_metrics",
    "metrics_endpoint", 
    "record_retrieve_metrics",
    "record_workflow_metrics",
    "HTTP_REQUESTS_TOTAL",
    "HTTP_REQUEST_DURATION",
    "RAG_RETRIEVE_TOTAL",
    "RAG_RETRIEVE_DURATION",
    "AGENT_WORKFLOW_TOTAL",
    "AGENT_WORKFLOW_DURATION",
    "BOOKS_INDEXED",
    "CHUNKS_INDEXED",
]