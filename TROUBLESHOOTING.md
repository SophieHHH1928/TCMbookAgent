# 问题修复指南

## 问题 1: 检索失败 - Server disconnected without sending a response

### 根本原因
Embedding 维度不匹配：
- 向量数据库中存储的是 **1536 维** (OpenAI embedding)
- 当前使用的模型是 **1024 维** (HuggingFace BGE-M3)

### 错误信息
```
Embedding dimension 1024 does not match collection dimensionality 1536
```

### 解决方案

#### 方案 1: 使用 OpenAI Embedding（推荐，快速）

1. 确保 `.env` 文件中 OpenAI API Key 有效：
   ```bash
   OPENAI_API_KEY=your_valid_key
   OPENAI_API_BASE=https://api.vectorengine.ai/v1
   OPENAI_EMBEDDING_MODEL=text-embedding-3-small
   EMBEDDING_PROVIDER=openai
   ```

2. 重启服务：
   ```bash
   # 停止当前服务 (Ctrl+C)
   python start_local.py
   ```

#### 方案 2: 重建索引使用本地模型（耗时 10-30 分钟）

1. 修改 `.env` 使用本地模型：
   ```bash
   EMBEDDING_PROVIDER=huggingface
   ```

2. 运行修复脚本：
   ```bash
   python fix_embedding_dimension.py
   ```

3. 重启服务：
   ```bash
   python start_local.py
   ```

---

## 问题 2: RAG 服务启动缓慢

### 原因
首次启动时需要：
1. 加载 Embedding 模型（10-15 秒）
2. 连接向量数据库
3. 初始化元数据数据库

### 已优化
- 增加了启动等待时间（最多 60 秒）
- 添加了进度提示
- 改进了健康检查逻辑

### 使用方法
```bash
python start_local.py
```

启动脚本会自动等待服务完全启动。

---

## 问题 3: 检索服务连接异常

### 已修复
在 `services/agent/agents/retrieve.py` 中添加了：

1. **自动重试机制**（最多 3 次）
2. **更长的超时时间**：
   - 连接超时: 10 秒
   - 读取超时: 60 秒（支持长时间的 embedding 计算）
3. **更好的错误处理**：
   - `httpx.TimeoutException`: 超时重试
   - `httpx.RemoteProtocolError`: 连接断开重试
   - 其他异常: 记录日志并重试

### 重试逻辑
```python
# 自动重试 3 次，每次间隔 2 秒
for attempt in range(3):
    try:
        # 调用 RAG 服务
        ...
    except Exception as e:
        if attempt < 2:
            logger.warning(f"2 秒后重试...")
            await asyncio.sleep(2)
            continue
        else:
            # 最后一次失败，返回错误
            state["error"] = "检索失败"
```

---

## 快速诊断

### 1. 检查服务状态
```bash
# 检查 RAG 服务
curl http://localhost:8001/health

# 检查 Agent 服务
curl http://localhost:8000/health
```

### 2. 测试检索功能
```bash
curl -X POST http://localhost:8001/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"四君子汤","intent":"formula","top_k":3}'
```

### 3. 查看当前 Embedding 配置
```bash
grep EMBEDDING .env
```

### 4. 检查向量数据库
```bash
ls -lh storage/chroma/
```

---

## 推荐配置

### 生产环境（稳定性优先）
```bash
# .env
EMBEDDING_PROVIDER=openai
OPENAI_API_KEY=your_key
OPENAI_API_BASE=https://api.vectorengine.ai/v1
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

**优点**：
- 快速响应
- 无需本地模型
- 维度一致（1536）

**缺点**：
- 需要 API Key
- 有网络依赖
- 有使用成本

### 开发环境（成本优先）
```bash
# .env
EMBEDDING_PROVIDER=huggingface
```

**优点**：
- 完全免费
- 无网络依赖
- 隐私保护

**缺点**：
- 首次加载慢（10-15 秒）
- 需要重建索引
- 占用本地资源

---

## 当前状态

✓ 已修复：
1. 添加了自动重试机制
2. 增加了超时时间
3. 改进了错误处理
4. 优化了启动脚本

⚠ 需要操作：
1. 选择 Embedding 方案（OpenAI 或 HuggingFace）
2. 如果选择 HuggingFace，需要重建索引
3. 重启服务

---

## 下一步操作

### 如果你有有效的 OpenAI API Key（推荐）

```bash
# 1. 确认 .env 配置
cat .env | grep -E "OPENAI|EMBEDDING"

# 2. 重启服务
python start_local.py
```

### 如果你想使用免费的本地模型

```bash
# 1. 修改 .env
echo "EMBEDDING_PROVIDER=huggingface" >> .env

# 2. 重建索引
python fix_embedding_dimension.py

# 3. 重启服务
python start_local.py
```

---

## 联系支持

如果问题仍然存在，请提供：
1. 错误日志
2. `.env` 配置（隐藏敏感信息）
3. 服务健康检查结果
