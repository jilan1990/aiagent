import json
from openai import OpenAI
from tools import TOOL_DEFINITIONS, execute_tool

import httpx
import sys

def log_request(request):
    print(f"=== 请求 ===")
    print(f"URL: {request.url}")
    print(f"Headers: {request.headers}")
    # 注意：不要打印 Authorization 头，会泄露 API Key
    # 安全地打印 Headers（过滤敏感信息）
    safe_headers = {k: v if k != "authorization" else "***" for k, v in request.headers.items()}
    print(f"Headers (安全): {safe_headers}")
    parsed = json.loads(request.content.decode('utf-8'))  # 先解析成 dict
    body = json.dumps(parsed, indent=2, ensure_ascii=False)
    print(f"Body: {body}\n")

def log_response(response):
    print(f"=== 响应 ===")
    print(f"Status: {response.status_code}")
    print(f"Headers: {response.headers}")
    
    # 修复：先读取响应体
    try:
        # 方法1：克隆响应体以便后续使用
        response.read()
        parsed = json.loads(response.content.decode('utf-8'))  # 先解析成 dict
        body = json.dumps(parsed, indent=2, ensure_ascii=False)
        print(f"Body: {body}\n")  # 只打印前1000字符，防止太长
    except Exception as e:
        print(f"读取响应体失败: {e}")

# 创建自定义 HTTP 客户端，添加事件钩子
http_client = httpx.Client(
    event_hooks={
        "request": [log_request],
        "response": [log_response],
    }
)

class AgentLoop:
    """"""
    def __init__(self, api_key: str, base_url: str = "https://api.deepseek.com", model: str = "deepseek-chat"):
        self.client = OpenAI(api_key=api_key, base_url=base_url, http_client=http_client)
        self.model = model
        self.metrics = {
            "total_steps": 0,
            "tokens_used": {"prompt": 0, "completion": 0},
            "tool_calls": [],
            "errors": 0,
        }
        
    def run(
        self,
        task: str,
        system_prompt: str = "You are a coding assistant. Use the provided tools to complete the task.",
        tool_defs: list = None,
        tool_executor=None,
        max_steps: int=15,
    ) -> dict:
        """"""
        if tool_defs is None:
            tool_defs = TOOL_DEFINITIONS
        if tool_executor is None:
            tool_executor = execute_tool
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": task},
        ]
        
        for step in range(max_steps):
            print(f"for {step} in {max_steps}\n")
            self.metrics["total_steps"] = step + 1
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=tool_defs,
                    tool_choice="auto",
                )
            except Exception as e:
                self.metrics["errors"] += 1
                return {
                    "final_response": f"API error: {e}",
                    "messages": messages,
                    "metrics": self.metrics,
                }
            if response.usage:
                self.metrics["tokens_used"]["prompt"] += response.usage.prompt_tokens
                self.metrics["tokens_used"]["completion"] += response.usage.completion_tokens
            choice = response.choices[0]
            assistant_msg = choice.message
            if not assistant_msg.tool_calls:
                messages.append({"role": "assistant", "content": assistant_msg.content or ""})
                return {
                    "final_response": assistant_msg.content or "",
                    "messages": messages,
                    "metrics": self.metrics,
                }
            messages.append({
                "role": "assistant", 
                "content": assistant_msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in assistant_msg.tool_calls
                ],
            })
            for tool_call in assistant_msg.tool_calls:
                func_name = tool_call.function.name
                try:
                    func_args = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError:
                    func_args = {}
                self.metrics["tool_calls"].append({"name": func_name, "args": func_args})
                result = tool_executor(func_name, func_args)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": str(result),
                })
        return {
            "final_response": "(max steps reached)",
            "messages": messages,
            "metrics": self.metrics,
        }


