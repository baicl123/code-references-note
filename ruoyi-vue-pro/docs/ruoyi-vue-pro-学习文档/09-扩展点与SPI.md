# 09 - 扩展点与 SPI 速查

> 框架提供的所有可扩展接口，按使用场景分类。**所有结论基于源码**。

## 1. 跨模块 API（最重要的 SPI）

定义在 `yudao-framework/yudao-common/src/main/java/cn/iocoder/yudao/framework/common/biz/`。

### 1.1 system 模块需要实现的 SPI

| SPI 接口 | 实现类 | 必须实现的方法 | 用途 |
|---|---|---|---|
| `OAuth2TokenCommonApi` | `OAuth2TokenApiImpl` | `createAccessToken` / `checkAccessToken` / `removeAccessToken` / `refreshAccessToken` | Token 管理（认证核心） |
| `PermissionCommonApi` | `PermissionApiImpl` | `hasAnyPermissions` / `hasAnyRoles` / `getDeptDataPermission` | 权限校验 + 数据权限 |
| `TenantCommonApi` | `TenantApiImpl` | `getTenantList` / `validTenant` | 租户校验 |
| `DictDataCommonApi` | `DictDataApiImpl` | `getDictDataListByType` / `getDictDataLabel` / `parseDictDataValue` | 字典查询 |
| `OperateLogCommonApi` | `OperateLogApiImpl` | `createOperateLog` / `getOperateLogPage` | 操作日志记录 |

### 1.2 infra 模块需要实现的 SPI

| SPI 接口 | 实现类 | 用途 |
|---|---|---|
| `ApiAccessLogCommonApi` | `ApiAccessLogApiImpl` | API 访问日志记录（framework 的 ApiAccessLogFilter 调用） |
| `ApiErrorLogCommonApi` | `ApiErrorLogApiImpl` | API 错误日志记录（framework 的 GlobalExceptionHandler 调用） |

### 1.3 SPI 调用链路示例（认证）

```
HTTP 请求带 Authorization: Bearer xxx
  → TokenAuthenticationFilter (framework security)
    → OAuth2TokenCommonApi.checkAccessToken(accessToken)   [SPI 调用]
      → OAuth2TokenApiImpl (system)
        → OAuth2TokenServiceImpl.checkAccessToken
          → oauth2AccessTokenRedisDAO.get(accessToken)    [Redis 优先]
          → oauth2AccessTokenMapper.selectByAccessToken   [MySQL 兜底]
        → 返回 OAuth2AccessTokenCheckRespDTO
    → 设入 SecurityContext
```

## 2. Security 相关扩展点

### 2.1 AuthorizeRequestsCustomizer（自定义 URL 权限规则）

**位置**：`yudao-spring-boot-starter-security/.../security/config/AuthorizeRequestsCustomizer.java`

**用法**：业务模块继承该抽象类，注册 Bean。

```java
@Configuration
public class SecurityConfiguration {

    @Bean
    public AuthorizeRequestsCustomizer myAuthorizeRequestsCustomizer() {
        return new AuthorizeRequestsCustomizer() {
            @Override
            public void customize(ExpressionInterceptorUrlRegistry registry) {
                // 放行某些 URL
                registry.requestMatchers(buildAdminApi("/my-module/public/**")).permitAll();
                // 角色限制
                registry.requestMatchers(buildAdminApi("/my-module/admin/**")).hasRole("ADMIN");
            }
        };
    }
}
```

### 2.2 自定义认证逻辑

如果要替换默认的 token 认证（如改成 SSO/JWT），实现 `OAuth2TokenCommonApi`：

```java
@Service
public class MyOAuth2TokenApiImpl implements OAuth2TokenCommonApi {
    @Override
    public OAuth2AccessTokenRespDTO createAccessToken(OAuth2AccessTokenCreateReqDTO reqDTO) {
        // 自己实现 token 生成
    }
    @Override
    public OAuth2AccessTokenCheckRespDTO checkAccessToken(String accessToken) {
        // 自己实现 token 校验（如查 JWT、查 Redis）
    }
    // ...
}
```

然后用 `@Primary` 或排除默认实现即可。

## 3. MyBatis 相关扩展点

### 3.1 BaseDO（DO 基类）

所有 DO 都必须继承 `BaseDO`（普通业务）或 `TenantBaseDO`（多租户业务）。

```java
public class OrderDO extends BaseDO { ... }                  // 普通业务
public class OrderDO extends TenantBaseDO { ... }            // 多租户业务
```

### 3.2 BaseMapperX（Mapper 基类）

所有 Mapper 都必须继承 `BaseMapperX`。

```java
@Mapper
public interface OrderMapper extends BaseMapperX<OrderDO> {
    // 自动获得 selectPage/selectList/insertBatch/selectOneForUpdate 等
}
```

### 3.3 LambdaQueryWrapperX（条件构造器）

```java
default LambdaQueryWrapperX<OrderDO> buildQueryWrapper(OrderPageReqVO reqVO) {
    return new LambdaQueryWrapperX<OrderDO>()
        .eqIfPresent(OrderDO::getStatus, reqVO.getStatus())
        .likeIfPresent(OrderDO::getCustomerName, reqVO.getCustomerName())
        .betweenIfPresent(OrderDO::getCreateTime, reqVO.getCreateTime())
        .orderByDesc(OrderDO::getId);
}
```

### 3.4 类型处理器

| 处理器 | 用法 |
|---|---|
| `EncryptTypeHandler` | `@TableField(typeHandler = EncryptTypeHandler.class)` 字段加密 |
| `JacksonTypeHandler` | MyBatis-Plus 自带，处理任意对象 ↔ JSON |
| `StringListTypeHandler` | `List<String>` ↔ JSON |
| `LongListTypeHandler` | `Set<Long>` / `List<Long>` ↔ JSON |
| `IntegerListTypeHandler` | `List<Integer>` ↔ JSON |
| `LongSetTypeHandler` | `Set<Long>` ↔ JSON |

### 3.5 IdType 自动适配

无需手动配置，`IdTypeEnvironmentPostProcessor` 会根据数据源 URL 自动推断。

但如果用 Oracle/PostgreSQL，DO 上必须加 `@KeySequence("xxx_seq")` 注解。

## 4. 多租户扩展点

### 4.1 @TenantIgnore（DO 级别）

标注在 DO 上，表示该表不区分租户：

```java
@TableName("system_tenant")
@TenantIgnore  // ← 租户表自身不区分租户
public class TenantDO extends BaseDO { ... }
```

### 4.2 @TenantIgnore（方法级别，配合 @TenantIgnoreAspect）

方法上标注 `@TenantIgnore`，临时忽略租户：

```java
@Component
public class JobLogCleanJob implements JobHandler {
    @Override
    @TenantIgnore  // ← 此方法执行时不过滤租户
    public String execute(String param) {
        // 查询所有租户的日志
    }
}
```

### 4.3 TenantUtils（编程式）

```java
// 在指定租户上下文执行
TenantUtils.execute(2L, () -> {
    // 此时 SQL 自动加 WHERE tenant_id = 2
});

// 忽略租户执行
TenantUtils.executeIgnore(() -> {
    // 此时 SQL 不过滤 tenant_id
});
```

### 4.4 @TenantJob（定时任务遍历所有租户）

```java
@Component
public class MyJobHandler implements JobHandler {
    @Override
    @TenantJob  // ← 自动遍历所有租户，每个租户执行一次
    public String execute(String param) {
        // 此时 tenant_id 自动从 1 切换到 2、3...
    }
}
```

### 4.5 配置级忽略

`application.yaml`：

```yaml
yudao:
  tenant:
    ignore-urls:        # URL 级忽略（不校验 tenant-id header）
      - /jmreport/*
    ignore-visit-urls:  # 跨租户访问校验忽略
      - /admin-api/system/user/profile/**
    ignore-tables:      # 表级忽略（不自动加 tenant_id 条件）
      - my_global_table
    ignore-caches:      # Spring Cache 级忽略（cache key 不加租户前缀）
      - my_global_cache
```

## 5. 数据权限扩展点

### 5.1 @DataPermission（注解）

```java
@DataPermission(enable = false)  // 禁用数据权限
public AuthLoginRespVO login(...) { ... }

@DataPermission(includeRules = DeptDataPermissionRule.class)  // 只生效部门规则
public List<OrderDO> listOrders(...) { ... }
```

### 5.2 DataPermissionUtils（编程式）

```java
DataPermissionUtils.executeIgnore(() -> {
    // 此代码块内不应用数据权限
    return userMapper.selectList(null);
});
```

### 5.3 DataPermissionRule（自定义规则）

实现该接口，注册 Bean：

```java
@Component
public class MyDataPermissionRule implements DataPermissionRule {

    @Override
    public Set<String> getTableNames() {
        return Set.of("order_order");  // 只对 order_order 表生效
    }

    @Override
    public Expression getExpression(String tableName, Alias tableAlias) {
        // 返回 WHERE 条件（JSqlParser 的 Expression 对象）
        // 例如：amount > 1000
        return new GreaterThan(new Column(tableAlias, "amount"), new LongValue(1000));
    }
}
```

### 5.4 DeptDataPermissionRuleCustomizer（部门数据权限配置）

业务模块实现该接口，注册 Bean：

```java
@Bean
public DeptDataPermissionRuleCustomizer orderDeptDataPermissionRuleCustomizer() {
    return rule -> {
        rule.addDeptColumn(OrderDO.class);           // order_order.dept_id（默认字段名）
        rule.addUserColumn(OrderDO.class, "id");     // order_order.id（用 id 作为 user_id）
    };
}
```

## 6. Web 相关扩展点

### 6.1 自定义全局异常处理

实现 `@RestControllerAdvice`，会自动被 `GlobalExceptionHandler` 协调（实际上 Spring 自动调用）：

```java
@RestControllerAdvice
public class MyExceptionHandler {
    @ExceptionHandler(MyBusinessException.class)
    public CommonResult<?> handleMyBusinessException(MyBusinessException ex) {
        return CommonResult.error(ex.getCode(), ex.getMessage());
    }
}
```

### 6.2 @PermitAll（免登录）

```java
@PostMapping("/login")
@PermitAll  // ← 不需要登录即可访问
public CommonResult<AuthLoginRespVO> login(...) { ... }
```

框架启动时会扫描所有 `@PermitAll` 方法，自动收集到 permit-all 列表。

### 6.3 @PreAuthorize（权限校验）

```java
@PreAuthorize("@ss.hasPermission('system:user:create')")
public CommonResult<Long> createUser(...) { ... }

@PreAuthorize("@ss.hasRole('super_admin')")
public CommonResult<?> someAdminApi() { ... }

@PreAuthorize("@ss.hasScope('read')")
public CommonResult<?> someApiRequiringReadScope() { ... }
```

`@ss` 是 `SecurityFrameworkService` 的 Bean 名。

### 6.4 @ApiAccessLog（标注操作类型）

```java
@ApiAccessLog(OperateTypeEnum.EXPORT)  // ← 标注后 ApiAccessLogFilter 会记录为 EXPORT 操作
@GetMapping("/export-excel")
public void exportExcel(...) { ... }
```

### 6.5 @ApiEncrypt（API 加密）

```java
@ApiEncrypt  // ← 请求 body 自动解密，响应 body 自动加密
@PostMapping("/sensitive-data")
public CommonResult<SensitiveData> getSensitiveData(...) { ... }
```

### 6.6 @ApiSignature（API 签名）

```java
@ApiSignature  // ← 校验请求签名（防篡改 + 防重放）
@PostMapping("/important-action")
public CommonResult<?> doImportantAction(...) { ... }
```

### 6.7 自定义 Filter

如果需要全局 Filter，继承适当基类并注册：

```java
@Component
public class MyFilter implements Filter {
    @Override
    public void doFilter(ServletRequest req, ServletResponse resp, FilterChain chain) {
        // 业务
        chain.doFilter(req, resp);
    }
}
```

注意 Filter 顺序：参考 `WebFilterOrderEnum`，避免与框架 Filter 冲突。

### 6.8 自定义拦截器

```java
@Component
public class MyInterceptor implements HandlerInterceptor {
    @Override
    public boolean preHandle(HttpServletRequest req, HttpServletResponse resp, Object handler) {
        // 业务
        return true;
    }
}

@Configuration
public class MyWebMvcConfig implements WebMvcConfigurer {
    @Resource
    private MyInterceptor myInterceptor;
    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(myInterceptor).addPathPatterns("/admin-api/my-module/**");
    }
}
```

## 7. 消息队列扩展点

### 7.1 AbstractRedisStreamMessageListener（Stream 消费者）

```java
@Component
public class MyConsumer extends AbstractRedisStreamMessageListener<MyMessage> {
    @Override
    public void onMessage(MyMessage message) {
        // 业务处理
    }
}
```

### 7.2 AbstractRedisChannelMessageListener（Pub-Sub 消费者）

```java
@Component
public class MyConsumer extends AbstractRedisChannelMessageListener<MyMessage> {
    @Override
    public void onMessage(MyMessage message) {
        // 业务处理
    }
}
```

### 7.3 RedisMessageInterceptor（消息拦截器）

```java
@Component
public class MyMessageInterceptor implements RedisMessageInterceptor {
    @Override
    public void sendMessageBefore(AbstractRedisMessage message) {
        // 发送前处理
    }
    @Override
    public void sendMessageAfter(AbstractRedisMessage message) {
        // 发送后处理
    }
    @Override
    public void consumeMessageBefore(AbstractRedisMessage message) {
        // 消费前处理
    }
    @Override
    public void consumeMessageAfter(AbstractRedisMessage message) {
        // 消费后处理
    }
}
```

> framework 内置的 `TenantRedisMessageInterceptor` 就是这么实现的。

## 8. 定时任务扩展点

### 8.1 JobHandler（最核心）

```java
@Component
public class MyJobHandler implements JobHandler {
    @Override
    public String execute(String param) throws Exception {
        // param 来自 JobDO.handlerParam
        // 返回值会记录到 JobLogDO.result
        return "执行成功";
    }
}
```

Bean 名（首字母小写）就是 `JobDO.handlerName` 的值。

### 8.2 注解组合

| 注解 | 作用 |
|---|---|
| `@TenantJob` | 自动遍历所有租户，每个租户执行一次 |
| `@TenantIgnore` | 忽略租户上下文（查询所有租户数据） |
| `@DisallowConcurrentExecution` | 不并发执行（Quartz 注解，已内置） |
| `@PersistJobDataAfterExecution` | 执行后持久化 JobDataMap（Quartz 注解，已内置） |

## 9. 服务保障扩展点

### 9.1 IdempotentKeyResolver（幂等 Key 策略）

```java
@Component
public class MyIdempotentKeyResolver implements IdempotentKeyResolver {
    @Override
    public String resolver(JoinPoint joinPoint, Idempotent idempotent) {
        // 返回幂等 key
        return "my-key-" + System.currentTimeMillis();
    }
}
```

内置实现：`DefaultIdempotentKeyResolver` / `UserIdempotentKeyResolver` / `ExpressionIdempotentKeyResolver`。

### 9.2 RateLimiterKeyResolver（限流 Key 策略）

```java
@Component
public class MyRateLimiterKeyResolver implements RateLimiterKeyResolver {
    @Override
    public String resolver(JoinPoint joinPoint, RateLimiter rateLimiter) {
        // 返回限流 key
    }
}
```

内置实现：`DefaultRateLimiterKeyResolver` / `UserRateLimiterKeyResolver` / `ClientIpRateLimiterKeyResolver` / `ServerNodeRateLimiterKeyResolver` / `ExpressionRateLimiterKeyResolver`。

### 9.3 @Idempotent / @RateLimiter / @ApiSignature / @Lock4j

| 注解 | 用途 |
|---|---|
| `@Idempotent(timeout = 10, message = "请勿重复提交")` | 幂等 |
| `@RateLimiter(time = 60, count = 100, keyResolver = UserRateLimiterKeyResolver.class)` | 限流 |
| `@ApiSignature` | API 签名（防重放） |
| `@Lock4j(keys = {"#orderId"}, expire = 30000, acquireTimeout = 3000)` | 分布式锁 |

## 10. Excel 扩展点

### 10.1 ExcelColumnSelectFunction（下拉框数据）

```java
@Component
public class MySelectFunction implements ExcelColumnSelectFunction {
    @Override
    public String getName() {
        return "my_select";  // 在 @ExcelColumnSelect(functionName = "my_select") 中引用
    }
    @Override
    public List<String> getOptions() {
        return List.of("选项1", "选项2", "选项3");
    }
}
```

### 10.2 自定义 Converter

```java
public class MyConvert implements Converter<Object> {
    @Override
    public Class<?> supportJavaTypeKey() {
        return Object.class;
    }
    // ...
}

// 使用：
@ExcelProperty(converter = MyConvert.class)
private String status;
```

## 11. WebSocket 扩展点

### 11.1 WebSocketMessageListener（消息处理器）

```java
@Component
public class MyWebSocketMessageListener implements WebSocketMessageListener<MyMessage> {

    @Override
    public String getType() {
        return "my-message";  // 消息类型标识
    }

    @Override
    public void onMessage(WebSocketSession session, MyMessage message) {
        // 处理客户端发来的消息
        // 可通过 webSocketSessionManager.sendMessage() 回复
    }
}
```

### 11.2 WebSocketSessionManager（Session 管理）

framework 提供的接口，业务可注入使用：

```java
@Resource
private WebSocketSessionManager webSocketSessionManager;

public void someMethod() {
    List<WebSocketSession> sessions = webSocketSessionManager.getSessionList(UserTypeEnum.ADMIN.getValue());
    // 获取所有在线的管理员 Session
}
```

## 12. 操作日志扩展点

### 12.1 @LogRecord（基于 mzt-biz-log）

```java
@LogRecord(
    type = "ORDER",
    subType = "create",
    bizNo = "{{#order.no}}",
    success = "创建了订单 {{#order.no}}，金额 {{#order.amount}}",
    fail = "创建订单 {{#order.no}} 失败",
    detail = "{{#order}}"
)
public Long createOrder(OrderSaveReqVO reqVO) {
    // ...
}
```

mzt-biz-log 会用 SpEL 解析 `{{#order.no}}`，自动写入 `system_operate_log` 表。

### 12.2 OperateLogApi（手动记录）

```java
@Resource
private OperateLogApi operateLogApi;

public void someAction() {
    OperateLogCreateReqDTO log = new OperateLogCreateReqDTO();
    log.setType("ORDER");
    log.setBizNo("ORD001");
    log.setAction("manual action");
    operateLogApi.createOperateLog(log);
}
```

## 13. 文件存储扩展点

### 13.1 自定义 FileClient

如果要支持新的存储方式（如阿里云 OSS 直传），实现 `FileClient` 接口或继承 `AbstractFileClient`：

```java
public class MyFileClient extends AbstractFileClient<MyFileClientConfig> {

    public MyFileClient(Long id, MyFileClientConfig config) {
        super(id, config);
    }

    @Override
    protected void doInit() {
        // 初始化客户端
    }

    @Override
    public String upload(byte[] content, String path, String type) {
        // 上传实现
        return "https://...";
    }

    @Override
    public void delete(String path) {
        // 删除实现
    }

    @Override
    public byte[] getContent(String path) {
        // 下载实现
    }
}
```

然后在 `FileStorageEnum` 中注册。

## 14. 监控扩展点

### 14.1 自定义 TraceFilter

继承 `TraceFilter` 或实现 `Filter`，加入 `trace-id` 响应头：

```java
@Component
public class MyTraceFilter extends TraceFilter {
    @Override
    protected void doFilterInternal(...) {
        // 业务
        super.doFilterInternal(req, resp, chain);
    }
}
```

### 14.2 自定义 Prometheus 指标

```java
@Component
public class MyMetrics {
    private final Counter orderCounter = Counter.builder("order_created_total")
        .description("Total orders created")
        .register(meterRegistry);

    public void recordOrder() {
        orderCounter.increment();
    }
}
```

## 15. 扩展点速查表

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
| DO 多租户 | `TenantBaseDO` | DO 继承该类 |
| DO 不区分租户 | `@TenantIgnore` | DO 上标注 |
| 方法忽略多租户 | `@TenantIgnore` | 方法上标注 |
| 编程式切换租户 | `TenantUtils.execute(tenantId, runnable)` | 直接调用 |
| 编程式忽略租户 | `TenantUtils.executeIgnore(runnable)` | 直接调用 |
| 定时任务遍历所有租户 | `@TenantJob` | JobHandler 方法上标注 |
| 禁用数据权限 | `@DataPermission(enable=false)` | Service 方法上标注 |
| 编程式禁用数据权限 | `DataPermissionUtils.executeIgnore(runnable)` | 直接调用 |
| Mapper 增强 | `BaseMapperX<T>` | Mapper 继承该类 |
| 条件构造 | `LambdaQueryWrapperX<T>` | 用 `xxxIfPresent` 方法 |
| 字段加密 | `EncryptTypeHandler` | `@TableField(typeHandler = EncryptTypeHandler.class)` |
| JSON 字段 | `JacksonTypeHandler` / `LongListTypeHandler` 等 | 同上 |
| 自定义异常 | `ServiceException` | `throw exception(ErrorCode)` |
| 免登录接口 | `@PermitAll` | Controller 方法上标注 |
| 权限校验 | `@PreAuthorize("@ss.hasPermission('xxx')")` | Controller 方法上标注 |
| API 操作类型 | `@ApiAccessLog(OperateTypeEnum.XXX)` | Controller 方法上标注 |
| API 加密 | `@ApiEncrypt` | Controller 方法上标注 |
| API 签名 | `@ApiSignature` | Controller 方法上标注 |
| 幂等 | `@Idempotent` | Controller 方法上标注 |
| 限流 | `@RateLimiter` | Controller 方法上标注 |
| 分布式锁 | `@Lock4j` | Service 方法上标注 |
| 定时任务 | `JobHandler` | 实现接口，注册 Bean |
| MQ Stream 消费 | `AbstractRedisStreamMessageListener<T>` | 继承抽象类，注册 Bean |
| MQ Pub-Sub 消费 | `AbstractRedisChannelMessageListener<T>` | 继承抽象类，注册 Bean |
| MQ 消息拦截 | `RedisMessageInterceptor` | 实现接口，注册 Bean |
| WebSocket 消息处理 | `WebSocketMessageListener<T>` | 实现接口，注册 Bean |
| Excel 下拉框 | `ExcelColumnSelectFunction` | 实现接口，注册 Bean |
| 操作日志（注解） | `@LogRecord` | Service 方法上标注 |
| 文件存储 | `FileClient` | 实现接口，注册到 `FileStorageEnum` |
