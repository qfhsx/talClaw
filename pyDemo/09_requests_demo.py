#!/usr/bin/env python3
"""
Demo 9: HTTP 请求 - requests 库
"""
import json


def mock_http_demo():
    """模拟 HTTP 请求演示（无需外部依赖）。

    展示 GET / POST 请求的响应结构，并附带实际 requests 代码示例。
    """
    print("=" * 40)
    print("Demo 9: HTTP Requests")
    print("=" * 40)

    print("\n--- 模拟 GET 请求 ---")
    # 实际使用时:
    # import requests
    # response = requests.get("https://api.github.com")
    # print(response.status_code)
    # print(response.json())

    mock_response = {
        "status_code": 200,
        "headers": {"Content-Type": "application/json"},
        "json": {
            "message": "Hello from API",
            "version": "v1.0",
            "endpoints": ["/users", "/posts", "/comments"]
        }
    }
    print(f"Status: {mock_response['status_code']}")
    print(f"Headers: {mock_response['headers']}")
    print(f"Body:\n{json.dumps(mock_response['json'], indent=2, ensure_ascii=False)}")

    print("\n--- 模拟 POST 请求 ---")
    payload = {
        "username": "alice",
        "email": "alice@example.com"
    }
    print(f"Request Payload:\n{json.dumps(payload, indent=2, ensure_ascii=False)}")

    mock_post_response = {
        "status_code": 201,
        "json": {
            "id": 123,
            "created_at": "2024-01-15T10:30:00Z",
            **payload
        }
    }
    print(f"Response:\n{json.dumps(mock_post_response['json'], indent=2, ensure_ascii=False)}")

    print("\n--- 实际代码示例 ---")
    print("""
import requests

# GET 请求
r = requests.get("https://api.github.com")
print(r.status_code)
print(r.json())

# 带参数
r = requests.get("https://api.example.com/search", params={"q": "python"})

# POST 请求
r = requests.post(
    "https://api.example.com/users",
    json={"name": "Alice", "age": 25},
    headers={"Authorization": "Bearer token123"}
)

# 处理响应
if r.status_code == 200:
    data = r.json()
    print(data)
""")


def main():
    """入口函数，启动 HTTP 请求演示。"""
    mock_http_demo()


if __name__ == "__main__":
    main()
