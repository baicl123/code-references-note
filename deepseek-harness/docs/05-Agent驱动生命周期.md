# 05 · Agent 驱动：Turn 与 Step 生命周期

> 本文对应源码：`packages/core/agent-loop/src/agent.ts`（驱动机器 `ReactLoopAgent`）、`index.ts`（工厂 `AgentLoop`）、`tool-calls.ts`、`runtime-context.ts`；`packages/core/agent/src/runtime-types.ts`（事件映射）、`inbox.ts`。这是 dsh 的「心脏」。

## 一、三层结构

```
AgentLoop (工厂, ctx.agentLoop, Service + AgentFactory)
  └── ReactLoopAgent (驱动, implements Agent)  ×N 个 live agent
        ├── Inbox       (消息队列: next-turn / next-step)
        ├── Scope       (agent 作用域注册边界)
        ├── ctx         (scope.ctx.extend({ agent: this }))
        └── dispatch    (agentEvents 融合分发器)
```

- **`AgentLoop`**（`index.ts:296`）：创建 scoped `ReactLoopAgent`、经 agent/session registry 发布、拥有有序 teardown。`static inject = ['agents','sessions','llm','tools','systemPrompt']`。
- **`ReactLoopAgent`**（`agent.ts:64`）：驱动一个 session 跨 turn 与 step 边界。**每个请求都从 session 日志派生**。

## 二、Agent 接口（live handle）

```ts
// packages/core/agent/src/runtime-types.ts:64
export interface Agent {
  readonly id: SessionId            // 与 session 共享的唯一身份
  readonly options: AgentOptions    // provider route + model + maxTokens
  readonly session: Session         // live session，日志是真相
  readonly inbox: Inbox             // 待办工作投影
  readonly status: AgentStatus      // 'idle' | 'running'
  readonly ctx: Context             // agent-scoped context
  cancel(cause, options?): void
  whenIdle(): Promise<void>
  runMaintenance<T>(task): Promise<T>
  send(message, target, wakeup): void
  followup(message): void     // → send(msg, 'next-turn', true)
  steer(message): void        // → send(msg, 'next-step', true)
  inject(message): void       // → send(msg, 'next-step', false)
}
```

三种输入路由（关键区分）：

| 方法 | target | wakeup | 语义 |
|---|---|---|---|
| `followup` | `next-turn` | 是 | 普通追问，开自己的 turn |
| `steer` | `next-step` | 是 | 给最近 step 的 steering，idle 则开 turn |
| `inject` | `next-step` | 否 | 模型可见上下文，不唤醒 driver |

> **防御性认知**：`agent.followup()` 没有每消息完成或结果。多个排队 followup、steering、injected work 可能共享一个 `running` 区间；cancel/dispose 可能丢弃未启动项。**不要把 `agent/status` 或 `whenIdle()` 当成某条 followup 的结果**——真正拥有一次 run 的调用者必须显式定义自己的区间（如：从该消息的持久 inbox 收据到下一个 whole-agent `idle`）。

## 三、Phase 状态机

```ts
// packages/core/agent-loop/src/agent.ts:38
type Phase =
  | { kind: 'idle'; lastTurn: number }
  | { kind: 'maintenance'; abort: AbortController; lastTurn: number; wakeRequested: boolean }
  | { kind: 'running'; abort: AbortController; turn: number; step: number; wakeRequested: boolean }
```

- `idle` ⇄ `running`：waking 输入同步进入 `running`（预留 cancellation 后）；`idle` = 无 driver 调度或活跃。
- `maintenance`：从 true idle 跑一个非 turn 任务（如 compaction）。status 仍 `idle`，waking 输入留 inbox 直到任务结算。
- `wakeRequested`：maintenance 或被 abort 的 driver 无法交付 wake 时**锁存**，在收敛到 idle 时 replay。
- `disposed` 不是第三个可观察 status——dispose 把 agent 从 registry 移除。

`setPhase()` 只在 status 实际变化时发 `agent/status`。

## 四、驱动主循环

```ts
// packages/core/agent-loop/src/agent.ts:210
private async kick(): Promise<void> {
  try {
    while (await this.turn()) {}    // turn 返回 true = 还有 pending，继续
  } catch { /* 报告失败与取消在 driver 边界包含 */ }
  finally { if (running) → idle; if (wakeRequested && pending) wakeDriver() }
}
```

`wakeDriver()`（`agent.ts:172`）：idle 时建新 AbortController、setPhase running、`loopCtx.agents.withInitiator(this, () => this.kick())`。非 idle 时锁存 wake（maintenance/aborted），live driver 自己认领排队工作。

## 五、Turn 循环（核心）

```ts
// packages/core/agent-loop/src/agent.ts:246
private async turn(): Promise<boolean> {
  // 1. 开 turn 边界
  this.session.append('turn/start', { turn })
  let turnEnds: TurnEndReason | null = null
  let target: InboxTarget = 'next-turn'
  while (true) {
    // 2. preStep: 认领 inbox + 装配 prompt + agent/pre-step waterfall
    const decision = await this.preStep(target, { turn, step })
    if (decision.kind === 'reject') { turnEnds = { kind: 'blocked' }; return false }
    if (turnEnds && decision.messages.length === 0) break
    // 首个 step 被改写为空 → 仍拥有 turn 边界，但不花模型调用
    if (phase.step === 0 && decision.messages.length === 0) {
      turnEnds = { kind: 'completed' }; return false
    }
    // 3. step/start + 把进入的消息作为 user/message 追加
    this.session.append('step/start', { turn, step })
    try {
      for (const message of decision.messages)
        this.session.append('user/message', message, { surfaceOp: 'append' })
      // 4. step(): 模型请求 + 流 + 工具
      const stepEnd = await this.step(decision.assembly)
      if (turnEnds === null || turnEnds.kind !== 'max-tokens') turnEnds = stepEnd
    } finally { this.session.append('step/end', { turn, step }) }
    // 5. 自然停止 & next-step inbox 空 → agent/turn-stopping (serial)
    if (turnEnds && this.inbox.nextStep.length === 0) {
      await this.dispatch.serial('agent/turn-stopping', { turn, signal })
    }
    if (turnEnds && this.inbox.nextStep.length === 0) break
    target = 'next-step'
  }
  // 6. turn/end（finally）
  this.session.append('turn/end', { turn, reason: turnEnds! })
  // 7. 还有 pending → 开新 turn
  if (!this.inbox.hasPending) return false
  phase.abort = new AbortController(); phase.wakeRequested = false; phase.step = 0
  return true
}
```

`TurnEndReason` kind：`completed` / `blocked` / `max-tokens` / `aborted` / `error`。

**关键设计**：
- **max-tokens 是 sticky 的**：一旦某 step 触顶，后续正常完成的 step 不能降级 turn 结果。
- **`agent/turn-stopping` 是 serial 且无 `next()`**——它是终局检查点：listener 反对就 `agent.steer(...)`，机器重读 inbox，有新 steering 跑另一个 step，无则关闭 turn。**数据决定，listener 顺序不改变结果**。
- **首 claim 被拒/改写空仍关闭持久 turn**——日志记录这次尝试，但花掉 0 个 step。

## 六、preStep：认领 + 装配 + 拦截

```ts
// packages/core/agent-loop/src/agent.ts:225
private async preStep(target, position): Promise<PreparedStep> {
  const signal = this.phase.abort.signal
  const claimed = this.inbox.claim(target, position.turn)
  const assembly = await this.loopCtx.systemPrompt.assemble(assembleContextFor(this, signal))
  signal.throwIfAborted()
  const sections = renderContextSections(assembly)
  const context = this.runtimeContext.project(joinContextSections(sections), sections)
  const decision = await this.dispatch.waterfall(
    'agent/pre-step', { messages: claimed, ...position, signal },
    () => ({ kind: 'enter', messages: context === undefined ? claimed : [...claimed, context] }),
  )
  return decision.kind === 'reject' ? decision : { ...decision, assembly }
}
```

`agent/pre-step`（waterfall）的权威性：listener 可改写 claimed messages 或直接拒绝。返回的 decision 是权威的——wrapping `next()` 的 listener 保留下游 messages，除非有意替换。steering 和 injected context 在后续 claim 操作取走 next-step 批次后，经同一 waterfall。

`agent/pre-step` 的 listener 阵容（来自 event-producer-consumer 矩阵）：`agent-instructions`、`compaction-basic`、`goal-round-driver`、`hooks-claude-code`、`hooks-codex`、`plan-mode`、`repeat-tool-reminder`、`session-checkpoint-policy`、`subagent-in-process-driver`、`time-context`、`tmux-context`、`tool-cordis`、`tool-skill`。

## 七、step：模型请求 + 流 + 工具

```ts
// packages/core/agent-loop/src/agent.ts:332
private async step(assembly): Promise<StepEndReason | null> {
  const system = renderPrompt(assembly)
  while (true) {
    // 1. buildRequest: agent/request waterfall + llm.prepareCall + 记 request/header, request/context
    const { request, preparedCall } = await this.buildRequest(...)
    // 2. 流式
    const stream = preparedCall?.stream(request) ?? this.loopCtx.llm.stream(request)
    for await (const chunk of stream) {
      chunkSeqs.push(this.session.append('assistant/chunk', { turn, step, chunk }).seq)
      assembler.push(chunk)
    }
    const finish = assembler.finish
    // 3. 错误恢复
    if (finish.kind === 'error' || finish.kind === 'aborted') {
      const action = await this.dispatch.waterfall('agent/request-error', {...}, () => undefined)
      if (action?.kind !== 'retry') throw new LlmError(...)
      continue   // 重试
    }
    // 4. assistant/message（带 usage + sourceEventSeqs 指向 chunk）
    this.session.append('assistant/message', {...}, { surfaceOp: 'append', sourceEventSeqs: chunkSeqs })
    if (finish.kind === 'max-tokens') return { kind: 'max-tokens' }
    // 5. 工具调用
    const toolCalls = message.content.filter(b => b.type === 'tool-call')
    if (toolCalls.length === 0) return { kind: 'completed' }
    const { concluded } = await executeToolCalls(this.loopCtx, turn, step, toolCalls, signal,
      context => this.inbox.splice('next-step', ..., [context]))
    return concluded ? { kind: 'completed' } : null
  }
}
```

### buildRequest 的请求头管理（`agent.ts:407`）

- 从 `session.requestHeader()` 读持久 header；首次用 agent options 的 route + 恢复的 `reasoningEffort`；后续步重解析 marked defaults。
- `agent/request` waterfall 让 listener 替换 frozen call config（模型可见内容必须走 logged 通道，此 waterfall 不能改 messages）。
- `llm.prepareCall(config, signal)` 解析 exact-model defaults → `preparedCall.config` + `adapterDefaults`。
- `canonicalHeader()` 规范化；首次记 `request/header { reason: 'initial' | 'resume' }`，变化时记 `reason: 'change'`。
- `request/context` 在 provider/model/contextWindow 变化时记。
- 最终 `markAgentLoopRequest(deepFreeze({...header.config, messages, system, tools, sessionId, signal}))`。

### 错误恢复

`agent/request-error`（waterfall）的 listener：`compaction-basic`（canonical context overflow）、`llm-retry`。listener 返回 `{ kind: 'retry' }` 不调 `next()` 即拥有恢复；调 `next()` 委托；默认 `undefined` = 终局。

`compaction-basic` 用 `agent/pre-step` 处理 pressure（请求派生前），用 `agent/request-error` 仅处理 canonical context overflow。触发后，可选 tool-result 裁剪先于 summary 选择跑。恢复在失败 step 与失败 turn 关闭之间工作，仅当裁剪或摘要推进了 surface 替换代际时才开新重试 turn——否则原请求错误保持权威。

## 八、Inbox：消息队列

`Inbox`（`packages/core/agent/src/inbox.ts`）是 agent 拥有的待办工作投影，两个边界：
- `next-turn`：开新 turn 的消息。
- `next-step`：当前 turn 下一 step 的消息（steering / injected context / additionalContexts）。

`send()`（`agent.ts:113`）的关键逻辑：
- 捕获 `wakingAfterAbort`（在 splice 前，防 reentrant cancel 重分类）。
- 被 abort 的活动无法交付 wake → 锁存到 `wakeRequested`。
- `disposed` cancel 让 waking 输入 parked（不锁存）。

## 九、Cancellation：三源融合

`AgentLoop.prepare()`（`index.ts:459`）构建 `PreparedAgent`，deactivation 融合**三个所有者**（各有自己的 reason）：

1. **caller 的取消 signal**（`callerSignal`）
2. **owner fiber 的卸载**
3. **factory teardown**（`ownership.signal`）

```ts
const abort = new AbortController()
callerSignal?.addEventListener('abort', onCallerAbort, { once: true })
this.ownership.signal.addEventListener('abort', onFactoryTeardown, { once: true })
```

注册在**任何资源存在之前**，覆盖可变 slot，所以 scope 还在 mint 时到来的卸载也能找到工作的 disposer 而非泄漏。

`resume` 用 `AbortSignal.any([options.signal, ownerAbort.signal, this.ownership.signal])` 融合，并 `raceAbortCall` 让永不结算的 backend 不能 pin 身份——`releaseAbandoned` 在取消后释放迟到值。

## 十、Disposal：必须达到静止

`dispose()`（`index.ts:497`）是**memoized 反向 teardown**，使每个竞速的所有者 await 同一个 quiescence：

```
abort(生命周期 disposed) → 移除 listener
→ machine.cancel({ kind: 'disposed' }) → await machine.whenIdle()
→ await machine.scope.dispose()
→ detachAgent() / detachSession() → untrack() → (非 owner 触发) await unfollowOwner()
```

> **防御规则**：Dispose 必须达到 quiescence，而非仅请求它。只发 kill/abort 但在工作停止前返回会留下孤儿。cleanup 必须 async 并 await 子进程退出（kill → await done），且**在 kill 前关闭 listener/notification registry**，使迟到的完成保持沉默。

## 十一、FactoryOwnership：工厂级所有权

`FactoryOwnership`（`index.ts:40`）追踪：
- `accepting`：是否仍接受新 agent。
- `teardown` AbortController：factory teardown 开始时 abort（reason: `agent loop is not active`）。
- `liveAgents`：每个 live agent 的共享 teardown disposer。
- `startupTasks`：agent 存在前就开始的 config startup work。
- `trackWrapper`：加入一个公开 create/resume 续延；factory dispose await 其结算。

`isActive()` = `accepting && !INACTIVE_STATES.has(fiber.state)`（`UNLOADING`/`DISPOSED`/`FAILED` 不可拥有或服务新生命周期）。

## 十二、配置驱动 vs 调用者驱动

`AgentLoop` 支持两种创建路径：

**配置驱动**（constructor 里 `for (const agent of this.config.agents)`）：
- `sessionId` 给定 + persistence 在 → `restoreOrCreateConfigured`（先尝试 resume，仅当 artifact 真不存在才 fallback 创建；corruption/backend 失败保持 loud）。
- `resumeSessionId` 给定 → `ctx.inject(['sessionPersistence'], ...)` + `resumeWith`。
- 失败经 `reportConfiguredStartupFailure` 报给 identity-bound 消费者（`agent-loop/config-start-failed` 事件）。
- `waitForDrainingConfiguredIdentity`：同 id 生命周期正在 draining 时等其 registry teardown 完成。

**调用者驱动**（公开 API）：
- `create(id, options, meta)`：便利同步创建。
- `createAgent(ownerCtx, options)`：async，支持 `setup`（在 publish 前 compose agent 的 scoped world）、`signal`、`seed`、`meta`。
- `resume(ownerCtx, options)`：从 persistence 加载。

`setup` 是 **setup window**：scope 和 agent 对象存在后、agent/session 发布前、`agent/session-start` 触发前、首 prompt 装配前。**Setup 只注册，从不驱动 agent。**

## 十三、Agent 事件总览

来自 `runtime-types.ts` 的 `Events` 声明合并（全部 scope-filtered，`@mode` 标注）：

| 事件 | 模式 | 触发者 | 用途 |
|---|---|---|---|
| `agent/created` | emit | agent | 完全配置的 agent + live session 发布（同步抛 veto） |
| `agent/disposed` | emit | agent-loop | agent 离开 registry（driver 静止 + scope 回退后、session detach 前） |
| `agent/status` | emit | agent-loop | idle ⇄ running |
| `agent/inbox/inserted` | emit | agent-loop | 一条消息进入 live inbox |
| `agent/inbox/claimed` | emit | agent-loop | 一条消息在 open turn 内被认领（被拒则到此为止，不进 user/message） |
| `agent/inbox/discarded` | emit | agent-loop | 一条消息被丢弃 |
| `agent/session-start` | emit | agent-loop | session 生命周期开始，首次 turn 前（用 `agent.inject()` seed 上下文；是通知非 veto） |
| `agent/pre-step` | waterfall | agent-loop | 拒绝/改写进入 step 的 messages |
| `agent/request` | waterfall | agent-loop | 替换 frozen call config |
| `agent/request-error` | waterfall | agent-loop | 处理失败请求（retry 或保留） |
| `agent/turn-stopping` | serial | agent-loop | turn 即将关闭（无 next()，终局检查点） |
| `agent/error` | emit | agent-loop | step/turn 出错（即使无 in-turn 位置也报告） |

## 十四、SDK 消费建议

> SDK 用户需要可 replay 的 transcript 数据应消费 `session/event`；`agent/*` 是 live 协调 API（队列/状态/prompt 拦截/请求构造/steering/continuation/错误）。

即：**持久化与重放看 session 事件，实时控制看 agent 事件**。这是两条流的分工。
