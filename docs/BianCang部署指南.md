# BianCang-Qwen2.5-7B-Instruct 部署与使用指南

## 概述

**BianCang-Qwen2.5-7B-Instruct** 是专为中医领域微调的 Qwen2.5-7B 模型，在古籍文言文翻译、中医术语理解方面表现优异。本指南介绍如何通过 `ms-swift` 部署该模型，使其以 OpenAI 兼容 API 形式供 TCMbookAgent 调用。

---

## 一、环境准备

### 1.1 硬件要求

| 配置项 | 最低要求 | 推荐配置 |
|--------|---------|---------|
| GPU | NVIDIA RTX 3090 (24GB) | NVIDIA A100 (40GB) |
| 显存 | 16GB | 24GB+ |
| 内存 | 32GB | 64GB |
| 磁盘 | 50GB 可用空间 | 100GB SSD |

> 7B 模型 FP16 推理约需 14-16GB 显存，INT8 量化后约需 8-10GB。

### 1.2 软件环境

```bash
# 1. 创建 Conda 环境
conda create -n biancang python=3.10 -y
conda activate biancang

# 2. 安装 PyTorch (根据 CUDA 版本选择)
# CUDA 12.1
pip install torch==2.3.0 torchvision==0.18.0 torchaudio==2.3.0 --index-url https://download.pytorch.org/whl/cu121

# CUDA 11.8
# pip install torch==2.3.0 torchvision==0.18.0 torchaudio==2.3.0 --index-url https://download.pytorch.org/whl/cu118

# 3. 安装 ms-swift
pip install "ms-swift[all]" -U

# 4. 安装 vLLM (推荐，推理速度更快)
pip install vllm

# 5. 验证安装
swift --version
python -c "import torch; print(f'PyTorch: {torch.__version__}, CUDA: {torch.version.cuda}')"
```

---

## 二、模型下载

### 2.1 从 ModelScope 下载

```bash
# 设置 ModelScope 镜像（国内推荐）
export MODELSCOPE_CACHE=~/.cache/modelscope

# 使用 swift 下载模型
swift download --model-type qwen2_5 --model-id BAAI/BianCang-Qwen2.5-7B-Instruct

# 或使用 modelscope 库
python -c "
from modelscope import snapshot_download
model_dir = snapshot_download('BAAI/BianCang-Qwen2.5-7B-Instruct', cache_dir='~/.cache/modelscope')
print(f'Model downloaded to: {model_dir}')
"
```

### 2.2 模型文件确认

下载完成后，确认模型目录结构：

```bash
ls -la ~/.cache/modelscope/hub/models/BAAI/BianCang-Qwen2.5-7B-Instruct/
# 应包含：
# - config.json
# - model.safetensors.index.json
# - model-00001-of-00004.safetensors
# - tokenizer.json
# - tokenizer_config.json
# - ...
```

> 如果模型 ID 不正确，可以尝试以下备选：
> - `zhaowei/BianCang-Qwen2.5-7B-Instruct`
> - 在 ModelScope 搜索 "BianCang" 或 "编仓"

---

## 三、部署服务

### 3.1 方式一：使用 swift deploy（推荐）

```bash
# 使用 swift deploy 启动 OpenAI 兼容 API 服务
swift deploy \
  --model_type qwen2_5 \
  --model_id_or_path ~/.cache/modelscope/hub/models/BAAI/BianCang-Qwen2.5-7B-Instruct \
  --port 8090 \
  --host 0.0.0.0 \
  --max_model_len 8192 \
  --gpu_memory_utilization 0.9
```

参数说明：
- `--port 8090`: API 服务端口
- `--host 0.0.0.0`: 允许外部访问
- `--max_model_len 8192`: 最大上下文长度
- `--gpu_memory_utilization 0.9`: GPU 显存使用率上限

### 3.2 方式二：使用 vLLM（性能更优）

```bash
# 使用 vLLM 启动服务
python -m vllm.entrypoints.openai.api_server \
  --model ~/.cache/modelscope/hub/models/BAAI/BianCang-Qwen2.5-7B-Instruct \
  --port 8090 \
  --host 0.0.0.0 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.9 \
  --dtype auto \
  --served-model-name biancang-qwen2.5-7b-instruct
```

### 3.3 方式三：CPU 推理（无 GPU 时）

```bash
# 使用 llama.cpp 或类似工具转换后 CPU 推理
# 或使用 swift 的 CPU 模式（极慢，仅测试）
swift deploy \
  --model_type qwen2_5 \
  --model_id_or_path ~/.cache/modelscope/hub/models/BAAI/BianCang-Qwen2.5-7B-Instruct \
  --port 8090 \
  --infer_backend pt  # 使用 PyTorch 而非 vLLM
```

> CPU 推理速度很慢（约 1-5 token/s），不推荐生产使用。

---

## 四、服务验证

### 4.1 启动日志检查

正常启动后应看到类似输出：

```
INFO:     Started server process [xxxxx]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8090 (Press CTRL+C to quit)
```

### 4.2 API 测试

```bash
# 测试 API 是否正常工作
curl http://localhost:8090/v1/models

# 测试对话
curl http://localhost:8090/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer EMPTY" \
  -d '{
    "model": "biancang-qwen2.5-7b-instruct",
    "messages": [
      {"role": "system", "content": "你是中医古籍翻译专家。"},
      {"role": "user", "content": "请将以下文言文翻译为现代白话文：太阳之为病，脉浮，头项强痛而恶寒。"}
    ],
    "temperature": 0.3,
    "max_tokens": 256
  }'
```

期望返回：
```json
{
  "id": "chatcmpl-xxx",
  "object": "chat.completion",
  "choices": [{
    "message": {
      "role": "assistant",
      "content": "太阳病的特征是：脉象浮，头部和颈项强直疼痛，并且怕冷。"
    }
  }]
}
```

### 4.3 Python 测试

```python
from openai import OpenAI

client = OpenAI(
    api_key="EMPTY",
    base_url="http://localhost:8090/v1"
)

response = client.chat.completions.create(
    model="biancang-qwen2.5-7b-instruct",
    messages=[
        {"role": "system", "content": "你是中医古籍翻译专家。"},
        {"role": "user", "content": "翻译：脉浮者，病在表也。"}
    ],
    temperature=0.3,
    max_tokens=256
)

print(response.choices[0].message.content)
```

---

## 五、与 TCMbookAgent 集成

### 5.1 修改 .env 配置

编辑 `TCMbookAgent/.env`，取消 BianCang 相关注释：

```bash
# BianCang 本地模型（需确保 SWIFT 服务已启动）
BIANCANG_API_BASE=http://localhost:8090/v1
BIANCANG_API_KEY=EMPTY
BIANCANG_MODEL=biancang-qwen2.5-7b-instruct
```

### 5.2 验证集成

重启 TCMbookAgent 后，翻译 Agent 会自动检测 BianCang 配置：

```python
# 在 translate_improved.py 中，模型优先级为：
# 1. BianCang (优先级 1, 专业性: 高)
# 2. Qwen-Primary (优先级 2)
# 3. Qwen-Fallback (优先级 3)
# 4. DeepSeek (优先级 4)
# 5. OpenAI (优先级 5)
```

当日志中出现 `使用 BianCang-Qwen2.5-7B 翻译成功` 时，说明集成成功。

---

## 六、常见问题

### Q1: 模型下载失败
```bash
# 设置镜像源
export MODELSCOPE_CACHE=~/.cache/modelscope
export HF_ENDPOINT=https://hf-mirror.com

# 或手动从 HuggingFace 下载
huggingface-cli download BAAI/BianCang-Qwen2.5-7B-Instruct --local-dir ~/.cache/modelscope/hub/models/BAAI/BianCang-Qwen2.5-7B-Instruct
```

### Q2: 显存不足 (OOM)
```bash
# 启用量化
swift deploy \
  --model_type qwen2_5 \
  --model_id_or_path ~/.cache/modelscope/hub/models/BAAI/BianCang-Qwen2.5-7B-Instruct \
  --port 8090 \
  --quantization_bit 8  # INT8 量化，显存减半
```

### Q3: 端口被占用
```bash
# 查找占用 8090 端口的进程
lsof -i :8090
# 杀掉进程或更换端口
kill -9 <PID>
```

### Q4: API 调用超时
```bash
# 增加超时时间
swift deploy \
  --model_type qwen2_5 \
  --model_id_or_path ~/.cache/modelscope/hub/models/BAAI/BianCang-Qwen2.5-7B-Instruct \
  --port 8090 \
  --max_model_len 4096  # 减少上下文长度可降低延迟
```

---

## 七、性能优化建议

1. **使用 vLLM 后端**: 比原生 PyTorch 快 5-10 倍
2. **启用量化**: INT8 量化损失极小，显存减半
3. **调整 max_model_len**: 根据实际输入长度设置，避免浪费
4. **批处理**: 同时处理多个翻译请求，提高 GPU 利用率
5. **预热**: 启动后先发送几个测试请求，让 GPU 进入工作状态

---

## 八、参考资料

- [ms-swift GitHub](https://github.com/modelscope/ms-swift)
- [BianCang ModelScope](https://modelscope.cn/models/BAAI/BianCang-Qwen2.5-7B-Instruct)
- [vLLM 文档](https://docs.vllm.ai/)
- [Qwen2.5 技术报告](https://qwenlm.github.io/)
