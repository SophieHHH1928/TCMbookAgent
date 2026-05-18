#!/bin/bash
# ============================================================
# BianCang-Qwen2.5-7B-Instruct 模型启动脚本
# 使用 ms-swift 部署为 OpenAI 兼容 API 服务
# ============================================================

set -e

# 模型路径（ModelScope 下载后的本地路径）
MODEL_PATH="/Users/hxy/.cache/modelscope/hub/models/QLUNLP/BianCang-Qwen2___5-7B-Instruct"
PORT=8090
HOST=0.0.0.0

# 颜色输出
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo "============================================================"
echo "  BianCang-Qwen2.5-7B-Instruct 模型启动脚本"
echo "============================================================"

# 检查模型路径
if [ ! -d "$MODEL_PATH" ]; then
    echo -e "${RED}✗ 模型路径不存在: $MODEL_PATH${NC}"
    echo "请先下载模型，或检查路径是否正确。"
    exit 1
fi

echo -e "${GREEN}✓ 模型路径确认: $MODEL_PATH${NC}"

# 检查 swift 是否安装
if ! command -v swift &> /dev/null; then
    echo -e "${RED}✗ 未找到 swift 命令${NC}"
    echo "请先安装 ms-swift:"
    echo "  pip install 'ms-swift[all]' -U"
    exit 1
fi

echo -e "${GREEN}✓ swift 已安装${NC}"

# 检查 GPU 可用性（macOS 没有 nvidia-smi，跳过）
if command -v nvidia-smi &> /dev/null; then
    echo -e "${GREEN}✓ GPU 可用:${NC}"
    nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
else
    echo -e "${YELLOW}⚠ 未检测到 NVIDIA GPU，将使用 CPU 推理（速度较慢）${NC}"
fi

# 检查端口是否被占用
if lsof -Pi :$PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo -e "${YELLOW}⚠ 端口 $PORT 已被占用，尝试查找现有服务...${NC}"
    PID=$(lsof -Pi :$PORT -sTCP:LISTEN -t)
    echo "  占用进程 PID: $PID"
    echo "  如需重启，请先执行: kill -9 $PID"
    echo ""
    read -p "是否强制终止现有进程并重启? (y/N): " confirm
    if [[ $confirm == [yY] ]]; then
        kill -9 $PID 2>/dev/null || true
        sleep 1
        echo -e "${GREEN}✓ 已终止旧进程${NC}"
    else
        echo "取消启动。"
        exit 0
    fi
fi

echo ""
echo "============================================================"
echo "  启动参数:"
echo "    模型路径: $MODEL_PATH"
echo "    服务端口: $PORT"
echo "    监听地址: $HOST"
echo "============================================================"
echo ""
echo "正在启动 BianCang 模型服务..."
echo "（首次启动可能需要几分钟加载模型）"
echo ""

# 启动服务
# 使用 swift deploy 部署 OpenAI 兼容 API
swift deploy \
    --model_type qwen2_5 \
    --model_id_or_path "$MODEL_PATH" \
    --port $PORT \
    --host $HOST \
    --max_model_len 8192 \
    --gpu_memory_utilization 0.9 \
    --served-model-name biancang-qwen2.5-7b-instruct

echo ""
echo "============================================================"
echo -e "${GREEN}✓ BianCang 模型服务已启动${NC}"
echo "  API 地址: http://$HOST:$PORT/v1"
echo "  模型名:   biancang-qwen2.5-7b-instruct"
echo "============================================================"
echo ""
echo "测试命令:"
echo "  curl http://$HOST:$PORT/v1/models"
echo ""
echo "停止服务: Ctrl+C"
