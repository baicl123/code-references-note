# 02 · Cordis 范式与组合机制

> 本文把「插件如何写」和「插件如何被拼成一个 running dsh」两件事讲透。对应源码：`vendor/cordis`、`packages/boot/app-boot`、各 `cordis.yml`。

## 一、Cordis 是什么

Cordis 是 dsh 之下的 **vendored 插件框架**（源码在 `vendor/cordis`，连同 `cosmokit`/`schemastery`/`loader`/`include`/`hmr` 等一并 vendored，pin 在固定 SHA，见 `vendor/README.md`）。它的设计哲学见论文 _A Programming Paradigm for Spatiotemporal Composability_。

dsh 把「一切皆插件」贯彻到底：**模型适配器、工具注册表、session 日志、agent loop 本身全是插件**，所以全可从配置替换。没有需要 patch 的特权核心——扩展 dsh 就是挂一个插件。

## 二、Cordis 五个核心思想

### 1. 插件是实现 Service 的对象
两种形态：
- **函数插件**：带可选 `inject` 与 `apply(ctx)` 字段的函数；命名导出 `name` / `inject` / `Config` / `apply`，**无 default export**。
- **Service 子类**：Cordis 把它的生命周期挂进当前 context。

> ⚠️ **不要混用两种形态**：混用会让 Loader 丢弃函数插件的 namespace（有 postmortem：`docs/postmortem/0001-acp-default-export-drops-inject.md`）。服务包 default-export 其 service class。

### 2. Context 是服务仓库
服务从 context 认领稳定 `ctx.<key>`（如 `ctx.tools`、`ctx.llm`、`ctx.sessions`）。其他插件**按 key 找服务，不导入具体实现**。

### 3. 用 `inject` 声明依赖
命名了所需服务的插件会**等到这些服务存在才加载**。所以加载顺序由服务需求表达，而非手动 boot 序列。例：

```ts
// packages/core/agent-loop/src/index.ts:297
export class AgentLoop extends Service implements AgentFactory {
  static inject = ['agents', 'sessions', 'llm', 'tools', 'systemPrompt']
```

### 4. 类型化事件通信
服务通过 TS 声明合并声明事件名，再按模式分发（`emit`/`waterfall`/`parallel`/`serial`）。分发模式是事件**公开契约**的一部分，新事件用 `@mode` JSDoc 标注，生成目录据此校验声明与分发点。

### 5. 注册即可逆副作用
prompt section、tool schema、adapter、provider、listener 经 `ctx.effect()` / `ctx.on()` 安装，reload/teardown 可预测回退。每个注册都应有 disposer：要么 `ctx.effect()` 返回一个，要么用 Cordis 的 helper。若 teardown 顺序重要，把相关工作放进**同一个 effect**，使回退按预期序展开。

## 三、分发模式与 waterfall 语义

| 模式 | await | 顺序 | 返回值 |
|---|---|---|---|
| `emit` | 否 | 注册序 | 否 |
| `waterfall` | 否 | 注册序 | 是 |
| `parallel` | 是 | 并行 | 否 |
| `serial` | 是 | 注册序 | 是 |

**`ctx.waterfall` = around 中间件**：listener 收到 `(...args, next)`。调 `next()` 把（可能被包装的）结果委托给下一个服务；不调 `next()` 直接 return 即短路。值经 `next()` 的返回值传播。

- 协作型 listener 通常 mutate 一个共享 request/decision 对象后委托。
- 也可整体替换结果，下游 listener 只看到替换后的结果。
- `prepend: true` 仅当 listener 必须跑在普通注册之前。
- 单决策事件：短路是设计——拥有决策权的 policy listener 可不调 `next()`，只标注/观察的必须委托。

## 四、Loader 配置：`cordis.yml`

`@deepseek-ai/cordis-plugin-include` 把 `!!js` 解析成表达式节点。Loader 对 entry 的 `config`（在声明的 inject 激活后，针对该插件 context `ctx.serviceName` 求值）和 `disabled`（在每次挂载决策时，针对 loader context 求值）做插值；Include 保留嵌套行表达式直到目标激活。**其它 entry 元数据保持字面量**。环境选择插件时用 overlay。

实战样例（`examples/jsonrpc-agent/minimal.cordis.yml`）：

```yaml
- id: llm-deepseek
  name: '@deepseek-ai/dsh-llm-deepseek'
  config:
    apiKeyEnv: DEEPSEEK_API_KEY
    models:
      - id: !!js process.env.DSH_MODEL ?? 'deepseek-v4-flash'
        contextWindow: !!js Number(process.env.DSH_CONTEXT_WINDOW ?? 1000000)

- id: sandbox-policy
  name: '@deepseek-ai/dsh-sandbox-policy'
  config:
    mode: danger-full-access
    workspaceRoot: !!js process.env.DSH_CWD ?? process.cwd()
```

要点：
- `!!js`（双叹号）合法；`!js`（单叹号）**禁止**。
- `!!js` 只允许出现在 plugin `config` 和 entry `disabled` 下；其它元数据保持字面量。
- 条件组合也走 overlay，不要在元数据里塞表达式。
- Raw/Web `cordis.yml` 的 bare plugin 必须出现在其 resolver manifest 的 `dependencies` 里，`verify-cordis-config` 强制检查。

## 五、Profile 与 Bundle：组合机制

源码：`packages/boot/app-boot/src/profile.ts`。

### 5.1 概念

- **profile**：`$DSH_HOME/profiles/<name>` 下的目录，含 `package.json`（树外插件依赖 + 清单 `dsh.profile`，内含有序 `bundles` 列表）和 `cordis.patch.yml`（用户自己的 patch 层，在所有 bundle 层之后应用）。
- **bundle**：npm 包，其 manifest 声明 `"dsh": { "bundle": { "patch": "./cordis.patch.yml" } }`。它是「Cordis 配置行 + 它们挂载的代码」的发行格式，保证插入内容仍可被上层 patch。

### 5.2 出厂模板

```ts
// packages/boot/app-boot/src/profile.ts:114
export const PROFILE_TEMPLATES: Record<string, readonly string[]> = {
  web: ['@deepseek-ai/dsh-base', '@deepseek-ai/dsh-web-app'],
  headless: ['@deepseek-ai/dsh-base', '@deepseek-ai/dsh-headless'],
}
```

- `dsh-base`：每个 profile 的第一层——模型适配器、工具、持久化、沙箱与审批策略、settings、credentials、telemetry。
- `dsh-web-app`：加浏览器应用。
- `dsh-headless`：加无 server 的一次性 runner。

### 5.3 层的应用顺序

对空 entry 列表，依次应用：profile 的 `dsh.profile.bundles`（按序）→ profile 的 `cordis.patch.yml` → home 级 → 任何 `--patch` overlay。

一个 patch 通过 id 定位一行并**替换其整个 config**，或插入新行。最终合成由 `composeEntries()` 完成（`profile.ts:413`），它调用与 boot include 相同的 `applyEntryPatches`，所以 flag 派生与 config dump 看到的就是实际挂载的内容。

### 5.4 模块解析：双锚点

bundle 名先从 **dsh 安装目录**（launcher 自己的 package）解析，再从 **profile 目录**解析。

- Loader 的 `baseUrl` 是 profile 目录，其 `node_modules` 由 pnpm 管理树外插件。
- 维护良好的扁平 fallback 目录 `$DSH_HOME/profiles/node_modules`（每个包一个 symlink，覆盖 app 依赖闭包）让每个内置插件从任何 profile 都能被 Node 普通父向走解析到。
- `healProfilesModuleFallback()`（`profile.ts:223`）幂等地维护这套 symlink：BFS 遍历 app manifest 的 `dependencies` + `peerDependencies` 闭包。**闭包而非直接依赖**是关键——树外插件的 peer 依赖命名了 Service Definition 包（`dsh-compaction`、`dsh-invariants`…），app 只通过其 Service Provider 包间接到达它们。
- 安装优先的顺序是契约：`@deepseek-ai/dsh-base`（及所有内置 bundle）永远来自运行 dsh 的同一安装，绝不来自 profile 本地副本。

### 5.5 配置档生命周期

- `initProfile(dir, bundles)`：建目录、写 `package.json`（`dsh.profile.bundles`）、写空 `cordis.patch.yml` 模板、写 `pnpm-workspace.yaml`（`nodeLinker: hoisted`、`autoInstallPeers: false`）。**已存在的文件绝不触碰**，重跑是 no-op。
- `loadProfile()`：解析每个 bundle 到其 patch 层，解析 profile 自己的 patch 文件。**列了 bundle 却没 `dsh.bundle` manifest 会 fail loud**（命名一个无 bundle 的包是 misconfiguration，不是「无 patch」）。
- `normalizeShippedProfile()`：把安装拥有的 bundle 元组归一化到出厂模板（保留其它 manifest 字段）。

## 六、App-bin 启动胶水

`packages/boot/app-boot` 是共享 app-bin 启动胶水；`packages/boot/cmdline` 提供命令行解析。`apps/cli` 拥有 `dsh` bin（`package.json` 的 `"dsh": "node --import tsx/esm apps/cli/src/bin.ts"`）。

CLI 关键文件（`apps/cli/src/`）：
- `bin.ts`：入口
- `args.ts`：参数解析
- `profile-boot.ts`：profile 启动
- `dump-config.ts`：`--dump-config` 实现
- `plugin.ts`：`dsh plugin` 子命令
- `process-shutdown.ts`：进程关闭

> **源码启动契约**：`dsh` CLI 的源码启动走 tsx 的 ESM-only hook（`node --import tsx/esm`），它到达的模块必须保持 ESM（不能是 CJS-only export）。Node 原生 TypeScript 模式在所支持的引擎范围内不可用（详见 `.agents/notes/implemented/architecture/2026-07-29-dsh-source-launch-tsx-esm.md`）。

## 七、组合即一切

理解组合机制后，dsh 的「可替换性」就不再抽象：

- 想换模型 provider？在 cordis.yml 挂一个 `ctx.llm` adapter。
- 想给某个 session 不同的能力集？compose 一个 agent preset（其中的 service 行需要 `isolate` realm）。
- 想加 shell 执行？挂一个 `ctx.shell` backend（local 的会通过 `ctx.subprocess` spawn）。
- 想拦截请求/工具/turn？用对应的 `agent/*` 或 `tools/*` 事件。

新行为的归属表见 `docs/architecture.md` 的 "Where new behavior goes"——**新行为挂在已文档化的扩展点上；改 loop 本身要更新架构图**。
