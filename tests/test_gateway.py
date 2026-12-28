import asyncio

import pytest
import httpx

from app.llm.gateway import ModelConfig, ModelGateway


def test_gateway_success(tmp_path):

    def handler(request):

        assert request.url.path == "/v1/chat/completions"

        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "choices": [
                    {
                        "message": {
                            "content": "测试成功"
                        },
                        "finish_reason": "stop"
                    }
                ],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 20
                }
            }
        )

    async def run():

        config = ModelConfig(
            provider="mock",
            base_url="http://mock/v1",
            model="test-model",
            api_key="fake-test-key"
        )

        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(
            transport=transport
        ) as client:

            gateway = ModelGateway(
                config,
                client,
                tmp_path / "calls.jsonl"
            )

            result = await gateway.chat([
                {
                    "role": "user",
                    "content": "hello"
                }
            ])

            assert result.text == "测试成功"
            assert result.prompt_tokens == 10
            assert result.completion_tokens == 20

        log = (tmp_path / "calls.jsonl").read_text(
            encoding="utf-8"
        )

        assert "fake-test-key" not in log

    asyncio.run(run())


def test_gateway_unauthorized(tmp_path):

    async def run():

        config = ModelConfig(
            provider="mock",
            base_url="http://mock/v1",
            model="test-model",
            api_key="invalid-key"
        )

        transport = httpx.MockTransport(
            lambda request: httpx.Response(401)
        )

        async with httpx.AsyncClient(
            transport=transport
        ) as client:

            gateway = ModelGateway(
                config,
                client,
                tmp_path / "calls.jsonl"
            )

            with pytest.raises(httpx.HTTPStatusError):

                await gateway.chat([
                    {
                        "role": "user",
                        "content": "hello"
                    }
                ])

    asyncio.run(run())