# 中医古籍智能解读系统 - 部署与更新指南

## 📋 目录

- [快速开始](#快速开始)
- [本地部署](#本地部署)
- [Docker 部署](#docker-部署)
- [更新历史](#更新历史)
- [故障排查](#故障排查)

---

## 🚀 快速开始

### 前置要求

- Python 3.13+
- Redis 服务器
- 至少 8GB RAM
- （可选）NVIDIA GPU 用于 BianCang LLM

### 环境配置

1. **克隆项目并安装依赖**

```bash
# 安装依赖
pip install -r requirements.txt
```

2. **配置环境变量**

编辑 `.env` 文件：

```bash
# Embedding Provider: "openai" or "huggingface"
EMBEDDING_PROVIDER=openai

# OpenAI 配置
OPENAI_API_KEY=your_openai_api_key
OPENAI_API_BASE=https://api.openai.com/v1
OPENAI_EMBEDDING_MODEL=text-embedding-3-small

# API Keys
QWEN_API_KEY=your_qwen_api_key
QWEN_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
DEEPSEEK_API_KEY=your_deepseek_api_key
DEEPSEEK_API_BASE=https://api.deepseek.com/v1

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379

# BianCang LLM（可选）
BIANCANG_API_BASE=http://localhost:8090/v1
BIANCANG_API_KEY=EMPTY

# RAG Service
RAG_SERVICE_URL=http://localhost:8001
```

3. **构建索引**

首次运行需要构建向量索引（约需 10-30 分钟）：

```bash
python scripts/build_index.py
```

---

## 🖥️ 本地部署

### 方式 1：使用 Python 直接运行（推荐）

#### 启动服务

```bash
# 1. 启动 Redis
redis-server --daemonize yes

# 2. 启动 RAG 服务（终端 1）
cd services/rag
python -m uvicorn app:app --host 0.0.0.0 --port 8001

# 3. 启动 Agent 服务（终端 2）
cd services/agent
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

#### 访问服务

- **前端界面**: http://localhost:8000
- **Agent API 文档**: http://localhost:8000/docs
- **RAG API 文档**: http://localhost:8001/docs

#### 停止服务

```bash
# 停止 Redis
redis-cli shutdown

# 停止 Python 服务（在各自终端按 Ctrl+C）
```

### 方式 2：使用 BianCang LLM（可选）

如果需要使用本地翻译模型：

```bash
# 使用 SWIFT 部署 BianCang
swift deploy \
  --model_type qwen2_5-7b-instruct \
  --model_id_or_path /path/to/BianCang-Qwen2.5-7B-Instruct \
  --port 8090 \
  --host 0.0.0.0
```

---

## 🐳 Docker 部署

### 使用 Docker Compose

```bash
# 启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

### 服务架构

```
┌─────────────────────────────────────────┐
│         用户请求 (HTTP)                  │
└──────────────┬──────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│   Agent 服务 (Port 8000)                 │
│   - 意图识别                              │
│   - 工作流编排                            │
│   - 翻译、解释、合成                      │
└──────────┬───────────────────────────────┘
           │
           ├─────────────┐
           │             │
           ▼             ▼
┌──────────────┐  ┌──────────────┐
│ RAG 服务     │  │ Redis 缓存   │
│ (Port 8001)  │  │ (Port 6379)  │
│ - 向量检索   │  │ - 结果缓存   │
│ - 元数据查询 │  │              │
└──────────────┘  └──────────────┘
```

---

## 📝 更新历史

### v1.2.0 (2026-01-14)

#### 🎨 前端改进
- ✅ 完成两个前端页面：
  - `tcm_frontend.html` - 传统中医风格界面（登录+多标签页）
  - `tcm_frontend_improved.html` - 现代化 Vue 3 界面
- ✅ 支持的功能：
  - 历史对话记录加载
  - 症状咨询与分析
  - 示例查询
  - 智能解读报告生成
  - 系统健康状态监控

#### 🔧 部署优化
- ✅ 移除所有 .sh 启动脚本
- ✅ 推荐本地使用 Python 直接运行
- ✅ 远端部署使用 Docker Compose
- ✅ 简化文档结构

### v1.1.0 (2026-01-12)

#### 🔧 核心修复
1. **路径错误修复** ✅
   - 修正数据目录路径：`/services/data/raw/books` → `/data/raw/books`
   - 文件：`services/rag/index_builder.py:23`

2. **文件解析增强** ✅
   - 支持 `属性：` 和 `内容：` 两种标记格式
   - 支持多种编码：UTF-8, GBK, GB2312, GB18030
   - 解析效果：0 个文档 → **5052 个文档片段**
   - 文件：`services/rag/index_builder.py:87, 105, 138-149`

3. **Embedding 模型优化** ✅
   - 添加 OpenAI embedding 支持（推荐）
   - 保留 HuggingFace BGE 模型支持
   - 通过环境变量 `EMBEDDING_PROVIDER` 切换
   - 文件：`services/rag/index_builder.py`, `services/rag/app.py`

4. **Pydantic 警告处理** ✅
   - 过滤 `UnsupportedFieldAttributeWarning`
   - 文件：`services/rag/index_builder.py:12`, `services/rag/app.py:9`

#### 📊 性能提升

| 指标 | 修复前 | 修复后 | 提升 |
|------|--------|--------|------|
| 成功解析文件 | 1/16 | 16/16 | +1500% |
| 文档片段数 | 0 | 5052 | +∞ |
| 支持编码 | 1 种 | 4 种 | +300% |
| 支持格式 | 1 种 | 2 种 | +100% |
| Embedding 选项 | 1 种 | 2 种 | +100% |

---

## 🐛 故障排查

### 问题 1：索引构建失败

**症状**：运行 `python scripts/build_index.py` 报错

**可能原因**：
- 古籍文件不存在或格式错误
- Embedding 模型配置错误
- 网络连接问题

**解决方案**：

```bash
# 1. 检查数据目录
ls data/raw/books/
# 应该看到 16 个 .txt 文件

# 2. 检查环境变量
cat .env | grep EMBEDDING_PROVIDER
# 应该显示: EMBEDDING_PROVIDER=openai

# 3. 测试 OpenAI API
python3 -c "
from dotenv import load_dotenv
load_dotenv()
import os
from llama_index.embeddings.openai import OpenAIEmbedding
embed_model = OpenAIEmbedding(
    model=os.getenv('OPENAI_EMBEDDING_MODEL'),
    api_key=os.getenv('OPENAI_API_KEY'),
    api_base=os.getenv('OPENAI_API_BASE')
)
embedding = embed_model.get_text_embedding('测试')
print(f'✓ OpenAI Embedding 工作正常，向量维度: {len(embedding)}')
"
```

### 问题 2：RAG 服务返回空结果

**症状**：查询没有返回任何古籍内容

**可能原因**：
- 索引未构建或损坏
- 查询词与古籍用语差异大
- ChromaDB 数据丢失

**解决方案**：

```bash
# 1. 检查索引状态
curl http://localhost:8001/stats

# 2. 检查 ChromaDB 数据
ls -lh storage/chroma/

# 3. 重建索引
rm -rf storage/chroma/
python scripts/build_index.py
```

### 问题 3：Redis 连接失败

**症状**：服务启动报错 "Redis connection failed"

**解决方案**：

```bash
# 1. 检查 Redis 是否运行
redis-cli ping
# 应该返回: PONG

# 2. 如果未运行，启动 Redis
redis-server --daemonize yes

# 3. 检查端口占用
lsof -i :6379
```

### 问题 4：前端无法访问

**症状**：访问 http://localhost:8000 显示错误

**解决方案**：

```bash
# 1. 确认服务运行
curl http://localhost:8000/health

# 2. 检查前端文件
ls frontend/templates/

# 3. 查看日志
tail -f logs/agent.log
```

### 问题 5：BianCang LLM 无法启动

**症状**：SWIFT 部署失败或 GPU 不可用

**解决方案**：

```bash
# 1. 检查 GPU
nvidia-smi

# 2. 手动安装 SWIFT
pip install ms-swift[llm]

# 3. 使用 CPU 模式（性能较差）
# 修改 docker-compose.yml 移除 GPU 配置
```

---

## 📊 Embedding 模型对比

| 特性 | OpenAI | HuggingFace |
|------|--------|-------------|
| 网络要求 | 需要稳定网络 | 仅首次下载 |
| 启动速度 | 快 | 慢 |
| 磁盘占用 | 0 | ~2GB |
| 费用 | ~$0.02/次构建 | 免费 |
| 向量维度 | 1536 | 1024 |
| 推荐场景 | 开发/快速部署 | 生产/离线 |

**推荐配置**：开发环境使用 OpenAI，生产环境使用 HuggingFace

---

## 🔒 安全建议

### 生产环境配置

1. **限制 CORS**：

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://your-domain.com"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
```

2. **添加 API 限流**：

```python
from slowapi import Limiter
limiter = Limiter(key_func=get_remote_address)

@app.post("/ask")
@limiter.limit("10/minute")
async def ask(request: UserRequest):
    ...
```

3. **启用 HTTPS**：

```bash
uvicorn main:app --host 0.0.0.0 --port 443 \
  --ssl-keyfile=/path/to/key.pem \
  --ssl-certfile=/path/to/cert.pem
```

---

## 📚 相关文档

- **README.md** - 项目总体说明和技术架构
- **DEPLOYMENT_GUIDE.md** - 本文档（部署与更新指南）
- **CODE_SUMMARY.md** - 代码结构和实现细节

---

## ⚠️ 重要提示

1. **本系统不提供医疗诊断服务**，所有内容仅为古籍文献参考
2. **请勿用于商业用途**，特别是医疗相关业务
3. **API Keys 请妥善保管**，不要提交到版本控制系统
4. **古籍内容仅供参考**，实际应用请咨询专业中医师

---

**最后更新**：2026-01-14
**版本**：v1.2.0

**更新**：2026-01-14
 完成！我已经完成了以下修改：

  1. 修复翻译功能 ✅

  问题：工作流使用的是旧版 translate.py，不支持模型降级。

  解决方案：
  - 修改 services/agent/workflow.py:14，改用 translate_improved.py
  - 改进版支持多模型降级：BianCang → Qwen-Max → DeepSeek
  - 如果 BianCang 本地模型不可用，会自动降级到 Qwen-Plus/Qwen-Max（你的 API key 已配置）
  - 翻译提示词已优化，确保文言文正确翻译为白话文

  2. 修改前端为棕色中医古籍风格 ✅

  参考 tcm_style_improved.css，将绿色主题改为棕色古籍风格：

  主要颜色变更：
  - 主色调：#2c5f2d (绿色) → #8b5a2b (棕色)
  - 背景色：#f5f5f0 → #f5efe3 (古纸色)
  - 文字色：#2c3e50 → #5c3a21 (深棕色)
  - 边框色：#e0e0e0 → #d2b48c (浅棕色)

  样式改进：
  - 添加古籍纹理背景图案
  - 输入框背景改为 #fff8e7 (米黄色)
  - 使用 Noto Serif SC 宋体字体
  - 卡片添加棕色边框
  - 提示框改为棕色主题

  翻译模型配置说明

  translate_improved.py 中的模型优先级：

  1. BianCang-Qwen2.5-7B (本地，专业性高)
  2. Qwen-Max (云端，你的 API key 已配置)
  3. DeepSeek-Chat (云端备用)

  如果 BianCang 服务未启动，系统会自动使用 Qwen-Max 进行翻译，确保文言文能正确翻译为白话文。

