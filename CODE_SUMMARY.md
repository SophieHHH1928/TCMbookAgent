# 中医古籍智能解读系统 - 代码结构与实现

## 📋 目录

- [项目结构](#项目结构)
- [核心模块](#核心模块)
- [数据流程](#数据流程)
- [关键实现](#关键实现)
- [扩展指南](#扩展指南)

---

## 📁 项目结构

```
TCMbookAgent/
├── services/
│   ├── agent/                  # 主 Agent 服务 (Port 8000)
│   │   ├── main.py             # FastAPI 入口
│   │   ├── state.py            # 状态定义
│   │   ├── workflow.py         # LangGraph 工作流
│   │   └── agents/             # 各个 Agent
│   │       ├── intent.py       # 意图识别
│   │       ├── retrieve.py     # 检索
│   │       ├── translate.py    # 翻译
│   │       ├── explain.py      # 解释
│   │       └── synthesize.py   # 合成
│   └── rag/                    # RAG 服务 (Port 8001)
│       ├── app.py              # FastAPI 入口
│       └── index_builder.py    # 索引构建
├── frontend/                   # 前端界面
│   ├── templates/              # HTML 模板
│   │   ├── tcm_frontend.html           # 传统风格界面
│   │   └── tcm_frontend_improved.html  # 现代化界面
│   └── static/                 # 静态资源
│       ├── css/                # 样式文件
│       └── js/                 # JavaScript 文件
├── data/
│   └── raw/
│       └── books/              # 古籍文本文件（软链接）
├── storage/
│   ├── chroma/                 # ChromaDB 向量库
│   └── metadata.db             # SQLite 元数据
├── models/                     # 模型缓存目录
├── scripts/
│   ├── build_index.py          # 索引构建脚本
│   └── test_system.py          # 系统测试脚本
├── docker-compose.yml          # Docker Compose 配置
├── Dockerfile.agent            # Agent 服务 Dockerfile
├── Dockerfile.rag              # RAG 服务 Dockerfile
├── requirements.txt            # Python 依赖
└── .env                        # 环境变量
```

---

## 🧩 核心模块

### 1. Agent 服务 (`services/agent/`)

#### `main.py` - FastAPI 入口

**功能**：
- 提供 HTTP API 接口
- 挂载前端静态文件
- 处理用户请求并调用工作流

**关键端点**：

```python
@app.get("/")
async def root():
    """返回前端 HTML 页面"""

@app.post("/ask")
async def ask(request: UserRequest):
    """处理用户问题"""

@app.get("/health")
async def health():
    """健康检查"""

@app.get("/stats")
async def stats():
    """系统统计信息"""
```

#### `workflow.py` - LangGraph 工作流

**功能**：
- 定义多智能体工作流
- 编排各个 Agent 的执行顺序
- 处理状态传递和错误处理

**工作流图**：

```python
workflow = StateGraph(TCMState)

# 添加节点
workflow.add_node("intent", intent_agent)
workflow.add_node("retrieve", retrieve_agent)
workflow.add_node("translate", translate_agent)
workflow.add_node("explain", explain_agent)
workflow.add_node("synthesize", synthesize_agent)

# 添加边
workflow.add_edge(START, "intent")
workflow.add_edge("intent", "retrieve")
workflow.add_edge("retrieve", "translate")
workflow.add_edge("translate", "explain")
workflow.add_edge("explain", "synthesize")
workflow.add_edge("synthesize", END)
```

#### `state.py` - 状态定义

**功能**：
- 定义工作流状态结构
- 管理各个 Agent 之间的数据传递

**状态结构**：

```python
class TCMState(TypedDict):
    user_query: str                    # 用户问题
    intent: str                        # 意图类型
    intent_confidence: float           # 意图置信度
    search_results: List[Dict]         # 检索结果
    translations: List[Dict]           # 翻译结果
    explanation: str                   # 机理解释
    final_answer: str                  # 最终回答
    warning: Optional[str]             # 警告信息
    sources: List[str]                 # 来源列表
```

#### `agents/` - 各个 Agent

##### `intent.py` - 意图识别 Agent

**功能**：
- 识别用户问题的意图类型
- 支持模型降级（Qwen-Turbo → 本地模型）
- 检测敏感内容和个人健康问题

**意图类型**：
- `formula` - 方剂查询
- `symptom` - 症状查询
- `theory` - 理论查询
- `diagnosis` - 诊断查询（会添加警告）

##### `retrieve.py` - 检索 Agent

**功能**：
- 调用 RAG 服务进行向量检索
- 返回最相关的古籍片段
- 支持 Redis 缓存

##### `translate.py` - 翻译 Agent

**功能**：
- 将古文翻译为白话文
- 调用 BianCang LLM 或其他翻译模型
- 支持批量翻译和缓存

##### `explain.py` - 解释 Agent

**功能**：
- 提供药理和机理解释
- 支持模型降级（Qwen-Max → DeepSeek-R1 → Qwen3-8B）
- 生成深度解读

##### `synthesize.py` - 合成 Agent

**功能**：
- 整合所有信息生成最终回答
- 添加免责声明和出处
- 格式化输出

---

### 2. RAG 服务 (`services/rag/`)

#### `app.py` - FastAPI 入口

**功能**：
- 提供向量检索 API
- 管理 ChromaDB 和 SQLite
- 支持多种 Embedding 模型

**关键端点**：

```python
@app.post("/search")
async def search(request: SearchRequest):
    """向量检索"""

@app.get("/stats")
async def stats():
    """索引统计信息"""

@app.get("/health")
async def health():
    """健康检查"""
```

#### `index_builder.py` - 索引构建

**功能**：
- 解析古籍文本文件
- 生成向量嵌入
- 构建 ChromaDB 索引
- 创建 SQLite 元数据

**关键函数**：

```python
def extract_chapters(content: str) -> List[Dict]:
    """提取章节内容"""
    # 支持 "属性：" 和 "内容：" 两种格式

def load_books(books_dir: Path) -> List[Dict]:
    """加载所有古籍文件"""
    # 支持 UTF-8, GBK, GB2312, GB18030 编码

def build_index(books: List[Dict], embed_model):
    """构建向量索引"""
    # 使用 LlamaIndex 和 ChromaDB
```

---

### 3. 前端界面 (`frontend/`)

#### `tcm_frontend.html` - 传统风格界面

**特点**：
- 中医古籍风格设计
- 登录系统（admin/admin）
- 多标签页布局：
  - 历史对话
  - 症状咨询
  - 生成报告
- 纯 HTML + CSS + JavaScript

**主要功能**：

```javascript
// 登录验证
loginBtn.addEventListener('click', () => {
    if (username === 'admin' && password === 'admin') {
        // 显示主界面
    }
});

// 症状咨询
symptomForm.addEventListener('submit', async (e) => {
    const response = await fetch('/query', {
        method: 'POST',
        body: JSON.stringify({
            user_id: 'frontend_user',
            question: symptomDesc,
            max_results: 5
        })
    });
});

// 加载历史记录
loadHistoryBtn.addEventListener('click', async () => {
    const response = await fetch('/history/frontend_user');
    // 显示历史记录和统计
});
```

#### `tcm_frontend_improved.html` - 现代化界面

**特点**：
- 使用 Vue 3 框架
- 响应式设计
- 实时状态监控
- 可折叠的结果区域

**主要功能**：

```javascript
const app = Vue.createApp({
    data() {
        return {
            queryData: { question: '' },
            result: null,
            loading: false,
            healthStatus: false,
            exampleQuestions: []
        }
    },
    methods: {
        async submitQuery() {
            // 提交查询
        },
        async checkHealth() {
            // 健康检查
        },
        async loadExamples() {
            // 加载示例
        }
    }
});
```

---

## 🔄 数据流程

### 完整查询流程

```
1. 用户输入问题
   ↓
2. FastAPI 接收请求 (main.py)
   ↓
3. 进入 LangGraph 工作流 (workflow.py)
   ↓
4. 意图识别 Agent (intent.py)
   - 调用 Qwen-Turbo API
   - 识别意图类型
   - 检测敏感内容
   ↓
5. 检索 Agent (retrieve.py)
   - 调用 RAG 服务 /search
   - 向量检索古籍片段
   - 返回 Top-K 结果
   ↓
6. 翻译 Agent (translate.py)
   - 调用 BianCang LLM
   - 将古文翻译为白话文
   - 缓存翻译结果
   ↓
7. 解释 Agent (explain.py)
   - 调用 Qwen-Max API
   - 生成药理解释
   - 支持模型降级
   ↓
8. 合成 Agent (synthesize.py)
   - 整合所有信息
   - 添加免责声明
   - 格式化输出
   ↓
9. 返回结果给用户
```

### RAG 检索流程

```
1. 接收查询请求
   ↓
2. 生成查询向量
   - OpenAI Embedding API
   - 或 HuggingFace BGE 模型
   ↓
3. ChromaDB 向量检索
   - 计算余弦相似度
   - 返回 Top-K 结果
   ↓
4. SQLite 元数据查询
   - 获取书名、朝代、章节
   ↓
5. 合并结果返回
```

---

## 🔑 关键实现

### 1. 模型降级机制

**位置**：`agents/intent.py`, `agents/explain.py`

**实现**：

```python
models = [
    {
        "name": "qwen-turbo",
        "api_key": os.getenv("QWEN_API_KEY"),
        "base_url": os.getenv("QWEN_API_BASE")
    },
    {
        "name": "deepseek-r1",
        "api_key": os.getenv("DEEPSEEK_API_KEY"),
        "base_url": os.getenv("DEEPSEEK_API_BASE")
    }
]

for model_config in models:
    try:
        client = OpenAI(
            api_key=model_config["api_key"],
            base_url=model_config["base_url"]
        )
        response = client.chat.completions.create(...)
        break  # 成功则退出
    except Exception as e:
        logger.warning(f"模型 {model_config['name']} 调用失败: {e}")
        continue  # 尝试下一个模型
```

### 2. Redis 缓存

**位置**：`agents/retrieve.py`, `agents/translate.py`

**实现**：

```python
import redis
import hashlib
import json

redis_client = redis.Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    decode_responses=True
)

def get_cache(key: str):
    """获取缓存"""
    cache_key = hashlib.md5(key.encode()).hexdigest()
    cached = redis_client.get(cache_key)
    if cached:
        return json.loads(cached)
    return None

def set_cache(key: str, value: dict, ttl: int = 604800):
    """设置缓存（默认 7 天）"""
    cache_key = hashlib.md5(key.encode()).hexdigest()
    redis_client.setex(
        cache_key,
        ttl,
        json.dumps(value, ensure_ascii=False)
    )
```

### 3. 多编码支持

**位置**：`services/rag/index_builder.py`

**实现**：

```python
def load_books(books_dir: Path) -> List[Dict]:
    encodings = ['utf-8', 'gbk', 'gb2312', 'gb18030']

    for file_path in books_dir.glob("*.txt"):
        content = None
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    content = f.read()
                logger.info(f"成功使用 {encoding} 编码读取: {file_path.name}")
                break
            except UnicodeDecodeError:
                continue

        if content is None:
            logger.error(f"无法读取文件（尝试了所有编码）: {file_path.name}")
            continue
```

### 4. 章节提取

**位置**：`services/rag/index_builder.py`

**实现**：

```python
def extract_chapters(content: str) -> List[Dict]:
    # 支持 "属性：" 和 "内容：" 两种格式
    pattern = r'书名：(.*?)\n朝代：(.*?)\n作者：(.*?)\n(?:内容|属性)：(.*?)(?=\n书名：|\Z)'
    matches = re.findall(pattern, content, re.DOTALL)

    chapters = []
    for match in matches:
        book_name, dynasty, author, chapter_content = match

        # 按章节分割
        chapter_pattern = r'(第[一二三四五六七八九十百千]+[章节卷篇].*?)\n(.*?)(?=第[一二三四五六七八九十百千]+[章节卷篇]|\Z)'
        chapter_matches = re.findall(chapter_pattern, chapter_content, re.DOTALL)

        for chapter_title, chapter_text in chapter_matches:
            chapters.append({
                "book_name": book_name.strip(),
                "dynasty": dynasty.strip(),
                "author": author.strip(),
                "chapter": chapter_title.strip(),
                "content": chapter_text.strip()
            })

    return chapters
```

### 5. Embedding 模型切换

**位置**：`services/rag/index_builder.py`, `services/rag/app.py`

**实现**：

```python
def init_embedding_model():
    provider = os.getenv("EMBEDDING_PROVIDER", "huggingface")

    if provider == "openai":
        from llama_index.embeddings.openai import OpenAIEmbedding
        return OpenAIEmbedding(
            model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
            api_key=os.getenv("OPENAI_API_KEY"),
            api_base=os.getenv("OPENAI_API_BASE")
        )
    else:
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding
        return HuggingFaceEmbedding(
            model_name="BAAI/bge-m3",
            cache_folder="./models"
        )
```

---

## 🛠️ 扩展指南

### 添加新的 Agent

1. **创建 Agent 文件**

在 `services/agent/agents/` 创建新文件，例如 `my_agent.py`：

```python
from typing import Dict
from ..state import TCMState
import logging

logger = logging.getLogger(__name__)

def my_agent(state: TCMState) -> Dict:
    """
    我的自定义 Agent

    Args:
        state: 当前工作流状态

    Returns:
        更新后的状态字典
    """
    logger.info("执行 my_agent")

    # 从状态中获取数据
    user_query = state["user_query"]

    # 执行自定义逻辑
    result = do_something(user_query)

    # 返回更新后的状态
    return {
        "my_result": result
    }
```

2. **更新状态定义**

在 `services/agent/state.py` 添加新字段：

```python
class TCMState(TypedDict):
    # ... 现有字段 ...
    my_result: Optional[str]  # 新增字段
```

3. **添加到工作流**

在 `services/agent/workflow.py` 中：

```python
from .agents.my_agent import my_agent

# 添加节点
workflow.add_node("my_agent", my_agent)

# 添加边
workflow.add_edge("previous_agent", "my_agent")
workflow.add_edge("my_agent", "next_agent")
```

4. **更新 `__init__.py`**

在 `services/agent/agents/__init__.py` 导出：

```python
from .my_agent import my_agent

__all__ = [
    # ... 现有导出 ...
    "my_agent"
]
```

### 自定义提示词

所有 Agent 的系统提示词都在各自文件中定义：

```python
SYSTEM_PROMPT = """
你是一个中医古籍专家...
"""

response = client.chat.completions.create(
    model="qwen-turbo",
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query}
    ]
)
```

### 添加新的 API 端点

在 `services/agent/main.py` 中：

```python
@app.post("/my-endpoint")
async def my_endpoint(request: MyRequest):
    """
    自定义端点
    """
    try:
        # 处理请求
        result = process_request(request)

        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        logger.error(f"处理失败: {e}")
        return {
            "success": False,
            "error": str(e)
        }
```

### 优化索引构建

修改 `services/rag/index_builder.py` 中的参数：

```python
# 分块大小
chunk_size = 512  # 默认 512 tokens

# 重叠大小
chunk_overlap = 50  # 默认 50 tokens

# Top-K 结果数
top_k = 5  # 默认返回 5 条结果
```

---

## 📊 性能优化建议

### 1. Redis 缓存优化

```python
# 调整 TTL（生存时间）
CACHE_TTL = {
    "intent": 86400,      # 意图识别：1 天
    "search": 604800,     # 检索结果：7 天
    "translation": 2592000  # 翻译结果：30 天
}
```

### 2. 索引优化

```python
# 使用更小的 chunk_size 提高精度
chunk_size = 256

# 增加 Top-K 提高召回率
top_k = 10
```

### 3. 模型选择

```python
# 开发环境：使用快速模型
INTENT_MODEL = "qwen-turbo"
EXPLAIN_MODEL = "qwen-plus"

# 生产环境：使用高质量模型
INTENT_MODEL = "qwen-max"
EXPLAIN_MODEL = "qwen-max"
```

---

## 🔍 调试技巧

### 1. 启用详细日志

```python
import logging

logging.basicConfig(
    level=logging.DEBUG,  # 改为 DEBUG
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
```

### 2. 查看工作流状态

```python
# 在每个 Agent 中打印状态
logger.debug(f"当前状态: {json.dumps(state, ensure_ascii=False, indent=2)}")
```

### 3. 测试单个 Agent

```python
# 直接调用 Agent 函数
from services.agent.agents.intent import intent_agent
from services.agent.state import TCMState

state = TCMState(user_query="四君子汤治什么病？")
result = intent_agent(state)
print(result)
```

---

## 📚 相关资源

- **LangGraph 文档**: https://langchain-ai.github.io/langgraph/
- **LlamaIndex 文档**: https://docs.llamaindex.ai/
- **ChromaDB 文档**: https://docs.trychroma.com/
- **FastAPI 文档**: https://fastapi.tiangolo.com/

---

**最后更新**：2026-01-14
**版本**：v1.2.0