# API 参考文档

## 基础信息

- **Base URL**: `http://localhost:8000`
- **API Version**: v1
- **Content-Type**: `application/json`

## OpenAI 兼容端点

### 1. Chat Completions

创建聊天完成请求。

**端点**: `POST /v1/chat/completions`

#### 请求参数

| 参数 | 类型 | 必需 | 描述 |
|------|------|------|------|
| model | string | 是 | 要使用的模型名称 |
| messages | array | 是 | 消息列表 |
| stream | boolean | 否 | 是否流式响应，默认 false |
| max_tokens | integer | 否 | 最大 token 数 |
| temperature | number | 否 | 采样温度，0-2 |
| top_p | number | 否 | 核采样参数 |
| frequency_penalty | number | 否 | 频率惩罚 |
| presence_penalty | number | 否 | 存在惩罚 |

#### 消息格式

```json
{
  "role": "user|assistant|system",
  "content": "消息内容"
}
```

#### 请求示例

```bash
curl -X POST "http://localhost:8000/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "dify-example",
    "messages": [
      {"role": "system", "content": "你是一个有帮助的助手"},
      {"role": "user", "content": "你好"}
    ],
    "stream": false,
    "max_tokens": 1000
  }'
```

#### 响应格式（非流式）

```json
{
  "id": "chatcmpl-xxx",
  "object": "chat.completion",
  "created": 1677652288,
  "model": "dify-example",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "回复内容"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 10,
    "completion_tokens": 20,
    "total_tokens": 30
  }
}
```

#### 流式响应格式

每个流式事件的格式：

```
data: {"id":"chatcmpl-xxx","object":"chat.completion.chunk","created":1677652288,"model":"dify-example","choices":[{"index":{"delta":{"content":"部分内容"},"finish_reason":null}]}

data: [DONE]
```

### 2. Models

列出所有可用模型。

**端点**: `GET /v1/models`

#### 响应格式

```json
{
  "object": "list",
  "data": [
    {
      "id": "dify-example",
      "object": "model",
      "created": 1677652288,
      "owned_by": "dify"
    }
  ]
}
```

## 管理端点

### 1. 添加 Curl 配置

添加新的模型配置。

**端点**: `POST /admin/curl-configs`

#### 请求参数

| 参数 | 类型 | 必需 | 描述 |
|------|------|------|------|
| model_name | string | 是 | 模型名称 |
| curl_content | string | 是 | curl 命令内容 |
| description | string | 否 | 描述信息 |

#### 请求示例

```bash
curl -X POST "http://localhost:8000/admin/curl-configs" \
  -H "Content-Type: application/json" \
  -d '{
    "model_name": "new-model",
    "curl_content": "curl -X POST '\''https://api.example.com'\'' -H '\''Authorization: Bearer token'\'' --data-raw '\''{\"query\":\"{{query}}}\"'\''",
    "description": "新模型配置"
  }'
```

### 2. 列出所有配置

获取所有模型配置列表。

**端点**: `GET /admin/curl-configs`

#### 响应格式

```json
{
  "configs": {
    "model-1": {
      "filename": "model-1.curl",
      "description": "模型描述"
    }
  },
  "total": 1
}
```

### 3. 获取特定配置

获取指定模型的配置详情。

**端点**: `GET /admin/curl-configs/{model_name}`

#### 响应格式

```json
{
  "model_name": "model-1",
  "filename": "model-1.curl",
  "description": "模型描述",
  "url": "https://api.example.com",
  "headers": {
    "Authorization": "Bearer token",
    "Content-Type": "application/json"
  },
  "data": "{\n  \"query\": \"{{query}}\"\n}"
}
```

### 4. 删除配置

删除指定模型的配置。

**端点**: `DELETE /admin/curl-configs/{model_name}`

#### 响应格式

```json
{
  "message": "配置 model-1 已删除"
}
```

## 系统端点

### 1. 健康检查

检查服务健康状态。

**端点**: `GET /health`

#### 响应格式

```json
{
  "status": "healthy",
  "timestamp": "2024-01-01T12:00:00Z"
}
```

### 2. API 文档

自动生成的 API 文档。

**端点**: `GET /docs` - Swagger UI
**端点**: `GET /redoc` - ReDoc

## 错误处理

### 错误响应格式

```json
{
  "error": {
    "message": "错误描述",
    "type": "error_type",
    "code": 400
  }
}
```

### 常见错误码

| 错误码 | 描述 |
|--------|------|
| 400 | 请求参数错误 |
| 401 | 认证失败 |
| 404 | 模型或配置不存在 |
| 429 | 请求频率限制 |
| 500 | 服务器内部错误 |

## SDK 使用示例

### Python (OpenAI SDK)

```python
from openai import OpenAI

client = OpenAI(
    api_key="any-key",
    base_url="http://localhost:8000/v1"
)

response = client.chat.completions.create(
    model="dify-example",
    messages=[
        {"role": "user", "content": "你好"}
    ]
)
```

### JavaScript

```javascript
import OpenAI from 'openai';

const openai = new OpenAI({
  apiKey: 'any-key',
  baseURL: 'http://localhost:8000/v1',
  dangerouslyAllowBrowser: true
});

const completion = await openai.chat.completions.create({
  model: 'dify-example',
  messages: [{ role: 'user', content: '你好' }],
});
```

### cURL

```bash
curl -X POST "http://localhost:8000/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "dify-example",
    "messages": [{"role": "user", "content": "你好"}]
  }'
```