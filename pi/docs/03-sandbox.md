# 沙箱与执行隔离设计

| 版本 | 日期 | 状态 | 受众 |
|------|------|------|------|
| v0.2 (草案) | 2025-07-27 | 一阶段方案已定 / 二阶段选型待实测 | 架构 / 后端 / 安全 / 运维 |

> 配套文档：[01-architecture.md](./01-architecture.md)、[02-security-isolation.md](./02-security-isolation.md)。
> 本文聚焦：**通用 agent 操作文件 / 执行代码时的执行环境隔离**。采用**两阶段策略**——先尽快交付能力受限但安全的版本，再加沙箱放开代码执行。

---

## 1. 两阶段策略（总纲）

| | 一阶段（尽快交付） | 二阶段（能力补全） |
|---|---|---|
| **bash / 代码执行** | ❌ 禁用 | ✅ 启用（在沙箱内） |
| **文件工具** | ✅ read/write/edit/ls/grep/find | ✅ 同左 + bash |
| **执行隔离** | **PathJailOps 路径监狱 + OS 权限**（软隔离 + 兜底） | **沙箱**（VM/容器硬隔离） |
| **目标** | 覆盖文档处理/问答/知识检索等大多数办公场景 | 放开写代码/跑脚本 |
| **对 pi 改动** | 零（自定义 operations） | 零（换 operations 后端） |

**分阶段理由**：企业内部员工**很少有写代码的场景**，先交付禁 bash 的安全版本即可让全员用上通用 agent；沙箱复杂度高，作为第二阶段补全。两阶段通过 `operations` 抽象平滑衔接（见 §7）。

---

## 2. 硬原则

1. **零侵入 pi**：通过 `operations` 公开扩展点集成，不改 pi 源码。
2. **不改 Gondolin**（二阶段）：用 `@earendil-works/gondolin` 公开 API；能力不足时外层补充，不 fork。
3. **一阶段命门：路径检查的正确性**——尤其符号链接逃逸，必须 `realpath` 校验 + 测试。详见 §5.2。

---

## 3. 集成机制：operations 扩展点（一/二阶段共同基础）

pi 的文件/命令工具**全部接受可插拔 `operations` 后端**（源码确认，注释："delegate to remote systems"）：

```ts
createBashTool (cwd, { operations: BashOperations  })   // 一阶段不创建
createReadTool (cwd, { operations: ReadOperations   })
createWriteTool(cwd, { operations: WriteOperations  })
createEditTool (cwd, { operations: EditOperations   })
// grep / find / ls 同理
```

**架构含义**：
- LLM 调用 / session / 上下文 / compaction / 鉴权 / 记忆**都在宿主**，不碰用户代码。
- 只有工具的**实际执行**可被路由（一阶段到本地受限 fs，二阶段到沙箱）。
- 工具语义（参数校验、路径解析、结果格式化）pi 全包，我们只实现"在哪执行"。
- **选型/阶段只换 operations 实现**，工具定义与 pi 侧零改动。

---

## 4. 两个"工作区"概念（务必区分）

本平台涉及两个不同的文件目录，常被混淆，先厘清：

| 概念 | 用途 | 生命周期 | agent 是否可达 | 隔离方式 |
|------|------|----------|----------------|----------|
| **session 文件** | pi entries 的物化（pi 运行时消费） | 请求级临时，可丢可从 DB 重建 | ❌ LLM 不可见 | 宿主目录隔离（见 01 §5、02 §5.1–5.4） |
| **用户工作区** | agent 文件操作的 cwd；用户文件产物（上传/生成/中间结果） | **持久，永久保留** | ✅ agent read/write 的目标 | PathJailOps 路径监狱 + OS 权限（一阶段，§5） |

> 一阶段的所有隔离设计（§5）针对的是**用户工作区**。session 文件的隔离见 02 §5。

---

## 5. 一阶段：禁 bash + 路径监狱

### 5.1 工具范围

- **启用**：`read` / `write` / `edit` / `ls` / `grep` / `find`（纯文件操作，无执行能力）。
- **禁用**：`bash`（不创建 bash 工具，根除任意命令执行）。
- 禁 bash 后，agent 只能"在工作区内读写文本文件"，不能执行代码、不能联网、不能调系统命令。覆盖办公场景足够。

### 5.2 PathJailOps：路径监狱（**命门**）

为 read/write/edit/ls/grep/find 提供自定义 operations，每个方法在执行前做**路径校验**：

```
所有路径操作 → 解析为绝对路径 → realpath（解析符号链接）→ 校验在 {dataDir}/workspaces/{token}/ 内 → 否则拒绝
```

**命门：符号链接逃逸**。若工作区内有 symlink `data → /etc`：
- 只检查字面路径 `/ws/{token}/data/shadow` 看似在范围内，放行 → **实际读到 /etc/shadow，隔离被破**。
- write 更危险：写到 symlink 目标会跳转（如 cron 目录）。

**正确做法**：
- read：校验目标的 **realpath** 在范围内。
- write：校验**目标父目录 realpath**在范围内 + 确认目标本身非恶意 symlink；新建文件（realpath 不存在）校验父目录。
- 处理边界：`..` 穿越、normalize、TOCTOU 竞态、Unicode/大小写（Linux）。
- **一致性**：每个接受路径的 operations 方法都要校验，漏一个即破。

> 这部分**必须有针对性测试**（构造 symlink、`..` 穿越、新建文件穿越，验证全部拒绝）。非可选项。

### 5.3 OS 层纵深防御（必做）

光靠应用层路径检查是"软隔离"——有 bug 就破。加 OS 权限兜底：

- 宿主进程以**专用低权限用户**运行（如 `pi-agent`），工作区外无读写权限。
- 工作区目录 `0700`，归属该用户。
- 即使路径检查有 bug、realpath 算错，**OS 也拦着进程读 `/etc/shadow`、读他人工作区、读 session 文件**。

含义：一阶段 = "**应用层路径监狱 + OS 权限兜底**"双层，对"只读写文本、不执行代码"场景残余风险可控。

### 5.4 路径泄漏：cwd 中性化

- 一阶段 cwd = 用户工作区真实路径。若含 `{token}`，pi 默认在 **system prompt 写 `Current working directory: <真实路径>`**——LLM 看到 token，可推算他人（违反最小信息暴露）。
- 禁 bash 不能 `pwd`，但 system prompt 这条堵不住。
- **解法（必做，成本低）**：`before_agent_start` 钩子把 system prompt 中 cwd 显示改为中性 `/workspace`（Gondolin 扩展即此范式）。真实 cwd 不变，LLM 只见 `/workspace`。
- **可选加强**：工作区目录用**不透明 token**（随机 UUID）而非 userId，token↔userId 映射存内存/DB。即使泄漏真实路径也推不出别人。

### 5.5 用户工作区：持久、永久、+DB 双写

- **持久**：`{dataDir}/workspaces/{token}/`，用户级，**永久保留**（用户的工作区资产不丢）。
- **+DB 双写边界**：
  - **入 DB**：会话记录（pi entries）、记忆、用量、用户/会话元数据等**结构化、需检索/隔离**的数据。
  - **只在工作区**：用户上传文件、agent 生成的中间结果等**文件原貌**——没必要进 DB。
  - **工作区最全**：是用户文件产物的完整载体；DB 只存需要结构化的那部分。
  - 一阶段文件**元数据不入 DB**（保持简单）；将来需要"我的文件"列表/检索时再加 `files` 表。
- **松耦合**：会话记录与工作区文件以"文件名/引用"软关联（用户删文件，会话记录仍提及，可接受，如邮件删附件）。
- **运维**：每用户配额（磁盘上限）、备份、注销时清理。

### 5.6 一阶段残余风险

| 风险 | 状态 | 缓解 |
|------|------|------|
| 任意命令执行 | ✅ 已消除 | 禁 bash |
| 文件越界读写 | ⚠️ 靠路径检查（symlink 命门）+ OS 权限 | §5.2 realpath + §5.3 低权限 |
| 路径/token 泄漏 | ⚠️ 靠 cwd 中性化 | §5.4 |
| 资源耗尽（写满磁盘） | ⚠️ 需配额 | §5.5 |
| 共享内核 | ⚠️ 本质存在；禁 bash 后攻击面收窄到"文件越界"一条 | 同上 |

> 一阶段非 VM/容器级硬隔离；但禁 bash 后攻击面仅剩"文件越界"，被 realpath + OS 权限双层覆盖。

---

## 6. 二阶段：沙箱（启用 bash / 代码执行）

> 二阶段选型分析保留如下，**前置条件：实测 Gondolin 启动速度**（当前环境缺 QEMU 未测）。

### 6.1 集成模式
pi 在宿主（SDK 同进程），bash/文件工具的 operations 后端路由到沙箱。LLM 调用/session/鉴权仍在宿主，无逃逸风险。

### 6.2 选型对比（标注 ✅核实 / ⚠️推断待实测）

| 维度 | Gondolin（QEMU microVM） | Docker | OpenShell |
|------|--------------------------|--------|-----------|
| 集成难易 | ✅ ops 全现成（7 工具），pi 官方 | ⚠️ 自写 DockerOps | ⚠️ 需 gateway |
| 资源消耗 | ⚠️ 50–150MB/实例，并发密度低 | ⚠️ 10–50MB，密度高 | 取决后端 |
| 性能 | ⚠️ virtio + VFS write-through | ⚠️ containerd / volume | ⚠️ 远程开销 |
| 启动速度 | ⚠️ **必须实测** | ⚠️ 0.5–2s，warm pool ~50ms | 取决后端 |
| 隔离强度 | ✅ **VM 独立内核** ⭐ | ⚠️ 共享内核 | ✅ 策略控制 |
| 可移植 | ✅ macOS + Linux | ✅ macOS + Linux | 需 gateway |
| pi 契合 | ✅ 原生 | ⚠️ 自写 ops | 一般 |

### 6.3 沙箱粒度（上游维度，待议）
每请求 / 每会话 / 每用户。与启动速度强耦合：粒度细则吃启动速度。Gondolin 原生 session-scoped。**待议**。

### 6.4 选型倾向：Gondolin（前置实测）
隔离强度本质更高（VM）、零开发成本、pi 原生、可演进。**定案前提**：实测启动速度。启动亚秒~1 秒 → 粒度 A（每请求）可行；数秒 → 评估粒度 B 或回退 Docker。

### 6.5 待议开放问题（受"不改 Gondolin"约束）
- 挂载策略：不挂宿主目录，用 VM 内置 fs（用公开 API 配置，非改源码）。
- 资源/网络/时长限制：若 Gondolin 不暴露选项，外层补（cgroups/超时/iptables）或接受默认，**不改源码**。
- 产物持久化、预热池、预装运行时：待议。

### 6.6 待实测项
Gondolin VM 启动耗时、单 VM 内存、连续 create/close 稳定性、`VM.create()` 配置能力、exec/IO 延迟。

### 6.7 演进路线
Gondolin → 必要时 Firecracker / Docker / OpenShell，operations 可替换，pi 侧零改。

---

## 7. operations 抽象的复利价值

`operations` 扩展点一次引入，三处受益：

1. **两阶段衔接**：一阶段 `PathJailOps`（本地 fs + 路径检查）→ 二阶段 `SandboxOps`（沙箱后端），工具定义零改动。
2. **二阶段后端可换**：Gondolin / Docker / Firecracker 互换，pi 侧零改。
3. **多实例工作区存储演进**：一阶段单实例本地 fs；多实例时工作区迁共享/对象存储，只换 `PathJailOps` 底层 fs，路径检查与工具层不变。

> 这验证了 pi 把 fs 访问抽象成 operations 是正确的扩展点——我们的两阶段拆分、选型灵活、水平扩展，都建立在此之上，且全部零侵入。

---

## 8. 对其他文档的影响

- **01-architecture.md**
  - §5.1.1：新增"两个工作区概念"厘清（session 文件 vs 用户工作区）。
  - §6.3：pi 集成层工具 operations 注入（一阶段 PathJailOps 指向用户工作区，禁 bash）。
  - §10：钩子表加 `before_agent_start`（cwd 中性化）。
  - §11.4：用户工作区部署（一阶段单实例，多实例迁移存储）。
  - §12：演进路线重构为一阶段 / 二阶段 / 多实例 / …
  - §13 #2：工具范围改为一阶段口径。
- **02-security-isolation.md**
  - 第 4 层、§5：补充用户工作区一阶段隔离（路径监狱 + OS 权限），symlink 命门。
  - §7.2 测试矩阵：加符号链接逃逸、工作区越界、cwd 泄漏。
  - §9 验证清单：加 realpath 校验、低权限进程、cwd 中性化。

---

## 附录：决策状态总览

| 项 | 状态 |
|----|------|
| 两阶段策略（一阶段禁 bash 路径监狱 / 二阶段沙箱） | ✅ 已定 |
| 零侵入 pi | ✅ 已定（原则） |
| 一阶段：PathJailOps + OS 权限 + cwd 中性化 | ✅ 已定（方案） |
| 一阶段：用户工作区持久、永久、+DB 双写 | ✅ 已定 |
| 一阶段：单实例部署 | ✅ 已定（默认） |
| symlink 防御（realpath + 测试） | ✅ 必做（命门） |
| 二阶段选型 Gondolin | ⚠️ 待实测启动速度 |
| 二阶段沙箱粒度 / 挂载 / 限制 / 产物 / 预热 / 运行时 | ❓ 待议（§6.5） |
| 多实例时工作区迁移共享/对象存储 | ❓ v0.x 演进 |
