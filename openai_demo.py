from openai import OpenAI
import httpx

def log_request(request):
    print(f"=== 请求 ===")
    print(f"URL: {request.url}")
    print(f"Headers: {request.headers}")
    # 注意：不要打印 Authorization 头，会泄露 API Key
    # 安全地打印 Headers（过滤敏感信息）
    safe_headers = {k: v if k != "authorization" else "***" for k, v in request.headers.items()}
    print(f"Headers (安全): {safe_headers}")
    print(f"Body: {request.content}")

def log_response(response):
    print(f"=== 响应 ===")
    print(f"Status: {response.status_code}")
    print(f"Headers: {response.headers}")
    
    # 修复：先读取响应体
    try:
        # 方法1：克隆响应体以便后续使用
        response.read()
        body = response.text
        print(f"Body: {body[:1000]}...")  # 只打印前1000字符，防止太长
    except Exception as e:
        print(f"读取响应体失败: {e}")

# 创建自定义 HTTP 客户端，添加事件钩子
http_client = httpx.Client(
    event_hooks={
        "request": [log_request],
        "response": [log_response],
    }
)

client = OpenAI(
    api_key="sk-f9640b87947643cab974406c942c4a54",
    base_url="https://api.deepseek.com",
    http_client=http_client,
)

response = client.chat.completions.create(
    model="deepseek-v4-flash",
    messages=[{"role": "user", "content": "Hello"}],
    stream=False,
)
print(response.model_dump_json(indent=2))

