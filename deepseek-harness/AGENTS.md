# AGENTS.md — deepseek-harness 学习笔记仓库

本文件是**面向 AI Agent** 的操作指南，用于维护 `/Users/white/workspace/note/deepseek-harness/` 这个「学习笔记仓库」。它与面向人的 `docs/` 分开。

## 仓库性质

这不是 dsh 的源码仓库，而是**对 dsh 源码的研究与学习笔记**。

- **被研究的源码**（只读参考）：`~/workspace/code/references/deepseek-harness`（已 clone，版本 `dsh-v0.1.0-rc.7`，remote `https://github.com/deepseek-ai/deepseek-harness.git`）。
- **本仓库**（可写）：`/Users/white/workspace/note/deepseek-harness/`，存放学习文档。

## 铁律

1. **没有调查就没有发言权！一切以代码为准，不要猜测，切记！** 任何结论必须能指回源码文件与行号，或指回 dsh 仓库内的官方文档（`docs/`、`AGENTS.md`、`.agents/notes/`）。
2. **面向人与面向 AI Agent 的文档分开**：
   - 面向人：`docs/*.md` + `README.md`（人类学习材料）。
   - 面向 AI Agent：本文件 `AGENTS.md`。
3. **终极目的**：让对话的人类彻底掌握 `deepseek-harness`。

## 文档结构

```
deepseek-harness/
├── README.md            # 面向人的入口 + 阅读路线图
├── AGENTS.md            # 本文件（面向 AI Agent）
└── docs/
    ├── 01-总览与心智模型.md
    ├── 02-Cordis与组合机制.md
    ├── 03-核心架构与能力缝.md
    ├── 04-Session事件溯源.md
    ├── 05-Agent驱动生命周期.md
    ├── 06-工具管线与作用域.md
    ├── 07-Typert-网关-SDK-构建.md
    ├── 08-源码导读地图.md
    ├── 09-实战与扩展手册.md
    └── 10-事件系统与循环层级.md
```

## 各文档职责

| 文档 | 职责边界 |
|---|---|
| 01 总览与心智模型 | 高层心智模型，不进源码细节；给后续文档铺「五支柱」 |
| 02 Cordis 与组合机制 | Cordis 框架 + profile/bundle 组合，对应 `vendor/` + `packages/boot/` |
| 03 核心架构与能力缝 | 核心包 + **全部 ctx 服务地图**（来源 `docs/capability-seams.md` 生成表） |
| 04 Session 事件溯源 | `packages/core/session/` 全解 |
| 05 Agent 驱动生命周期 | `packages/core/agent-loop/`（`agent.ts` + `index.ts`）+ `packages/core/agent/` |
| 06 工具管线与作用域 | `packages/core/tools/` + `packages/core/scope/` + `docs/tool-execution-pipeline.md` |
| 07 Typert 网关 SDK 构建 | `packages/api/` + `packages/typert/` + `packages/sdk/` + `python/sdk/` + `docs/api-gateway.md` + `docs/development.md` |
| 08 源码导读地图 | 按「文件 + 行号」的精读指南，是导航而非内容 |
| 09 实战与扩展手册 | 可操作清单 + 插件骨架 + 常见为什么 |
| 10 事件系统与循环层级 | 事件全景 + turn/step/round + goal + Ralph |

## 维护规则

### 改文档前

1. **先读对应源码**：本笔记的每条结论都应能指回 dsh 源码。改前重新核对源码当前状态（行号会随版本漂移）。
2. **行号会漂移**：源码在 `master` 上迭代。引用行号时注明「基于 `dsh-v0.1.0-rc.7`，以本机为准」，并在能拿到当前行号时更新。

### 内容准则（继承自 dsh 仓库的 prose standard）

- **直接、具体的术语**，不用隐喻。
- 写 `contract`/`boundary`/`shape` 前先问有没有更精确的词（如 `response fields`/`JSON validation`/`ESM exports`）。`contract` 留给前置/后置/不变量/兼容承诺。
- **一处事实一个家**（one home per fact）：同一事实只在一处定义，他处引用。
- 不复述代码、不叙述控制流、不保留 review 历史。
- 中文撰写；代码/术语保留英文原文。
- 每个 `ts type-equiv` 围栏的声明改动要同步（若笔记引用了源码声明）。

### 同步触发点

dsh 源码发生以下变化时，对应笔记应更新：

| dsh 变化 | 更新笔记 |
|---|---|
| `docs/architecture.md` 的 turn flow 或 "where new behavior goes" 表 | 01、05、09 |
| `docs/capability-seams.md`（生成图/表）增删服务 | 03、10 |
| `docs/event-producer-consumer.md`（生成矩阵）增删事件 | 10 |
| `packages/core/agent-loop/src/agent.ts` 或 `index.ts` 结构变化 | 05、08 |
| `packages/core/session/src/index.ts` 结构变化 | 04、08 |
| `packages/core/tools/src/index.ts` 管线变化 | 06、08 |
| `packages/boot/app-boot/src/profile.ts` 组合机制变化 | 02、08 |
| `packages/sdk/protocol/src/types.ts` 协议变化 | 07、08 |
| Typert/API Gateway 生成 pipeline 变化 | 07 |
| 新版本发布（`dsh-v*` tag） | 核对行号漂移，更新版本注记 |

### 不要做

- **不要**把 dsh 源码复制进本仓库（它是只读参考）。
- **不要**猜测未读源码的机制——先读再说。
- **不要**把面向 AI Agent 的内容混进 `docs/`（保持人/AI 分离）。
- **不要**删除原始约定（README 末尾的「原始约定」段）。
- **不要**在本仓库跑 dsh 的 build/test（那是源码仓库的事）。

## 验证笔记准确性的方法

当人类质疑某条结论时，AI Agent 应：

1. 打开 `~/workspace/code/references/deepseek-harness/<对应文件>`。
2. 定位到笔记声称的行号附近。
3. 核对结论与源码是否一致。
4. 不一致则更正笔记并更新行号；一致则向人类展示源码证据。

## 快速定位

- 想理解整体 → 01
- 想懂某个 `ctx.*` 服务 → 03 的服务地图表
- 想懂某个事件 → 10 的事件清单
- 想找某个文件读哪行 → 08
- 想动手扩展 → 09
- 想懂 turn/step 怎么跑 → 05
- 想懂 session 日志 → 04
- 想懂 Host/Client/SDK → 07
