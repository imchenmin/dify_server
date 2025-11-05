# 部署指南

本文档介绍如何在不同环境中部署 API Server。

## 本地部署

### 快速启动

使用提供的启动脚本：

**Linux / macOS:**
```bash
chmod +x start_server.sh
./start_server.sh
```

**Windows:**
```cmd
start_server.bat
```

### 手动部署

1. **准备环境**
   ```bash
   python -m venv venv
   source venv/bin/activate  # Linux/macOS
   # 或
   venv\Scripts\activate  # Windows
   ```

2. **安装依赖**
   ```bash
   pip install -r requirements.txt
   ```

3. **配置模型**
   - 将 curl 配置文件放入 `config/` 目录
   - 或通过 API 动态添加

4. **启动服务**
   ```bash
   python app.py
   ```


## 生产环境部署

### 使用 Gunicorn

1. **安装 Gunicorn**
   ```bash
   pip install gunicorn
   ```

2. **创建 Gunicorn 配置文件** `gunicorn.conf.py`:
   ```python
   bind = "0.0.0.0:8000"
   workers = 4
   worker_class = "uvicorn.workers.UvicornWorker"
   worker_connections = 1000
   max_requests = 10000
   max_requests_jitter = 1000
   timeout = 30
   keepalive = 2
   preload_app = True
   accesslog = "/var/log/api-server/access.log"
   errorlog = "/var/log/api-server/error.log"
   loglevel = "info"
   ```

3. **启动服务**
   ```bash
   gunicorn -c gunicorn.conf.py app:app
   ```

### 使用 Systemd

创建系统服务文件 `/etc/systemd/system/api-server.service`:

```ini
[Unit]
Description=API Server
After=network.target

[Service]
Type=exec
User=api-server
Group=api-server
WorkingDirectory=/opt/api-server
Environment=PATH=/opt/api-server/venv/bin
ExecStart=/opt/api-server/venv/bin/gunicorn -c gunicorn.conf.py app:app
ExecReload=/bin/kill -s HUP $MAINPID
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

启用并启动服务：
```bash
sudo systemctl enable api-server
sudo systemctl start api-server
sudo systemctl status api-server
```

## 反向代理配置

### Nginx 配置

创建 `nginx.conf`:

```nginx
events {
    worker_connections 1024;
}

http {
    upstream api_backend {
        server api-server:8000;
    }

    server {
        listen 80;
        server_name your-domain.com;

        # 重定向到 HTTPS
        return 301 https://$server_name$request_uri;
    }

    server {
        listen 443 ssl http2;
        server_name your-domain.com;

        # SSL 配置
        ssl_certificate /etc/nginx/ssl/cert.pem;
        ssl_certificate_key /etc/nginx/ssl/key.pem;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_ciphers HIGH:!aNULL:!MD5;

        # 安全头
        add_header X-Frame-Options DENY;
        add_header X-Content-Type-Options nosniff;
        add_header X-XSS-Protection "1; mode=block";

        # 限制请求大小
        client_max_body_size 10M;

        # 代理配置
        location / {
            proxy_pass http://api_backend;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;

            # 超时设置
            proxy_connect_timeout 60s;
            proxy_send_timeout 60s;
            proxy_read_timeout 60s;

            # 流式响应支持
            proxy_buffering off;
            proxy_cache off;
        }

        # 健康检查
        location /health {
            proxy_pass http://api_backend;
            access_log off;
        }
    }
}
```

## 监控和日志

### 日志配置

1. **配置日志**
   ```python
   import logging

   logging.basicConfig(
       level=logging.INFO,
       format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
       handlers=[
           logging.FileHandler('/var/log/api-server/app.log'),
           logging.StreamHandler()
       ]
   )
   ```

2. **日志轮转** `/etc/logrotate.d/api-server`:
   ```
   /var/log/api-server/*.log {
       daily
       missingok
       rotate 30
       compress
       delaycompress
       notifempty
       create 644 api-server api-server
       postrotate
           systemctl reload api-server
       endscript
   }
   ```

### 监控指标

1. **Prometheus 集成**
   - 添加 `/metrics` 端点
   - 使用 `prometheus-client` 库

2. **健康检查**
   - 定期检查 `/health` 端点
   - 监控响应时间和错误率

## 性能优化

### 1. 缓存策略

- 使用 Redis 缓存频繁访问的配置
- 实现响应缓存机制

### 2. 连接池

```python
# 在 app.py 中配置
import requests

session = requests.Session()
adapter = requests.adapters.HTTPAdapter(
    pool_connections=100,
    pool_maxsize=100,
    max_retries=3
)
session.mount('http://', adapter)
session.mount('https://', adapter)
```

### 3. 异步处理

- 使用 FastAPI 的异步特性
- 异步处理长时间运行的请求

## 安全配置

### 1. 环境变量

创建 `.env` 文件：
```env
API_HOST=0.0.0.0
API_PORT=8000
LOG_LEVEL=INFO
SECRET_KEY=your-secret-key
ALLOWED_HOSTS=localhost,127.0.0.1,your-domain.com
```

### 2. API 限流

```python
from fastapi import FastAPI
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app = FastAPI()
app.state.limiter = limiter
app.add_exception_handler(429, _rate_limit_exceeded_handler)

@app.post("/v1/chat/completions")
@limiter.limit("60/minute")
async def chat_completions(request: Request, ...):
    ...
```

### 3. CORS 配置

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://your-domain.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

## 故障排除

### 常见问题

1. **端口被占用**
   - 使用 `lsof -i :8000` 查看占用进程
   - 修改配置使用其他端口

2. **权限问题**
   - 确保用户有读写配置目录的权限
   - 使用正确的用户运行服务

3. **内存不足**
   - 调整 worker 数量
   - 增加系统内存

4. **连接超时**
   - 检查网络连接
   - 调整超时设置

### 日志分析

```bash
# 查看错误日志
tail -f /var/log/api-server/error.log

# 统计错误
grep "ERROR" /var/log/api-server/app.log | wc -l

# 查看最活跃的 IP
awk '{print $1}' /var/log/api-server/access.log | sort | uniq -c | sort -nr
```