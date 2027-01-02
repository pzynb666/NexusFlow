import json
import time
import uuid
import logging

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

    tool_calls: list[dict] = field(
        default_factory=list
    )


class ModelGateway:

    def __init__(
        self,
        config,
        client,
        log_path=Path("logs/model_calls.jsonl")
    ):

        self.config = config

        self.client = client

        self.log_path = Path(log_path)

    async def chat(
        self,
        messages,
        max_tokens=256,
        temperature=0.2,
        tools=None,
        response_format=None
    ):

        request_id = uuid.uuid4().hex

        start = time.perf_counter()

        record = {
            "request_id": request_id,
            "provider": self.config.provider,
            "model": self.config.model,
            "status": "error"
        }

        payload = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False
        }

        if tools:

            payload["tools"] = tools

            payload["tool_choice"] = "auto"

        if response_format is not None:

            payload["response_format"] = (
                response_format
            )

        try:

            response = await self.client.post(
                self.config.base_url.rstrip("/")
                + "/chat/completions",

                headers={
                    "Authorization":
                        f"Bearer {self.config.api_key}"
                },

                json=payload
            )

            response.raise_for_status()

            data = response.json()

            choice = data["choices"][0]

            message = choice["message"]

            usage = data.get("usage") or {}

            tool_calls = (
                message.get("tool_calls") or []
            )

            content = message.get("content")

            if content is None and tool_calls:

                content = ""

            if not isinstance(content, str):

                raise ValueError("无效模型响应")

            result = ModelResult(
                request_id=request_id,
                model=data.get(
                    "model",
                    self.config.model
                ),
                text=content,
                prompt_tokens=usage.get(
                    "prompt_tokens"
                ),
                completion_tokens=usage.get(
                    "completion_tokens"
                ),
                latency_ms=(
                    time.perf_counter() - start
                ) * 1000,
                finish_reason=choice.get(
                    "finish_reason"
                ),
                tool_calls=tool_calls
            )

            record.update({
                "status": "success",
                "prompt_tokens":
                    result.prompt_tokens,

                "completion_tokens":
                    result.completion_tokens,

                "finish_reason":
                    result.finish_reason,

                "tool_call_count":
                    len(tool_calls)
            })

            return result

        except Exception as exc:

            record["error_type"] = (
                type(exc).__name__
            )

            raise

        finally:

            record["latency_ms"] = round(
                (time.perf_counter() - start) * 1000,
                2
            )

            try:

                self.log_path.parent.mkdir(
                    parents=True,
                    exist_ok=True
                )

                with self.log_path.open(
                    "a",
                    encoding="utf-8"
                ) as file:

                    file.write(
                        json.dumps(
                            record,
                            ensure_ascii=False
                        ) + "\n"
                    )

            except OSError:

                logging.warning(
                    "模型调用日志写入失败"
                )