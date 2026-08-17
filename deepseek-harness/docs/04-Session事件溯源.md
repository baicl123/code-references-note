# 04 · Session 事件溯源

> 本文对应源码：`packages/core/session/src/`（`index.ts`、`types.ts`、`surface.ts`、`request-header.ts`、`preparation.ts`、`chunk-rows.ts`、`repair.ts`）。这是 dsh「日志即真相」哲学的实现核心。

## 一、核心命题：Model-visible ⟺ Logged

任何到达模型请求的内容，**必须能从 session 日志重建**。这是一条运行时不变量。因此：

- 「新增一个模型可见的输入」=「新增一个 session 事件」→ 扩展 `SessionEventMap` 并从日志渲染。
- `deriveMessages()` 从日志派生 LLM 消息历史；原始 `assistant/chunk` 事件保留 replay 与 UI 保真。
- fork、resume、transcript、telemetry、persistence 全部从这条流派生。

## 二、Session 是什么

`Session` 是一个**事件溯源的会话**：一串追加式 `SessionEvent` 日志。它是普通 class（**不是 Service**）——通过 `ctx.sessions.create()` 建 live 实例，或 `Session.create()` 建脱节实例。

```ts
// packages/core/session/src/index.ts:425
export class Session {
  private log: SessionEvent[] = []
  private readonly surfaceManager = new SurfaceManager(this.log)
  get surface(): SessionSurface { return this.surfaceManager }
  readonly header: SessionHeader          // 脱节、深冻结的创建元数据
  get id(): SessionId { return this.header.id }
  readonly firstLiveSeq: number           // 本进程追加的第一个 seq
  ...
}
```

关键不变量：
- **`seq = log.length` 连续性契约**——整个系统依赖。seed 必须从 0 连续。
- **事件与嵌套 data 在接受时深冻结**——普通 JS 无法改写持久历史。
- **`events` 是缓存快照**——`Object.freeze([...this.log])`，复用到下次 append；之前返回的数组不会再增长。
- **header 不进事件日志**——它是存储关切，不是可 replay 的对话状态。

## 三、SessionEvent 类型

事件类型由 `SessionEventMap` 定义（merge-extensible，插件可扩展）。核心事件类型：

| 事件 | surface? | 说明 |
|---|---|---|
| `turn/start`、`turn/end` | 否 | turn 边界；`turn/end` 带 `reason`（completed/blocked/max-tokens/aborted/error） |
| `step/start`、`step/end` | 否 | step 边界 |
| `user/message` | 是（append） | 进入 step 的用户消息 |
| `request/header` | 否 | 请求头快照（provider/model/system/tools/config + adapterDefaults）；reason: initial/resume/change |
| `request/context` | 否 | 路由元数据（provider/model/contextWindow） |
| `assistant/chunk` | 否 | 流式 chunk（保 replay/UI 保真，**不直接进派生历史**） |
| `assistant/message` | 是（append） | 完整助手消息；带 usage 与 `sourceEventSeqs`（指向 chunk 事件，含显式空列表） |
| `tool/call` | 否 | 工具调用记录（执行前 log） |
| `tool/result` | 是（append） | 单一模型可见的工具结果 |
| `session/end-seed` | 否 | 标记 seed 结束（replay/fork/resume 的构造事实） |
| `todo/write`、`fs/observed`、`hook/invoked`、`hook/result`、`tool/code-dispatch` | 视情况 | tool 拥有的 session 事件 |

> **Surface 事件**（message-producing）必须声明 `surfaceOp`（如何加入有序 surface）和 `sourceEventSeqs`（派生自哪些更早事件）。非 surface 类型（`turn/start`、`assistant/chunk`）编译器拒绝带这些元数据。

## 四、Surface：派生历史的唯一来源

`SurfaceManager` 维护**消息产生事件的有序序列**。`deriveMessages()` 走它：

```ts
// packages/core/session/src/index.ts:726
deriveMessages(): Message[] {
  const surface = this.surface
  const nodes = surface.nodes
  const generation = surface.replaceGeneration
  if (generation !== this.derivedGeneration) {
    this.derived = []; this.derivedNodes = 0; this.derivedGeneration = generation
  }
  for (const seq of nodes.slice(this.derivedNodes)) {
    const msg = this.deriveEventMessage(this.log[seq]!)
    if (msg) this.derived.push(msg)   // 空 content 的 assistant/message 派生为 null，不进 transcript
  }
  this.derivedNodes = nodes.length
  return [...this.derived]
}
```

要点：
- **缓存**：每个 surface node 只投影一次，调用成本 O(new nodes)。
- **surface rewrite（compaction `replace`）**：`replaceGeneration` 变化 → 重建缓存（被遮蔽的 node 从派生中删除）。
- 返回的是**新鲜数组**（后续 append 不会增长调用者持有的数组），但 `Message` 对象是**共享且深冻结**的（复用已冻结的 durable event data，无需二次深拷贝）。

`surfaceOp` 的语义：`append`（追加）、`replace`（替换一组更早 node——compaction 用）。这是「模型可见 ⟺ logged」的落地：每个 message-producing append 记录其 surfaceOp，所以无 marker 的 raw 事件（chunk、turn 边界）正确缺席，compaction replace 正确删除被遮蔽 node。

## 五、append：热路径契约

```ts
// packages/core/session/src/index.ts:604
append<T extends SessionEventType>(
  type: T,
  data: SessionEventMap[T],
  ...opts: T extends SurfaceEventType ? [opts: SurfaceIntent] : []
): SessionEvent<T>
```

热路径**绝不阻塞 I/O**——持久化插件异步缓冲。一旦事件进 log，append 即提交：观察者失败按 listener 包含、记日志，不改变返回值、不阻止后续 listener。

校验链（单次递归 pass，读 + 校验 + 拷贝每个嵌套值一次，防止有状态 getter 给校验和存储不同值）：
1. `data` 必须 losslessly JSON-serializable（拒绝 BigInt/function/symbol/undefined/negative zero/非有限数/循环引用/稀疏数组/Map/Set/Date/class 实例）。
2. `surfaceMetadata` 同样 JSON 校验。
3. `assertSupportedRequestHeader`：拒绝遗留 `request/header-delta` 与 `reason: 'fallback'`。
4. `surfaceManager.validateNext(event)`：canonical surface 契约（marker shape/eligibility/唯一 source-event 引用/位置替换有效性/完全遮蔽覆盖）。
5. 不可重入：`appending` 标志防止一次 append 还在发布时又来一次。

返回的事件：`{ type, seq, time, data, ...surfaceMetadata }`，深冻结。

## 六、增量折叠（header / context）

Session 维护两个增量缓存，避免每次读全量 log：

- **`requestHeader()`**：日志里最后一个 `request/header` 事件折叠后的 `EpochHeader`（下一个请求将被比对的 header）。`headerFoldSeq` 记录已消费位置，每个 header 事件只 fold 一次。冻结——消费者原地 mutate 会抛（否则后续与 log 的比较全部失配）。
- **`requestContext()`**：最新 `request/context` 的 `RequestContext`（provider/model/contextWindow）。

## 七、SessionStore：内存 store + 持久化缝

`SessionStore extends Service`（`ctx.sessions`），**持久化不在这里实现**——持久化插件订阅 `session/event`、在 `session/flush` 时刷盘。

### 7.1 三段式创建（prepare / enter / announce）

为什么拆三步？为了让 agent factory 能把 session 生命周期折进**同一个 effect**，使 fiber 卸载时 session + agent 作为**单条有序链**而非竞速兄弟 effect 回退（否则会在 driver 的关闭事件提交前移除发布 hook，丢失事件）。

- `prepare(id, options)`：**不进 store** 地建 session——校验 id/cwd、构造 `Session`（带不可变 header）。返回未挂载的 session。
- `enter(session)`：装 module-private 的 append 发布 hook + 进 store。返回 **detach disposer**。**不发 `session/created`**——调用者在 effect 里 yield 这个 disposer 后再 `announce`，使抛异常的 `session/created` listener 回滚 attach 而非泄漏。
- `announce(session)`：发 `session/created` 恰好一次。标记在 emit 前（Cordis emit 可能给前几个 listener 后抛，rollback 仍需配对 disposal）。

`create()` 是便利方法：背靠背调 prepare → enter → announce。还重检 id 重复（prepare/enter 是公开跨包原语，调用者可能在两者间交错别的 create，过期 prepared session 不能覆盖 live 同 id 条目）。

### 7.2 事件发布

`session/event` 是 **post-commit、fire-and-forget** 的 append feed：listener 快照在 log push 前解析，回调在 push 后跑；观察者失败记日志包含，不让已提交 append 失败。scope-filtered：agent-scoped listener 只收经该 agent context 进入的 session 事件。

`session/flush` 是 **awaited parallel** 持久化检查点：每个 listener 都跑、调用者 await 全部、无 waterfall 否决。**唯一 flush 入口**是 `store.flush(session)`（store 拥有 carrier，调用者不得裸 `ctx.parallel('session/flush', …)`）。

### 7.3 作用域 carrier

`enter` 时 `scopeTarget(session, scopeOf(this.ctx))` 构建 carrier。scope-filtered dispatch 据此过滤：agent-scoped listener 只收经该 agent context 进入的 session。

## 八、Fork：从 live 源切片

```ts
// packages/core/session/src/index.ts:1081
fork(source, boundary?, childSessionId?): Session
```

- `boundary`：inclusive source event seq；省略 = 源当前最后一个事件。
- 校验：boundary 必须是非负安全整数、存在、与连续 seq 匹配。
- **不得结束在 open turn 内**——`findLast(turn/start | turn/end)`，若最后是 `turn/start` 抛 `OPEN_TURN`。
- seed = `events.slice(0, boundary + 1)`，子 session 带 `parentSession`、`seedLength` lineage 元数据。

错误码：`SESSION_NOT_FOUND` / `SESSION_NOT_LIVE` / `SESSION_ALREADY_EXISTS` / `INVALID_BOUNDARY` / `OPEN_TURN`。

## 九、Resume / Restore

- `Session.create(id, seed, header)`：snapshot 模式（`structuredClone` + 校验）。
- `Session.fromRestore(id, seed, header)`：restore 模式——**接管** fresh persistence 值（in-place 校验 + 冻结，调用者不得保留可变别名）。校验存储格式、事件信封、seq 连续性、surface 转换、header 字段。
- `firstLiveSeq` = 构造时 log 长度（本进程追加的起点）。seed 不发 `session/event`（构造 seed 不发布），所以重放日志作为发布替代的消费者（telemetry adoption）从这里开始。
- `session/end-seed` marker：seed 非空且最后一事件非该类型时追加。重标 skip（冷 session 首触即 resume，反复打开不能每次长 log）。

## 十、持久化后端

两个 backend 注册到 `ctx.sessionPersistence` 缝，持久化**同一 SessionEvent 词汇**，app 在组合时选 backend：

- `session-persistence-jsonl`：JSONL（可选 zstd 压缩帧；snapshot 回放读 raw JSONL）。
- `session-persistence-sqlite`：SQLite（单调 `SCHEMA_VERSION`）。

> 预发布立场：**backend 拒绝旧磁盘格式**。SQLite 用单调 `SCHEMA_VERSION`；`dsh-session` 保持 `SESSION_FORMAT_VERSION = 0`，无兼容承诺。所以别指望旧 session 文件跨版本可读。

## 十一、派生与投影层

session 日志之上还有一层「派生视图」，都从这条流派生：

- **`session-projection`**（`ctx.sessionProjections`）：domain 注册 state-driven fold unit；eager drive 维护 per-session watermark 状态。
- **`session-projection-cache`**（`ctx.sessionProjectionCache`）：per-session 节流 + turn/end/detach 强制点检查点；冷读阶梯 = cache 行 + 持久化 tail replay，**listing 永不加载全 log**。
- **`session-query`**（`ctx.sessionQuery`）：精确读、过滤、trace；`session-query-sqlite` 加全文协调、排序、snippet、cursor 生成。
- **`session-title`**（`ctx.sessionTitle`）：log-backed 标题，确定性 fallback + latest-title fold + 唯一可选异步 provider。
- **`token-meter`**（`ctx.tokenMeter`）：隔离的 per-session replay fold；压力消费者共享不可变 revisioned 测量。

## 十二、修复（repair）

`repair.ts` 导出 `interruptedTurnClosers`、`TOOL_NOT_STARTED`、`TOOL_OUTCOME_UNKNOWN`——处理中断 turn 的关闭器与工具结果未知态。这是「优雅处理崩溃中断」的语义出口：一个被中断的 turn 仍要有配对的 `turn/end`，工具结果可能处于「未启动」或「结果未知」。

## 十三、记忆要点

1. **日志是唯一真相**：模型、UI、持久化、replay、telemetry 全从 `session/event` 流派生。
2. **append 是热路径**：校验 + 冻结 + 发布，绝不阻塞 I/O。
3. **surface 是派生历史的唯一来源**：`surfaceOp` marker 决定哪些事件进模型历史。
4. **三段式创建**（prepare/enter/announce）保证 session + agent 作为单条有序链回退。
5. **fork 不得结束在 open turn 内**；resume 接管 fresh persistence 值。
6. **持久化是插件**：JSONL / SQLite，无跨版本兼容承诺。
