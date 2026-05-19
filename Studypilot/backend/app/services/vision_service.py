import json
import logging

import httpx

from app.config import settings

logger = logging.getLogger("studypilot.vision")


class VisionError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


async def parse_image_to_json(image_base64: str, prompt: str) -> list[dict]:
    """Send an image to Doubao Vision model and parse the result as a JSON array."""
    api_key = settings.doubao_api_key.strip()
    if not api_key:
        raise VisionError("豆包 API Key 未配置，请在 .env 中设置 DOUBAO_API_KEY", status_code=500)

    logger.info(f"Using Doubao model: {settings.doubao_vision_model} | base_url: {settings.doubao_base_url}")

    url = f"{settings.doubao_base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.doubao_vision_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{image_base64}"
                        },
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    }

    response = None
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"]
    except httpx.TimeoutException:
        raise VisionError("豆包视觉模型请求超时", status_code=504)
    except httpx.HTTPStatusError as e:
        code = 400 if 400 <= e.response.status_code < 500 else 502
        body = e.response.text[:300] if hasattr(e, 'response') else ""
        raise VisionError(f"豆包 API 返回错误 (HTTP {e.response.status_code}): {body}", status_code=code)
    except httpx.HTTPError as e:
        raise VisionError(f"豆包 API 连接失败: {e}", status_code=502)
    except KeyError:
        raw = response.text[:300] if response else "(无响应)"
        raise VisionError(f"豆包返回格式异常: {raw}", status_code=502)

    # Try to extract JSON array from response
    content = content.strip()
    if content.startswith("```"):
        # Strip markdown code fences
        lines = content.splitlines()
        content = "\n".join(
            l for l in lines if not l.startswith("```")
        ).strip()

    try:
        result = json.loads(content)
        if isinstance(result, list):
            return result
        if isinstance(result, dict) and "courses" in result:
            return result["courses"]
        if isinstance(result, dict) and "assignments" in result:
            return result["assignments"]
        # Try first array value in dict
        for v in result.values():
            if isinstance(v, list):
                return v
        raise ValueError("No JSON array found")
    except (json.JSONDecodeError, ValueError) as e:
        raise VisionError(f"豆包返回内容无法解析为 JSON 数组: {content[:300]}", status_code=502)
