# TCM Ancient Text Interpreter

中医古籍智能解读系统 - 基于 LangGraph 1.0+ 和 LlamaIndex 的多智能体 RAG 系统

## 🎯 项目简介

本系统旨在为用户提供可溯源、安全、不越界的中医古籍知识参考。通过自然语言提问（如"脾虚怎么治？"），系统会：

1. **精准识别意图**：自动分类问题类型（方剂/症状/理论/辨证）
2. **智能检索古籍**：从 500+ 中医古籍中检索最相关原文
3. **文言翻译**：使用 BianCang-Qwen2.5-7B 将古文翻译为白话文
4. **联网补充**：按需提供药理解释（支持模型降级）
5. **可溯源输出**：所有回答必须包含古籍出处和免责声明

## 🏗️ 系统架构

```
┌─────────────┐
│   用户请求   │
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────────┐
│         主 Agent 服务 (Port 8000)        │
│  ┌────────────────────────────────────┐ │
│  │      LangGraph 工作流              │ │
│  │  ┌──────────────────────────────┐ │ │
│  │  │ 1. 意图识别 Agent (带降级)    │ │ │
│  │  │    Qwen-Turbo → 本地模型     │ │ │
│  │  └──────────────────────────────┘ │ │
│  │  ┌──────────────────────────────┐ │ │
│  │  │ 2. 检索 Agent                │ │ │
│  │  │    调用 RAG 服务             │ │ │
│  │  └──────────────────────────────┘ │ │
│  │  ┌──────────────────────────────┐ │ │
│  │  │ 3. 翻译 Agent                │ │ │
│  │  │    调用 BianCang LLM         │ │ │
│  │  └──────────────────────────────┘ │ │
│  │  ┌──────────────────────────────┐ │ │
│  │  │ 4. 解释 Agent (带降级)       │ │ │
│  │  │    Qwen-Max → DeepSeek-R1    │ │ │
│  │  └──────────────────────────────┘ │ │
│  │  ┌──────────────────────────────┐ │ │
│  │  │ 5. 合成 Agent                │ │ │
│  │  │    生成可溯源回答            │ │ │
│  │  └──────────────────────────────┘ │ │
│  └────────────────────────────────────┘ │
└─────────────────────────────────────────┘
       │                    │
       ▼                    ▼
┌─────────────┐      ┌─────────────┐
│ RAG 服务    │      │ Redis 缓存  │
│ (Port 8001) │      │ (Port 6379) │
│             │      │             │
│ LlamaIndex  │      │ 缓存:       │
│ ChromaDB    │      │ - 意图识别  │
│ SQLite      │      │ - 检索结果  │
│ bge-m3      │      │ - 翻译结果  │
└─────────────┘      └─────────────┘
       │
       ▼
┌─────────────┐
│ BianCang    │
│ LLM 服务    │
│ (Port 8090) │
│             │
│ SWIFT 部署  │
│ Qwen2.5-7B  │
└─────────────┘
```

## 📦 技术栈

- **Python**: 3.13
- **LangGraph**: 1.0.5 (多智能体工作流)
- **LlamaIndex**: 0.12.10 (RAG 框架)
- **ChromaDB**: 1.4.0 (向量数据库)
- **SQLite**: 元数据存储
- **Redis**: 缓存服务
- **FastAPI**: Web 框架
- **Docker**: 容器化部署

### 模型配置

- **嵌入模型**: BAAI/bge-m3
- **翻译模型**: BianCang-Qwen2.5-7B-Instruct (本地 SWIFT 部署)
- **意图识别**: Qwen-Turbo (云端) → 本地模型 (降级)
- **深度解释**: Qwen-Max → DeepSeek-R1 → Qwen3-8B (降级链)

## 🚀 快速开始

### 1. 环境准备

确保已安装：
- Python 3.13+
- Docker & Docker Compose
- NVIDIA GPU (用于 BianCang LLM，可选)

### 2. 配置环境变量

编辑 `.env` 文件，配置 API Keys：

```bash
# API Keys
QWEN_API_KEY=your_qwen_api_key
QWEN_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
DEEPSEEK_API_KEY=your_deepseek_api_key
DEEPSEEK_API_BASE=https://api.deepseek.com/v1

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379

# BianCang LLM
BIANCANG_API_BASE=http://localhost:8090/v1
BIANCANG_API_KEY=EMPTY

# RAG Service
RAG_SERVICE_URL=http://localhost:8001
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

### 4. 构建索引

首次运行需要构建向量索引（约需 10-30 分钟，取决于古籍数量）：

```bash
python scripts/build_index.py
```

这将：
- 解析 `data/raw/books/` 目录下的所有古籍文件
- 使用 bge-m3 生成向量嵌入
- 构建 ChromaDB 向量索引
- 创建 SQLite 元数据数据库

### 5. 启动服务

#### 方式 1：使用 Python 启动脚本（推荐本地开发）

**一键启动所有服务**：

```bash
python start_local.py
```

这个脚本会自动：
- ✅ 检查 Python 版本和依赖
- ✅ 检查向量索引（如未构建会提示）
- ✅ 启动 Redis 服务
- ✅ 启动 RAG 服务 (Port 8001)
- ✅ 启动 Agent 服务 (Port 8000)
- ✅ 自动打开浏览器访问前端
- ✅ 支持 Ctrl+C 优雅停止所有服务

**访问地址**：
- 前端界面: http://localhost:8000
- Agent API 文档: http://localhost:8000/docs
- RAG API 文档: http://localhost:8001/docs

#### 方式 2：Docker Compose（推荐生产环境）

```bash
# 启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

#### 方式 3：手动启动（高级用户）

启动 Redis：
```bash
redis-server --daemonize yes
```

启动 RAG 服务（终端 1）：
```bash
python -m uvicorn services.rag.app:app --host 0.0.0.0 --port 8001
```

启动 Agent 服务（终端 2）：
```bash
python -m uvicorn services.agent.main:app --host 0.0.0.0 --port 8000
```

启动 BianCang LLM（可选，需要 GPU）：
```bash
# 使用 SWIFT 部署
swift deploy \
  --model_type qwen2_5-7b-instruct \
  --model_id_or_path /path/to/BianCang-Qwen2.5-7B-Instruct \
  --port 8090 \
  --host 0.0.0.0
```

### 6. 测试系统

访问 API 文档：
```
http://localhost:8000/docs
```

使用 curl 测试：
```bash
curl -X POST "http://localhost:8000/ask" \
  -H "Content-Type: application/json" \
  -d '{"query": "四君子汤治什么病？"}'
```

## 📖 API 文档

### POST /ask

提交用户问题，获取回答。

**请求体：**
```json
{
  "query": "脾虚怎么治？"
}
```

**响应：**
```json
{
  "answer": "关于「脾虚怎么治？」，古籍中有以下记载：\n\n### 来源 1：《太平惠民和剂局方》...",
  "intent": "diagnosis",
  "sources": null,
  "warning": "本系统不提供诊疗服务，请咨询执业医师"
}
```

### GET /health

健康检查。

**响应：**
```json
{
  "status": "healthy",
  "service": "tcm-agent"
}
```

### GET /stats

获取系统统计信息。

## 🔒 安全与合规

### 禁止行为

系统严格遵守以下规则：

1. **不提供诊疗服务**：对于涉及个人健康的问题，系统会添加警告并拒绝提供诊断
2. **不生成无依据内容**：所有回答必须基于检索到的古籍原文
3. **不处理敏感内容**：涉黄涉暴、政治敏感等问题会被拒绝
4. **不跳过免责声明**：所有回答都包含免责声明

### 免责声明

所有回答都会自动添加：

```
【注意】本内容仅为古籍文献参考，请在执业医师指导下使用。
```

对于个人健康问题，还会添加：

```
⚠️ 本系统不提供诊疗服务。如有健康问题，请咨询执业医师。
```

## 🛠️ 开发指南

### 项目结构

```
tcm-ancient-text/
├── docker-compose.yml          # Docker Compose 配置
├── Dockerfile.agent            # Agent 服务 Dockerfile
├── Dockerfile.rag              # RAG 服务 Dockerfile
├── requirements.txt            # Python 依赖
├── .env                        # 环境变量
├── services/
│   ├── agent/                  # 主 Agent 服务
│   │   ├── main.py             # FastAPI 入口
│   │   ├── state.py            # 状态定义
│   │   ├── workflow.py         # LangGraph 工作流
│   │   └── agents/             # 各个 Agent
│   │       ├── intent.py       # 意图识别
│   │       ├── retrieve.py     # 检索
│   │       ├── translate.py    # 翻译
│   │       ├── explain.py      # 解释
│   │       └── synthesize.py   # 合成
│   └── rag/                    # RAG 服务
│       ├── app.py              # FastAPI 入口
│       └── index_builder.py    # 索引构建
├── data/
│   └── raw/
│       └── books/              # 古籍文本文件（软链接）
├── storage/
│   ├── chroma/                 # ChromaDB 向量库
│   └── metadata.db             # SQLite 元数据
├── models/                     # 模型缓存目录
└── scripts/
    └── build_index.py          # 索引构建脚本
```

### 添加新的 Agent

1. 在 `services/agent/agents/` 创建新的 Agent 文件
2. 实现 Agent 函数，接收 `TCMState` 并返回更新后的状态
3. 在 `workflow.py` 中添加节点和边
4. 更新 `__init__.py` 导出

### 自定义提示词

所有 Agent 的系统提示词都硬编码在各自的文件中：

- 意图识别：`services/agent/agents/intent.py` → `INTENT_SYSTEM_PROMPT`
- 翻译：`services/agent/agents/translate.py` → `TRANSLATE_SYSTEM_PROMPT`
- 解释：`services/agent/agents/explain.py` → `EXPLAIN_SYSTEM_PROMPT`

### 配置模型降级

在各个 Agent 文件中修改 `models` 列表：

```python
models = [
    {
        "name": "primary-model",
        "api_key": os.getenv("PRIMARY_API_KEY"),
        "base_url": os.getenv("PRIMARY_API_BASE")
    },
    {
        "name": "fallback-model",
        "api_key": os.getenv("FALLBACK_API_KEY"),
        "base_url": os.getenv("FALLBACK_API_BASE")
    }
]
```

## 📊 性能优化

### Redis 缓存

系统使用 Redis 缓存三类结果（TTL=7天）：

1. **意图识别结果**：避免重复调用意图识别模型
2. **检索结果**：相同问题直接返回缓存
3. **翻译结果**：相同古文片段不重复翻译

### 索引优化

- **分块大小**：512 tokens（可在 `index_builder.py` 调整）
- **重叠大小**：50 tokens
- **Top-K**：默认返回 5 条结果

## 🐛 故障排查

### 问题：索引构建失败

**原因**：古籍文件格式不正确或嵌入模型下载失败

**解决**：
1. 检查 `data/raw/books/` 目录是否存在且包含 `.txt` 文件
2. 确保网络可以访问 HuggingFace 下载 bge-m3 模型
3. 查看日志：`python scripts/build_index.py`

### 问题：BianCang LLM 无法启动

**原因**：GPU 不可用或 SWIFT 安装失败

**解决**：
1. 检查 NVIDIA GPU：`nvidia-smi`
2. 手动安装 SWIFT：`pip install ms-swift[llm]`
3. 使用 CPU 模式（性能较差）：修改 `docker-compose.yml` 移除 GPU 配置

### 问题：RAG 服务返回空结果

**原因**：索引未构建或查询词与古籍用语差异大

**解决**：
1. 确认索引已构建：`curl http://localhost:8001/stats`
2. 尝试使用更传统的中医术语
3. 检查 ChromaDB 数据：`ls storage/chroma/`

## 📝 TODO

- [ ] 添加用户反馈机制
- [ ] 实现查询日志分析
- [ ] 支持多轮对话
- [ ] 添加图片识别（古籍扫描件）
- [ ] 优化翻译质量评估
- [ ] 添加 Prometheus 监控

## 📄 许可证

本项目仅供学习和研究使用。

## ⚠️ 重要提示

1. **本系统不提供医疗诊断服务**，所有内容仅为古籍文献参考
2. **请勿用于商业用途**，特别是医疗相关业务
3. **API Keys 请妥善保管**，不要提交到版本控制系统
4. **古籍内容仅供参考**，实际应用请咨询专业中医师

## 🙏 致谢

- [LangGraph](https://github.com/langchain-ai/langgraph) - 多智能体工作流框架
- [LlamaIndex](https://github.com/run-llama/llama_index) - RAG 框架
- [SWIFT](https://github.com/modelscope/swift) - 模型部署工具
- [BianCang-Qwen](https://modelscope.cn/models/QLUNLP/BianCang-Qwen2.5-7B-Instruct) - 中医领域模型

---

**联系方式**：如有问题，请提交 Issue 或 Pull Request。
