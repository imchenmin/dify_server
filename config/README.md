# 配置文件说明

此目录用于存储 curl 配置文件，每个文件定义一个 AI 模型的接入配置。

## 文件格式

配置文件应以 `.curl` 为扩展名，包含完整的 curl 命令。

### 必需元素

1. **请求 URL**: API 端点地址
2. **认证头**: Authorization 或其他认证信息
3. **Content-Type**: 通常为 `application/json`
4. **请求体**: 包含查询参数的 JSON 数据

### 变量替换

请求体中的 `{{query}}` 会被自动替换为实际的用户输入。

### 示例配置

```bash
curl -X POST 'https://api.example.com/v1/chat' \
  -H 'Authorization: Bearer YOUR_TOKEN' \
  -H 'Content-Type: application/json' \
  --data-raw '{
    "message": "{{query}}",
    "stream": true
  }'
```

## 配置管理

### 添加配置

1. 在此目录创建新的 `.curl` 文件
2. 文件名即为模型名称（如 `gpt-4.curl`）
3. 系统会自动加载，无需重启服务器

### 或通过 API 添加

```bash
curl -X POST http://localhost:8000/admin/curl-configs \
  -H "Content-Type: application/json" \
  -d '{
    "model_name": "my-model",
    "curl_content": "curl ...",
    "description": "模型描述"
  }'
```

## 注意事项

- **安全**: 请勿将包含敏感信息的配置文件提交到版本控制系统
- **备份**: 建议定期备份配置文件
- **测试**: 添加新配置后，请先测试确保正常工作