#!/usr/bin/env python3
"""
简单的聊天演示脚本
展示如何使用修复后的 API 服务器进行聊天

支持可选的 --stream 模式，按 OpenAI 风格 SSE 逐段输出。
"""

import os
import requests
import json
import argparse

def resolve_base_url() -> str:
    """解析 API 基础地址：
    1) 优先使用环境变量 `API_BASE_URL`
    2) 尝试检测本机常用端口 (8000, 8001, 8002) 的 `/health`
    3) 回退到 `http://localhost:8000`
    """
    env_url = os.getenv("API_BASE_URL")
    if env_url:
        return env_url.rstrip("/")
    for port in (8000, 8001, 8002):
        try:
            r = requests.get(f"http://localhost:{port}/health", timeout=2)
            if r.status_code == 200:
                return f"http://localhost:{port}"
        except Exception:
            continue
    return "http://localhost:8000"

def get_available_models(base_url: str) -> list:
    """获取可用的模型列表"""
    try:
        url = f"{base_url}/v1/models"
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            models = [model["id"] for model in data.get("data", [])]
            return models
    except Exception:
        pass
    return []

def chat_with_api(message: str, model: str = "sample_dify") -> dict:
    """发送聊天请求到 API 服务器"""
    base_url = resolve_base_url()
    url = f"{base_url}/v1/chat/completions"
    
    data = {
        "model": model,
        "messages": [
            {"role": "user", "content": message}
        ],
        "max_tokens": 200,
        "temperature": 0.7,
        "stream": False
    }
    
    try:
        response = requests.post(
            url,
            json=data,
            headers={"Content-Type": "application/json"},
            timeout=30
        )
        
        if response.status_code == 200:
            return response.json()
        else:
            return {
                "error": f"请求失败: {response.status_code}",
                "detail": response.text
            }
            
    except Exception as e:
        return {
            "error": f"请求异常: {e}"
        }

def chat_with_api_stream(message: str, model: str = "sample_dify") -> None:
    """以流式方式发送请求，逐段打印回复内容（OpenAI风格 SSE）。"""
    base_url = resolve_base_url()
    url = f"{base_url}/v1/chat/completions"

    data = {
        "model": model,
        "messages": [
            {"role": "user", "content": message}
        ],
        "max_tokens": 200,
        "temperature": 0.7,
        "stream": True
    }

    try:
        with requests.post(
            url,
            json=data,
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream"
            },
            timeout=300,
            stream=True
        ) as response:
            if response.status_code != 200:
                print(f"❌ 请求失败: {response.status_code}")
                print(f"   详情: {response.text}")
                return

            # 逐行处理 SSE
            for line in response.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if not line.startswith("data: "):
                    continue
                payload = line[6:]
                if payload.strip() == "[DONE]":
                    break
                try:
                    obj = json.loads(payload)
                except json.JSONDecodeError:
                    continue

                # 只打印内容片段
                try:
                    choices = obj.get("choices", [])
                    if not choices:
                        continue
                    delta = choices[0].get("delta", {})
                    # 忽略 role 初始化，只打印 content
                    content = delta.get("content")
                    if content:
                        print(content, end="", flush=True)
                except Exception:
                    continue
            # 流结束后补一个换行
            print()

    except Exception as e:
        print(f"❌ 流式请求异常: {e}")

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="API 聊天演示")
    parser.add_argument("--stream", action="store_true", help="启用流式输出")
    parser.add_argument("--model", type=str, help="指定模型名称（可选，默认使用第一个可用模型）")
    args = parser.parse_args()

    print("🤖 API 聊天演示")
    print("=" * 40)

    # 获取API地址和可用模型
    base_url = resolve_base_url()
    print(f"📡 连接到: {base_url}")

    if not args.model:
        models = get_available_models(base_url)
        if models:
            args.model = models[0]  # 使用第一个可用模型
            print(f"📝 使用模型: {args.model}")
            print(f"📝 可用模型: {', '.join(models)}")
        else:
            print("⚠️  警告: 无法获取可用模型列表")
            args.model = "sample_dify"  # 保持默认值
    else:
        print(f"📝 使用指定模型: {args.model}")

    print("\n输入 'quit' 或 'exit' 退出程序")
    print("=" * 40)
    
    while True:
        try:
            # 获取用户输入
            user_input = input("\n👤 你: ").strip()
            
            if user_input.lower() in ['quit', 'exit', '退出', 'q']:
                print("👋 再见！")
                break
                
            if not user_input:
                continue
            
            print("🤔 思考中...")
            
            if args.stream:
                # 流式输出
                print("\n🤖 AI: ", end="")
                chat_with_api_stream(user_input, model=args.model)
            else:
                # 非流式请求
                response = chat_with_api(user_input, model=args.model)
                
                if "error" in response:
                    print(f"❌ 错误: {response['error']}")
                    if "detail" in response:
                        print(f"   详情: {response['detail']}")
                else:
                    # 提取回复内容
                    if response.get('choices') and len(response['choices']) > 0:
                        content = response['choices'][0]['message']['content']
                        print(f"\n🤖 AI: {content}")
                        
                        # 显示token使用情况
                        if response.get('usage'):
                            usage = response['usage']
                            print(f"\n📊 Token使用: {usage.get('prompt_tokens')} + {usage.get('completion_tokens')} = {usage.get('total_tokens')}")
                    else:
                        print("❌ 未收到有效回复")
                    
        except KeyboardInterrupt:
            print("\n\n👋 程序被中断，再见！")
            break
        except Exception as e:
            print(f"❌ 程序异常: {e}")

if __name__ == "__main__":
    main()