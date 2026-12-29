import json
import os
from functools import lru_cache

from openai import OpenAI

MODEL = "gpt-4.1-mini"


# 第一次呼叫才建立，之後都用同一個
@lru_cache
def client():
    return OpenAI(base_url=os.environ["AI_ENDPOINT"], api_key=os.environ["AI_KEY"], timeout=60)


# schema 規定 AI 回傳的 JSON 長什麼樣子
def chat_json(messages, schema_name, schema):
    response = client().chat.completions.create(
        model=MODEL,
        messages=messages,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        },
    )
    return json.loads(response.choices[0].message.content)
