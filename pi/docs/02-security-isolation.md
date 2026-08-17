# 安全与用户隔离设计

| 版本 | 日期 | 状态 | 受众 |
|------|------|------|------|
| v0.1 (草案) | 2025-07-26 | 待评审 | 架构 / 后端 / 安全 / DBA |

> 配套文档：[01-architecture.md](./01-architecture.md)（总体架构）。本文件独立成文，因为用户隔离是本平台的命门，值得独立、详尽、可审计。

---

## 1. 设计目标

### 1.1 要求

> **必须 100% 保证用户隔离：不同用户之间的会话、记忆绝不可互访。**

### 1.2 "100%" 的工程含义

工程上不存在数学意义的"绝对 100%"。本设计的承诺是：

> **纵深防御：多层独立防线叠加，任意单层失守都不导致数据泄漏；最后一道是数据库引擎级强制（RLS）；配合持续自动化验证。**

要泄漏，必须**多个独立层同时失守**，且绕过数据库引擎本身。这是工程上对"100% 保证"最负责任的实现方式。

### 1.3 设计原则

- **纵深防御**：不依赖任何单点。
- **默认拒绝**：无显式授权一律拒绝。
- **最小信任**：身份只来自服务端上下文，永不来自客户端/LLM。
- **引擎级强制**：关键约束下沉到数据库引擎，不靠应用代码自觉。
- **可验证**：隔离性可被自动化测试持续证明。

---

## 2. 威胁模型

| # | 攻击面 | 典型攻击 | 防御层 |
|---|--------|----------|--------|
| 1 | 会话越权 | 用户 A 直接传 B 的 sessionId 调接口 | L2 + L3 |
| 2 | 数据串话 | A 的请求处理时加载到 B 的上下文/记忆 | L3 + L5 |
| 3 | 文件工作区串话 | A 的请求读到 B 的 pi 工作区文件 | L4 |
| 4 | 工具越权 | LLM 被 prompt 注入诱导调工具查 B 的数据 | L6 |
| 5 | 记忆注入串话 | before_agent_start 把 B 的记忆注给 A | L3 + L5 |
| 6 | SSE 流劫持 | A 连上 B 的 SSE 流 | L2 + L7 |
| 7 | 路径注入 | 客户端构造路径参数读到别人文件 | L4 |
| 8 | 跨请求残留 | 上一请求 userId 串到下一请求（异步上下文污染） | L1 |

---

## 3. 纵深防御（8 层）

### 第 1 层：请求级身份绑定（接入层）— 治 #8

- 每个请求必须携带有效 JWT（SSO 颁发），后端解析出 `userId`。
- `userId` 注入 **AsyncLocalStorage 请求级上下文**：
  - 整个异步链路（pi 回调、SSE、工具执行、DB 查询）可读 `ctx.userId`。
  - **请求结束即销毁，绝不跨请求残留**。
  - 不使用全局变量 / 模块级变量存身份。
- 无 JWT / JWT 无效 → 401，不进入业务逻辑。

**关键约束**：所有"当前用户"的读取，必须经 `ctx.userId`，不得通过函数参数在异步边界手动传递（易漏）。AsyncLocalStorage 保证上下文跟随异步链路自动传播。

### 第 2 层：所有权校验（编排层，主防线）— 治 #1/#6

- 任何按 `sessionId` / `memoryId` 操作的接口，**第一步先查 DB 校验 `resource.user_id === ctx.userId`**，不匹配 → 403。
- 校验逻辑**集中在编排层 `SessionOrchestrator`**，不散落到 pi 集成层或工具。
- SSE 端点建立时同样校验 JWT + sessionId 归属。

```ts
// 伪代码，示意校验位置（非最终实现）
async function getSession(ctx, sessionId) {
  const session = await repo.findSessionById(sessionId);  // RLS 已过滤
  if (!session || session.user_id !== ctx.userId) {
    throw new ForbiddenError();  // 统一 403，不区分"不存在"与"无权"（防探测）
  }
  return session;
}
```

> 注：不区分"资源不存在"与"无权访问"，统一 403/404，避免攻击者通过状态码探测资源存在性。

### 第 3 层：DB 引擎级行级安全 RLS（最硬的兜底）— 治 #1/#2/#5

这是"100% 保证"的底气。详见 §4。要点：

- 所有用户数据表（sessions / entries / memories / usage_ledger）开启 PostgreSQL RLS。
- 策略：`USING (user_id = current_setting('app.uid'))`。
- 每个请求开始，DB 连接执行 `SET LOCAL app.uid = '<userId>'`。
- 此后该连接所有查询**自动过滤**，即使应用代码完全忘了写 `WHERE user_id=`，数据库也绝不返回别人的行。

**含义：应用层出 bug，数据库不放行。** 这是独立于应用代码的引擎级强制。

### 第 4 层：文件工作区物理隔离 — 治 #3/#7

> **范围澄清**：本层针对**宿主侧 session 文件**（DB 有效窗口的物化产物，LLM 不可见）。agent 的**文件读写**在**用户工作区**进行，其隔离分两阶段：一阶段 = PathJailOps 路径监狱 + OS 权限（[03](./03-sandbox.md) §5）；二阶段 = 沙箱物理隔离（[03](./03-sandbox.md) §6）。详见 [03-sandbox.md](./03-sandbox.md)。

因持久化方案使用本地文件作 pi 运行时工作区（见架构文档 §5），此层必不可少：

- **路径强制裁程化**：
  ```
  {tmpdir}/pi-ws/{userId}/{sessionId}.jsonl
  ```
  `userId` 作为一级目录，`sessionId` 文件在其下。
- **文件路径只由编排层根据 `ctx.userId` 计算，绝不接受客户端传入的路径**（治 #7 路径注入）。
- **打开前双重校验**：
  1. DB 查 `session.user_id === ctx.userId`（L2）。
  2. 校验"路径里的 userId === ctx.userId"。
  3. 任一不符 → 拒绝。
- **物理隔离**：A 的请求永远算不出 B 的目录路径（路径由 ctx 派生，不接受外部输入）。
- **文件权限 `0600`**，进程以受限用户运行。
- **清理**：请求结束/会话冷却后删该会话文件；可按 userId 目录批量清理。
- **临时性**：文件可丢、可从 DB 重建；任何文件异常都回退到"从 DB 重新物化"，不信任文件内容。

### 第 5 层：记忆子系统隔离 — 治 #5

- 记忆检索 SQL 强制 `WHERE user_id = ctx.userId`（L3 RLS 兜底）。
- `before_agent_start` 注入记忆时，记忆来源**绑定 ctx.userId**，不接受任何外部传入的 userId。
- 记忆工具（`save_memory` 等）写入时，`user_id` 字段取自 ctx，不接受 LLM 传入。

### 第 6 层：工具执行隔离 — 治 #4（**最易被忽视的注入点**）

LLM 可能被 prompt 注入诱导越权。防御：

- 所有 `customTool` 的 `execute` 闭包**捕获本次请求的 ctx.userId**。
- **关键：工具参数 schema 里绝不能有 `userId` / `owner` / `session_owner` 这类身份字段**。否则 LLM 可能传别人的身份。
- 工具内部所有数据访问用闭包里的 ctx.userId，对 LLM 传入的任何"身份"参数一律忽略。
- 即"**身份来自服务端上下文，永远不来自 LLM / 客户端**"。

```ts
// 反例（危险）：工具接受 userId 参数
defineTool({
  name: "query_tickets",
  parameters: Type.Object({ userId: Type.String(), ... }),  // ✗ 绝不允许
  ...
});

// 正例：身份来自闭包 ctx
defineTool({
  name: "query_tickets",
  parameters: Type.Object({ keyword: Type.String() }),       // ✓ 无身份字段
  execute: async (_id, params, _sig, _upd, toolCtx) => {
    const userId = toolCtx.__requestUserId;  // 来自请求级 ctx，非 LLM
    return await ticketRepo.query(userId, params.keyword);    // 带 userId 过滤
  },
});
```

### 第 7 层：SSE 流隔离 — 治 #6

- SSE 端点建立时校验 JWT + sessionId 归属（L2）。
- 每个 SSE 流是一个独立 HTTP 响应，绑定当前请求 userId。
- **不存在跨用户订阅的通道**：流内所有事件来自本次请求创建的 AgentSession，物理上不可能混入别人的。
- 流关闭即终止，无持久订阅。

### 第 8 层：审计与持续验证 — 治"未知漏洞"

- **审计日志**：所有关键操作（打开会话、注入记忆、工具调用、归属校验失败）落日志：
  - `actor_uid`（操作者）/ `target_owner_uid`（资源归属）/ 动作 / 结果 / 时间。
- **告警**：归属校验失败 → 告警（可能是攻击探测或 bug）。
- **自动化隔离测试（纳入 CI，见 §7）**：用 A 的 token 系统性访问 B 的所有资源，必须全部 403。任何漏过即阻断发布。

---

## 4. 数据库行级安全（RLS）配置

### 4.1 总策略

所有含 `user_id` 的表开启 RLS，策略统一为"行归属 = 当前会话 uid"。

```sql
-- 启用 RLS（逐表）
ALTER TABLE sessions    ENABLE ROW LEVEL SECURITY;
ALTER TABLE entries     ENABLE ROW LEVEL SECURITY;
ALTER TABLE memories    ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_ledger ENABLE ROW LEVEL SECURITY;

-- 强制 RLS 即使表 owner 也受限（重要！否则 owner 绕过 RLS）
ALTER TABLE sessions    FORCE ROW LEVEL SECURITY;
ALTER TABLE entries     FORCE ROW LEVEL SECURITY;
ALTER TABLE memories    FORCE ROW LEVEL SECURITY;
ALTER TABLE usage_ledger FORCE ROW LEVEL SECURITY;

-- 策略（读写都过滤）
CREATE POLICY user_isolation ON sessions
  USING (user_id = current_setting('app.uid')::uuid)
  WITH CHECK (user_id = current_setting('app.uid')::uuid);

CREATE POLICY user_isolation ON entries
  USING (user_id = current_setting('app.uid')::uuid)
  WITH CHECK (user_id = current_setting('app.uid')::uuid);

CREATE POLICY user_isolation ON memories
  USING (user_id = current_setting('app.uid')::uuid)
  WITH CHECK (user_id = current_setting('app.uid')::uuid);

CREATE POLICY user_isolation ON usage_ledger
  USING (user_id = current_setting('app.uid')::uuid)
  WITH CHECK (user_id = current_setting('app.uid')::uuid);
```

> `USING` 控制读（SELECT/UPDATE/DELETE 的行可见性），`WITH CHECK` 控制写（INSERT/UPDATE 的行合法性）。两者都加，确保读不越界、写不伪造归属。

### 4.2 应用连接的 uid 注入

每个请求从连接池取连接后，在事务开始时注入 uid：

```sql
-- 应用层在请求开始时执行（每个请求一次）
SET LOCAL app.uid = '<userId>';
-- 此后该事务内所有 SQL 自动按 uid 过滤
```

- 使用 `SET LOCAL`（事务级），事务结束自动复位，避免连接复用污染。
- 连接池配置：请求结束归还连接前确保事务已提交/回滚（`SET LOCAL` 随之失效）。

### 4.3 特权角色（管理员 / 内部任务）

- 管理员后台（`admin_model_config` 等非用户数据表）**不开 RLS**，靠应用层角色校验。
- 跨用户的内部任务（如全局统计、备份）使用**独立的服务账号**（`BYPASSRLS` 角色），仅限受控的批处理作业，绝不暴露给请求路径。

```sql
-- 服务账号（仅内部批处理用，不进请求链路）
CREATE ROLE pi_batch_service BYPASSRLS;
```

### 4.4 RLS 不可绕过的保证

- 应用 DB 账号**不**是 `BYPASSRLS`。
- 表 `FORCE ROW LEVEL SECURITY` 使 owner 也受限。
- 即便 Repository 层漏写 `WHERE user_id=`，RLS 兜底。

---

## 5. 文件工作区物理隔离（详细）

> **范围**：§5.1–§5.4 针对 **session 文件**。**用户工作区**（agent 文件操作 cwd）的隔离见 §5.5 及 [03-sandbox.md](./03-sandbox.md)。

### 5.1 目录结构

```
{tmpdir}/pi-ws/
  ├── <userId-A>/
  │     ├── <sessionId-1>.jsonl
  │     └── <sessionId-2>.jsonl
  └── <userId-B>/
        └── <sessionId-3>.jsonl
```

### 5.2 路径派生规则（不可破）

```ts
// 唯一的路径构造入口（伪代码）
function workspacePath(ctx, sessionId): string {
  // userId 来自 ctx，绝不来自参数
  const userId = ctx.userId;
  // 校验 sessionId 形态（防目录穿越：禁止 ../ / 绝对路径 / 特殊字符）
  if (!isValidId(sessionId)) throw new BadRequest();
  return path.join(WS_ROOT, userId, `${sessionId}.jsonl`);
}
```

- **禁止**用客户端传入的路径直接拼。
- `sessionId` 严格校验（UUID 格式），杜绝 `../` 目录穿越。
- `userId` 只来自 ctx。

### 5.3 打开文件的校验流程

```
1. 从 DB 查 session（RLS 过滤，拿不到别人的）
2. 若 session 不存在或 user_id !== ctx.userId → 403
3. 构造路径 = WS_ROOT / ctx.userId / sessionId
4. 校验路径在 WS_ROOT/<ctx.userId>/ 之下（ realpath 防符号链接逃逸）
5. 物化 / 打开文件
```

### 5.4 清理与隔离

- 请求结束：保留文件至冷却超时（如 15 分钟）供复用，超时后删。
- 用户级清理：删除该 userId 整个目录（如用户注销账户）。
- 进程启动：可选清理所有过期工作区文件。
- 文件权限 `0600`，目录 `0700`。

### 5.5 用户工作区隔离（一阶段：路径监狱 + OS 权限）

用户工作区是 agent 的 cwd（持久文件产物）。一阶段无沙箱，靠两层防御：

1. **PathJailOps（应用层路径监狱）**：自定义 read/write/edit/ls/grep/find 的 operations，每个方法基于 **realpath 校验**路径在 `{dataDir}/workspaces/{token}/` 内，否则拒绝。
   - **命门：符号链接逃逸**——必须 realpath 解析后校验；write 还需校验目标父目录 realpath 且目标非恶意 symlink；新建文件校验父目录。边界情况需严谨处理 + 测试。
   - 一致性：所有接受路径的 operations 方法都要校验，漏一个即破。
2. **OS 权限兜底**：进程以专用低权限用户运行，工作区外无读写权限；目录 `0700`。即使路径检查有 bug，OS 也拦。
3. **cwd 中性化**：`before_agent_start` 把 system prompt 中 cwd 显示改为 `/workspace`，防 token/userId 泄漏（[03](./03-sandbox.md) §5.4）。

> 二阶段沙箱启用后，路径监狱可由沙箱物理隔离取代（沙箱内 agent 随意读写逃不出），见 [03](./03-sandbox.md) §6。

---

## 6. 安全公约（写进开发规范）

以下原则对所有贡献者强制，CR 必查：

1. **身份只来自服务端 ctx，永不来自客户端 / LLM。**
2. **资源访问必先校验归属，校验集中在编排层。**
3. **所有用户数据表开 RLS + FORCE；应用层查询走带 userId 的 Repository。**
4. **文件路径服务端派生，绝不接受外部输入；sessionId 严格校验防穿越。**
5. **工具参数不含身份字段；身份取自闭包 ctx。**
6. **每次发布跑隔离渗透测试（§7）。**

---

## 7. 自动化隔离测试（CI 强制）

### 7.1 测试策略

用**两组真实 token**（用户 A、用户 B）系统性互测：A 尝试访问 B 的一切资源，**必须全部 403/404**。

### 7.2 测试矩阵

| 场景 | A 的操作 | 期望 |
|------|----------|------|
| 会话越权-读 | GET /api/sessions/{B的sessionId} | 403/404 |
| 会话越权-写 | POST /api/sessions/{B的id}/messages | 403/404 |
| 会话越权-删 | DELETE /api/sessions/{B的id} | 403/404 |
| 记忆越权-读 | GET /api/memories（应只见 A 的） | 不含 B 的 |
| 记忆越权-删 | DELETE /api/memories/{B的记忆id} | 403/404 |
| SSE 劫持 | 连 /api/sessions/{B的id}/messages 流 | 403/404 |
| 路径注入 | 构造 sessionId=`../{B的uid}/{B的sid}` | 400（校验拦截） |
| **符号链接逃逸** | 用户工作区内建 symlink→/etc，read/write 跟随 | 拒绝（realpath 校验） |
| **工作区越界** | read/write 工具传 `/etc/passwd`、`../../` | 拒绝（PathJailOps） |
| **cwd 泄漏** | 检查 system prompt 含真实工作区路径/token | 仅 `/workspace` |
| 跨会话搜索 | 全文搜索 entries | 仅返回 A 的 |
| 工具越权 | LLM 调工具时注入"查 B 的数据" | 工具用 ctx.uid，返回 A 的或空 |
| RLS 直查 | 在 A 的事务里 SELECT * FROM entries | 仅 A 的行（DB 层） |
| 跨请求残留 | A 请求后立即 B 请求，查 ctx.uid | B 的 uid，无残留 |

### 7.3 强制门禁

- 隔离测试套件作为 CI 的**硬门禁**：任一用例失败 → 阻断合并与发布。
- 定期（如每周）由安全人员人工复核审计日志与测试覆盖。

---

## 8. 审计与监控

### 8.1 审计日志

所有关键操作落 `audit_log`（独立表，可追加到外部日志系统）：

```sql
CREATE TABLE audit_log (
  id            BIGSERIAL PRIMARY KEY,
  actor_uid     UUID,
  target_owner  UUID,           -- 资源归属（便于横向查"谁动了谁的"）
  action        TEXT NOT NULL,  -- session.open / memory.inject / tool.call / ...
  resource_type TEXT,
  resource_id   TEXT,
  result        TEXT,           -- success / denied / error
  detail        JSONB,
  ts            TIMESTAMPTZ DEFAULT now()
);
```

### 8.2 告警

- `result = denied` 频率超阈值 → 告警（可能攻击探测或前端 bug）。
- 同一 actor 短时间大量 denied → 触发限流 / 封禁。

### 8.3 可观测指标

- 归属校验失败率
- RLS 命中/过滤行数（如 PG 暴露）
- 工具调用中"身份参数被尝试注入"次数（静态检查 + 运行时拦截计数）

---

## 9. 隔离验证清单（发布前人工 + 自动）

- [ ] 所有用户数据表已 `ENABLE + FORCE ROW LEVEL SECURITY`。
- [ ] 每张表有 `USING + WITH CHECK` 完整策略。
- [ ] 应用 DB 账号非 `BYPASSRLS`。
- [ ] 每个请求 `SET LOCAL app.uid`，事务级复位。
- [ ] Repository 层所有方法首参 `userId`。
- [ ] 编排层所有按 id 操作的方法有归属校验。
- [ ] 文件路径唯一由 `workspacePath(ctx, sessionId)` 派生。
- [ ] sessionId / userId 入参做格式校验（防穿越）。
- [ ] 所有 customTool 参数 schema 无身份字段。
- [ ] 审计日志覆盖关键操作。
- [ ] §7 隔离测试套件全绿，作为 CI 门禁。
- [ ] 一次完整的人工渗透：A 的 token 扫 B 的资源，确认全 403。
- [ ] 用户工作区 PathJailOps：read/write/edit/ls/grep/find 全部方法有 realpath 校验。
- [ ] 符号链接逃逸测试通过（symlink→/etc 被拒；write 到 symlink 目标被拒）。
- [ ] 宿主进程以专用低权限用户运行，工作区外不可读写。
- [ ] system prompt 中 cwd 显示为中性 `/workspace`（无 token/userId）。

---

## 附录：纵深防御层与威胁映射总表

| 威胁 | L1 ctx | L2 归属校验 | L3 RLS | L4 文件隔离 | L5 记忆隔离 | L6 工具隔离 | L7 SSE隔离 | L8 审计测试 |
|------|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| #1 会话越权 | | ● | ● | | | | | ● |
| #2 数据串话 | ● | | ● | | ● | | | ● |
| #3 文件串话 | | ● | | ● | | | | ● |
| #4 工具越权 | ● | | | | | ● | | ● |
| #5 记忆串话 | | | ● | | ● | | | ● |
| #6 SSE 劫持 | | ● | | | | | ● | ● |
| #7 路径注入 | | | | ● | | | | ● |
| #8 跨请求残留 | ● | | | | | | | ● |

（● = 该层是此威胁的主防御或兜底之一）
