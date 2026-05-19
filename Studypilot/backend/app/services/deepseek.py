import json

import httpx

from app.config import settings


class DeepSeekError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


async def deepseek_chat(
    messages: list[dict],
    temperature: float = 0.7,
    max_tokens: int = 4096,
) -> str:
    url = f"{settings.deepseek_base_url}/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "deepseek-chat",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
    except httpx.TimeoutException:
        raise DeepSeekError("DeepSeek API timed out", status_code=504)
    except httpx.HTTPStatusError as e:
        if 400 <= e.response.status_code < 500:
            raise DeepSeekError(
                f"DeepSeek API request error: {e.response.text}",
                status_code=400,
            )
        raise DeepSeekError(
            f"DeepSeek API server error: {e.response.text}",
            status_code=502,
        )
    except json.JSONDecodeError:
        raise DeepSeekError("Malformed response from DeepSeek", status_code=502)
