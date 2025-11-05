# API Server

一个基于 FastAPI 的独立 API 服务器，提供 OpenAI 兼容的接口，用于与 Dify AI 平台进行交互。

![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115.0-green.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

## 项目简介

API Server 是一个轻量级的代理服务器，它将 OpenAI 兼容的 API 请求转换为 Dify 平台的 Web API 调用。服务器通过解析 curl 配置文件来获取认证信息，并动态管理多个 AI 模型的配置。

## ✨ 核心特性

- 🚀 **OpenAI 兼容** - 完全兼容 OpenAI Chat Completions API 格式
- 📁 **Curl 文件支持** - 支持通过 curl 文件配置不同的 LLM 提供商
- 🔄 **动态配置管理** - 支持运行时添加、删除和管理 curl 配置
- 📊 **流式响应** - 支持 SSE (Server-Sent Events) 实时流式输出
- 🛡️ **健康检查** - 提供健康检查和状态监控端点
- 📖 **自动文档** - 自动生成 API 文档
- 🌐 **跨平台** - 支持 Windows、Linux 和 macOS
- 🎯 **独立部署** - 无需依赖其他模块，开箱即用

## 快速开始

### 1. 启动服务器

**Linux/macOS:**
```bash
./start_server.sh
```

**Windows:**
```cmd
start_server.bat
```

### 2. 访问服务

- **API服务**: http://localhost:8000（若 8000 被占用会自动回退到 8001）
- **API文档**: http://localhost:8000/docs
- **健康检查**: http://localhost:8000/health

## API端点

### OpenAI兼容端点

#### 聊天完成 (Chat Completions)
```http
POST /v1/chat/completions
Content-Type: application/json
Authorization: Bearer your-api-key

{
  "model": "sample_dify",
  "messages": [
    {"role": "user", "content": "你好"}
  ],
  "max_tokens": 2000,
  "temperature": 0.7,
  "stream": false
}
```

#### 列出模型
```http
GET /v1/models
```

### 管理端点

#### 添加Curl配置
```http
POST /admin/curl-configs
Content-Type: application/json

{
  "model_name": "my_model",
  "curl_content": "curl 'https://api.example.com/chat' -H 'Authorization: Bearer token' --data '{\"query\":\"test\"}'",
  "description": "我的自定义模型"
}
```

#### 列出所有配置
```http
GET /admin/curl-configs
```

#### 获取特定配置
```http
GET /admin/curl-configs/{model_name}
```

#### 删除配置
```http
DELETE /admin/curl-configs/{model_name}
```

## 使用示例

### 1. 添加Dify配置

首先，将你的dify curl命令保存为配置：

```bash
curl -X POST http://localhost:8000/admin/curl-configs \
  -H "Content-Type: application/json" \
  -d '{
    "model_name": "my_dify_model",
    "curl_content": "curl '"'"'https://udify.app/api/chat-messages'"'"' -H '"'"'authorization: Bearer YOUR_TOKEN'"'"' -H '"'"'content-type: application/json'"'"' --data-raw '"'"'{\"response_mode\":\"streaming\",\"conversation_id\":\"\",\"files\":[],\"query\":\"测试\",\"inputs\":{},\"parent_message_id\":null}'"'"'",
    "description": "我的Dify模型配置"
  }'
```

### 2. 使用OpenAI客户端

```python
import openai

# 配置客户端
client = openai.OpenAI(
    api_key="dummy",  # 可以是任意值
    base_url="http://localhost:8000/v1"
)

# 发送聊天请求
response = client.chat.completions.create(
    model="my_dify_model",
    messages=[
        {"role": "user", "content": "你好，请介绍一下自己"}
    ],
    max_tokens=2000,
    temperature=0.7
)

print(response.choices[0].message.content)
```

### 3. 流式响应

```python
response = client.chat.completions.create(
    model="my_dify_model",
    messages=[
        {"role": "user", "content": "写一首关于春天的诗"}
    ],
    stream=True
)

for chunk in response:
    if chunk.choices[0].delta.content:
        print(chunk.choices[0].delta.content, end="")
```

## 配置文件格式

Curl配置文件应该包含完整的curl命令，例如：

```bash
curl 'https://api.example.com/chat' \
  -H 'Authorization: Bearer your-token' \
  -H 'Content-Type: application/json' \
  --data-raw '{"query":"{{QUERY}}","stream":true}'
```

**注意**: 
- 系统会自动替换请求体中的查询内容
- 支持流式和非流式响应
- 配置文件保存在 `config/` 目录下

## 环境要求

- Python 3.8+
- FastAPI
- Uvicorn
- 项目依赖 (自动安装)

## 目录结构

```
api-server/
├── app.py              # 主应用文件
├── requirements.txt    # Python依赖
├── start_server.sh     # Linux/macOS启动脚本
├── start_server.bat    # Windows启动脚本
├── README.md          # 说明文档
└── venv/              # 虚拟环境 (自动创建)
```

## 故障排除

### 1. 端口被占用
启动脚本会自动检测端口占用：优先使用 8000，若被占用则改用 8001。无需手动修改。

### 2. 依赖安装失败
确保Python版本为3.8+，并且网络连接正常：
```bash
python3 --version
pip install --upgrade pip
```

### 3. Curl配置不工作
检查curl命令格式是否正确，确保包含必要的请求头和数据格式。

## 设计说明（独立）

- 完全独立运行：不依赖 `src/` 目录的任何模块或工具。
- 从 `config/*.curl` 文件中解析并加载密钥、请求头和值（如 `x-app-passport`、`authorization`、`cookie` 等）。
- 内置一个简化的 Dify Web 客户端，使用 `requests` 直接与 `udify.app` 的 `api/chat-messages` 进行交互，并聚合 SSE 流返回。
- OpenAI 兼容端点遵循 `Chat Completions` 接口格式；如需流式返回，会以模拟 chunk 的方式输出。

如需扩展功能，可直接修改 `api-server/app.py` 或新增本目录下的模块。