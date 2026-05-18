# 快速启动指南

## 🚀 最简单的启动方式

### 1. 双击运行（推荐）

**Windows 用户**：
1. 双击 `start_local.py` 文件
2. 或在命令行运行：`python start_local.py`

**macOS/Linux 用户**：
1. 在终端运行：`python start_local.py`
2. 或右键点击文件 → "打开方式" → Python

### 2. 脚本会自动完成

✅ 检查 Python 版本（需要 3.9+）
✅ 检查依赖包是否安装
✅ 检查向量索引（首次运行会提示构建）
✅ 启动 Redis 服务
✅ 启动 RAG 服务 (Port 8001)
✅ 启动 Agent 服务 (Port 8000)
✅ 自动打开浏览器访问前端

### 3. 访问系统

浏览器会自动打开，或手动访问：
- **前端界面**: http://localhost:8000
- **API 文档**: http://localhost:8000/docs

### 4. 停止服务

在运行 `start_local.py` 的终端按 `Ctrl+C` 即可停止所有服务

---

## 📋 首次运行准备

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置环境变量

编辑 `.env` 文件，填入你的 API Keys：

```bash
# OpenAI API（用于 Embedding）
OPENAI_API_KEY=your_openai_api_key
OPENAI_API_BASE=https://api.openai.com/v1

# Qwen API（用于意图识别和解释）
QWEN_API_KEY=your_qwen_api_key

# DeepSeek API（用于深度解释）
DEEPSEEK_API_KEY=your_deepseek_api_key
```

### 构建索引（首次运行）

首次运行时，脚本会提示你构建索引：

```
是否现在构建索引？(y/n):
```

输入 `y` 并回车，等待 10-30 分钟完成索引构建。

---

## 🎯 使用示例

### 1. 访问前端界面

打开 http://localhost:8000，你会看到两个前端页面：

- **现代化界面**（默认）：http://localhost:8000
- **传统风格界面**：http://localhost:8000/tcm_frontend.html

### 2. 提问示例

在输入框中输入问题，例如：

- "四君子汤治什么病？"
- "脾虚怎么调理？"
- "黄帝内经中关于养生的论述"

### 3. 查看结果

系统会返回：
- 古籍原文
- 白话翻译
- 机理解释
- 相似问题参考
- 综合回答

---

## ⚠️ 常见问题

### Q1: 提示"缺少依赖"

**解决**：运行 `pip install -r requirements.txt`

### Q2: Redis 启动失败

**解决**：
- macOS: `brew install redis && brew services start redis`
- Ubuntu: `sudo apt-get install redis-server`

### Q3: 索引构建失败

**解决**：
1. 检查 `data/raw/books/` 目录是否存在
2. 确认 OpenAI API Key 配置正确
3. 查看错误日志

### Q4: 服务启动但无法访问

**解决**：
1. 检查端口是否被占用：`lsof -i :8000`
2. 等待服务完全启动（约 10 秒）
3. 查看日志：`tail -f logs/*.log`

---

## 📚 更多文档

- **README.md** - 项目总体说明
- **DEPLOYMENT_GUIDE.md** - 详细部署指南
- **CODE_SUMMARY.md** - 代码结构说明

---

**祝使用愉快！** 🎉
