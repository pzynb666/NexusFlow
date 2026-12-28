import json
import time
import uuid

from dataclasses import dataclass, field
from pathlib import Path

import httpx


@dataclass(frozen=True)
class ModelConfig:

    provider: str
    base_url: str
    model: str
    api_key: str = field(repr=False)


@dataclass
class ModelResult:

    request_id: str
    model: str
    text: str
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: float
    finish_reason: str | None


class ModelGateway:

    def __init__(
        self,
        config: ModelConfig,
        client: httpx.AsyncClient,
        log_path: Path = Path("logs/model_calls.jsonl")
    ):

        self.config = config
        self.client = client
        self.log_path = log_path

    async def chat(
        self,
        messages: list[dict],
        max_tokens: int = 256,
        temperature: float = 0.2
    ) -> ModelResult:

        request_id = uuid.uuid4().hex
        start = time.perf_counter()

        record = {
            "request_id": request_id,
            "provider": self.config.provider,
            "model": self.config.model,
            "status": "error"
        }

        try:

            response = await self.client.post(
                self.config.base_url.rstrip("/")
                + "/chat/completions",

                headers={
                    "Authorization":
                        f"Bearer {self.config.api_key}"
                },

                json={
                    "model": self.config.model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "stream": False
                }
            )

            response.raise_for_status()

            data = response.json()
            choice = data["choices"][0]
            usage = data.get("usage") or {}

            content = choice["message"]["content"]

            if not isinstance(content, str):
                raise ValueError("模型没有返回有效文本")

            result = ModelResult(
                request_id=request_id,
                model=data.get("model", self.config.model),
                text=content,
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                latency_ms=(time.perf_counter() - start) * 1000,
                finish_reason=choice.get("finish_reason")
            )

            record.update({
                "status": "success",
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "finish_reason": result.finish_reason
            })

            return result

        except Exception as exc:

            record["error_type"] = type(exc).__name__

            raise

        finally:

            record["latency_ms"] = round(
                (time.perf_counter() - start) * 1000,
                2
            )

            self.log_path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            with self.log_path.open(
                "a", encoding="utf-8"
            ) as file:

                file.write(
                    json.dumps(
                        record,
                        ensure_ascii=False
                    ) + "\n"
                )