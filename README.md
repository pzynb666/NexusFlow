# NexusFlow

基于预算约束与动态任务图的可验证多智能体协同系统。

## Core Features

- Dynamic Task Graph
- Multi-Agent Collaboration
- Adaptive Model Routing
- Budget-Aware Scheduling
- Verifiable Task Execution
- Local Failure Recovery
- Remote Model Serving

## Architecture

本地应用服务器：
FastAPI、LangGraph、任务调度器与工具执行器。

远程推理服务器：
Linux、CUDA、vLLM 与开源大语言模型。

## Development Progress

Day 1:
- 统一项目工作区
- 独立 Python 虚拟环境
- Task Contract
- FastAPI Backend
- Automated Testing