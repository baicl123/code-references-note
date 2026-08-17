# 07 · Typert 网关、SDK 与构建链

> 本文对应源码：`packages/api/`、`packages/typert/`、`packages/sdk/`、`python/sdk/`、`docs/api-gateway.md`、`docs/development.md`。这是 dsh 的「跨边界」层：Host/Client 分裂、进程外 SDK、构建链。

## 一、Host / Client 双聚合

dsh 的 Web 应用是 **Host + Client** 两半：

- **Host**（`packages/host/`、`apps/web` 的 host 半）：Node 端，跑 Cordis tree、agent、session、tools。
- **Client**（`packages/client/`、`apps/web` 的 browser 半）：浏览器端，shell/wire/object services/slots/`ui-*` 插件。

### 1.1 为什么是两个 ts.Program

```ts
// docs/development.md
// Host 和 Client 都在相同 key 下 declaration-merge cordis 的 Context 接口，但带不同服务；
// 一个 program 同时看到两边 merge 会报 collision。
```

collision 只存在于 `ts.Program` 内——模块解析不触发——所以 solution 可引用两个 aggregate，一个 paths facade 可跨两边。

| 文件 | 角色 | 是否成 program |
|---|---|---|
| `tsconfig.json` | solution root：`extends` base、`files: []`、引用两个 aggregate。tsserver 发现入口 + 显式跑完整 Project Reference graph 的入口 | 否 |
| `tsconfig.host.json` | Host aggregate：Host 包、examples、tests、scripts、website、`api/remotes` 的 Host 例外 | 是 |
| `tsconfig.client.json` | Client aggregate：`packages/client/*`、`apps/web`、`api/remotes` 的 Client 例外 | 是 |
| `tsconfig.base.json` | 共享 compilerOptions + source paths map。无 include（否则泄漏进每个 extending 包） | 否 |
| `tsconfig.base.client.json` | 浏览器设置（jsx、DOM libs、`types: []`） | 否 |

三条纪律：
1. `tsconfig.base.json` 永不获 `include`/`files`。
2. 建 repo-wide `ts.Program` 的脚本显式 seed host 或 client aggregate——**绝不** root solution。
3. 新包只注册进一个 aggregate。同时有 Node loader entry 和 browser entry **不是**拆包理由——普通 Client 插件在 Client 构建阶段产两个 runtime artifact。

### 1.2 `api/remotes` 是唯一例外

`api/remotes` 是仓库里唯一 split Host/Client tsconfig 的包：Host entry 须进 Host Typert graph，Client entry 依赖 Host tsdown 先生成的 `/remote` 声明。**不要把这个结构抄到别的包。**

## 二、Typert：类型图生成

Typert = **type graph generator + loader + runtime registry**（`packages/typert/`）。

- `typert/generator`：严格分析 Host `ts.Program` 的 Remote 签名、类型图、lookups、Contexts、源位置，生成 Host 与 Host-for-Client artifact。
- `typert/loader`：加载生成 artifact。
- `typert/registry`（`ctx.typert`）：运行时类型 registry。
- `typert/protocol`：声明装饰器、Gateway 绑定、merge-extensible 协议 map、调用描述符、provider 类型；**不启动 TS 分析、不注册 Cordis 服务**。

**只在 Host tsdown 期间跑**，seed `tsconfig.host.json`。分析 Host 类型，生成 Host 反射 artifact **和** Host-for-Client Remote projection。Client tsdown 不启动 Typert。

## 三、API Gateway：Remote 方法调用

来源：`docs/api-gateway.md`。业务服务用 `@Remote` / `@RemoteScope` 选暴露给 Client 的方法。未标记方法不进生成 Client 类型或 runtime contribution，不能经 `ctx.remote` 调。

### 3.1 编程模型

```ts
export class GoalService extends TypertRemoteService {
  constructor(ctx: Context) { super(ctx, 'goals') }

  @Remote('create')
  createForClient(agent: Agent, request: CreateGoalRequest, signal: AbortSignal): CreateGoalResult {
    signal.throwIfAborted()
    return this.create(agent, request)
  }

  @RemoteScope('agent', 'current')
  currentForClient(): CreateGoalResult { return { accepted: true } }
}
```

- `@Remote`：调用根 Host Context 上注册的 Cordis 服务。复杂 Host 对象不能直接过线——业务包须通过 `TypertLookupMap` 声明其与 wire identity 的关联，并在 runtime 用 `ctx.typert.lookups` 注册默认解析 provider。如 `Agent` 参数 `agent` → wire 字段 `agentId`，Gateway 调用前把 id 解析回 Host 对象。
- `@RemoteScope(key)`：先经 `ctx.typert.contexts` 把 identity 解析成 scoped Context，再取服务调方法。用于方法本身依赖 scoped 组合且不需显式收 `Agent` 等。
- 服务通常 extend `TypertRemoteService` 显式绑 Cordis service key + 默认 Remote namespace。
- Remote 方法可同步返回值或返回 Promise。协作取消：Host 签名最后参数须是 `signal: AbortSignal`（全局类型），记进描述符而非进 `args`；生成 Client 方法接受可选最后 `AbortSignal`。

### 3.2 Client 侧

Client 用普通对象上的具体函数（**不是 JS Proxy**）。直接与 scoped 调用出现在 `ctx.remote.<namespace>` 和 `agentCtx.remote.<namespace>`。每个 namespace 是一个被 trace 的 Cordis child Service（注册为 `remote.<namespace>`）；Client assembly 经 `ctx.remote.$mount()` 挂 contribution，namespace 在其最后方法撤回后卸载。

```ts
await ctx.remote.goals.create(agentId, { objective: 'ship it' })        // 直接
await agentCtx.remote.goals.create({ objective: 'ship it' })           // scoped（identity 隐式）
```

Client 应用只 assemble `@deepseek-ai/dsh-api-remotes`——该包 import 选中业务包的 `/remote` 子路径为 runtime 值，经 `ctx.remote.$mount()` 挂 contribution，并 re-export 同文件的声明合并。**加 Host Remote 包是 Client composition owner 的显式选择。**

### 3.3 运行时调用

Remote 与 API Proxy 共享 Connection 的 `/api` route。Client Remote 调 `connection.rpc.call('/api', '<namespace>/<method>', { args }, signal)`；HTTP carrier 映射到 `POST /api/<namespace>/<method>`，payload 只含命名 `args` 对象。

Connection 在 HTTP bridge 前做 `/api` 的统一信任检查，然后在共享 FetchHandler 按拦截器序分发。Typert Gateway 只 claim 有严格描述符或 active SRC marker 的两段 endpoint；未 claim 的回落到 API Proxy。**Connection 拥 transport/RPC id/响应信封/请求取消；Gateway 只拥有 Remote 数据协议与业务分发。**

每次调用，Gateway 从当前 registry 解析描述符与 live service（不缓存业务对象）：要求 `args` 字段精确匹配描述符、用 codec 校验 wire 值、经 lookup/Context provider 解析对象或 receiver、调目标方法、校验返回值。任一缺失/不匹配在进/出业务代码前后 fail。

### 3.4 生成 artifact

每个贡献业务包把生成文件写进**自己的 `lib/`**（不是源码目录）：

| 文件 | 消费者 | 内容 |
|---|---|---|
| `typert.host.js` | Host Loader | Host 反射、严格调用描述符、schema 注册值 |
| `typert.host.d.ts` | Host 类型系统 | Host 声明 |
| `typert.remote-client.js` | `api-remotes` | 可挂载 `TypertRemoteContribution`（严格描述符 + runtime codec） |
| `typert.remote-client.d.ts` | Client 类型系统 | `TypertRemoteNamespaceMap`/`TypertRemoteScopeMap` 声明合并 + Client-safe 类型引用 |
| `typert.remote-client.d.ts.map` | 编辑器 | 把生成方法属性映射回 Host 源方法 |

业务包经 `./typert` 暴露 Host Loader entry，经 `./remote` 暴露 Host-for-Client entry。参数名来自 wire 字段，参数与返回类型引用业务包导出的 Client-safe 类型。declaration map 让支持它的编辑器能从 Client 调用导航到真实实现而非停在生成 `.d.ts`。

### 3.5 SRC 开发降级

Host 从源码启动（`node --import tsx/esm`）时不执行 Typert 编译插件。标准装饰器初始化仍把方法名与调用模式记进 module-private `WeakMap`，`TypertRemoteService`/`bindTypertRemote()` 供显式 service binding——Gateway 据此构造较弱临时描述符，无需启动 `ts.Program`。

- 解析简单参数名：匹配已注册 lookup 的 `parameter`（如 `agent`/`session`）用其 wire 字段并在 Host 解析对象；其它参数仅校验无环、JSON-safe、无特殊原型。
- SRC **不**读 TS 类型、不生成 Zod schema、不推断可选参数、不支持解构/默认值/rest/重名参数。
- SRC 只解决 Host 从源码跑的分发。Client 不从运行 Host 发现装饰器，Client Remote 拒绝挂载缺严格 codec 的 SRC 描述符——其类型/codec/注册值永远来自最近生成的 `lib/typert.remote-client.*`。

## 四、SDK：进程外运行时

dsh 提供**进程外 SDK**——把 agent 运行时跑在子进程，经 JSON-RPC 通信。这是 Python SDK 与自动化集成的入口。

### 4.1 协议（`packages/sdk/protocol/src/types.ts`）

newline-delimited JSON-RPC over stdio。`serverInfo.name` 保持 wire-stable `deepseek-harness-sdk-runtime`。

**Client → Server 请求**（`HarnessSdkRequestMap`）：
- `initialize`：`{ cwd, provider, model, maxTokens? }` → `{ serverInfo: { name, version } }`
- `session/prompt`：`{ sessionId, contentBlocks }` → `{ messageId }`（未知 sessionId 懒创建 agent+session）
- `shutdown`：`undefined` → `{}`

**Server → Client 通知**（`HarnessSdkNotificationMap`）：
- `session.event`：`{ sessionId, event }`（完整 session-log 事件信封，流式）
- `session.status`：`{ sessionId, status: 'idle'|'running' }`
- `subagent.started`：`{ parentSessionId, childSessionId }`
- `subagent.finished`：`{ provider, agentId, parentSessionId, childSessionId, status: 'ok'|'error', stopReason, lastAssistantMessage? }`

### 4.2 Python SDK（`python/sdk/src/deepseek_harness/`）

公开 API（`__init__.py`）：`DeepSeekHarness`、`DeepSeekHarnessConfig`、`Session`、`RunResult`、`HarnessClient`、`HarnessConfig`、`SdkProtocolError`、`IncomingRequest`、`InitializeResponse`、`JsonObject`、`Notification`、`ServerInfo`。

**两层**：
- `DeepSeekHarness`（`api.py`）：高级同步 SDK，runtime 子进程懒启动、跨 `run` 调用复用。`run(input, session_id=...)` → `RunResult`。
- `HarnessClient`（`client.py`）：底层 JSON-RPC 客户端，spawn 子进程、读写 stdin/stdout、reader/stderr 守护线程、请求-响应关联、通知订阅。

`RunResult`：`session_id`、`final_response`（最后一个 `assistant/message` 的 text block 拼接）、`finish_reason`（最后一个 `turn/end` 的 `reason.kind`）、`events`（root-session 事件）、`notifications`、`session_root`。

### 4.3 Bundled runtime：单文件部署

`python/sdk-runtime`：单 exe 部署根，纯依赖 manifest，其闭包是 exe 打包与 Python 运行时分发的内容。`deepseek_harness_runtime` 包提供 `resolve_bundled_launch_args()` 与 `bundled_default_config_path()`。

- 目标机**不需要 Node.js**。
- `HarnessClient._default_launch_args()`：优先 `runtime_bin` → `bridge_bin` → bundled runtime。
- `_inject_bundled_default_config(env)`：bundled launch 且无显式 config 时注入默认 config（`DSH_CORDIS_CONFIG`）。
- 默认 provider `deepseek-official`、model `deepseek-v4-flash`。

### 4.4 会话树通知过滤

`subscribe_session_notifications(session_id)` 订阅一个 session **及其后代**（从 subagent 生命周期边发现）。`_record_session_relationship_locked` 在 `subagent.started` 时记 `child → parent`；`_session_is_descendant_of` 沿 parent 链向上查（带 visited 防环）。

### 4.5 一个完整 run 的语义

`Session.run()`（`api.py:132`）：
1. 订阅 session 通知。
2. `session_prompt` 拿 `messageId`。
3. 等待 inbox 收据（`agent/inbox/spliced` 含该 messageId）——这是「我的消息被收到」的标志。
4. 收集通知直到 `session.status` = `idle`（whole-agent idle）。
5. 返回 `RunResult`（从收集的 events 算 final_response / finish_reason）。

> 这正兑现了 05 的「调用者必须显式定义自己的 run 区间」：从 inbox 收据到下一个 whole-agent idle。

## 五、ACP：自动化专用 Agent Client Protocol

`packages/acp/`：automation-only ACP server。把 fresh agent session 经 JSON-RPC stdio 暴露（`demo:acp`）。ACP 也实现 `ctx.approval`（为自己的 agent 作 answerer）。

## 六、构建链

### 6.1 构建顺序

```sh
tsc -b tsconfig.host.json        # Host tsc → lib/types
tsdown --env.DSH_BUILD_FACE host # Host tsdown（Typert 在此跑）→ bundle runtime
tsc -b tsconfig.client.json      # Client tsc
tsdown --env.DSH_BUILD_FACE client  # Client tsdown
pnpm run build:web               # Web 前端
```

- 两趟 tsdown 用同一完整 workspace match，**不**扫 build artifact 发现 Client 包、**不**维护 Host/Client 包 filter list。包级 tsdown config 经 `DSH_BUILD_FACE` 选当前阶段 entry。
- tsdown 只消费前一 tsc 阶段 emit 到 `lib/types` 的 JS。
- Typert 只在 Host tsdown 跑，seed `tsconfig.host.json`。
- 所以 `pnpm run typecheck` 先跑完整 Host lib 阶段（含生成 Typert contract）再 Client tsc；`pnpm run build` 继续到 Client tsdown + Web build。

### 6.2 源码面 vs 制品面（永不混）

- **静态门禁与测试**经 tsconfig base `paths` 解析 workspace import 到 `src`，在干净树上须通过。
- **消费 built `lib/`** 的门禁显式声明该依赖。
- 生成 Host-for-Client Remote 声明是刻意例外：公开 `typecheck`/`lint`/`doc-typecheck` 先生成它们；内部 `*:contracts-ready` 脚本假设调用它们的公开命令或调度门禁已依赖 Typert contract 生成 pass 或完整 build。

### 6.3 命令速查（`package.json` scripts）

```sh
pnpm install            # pnpm workspaces, node ^22.19 || >=24
pnpm run build          # build:lib:host → tsdown host → build:lib:client → tsdown client → build:web
pnpm run typecheck      # build:lib:host + typecheck:contracts-ready
pnpm run test           # vitest 单元
pnpm run test:coverage  # CI 覆盖门禁：packages/*/*/src 每文件 100%
pnpm run test:e2e       # 真 API 测试；无 DEEPSEEK_API_KEY 自跳过
pnpm run test:snapshot  # 无 key ACP/headless replay vs 预期输出
pnpm run lint           # oxlint
pnpm run hygiene        # knip + publint + workspace constraints + NodeNext consumer check + ...
pnpm run doc-sync       # 全文档门禁
pnpm run website:build  # VitePress build（兼作死链检查）
pnpm dsh --profile headless "task"   # 从源码跑一个任务（需 DEEPSEEK_API_KEY）
```

> **CI 覆盖门禁是 `test:coverage`，不是 `test`**。snapshot 测试要求：每个非平凡模型/产品用户可见行为变更须在同一 PR 经真实可运行示例加/更无 key snapshot；包测试、e2e-only 断言、mock-only fixture 不能替代组装应用 transcript。

### 6.4 Lefthook 与门禁

`lefthook.yml` 是快速本地检查点：
- `pre-commit`：校验 staged pairing record、`.oxlintrc.staged.json` profile + 一次有界重试 fix、staged 文件 whitespace、vendor manifest guard、`THIRD_PARTY_NOTICES.md` 再生。
- `pre-merge-commit`：index-backed pairing check。
- `pre-push`：`pnpm run typecheck`（完成 Host lib 阶段含生成 Typert contract）。

hooks 故意**不**跑测试/snapshot/文档/build/hygiene——贡献者跑与改动行为相关的检查；CI 拥有穷尽覆盖。可选 `pnpm run check:all` 跑完整本地门禁集。

### 6.5 海量 verify-* 门禁

`package.json` 列了几十个 `verify-*` 脚本（doc-budgets、md-links、md-wrap、package-invariants、built-package-invariants、cordis-config、node-next-types、optional-dependency-imports、runtime-closure、vendored-links、export-jsdoc、type-equiv、scoped-events、module-graph、cordis-catalog、tool-catalog、config-catalog、persistence-catalog、third-party-notices、agent-note-* 等）。这些是「机械可查不变量」的执行化——把不变量写进顶层 gate 并证明每个改动的接受路径拒绝非法情况。

## 七、TODO 标记与文档对等

- **TODO 标记**按紧急度：`FIXME`（应阻塞新发布）/ `TODO`（尽快修）/ `XXX`（某天可能修，最低优先级）。
- **文档随代码变更**：受影响 README 与 JSDoc 契约一起更新；`doc-sync` 门禁能查的都查。
- **`ts type-equiv` 围栏**：把源码等价声明贴进文档并登记到 `scripts/type-equiv.manifest.json`，`verify-type-equiv` 用 TS parser 提取声明 + JSDoc 断言块匹配。改了声明或 JSDoc，gate fail 直到更新贴的。

## 八、记忆要点

1. **Host/Client 是两个 ts.Program**（Context merge collision）；`api/remotes` 是唯一 split 例外。
2. **Typert 只在 Host tsdown 跑**，生成 Host 反射 + Host-for-Client Remote projection。
3. **`@Remote`/`@RemoteScope`** 选暴露方法；Client 经 `ctx.remote.<ns>` 具体函数调（非 Proxy）。
4. **Connection 拥 transport，Gateway 拥 Remote 协议**；`/api` route 共享。
5. **SRC 降级**让源码启动的 Host 能分发，但 Client 永远用生成 artifact。
6. **SDK = JSON-RPC stdio**：initialize/session/prompt/shutdown + 4 通知；Python SDK 两层（DeepSeekHarness / HarnessClient）；bundled runtime 单 exe 免 Node。
7. **构建顺序固定**：Host tsc → Host tsdown(Typert) → Client tsc → Client tsdown → Web。
8. **源码面 vs 制品面永不混**；CI 覆盖门禁是 `test:coverage`。
