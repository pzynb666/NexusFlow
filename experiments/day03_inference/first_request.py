import httpx
from getpass import getpass


api_key = getpass("请输入模型API Key: ")

url = "http://127.0.0.1:18000/v1/chat/completions"

headers = {
    "Authorization": f"Bearer {api_key}"
}

data = {
    "model": "nexusflow-qwen",
    "messages": [
        {
            "role": "user",
            "content": "请用通俗的语言解释什么是操作系统。"
        }
    ],
    "temperature": 0.2,
    "max_tokens": 256
}

response = httpx.post(
    url,
    headers=headers,
    json=data,
    timeout=120
)

response.raise_for_status()

result = response.json()

print("完整API响应：")
print(result)

print("\n模型回答：")
print(result["choices"][0]["message"]["content"])