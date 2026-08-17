# 企业级 Agent Chat 平台 — 总体架构方案

| 版本 | 日期 | 状态 | 受众 |
|------|------|------|------|
| v0.1 (草案) | 2025-07-26 | 待评审 | 架构 / 后端 / 前端 / 运维 |

> 配套文档：[02-security-isolation.md](./02-security-isolation.md)（安全与用户隔离设计，独立成文）

---

## 1. 背景与目标

### 1.1 我们在做什么

构建一个**企业内部通用 Agent Chat 平台**，供全体员工通过浏览器使用。它不是一个套在 pi 上的 Web UI，而是：

> **Agent Gateway + Memory + Multi-user Session Layer**

- **Agent Gateway**：统一接入、鉴权、模型路由、用量计量、工具编排。
- **Memory**：跨会话的用户级长期记忆。
- **Multi-user Session Layer**：多用户隔离、多会话管理、聊天记录持久化与检索。

### 1.2 pi 的角色：无状态执行引擎

[pi](https://github.com/earendil-works/pi-mono) 在本平台中的定位是**短生命周期的无状态 Agent 执行引擎**：

- 每个用户请求创建一个 `AgentSession` 实例，跑完即销毁。
- 请求之间 pi 不保留任何状态；**数据库是唯一的状态权威**。
- pi 的上下文、记忆、会话信息全部来自数据库。
- **零侵入**：不修改 pi 源码，所有定制通过 SDK 的 inline 扩展工厂与事件钩子在宿主代码内完成。

### 1.3 核心诉求

1. 浏览器访问，左侧会话列表 + 右侧聊天界面。
2. 接入企业统一授权中心（SSO）登录。
3. 多人同时在线；同一用户可有多个会话；会话记录持久化。
4. 每个用户有跨会话的长期记忆。
5. 所有信息（记忆、聊天记录、会话信息）存入数据库。
6. **100% 用户隔离**：不同用户的会话、记忆绝不可互访。
7. HTTP + SSE（第一版不引入 WebSocket）。

---

## 2. 核心架构决策

以下 8 条决策已对齐，是本方案的基石。

| # | 决策 | 选择 | 理由摘要 |
|---|------|------|----------|
| 1 | pi 集成方式 | **SDK 同进程** | 类型安全、直接访问 AgentSession、inline 扩展、单进程多会话；不用 RPC 子进程 |
| 2 | 状态权威 | **DB 唯一源** | 请求级冷启动，pi 无状态；pi 文件只作运行时工作区 |
| 3 | 通信协议 | **HTTP + SSE** | 单向流式足够；第一版不上 WebSocket |
| 4 | 会话内分支 | **第一版不做**（schema 预留 `parent_id`） | 简化产品与数据；未来可演进 |
| 5 | 流中追加 | **第一版只做 abort**（关 SSE 连接） | steer 跨请求无意义；abort 即够 |
| 6 | Redis 定位 | **仅缓存/限流**，不进持久化链路 | 保持 DB 唯一源的简洁；避免双源一致性 |
| 7 | 模型配置 | **多档模型，管理员后台热配置** | 主模型 + 辅助模型；运行时下发，不重启 |
| 8 | compaction 模型 | **第一版用主模型** | 简单；后续可切辅助模型省钱 |

---

## 3. 总体架构

### 3.1 架构总览

```
┌────────────────────────────────────────────────────────────────┐
│  浏览器前端                                                      │
│  ┌──────────────┐  ┌────────────────────────────────────────┐  │
│  │ 会话列表      │  │ 聊天界面（流式渲染 / abort）             │  │
│  └──────────────┘  └────────────────────────────────────────┘  │
└───────────────────────────┬────────────────────────────────────┘
                            │ HTTPS（REST + SSE）
┌───────────────────────────┴────────────────────────────────────┐
│ ① 接入层 Gateway                                                 │
│    SSO 回调 / JWT 校验 / 路由 / 请求级 ctx（AsyncLocalStorage）   │
└───────────────────────────┬────────────────────────────────────┘
                            │
┌───────────────────────────┴────────────────────────────────────┐
│ ② 编排层 SessionOrchestrator                                     │
│    列会话 / 建会话 / 切换（带归属校验）/ 调度 AgentSession         │
└─────────┬───────────────────────────────┬────────────┬─────────┘
          │                               │            │
┌─────────┴──────────────┐  ┌─────────────┴──────────┐ │  ┌────────────────┐
│ ③ pi 集成层             │  │ ④ 持久化层              │ │  │ Redis（⑥）      │
│  AgentSession 工厂      │  │  DB（权威源）            │ │  │ 缓存/限流/计量  │
│  inline 扩展（落库/     │◄─┤  文件工作区（运行时）    │ │  │ 在线状态        │
│  记忆/钩子）            │─►│                         │ │  └────────────────┘
│  SessionManager.open   │  │                         │ │
└─────────┬──────────────┘  └─────────────────────────┘ │
          │                                               │
          │ ⑤ 记忆子系统 ────────────────────────────────►│
          │   （检索 + 注入 + 抽取）                        │
          │                                               │
          │ ⑦ 模型管理子系统（ModelRuntime 单例）           │
          │   主模型 / 辅助模型 / 管理员后台                │
          ▼                                               │
   ┌──────────────────┐                                   │
   │ ⑧ LLM Provider   │◄──────────────────────────────────┘
   │ 企业网关 / 各厂商 │
   └──────────────────┘
```

### 3.2 请求级生命周期（核心模型）

> **一次 HTTP 请求 = 一个 AgentSession 实例 = 一个 SSE 流。实例不跨请求存活。**

```
POST /api/sessions/:id/messages  (Authorization: Bearer <JWT>)
  │
  ├─ 1. 接入层：校验 JWT → 解析 userId → 注入请求级 ctx
  ├─ 2. 编排层：校验 session.user_id === ctx.userId（隔离）
  ├─ 3. 持久层：从 DB 取该会话有效窗口 entries
  ├─ 4. pi 集成层：物化为本地文件 → SessionManager.open → createAgentSession
  ├─ 5. session.prompt(text) + subscribe
  ├─ 6. pi 事件 → SSE 流式推前端
  ├─ 7. 每条新 entry（message/toolResult/compaction）经钩子实时写回 DB
  └─ 8. agent_settled → SSE done → dispose AgentSession → 删临时文件
       ↑ 客户端中途关连接 → 触发 session.abort()
```

---

## 4. pi 角色与上下文管理

### 4.1 关键认识

pi 的会话本质是**一棵 JSONL 条目树**（append-only entries，含 message / compaction / branch_summary 等）。其上下文管理（含自动压缩）**只依赖内存中的 entries 树，不依赖文件**——文件只是它的一种持久化后端。

> **数据库的 `entries` 表 ≈ 把 pi 的 JSONL 文件按行拆开存进表里。**

这意味着 pi 在文件模式下的所有能力（上下文构建、auto-compaction、分支），在我们的 DB + 文件工作区模型下**全部保留**。

### 4.2 compaction 是必需机制，不是可选优化

请求级冷启动要求"重建上下文"有明确上界。若每次请求都重建全量历史，长会话会爆。pi 的 compaction 恰好是上界的保证：

- 每次请求只重建**有效窗口**：最近一次 compaction entry + 其后的所有 entries。
- compaction entry 带 `retainedTail`，是**自包含 checkpoint**，无需回溯更早节点。
- 冷历史（compaction 之前）留在 DB（用于审计、搜索、可能的未来分支），不进 pi 内存。

> 不管一个会话聊了 1 万条还是 10 万条，有效窗口始终被压缩在 context window 的一小部分（几十到一两百条 entry）。重建成本（读 DB + 反序列化）是毫秒级。

### 4.3 pi 能力在本架构下的保留情况

| pi 能力 | 本架构下 | 说明 |
|---|---|---|
| 上下文构建 + auto-compaction | ✅ 完全保留 | 文件工作区重建后照常 |
| 手动 compact | ✅ 保留 | 可暴露为 API；compaction entry 落 DB |
| 流式输出、工具多轮调用 | ✅ 完全保留 | SSE 期间实例常驻 |
| abort | ✅ 保留 | 客户端关 SSE → 后端检测连接关闭 → `session.abort()` |
| steer / followUp | ⚠️ 第一版不做 | 同一 SSE 流内可做，但跨请求无意义；第一版只 abort |
| 会话内分支 (tree/fork) | ⚠️ 第一版不做 | schema 预留 `parent_id`；DB 保留全量 entries 以备将来 |

---

## 5. 持久化与恢复设计

### 5.1 双层结构：DB 权威 + 文件工作区

| 层 | 角色 | 特征 |
|----|------|------|
| **数据库** | 权威源 | 唯一真相；搜索/隔离/审计/备份/记忆全靠它；永不丢 |
| **本地文件** | pi 运行时工作区 | DB 的物化视图；放临时目录；**可丢、可删、可从 DB 重建** |

> **文件在这里不是持久化，而是"DB 数据的本地运行时格式"。** 它和 Redis 缓存是同类东西，只是缓存的是 pi 专用格式（JSONL）。

### 5.1.1 两个"工作区"概念（重要厘清）

本平台涉及两个不同的文件目录，常被混淆：

| 概念 | 用途 | 生命周期 | agent 可达 | 隔离 | 详见 |
|------|------|----------|-----------|------|------|
| **session 文件** | pi entries 物化（pi 运行时消费） | 请求级临时，可重建 | ❌ LLM 不可见 | 宿主目录隔离 | 本节 §5、02 §5.1–5.4 |
| **用户工作区** | agent 文件操作的 cwd；用户文件产物 | **持久，永久保留** | ✅ read/write 目标 | PathJailOps + OS 权限 | [03-sandbox.md](./03-sandbox.md) §4–§5 |

> §5 全篇"文件工作区"指 **session 文件**；**用户工作区**在 [03-sandbox.md](./03-sandbox.md) 详述。

### 5.2 工作流

```
请求开始
  │
  ├─ ① 从 DB 读有效窗口 entries（按 session_id, seq 排序）
  ├─ ② 物化到本地临时文件：{tmpdir}/pi-ws/{userId}/{sessionId}.jsonl
  │     （若文件已存在且为最新有效窗口，可复用，省一次物化）
  ├─ ③ SessionManager.open(文件路径)
  ├─ ④ createAgentSession({ sessionManager, model, extensions, ... })
  ├─ ⑤ prompt + 流式处理
  ├─ ⑥ 运行期每条新 entry 实时写回 DB（entries 表）+ 追加到文件
  └─ 请求结束：dispose AgentSession → 删除临时文件（或保留至冷却超时复用）
```

### 5.3 entries 落库时机

**第一版：实时落库**（每条 entry 产生即写 DB）。

- 对话是用户核心资产，丢不起。
- abort 时已落库的即为完整一致状态，无半截态。
- 现代 OLTP DB（PG/MySQL）写几条小 JSON 行无压力。
- 写放大的优化（Redis 缓冲层）留待演进，见 §12。

### 5.4 有效窗口的判定

恢复一个会话时，只加载：

1. 该会话当前活跃路径上**最近一次 compaction entry**（含其 `retainedTail`）。
2. 该 compaction entry 之后的所有 entries（按 seq）。

判定逻辑（SQL 层面）：
```sql
-- 找到最新 compaction 的 seq
SELECT MAX(seq) FROM entries
 WHERE session_id = $1 AND type = 'compaction' AND on_active_path = true;
-- 加载 seq > 该 compaction 的所有 entries（含 compaction 本身）
```

> `on_active_path` 字段：由于第一版不做分支，所有 entries 默认在活跃路径上。未来支持分支时用此字段标记。

---

## 6. 模块分解

### 6.1 接入层 Gateway

**职责**：SSO 对接、JWT 校验、路由、请求级上下文。

- SSO 登录流程：浏览器 → 授权中心 → 回调换 JWT → 后续请求携带 JWT。
- 每个请求解析 JWT 得 `userId`，注入 **AsyncLocalStorage** 请求级上下文。
- 整个异步链路（含 pi 回调、SSE、工具执行）可读 `ctx.userId`，**请求结束即销毁，绝不跨请求残留**。
- 提供管理员路由（`/api/admin/*`）的角色校验。

> SSO 具体协议（OIDC / SAML / CAS / 自研）待定，见 §13。

### 6.2 编排层 SessionOrchestrator

**职责**：会话生命周期编排、隔离主校验、调度 pi 集成层。

核心操作（均带归属校验）：
- `listSessions(userId)` — 列出我的会话
- `createSession(userId, title?)` — 建会话
- `getSession(userId, sessionId)` — 取会话（含历史消息）
- `renameSession / deleteSession`
- `sendMessage(userId, sessionId, text)` — 发消息，返回 SSE 流
- `abortMessage(userId, sessionId)` — 中止

**关键**：所有按 sessionId/memoryId 操作的方法，**第一步校验 `resource.user_id === ctx.userId`**，不匹配 → 403。校验集中在此层。

### 6.3 pi 集成层

**职责**：把 pi 当无状态引擎，按请求构建/销毁 AgentSession。

- `AgentSessionFactory.create({ userId, sessionId, model, ... })`
  - 从 DB 取有效窗口 → 物化文件 → `SessionManager.open`
  - `createAgentSession({ sessionManager, model, tools, customTools, resourceLoader })`
  - **工具注入**：一阶段 `tools` = 文件工具（read/write/edit/ls/grep/find），operations 注入 **PathJailOps**（路径监狱，指向用户工作区，见 [03-sandbox.md](./03-sandbox.md) §5）；**禁用 bash**。二阶段加 bash + 沙箱 operations（[03](./03-sandbox.md) §6）。
  - 注入 inline 扩展（落库、记忆、钩子），绑定 ctx.userId
- 事件桥接：pi `subscribe` → SSE 事件
- `dispose()`：销毁实例、删临时文件

> 详细钩子清单见 §10。

### 6.4 持久化层

**职责**：DB 访问、文件工作区管理。

- **Repository 层**：所有 DB 访问的唯一入口，**每个方法第一个参数强制 `userId`**。
- **RLS 兜底**：所有用户数据表开启 PostgreSQL Row-Level Security，见隔离文档 §4。
- **文件工作区管理**：路径 `{tmpdir}/pi-ws/{userId}/{sessionId}.jsonl`，服务端派生，路径隔离 + 双校验，见隔离文档 §5。

### 6.5 记忆子系统

**职责**：跨会话长期记忆的存储、检索、注入、抽取。

- **存储**：`memories` 表，按 user_id 隔离。
- **注入**：`before_agent_start` 钩子，按 ctx.userId 检索相关记忆，拼进 system prompt 或作 context message 注入。
- **抽取**：
  - *主动*：`save_memory` / `update_memory` 工具，LLM 自行决定记什么。
  - *被动*：`agent_end` 钩子，用辅助模型抽取"本会话值得记住的事实"。
- **检索**：第一版关键词检索（按 category + 全文）；未来可演进向量检索（RAG），见 §12。

> 记忆工具的参数 schema **不含 userId**，身份来自 ctx。详见隔离文档 §3 第 6 层。

### 6.6 模型管理子系统

**职责**：多档模型配置、管理员后台、运行时热下发。

- 平台持有 **`ModelRuntime` 单例**，所有 AgentSession 共用。
- 管理员后台配置存 DB（`admin_model_config` 表）。
- 启动时 / 配置变更时，用 `ModelRuntime.registerProvider()` + `setRuntimeApiKey()` 注入，**运行时热生效，不重启**。
- 按用途取模型：
  - 主对话：`createAgentSession({ model: 主模型 })`
  - 辅助任务（标题/记忆抽取/query 改写）：`getModel(provider, 辅助模型)` + `getApiKeyAndHeaders()` + pi-ai `complete()` 独立调用，不走 AgentSession。
  - compaction：第一版用主模型；未来可经 `session_before_compact` 钩子切辅助模型。

### 6.7 缓存与限流（Redis）

**第一版定位**：仅做平台级缓存/计数，**不碰 entries 持久化链路**。

- 会话列表 / 会话元数据缓存
- 用户在线状态
- 速率限制（按用户 / 按 IP）
- 用量配额计数（配合 `usage_ledger`）
- SSE 并发数限制

---

## 7. 数据模型（DB Schema）

> 所有用户数据表开启 RLS，策略 `USING (user_id = current_setting('app.uid'))`。详见隔离文档。

### 7.1 users
```sql
CREATE TABLE users (
  id            UUID PRIMARY KEY,
  sso_subject   TEXT UNIQUE NOT NULL,   -- SSO 主体标识
  name          TEXT NOT NULL,
  email         TEXT,
  dept          TEXT,
  role          TEXT DEFAULT 'user',    -- user / admin
  created_at    TIMESTAMPTZ DEFAULT now()
);
```

### 7.2 sessions
```sql
CREATE TABLE sessions (
  id            UUID PRIMARY KEY,
  user_id       UUID NOT NULL REFERENCES users(id),
  title         TEXT,                    -- 首轮后由辅助模型生成
  model         TEXT,                    -- 该会话使用的模型 id
  created_at    TIMESTAMPTZ DEFAULT now(),
  updated_at    TIMESTAMPTZ DEFAULT now(),
  last_entry_id TEXT                     -- 最新 entry id（便于增量）
);
CREATE INDEX ON sessions (user_id, updated_at DESC);
```

### 7.3 entries（核心：pi 的 entry 镜像）
```sql
CREATE TABLE entries (
  id            TEXT NOT NULL,           -- pi entry id（8-char hex）
  session_id    UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  user_id       UUID NOT NULL REFERENCES users(id),  -- 冗余，便于 RLS
  parent_id     TEXT,                    -- 预留分支能力
  seq           INTEGER NOT NULL,        -- 会话内顺序
  type          TEXT NOT NULL,           -- message/compaction/branch_summary/...
  message_json  JSONB NOT NULL,          -- pi AgentMessage JSON 原样
  on_active_path BOOLEAN DEFAULT TRUE,   -- 预留分支
  timestamp     TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (session_id, id),
  UNIQUE (session_id, seq)
);
CREATE INDEX ON entries (session_id, seq);
CREATE INDEX ON entries (user_id);                    -- RLS + 跨会话搜索
CREATE INDEX ON entries USING gin (message_json);     -- 全文检索
```

### 7.4 memories
```sql
CREATE TABLE memories (
  id                UUID PRIMARY KEY,
  user_id           UUID NOT NULL REFERENCES users(id),
  category          TEXT,                -- preference / fact / contact / ...
  content           TEXT NOT NULL,
  source_session_id UUID REFERENCES sessions(id),
  created_at        TIMESTAMPTZ DEFAULT now(),
  updated_at        TIMESTAMPTZ DEFAULT now(),
  revoked_at        TIMESTAMPTZ          -- 软删除
);
CREATE INDEX ON memories (user_id, category);
-- 未来: embedding VECTOR(1532) 用于 RAG
```

### 7.5 usage_ledger（用量计量）
```sql
CREATE TABLE usage_ledger (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID NOT NULL REFERENCES users(id),
  session_id    UUID REFERENCES sessions(id),
  provider      TEXT NOT NULL,
  model         TEXT NOT NULL,
  input_tokens  INTEGER,
  output_tokens INTEGER,
  cache_read    INTEGER,
  cache_write   INTEGER,
  cost          NUMERIC(12,6),
  purpose       TEXT,                    -- chat / title / memory / compaction
  ts            TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX ON usage_ledger (user_id, ts DESC);
```

### 7.6 admin_model_config（管理员模型配置）
```sql
CREATE TABLE admin_model_config (
  id            SERIAL PRIMARY KEY,
  role          TEXT NOT NULL,           -- main / aux / compaction
  provider      TEXT NOT NULL,
  model_id      TEXT NOT NULL,
  api_key_ref   TEXT,                    -- 指向密钥管理（不明文存表）
  base_url      TEXT,
  enabled       BOOLEAN DEFAULT TRUE,
  updated_at    TIMESTAMPTZ DEFAULT now(),
  updated_by    UUID REFERENCES users(id)
);
-- role='main' 全局唯一一条生效；aux 可多条
```

---

## 8. HTTP + SSE 接口契约

> 所有 `/api/*`（除 auth）需 `Authorization: Bearer <JWT>`。所有按资源 id 操作的接口先校验归属，失败 → 403。

### 8.1 认证
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/auth/login` | 跳转 SSO 授权中心 |
| GET | `/api/auth/callback` | SSO 回调，换发 JWT，重定向前端 |
| POST | `/api/auth/logout` | 注销 |
| GET | `/api/auth/me` | 当前用户信息 |

### 8.2 会话
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/sessions` | 列出我的会话（分页、搜索） |
| POST | `/api/sessions` | 创建会话（`{title?}`） |
| GET | `/api/sessions/:id` | 会话详情 + 历史消息 |
| PATCH | `/api/sessions/:id` | 重命名等 |
| DELETE | `/api/sessions/:id` | 删除（软删） |

### 8.3 消息（核心，SSE）
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/sessions/:id/messages` | 发消息，响应 `text/event-stream` |
| POST | `/api/sessions/:id/abort` | 中止当前生成 |

**POST `/api/sessions/:id/messages`**
- 请求体：`{ "text": "...", "images"?: [...] }`
- 响应：`Content-Type: text/event-stream`

SSE 事件（映射 pi 事件）：

| event | data 示例 | 来源 pi 事件 |
|-------|----------|--------------|
| `message_start` | `{messageId}` | message_start |
| `text_delta` | `{delta}` | message_update(text_delta) |
| `thinking_delta` | `{delta}` | message_update(thinking_delta) |
| `tool_start` | `{toolCallId, toolName, args}` | tool_execution_start |
| `tool_update` | `{toolCallId, partialResult}` | tool_execution_update |
| `tool_end` | `{toolCallId, result, isError}` | tool_execution_end |
| `turn_end` | `{message}` | turn_end |
| `usage` | `{tokens, cost}` | agent_end 的 usage 聚合 |
| `error` | `{message}` | error |
| `done` | `{}` | agent_settled |

### 8.4 记忆
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/memories` | 列出/搜索我的记忆 |
| DELETE | `/api/memories/:id` | 撤销一条记忆 |

### 8.5 模型与管理员
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/models` | 我可用的模型 |
| GET | `/api/admin/models` | （管理员）当前配置 |
| PUT | `/api/admin/models` | （管理员）配置模型/key |

---

## 9. 关键流程时序

### 9.1 发消息（完整核心流程）

```
前端                接入层          编排层           pi集成层          持久层/DB
  │  POST msg,JWT    │               │                 │                 │
  ├─────────────────►│ 校验JWT       │                 │                 │
  │                  │  ctx.uid=X    │                 │                 │
  │                  ├──────────────►│ 校验归属        │                 │
  │                  │               │ session.user_id │                 │
  │                  │               │  == X ?         │                 │
  │                  │               ├────────────────►│ 取有效窗口       │
  │                  │               │                 │ ◄───────────────│
  │                  │               │                 │ 物化文件         │
  │                  │               │                 │ SM.open         │
  │                  │               │                 │ createAgentSession
  │                  │               │                 │ prompt(text)    │
  │                  │               │                 │ subscribe ──┐   │
  │  SSE: text_delta │ ◄─────────────┴─────────────────┤ 事件桥接    │   │
  │  SSE: tool_*     │                                  │             │   │
  │  SSE: done       │                                  │ 每条entry ──┼──►│ 写DB
  │                  │                                  │ dispose     │   │
  │                  │                                  │ 删临时文件   │   │
```

### 9.2 abort
```
前端关 SSE 连接（EventSource.close）
  → 后端检测 res 'close' 事件
  → session.abort()
  → 已落库 entry 即为最终状态（无半截态）
```

### 9.3 首条消息后的标题生成
```
agent_settled（首轮）
  → 编排层检测"该会话 title 为空"
  → 用辅助模型对首轮 user+assistant 文本生成标题（独立 complete 调用）
  → UPDATE sessions SET title = ... WHERE id = ...
  → 推送 SSE title 事件 / 或前端下次刷新
```

### 9.4 记忆被动抽取
```
agent_settled
  → 编排层判断是否需要抽取（如每 N 轮，或检测到偏好/事实）
  → 用辅助模型抽取结构化记忆（独立 complete 调用）
  → 写 memories 表（带 user_id）
```

### 9.5 compaction
```
pi 运行期 context 超阈值 → 自动 compaction
  → session_compact 钩子触发
  → CompactionEntry 写回 DB（entries 表）
  → 后续请求重建时从该 compaction 开始
```

---

## 10. pi 集成层：扩展钩子清单

所有定制通过 SDK inline 扩展（`DefaultResourceLoader` 的 `extensionFactories`）实现，**不碰 pi 源码**。

| 钩子 / API | 用途 |
|------------|------|
| `before_agent_start` | 注入用户记忆（按 ctx.userId 检索）；可定制 system prompt |
| `message_end` / `turn_end` | 实时把新 message/toolResult 落库 |
| `session_compact` | 把 CompactionEntry 落库 |
| `agent_end` | 聚合 usage 写 usage_ledger；触发标题生成 / 记忆抽取 |
| `tool_call` | 权限审计；危险工具拦截（如自定义工具的敏感操作） |
| `tool_result` | 工具结果落库前处理 |
| `subscribe` 事件流 | 桥接到 SSE |
| `before_agent_start`（cwd 中性化） | 把 system prompt 中 cwd 显示改为中性 `/workspace`，防 userId/路径泄漏（[03](./03-sandbox.md) §5.4） |
| `customTools` | 企业内部能力工具（查工单、知识库、发邮件…），**参数不含身份字段** |
| `defineTool` | 记忆工具 `save_memory` / `update_memory` / `search_memory` |

**关键设计**：所有钩子与工具的闭包**捕获本次请求的 ctx.userId**，身份来自服务端上下文，永不来自 LLM/客户端参数。详见隔离文档 §3 第 6 层。

---

## 11. 部署与水平扩展

### 11.1 单实例起步
- Node 服务（Fastify 推荐）+ PostgreSQL + Redis。
- pi 通过 `@earendil-works/pi-coding-agent` 以库形式引入。
- 进程管理：PM2 / systemd。

### 11.2 水平扩展（无粘滞）
**因 pi 无状态、DB 为唯一源，后端实例完全对等**：
- 任意实例都能从 DB 重建任意会话。
- **不需要会话粘滞（sticky）路由**。
- 仅 SSE 流存活期间请求落在某实例，流结束即释放。
- 负载均衡用普通 round-robin / least-connections。

### 11.3 文件工作区在多实例下
- 每个实例本地维护各自的 `{tmpdir}/pi-ws/{userId}/` 物化缓存。
- 文件可丢、可从 DB 重建，实例间**无需共享文件系统**。
- 任一实例宕机，请求重路由到其他实例，从 DB 重建即可恢复。

### 11.4 用户工作区部署
- **一阶段单实例（或主从 HA）**：用户工作区 `{dataDir}/workspaces/{token}/` 在本地磁盘持久。
- **多实例水平扩展时**：用户工作区须迁移到**共享存储（NFS）或对象存储+本地缓存**，否则跨实例请求找不到工作区。
- 迁移只换 `PathJailOps` 底层 fs，工具层与路径检查零改动（operations 抽象，[03](./03-sandbox.md) §7）。
- session 文件（§11.3）无此问题——请求级临时、可从 DB 重建。

---

## 12. 演进路线

| 阶段 | 内容 |
|------|------|
| **v0.1 一阶段（尽快交付）** | 单实例，DB 权威 + session 文件，SSE，关键词记忆，主/辅双模型，RLS 隔离，**禁 bash + PathJailOps 用户工作区**（[03](./03-sandbox.md) §5） |
| v0.2 二阶段 | **沙箱启用 bash/代码执行**（[03](./03-sandbox.md) §6），其余能力不变 |
| v0.3 | 多实例水平扩展：用户工作区迁移共享/对象存储；Redis 热读缓存 |
| v0.4 | 记忆向量检索（RAG，embedding 列）；会话/记忆搜索增强 |
| v0.5 | compaction 切辅助模型；用量配额与部门统计 |
| v0.6 | 可选：会话内分支（tree/fork）；steer（流中追加） |

---

## 13. 待定 / 开放问题

| # | 问题 | 影响 | 默认建议 |
|---|------|------|----------|
| 1 | SSO 协议（OIDC / SAML / CAS / 自研） | 接入层实现 | 待业务方确认 |
| 2 | 工具范围（文件/命令类） | customTool 开发量 | **一阶段：禁 bash，文件工具经 PathJailOps 路径监狱**（[03-sandbox.md](./03-sandbox.md) §5）；二阶段加沙箱启用 bash（§6）；企业内部 customTool 另行规划 |
| 3 | 是否一上来就按用户/部门做用量配额 | usage_ledger 用法 | v0.1 只计量不限额 |
| 4 | LLM 出口：直连各厂商 / 走企业统一网关 | 模型管理配置 | 倾向企业网关 |
| 5 | 前端框架（React / Vue） | 前端工程 | 待定 |
| 6 | 密钥管理（api_key_ref 如何落地） | 安全 | 倾向 Vault / KMS |

---

## 附录 A：pi 能力 → 本方案映射

| 需求 | pi 能力 | 方案落点 |
|------|---------|----------|
| 无状态执行 | `createAgentSession` + `SessionManager.open` | §6.3 请求级工厂 |
| 流式输出 | `session.subscribe` 事件 | §8.3 SSE 桥接 |
| 中止 | `session.abort()` | §9.2 |
| 上下文压缩 | auto-compaction（inMemory 工作区原生） | §4.2, §5 |
| 多模型 | `ModelRuntime` + `getModel` + `complete()` | §6.6 |
| 定制 | inline `extensionFactories` + 钩子 | §10 |
| 自定义工具 | `customTools` / `defineTool` | §10 |
| 会话持久化 | SessionManager entries 树 → DB 镜像 | §5, §7.3 |

## 附录 B：术语表

- **pi**：底层 Agent 执行引擎（`@earendil-works/pi-coding-agent`）。
- **AgentSession**：pi 的一次会话运行实例。
- **SessionManager**：pi 管理会话 entries 树的组件。
- **entry**：pi 会话树的一个节点（message/compaction/...）。
- **有效窗口**：最近一次 compaction entry + 其后的 entries，pi 运行所需的上下文。
- **工作区文件**：DB 有效窗口的本地物化（JSONL），pi 运行时消费。
- **RLS**：PostgreSQL Row-Level Security，行级安全，引擎级隔离兜底。
- **主模型 / 辅助模型**：分别用于主对话 / 标题·记忆·摘要等轻量任务。
