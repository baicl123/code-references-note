# 03 - 框架层 yudao-framework 详解

> yudao-framework 是项目的"自研 Spring Boot Starter 库"，包含 15 个子模块。本节按使用频率与重要性逐个讲解。

## 全局 Filter 执行顺序（必须先理解）

定义在 `yudao-common/.../enums/WebFilterOrderEnum.java`：

```
CORS_FILTER(MIN_VALUE)
  < TRACE_FILTER
  < REQUEST_BODY_CACHE_FILTER(MIN_VALUE+500)
  < API_ENCRYPT_FILTER
  < TENANT_CONTEXT_FILTER(-104)
  < API_ACCESS_LOG_FILTER(-103)
  < XSS_FILTER(-102)
  < [Spring Security 默认 -100]
  < TENANT_SECURITY_FILTER(-99)
  < FLOWABLE_FILTER(-98)
  < DEMO_FILTER(MAX_VALUE)
```

理解顺序的意义：
- **CORS 最先**：跨域预检必须放行
- **RequestBodyCache 在加密前**：因为加密要读 body 解密后再写回，body 必须可重复读
- **TenantContext 在 Security 前**：先把租户 ID 放入上下文，Security 校验时才能拿到
- **TenantSecurity 在 Security 后**：登录用户校验完，再校验"该用户是否有权访问该租户"

---

## 1. yudao-common（最底层，必看）

> 路径：`yudao-framework/yudao-common/src/main/java/cn/iocoder/yudao/framework/common/`

所有其他模块都依赖它。**它不注册任何自动配置**，纯 POJO/枚举/工具。

### 1.1 统一响应

| 类 | 路径 | 说明 |
|---|---|---|
| `CommonResult<T>` | `pojo/CommonResult.java` | 统一响应。`code=0` 表示成功（注意不是 200！） |
| `PageResult<T>` | `pojo/PageResult.java` | 分页结果，含 `list` 和 `total` |
| `PageParam` | `pojo/PageParam.java` | 分页参数。`pageNo` 默认 1，`pageSize` 默认 10（最大 200），`PAGE_SIZE_NONE=-1` 表示不分页 |

`CommonResult` 关键代码（`pojo/CommonResult.java:20-90`）：

```java
public class CommonResult<T> implements Serializable {
    private Integer code;
    private String msg;
    private T data;

    public static <T> CommonResult<T> success(T data) {
        CommonResult<T> r = new CommonResult<>();
        r.code = GlobalErrorCodeConstants.SUCCESS.getCode();  // 0
        r.data = data;
        r.msg = "";
        return r;
    }
    public static <T> CommonResult<T> error(Integer code, String msg) { ... }

    public void checkError() {  // RPC 调用时检查对方返回
        if (!isSuccess()) throw ServiceExceptionUtil.exception0(code, msg);
    }
    public T getCheckedData() { checkError(); return data; }
}
```

### 1.2 异常体系

```
RuntimeException
  └─ ServiceException           # 业务异常，code 范围 [1_000_000_000, +∞)
       └─ ServerException       # 系统异常，code 范围 [0, 999]
```

- 都用 `ServiceExceptionUtil.exception(ErrorCode, args...)` 创建，支持 `{}` 占位符
- 抛出 `ServiceException` 时 `@Transactional` **不回滚**（被 `noRollbackFor` 标记）
- `ServerException` 会回滚

### 1.3 错误码常量

`exception/enums/GlobalErrorCodeConstants.java`：

```java
SUCCESS(0, "成功"),
BAD_REQUEST(400, "请求参数不正确"),
UNAUTHORIZED(401, "账号未登录"),
FORBIDDEN(403, "账号没有该操作权限"),
NOT_FOUND(404, "请求未找到"),
INTERNAL_SERVER_ERROR(500, "系统异常"),
REPEATED_REQUESTS(900, "重复请求，请稍后重试"),
DEMO_DENY(901, "演示模式，禁止写操作"),
UNKNOWN(999, "未知错误");
```

### 1.4 通用枚举

| 枚举 | 路径 | 说明 |
|---|---|---|
| `CommonStatusEnum` | `enums/CommonStatusEnum.java` | `ENABLE(0)` / `DISABLE(1)` |
| `UserTypeEnum` | `enums/UserTypeEnum.java` | `MEMBER(1, "会员")` / `ADMIN(2, "管理员")` |
| `WebFilterOrderEnum` | `enums/WebFilterOrderEnum.java` | Filter 执行顺序 |

`CommonStatusEnum` 同时实现 `ArrayValuable<Integer>`，配合 `@InEnum` 注解做参数校验：

```java
@InEnum(CommonStatusEnum.class)
private Integer status;
```

### 1.5 SPI 接口（最关键）

定义在 `biz/` 包下，是 framework 与业务模块解耦的核心：

```
common/biz/
├── system/
│   ├── oauth2/OAuth2TokenCommonApi.java         # Token 创建/校验/移除/刷新
│   ├── permission/PermissionCommonApi.java      # 权限/角色/数据权限
│   ├── tenant/TenantCommonApi.java              # 租户列表/校验
│   ├── dict/DictDataCommonApi.java              # 字典查询
│   └── logger/OperateLogCommonApi.java          # 操作日志记录
└── infra/
    └── logger/
        ├── ApiAccessLogCommonApi.java           # API 访问日志
        └── ApiErrorLogCommonApi.java            # API 错误日志
```

每个接口都附带 `dto/` 包，定义入参/出参 DTO。**这些 DTO 是 framework 唯一允许跨模块传递的对象**。

`OAuth2TokenCommonApi` 示例（`biz/system/oauth2/OAuth2TokenCommonApi.java`）：

```java
public interface OAuth2TokenCommonApi {
    OAuth2AccessTokenRespDTO createAccessToken(@Valid OAuth2AccessTokenCreateReqDTO reqDTO);
    OAuth2AccessTokenCheckRespDTO checkAccessToken(String accessToken);
    OAuth2AccessTokenRespDTO removeAccessToken(String accessToken);
    OAuth2AccessTokenRespDTO refreshAccessToken(String refreshToken, String clientId);
}
```

### 1.6 工具类

| 工具类 | 路径 | 用途 |
|---|---|---|
| `BeanUtils` | `util/object/BeanUtils.java` | 包装 MapStruct，`toBean(source, targetClass)` / `toBeanList(...)` |
| `CollectionUtils` | `util/collection/CollectionUtils.java` | 集合工具，`convertSet`/`convertList`/`convertMap`/`filterList` 等 |
| `JsonUtils` | `util/json/JsonUtils.java` | Jackson 包装，`toJsonString`/`parseObject`/`parseArray` |
| `DateUtils` | `util/date/DateUtils.java` | 日期工具 |
| `StrUtils` | `util/string/StrUtils.java` | 字符串工具 |
| `ServletUtils` | `util/servlet/ServletUtils.java` | 获取 request/response/IP/UserAgent |
| `TracerUtils` | `util/monitor/TracerUtils.java` | SkyWalking traceId |
| `ValidationUtils` | `util/validation/ValidationUtils.java` | 手动触发 JSR-303 校验 |

---

## 2. yudao-spring-boot-starter-web（Web 核心，必看）

> 路径：`yudao-framework/yudao-spring-boot-starter-web/`

### 2.1 自动配置类（7 个，注册于 `AutoConfiguration.imports`）

| 自动配置类 | 职责 |
|---|---|
| `YudaoWebAutoConfiguration` | CORS、RequestBodyCache、Demo、GlobalExceptionHandler、GlobalResponseBodyHandler、WebMvcRegistrations（API 前缀）、RestTemplate |
| `YudaoApiLogAutoConfiguration` | API 访问日志 Filter + Interceptor |
| `YudaoJacksonAutoConfiguration` | Jackson 序列化定制（Long→Number、LocalDateTime↔时间戳） |
| `YudaoSwaggerAutoConfiguration` | OpenAPI/Knife4j 配置 |
| `YudaoXssAutoConfiguration` | XSS 过滤 |
| `YudaoApiEncryptAutoConfiguration` | API 加解密 |
| `YudaoBannerAutoConfiguration` | 启动 Banner |

### 2.2 关键设计点

**(1) API 前缀自动路由**（`web/config/YudaoWebAutoConfiguration.java:46`）：

通过 `WebMvcRegistrations` 自定义 `RequestMappingHandlerMapping`，根据 Controller 所在包路径自动加前缀：

```java
@Bean
public WebMvcRegistrations webMvcRegistrations() {
    return new WebMvcRegistrations() {
        @Override
        public RequestMappingHandlerMapping getRequestMappingHandlerMapping() {
            return new YudaoWebMvcRegistrations() {
                @Override
                protected String computePrefix(...) {
                    // 匹配 **.controller.admin.** → /admin-api
                    // 匹配 **.controller.app.**   → /app-api
                }
            };
        }
    };
}
```

**前提**：Controller 必须放在 `controller/admin/` 或 `controller/app/` 子包下，否则不会自动加前缀。

**(2) GlobalExceptionHandler**（`web/core/handler/GlobalExceptionHandler.java:58`）：

`@RestControllerAdvice`，处理 15+ 种异常并翻译为 `CommonResult`：

```java
@ExceptionHandler(ServiceException.class)
public CommonResult<?> serviceExceptionHandler(ServiceException ex) {
    return CommonResult.error(ex.getCode(), ex.getMessage());
}

@ExceptionHandler(Exception.class)
public CommonResult<?> allExceptionHandler(Throwable ex, HttpServletRequest request) {
    // 特殊处理：表不存在时，根据表名前缀提示对应模块未导入
    if (ex instanceof TableNotExistsException) {
        return handleTableNotExists(...);
    }
    // ...
}
```

特殊：`handleTableNotExists()`（`:391`）当抛出 `TableNotExistsException` 时，根据表名前缀（`bpm_`/`crm_`/`pay_`/`ai_` 等）返回友好提示"请参考 https://doc.iocoder.cn/xxx/build/ 启用对应模块"。

**(3) GlobalResponseBodyHandler**（`web/core/handler/GlobalResponseBodyHandler.java:24`）：

`@ControllerAdvice` + `ResponseBodyAdvice`。**不自动包装 `CommonResult`**——Controller 必须主动 `return success(data)`。它的作用是：把 Controller 返回值记入 request attribute，供 `ApiAccessLogFilter` 记录响应内容。

**(4) ApiAccessLogFilter**（`apilog/core/filter/ApiAccessLogFilter.java:50`）：

继承 `ApiRequestFilter`（只过滤 `/admin-api/**` 和 `/app-api/**`），记录：

- 请求：method、url、params（自动脱敏 `password`/`token`/`accessToken`/`refreshToken`）、userIp、userAgent
- 响应：result code/msg、result body
- 时间：beginTime、endTime、duration
- 操作：operateModule、operateName、operateType（从 Swagger `@Tag`/`@Operation` 注解推断）

异步通过 `ApiAccessLogCommonApi.createApiAccessLog()` 写入 infra 模块的 `infra_api_access_log` 表。

**(5) WebFrameworkUtils**（`web/core/util/WebFrameworkUtils.java:19`）：

| 常量 | 值 | 用途 |
|---|---|---|
| `HEADER_TENANT_ID` | `"tenant-id"` | 租户 ID 请求头 |
| `HEADER_VISIT_TENANT_ID` | `"visit-tenant-id"` | 跨租户访问 ID |
| `HEADER_TERMINAL` | `"terminal"` | 终端类型 |

| 方法 | 用途 |
|---|---|
| `getLoginUserId(request)` | 从 attribute 获取登录用户 ID |
| `getLoginUserType(request)` | 根据 URL 前缀推断用户类型（`/admin-api/*`→ADMIN，`/app-api/*`→MEMBER） |
| `getTenantId(request)` | 从 header 获取租户 ID |

### 2.3 关键配置项

```yaml
yudao:
  web:
    admin-api:
      prefix: /admin-api             # 默认
      controller: **.controller.admin.**
    app-api:
      prefix: /app-api               # 默认
      controller: **.controller.app.**
    admin-ui:
      url: http://dashboard.yudao.iocoder.cn
  xss:
    enable: false                    # 默认关闭
    exclude-urls:
      - ${spring.boot.admin.context-path}/**
      - ${management.endpoints.web.base-path}/**
  api-encrypt:
    enable: true                     # 默认开启
    algorithm: AES                   # 支持 AES/RSA
    request-key: 52549111389893486934626385991395
    response-key: 96103715984234343991809655248883
  access-log:
    enable: false                    # local 默认关闭
  demo: false                        # 演示模式（禁止写操作）
```

---

## 3. yudao-spring-boot-starter-security（认证授权，重点）

> 路径：`yudao-framework/yudao-spring-boot-starter-security/`

### 3.1 核心类

| 类 | 路径 | 说明 |
|---|---|---|
| `LoginUser` | `security/core/LoginUser.java:19` | 认证主体，含 id/userType/info/tenantId/scopes/expiresTime/visitTenantId/context |
| `TokenAuthenticationFilter` | `security/core/filter/TokenAuthenticationFilter.java:32` | **认证核心** Filter |
| `SecurityFrameworkUtils` | `security/core/util/SecurityFrameworkUtils.java:24` | 工具类 |
| `SecurityFrameworkService` | `security/core/service/SecurityFrameworkService.java:8` | Bean 名 `"ss"`，供 `@PreAuthorize("@ss.hasPermission(...)")` 调用 |
| `SecurityFrameworkServiceImpl` | `security/core/service/SecurityFrameworkServiceImpl.java` | 委托 `PermissionCommonApi` 实现 |
| `YudaoWebSecurityConfigurerAdapter` | `security/config/YudaoWebSecurityConfigurerAdapter.java:49` | SecurityFilterChain 配置 |
| `AuthorizeRequestsCustomizer` | `security/config/AuthorizeRequestsCustomizer.java:16` | **SPI 抽象类**，业务模块可继承自定义 URL 规则 |
| `AuthenticationEntryPointImpl` | `security/core/handler/AuthenticationEntryPointImpl.java` | 401 处理 |
| `AccessDeniedHandlerImpl` | `security/core/handler/AccessDeniedHandlerImpl.java` | 403 处理 |

### 3.2 认证流程（核心）

`TokenAuthenticationFilter.doFilterInternal()`（`security/core/filter/TokenAuthenticationFilter.java:42-69`）：

```java
protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain) {
    // 1. 从 Header (Authorization: Bearer xxx) 或 Parameter (token=xxx) 获取 token
    String token = SecurityFrameworkUtils.obtainAuthorization(request,
            securityProperties.getTokenHeader(),        // "Authorization"
            securityProperties.getTokenParameter());    // "token"

    if (StrUtil.isNotEmpty(token)) {
        // 2. 根据 URL 推断用户类型（admin-api → ADMIN, app-api → MEMBER）
        Integer userType = WebFrameworkUtils.getLoginUserType(request);

        // 3. 通过 OAuth2TokenCommonApi 校验 token（业务模块实现）
        LoginUser loginUser = buildLoginUserByToken(token, userType);

        // 4. Mock 登录（开发环境）
        if (loginUser == null) {
            loginUser = mockLoginUser(request, token, userType);
        }

        // 5. 设入 SecurityContext
        if (loginUser != null) {
            SecurityFrameworkUtils.setLoginUser(loginUser, request);
        }
    }
    chain.doFilter(request, response);
}
```

**关键点**：
- Token 来源：Header 优先（`Authorization: Bearer xxx`），其次 Parameter（`?token=xxx`，WebSocket 用）
- 校验通过 `OAuth2TokenCommonApi.checkAccessToken()`，**业务模块实现**
- 用户类型不匹配抛 `AccessDeniedException`
- `ServiceException` 被吞掉返回 null（允许未登录访问免登录接口）

### 3.3 SecurityFrameworkService（Bean 名 `"ss"`）

`SecurityFrameworkServiceImpl.java` 委托 `PermissionCommonApi`：

```java
@Component("ss")
public class SecurityFrameworkServiceImpl implements SecurityFrameworkService {
    @Resource
    private PermissionCommonApi permissionCommonApi;

    @Override
    public boolean hasPermission(String permission) {
        Long userId = getLoginUserId();
        return userId != null && permissionCommonApi.hasAnyPermissions(userId, permission);
    }

    @Override
    public boolean hasRole(String role) {
        Long userId = getLoginUserId();
        return userId != null && permissionCommonApi.hasAnyRoles(userId, role);
    }

    @Override
    public boolean hasScope(String scope) {
        // 直接对比 LoginUser.scopes，不查 DB
        LoginUser user = getLoginUser();
        return user != null && user.getScopes() != null && user.getScopes().contains(scope);
    }
}
```

**Controller 中的标准用法**：

```java
@PreAuthorize("@ss.hasPermission('system:user:create')")
public CommonResult<Long> createUser(...) { ... }

@PreAuthorize("@ss.hasRole('super_admin')")
public CommonResult<?> someAdminApi() { ... }
```

### 3.4 SecurityFilterChain 配置

`YudaoWebSecurityConfigurerAdapter.filterChain()`（`:110`）：

- `STATELESS`（无 Session）
- CSRF 禁用
- CORS 开启
- `@EnableMethodSecurity(securedEnabled = true)` 开启方法级权限注解
- `getPermitAllUrlsFromAnnotations()`（`:159`）：扫描所有 `@PermitAll` 注解的 Controller 方法，自动收集免登录 URL
- 支持注入多个 `AuthorizeRequestsCustomizer` Bean，每个业务模块可自定义 URL 安全规则

### 3.5 扩展点

**(1) `AuthorizeRequestsCustomizer`**（抽象类）：

业务模块实现，自定义 URL 权限规则。例如 system 模块：

```java
@Configuration
public class SecurityConfiguration {
    @Bean
    public AuthorizeRequestsCustomizer systemAuthorizeRequestsCustomizer() {
        return new AuthorizeRequestsCustomizer() {
            @Override
            public void customize(ExpressionInterceptorUrlRegistry registry) {
                // 放行某些 URL
                registry.requestMatchers(buildAdminApi("/system/auth/**")).permitAll();
            }
        };
    }
}
```

**(2) Mock 登录**：

`yudao.security.mock-enable=true` 时，可通过 `Authorization: mock admin` 直接以 admin 身份访问（开发用）。

---

## 4. yudao-spring-boot-starter-mybatis（数据库，重点）

> 路径：`yudao-framework/yudao-spring-boot-starter-mybatis/`

### 4.1 关键类

| 类 | 路径 | 说明 |
|---|---|---|
| `BaseDO` | `mybatis/core/dataobject/BaseDO.java:24` | **所有 DO 的基类** |
| `DefaultDBFieldHandler` | `mybatis/core/handler/DefaultDBFieldHandler.java:18` | 自动填充 createTime/updateTime/creator/updater |
| `BaseMapperX<T>` | `mybatis/core/mapper/BaseMapperX.java:32` | **所有 Mapper 的基类**，继承 `MPJBaseMapper` |
| `LambdaQueryWrapperX<T>` | `mybatis/core/query/LambdaQueryWrapperX.java:19` | 扩展 `LambdaQueryWrapper`，提供 `xxxIfPresent` 方法 |
| `IdTypeEnvironmentPostProcessor` | `mybatis/config/IdTypeEnvironmentPostProcessor.java:24` | 根据数据库类型自动设置 IdType |
| `MyBatisUtils` | `mybatis/core/util/MyBatisUtils.java:31` | 工具类 |

### 4.2 BaseDO（必须继承）

```java
@Data
public class BaseDO implements Serializable, TransPojo {
    @TableField(fill = FieldFill.INSERT)
    private LocalDateTime createTime;

    @TableField(fill = FieldFill.INSERT_UPDATE)
    private LocalDateTime updateTime;

    @TableField(fill = FieldFill.INSERT, jdbcType = JdbcType.VARCHAR)
    private String creator;

    @TableField(fill = FieldFill.INSERT_UPDATE, jdbcType = JdbcType.VARCHAR)
    private String updater;

    @TableLogic
    private Boolean deleted;        // 逻辑删除
}
```

**要点**：
- `creator`/`updater` 是 `String` 类型（不是 Long），预留扩展
- `deleted` 通过 `@TableLogic` 自动逻辑删除（删除即 `UPDATE deleted=1`）
- `TransPojo` 是 Easy-Trans 接口，支持 `@Trans` 注解自动翻译字段（如把 `deptId` 翻译成 `deptName`）

### 4.3 BaseMapperX（必须继承）

继承 MyBatis-Plus 的 `MPJBaseMapper`（支持联表），扩展了大量 default 方法：

```java
public class BaseMapperX<T> extends MPJBaseMapper<T> {

    // 分页
    default PageResult<T> selectPage(PageParam pageParam, Wrapper<T> query) { ... }
    default PageResult<T> selectPage(LambdaQueryWrapperX<T> query) { ... }
    <D> PageResult<D> selectJoinPage(PageParam pageParam, Class<D> clazz, MPJBaseJoin<T> join, Wrapper<T> query);

    // 单条查询
    default T selectOne(String field, Object value);
    default T selectOne(SFunction<T, ?> field, Object value);
    default T selectFirstOne(...);     // 并发安全
    default T selectLastOne(...);
    default T selectOneForUpdate(...); // SELECT ... FOR UPDATE 行锁

    // 列表查询
    default List<T> selectList();
    default List<T> selectList(SFunction<T, ?> field, Object value);
    default List<T> selectList(String field, Object value);

    // 批量
    default void insertBatch(List<T> list);
    default void updateBatch(List<T> list);
}
```

### 4.4 LambdaQueryWrapperX（列表查询神器）

扩展 `LambdaQueryWrapper`，增加 `xxxIfPresent` 系列方法——**值为空时不拼接条件**：

```java
public class LambdaQueryWrapperX<T> extends LambdaQueryWrapper<T> {
    public LambdaQueryWrapperX<T> eqIfPresent(SFunction<T, ?> column, Object val) {
        if (val != null) super.eq(column, val);
        return this;
    }
    public LambdaQueryWrapperX<T> likeIfPresent(SFunction<T, ?> column, String val) {
        if (StrUtil.isNotBlank(val)) super.like(column, val);
        return this;
    }
    public LambdaQueryWrapperX<T> betweenIfPresent(SFunction<T, ?> column, Object[] val) { ... }
    public LambdaQueryWrapperX<T> inIfPresent(SFunction<T, ?> column, Collection<?> coll) { ... }
    // ... 还有很多
}
```

**Service 中的典型用法**：

```java
// 列表查询：自动根据 VO 中非空字段拼条件
default LambdaQueryWrapperX<AdminUserDO> buildQueryWrapper(UserPageReqVO reqVO) {
    return new LambdaQueryWrapperX<AdminUserDO>()
            .likeIfPresent(AdminUserDO::getUsername, reqVO.getUsername())
            .likeIfPresent(AdminUserDO::getMobile, reqVO.getMobile())
            .eqIfPresent(AdminUserDO::getStatus, reqVO.getStatus())
            .betweenIfPresent(AdminUserDO::getCreateTime, reqVO.getCreateTime())
            .orderByDesc(AdminUserDO::getId);
}
```

### 4.5 IdTypeEnvironmentPostProcessor（自动推断主键策略）

`mybatis/config/IdTypeEnvironmentPostProcessor.java:24`：

根据 `spring.datasource.dynamic` 的 primary 数据源 URL 推断 `DbType`，自动设置 `mybatis-plus.global-config.db-config.id-type`：

- Oracle / PostgreSQL / Kingbase / DB2 / H2 → `INPUT`（必须用 `@KeySequence` 注解 + sequence）
- MySQL / DM → `AUTO`（自增）

### 4.6 类型处理器

| 处理器 | 用途 |
|---|---|
| `EncryptTypeHandler` | 字段加密（如 `DataSourceConfigDO.password`） |
| `JsonTypeHandler` | JSON 字段处理器基类 |
| `StringListTypeHandler` | `List<String>` ↔ JSON |
| `LongListTypeHandler` | `List<Long>` ↔ JSON |
| `IntegerListTypeHandler` | `List<Integer>` ↔ JSON |
| `LongSetTypeHandler` | `Set<Long>` ↔ JSON |

**用法**：

```java
@TableField(typeHandler = LongListTypeHandler.class)
private Set<Long> postIds;     // AdminUserDO.postIds
```

### 4.7 关键配置

```yaml
mybatis-plus:
  configuration:
    map-underscore-to-camel-case: true
  global-config:
    db-config:
      id-type: NONE        # 智能适配（由 IdTypeEnvironmentPostProcessor 推断）
      logic-delete-value: 1
      logic-not-delete-value: 0
    banner: false
  type-aliases-package: ${yudao.info.base-package}.module.*.dal.dataobject
  encryptor:
    password: XDV71a+xqStEA3WH      # MyBatis-Plus 字段加解密秘钥

mybatis-plus-join:
  banner: false
  sub-table-logic: true              # 副表逻辑删除
  ms-cache: true
  table-alias: t
  logic-del-type: on
```

---

## 5. yudao-spring-boot-starter-redis（Redis）

### 5.1 核心类

| 类 | 说明 |
|---|---|
| `YudaoRedisAutoConfiguration` | 配置 RedisTemplate（String key + JSON value） |
| `YudaoCacheAutoConfiguration` | 配置 Spring Cache |
| `TimeoutRedisCacheManager` | **重写 Spring Cache，支持 `cacheName#ttl` 自定义过期时间** |

### 5.2 关键设计：自定义 TTL

`TimeoutRedisCacheManager.createRedisCache()`（`redis/core/TimeoutRedisCacheManager.java:21`）：

```java
@Override
protected RedisCache createRedisCache(String name, RedisCacheConfiguration config) {
    if (StrUtil.isBlank(name)) return super.createRedisCache(name, config);
    // 解析 "user#60s" → name="user", ttl=60s
    String[] array = StrUtil.splitToArray(name, "#");
    if (array.length == 1) return super.createRedisCache(name, config);
    Duration ttl = DurationStyle.detectAndParse(array[1]);
    return super.createRedisCache(array[0], config.entryTtl(ttl));
}
```

**用法**：

```java
@Cacheable("user#60s")           // 缓存 60 秒
@Cacheable("user#1h")            // 1 小时
@Cacheable("user#1d")            // 1 天
@Cacheable("user#30m")           // 30 分钟
```

### 5.3 事务感知

`setTransactionAware(true)`：`@Transactional` 方法内的 `@CacheEvict`/`@CachePut` 延迟到事务 commit 后执行。避免事务回滚但缓存已清空的不一致。

---

## 6. yudao-spring-boot-starter-mq（消息队列）

### 6.1 抽象

```
AbstractRedisMessage                # 消息基类（含 headers）
  ├─ AbstractRedisChannelMessage    # Pub/Sub 消息（getChannel()）
  └─ AbstractRedisStreamMessage     # Stream 消息（getStreamKey()）
```

```
RedisMQTemplate                     # 统一发送入口
  ├─ send(AbstractRedisChannelMessage)   # Pub/Sub（广播）
  └─ send(AbstractRedisStreamMessage)    # Stream（集群消费）

AbstractRedisChannelMessageListener<T>  # Pub/Sub 消费者基类
AbstractRedisStreamMessageListener<T>   # Stream 消费者基类
```

### 6.2 使用方式

```java
// 1. 定义消息
@Data
public class SmsSendMessage extends AbstractRedisStreamMessage {
    private Long logId;
    private String mobile;
    @Override
    public String getStreamKey() { return "system.sms.send"; }
}

// 2. 发送
@Resource RedisMQTemplate redisMQTemplate;
redisMQTemplate.send(new SmsSendMessage().setLogId(1L).setMobile("13800138000"));

// 3. 消费
@Component
public class SmsSendConsumer extends AbstractRedisStreamMessageListener<SmsSendMessage> {
    @Override
    public void onMessage(SmsSendMessage message) {
        // 处理
    }
}
```

### 6.3 重试与清理

- `RedisPendingMessageResendJob`：定时重发 pending 消息（Redisson 分布式锁保证单节点执行）
- `RedisStreamMessageCleanupJob`：清理已消费 Stream 消息

---

## 7. yudao-spring-boot-starter-job（定时任务）

### 7.1 核心 SPI：JobHandler

`quartz/core/handler/JobHandler.java:8`：

```java
public interface JobHandler {
    String execute(String param) throws Exception;
}
```

**业务实现**：

```java
@Component
public class MyJobHandler implements JobHandler {
    @Override
    public String execute(String param) {
        // 业务逻辑
        return "执行结果";
    }
}
```

### 7.2 执行机制

`JobHandlerInvoker`（`quartz/core/handler/JobHandlerInvoker.java:29`）：

- 继承 `QuartzJobBean`
- `@DisallowConcurrentExecution` + `@PersistJobDataAfterExecution`
- 从 JobDataMap 取 `jobId`/`jobHandlerName`/`jobHandlerParam`/`retryCount`/`retryInterval`
- 通过 `applicationContext.getBean(jobHandlerName, JobHandler.class)` 获取 Bean 并执行
- 失败重试：sleep 后 refire
- 记录日志到 `infra_job_log`

### 7.3 创建/管理 Job

通过 `SchedulerManager`（封装 Quartz）：

```java
schedulerManager.addJob(jobId, handlerName, handlerParam, cronExpression, retryCount, retryInterval);
schedulerManager.updateJob(...);
schedulerManager.deleteJob(jobId);
schedulerManager.triggerJob(jobId);   // 手动触发
schedulerManager.pauseJob(jobId);
schedulerManager.resumeJob(jobId);
```

**通常不直接调用，通过 infra 模块的 `/admin-api/infra/job/*` 接口管理**。

---

## 8. yudao-spring-boot-starter-biz-tenant（多租户，重点）

> 路径：`yudao-framework/yudao-spring-boot-starter-biz-tenant/`

### 8.1 关键类

| 类 | 路径 | 说明 |
|---|---|---|
| `TenantBaseDO` | `tenant/core/db/TenantBaseDO.java:14` | **带租户的 DO 基类**，继承 BaseDO，加 `tenantId` |
| `TenantContextHolder` | `tenant/core/context/TenantContextHolder.java:11` | 用 `TransmittableThreadLocal` 存当前租户 ID |
| `TenantContextWebFilter` | `tenant/core/web/TenantContextWebFilter.java:19` | 从 header 解析 tenant-id，order=-104 |
| `TenantSecurityWebFilter` | `tenant/core/security/TenantSecurityWebFilter.java:35` | 校验租户访问权限，order=-99 |
| `TenantDatabaseInterceptor` | `tenant/core/db/TenantDatabaseInterceptor.java:21` | 实现 `TenantLineHandler`，SQL 自动加 `tenant_id` 条件 |
| `TenantIgnoreAspect` | `tenant/core/aop/TenantIgnoreAspect.java:22` | `@TenantIgnore` 注解切面 |
| `TenantUtils` | `tenant/core/util/TenantUtils.java:15` | `execute(tenantId, runnable)` / `executeIgnore(runnable)` |
| `TenantRedisCacheManager` | `tenant/core/cache/TenantRedisCacheManager.java` | `@Primary`，cache key 自动拼租户前缀 |
| `TenantJobAspect` | `tenant/core/aop/TenantJobAspect.java` | `@TenantJob` 注解切面，定时任务遍历所有租户执行 |

### 8.2 多租户自动发现机制

`TenantDatabaseInterceptor.ignoreTable()`（`:46`）：

```java
public boolean ignoreTable(String tableName) {
    // 1. 全局 ignore（TenantContextHolder.isIgnore()）→ 忽略
    if (TenantContextHolder.isIgnore()) return true;
    // 2. 配置的忽略表（yudao.tenant.ignore-tables）→ 忽略
    if (tenantProperties.getIgnoreTables() != null) {
        if (tenantProperties.getIgnoreTables().contains(tableName)) return true;
    }
    // 3. 通过 TableInfoHelper 检查实体是否继承 TenantBaseDO
    //    继承 → 不忽略（需要加 tenant_id 条件）
    //    不继承 → 忽略
    Class<?> entityClass = getEntityClass(tableName);
    if (entityClass != null) {
        return !TenantBaseDO.class.isAssignableFrom(entityClass);
    }
    // 4. 找不到实体，默认忽略
    return true;
}
```

**含义**：你的 DO **只要继承 `TenantBaseDO`**，所有 SQL 自动加 `WHERE tenant_id = ?` 条件，无需手写。

### 8.3 全链路覆盖

多租户不止拦截 SQL：

| 层 | 实现类 | 行为 |
|---|---|---|
| Web | `TenantContextWebFilter` | 从 header 取 `tenant-id`，存入 `TenantContextHolder` |
| Web 安全 | `TenantSecurityWebFilter` | 校验登录用户有权访问该租户（防越权）；未登录但带 tenant-id 的非忽略 URL 也校验 |
| DB | `TenantDatabaseInterceptor` + `TenantLineInnerInterceptor` | SQL 自动加 `tenant_id` 条件 |
| Cache | `TenantRedisCacheManager` | `@Cacheable` 的 key 自动加 `tenant:1:` 前缀 |
| MQ | `TenantRedisMessageInterceptor` / `TenantRabbitMQMessagePostProcessor` / `TenantRocketMQSendMessageHook` / `TenantKafkaProducerInterceptor` | 发送时注入租户 ID，消费时恢复 |
| Job | `TenantJobAspect` + `@TenantJob` 注解 | 定时任务遍历所有租户分别执行 |

### 8.4 编程式 API

```java
// 在指定租户上下文中执行
TenantUtils.execute(2L, () -> {
    userService.createUser(...);   // 此时所有 SQL 自动加 tenant_id=2
});

// 忽略租户执行（查询所有租户数据）
TenantUtils.executeIgnore(() -> {
    List<AdminUserDO> all = userMapper.selectList(null);  // 不过滤 tenant_id
});
```

### 8.5 关键配置

```yaml
yudao:
  tenant:
    enable: true                                # 总开关
    ignore-urls:                                # 忽略租户编号的 URL（不需要 tenant-id header）
      - /jmreport/*
    ignore-visit-urls:                          # 忽略跨租户访问校验的 URL
      - /admin-api/system/user/profile/**
      - /admin-api/system/auth/**
    ignore-tables:                              # 忽略租户的表（不需要 tenant_id 字段）
      # 默认空，由 TenantBaseDO 自动发现
    ignore-caches:                              # 忽略租户的 Spring Cache（不加租户前缀）
      - user_role_ids
      - permission_menu_ids
      - oauth_client
      - notify_template
      - mail_account
      - mail_template
      - sms_template
      - iot:device
      - iot:thing_model_list
```

---

## 9. yudao-spring-boot-starter-biz-data-permission（数据权限，重点）

> 路径：`yudao-framework/yudao-spring-boot-starter-biz-data-permission/`

### 9.1 核心注解与 SPI

**`@DataPermission`**（`datapermission/core/annotation/DataPermission.java:16`）：

```java
@Target({ElementType.TYPE, ElementType.METHOD})
public @interface DataPermission {
    boolean enable() default true;
    Class<? extends DataPermissionRule>[] includeRules() default {};
    Class<? extends DataPermissionRule>[] excludeRules() default {};
}
```

**`DataPermissionRule`**（SPI 接口，`datapermission/core/rule/DataPermissionRule.java:15`）：

```java
public interface DataPermissionRule {
    Set<String> getTableNames();                              // 生效的表
    Expression getExpression(String tableName, Alias alias);  // WHERE 条件
}
```

### 9.2 实现机制：SQL 重写

`DataPermissionRuleHandler`（`datapermission/core/db/DataPermissionRuleHandler.java:26`）实现 MyBatis-Plus 的 `MultiDataPermissionHandler`：

```java
public Expression getSqlSegment(Table table, Expression where, String mappedStatementId) {
    // 1. 跨租户访问时跳过
    if (skipPermissionCheck()) return null;

    // 2. 从上下文获取 @DataPermission 注解配置（来自 @DataPermission）
    List<DataPermissionRule> rules = ruleFactory.getDataPermissionRule(mappedStatementId);

    Expression allExpression = null;
    for (DataPermissionRule rule : rules) {
        String tableName = MyBatisUtils.getTableName(table);
        if (!rule.getTableNames().contains(tableName)) continue;

        Expression oneExpress = rule.getExpression(tableName, table.getAlias());
        if (oneExpress == null) continue;

        allExpression = allExpression == null
                ? oneExpress
                : new AndExpression(allExpression, oneExpress);
    }
    return allExpression;
}
```

注册时通过 `MyBatisUtils.addInterceptor(interceptor, new DataPermissionInterceptor(handler), 0)` 插入到 `MybatisPlusInterceptor` 首位（必须在分页插件前）。

### 9.3 内置规则：基于部门的数据权限

`DeptDataPermissionRule`（`datapermission/core/rule/dept/DeptDataPermissionRule.java:52`）：

- 通过 `PermissionCommonApi.getDeptDataPermission(userId)` 获取用户的数据权限范围
- 结果缓存到 `LoginUser.context`（避免重复查询）
- 只对 `UserTypeEnum.ADMIN` 生效
- 5 种数据范围（`DataScopeEnum`）：

```java
ALL(1),             // 全部数据权限 → 返回 null（不加条件）
DEPT_CUSTOM(2),     // 指定部门 → WHERE dept_id IN (...)
DEPT_ONLY(3),       // 本部门 → WHERE dept_id = user.deptId
DEPT_AND_CHILD(4),  // 本部门及以下 → WHERE dept_id IN (本部门, 子部门...)
SELF(5);            // 仅本人 → WHERE user_id = userId
```

- 生成的 WHERE 条件：`dept_id IN (...) OR user_id = ?`
- 表字段配置通过 `addDeptColumn()`/`addUserColumn()` 方法，由 `DeptDataPermissionRuleCustomizer` SPI 定制

### 9.4 system 模块的配置

`yudao-module-system/.../framework/datapermission/config/DataPermissionConfiguration.java`：

```java
@Configuration
public class DataPermissionConfiguration {

    @Bean
    public DeptDataPermissionRuleCustomizer sysDeptDataPermissionRuleCustomizer() {
        return rule -> {
            // dept 列：AdminUserDO.dept_id（默认字段名），DeptDO.id（用 id 作为 dept_id）
            rule.addDeptColumn(AdminUserDO.class);              // system_user.dept_id
            rule.addDeptColumn(DeptDO.class, "id");             // system_dept.id
            // user 列：AdminUserDO.id（用 id 作为 user_id）
            rule.addUserColumn(AdminUserDO.class, "id");        // system_user.id
        };
    }
}
```

**含义**：当查询 `system_users` 表时，自动加 `dept_id IN (...) OR id = ?`；当查询 `system_dept` 表时，自动加 `id IN (...)`。

### 9.5 使用方式

**(1) DO 继承 BaseDO（或 TenantBaseDO），表含 `dept_id` 字段**

**(2) 业务模块实现 `DeptDataPermissionRuleCustomizer`，调用 `rule.addDeptColumn()`**

**(3) Service 方法可加 `@DataPermission(enable=false)` 禁用**：

```java
@DataPermission(enable = false)   // 禁用数据权限（如登录时查询用户，避免过滤到自己看不到自己）
public AuthLoginRespVO login(AuthLoginReqVO reqVO) { ... }
```

**(4) 编程式禁用**：

```java
DataPermissionUtils.executeIgnore(() -> {
    // 此代码块内不应用数据权限
    return userMapper.selectList(null);
});
```

---

## 10. 其余 starter 简述

### 10.1 yudao-spring-boot-starter-biz-ip

| 类 | 说明 |
|---|---|
| `AreaUtils` | 从 `area.csv` 加载行政区划树，`getArea(code)` 查询 |
| `IPUtils` | 基于 ip2region 的 IP → 城市查询 |
| `Area` | 区域实体（id/name/type/parent/children） |

无自动配置，纯工具。其他模块直接 `import` 静态方法即可。

### 10.2 yudao-spring-boot-starter-excel

| 类 | 说明 |
|---|---|
| `ExcelUtils` | 核心：`write(response, filename, sheet, head, data)` / `read(file, head)` |
| `DictConvert` | 字典转换器（配合 `@DictFormat`） |
| `AreaConvert` | 区域转换器（依赖 biz-ip） |
| `SelectSheetWriteHandler` | 下拉框 sheet 写入器（配合 `@ExcelColumnSelect`） |
| `ColumnWidthMatchStyleStrategy` | 列宽自适应 |
| `DictFrameworkUtils` | 字典工具（运行时查询字典） |
| `@InDict` / `InDictValidator` | 字典校验注解 |

**典型导出**：

```java
List<UserRespVO> list = ...;
ExcelUtils.write(response, "用户列表.xls", "用户", UserRespVO.class, list);
```

### 10.3 yudao-spring-boot-starter-monitor

- `YudaoTracerAutoConfiguration`：`TraceFilter`，响应头添加 `trace-id`（SkyWalking）
- `YudaoMetricsAutoConfiguration`：Prometheus 指标

### 10.4 yudao-spring-boot-starter-protection

**4 个自动配置**：

| 配置 | 注解 | SPI |
|---|---|---|
| 幂等 | `@Idempotent` | `IdempotentKeyResolver`（Default/User/Expression） |
| 限流 | `@RateLimiter` | `RateLimiterKeyResolver`（Default/User/ClientIp/ServerNode/Expression） |
| API 签名 | `@ApiSignature` | （防重放，Redis SETNX） |
| Lock4j | `@Lock4j` | 失败抛 `LockedException`（423） |

**典型用法**：

```java
@Idempotent(timeout = 10, timeUnit = TimeUnit.SECONDS, message = "请勿重复提交")
@PostMapping("/create")
public CommonResult<Long> create(...) { ... }

@RateLimiter(time = 60, count = 100, keyResolver = UserRateLimiterKeyResolver.class)
@GetMapping("/list")
public CommonResult<...> list(...) { ... }
```

### 10.5 yudao-spring-boot-starter-test

测试基类：

| 基类 | 用途 |
|---|---|
| `BaseDbUnitTest` | 仅 H2 内存 DB 的测试基类 |
| `BaseDbAndRedisUnitTest` | DB + Redis（jedis-mock） |
| `BaseRedisUnitTest` | 仅 Redis |
| `BaseMockitoUnitTest` | 纯 Mockito |
| `AssertUtils` | 断言工具 |
| `RandomUtils` | 随机数据生成（podam 封装） |

### 10.6 yudao-spring-boot-starter-websocket

**核心 SPI**：`WebSocketSessionManager`、`WebSocketMessageListener`

**关键配置**：

```yaml
yudao:
  websocket:
    enable: true
    path: /infra/ws
    sender-type: local        # 可选 local/redis/rocketmq/kafka/rabbitmq
    sender-rocketmq:
      topic: ${spring.application.name}-websocket
    sender-kafka:
      topic: ${spring.application.name}-websocket
```

**多节点广播**：5 种 `WebSocketMessageSender` 实现，通过 MQ 广播到所有节点。

---

## 11. 模块依赖关系

```
yudao-common (基础)
  ├── starter-web (Web 核心)
  │     ├── starter-security (认证 + 操作日志)
  │     │     └── starter-mybatis (DB, provided)
  │     └── starter-protection (provided)
  ├── starter-redis (Redis)
  │     └── starter-mq (消息队列)
  ├── starter-mybatis (DB)
  ├── starter-job (定时)
  ├── starter-biz-ip (IP)
  ├── starter-biz-tenant (多租户, 依赖 security+mybatis+redis+job+mq)
  ├── starter-biz-data-permission (数据权限, 依赖 mybatis, security optional)
  ├── starter-excel (Excel, 依赖 biz-ip optional)
  ├── starter-monitor (监控)
  ├── starter-test (测试, 依赖 mybatis+redis)
  └── starter-websocket (依赖 mq+security provided+tenant provided)
```

---

## 12. 框架提供的扩展点速查（详见 `09-扩展点与SPI.md`）

| 场景 | 扩展点 | 使用方式 |
|---|---|---|
| 跨模块调用 token | `OAuth2TokenCommonApi` | 业务模块实现该接口 |
| 权限/角色/数据权限 | `PermissionCommonApi` | 业务模块实现该接口 |
| 租户校验 | `TenantCommonApi` | 业务模块实现该接口 |
| 字典查询 | `DictDataCommonApi` | 业务模块实现该接口 |
| 操作日志 | `OperateLogCommonApi` | 业务模块实现该接口 |
| API 访问/错误日志 | `ApiAccessLogCommonApi` / `ApiErrorLogCommonApi` | 业务模块实现 |
| 自定义 URL 安全规则 | `AuthorizeRequestsCustomizer` | 继承抽象类，注册 Bean |
| 自定义数据权限规则 | `DataPermissionRule` | 实现接口，注册 Bean |
| 部门数据权限配置 | `DeptDataPermissionRuleCustomizer` | 实现接口，注册 Bean |
| 定时任务 | `JobHandler` | 实现接口，注册 Bean（Bean 名即 handler 名） |
| 幂等 Key 策略 | `IdempotentKeyResolver` | 实现接口，注册 Bean |
| 限流 Key 策略 | `RateLimiterKeyResolver` | 实现接口，注册 Bean |
| MQ 消息消费 | `AbstractRedisStreamMessageListener` / `AbstractRedisChannelMessageListener` | 继承抽象类，注册 Bean |
| WebSocket 消息处理 | `WebSocketMessageListener` | 实现接口，注册 Bean |
| XSS 清理 | `XssCleaner` | 实现接口，注册 Bean |
| 脱敏处理 | `DesensitizationHandler` | 实现接口，配合 `@DesensitizeBy` |
| Excel 下拉框数据 | `ExcelColumnSelectFunction` | 实现接口，配合 `@ExcelColumnSelect` |
