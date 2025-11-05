#!/usr/bin/env python3
"""
独立的 API 服务器
提供 OpenAI 兼容的 API 接口，支持从 curl 文件加载密钥与请求头。
不依赖 src 目录中的任何模块。
"""

import os
import re
import json
import asyncio
import logging
from dataclasses import dataclass
from typing import Dict, Any, Optional, List
from pathlib import Path
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn
import requests

# 项目根目录
project_root = Path(__file__).parent

# 基础日志配置（独立运行，不依赖 src.logging_utils）
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("api_server")

# FastAPI应用实例
app = FastAPI(
    title="API Server",
    description="基于dify-web功能的OpenAI兼容API服务器",
    version="1.0.0"
)

# CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# LLM 客户端缓存
llm_clients: Dict[str, "DifyWebClient"] = {}
curl_configs: Dict[str, str] = {}

# 本地数据模型与客户端实现（独立于 src）

@dataclass
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def __post_init__(self):
        if self.total_tokens == 0:
            self.total_tokens = self.prompt_tokens + self.completion_tokens


@dataclass
class GenerationRequest:
    prompt: str
    max_tokens: int = 2000
    temperature: float = 0.7
    language: str = "general"


@dataclass
class GenerationResponse:
    success: bool
    content: str = ""
    usage: Optional[TokenUsage] = None
    model: str = ""
    error: Optional[str] = None
    provider: str = ""

    def __post_init__(self):
        if self.usage is None:
            self.usage = TokenUsage()


class DifyWebClient:
    """基于 curl 文件模拟浏览器行为的 Dify Web 客户端（独立实现）"""

    def __init__(self, curl_file_path: str, model: str = "dify_web_model", timeout: float = 300.0):
        self.curl_file_path = curl_file_path
        self.model = model
        self.timeout = timeout
        self._session: Optional[requests.Session] = None
        self._parsed_config: Optional[Dict[str, Any]] = None
        self._parse_curl_file()

    @property
    def provider_name(self) -> str:
        return "dify_web"

    def _parse_curl_file(self):
        if not os.path.exists(self.curl_file_path):
            raise ValueError(f"Curl文件不存在: {self.curl_file_path}")
        with open(self.curl_file_path, 'r', encoding='utf-8') as f:
            curl_content = f.read().strip()
        self._parsed_config = self._extract_curl_info(curl_content)

    def _extract_curl_info(self, curl_command: str) -> dict:
        config = {
            'url': None,
            'headers': {},
            'data': None,
            'method': 'POST'
        }

        # URL
        url_match = re.search(r"curl\s+['\"]?([^'\"\s]+)['\"]?", curl_command)
        if url_match:
            config['url'] = url_match.group(1)

        # Headers
        header_pattern = r"-H\s+['\"]([^'\"]+)['\"]?"
        headers = re.findall(header_pattern, curl_command)
        for header in headers:
            if ':' in header:
                key, value = header.split(':', 1)
                config['headers'][key.strip()] = value.strip()

        # Cookies (-b)
        cookie_match = re.search(r"-b\s+['\"]([^'\"]+)['\"]?", curl_command)
        if cookie_match:
            config['headers']['Cookie'] = cookie_match.group(1)

        # Data (支持 --data-raw 或 -d)
        data_match = re.search(r"--data-raw\s+['\"](.+?)['\"](?:\s|$)", curl_command, re.DOTALL)
        if not data_match:
            data_match = re.search(r"-d\s+['\"](.+?)['\"](?:\s|$)", curl_command, re.DOTALL)
        if data_match:
            data_str = data_match.group(1).replace('\\"', '"')
            try:
                config['data'] = json.loads(data_str)
            except json.JSONDecodeError:
                config['data'] = data_str

        return config

    def _create_session(self):
        if self._session is None:
            self._session = requests.Session()
            default_headers = {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/event-stream',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Cache-Control': 'no-cache',
                'Pragma': 'no-cache',
                'Connection': 'keep-alive'
            }
            default_headers.update(self._parsed_config.get('headers', {}))
            self._session.headers.update(default_headers)

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        try:
            self._create_session()
            if not self._parsed_config or not self._parsed_config.get('url'):
                raise ValueError("无效的curl配置")

            data = self._parsed_config.get('data', {})
            if isinstance(data, dict):
                data['query'] = request.prompt
                # 默认使用 streaming，后续由上层决定是否以流式返回给调用方
                if 'response_mode' not in data:
                    data['response_mode'] = 'streaming'
                if 'user' not in data:
                    data['user'] = 'api-user'

            response = self._session.post(
                self._parsed_config['url'],
                json=data,
                timeout=self.timeout,
                stream=True
            )
            response.raise_for_status()

            content = self._process_streaming_response(response)

            usage = TokenUsage(
                prompt_tokens=len(request.prompt.split()),
                completion_tokens=len(content.split())
            )

            return GenerationResponse(
                success=True,
                content=content,
                usage=usage,
                model=self.model,
                provider=self.provider_name
            )

        except requests.exceptions.RequestException as e:
            logger.error(f"Dify Web请求失败: {e}")
            return GenerationResponse(success=False, error=str(e), model=self.model, provider=self.provider_name)
        except Exception as e:
            logger.error(f"Dify Web生成失败: {e}")
            return GenerationResponse(success=False, error=str(e), model=self.model, provider=self.provider_name)

    def _process_streaming_response(self, response) -> str:
        content_parts: List[str] = []
        try:
            for line in response.iter_lines(decode_unicode=True):
                if line and line.startswith('data: '):
                    data_str = line[6:]
                    if data_str.strip() == '[DONE]':
                        break
                    try:
                        obj = json.loads(data_str)
                        event = obj.get('event')
                        if event == 'message':
                            answer = obj.get('answer', '')
                            if answer:
                                content_parts.append(answer)
                        elif event == 'message_end':
                            answer = obj.get('answer', '')
                            if answer and not content_parts:
                                content_parts.append(answer)
                            break
                        elif event == 'error':
                            msg = obj.get('message', 'Unknown error')
                            raise ValueError(f"Dify Web错误: {msg}")
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            logger.error(f"处理流式响应时出错: {e}")
            raise
        return ''.join(content_parts).strip() or ""

    def stream_openai_sse(self, request: GenerationRequest, model: str):
        """将 Dify 的 SSE 流透传为 OpenAI 风格的 SSE chunk。
        返回一个可迭代的字符串生成器，每个元素为一条完整的 SSE 行（以"data: ...\n\n"形式）。
        """
        try:
            self._create_session()
            if not self._parsed_config or not self._parsed_config.get('url'):
                yield f"data: {json.dumps({'error': '无效的curl配置'}, ensure_ascii=False)}\n\n"
                return

            data = self._parsed_config.get('data', {})
            if isinstance(data, dict):
                data['query'] = request.prompt
                data.setdefault('response_mode', 'streaming')
                data.setdefault('user', 'api-user')

            response = self._session.post(
                self._parsed_config['url'],
                json=data,
                timeout=self.timeout,
                stream=True
            )
            response.raise_for_status()

            # 先发送角色初始化chunk（与OpenAI对齐）
            init_chunk = {
                "id": f"chatcmpl-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                "object": "chat.completion.chunk",
                "created": int(datetime.now().timestamp()),
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant"},
                        "finish_reason": None
                    }
                ]
            }
            yield f"data: {json.dumps(init_chunk, ensure_ascii=False)}\n\n"

            for line in response.iter_lines(decode_unicode=True):
                if not line or not line.startswith('data: '):
                    continue
                data_str = line[6:]
                if data_str.strip() == '[DONE]':
                    break
                try:
                    obj = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                event = obj.get('event')
                if event == 'message':
                    answer = obj.get('answer', '')
                    if not answer:
                        continue
                    chunk = {
                        "id": f"chatcmpl-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                        "object": "chat.completion.chunk",
                        "created": int(datetime.now().timestamp()),
                        "model": model,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"content": answer},
                                "finish_reason": None
                            }
                        ]
                    }
                    yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                elif event == 'message_end':
                    final_chunk = {
                        "id": f"chatcmpl-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                        "object": "chat.completion.chunk",
                        "created": int(datetime.now().timestamp()),
                        "model": model,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {},
                                "finish_reason": "stop"
                            }
                        ]
                    }
                    yield f"data: {json.dumps(final_chunk, ensure_ascii=False)}\n\n"
                    break
                elif event == 'error':
                    err_chunk = {
                        "error": obj.get('message', 'Unknown error')
                    }
                    yield f"data: {json.dumps(err_chunk, ensure_ascii=False)}\n\n"
                    break

            # 结束标记
            yield "data: [DONE]\n\n"

        except requests.exceptions.RequestException as e:
            logger.error(f"Dify Web请求失败: {e}")
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.error(f"SSE透传失败: {e}")
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

# OpenAI兼容的数据模型
class ChatMessage(BaseModel):
    role: str = Field(..., description="消息角色: system, user, assistant")
    content: str = Field(..., description="消息内容")

class ChatCompletionRequest(BaseModel):
    model: str = Field("dify-web", description="模型名称")
    messages: List[ChatMessage] = Field(..., description="对话消息列表")
    max_tokens: Optional[int] = Field(2000, description="最大token数")
    temperature: Optional[float] = Field(0.7, description="温度参数")
    stream: Optional[bool] = Field(False, description="是否流式响应")
    top_p: Optional[float] = Field(1.0, description="top_p参数")
    frequency_penalty: Optional[float] = Field(0.0, description="频率惩罚")
    presence_penalty: Optional[float] = Field(0.0, description="存在惩罚")
    stop: Optional[List[str]] = Field(None, description="停止词")

class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[Dict[str, Any]]
    usage: Dict[str, int]

class ModelInfo(BaseModel):
    id: str
    object: str = "model"
    created: int
    owned_by: str = "api-server"

class ModelsResponse(BaseModel):
    object: str = "list"
    data: List[ModelInfo]

class CurlConfigRequest(BaseModel):
    model_name: str = Field(..., description="模型名称")
    curl_content: str = Field(..., description="curl命令内容")
    description: Optional[str] = Field("", description="配置描述")

class CurlConfigResponse(BaseModel):
    model_name: str
    file_path: str
    description: str
    created_at: str

class CurlConfigListResponse(BaseModel):
    configs: List[CurlConfigResponse]

# 初始化函数
async def initialize_server():
    """初始化服务器配置"""
    logger.info("正在初始化API服务器...")
    
    # 扫描curl配置文件
    curl_dir = project_root / "config"
    if curl_dir.exists():
        for curl_file in curl_dir.glob("*.curl"):
            model_name = curl_file.stem
            curl_configs[model_name] = str(curl_file)
            logger.info(f"发现curl配置: {model_name} -> {curl_file}")
    
    logger.info("API服务器初始化完成")

@app.on_event("startup")
async def startup_event():
    await initialize_server()

# API端点实现
@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "API Server",
        "version": "1.0.0",
        "description": "基于dify-web功能的OpenAI兼容API服务器",
        "endpoints": {
            "chat_completions": "/v1/chat/completions",
            "models": "/v1/models",
            "health": "/health"
        }
    }

@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "available_models": list(curl_configs.keys()),
        "llm_clients": list(llm_clients.keys())
    }

@app.get("/v1/models", response_model=ModelsResponse)
async def list_models():
    """列出可用模型"""
    models = []
    
    # 添加curl配置的模型
    for model_name in curl_configs.keys():
        models.append(ModelInfo(
            id=model_name,
            created=int(datetime.now().timestamp()),
            owned_by="api-server"
        ))
    
    # 添加默认模型
    if "default" in llm_clients:
        models.append(ModelInfo(
            id="gpt-3.5-turbo",
            created=int(datetime.now().timestamp()),
            owned_by="api-server"
        ))
    
    return ModelsResponse(data=models)

@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest):
    """OpenAI兼容的聊天完成API"""
    try:
        logger.info(f"收到聊天完成请求: model={request.model}, messages={len(request.messages)}")
        
        # 获取或创建LLM客户端
        client = await get_llm_client(request.model)
        
        # 构建提示词
        prompt = build_prompt_from_messages(request.messages)
        
        # 创建生成请求
        gen_request = GenerationRequest(
            prompt=prompt,
            max_tokens=request.max_tokens or 2000,
            temperature=request.temperature or 0.7,
            language="general"
        )
        
        # 如果是流式响应
        if request.stream:
            return StreamingResponse(
                stream_chat_completion(client, gen_request, request),
                media_type="text/event-stream"
            )
        
        # 非流式响应
        response = client.generate(gen_request)
        
        if not response.success:
            raise HTTPException(status_code=500, detail=f"生成失败: {response.error}")
        
        # 构建OpenAI格式的响应
        completion_response = ChatCompletionResponse(
            id=f"chatcmpl-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            created=int(datetime.now().timestamp()),
            model=request.model,
            choices=[
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": response.content
                    },
                    "finish_reason": "stop"
                }
            ],
            usage={
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0
            }
        )
        
        return completion_response
        
    except Exception as e:
        logger.error(f"聊天完成请求处理失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def get_llm_client(model_name: str) -> DifyWebClient:
    """获取或创建LLM客户端"""
    # 如果已经存在客户端，直接返回
    if model_name in llm_clients:
        return llm_clients[model_name]
    
    # 检查是否有对应的curl配置
    if model_name in curl_configs:
        try:
            curl_file = curl_configs[model_name]
            # 使用本地 DifyWebClient 创建客户端
            client = DifyWebClient(curl_file_path=curl_file, model=model_name)
            llm_clients[model_name] = client
            logger.info(f"为模型 {model_name} 创建了DifyWeb客户端")
            return client
            
        except Exception as e:
            logger.error(f"创建DifyWeb客户端失败: {e}")
            raise HTTPException(status_code=500, detail=f"无法创建模型 {model_name} 的客户端")
    
    # 未找到配置
    raise HTTPException(status_code=404, detail=f"未找到模型 {model_name} 的curl配置")

def build_prompt_from_messages(messages: List[ChatMessage]) -> str:
    """从消息列表构建提示词"""
    prompt_parts = []
    
    for message in messages:
        if message.role == "system":
            prompt_parts.append(f"System: {message.content}")
        elif message.role == "user":
            prompt_parts.append(f"User: {message.content}")
        elif message.role == "assistant":
            prompt_parts.append(f"Assistant: {message.content}")
    
    return "\n\n".join(prompt_parts)

def stream_chat_completion(client: DifyWebClient, gen_request: GenerationRequest, request: ChatCompletionRequest):
    """真实 SSE 透传的流式聊天完成响应。"""
    try:
        # 透传底层 Dify 的 SSE 到 OpenAI 风格的 chunk
        for sse_line in client.stream_openai_sse(gen_request, request.model):
            yield sse_line
    except Exception as e:
        logger.error(f"流式响应生成失败: {e}")
        yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

@app.post("/admin/curl-configs", response_model=CurlConfigResponse)
async def add_curl_config(request: CurlConfigRequest):
    """添加新的curl配置"""
    try:
        # 验证模型名称
        if not request.model_name.strip():
            raise HTTPException(status_code=400, detail="模型名称不能为空")
        
        # 验证curl内容
        if not request.curl_content.strip():
            raise HTTPException(status_code=400, detail="curl内容不能为空")
        
        # 创建配置文件路径
        config_dir = project_root / "config"
        config_dir.mkdir(exist_ok=True)
        
        curl_file_path = config_dir / f"{request.model_name}.curl"
        
        # 写入curl文件
        with open(curl_file_path, 'w', encoding='utf-8') as f:
            f.write(request.curl_content)
        
        # 更新内存中的配置
        curl_configs[request.model_name] = str(curl_file_path)
        
        # 如果该模型已有客户端，删除以便重新创建
        if request.model_name in llm_clients:
            del llm_clients[request.model_name]
        
        logger.info(f"添加curl配置: {request.model_name} -> {curl_file_path}")
        
        return CurlConfigResponse(
            model_name=request.model_name,
            file_path=str(curl_file_path),
            description=request.description,
            created_at=datetime.now().isoformat()
        )
        
    except Exception as e:
        logger.error(f"添加curl配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/admin/curl-configs", response_model=CurlConfigListResponse)
async def list_curl_configs():
    """列出所有curl配置"""
    try:
        configs = []
        
        for model_name, file_path in curl_configs.items():
            # 读取文件创建时间
            try:
                file_stat = os.stat(file_path)
                created_at = datetime.fromtimestamp(file_stat.st_ctime).isoformat()
            except:
                created_at = datetime.now().isoformat()
            
            configs.append(CurlConfigResponse(
                model_name=model_name,
                file_path=file_path,
                description=f"Curl配置文件: {model_name}",
                created_at=created_at
            ))
        
        return CurlConfigListResponse(configs=configs)
        
    except Exception as e:
        logger.error(f"列出curl配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/admin/curl-configs/{model_name}")
async def delete_curl_config(model_name: str):
    """删除curl配置"""
    try:
        if model_name not in curl_configs:
            raise HTTPException(status_code=404, detail=f"模型 {model_name} 的配置不存在")
        
        # 删除文件
        file_path = curl_configs[model_name]
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # 从内存中删除
        del curl_configs[model_name]
        
        # 删除对应的客户端
        if model_name in llm_clients:
            del llm_clients[model_name]
        
        logger.info(f"删除curl配置: {model_name}")
        
        return {"message": f"成功删除模型 {model_name} 的配置"}
        
    except Exception as e:
        logger.error(f"删除curl配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/admin/curl-configs/{model_name}")
async def get_curl_config(model_name: str):
    """获取指定模型的curl配置内容"""
    try:
        if model_name not in curl_configs:
            raise HTTPException(status_code=404, detail=f"模型 {model_name} 的配置不存在")
        
        file_path = curl_configs[model_name]
        
        if not os.path.exists(file_path):
            raise HTTPException(status_code=404, detail=f"配置文件不存在: {file_path}")
        
        # 读取文件内容
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 读取文件信息
        file_stat = os.stat(file_path)
        created_at = datetime.fromtimestamp(file_stat.st_ctime).isoformat()
        
        return {
            "model_name": model_name,
            "file_path": file_path,
            "content": content,
            "created_at": created_at,
            "size": file_stat.st_size
        }
        
    except Exception as e:
        logger.error(f"获取curl配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )