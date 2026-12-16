import json
import os
from functools import lru_cache

from openai import OpenAI

MODEL = "gpt-4.1-mini"


@lru_cache
def client():
    return OpenAI(base_url=os.environ["AI_ENDPOINT"], api_key=os.environ["AI_KEY"], timeout=60)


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
