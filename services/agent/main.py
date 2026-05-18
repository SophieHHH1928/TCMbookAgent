"""
主 FastAPI 服务
提供 /ask 接口，接收用户问题并返回回答
"""
import os
import logging
from typing import Optional
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from .workflow import run_workflow
from .state import UserRequest, AgentResponse

# 加载环境变量
load_dotenv()

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 获取项目根目录
BASE_DIR = Path(__file__).parent.parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

# 创建 FastAPI 应用
app = FastAPI(
    title="TCM Ancient Text Interpreter",
    description="中医古籍智能解读系统",
    version="1.0.0"
)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载静态文件
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR / "static")), name="static")


@app.on_event("startup")
async def startup_event():
    """服务启动时的初始化"""
    logger.info("=" * 60)
    logger.info("TCM Ancient Text Interpreter 启动中...")
    logger.info("=" * 60)

    # 检查环境变量
    required_env_vars = [
        "QWEN_API_KEY",
        "QWEN_API_BASE",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_API_BASE"
    ]

    missing_vars = [var for var in required_env_vars if not os.getenv(var)]

    if missing_vars:
        logger.warning(f"缺少环境变量: {', '.join(missing_vars)}")
        logger.warning("部分功能可能无法正常工作")
    else:
        logger.info("环境变量检查通过")

    logger.info("服务启动完成")
    logger.info("=" * 60)


async def serve_frontend():
    """返回前端页面的通用函数"""
    try:
        # 读取 HTML 文件
        html_path = FRONTEND_DIR / "templates" / "index.html"
        if html_path.exists():
            with open(html_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            # 获取统计信息
            try:
                import httpx
                rag_service_url = os.getenv("RAG_SERVICE_URL", "http://rag-service:8001")
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(f"{rag_service_url}/stats")
                    if response.status_code == 200:
                        rag_stats = response.json()
                        # 替换 HTML 中的统计信息
                        book_count = rag_stats.get("total_books", 0)
                        chunk_count = rag_stats.get("total_chunks", 0)
                        html_content = html_content.replace('<span id="bookCount" class="status-value">-</span>', f'<span id="bookCount" class="status-value">{book_count}</span>')
                        html_content = html_content.replace('<span id="chunkCount" class="status-value">-</span>', f'<span id="chunkCount" class="status-value">{chunk_count}</span>')
                        html_content = html_content.replace('<span id="serviceStatus" class="status-value loading">检查中...</span>', '<span id="serviceStatus" class="status-value online">✅ 在线</span>')
            except Exception as e:
                logger.warning(f"获取统计信息失败: {e}")
            
            return HTMLResponse(content=html_content)
        else:
            # 如果前端文件不存在，返回 API 信息
            return {
                "name": "TCM Ancient Text Interpreter",
                "version": "1.0.0",
                "description": "中医古籍智能解读系统",
                "endpoints": {
                    "ask": "/ask",
                    "health": "/health",
                    "docs": "/docs"
                }
            }
    except Exception as e:
        logger.error(f"加载前端页面失败: {e}")
        return {
            "name": "TCM Ancient Text Interpreter",
            "version": "1.0.0",
            "description": "中医古籍智能解读系统",
            "endpoints": {
                "ask": "/ask",
                "health": "/health",
                "docs": "/docs"
            }
        }


@app.get("/")
async def root():
    """根路径 - 返回前端页面"""
    return await serve_frontend()


@app.get("/tcm")
async def tcm_interface():
    """TCM 接口路径 - 返回前端页面"""
    return await serve_frontend()


@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "service": "tcm-agent"
    }


@app.post("/ask", response_model=AgentResponse)
async def ask(request: UserRequest):
    """
    处理用户问题

    Args:
        request: 用户请求

    Returns:
        Agent 响应
    """
    query = request.query.strip()

    if not query:
        raise HTTPException(status_code=400, detail="问题不能为空")

    # 查询长度限制（500字）
    MAX_QUERY_LENGTH = 500
    if len(query) > MAX_QUERY_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"问题过长（{len(query)}字），请限制在{MAX_QUERY_LENGTH}字以内"
        )

    logger.info(f"收到用户问题: {query}")

    try:
        # 运行工作流
        final_state = run_workflow(query)

        # 构建响应
        response = AgentResponse(
            answer=final_state.get("final_answer", "抱歉，无法生成回答"),
            intent=final_state.get("intent"),
            sources=None,  # 来源信息已包含在 answer 中
            warning=None
        )

        # 如果是个人健康问题，添加警告
        if final_state.get("is_personal_health"):
            response.warning = "本系统不提供诊疗服务，请咨询执业医师"

        logger.info(f"问题处理完成: intent={response.intent}")

        return response

    except Exception as e:
        logger.error(f"处理问题时出错: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"处理问题时出错: {str(e)}")


@app.get("/stats")
async def get_stats():
    """获取系统统计信息"""
    import httpx
    
    stats = {
        "total_queries": 0,
        "cache_hit_rate": 0.0,
        "avg_response_time": 0.0,
        "books_count": 0,
        "chunks_count": 0
    }
    
    # 从 RAG 服务获取统计信息
    try:
        rag_service_url = os.getenv("RAG_SERVICE_URL", "http://rag-service:8001")
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{rag_service_url}/stats")
            if response.status_code == 200:
                rag_stats = response.json()
                # 兼容不同的字段名
                if "books_count" in rag_stats:
                    stats["books_count"] = rag_stats["books_count"]
                elif "total_books" in rag_stats:
                    stats["books_count"] = rag_stats["total_books"]
                
                if "chunks_count" in rag_stats:
                    stats["chunks_count"] = rag_stats["chunks_count"]
                elif "total_chunks" in rag_stats:
                    stats["chunks_count"] = rag_stats["total_chunks"]
    except Exception as e:
        logger.warning(f"获取 RAG 统计信息失败: {e}")
    
    return stats


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")

    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level="info"
    )
