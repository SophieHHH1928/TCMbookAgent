#!/usr/bin/env python3
"""
BianCang 本地模型启动脚本
使用 transformers + torch 启动 OpenAI 兼容 API 服务
"""
import os
import sys
import argparse
import logging
from pathlib import Path

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 模型路径
DEFAULT_MODEL_PATH = "/Users/hxy/.cache/modelscope/hub/models/QLUNLP/BianCang-Qwen2___5-7B-Instruct"


def check_model_exists(model_path: str) -> bool:
    """检查模型是否存在"""
    path = Path(model_path)
    if not path.exists():
        logger.error(f"模型路径不存在: {model_path}")
        return False
    
    # 检查关键文件
    required_files = ["config.json", "tokenizer_config.json"]
    for f in required_files:
        if not (path / f).exists():
            logger.error(f"模型文件缺失: {f}")
            return False
    
    logger.info(f"✓ 模型文件检查通过: {model_path}")
    return True


def start_biancang_server(
    model_path: str = DEFAULT_MODEL_PATH,
    host: str = "0.0.0.0",
    port: int = 8090,
    device: str = "auto"
):
    """
    启动 BianCang 本地推理服务
    
    Args:
        model_path: 模型路径
        host: 服务地址
        port: 服务端口
        device: 计算设备 (auto/cpu/cuda/mps)
    """
    logger.info("=" * 60)
    logger.info("BianCang 本地推理服务启动")
    logger.info("=" * 60)
    
    # 检查模型
    if not check_model_exists(model_path):
        sys.exit(1)
    
    # 自动选择设备
    if device == "auto":
        import torch
        if torch.cuda.is_available():
            device = "cuda"
        elif torch.backends.mps.is_available():
            device = "mps"
        else:
            device = "cpu"
        logger.info(f"自动选择设备: {device}")
    
    try:
        from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline
        from flask import Flask, request, jsonify
        import torch
        
        logger.info(f"加载模型: {model_path}")
        logger.info(f"设备: {device}")
        
        # 加载 tokenizer
        tokenizer = AutoTokenizer.from_pretrained(
            model_path,
            trust_remote_code=True
        )
        
        # 加载模型
        if device == "mps":
            # MPS 设备不使用 device_map，直接加载后手动移动
            model = AutoModelForCausalLM.from_pretrained(
                model_path,
                torch_dtype=torch.float16,
                trust_remote_code=True,
                low_cpu_mem_usage=True
            )
            model = model.to("mps")
        else:
            # CPU 模式也使用 float16 节省内存，并启用 low_cpu_mem_usage
            model = AutoModelForCausalLM.from_pretrained(
                model_path,
                torch_dtype=torch.float16,
                device_map=device,
                trust_remote_code=True,
                low_cpu_mem_usage=True
            )
        
        logger.info("✓ 模型加载完成")
        
        # 创建 Flask 应用
        app = Flask(__name__)
        
        @app.route("/v1/chat/completions", methods=["POST"])
        def chat_completions():
            """OpenAI 兼容的 chat completions API"""
            try:
                data = request.get_json()
                messages = data.get("messages", [])
                temperature = data.get("temperature", 0.7)
                max_tokens = data.get("max_tokens", 1024)
                
                # 构建 prompt
                prompt = ""
                for msg in messages:
                    role = msg.get("role", "user")
                    content = msg.get("content", "")
                    if role == "system":
                        prompt += f"<|im_start|>system\n{content}<|im_end|>\n"
                    elif role == "user":
                        prompt += f"<|im_start|>user\n{content}<|im_end|>\n"
                    elif role == "assistant":
                        prompt += f"<|im_start|>assistant\n{content}<|im_end|>\n"
                prompt += "<|im_start|>assistant\n"
                
                # 生成回复
                inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
                
                with torch.no_grad():
                    outputs = model.generate(
                        **inputs,
                        max_new_tokens=max_tokens,
                        temperature=temperature,
                        do_sample=temperature > 0,
                        pad_token_id=tokenizer.eos_token_id
                    )
                
                # 解码回复
                response_text = tokenizer.decode(
                    outputs[0][inputs.input_ids.shape[1]:],
                    skip_special_tokens=True
                )
                
                return jsonify({
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": response_text.strip()
                        },
                        "finish_reason": "stop"
                    }]
                })
                
            except Exception as e:
                logger.error(f"生成失败: {e}")
                return jsonify({"error": str(e)}), 500
        
        @app.route("/v1/models", methods=["GET"])
        def list_models():
            """列出可用模型"""
            return jsonify({
                "data": [{
                    "id": "biancang-qwen2.5-7b-instruct",
                    "object": "model"
                }]
            })
        
        @app.route("/health", methods=["GET"])
        def health():
            """健康检查"""
            return jsonify({"status": "healthy"})
        
        logger.info(f"启动服务: http://{host}:{port}")
        logger.info("API 端点:")
        logger.info(f"  - Chat: POST http://{host}:{port}/v1/chat/completions")
        logger.info(f"  - Models: GET http://{host}:{port}/v1/models")
        logger.info(f"  - Health: GET http://{host}:{port}/health")
        
        app.run(host=host, port=port, threaded=True)
        
    except ImportError as e:
        logger.error(f"缺少依赖: {e}")
        logger.info("请安装: pip install flask transformers torch")
        sys.exit(1)
    except Exception as e:
        logger.error(f"启动失败: {e}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="启动 BianCang 本地推理服务")
    parser.add_argument("--model-path", default=DEFAULT_MODEL_PATH, help="模型路径")
    parser.add_argument("--host", default="0.0.0.0", help="服务地址")
    parser.add_argument("--port", type=int, default=8090, help="服务端口")
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda", "mps"], help="计算设备")
    
    args = parser.parse_args()
    
    start_biancang_server(
        model_path=args.model_path,
        host=args.host,
        port=args.port,
        device=args.device
    )


if __name__ == "__main__":
    main()
