import argparse
import os

from getpass import getpass

import uvicorn


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true"
    )

    parser.add_argument(
        "--final",
        action="store_true"
    )

    parser.add_argument(
        "--port",
        type=int,
        default=8080
    )

    parser.add_argument(

        "--base-url",

        default="http://127.0.0.1:18000/v1"
    )

    parser.add_argument(

        "--model",

        default="nexusflow-qwen"
    )

    args = parser.parse_args()

    if not os.getenv("NEXUSFLOW_DB_PASSWORD"):

        os.environ["NEXUSFLOW_DB_PASSWORD"] = (

            getpass("NexusFlow database password: ")

        )

    if args.live:

        os.environ["VLLM_BASE_URL"] = args.base_url

        os.environ["VLLM_MODEL"] = args.model

        if not os.getenv("VLLM_API_KEY"):

            os.environ["VLLM_API_KEY"] = (

                getpass("vLLM API Key: ")

            )

        if not os.environ["VLLM_API_KEY"]:

            raise ValueError("API Key不能为空")

        print("[MODE] Live model enabled")

    else:

        os.environ.pop("VLLM_API_KEY", None)

        print("[MODE] Mock only")

    module = (

        "app.api.final_main:app"

        if args.final

        else "app.api.web_main:app"
    )

    print("[APP]", module)

    print(

        f"[URL] http://127.0.0.1:{args.port}"

    )

    uvicorn.run(

        module,

        host="127.0.0.1",

        port=args.port,

        workers=1,

        reload=False
    )


if __name__ == "__main__":

    main()