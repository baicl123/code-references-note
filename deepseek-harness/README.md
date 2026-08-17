# deepseek-harness 项目深度研究学习

本仓库是对 [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)（`dsh`）源码的**彻底、深入研究与学习笔记**。

- **源码位置**：`~/workspace/code/references/deepseek-harness`（已 clone，版本 `dsh-v0.1.0-rc.7`）
- **项目定位**：DeepSeek AI 开发的开源 agent harness，采用「一切皆插件」架构，基于 vendored Cordis。

## 这是什么

DeepSeek Harness（`dsh`）是一个 agent 运行时框架：模型适配器、工具注册表、会话日志、agent loop 本身全是插件，都可从配置替换。本笔记把它的架构彻底扒开，建立从心智模型到源码导读的完整知识体系。

## 阅读路线（面向人）

按序读 `docs/`，每篇都自洽、互相引用：

| # | 文档 | 核心内容 |
|---|---|---|
| 01 | [总览与心智模型](docs/01-总览与心智模型.md) | dsh 是什么、五个心智支柱、核心包脊柱、三类事件域、turn/step/round、capability seam、目录速览 |
| 02 | [Cordis 与组合机制](docs/02-Cordis与组合机制.md) | Cordis 五思想、分发模式、waterfall 语义、`cordis.yml`/`!!js`、profile/bundle 层叠、双锚点模块解析、app-bin 启动 |
| 03 | [核心架构与能力缝](docs/03-核心架构与能力缝.md) | 三种服务角色、七大核心包、**全部 ~60 个 ctx 服务地图**（角色/所有者/实现/消费者）、设计约束 |
| 04 | [Session 事件溯源](docs/04-Session事件溯源.md) | Model-visible⟺Logged、SessionEvent 类型、surface 派生、append 热路径、三段式创建、fork/resume、持久化后端 |
| 05 | [Agent 驱动生命周期](docs/05-Agent驱动生命周期.md) | AgentLoop 工厂、ReactLoopAgent 机器、Phase 状态机、turn/step 循环、preStep、buildRequest、Inbox、三源融合 cancellation、disposal |
| 06 | [工具管线与作用域](docs/06-工具管线与作用域.md) | 工具执行管线全景、三个 waterfall + emit、ToolDefinition 契约、Code Mode、并发调度、agent scope、shadowing |
| 07 | [Typert 网关、SDK 与构建](docs/07-Typert-网关-SDK-构建.md) | Host/Client 双聚合、Typert 类型图生成、API Gateway Remote 调用、JSON-RPC SDK、Python SDK、bundled runtime、构建链 |
| 08 | [源码导读地图](docs/08-源码导读地图.md) | 按「文件 + 关键行号」的精读指南，含建议精读顺序主线 |
| 09 | [实战与扩展手册](docs/09-实战与扩展手册.md) | 新行为归属表、插件骨架、注册工具/prompt/listener、换 provider、agent preset、profile patch、Python SDK 用法、开发流程、防御模式、常见为什么 |
| 10 | [事件系统与循环层级](docs/10-事件系统与循环层级.md) | 事件三域、四种分发模式、scope 过滤、全部事件清单、turn/step/round、goal、Ralph、派生视图关系链 |

**建议第一遍**：01 → 02 → 03 → 04 → 05 → 06 → 07，建立完整骨架；再按 08 的主线精读源码；遇到具体问题查 09/10。

## 一句话总结 dsh

> 基于 vendored Cordis 的「一切皆插件」agent harness。插件向共享 Context 贡献服务、类型化事件、可逆副作用。session 日志是唯一真相（model-visible⟺logged）。turn/step 机器从日志派生每个请求。能力缝（Service Definition/Provider/Consumer）让一次 provider 切换搬走整个执行世界。

## 定制化分析：多用户化改造

若计划把 dsh 改造为多用户 Web 服务（SSO/JWT、用户间 100% 隔离、可选高可用），见 [docs-customize/](docs-customize/README.md) ——可行性分析、侵入性评估、架构选型与实施指导。结论：**可行、低侵入、可插件化，推荐进程级隔离方案，dsh 源码零改动。**

## 面向 AI Agent

维护本笔记的 AI Agent 请遵循 [AGENTS.md](AGENTS.md)。

## 原始约定

- 你需要自己维护好 AGENTS.md 和 README.md。
- 没有调查就没有发言权！一切以代码为准，不要猜测，切记！
- 你最终输出的文档，要把面向人的和面向 AI Agent 的分开。
- 你的终极目的是让和你对话的人类彻底掌握 `deepseek-harness`。
