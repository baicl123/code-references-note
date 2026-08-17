# 03 · SSO 与 JWT 认证实现

> 本文以方案 A（进程隔离）为主线，给出 SSO 回调、JWT 校验、用户身份注入的落地细节与插件代码骨架。网关侧用通用反代/轻量服务，worker 侧用可选 dsh 插件。

## 一、JWT 设计

### 1.1 Claims

```
{
  "sub": "100023",            // 工号（唯一用户标识，作隔离主键）
  "name": "张三",
  "dept": "平台研发部",
  "role": "dev",              // 角色（驱动能力授权，见 docs-customize/08）
  "perms": ["preset:role-dev", "skills:dev", "models:private-reasoner"],
  "iss": "corp-sso",
  "aud": "dsh-web",
  "exp": ..., "iat": ..., "jti": "..."
}
```

- `sub`（工号）= **隔离主键**，决定 worker 路由、持久化目录、工作区目录。
- `role`/`perms`：驱动**能力授权**（preset/skill/工具/模型白名单），见 [08-管理员控制面与能力授权](08-管理员控制面与能力授权.md)。也可不在 JWT 里带，而由网关查管理员控制面用户库取角色（改角色免重签 JWT）。
- 额外字段（部门/姓名）供 UI 展示、telemetry、prompt 上下文（可选）。
- JWT 由统一认证服务签发；网关用其公钥/共享密钥校验。

### 1.2 传输

- **HttpOnly + Secure + SameSite=Strict cookie**（防 XSS 偷 token）。
- 短期 access JWT + 刷新机制；过期则网关 401 → 重新 SSO。
- worker 侧**不持 JWT**：网关解出 `sub` 后，向 worker 注入**内部用户头**（经 mTLS 或共享密钥签名），worker 只信任该内部头。

## 二、网关侧：SSO 回调 + JWT 校验

### 2.1 选项一：Nginx + `auth_request`（纯运维）

```nginx
# /auth/sso/callback 由外部 SSO 适配服务处理（换 JWT、设 cookie）
location = /auth/verify {
  internal;
  proxy_pass http://127.0.0.1:7000/auth/verify;  # 本地 JWT 校验服务
  proxy_pass_request_body off;
  proxy_set_header Content-Length "";
  proxy_set_header X-Original-URI $request_uri;
}

location / {
  auth_request /auth/verify;            # 401 则跳 SSO
  error_page 401 = @sso_login;
  # 按工号路由：校验服务回传 X-User-Id 头
  set $worker_port "";                  # 由 lua/脚本按 X-User-Id 解析
  proxy_set_header X-Internal-User $upstream_http_x_user_id;
  proxy_set_header X-Internal-Sig $upstream_http_x_internal_sig;
  proxy_pass http://127.0.0.1:$worker_port;
  proxy_http_version 1.1;
  proxy_set_header Upgrade $http_upgrade;   # WebSocket（Connection 升级）
  proxy_set_header Connection "upgrade";
}
```

- 需要 lua 或外部小服务做「工号 → worker 端口」解析与拉起。
- WebSocket 升级必须透传（dsh Connection 用 upgrade route）。

### 2.2 选项二：轻量 auth + 编排服务（推荐，可控）

一个小的 Node/Go 服务，职责：

1. `/auth/sso/start` → 302 到 SSO。
2. `/auth/sso/callback` → 换 JWT、设 HttpOnly cookie。
3. `/auth/verify`（内部）→ 校验 cookie 里的 JWT，返回 `X-User-Id` + 内部签名。
4. 反代 handler → 按 `sub` 查/起 worker，反代到 `127.0.0.1:<port>`，注入 `X-Internal-User`/`X-Internal-Sig`。

伪代码（Node，示意）：

```ts
// gateway.ts（非 dsh 插件，独立服务）
import jwt from 'jsonwebtoken'
import { spawn } from 'node:child_process'

const workers = new Map<string, { port: number; lastUsed: number }>()

async function ensureWorker(userId: string): Promise<number> {
  let w = workers.get(userId)
  if (w && alive(w.port)) { w.lastUsed = Date.now(); return w.port }
  const port = await freePort()
  const env = {
    DSH_HOME: `/var/dsh/users/${userId}/home`,
    DSH_CWD:  `/var/dsh/users/${userId}/workspace`,
    DSH_SESSION_ROOT: `/var/dsh/users/${userId}/sessions`,
    DSH_SANDBOX_ROOT: `/var/dsh/users/${userId}/workspace`,
    DSH_INTERNAL_USER: userId,
    DSH_INTERNAL_SIG: signInternal({ userId }),
    DEEPSEEK_API_KEY: process.env.DEEPSEEK_API_KEY,  // 或按用户配额
    DSH_PORT: String(port),
    DSH_BIND: '127.0.0.1',
  }
  spawn('node', ['--import', 'tsx/esm', 'apps/cli/src/bin.ts', 'web', '--profile', 'web'],
    { env, stdio: 'ignore', detached: true })
  await waitForHealth(port)
  workers.set(userId, { port, lastUsed: Date.now() })
  return port
}

// 反代中间件
app.use(async (req, res) => {
  const jwtStr = req.cookies.dsh_jwt
  let payload
  try { payload = jwt.verify(jwtStr, PUBKEY, { audience: 'dsh-web' }) }
  catch { return res.redirect(302, '/auth/sso/start') }
  const port = await ensureWorker(payload.sub)
  proxy(req, res, `http://127.0.0.1:${port}`, {
    headers: { 'X-Internal-User': payload.sub, 'X-Internal-Sig': signInternal({ userId: payload.sub }) },
    ws: true,   // 透传 WebSocket
  })
})
```

> `DSH_HOME` per-user 让 `healProfilesModuleFallback`、profile、`anonymous-user-id` 都天然隔离。session root / workspace / sandbox root 全 per-user。

## 三、worker 侧：信任内部令牌 + 认证身份插件

worker 只监听 127.0.0.1，只接受带正确 `X-Internal-Sig` 的请求。可用一个**轻量 dsh 插件**注册信任检查 + 暴露 `ctx.user`。

### 3.1 扩展点：webserver 路由 + Connection 拦截

dsh 的 `ctx.webServer.register()` 注册 HTTP 路由；Connection `/api` 信任检查是拦截器序。但方案 A 下，**网关已校验 JWT**，worker 只需校验内部签名即可——可放在反代层（nginx/网关服务注入头，worker 侧用一个最小中间件校验）。

> 注意：`webserver` 本身「无 auth/origin policy」。worker 侧的内部令牌校验建议放在 worker 前面的一层极薄反代/或一个 dsh `webserver` 路由插件做 `/api` 与 upgrade 前置校验。最简做法：worker 绑 127.0.0.1 + 网关注入共享密钥签名头 + 一个 dsh 插件在 Connection 信任检查处校验该头。

### 3.2 认证身份插件骨架（`ctx.user`）

```ts
// packages-custom/dsh-auth-identity/src/index.ts
import { Context, Service } from '@deepseek-ai/cordis'

export interface AuthUser {
  id: string        // 工号（隔离主键）
  name: string
  dept: string
}

declare module '@deepseek-ai/cordis' {
  interface Context { user: UserIdentity }
}

export default class UserIdentity extends Service {
  static inject = ['webServer']   // 若需在 worker 侧校验内部令牌
  private current: AuthUser | undefined

  constructor(ctx: Context) {
    super(ctx, 'user')
    // 方案 A：worker 启动时由 env 注入本 worker 的固定用户
    const id = process.env.DSH_INTERNAL_USER
    const sig = process.env.DSH_INTERNAL_SIG
    if (id && sig && verifyInternal(sig, id)) {
      this.current = { id, name: process.env.DSH_USER_NAME ?? id, dept: process.env.DSH_USER_DEPT ?? '' }
    }
    // 暴露给 prompt/telemetry（可选）
    ctx.systemPrompt?.variable('userName', () => this.current?.name)
  }
  get(): AuthUser | undefined { return this.current }
}
```

> 方案 A 下每个 worker 只服务一个用户，`ctx.user` 在启动时固定即可——简单且无竞态。方案 C（单进程多租户）则需按请求解析，复杂得多。

### 3.3 纵深防御：worker 侧 guard 插件（可选但推荐）

即使网关已路由到正确 worker，再加一层 worker 内守卫，防网关误配/被绕过：

```ts
// 限制 fs 工具只能写本用户工作区
ctx.on('fs/write-intent', (intent, next) => {
  const allowed = process.env.DSH_CWD!   // 本 worker 的工作区根
  if (!isUnder(intent.path, allowed)) {
    throw new Error(`path outside user workspace: ${intent.path}`)
  }
  return next()
})

// 限制 session 查询只读本用户
ctx.on('tools/pre-execute', (exec, next) => {
  if (exec.name === 'session_query' /* 或实际工具名 */) {
    // 校验查询目标 sessionId 属于本 worker（本用户）
  }
  return next()
})
```

## 四、SSO 跳转细节

- callback URL 必须在统一认证服务白名单注册（如 `https://dsh.corp.com/auth/sso/callback`）。
- state 参数防 CSRF；nonce 防 replay。
- 跳回后网关用 code 换 JWT（或 SSO 直接签发 JWT 放 URL fragment/cookie）。
- 若统一认证服务直接发 JWT，网关只需校验 + 设 cookie，无需换码步骤。

## 五、登出

- 清 cookie → 网关 401 → 跳 SSO。
- worker 空闲回收由编排器负责（见 05）。

## 六、方案 C 的差异（单进程多租户）

若选方案 C，认证逻辑全部在一个 Host 进程内：

- `ctx.webServer.register('/auth/sso/callback', ...)` 路由插件处理 SSO。
- Connection `/api` 拦截器插件：每请求读 cookie → 校验 JWT → 把 `AuthUser` 挂到**请求上下文**（非全局，否则并发串号）。
- `session/created` listener：把 `sessionId → userId` 写入一个进程内 map（或 storage）。
- 所有后续操作按请求上下文的 userId 守卫——**并发安全是难点**，每个异步边界都要正确传递 userId。
- 后端 provider 按userId 分区（见 04）。

方案 C 的「请求级 userId 传递」比方案 A 的「worker 级固定用户」复杂且易错，这也是推荐 A 的原因之一。

## 七、安全检查清单

- [ ] JWT 校验含 `exp`/`iss`/`aud`，拒绝过期/错签发方。
- [ ] Cookie：HttpOnly + Secure + SameSite=Strict。
- [ ] worker 仅监听 127.0.0.1，不暴露公网。
- [ ] 网关→worker 注入内部签名头，worker 校验之。
- [ ] SSO state/nonce 防 CSRF/replay。
- [ ] 登出清 cookie + 触发 worker 空闲回收。
- [ ] 网关访问日志记录 `sub`（工号）便于审计，但不记录 JWT 明文。
