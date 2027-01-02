# NexusFlow v1.0

## 项目名称

基于预算约束与动态任务图的可验证多智能体协同系统。

## 项目目标

实现一个能够进行结构化任务规划、DAG 并发执行、
模型路由、预算控制、工具调用、局部故障恢复、
数据库持久化与执行过程监控的 Agent 系统原型。

## 技术栈

- Python
- FastAPI
- LangGraph
- asyncio
- MCP
- PostgreSQL
- SQLAlchemy
- asyncpg
- vLLM
- HTML / CSS / JavaScript
- SSE
- pytest

## 本地启动

python -m scripts.run_server --final

浏览器访问：

http://127.0.0.1:8080

## 真实模型启动

启动远程 vLLM，建立 SSH 隧道。

python -m scripts.run_server --final --live

## 自动化测试

python -m pytest tests -v

## 算法对照实验

python -m experiments.day12_benchmark.benchmark --repeats 20

## 真实模型评估

python -m experiments.day14_live.evaluate --mode live

## 系统最终验收

python -m experiments.day15_acceptance.acceptance

## 核心实验

1. 正常 DAG 工作流执行。
2. 全量重试与局部恢复对照。
3. 并发预算预留与结算。
4. Python 进程崩溃恢复。
5. SSE 历史事件续读。
6. 真实模型工具调用与结果验收。

## 实验数据

实际运行结果保存在：

_local/artifacts/day12/
_local/artifacts/day14/

## 当前局限

- 主要验证财务对账标准业务场景。
- 当前使用单工作流后台执行器。
- 模型路由使用轻量级启发式评分机制。
- 不保证所有外部工具副作用恰好执行一次。
- 真实 GPU 租赁费用需要独立统计。
- 尚未实现生产级身份认证与分布式 Worker 集群。