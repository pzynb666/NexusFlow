import argparse
import os
import time

from getpass import getpass

import httpx


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--chat",
        action="store_true"
    )

    args = parser.parse_args()

    base_url = os.getenv(
        "VLLM_BASE_URL",
        "http://127.0.0.1:18000/v1"
    ).rstrip("/")

    model = os.getenv(
        "VLLM_MODEL",
        "nexusflow-qwen"
    )

    api_key = (
        os.getenv("VLLM_API_KEY")
        or getpass("vLLM API Key: ")
    )

    headers = {
        "Authorization": f"Bearer {api_key}"
    }

    try:

        with httpx.Client(

            base_url=base_url + "/",

            headers=headers,

            timeout=120,

            trust_env=False

        ) as client:

            print("[CHECK] Connecting to:", base_url)

            started = time.perf_counter()

            response = client.get("models")

            response.raise_for_status()

            elapsed = (
                time.perf_counter() - started
            ) * 1000

            names = [

                item["id"]

                for item in response.json()["data"]
            ]

            print("[OK] Model service connected")

            print("[MODELS]", names)

            print("[LATENCY_MS]", round(elapsed, 2))

            if model not in names:

                raise RuntimeError(

                    f"模型名称不匹配，期望 {model}"

                )

            print("[OK] Model name verified")

            if args.chat:

                started = time.perf_counter()

                response = client.post(

                    "chat/completions",

                    json={

                        "model": model,

                        "messages": [

                            {
                                "role": "user",

                                "content": (
                                    "只回答240加220等于多少"
                                )
                            }
                        ],

                        "temperature": 0,

                        "max_tokens": 32
                    }
                )

                response.raise_for_status()

                result = response.json()

                print(

                    "[ANSWER]",

                    result["choices"][0]["message"]["content"]

                )

                print(

                    "[USAGE]",

                    result.get("usage")

                )

                print(

                    "[LATENCY_MS]",

                    round(

                        (
                            time.perf_counter() - started
                        ) * 1000,

                        2
                    )
                )

    except httpx.ConnectError:

        raise SystemExit(

            "无法建立连接，请检查vLLM和SSH隧道"

        )

    except httpx.TimeoutException:

        raise SystemExit(

            "请求超时，请检查GPU服务是否正常运行"

        )

    except httpx.HTTPStatusError as exc:

        raise SystemExit(

            f"模型服务返回HTTP {exc.response.status_code}"

        )


if __name__ == "__main__":

    main()