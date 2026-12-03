import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# 从项目根目录读取 .env
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

api_key = os.getenv("ZHIPU_API_KEY")
if not api_key:
    raise RuntimeError("请先在 .env 中填写 ZHIPU_API_KEY")

client = OpenAI(
    api_key=api_key,
    base_url=os.getenv("ZHIPU_BASE_URL"),
    timeout=120.0,
)

print(f"正在请求模型：{os.getenv('ZHIPU_MODEL', 'glm-4.7-flash')}，请稍候……")

response = client.chat.completions.create(
    model=os.getenv("ZHIPU_MODEL", "glm-4.7-flash"),
    messages=[
        {"role": "user", "content": "请用一句中文解释什么是 RAG。"}
    ],
)

print("\n模型回答：")
print(response.choices[0].message.content)
