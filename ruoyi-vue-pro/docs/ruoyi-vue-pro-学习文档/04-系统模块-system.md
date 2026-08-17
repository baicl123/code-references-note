# 04 - 系统模块 yudao-module-system

> 路径：`yudao-module-system/src/main/java/cn/iocoder/yudao/module/system/`
> 涵盖：用户/权限/租户/字典/SMS/邮件/通知/OAuth2/社交登录/部门/岗位/操作日志等

## 1. 子功能与数据表清单

### 1.1 数据表清单（system 模块共 31 张表）

| 子功能 | 数据表 | DO 类 | 说明 |
|---|---|---|---|
| **用户** | `system_users` | `AdminUserDO` | 管理员用户（注意表名带 s，避免 SQL Server 关键字冲突） |
| **用户-岗位** | `system_user_post` | `UserPostDO` | 多对多 |
| **用户-角色** | `system_user_role` | `UserRoleDO` | 多对多 |
| **部门** | `system_dept` | `DeptDO` | 树形结构（parent_id） |
| **岗位** | `system_post` | `PostDO` | - |
| **角色** | `system_role` | `RoleDO` | role 含 code（super_admin/tenant_admin） |
| **角色-菜单** | `system_role_menu` | `RoleMenuDO` | 多对多 |
| **菜单** | `system_menu` | `MenuDO` | 三种类型：DIR(1)/MENU(2)/BUTTON(3) |
| **字典类型** | `system_dict_type` | `DictTypeDO` | - |
| **字典数据** | `system_dict_data` | `DictDataDO` | - |
| **租户** | `system_tenant` | `TenantDO` | `@TenantIgnore`（自身不区分租户） |
| **租户套餐** | `system_tenant_package` | `TenantPackageDO` | `@TenantIgnore` |
| **OAuth2 客户端** | `system_oauth2_client` | `OAuth2ClientDO` | `@TenantIgnore` |
| **OAuth2 访问令牌** | `system_oauth2_access_token` | `OAuth2AccessTokenDO` | - |
| **OAuth2 刷新令牌** | `system_oauth2_refresh_token` | `OAuth2RefreshTokenDO` | - |
| **OAuth2 授权码** | `system_oauth2_code` | `OAuth2CodeDO` | - |
| **OAuth2 批准** | `system_oauth2_approve` | `OAuth2ApproveDO` | - |
| **社交客户端** | `system_social_client` | `SocialClientDO` | `@TenantIgnore` |
| **社交用户** | `system_social_user` | `SocialUserDO` | `@TenantIgnore` |
| **社交绑定** | `system_social_user_bind` | `SocialUserBindDO` | - |
| **短信渠道** | `system_sms_channel` | `SmsChannelDO` | `@TenantIgnore` |
| **短信模板** | `system_sms_template` | `SmsTemplateDO` | `@TenantIgnore` |
| **短信日志** | `system_sms_log` | `SmsLogDO` | - |
| **手机验证码** | `system_sms_code` | `SmsCodeDO` | - |
| **邮箱账号** | `system_mail_account` | `MailAccountDO` | `@TenantIgnore` |
| **邮件模板** | `system_mail_template` | `MailTemplateDO` | `@TenantIgnore` |
| **邮件日志** | `system_mail_log` | `MailLogDO` | - |
| **通知公告** | `system_notice` | `NoticeDO` | - |
| **站内信模板** | `system_notify_template` | `NotifyTemplateDO` | `@TenantIgnore` |
| **站内信消息** | `system_notify_message` | `NotifyMessageDO` | - |
| **登录日志** | `system_login_log` | `LoginLogDO` | - |
| **操作日志** | `system_operate_log` | `OperateLogDO` | - |

> 标注 `@TenantIgnore` 的表不区分租户，是全局共享数据。

### 1.2 包结构

参见 `02-目录结构与分层.md` 第 4 节。

---

## 2. 认证授权 Auth

### 2.1 核心 API

`controller/admin/auth/AuthController.java`（`/system/auth`）：

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| POST | `/admin-api/system/auth/login` | 账号密码登录 | `@PermitAll` |
| POST | `/admin-api/system/auth/logout` | 登出 | `@PermitAll` |
| POST | `/admin-api/system/auth/refresh-token` | 刷新令牌 | `@PermitAll` |
| POST | `/admin-api/system/auth/register` | 注册 | `@PermitAll` |
| GET | `/admin-api/system/auth/get-permission-info` | 获取登录用户的权限信息（菜单+角色） | 已登录 |
| POST | `/admin-api/system/auth/sms-login` | 短信验证码登录 | `@PermitAll` |
| POST | `/admin-api/system/auth/send-sms-code` | 发送短信验证码 | `@PermitAll` |
| POST | `/admin-api/system/auth/reset-password` | 重置密码 | `@PermitAll` |
| GET | `/admin-api/system/auth/social-auth-redirect` | 社交授权跳转 | `@PermitAll` |
| POST | `/admin-api/system/auth/social-login` | 社交快捷登录 | `@PermitAll` |

### 2.2 登录流程详解

`AdminAuthServiceImpl.login()`（`service/auth/AdminAuthServiceImpl.java:103-117`）：

```java
@Override
@DataPermission(enable = false)  // ← 关键：登录时禁用数据权限，避免过滤
public AuthLoginRespVO login(AuthLoginReqVO reqVO) {
    // 1. 校验验证码（anji-captcha 滑块拼图）
    validateCaptcha(reqVO);

    // 2. 账号密码认证
    AdminUserDO user = authenticate(reqVO.getUsername(), reqVO.getPassword());

    // 3. 如果 socialType 非空，绑定社交用户
    if (reqVO.getSocialType() != null) {
        socialUserService.bindSocialUser(new SocialUserBindReqDTO(
            user.getId(), getUserType().getValue(),
            reqVO.getSocialType(), reqVO.getSocialCode(), reqVO.getSocialState()));
    }

    // 4. 创建 Token 令牌 + 记录登录日志
    return createTokenAfterLoginSuccess(user.getId(), reqVO.getUsername(),
            LoginLogTypeEnum.LOGIN_USERNAME);
}
```

`authenticate()`（`:81-99`）：

```java
public AdminUserDO authenticate(String username, String password) {
    AdminUserDO user = userService.getUserByUsername(username);
    if (user == null) {
        createLoginLog(null, username, logTypeEnum, LoginResultEnum.BAD_CREDENTIALS);
        throw exception(AUTH_LOGIN_BAD_CREDENTIALS);
    }
    if (!userService.isPasswordMatch(password, user.getPassword())) {
        createLoginLog(user.getId(), username, logTypeEnum, LoginResultEnum.BAD_CREDENTIALS);
        throw exception(AUTH_LOGIN_BAD_CREDENTIALS);
    }
    if (CommonStatusEnum.isDisable(user.getStatus())) {
        createLoginLog(user.getId(), username, logTypeEnum, LoginResultEnum.USER_DISABLED);
        throw exception(AUTH_LOGIN_USER_DISABLED);
    }
    return user;
}
```

`createTokenAfterLoginSuccess()`（`:212-220`）：

```java
private AuthLoginRespVO createTokenAfterLoginSuccess(Long userId, String username, LoginLogTypeEnum logType) {
    createLoginLog(userId, username, logType, LoginResultEnum.SUCCESS);
    OAuth2AccessTokenDO accessTokenDO = oauth2TokenService.createAccessToken(
        userId, getUserType().getValue(),
        OAuth2ClientConstants.CLIENT_ID_DEFAULT, null);
    return BeanUtils.toBean(accessTokenDO, AuthLoginRespVO.class);
}
```

### 2.3 三种登录方式

| 方式 | 入口 | 流程 |
|---|---|---|
| 密码登录 | `login(AuthLoginReqVO)` | 验证码 → authenticate → createToken |
| 短信登录 | `smsLogin(AuthSmsLoginReqVO)` | `SmsCodeApi.useSmsCode` → 查 mobile → createToken |
| 社交登录 | `socialLogin(AuthSocialLoginReqVO)` | `SocialUserService.getSocialUserByCode` → 查绑定的 user → createToken |

**都汇聚到 `createTokenAfterLoginSuccess()`**，统一通过 `OAuth2TokenService.createAccessToken()` 创建 token。

---

## 3. OAuth2 Token 体系

### 3.1 核心类

| 类 | 路径 |
|---|---|
| `OAuth2TokenService` / `OAuth2TokenServiceImpl` | `service/oauth2/OAuth2TokenServiceImpl.java` |
| `OAuth2ClientService` / `OAuth2ClientServiceImpl` | `service/oauth2/OAuth2ClientServiceImpl.java` |
| `OAuth2CodeService` | `service/oauth2/OAuth2CodeServiceImpl.java` |
| `OAuth2ApproveService` | `service/oauth2/OAuth2ApproveServiceImpl.java` |
| `OAuth2TokenCommonApi` 实现 `OAuth2TokenApiImpl` | `api/oauth2/OAuth2TokenApiImpl.java` |
| `OAuth2AccessTokenRedisDAO` | `dal/redis/oauth2/OAuth2AccessTokenRedisDAO.java` |

### 3.2 Token 生成机制

`OAuth2TokenServiceImpl.createAccessToken()`（`service/oauth2/OAuth2TokenServiceImpl.java:61-69`）：

```java
@Override
@Transactional(rollbackFor = Exception.class)
public OAuth2AccessTokenDO createAccessToken(Long userId, Integer userType, String clientId, List<String> scopes) {
    OAuth2ClientDO clientDO = oauth2ClientService.validOAuthClientFromCache(clientId);
    // 1. 创建刷新令牌（refresh token）
    OAuth2RefreshTokenDO refreshTokenDO = createOAuth2RefreshToken(userId, userType, clientDO, scopes);
    // 2. 创建访问令牌（access token）
    return createOAuth2AccessToken(refreshTokenDO, clientDO);
}
```

`createOAuth2AccessToken()`（`:179-197`）：

```java
private OAuth2AccessTokenDO createOAuth2AccessToken(OAuth2RefreshTokenDO refreshTokenDO, OAuth2ClientDO clientDO) {
    OAuth2AccessTokenDO accessTokenDO = new OAuth2AccessTokenDO()
        .setAccessToken(generateAccessToken())               // UUID
        .setUserId(refreshTokenDO.getUserId())
        .setUserType(refreshTokenDO.getUserType())
        .setUserInfo(buildUserInfo(refreshTokenDO.getUserId(), refreshTokenDO.getUserType()))
        .setClientId(clientDO.getClientId())
        .setScopes(refreshTokenDO.getScopes())
        .setRefreshToken(refreshTokenDO.getRefreshToken())
        .setExpiresTime(LocalDateTime.now().plusSeconds(clientDO.getAccessTokenValiditySeconds()));

    // 优先从 refreshToken 获取租户编号，避免 ThreadLocal 被污染
    Long tenantId = refreshTokenDO.getTenantId();
    if (tenantId == null) {
        tenantId = TenantContextHolder.getTenantId();
    }
    accessTokenDO.setTenantId(tenantId);

    oauth2AccessTokenMapper.insert(accessTokenDO);           // MySQL 写入
    oauth2AccessTokenRedisDAO.set(accessTokenDO);            // Redis 写入
    return accessTokenDO;
}
```

### 3.3 Token 校验机制（双写）

`getAccessToken()`（`:103-128`）：

```java
public OAuth2AccessTokenDO getAccessToken(String accessToken) {
    // 1. 优先从 Redis 中获取
    OAuth2AccessTokenDO accessTokenDO = oauth2AccessTokenRedisDAO.get(accessToken);
    if (accessTokenDO != null) return accessTokenDO;

    // 2. Redis 没有，从 MySQL 获取
    accessTokenDO = oauth2AccessTokenMapper.selectByAccessToken(accessToken);
    if (accessTokenDO == null) {
        // 3. 特殊：用 refresh token 当 access token 用
        //    原因：积木报表只允许传 token，不允许传 refresh_token
        //    WebSocket 也只能用 url 传 token
        OAuth2RefreshTokenDO refreshTokenDO = oauth2RefreshTokenMapper.selectByRefreshToken(accessToken);
        if (refreshTokenDO != null && !DateUtils.isExpired(refreshTokenDO.getExpiresTime())) {
            accessTokenDO = convertToAccessToken(refreshTokenDO);
        }
    }

    // 4. 如果在 MySQL 存在，回写 Redis
    if (accessTokenDO != null && !DateUtils.isExpired(accessTokenDO.getExpiresTime())) {
        oauth2AccessTokenRedisDAO.set(accessTokenDO);
    }
    return accessTokenDO;
}
```

### 3.4 Token 刷新

`refreshAccessToken()`（`:71-101`）：

```java
public OAuth2AccessTokenDO refreshAccessToken(String refreshToken, String clientId) {
    // 1. 查询刷新令牌
    OAuth2RefreshTokenDO refreshTokenDO = oauth2RefreshTokenMapper.selectByRefreshToken(refreshToken);
    if (refreshTokenDO == null) throw exception0(BAD_REQUEST, "无效的刷新令牌");

    // 2. 校验 Client 匹配
    OAuth2ClientDO clientDO = oauth2ClientService.validOAuthClientFromCache(clientId);
    if (ObjectUtil.notEqual(clientId, refreshTokenDO.getClientId())) {
        throw exception0(BAD_REQUEST, "刷新令牌的客户端编号不正确");
    }

    // 3. 移除相关的访问令牌（旧的 access token 作废）
    List<OAuth2AccessTokenDO> accessTokenDOs = oauth2AccessTokenMapper.selectListByRefreshToken(refreshToken);
    if (CollUtil.isNotEmpty(accessTokenDOs)) {
        oauth2AccessTokenMapper.deleteByIds(convertSet(accessTokenDOs, OAuth2AccessTokenDO::getId));
        oauth2AccessTokenRedisDAO.deleteList(convertSet(accessTokenDOs, OAuth2AccessTokenDO::getAccessToken));
    }

    // 4. 已过期则删除刷新令牌
    if (DateUtils.isExpired(refreshTokenDO.getExpiresTime())) {
        oauth2RefreshTokenMapper.deleteById(refreshTokenDO.getId());
        throw exception0(UNAUTHORIZED, "刷新令牌已过期");
    }

    // 5. 创建新的访问令牌
    return createOAuth2AccessToken(refreshTokenDO, clientDO);
}
```

**注意**：`noRollbackFor = ServiceException.class`，因为如果 refresh 失败已删除旧 access token 不应该回滚。

### 3.5 SPI 桥接

`OAuth2TokenApiImpl`（`api/oauth2/OAuth2TokenApiImpl.java`）：

```java
@Service
public class OAuth2TokenApiImpl implements OAuth2TokenCommonApi {
    @Resource
    private OAuth2TokenService oauth2TokenService;

    @Override
    public OAuth2AccessTokenRespDTO createAccessToken(OAuth2AccessTokenCreateReqDTO reqDTO) {
        OAuth2AccessTokenDO accessTokenDO = oauth2TokenService.createAccessToken(
            reqDTO.getUserId(), reqDTO.getUserType(), reqDTO.getClientId(), reqDTO.getScopes());
        return BeanUtils.toBean(accessTokenDO, OAuth2AccessTokenRespDTO.class);
    }
    // ... checkAccessToken, removeAccessToken, refreshAccessToken 类似
}
```

framework 的 `TokenAuthenticationFilter` 注入 `OAuth2TokenCommonApi`，调用 `checkAccessToken()` 完成认证——**完全不依赖 system 模块的具体实现**。

### 3.6 OAuth2 客户端

`system_oauth2_client` 表存客户端配置（`clientId`/`clientSecret`/`accessTokenValiditySeconds`/`refreshTokenValiditySeconds` 等），默认客户端 ID = `default`（`OAuth2ClientConstants.CLIENT_ID_DEFAULT`）。

`OAuth2ClientDO` 标注 `@TenantIgnore`，全局共享客户端配置。

---

## 4. 权限管理 Permission

### 4.1 RBAC 三层模型

```
用户(AdminUserDO) ──┬── user_role ──→ 角色(RoleDO)
                    │                    │
                    │                    └── role_menu ──→ 菜单(MenuDO)
                    │                                          │
                    └──────────────────────────────────────────┘
                                          ↑
                          菜单含 permission 字段（按钮权限标识）
```

### 4.2 核心 API

`controller/admin/permission/PermissionController.java`（`/system/permission`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/admin-api/system/permission/assign-role-menu` | 分配角色的菜单 |
| GET | `/admin-api/system/permission/assign-user-role` | 分配用户的角色 |
| GET | `/admin-api/system/permission/list-role-permissions-from-cache` | 缓存查询角色权限（调试用） |

`controller/admin/permission/RoleController.java`（`/system/role`）：角色 CRUD

`controller/admin/permission/MenuController.java`（`/system/menu`）：菜单 CRUD

### 4.3 权限校验实现

`PermissionServiceImpl.hasAnyPermissions()`（`service/permission/PermissionServiceImpl.java:62-84`）：

```java
@Override
public boolean hasAnyPermissions(Long userId, String... permissions) {
    if (ArrayUtil.isEmpty(permissions)) return true;

    // 1. 获取用户的启用角色
    List<RoleDO> roles = getEnableUserRoleListByUserIdFromCache(userId);
    if (CollUtil.isEmpty(roles)) return false;

    // 2. 情况一：遍历判断每个权限，如果有一满足，说明有权限
    for (String permission : permissions) {
        if (hasAnyPermission(roles, permission)) return true;
    }

    // 3. 情况二：如果是超管，也说明有权限
    return roleService.hasAnySuperAdmin(convertSet(roles, RoleDO::getId));
}
```

`hasAnyPermission(roles, permission)`（`:93-114`）：

```java
private boolean hasAnyPermission(List<RoleDO> roles, String permission) {
    // 通过权限标识反查菜单（缓存）
    List<Long> menuIds = menuService.getMenuIdListByPermissionFromCache(permission);
    if (CollUtil.isEmpty(menuIds)) return false;  // 严格模式，找不到则没权限

    // 获取这些角色拥有的所有菜单
    Set<Long> roleMenuIds = getRoleMenuListByRoleId(convertSet(roles, RoleDO::getId));
    // 求交集
    return CollUtil.containsAny(roleMenuIds, menuIds);
}
```

### 4.4 数据权限范围

`getDeptDataPermission()`（PermissionServiceImpl 中）：

```java
public DeptDataPermissionRespDTO getDeptDataPermission(Long userId) {
    // 1. 获取用户角色
    List<RoleDO> roles = getEnableUserRoleListByUserIdFromCache(userId);
    if (CollUtil.isEmpty(roles)) return new DeptDataPermissionRespDTO();

    // 2. 优先处理超管
    if (roleService.hasAnySuperAdmin(convertSet(roles, RoleDO::getId))) {
        DeptDataPermissionRespDTO result = new DeptDataPermissionRespDTO();
        result.setAll(true);  // 全部数据
        return result;
    }

    // 3. 聚合各角色的数据范围
    Set<Long> deptIds = new HashSet<>();
    boolean self = false;
    for (RoleDO role : roles) {
        DataScopeEnum ds = DataScopeEnum.valueOf(role.getDataScope());
        switch (ds) {
            case ALL:
                DeptDataPermissionRespDTO r = new DeptDataPermissionRespDTO();
                r.setAll(true);
                return r;
            case DEPT_CUSTOM:
                deptIds.addAll(role.getDeptIds()); break;
            case DEPT_ONLY:
                deptIds.add(user.getDeptId()); break;
            case DEPT_AND_CHILD:
                deptIds.addAll(deptService.getChildDeptId(user.getDeptId())); break;
            case SELF:
                self = true; break;
        }
    }
    return new DeptDataPermissionRespDTO().setDeptIds(deptIds).setSelf(self);
}
```

### 4.5 角色标识

`enums/permission/RoleCodeEnum.java`：

```java
SUPER_ADMIN("super_admin", "超级管理员"),
TENANT_ADMIN("tenant_admin", "租户管理员"),
CRM_ADMIN("crm_admin", "CRM 管理员");
```

### 4.6 数据范围枚举

`enums/permission/DataScopeEnum.java`：

```java
ALL(1),             // 全部数据权限
DEPT_CUSTOM(2),     // 指定部门数据权限
DEPT_ONLY(3),       // 部门数据权限
DEPT_AND_CHILD(4),  // 部门及以下数据权限
SELF(5);            // 仅本人数据权限
```

### 4.7 菜单类型

`enums/permission/MenuTypeEnum.java`：

```java
DIR(1),     // 目录
MENU(2),    // 菜单
BUTTON(3);  // 按钮（含 permission 字段，如 "system:user:create"）
```

### 4.8 数据权限配置（system 模块）

`framework/datapermission/config/DataPermissionConfiguration.java`：

```java
@Configuration
public class DataPermissionConfiguration {

    @Bean
    public DeptDataPermissionRuleCustomizer sysDeptDataPermissionRuleCustomizer() {
        return rule -> {
            // dept 列配置
            rule.addDeptColumn(AdminUserDO.class);            // system_users.dept_id
            rule.addDeptColumn(DeptDO.class, "id");           // system_dept.id
            // user 列配置
            rule.addUserColumn(AdminUserDO.class, "id");      // system_users.id
        };
    }
}
```

---

## 5. 多租户 Tenant

### 5.1 核心 API

`controller/admin/tenant/TenantController.java`（`/system/tenant`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/admin-api/system/tenant/create` | 创建租户（自动创建租户管理员+角色+用户） |
| PUT | `/admin-api/system/tenant/update` | 更新租户 |
| GET | `/admin-api/system/tenant/get` | 获取租户详情 |
| GET | `/admin-api/system/tenant/page` | 分页查询 |
| GET | `/admin-api/system/tenant/get-id-by-website` | 根据域名获取租户 ID |
| PUT | `/admin-api/system/tenant/update-status` | 更新租户状态 |

`controller/admin/tenant/TenantPackageController.java`（`/system/tenant-package`）：套餐 CRUD

`controller/app/tenant/AppTenantController.java`：App 端获取租户列表

### 5.2 创建租户的完整流程

`TenantServiceImpl.createTenant()`（`service/tenant/TenantServiceImpl.java:97-121`）：

```java
@Override
@DSTransactional  // ← 多数据源用 @DSTransactional 保证本地事务
@DataPermission(enable = false)
public Long createTenant(TenantSaveReqVO createReqVO) {
    // 1. 校验租户名称/域名重复 + 套餐有效
    validTenantNameDuplicate(createReqVO.getName(), null);
    validTenantWebsiteDuplicate(createReqVO.getWebsites(), null);
    TenantPackageDO tenantPackage = tenantPackageService.validTenantPackage(createReqVO.getPackageId());

    // 2. 创建租户（在主租户上下文）
    TenantDO tenant = BeanUtils.toBean(createReqVO, TenantDO.class);
    tenantMapper.insert(tenant);

    // 3. 切换到新租户上下文，创建管理员角色+用户
    TenantUtils.execute(tenant.getId(), () -> {
        Long roleId = createRole(tenantPackage);    // 创建租户管理员角色
        Long userId = createUser(roleId, createReqVO); // 创建租户管理员用户
        tenantMapper.updateById(new TenantDO().setId(tenant.getId()).setContactUserId(userId));
    });
    return tenant.getId();
}

private Long createRole(TenantPackageDO tenantPackage) {
    RoleSaveReqVO reqVO = new RoleSaveReqVO();
    reqVO.setName(RoleCodeEnum.TENANT_ADMIN.getName())
         .setCode(RoleCodeEnum.TENANT_ADMIN.getCode())  // "tenant_admin"
         .setSort(0).setRemark("系统自动生成");
    Long roleId = roleService.createRole(reqVO, RoleTypeEnum.SYSTEM.getType());
    permissionService.assignRoleMenu(roleId, tenantPackage.getMenuIds());
    return roleId;
}
```

### 5.3 套餐变更

`updateTenantRoleMenu()`（`:194-215`）：

```java
@Override
@DSTransactional
public void updateTenantRoleMenu(Long tenantId, Set<Long> menuIds) {
    TenantUtils.execute(tenantId, () -> {
        List<RoleDO> roles = roleService.getRoleList();
        roles.forEach(role -> {
            // 租户管理员角色 → 重新分配为套餐的权限
            if (Objects.equals(role.getCode(), RoleCodeEnum.TENANT_ADMIN.getCode())) {
                permissionService.assignRoleMenu(role.getId(), menuIds);
                return;
            }
            // 其他角色 → 去掉超过套餐的权限（用交集）
            Set<Long> roleMenuIds = permissionService.getRoleMenuListByRoleId(role.getId());
            roleMenuIds = CollUtil.intersectionDistinct(roleMenuIds, menuIds);
            permissionService.assignRoleMenu(role.getId(), roleMenuIds);
        });
    });
}
```

### 5.4 SPI 桥接

`TenantApiImpl` 实现 `TenantCommonApi`，提供：
- `getTenantList()`：获取所有启用的租户列表
- `validTenant(id)`：校验租户是否启用/到期

framework 的 `TenantSecurityWebFilter` 通过 `TenantCommonApi` 校验请求中的 tenant-id 是否合法。

---

## 6. 用户管理 User

### 6.1 核心 API

`controller/admin/user/UserController.java`（`/system/user`）：

| 方法 | 路径 | 权限标识 |
|---|---|---|
| POST | `/admin-api/system/user/create` | `system:user:create` |
| PUT | `/admin-api/system/user/update` | `system:user:update` |
| DELETE | `/admin-api/system/user/delete` | `system:user:delete` |
| GET | `/admin-api/system/user/get` | `system:user:query` |
| GET | `/admin-api/system/user/page` | `system:user:list` |
| GET | `/admin-api/system/user/list-all-simple` | （所有用户简要列表，给下拉框用） |
| PUT | `/admin-api/system/user/update-password` | `system:user:update` |
| PUT | `/admin-api/system/user/reset-password` | `system:user:reset-password` |
| POST | `/admin-api/system/user/import` | `system:user:import` |
| GET | `/admin-api/system/user/get-import-template` | - |
| GET | `/admin-api/system/user/export-excel` | `system:user:export` |

### 6.2 AdminUserDO

```java
@TableName(value = "system_users", autoResultMap = true)
@KeySequence("system_users_seq")
public class AdminUserDO extends TenantBaseDO {  // ← 继承 TenantBaseDO，自动多租户
    @TableId
    private Long id;
    private String username;
    private String password;  // BCrypt 加密
    private String nickname;
    private String remark;
    private Long deptId;      // 数据权限字段
    @TableField(typeHandler = LongListTypeHandler.class)
    private Set<Long> postIds;
    private String email;
    private String mobile;
    private Integer sex;      // SexEnum
    private String avatar;
    private Integer status;   // CommonStatusEnum
    private String loginIp;
    private LocalDateTime loginDate;
}
```

### 6.3 标准权限注解用法

```java
@PostMapping("/create")
@PreAuthorize("@ss.hasPermission('system:user:create')")
public CommonResult<Long> createUser(@Valid @RequestBody UserSaveReqVO reqVO) { ... }

@GetMapping("/page")
@PreAuthorize("@ss.hasPermission('system:user:list')")
public CommonResult<PageResult<UserRespVO>> getUserPage(@Valid UserPageReqVO pageReqVO) { ... }

@ApiAccessLog(OperateTypeEnum.EXPORT)  // ← 标注后 ApiAccessLogFilter 会记录为 EXPORT 操作
@GetMapping("/export-excel")
@PreAuthorize("@ss.hasPermission('system:user:export')")
public void exportUserList(@Valid UserExportReqVO reqVO, HttpServletResponse response) { ... }
```

---

## 7. 字典 Dict

### 7.1 核心 API

| Controller | 路径 |
|---|---|
| `DictTypeController` | `/system/dict-type` |
| `DictDataController` | `/system/dict-data` |

### 7.2 字典使用方式

**(1) Controller VO 中标注 `@DictFormat`**（用于 Excel 导出转换）：

```java
@DictFormat("common_status")  // 字典类型 type
private Integer status;
```

**(2) Easy-Trans 自动翻译**（用于 VO 响应自动翻译）：

```java
@Trans(type = TransType.DICTIONARY, key = "common_status", ref = "statusName")
private Integer status;
private String statusName;  // 自动填充
```

**(3) 编程式查询**：

```java
DictFrameworkUtils.getDictDataLabel("common_status", 0);  // 返回 "开启"
DictFrameworkUtils.parseDictDataValue("common_status", "开启");  // 返回 0
```

**(4) 跨模块 SPI**：`DictDataApi` 实现 `DictDataCommonApi`，供 framework 内部使用。

### 7.3 字典类型常量

`enums/DictTypeConstants.java` 定义了项目通用的字典 type，如 `common_status`/`system_user_sex` 等。

---

## 8. SMS / 邮件 / 通知

### 8.1 短信

| 子功能 | Controller | 表 |
|---|---|---|
| 渠道管理 | `SmsChannelController` (`/system/sms-channel`) | `system_sms_channel` |
| 模板管理 | `SmsTemplateController` (`/system/sms-template`) | `system_sms_template` |
| 日志查询 | `SmsLogController` (`/system/sms-log`) | `system_sms_log` |
| 验证码 | `SmsCodeController` (`/system/sms-code`) | `system_sms_code` |

**渠道抽象**：`SmsClient` 接口 + `SmsClientFactory`，支持阿里云、腾讯云、华为云、七牛云、调试模拟等。

**发送方式**：同步发送 + 异步通过 MQ（`SmsSendMessage` → `SmsSendConsumer`）。

### 8.2 邮件

| 子功能 | Controller | 表 |
|---|---|---|
| 账号管理 | `MailAccountController` (`/system/mail-account`) | `system_mail_account` |
| 模板管理 | `MailTemplateController` (`/system/mail-template`) | `system_mail_template` |
| 日志查询 | `MailLogController` (`/system/mail-log`) | `system_mail_log` |

**发送方式**：通过 `MailSendApi` → MQ → `MailSendConsumer` 异步发送。

### 8.3 站内信

| 子功能 | Controller | 表 |
|---|---|---|
| 模板管理 | `NotifyTemplateController` (`/system/notify-template`) | `system_notify_template` |
| 消息查询 | `NotifyMessageController` (`/system/notify-message`) | `system_notify_message` |
| 公告 | `NoticeController` (`/system/notice`) | `system_notice` |

**发送方式**：`NotifyMessageSendApi.sendSingleMessageToAdmin()` 等。

---

## 9. 社交登录 Social

### 9.1 核心 API

| Controller | 路径 |
|---|---|
| `SocialClientController` | `/system/social-client` |
| `SocialUserController` | `/system/social-user` |

### 9.2 支持的社交类型

`enums/social/SocialTypeEnum.java`：

```java
// 来自 JustAuth 框架
DINGTALK(20, "钉钉"),
WECHAT_ENTERPRISE(30, "企业微信"),
WECHAT_MP(31, "微信公众号"),
WECHAT_MINI_PROGRAM(32, "微信小程序"),
ALIPAY(33, "支付宝小程序");
```

### 9.3 配置

`application-local.yaml` 中 `justauth.type.{TYPE}` 配置 client-id/secret：

```yaml
justauth:
  enabled: true
  type:
    DINGTALK:
      client-id: dingvrnreaje3yqvzhxg
      client-secret: i8E6iZyDvZj51JIb0tYsYfVQYOks9Cq1lgryEjFRqC79P3iJcrxEwT6Qk2QvLrLI
      ignore-check-redirect-uri: true
    WECHAT_ENTERPRISE:
      client-id: wwd411c69a39ad2e54
      client-secret: 1wTb7hYxnpT2TUbIeHGXGo7T0odav1ic10mLdyyATOw
      agent-id: 1000004
      ignore-check-redirect-uri: true
    WECHAT_MINI_PROGRAM:
      client-id: ${wx.miniapp.appid}
      client-secret: ${wx.miniapp.secret}
      ignore-check-redirect-uri: true
      ignore-check-state: true
    # ...
  cache:
    type: REDIS
    prefix: 'social_auth_state:'
    timeout: 24h
```

---

## 10. 操作日志

### 10.1 三种日志

| 类型 | 实现 | 表 |
|---|---|---|
| 登录日志 | `LoginLogService` + `LoginLogApi`（SPI） | `system_login_log` |
| 操作日志 | `OperateLogService` + `OperateLogApi`（SPI） | `system_operate_log` |
| API 访问日志 | infra 模块的 `ApiAccessLogService` | `infra_api_access_log` |
| API 错误日志 | infra 模块的 `ApiErrorLogService` | `infra_api_error_log` |

### 10.2 操作日志（基于 mzt-biz-log）

`framework/operatelog/core/`：

操作日志通过 `@LogRecord` 注解（mzt-biz-log 库）实现，自动记录"谁在何时对什么做了什么"。

framework 提供 `YudaoOperateLogConfiguration` 配置 `ILogRecordService` Bean，实现类为 `OperateLogServiceImpl`，将日志记录写入 `system_operate_log` 表。

---

## 11. 跨模块 API 汇总（system 模块实现的所有 SPI）

| SPI 接口（在 yudao-common） | 实现 | 用途 |
|---|---|---|
| `OAuth2TokenCommonApi` | `OAuth2TokenApiImpl` | Token CRUD |
| `PermissionCommonApi` | `PermissionApiImpl` | 权限/角色/数据权限 |
| `TenantCommonApi` | `TenantApiImpl` | 租户列表/校验 |
| `DictDataCommonApi` | `DictDataApiImpl` | 字典查询 |
| `OperateLogCommonApi` | `OperateLogApiImpl` | 操作日志记录 |

此外，system 模块还提供以下模块间 API（非 framework SPI，而是业务模块间通信）：

| 接口 | 实现 | 用途 |
|---|---|---|
| `AdminUserApi` | `AdminUserApiImpl` | 用户查询（其他模块按 ID/部门查用户） |
| `DeptApi` | `DeptApiImpl` | 部门查询 |
| `PostApi` | `PostApiImpl` | 岗位查询 |
| `RoleApi` | `RoleApiImpl` | 角色查询 |
| `LoginLogApi` | `LoginLogApiImpl` | 登录日志记录 |
| `SmsCodeApi` | `SmsCodeApiImpl` | 短信验证码 |
| `SmsSendApi` | `SmsSendApiImpl` | 短信发送 |
| `MailSendApi` | `MailSendApiImpl` | 邮件发送 |
| `NotifyMessageSendApi` | `NotifyMessageSendApiImpl` | 站内信发送 |
| `SocialClientApi` | `SocialClientApiImpl` | 社交客户端 |
| `SocialUserApi` | `SocialUserApiImpl` | 社交用户 |

**调用方式**：其他模块通过 `@Resource` 直接注入即可（单体模式下）。

---

## 12. 关键设计要点总结

1. **三层 RBAC**：用户 → 角色 → 菜单（菜单含 `permission` 字段作为按钮权限标识）
2. **双写 Token**：MySQL + Redis 双写，Redis 优先读取，MySQL 回写 Redis
3. **5 种数据范围**：通过角色的 `dataScope` 字段配置，由 `DeptDataPermissionRule` 在 SQL 层重写
4. **租户创建**：用 `@DSTransactional` 保证多数据源事务，`TenantUtils.execute()` 切换租户上下文创建管理员
5. **SPI 解耦**：framework 通过 `XxxCommonApi` 接口反向调用 system 模块，避免反向依赖
6. **`@PermitAll`** 用于登录/登出/刷新令牌/注册等免登录接口
7. **`@PreAuthorize("@ss.hasPermission('xxx')")`** 是 Controller 权限校验的标准写法
8. **`@DataPermission(enable=false)`** 用于禁用数据权限（登录场景、特殊查询）
9. **`@DSTransactional`** 用于跨数据源的事务（dynamic-datasource 提供）
10. **`@TenantIgnore`** 标注在 DO 上表示该表不区分租户
