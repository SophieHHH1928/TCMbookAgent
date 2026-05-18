"""
Prometheus 指标暴露模块
为 TCMbookAgent 提供 /metrics 接口，暴露核心性能指标
"""
import time
import logging
from typing import Callable
from functools import wraps

from fastapi import Request, Response
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

logger = logging.getLogger(__name__)

# ========== 定义核心指标 ==========

# 1. HTTP 请求指标
HTTP_REQUESTS_TOTAL = Counter(
    'tcm_http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status_code', 'service']
)

HTTP_REQUEST_DURATION = Histogram(
    'tcm_http_request_duration_seconds',
    'HTTP request duration in seconds',
    ['method', 'endpoint', 'service'],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)

# 2. RAG 检索指标
RAG_RETRIEVE_TOTAL = Counter(
    'tcm_rag_retrieve_total',
    'Total RAG retrieve requests',
    ['retrieval_mode', 'status']
)

RAG_RETRIEVE_DURATION = Histogram(
    'tcm_rag_retrieve_duration_seconds',
    'RAG retrieve duration',
    ['retrieval_mode'],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5]
)

RAG_RESULTS_COUNT = Gauge(
    'tcm_rag_results_count',
    'Number of results returned',
    ['retrieval_mode']
)

# 3. Agent 工作流指标
AGENT_WORKFLOW_TOTAL = Counter(
    'tcm_agent_workflow_total',
    'Total workflow executions',
    ['intent', 'status']
)

AGENT_WORKFLOW_DURATION = Histogram(
    'tcm_agent_workflow_duration_seconds',
    'Workflow execution duration',
    ['intent'],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0]
)

AGENT_TRANSLATION_DURATION = Histogram(
    'tcm_agent_translation_duration_seconds',
    'Translation step duration',
    ['model_name'],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5]
)

# 4. 业务指标
BOOKS_INDEXED = Gauge(
    'tcm_books_indexed',
    'Number of books indexed'
)

CHUNKS_INDEXED = Gauge(
    'tcm_chunks_indexed',
    'Number of chunks indexed'
)

CACHE_HIT_RATE = Gauge(
    'tcm_cache_hit_rate',
    'Cache hit rate',
    ['cache_type']
)

# 5. 系统资源指标（通过 node_exporter 或 psutil 采集）
SYSTEM_CPU_PERCENT = Gauge(
    'tcm_system_cpu_percent',
    'System CPU usage percent'
)

SYSTEM_MEMORY_MB = Gauge(
    'tcm_system_memory_mb',
    'System memory usage in MB'
)

# ========== 中间件 ==========

async def metrics_middleware(request: Request, call_next: Callable):
    """
    FastAPI 中间件：自动记录所有请求的指标
    """
    start_time = time.time()
    
    # 执行请求
    response = await call_next(request)
    
    # 计算耗时
    duration = time.time() - start_time
    
    # 提取路径（去除查询参数）
    path = request.url.path
    method = request.method
    status_code = str(response.status_code)
    
    # 确定服务类型
    service = "agent" if ":8000" in str(request.base_url) else "rag"
    
    # 记录指标
    HTTP_REQUESTS_TOTAL.labels(
        method=method,
        endpoint=path,
        status_code=status_code,
        service=service
    ).inc()
    
    HTTP_REQUEST_DURATION.labels(
        method=method,
        endpoint=path,
        service=service
    ).observe(duration)
    
    return response


# ========== 辅助装饰器 ==========

def record_retrieve_metrics(retrieval_mode: str):
    """记录检索指标的装饰器"""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start = time.time()
            try:
                result = await func(*args, **kwargs)
                status = "success"
                
                # 记录结果数量
                if isinstance(result, dict) and "results" in result:
                    RAG_RESULTS_COUNT.labels(retrieval_mode=retrieval_mode).set(len(result["results"]))
                
                return result
            except Exception as e:
                status = "error"
                raise
            finally:
                duration = time.time() - start
                RAG_RETRIEVE_TOTAL.labels(retrieval_mode=retrieval_mode, status=status).inc()
                RAG_RETRIEVE_DURATION.labels(retrieval_mode=retrieval_mode).observe(duration)
        return wrapper
    return decorator


def record_workflow_metrics(intent: str):
    """记录工作流指标的装饰器"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            try:
                result = func(*args, **kwargs)
                status = "success"
                return result
            except Exception as e:
                status = "error"
                raise
            finally:
                duration = time.time() - start
                AGENT_WORKFLOW_TOTAL.labels(intent=intent, status=status).inc()
                AGENT_WORKFLOW_DURATION.labels(intent=intent).observe(duration)
        return wrapper
    return decorator


# ========== 指标端点 ==========

async def metrics_endpoint():
    """
    /metrics 端点处理器
    返回 Prometheus 格式的指标数据
    """
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# ========== 初始化函数 ==========

def init_metrics(app, books_count: int = 0, chunks_count: int = 0):
    """
    初始化指标系统
    
    Args:
        app: FastAPI 应用实例
        books_count: 索引的书籍数量
        chunks_count: 索引的文档块数量
    """
    # 注册中间件
    app.middleware("http")(metrics_middleware)
    
    # 注册 /metrics 端点
    app.add_route("/metrics", metrics_endpoint, methods=["GET"])
    
    # 设置初始业务指标
    BOOKS_INDEXED.set(books_count)
    CHUNKS_INDEXED.set(chunks_count)
    
    logger.info(f"✅ Prometheus 指标系统初始化完成: {books_count} 本书, {chunks_count} 个文档块")


def update_system_metrics():
    """更新系统资源指标（需要 psutil）"""
    try:
        import psutil
        SYSTEM_CPU_PERCENT.set(psutil.cpu_percent(interval=0.1))
        SYSTEM_MEMORY_MB.set(psutil.Process().memory_info().rss / 1024 / 1024)
    except ImportError:
        pass
