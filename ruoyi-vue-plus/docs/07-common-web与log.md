# 07 - common-web 与 log

> 本章解答：全局异常怎么处理？XSS 怎么防护？CORS 怎么配置？操作日志怎么记录？

## 1. ruoyi-common-web

### 1.1 模块依赖

```xml
<dependency><artifactId>ruoyi-common-json</artifactId></dependency>
<dependency>
    <artifactId>spring-boot-starter-web</artifactId>
    <exclusions>
        <exclusion><artifactId>spring-boot-starter-tomcat</artifactId></exclusions>
    </exclusions>
</dependency>
<dependency><artifactId>spring-boot-starter-jetty</artifactId></dependency>     <!-- 用 Jetty -->
<dependency><artifactId>spring-boot-starter-actuator</artifactId></dependency>
<dependency><artifactId>hutool-captcha</artifactId></dependency>                <!-- 验证码 -->
<dependency><artifactId>hutool-crypto</artifactId></dependency>
```

### 1.2 BaseController

源码路径：`ruoyi-common-web/src/main/java/org/dromara/common/web/core/BaseController.java

```java
public class BaseController {
    protected R<Void> toAjax(int rows) {
        return rows > 0 ? R.ok() : R.fail();
    }
    protected R<Void> toAjax(boolean result) {
        return result ? R.ok() : R.fail();
    }
    public String redirect(String url) {
        return StringUtils.format("redirect:{}", url);
    }
}
```

简洁的基类，提供影响行数 → `R` 响应的转换。

### 1.3 GlobalExceptionHandler（全局异常处理）

源码路径：`ruoyi-common-web/src/main/java/org/dromara/common/web/handler/GlobalExceptionHandler.java

```java
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(ServiceException.class)
    public R<Void> handleServiceException(ServiceException e, HttpServletRequest request) {
        Integer code = e.getCode();
        return ObjectUtil.isNotNull(code) ? R.fail(code, e.getMessage()) : R.fail(e.getMessage());
    }

    @ExceptionHandler(NotLoginException.class)
    public R<Void> handleNotLoginException(NotLoginException e, HttpServletRequest request) {
        // 复用 SaTokenExceptionHandler 的逻辑
    }

    // 运行时异常生成 8 位错误编号
    @ExceptionHandler(RuntimeException.class)
    public R<Void> handleRuntimeException(RuntimeException e, HttpServletRequest request) {
        String errorId = RandomUtil.randomNumbers(8);
        log.error("请求地址'{}',发生未知异常, 错误编号: {}", requestURI, errorId, e);
        return R.fail("发生未知异常，请联系管理员 [错误编号: " + errorId + "]");
    }

    // 多种校验异常
    @ExceptionHandler(BindException.class)
    @ExceptionHandler(ConstraintViolationException.class)
    @ExceptionHandler(MethodArgumentNotValidException.class)
    @ExceptionHandler(HandlerMethodValidationException.class)
    public R<Void> handleValidException(Exception e) {
        // 统一提取 defaultMessage 用 ", " 拼接返回
    }
}
```

**亮点**：
- 运行时异常生成 **8 位错误编号**，方便用户上报后快速定位日志
- SSE 连接异常静默处理，避免浏览器关闭刷屏
- 校验异常统一提取 `defaultMessage` 用 `, ` 拼接返回

### 1.4 ResourcesConfig（Web 配置总入口）

源码路径：`ruoyi-common-web/src/main/java/org/dromara/common/web/config/ResourcesConfig.java

```java
@AutoConfiguration
@EnableConfigurationProperties(CorsProperties.class)
public class ResourcesConfig implements WebMvcConfigurer {

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(new PlusWebInvokeTimeInterceptor());   // 请求耗时统计
    }

    @Override
    public void addFormatters(FormatterRegistry registry) {
        // 全局 String -> Date / LocalDateTime 转换
        registry.addConverter(String.class, Date.class, source -> ...);
        registry.addConverter(String.class, LocalDateTime.class, source -> ...);
    }

    @Bean
    public CorsFilter corsFilter(CorsProperties corsProperties) { ... }

    @Bean
    public GlobalExceptionHandler globalExceptionHandler() { ... }

    @Bean
    public ResponseEnhancementAdvice responseEnhancementAdvice(JsonValueEnhancer jsonValueEnhancer) {
        return new ResponseEnhancementAdvice(jsonValueEnhancer);
    }
}
```

### 1.5 XssFilter + XssHttpServletRequestWrapper

**XssFilter**：
- 排除 GET/DELETE（无请求体）
- 支持配置 `xss.excludeUrls` 排除路径
- 命中排除则直接放行，否则用 `XssHttpServletRequestWrapper` 包装

**XssHttpServletRequestWrapper**：
- `getParameter` / `getParameterMap` / `getParameterValues` —— 用 `HtmlUtil.cleanHtmlTag(value).trim()` 清洗
- `getInputStream` —— **仅对 JSON 请求体清洗**

### 1.6 RepeatableFilter + RepeatedlyRequestWrapper（请求体可重复读）

**`RepeatableFilter`** 仅对 JSON 请求包装：

```java
if (request instanceof HttpServletRequest
    && StringUtils.startsWithIgnoreCase(request.getContentType(), 
        MediaType.APPLICATION_JSON_VALUE)) {
    requestWrapper = new RepeatedlyRequestWrapper((HttpServletRequest) request, response);
}
```

**`RepeatedlyRequestWrapper`** 在构造时**一次性读完请求体到 `byte[] body`**，后续每次 `getInputStream` 都返回新的 `ByteArrayInputStream`。

**用途**：日志记录、防重提交、签名验签等场景需要多次读取请求体。

### 1.7 PlusWebInvokeTimeInterceptor（请求耗时统计）

源码路径：`ruoyi-common-web/src/main/java/org/dromara/common/web/interceptor/PlusWebInvokeTimeInterceptor.java

```java
@Override
public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
    String url = request.getMethod() + " " + request.getRequestURI();
    if (isJsonRequest(request)) {
        String jsonParam = "";
        if (request instanceof RepeatedlyRequestWrapper) {
            jsonParam = IoUtil.read(request.getReader());
            if (StringUtils.isNotBlank(jsonParam)) {
                jsonParam = sanitizeJsonParam(jsonParam);   // JSON 脱敏
            }
        }
        log.info("[PLUS]开始请求 => URL[{}],参数类型[json],参数:[{}]", url, limit(jsonParam));
    } else {
        // 移除 EXCLUDE_PROPERTIES 中的敏感字段（password 等）
        MapUtil.removeAny(map, SystemConstants.EXCLUDE_PROPERTIES);
        ...
    }
    StopWatch stopWatch = new StopWatch();
    KEY_CACHE.set(stopWatch);
    stopWatch.start();
    return true;
}

@Override
public void afterCompletion(...) {
    StopWatch stopWatch = KEY_CACHE.get();
    if (ObjectUtil.isNotNull(stopWatch)) {
        stopWatch.stop();
        log.info("[PLUS]结束请求 => URL[{}],耗时:[{}]毫秒", ..., stopWatch.getDuration().toMillis());
        KEY_CACHE.remove();
    }
}
```

**特点**：
- `MAX_PARAM_LOG_LENGTH = 4000`，超长参数截断
- JSON 参数通过 `JsonUtils.removeFields(rootNode, SystemConstants.EXCLUDE_PROPERTIES)` 删除敏感字段

### 1.8 I18nLocaleResolver（国际化解析器）

```java
public class I18nLocaleResolver implements LocaleResolver {
    @Override
    public Locale resolveLocale(HttpServletRequest httpServletRequest) {
        String language = httpServletRequest.getHeader("content-language");
        Locale locale = Locale.getDefault();
        if (language != null && !language.isEmpty()) {
            locale = Locale.forLanguageTag(language.replace('_', '-'));
        }
        return locale;
    }
}
```

前端通过 `Content-Language: en-US` 请求头切换语言。

### 1.9 CaptchaConfig + WaveAndCircleCaptcha（验证码）

**CaptchaProperties**：

```yaml
captcha:
  enable: true
  type: math         # math 数学计算 / char 字符
  numberLength: 1
  charLength: 4
```

**WaveAndCircleCaptcha** 继承 Hutool `AbstractCaptcha`，自定义图片渲染：
- 抗锯齿
- 圆形干扰
- 平滑波浪线（正弦函数）
- shearX / shearY 扭曲

### 1.10 ResponseEnhancementAdvice（响应增强）

```java
@RestControllerAdvice
@RequiredArgsConstructor
public class ResponseEnhancementAdvice implements ResponseBodyAdvice<Object> {
    private final JsonValueEnhancer jsonValueEnhancer;

    @Override
    public boolean supports(...) {
        return jsonValueEnhancer.supports(converterType);
    }

    @Override
    public Object beforeBodyWrite(Object body, ...) {
        if (!selectedContentType.isCompatibleWith(MediaType.APPLICATION_JSON)) {
            return body;
        }
        return jsonValueEnhancer.enhance(body);   // 字段翻译、脱敏等
    }
}
```

对接 `ruoyi-common-json` 的 `JsonValueEnhancer`，做响应字段翻译（如字典值翻译、敏感字段脱敏）。

### 1.11 CORS 配置

```yaml
web:
  cors:
    allow-credentials: true
    allowed-origin-patterns:
      - "*"
    allowed-headers:
      - "*"
    allowed-methods:
      - "*"
    max-age: 1800
```

## 2. ruoyi-common-log

### 2.1 @Log 注解

源码路径：`ruoyi-common-log/src/main/java/org/dromara/common/log/annotation/Log.java

```java
@Target({ElementType.PARAMETER, ElementType.METHOD})
@Retention(RetentionPolicy.RUNTIME)
public @interface Log {
    String title() default "";                                  // 模块名
    BusinessType businessType() default BusinessType.OTHER;     // 业务类型
    OperatorType operatorType() default OperatorType.MANAGE;    // 操作人类别
    boolean isSaveRequestData() default true;                   // 是否保存请求参数
    boolean isSaveResponseData() default true;                  // 是否保存响应参数
    String[] excludeParamNames() default {};                    // 排除参数字段
}
```

### 2.2 三个枚举

**BusinessType**：`OTHER / INSERT / UPDATE / DELETE / GRANT / EXPORT / IMPORT / FORCE / GENCODE / CLEAN`

**BusinessStatus**：`SUCCESS / FAIL`

**OperatorType**：`OTHER / MANAGE / MOBILE`

### 2.3 LogAspect（AOP 切面）

源码路径：`ruoyi-common-log/src/main/java/org/dromara/common/log/aspect/LogAspect.java

```java
@Slf4j
@Aspect
@AutoConfiguration
public class LogAspect {

    private static final int MAX_URL_LENGTH = 255;
    private static final int MAX_CLIENT_KEY_LENGTH = 32;
    private static final int MAX_CONTENT_LENGTH = 3800;

    @Around(value = "@annotation(controllerLog)")
    public Object doAround(ProceedingJoinPoint joinPoint, Log controllerLog) throws Throwable {
        StopWatch stopWatch = new StopWatch();
        stopWatch.start();
        try {
            Object jsonResult = joinPoint.proceed();
            handleLog(joinPoint, controllerLog, null, jsonResult, stopWatch);
            return jsonResult;
        } catch (Exception e) {
            handleLog(joinPoint, controllerLog, e, null, stopWatch);
            throw e;
        }
    }

    protected void handleLog(JoinPoint joinPoint, Log controllerLog, Exception e, 
            Object jsonResult, StopWatch stopWatch) {
        try {
            OperLogEvent operLog = new OperLogEvent();
            operLog.setStatus(BusinessStatus.SUCCESS.ordinal());
            HttpServletRequest request = ServletUtils.getRequest();
            operLog.setOperIp(ServletUtils.getClientIP());
            operLog.setOperUrl(limit(request.getRequestURI(), MAX_URL_LENGTH));
            operLog.setClientKey(limit(request.getHeader(LoginHelper.CLIENT_KEY), MAX_CLIENT_KEY_LENGTH));

            LoginUser loginUser = LoginHelper.getLoginUser();
            if (ObjectUtil.isNotNull(loginUser)) {
                operLog.setOperName(loginUser.getUsername());
                operLog.setUserId(loginUser.getUserId());
                operLog.setDeptId(loginUser.getDeptId());
                operLog.setDeptName(loginUser.getDeptName());
                operLog.setDeviceType(loginUser.getDeviceType());
                operLog.setBrowser(loginUser.getBrowser());
                operLog.setOs(loginUser.getOs());
            }

            if (e != null) {
                operLog.setStatus(BusinessStatus.FAIL.ordinal());
                operLog.setErrorMsg(limit(e.getMessage(), MAX_CONTENT_LENGTH));
            }

            operLog.setMethod(className + "." + methodName + "()");
            operLog.setRequestMethod(request.getMethod());

            getControllerMethodDescription(joinPoint, controllerLog, operLog, jsonResult);

            stopWatch.stop();
            operLog.setCostTime(stopWatch.getDuration().toMillis());

            // ★ 关键：不直接入库，通过 Spring Event 解耦
            SpringUtils.context().publishEvent(operLog);
        } catch (Exception exp) {
            log.error("记录操作日志异常", exp);
        }
    }
}
```

**字段长度限制**：
- URL: 255
- clientKey: 32
- 参数/响应/错误: 3800

### 2.4 OperLogEvent（操作日志事件）

23 个字段：`operId / title / businessType / businessTypes / method / requestMethod / operatorType / operName / userId / deptId / deptName / clientKey / deviceType / browser / os / operUrl / operIp / operLocation / operParam / jsonResult / status / errorMsg / operTime / costTime`

### 2.5 异步监听器（位于 ruoyi-system 模块）

⚠️ **重要**：log 模块只发布事件，不包含监听器。监听器位于业务模块。

**SysOperLogServiceImpl**（操作日志监听器）：

```java
@Service
public class SysOperLogServiceImpl implements ISysOperLogService {

    @Async                          // ★ 异步执行
    @EventListener                  // 监听 OperLogEvent
    public void recordOper(OperLogEvent operLogEvent) {
        SysOperLogBo operLog = MapstructUtils.convert(operLogEvent, SysOperLogBo.class);
        // 远程查询操作地点（IP 反查地理位置）
        operLog.setOperLocation(AddressUtils.getRealAddressByIP(operLog.getOperIp()));
        insertOperlog(operLog);
    }
}
```

**SysLoginInfoServiceImpl**（登录日志监听器）：

```java
@Service
public class SysLoginInfoServiceImpl implements ISysLoginInfoService {

    @Async
    @EventListener
    public void recordLoginInfo(LoginInfoEvent loginInfoEvent) {
        HttpServletRequest request = loginInfoEvent.getRequest();
        UserAgent userAgent = UserAgentUtil.parse(request.getHeader("User-Agent"));
        String ip = ServletUtils.getClientIP(request);
        String clientId = request.getHeader(LoginHelper.CLIENT_KEY);
        SysClientVo client = clientService.queryByClientId(clientId);
        String address = AddressUtils.getRealAddressByIP(ip);

        SysLoginInfoBo loginInfo = new SysLoginInfoBo();
        loginInfo.setUserName(loginInfoEvent.getUsername());
        loginInfo.setClientKey(client.getClientKey());
        loginInfo.setDeviceType(client.getDeviceType());
        loginInfo.setIpaddr(ip);
        loginInfo.setLoginLocation(address);
        loginInfo.setBrowser(userAgent.getBrowser().getName());
        loginInfo.setOs(userAgent.getOs().getName());
        loginInfo.setMsg(loginInfoEvent.getMessage());
        // ...
        insertLoginInfo(loginInfo);
    }
}
```

### 2.6 完整异步日志流程

```
1. Controller 方法标注 @Log
2. LogAspect @Around 拦截
   ├── 执行业务方法
   ├── 组装 OperLogEvent
   └── SpringUtils.context().publishEvent(operLogEvent)  —— 同步发布
3. Spring 事件机制路由到 @EventListener 方法
4. @Async 让监听器在独立线程池执行（不阻塞主请求）
5. MapstructUtils.convert(event, SysOperLogBo.class)  —— 自动转换
6. AddressUtils.getRealAddressByIP(ip)  —— IP 反查地址
7. operLogMapper.insert(...)  —— MyBatis-Plus 入库
```

**设计好处**：
- **业务方法与日志解耦**：日志失败不影响业务
- **异步不阻塞**：`@Async` 让日志写入在独立线程，主请求立即返回
- **可插拔**：监听器在业务模块，若不需要日志功能可不引入 system 模块

### 2.7 @Log 使用示例

```java
@SaCheckPermission("system:user:add")
@Log(title = "用户管理", businessType = BusinessType.INSERT)   // ★ 操作日志
@RepeatSubmit()
@PostMapping
public R<Void> add(@Validated @RequestBody SysUserBo user) {
    // ...
    return toAjax(userService.insertUser(user));
}

@SaCheckPermission("system:user:edit")
@Log(title = "用户管理", businessType = BusinessType.UPDATE)
@RepeatSubmit()
@PutMapping
public R<Void> edit(@Validated @RequestBody SysUserBo user) {
    // ...
}

@SaCheckPermission("system:user:export")
@Log(title = "用户管理", businessType = BusinessType.EXPORT)
@PostMapping("/export")
public void export(SysUserBo user, HttpServletResponse response) {
    // ...
}
```

### 2.8 注解组合（"四件套"）

| 操作类型 | 注解组合 |
|---------|---------|
| 查询列表 | `@SaCheckPermission("xxx:list")` + `@GetMapping("/list")` |
| 查询详情 | `@SaCheckPermission("xxx:query")` + `@GetMapping("/{id}")` |
| 导出 | `@SaCheckPermission("xxx:export")` + `@Log(businessType=EXPORT)` + `@PostMapping("/export")` |
| 新增 | `@SaCheckPermission("xxx:add")` + `@Log(businessType=INSERT)` + `@RepeatSubmit()` + `@PostMapping` |
| 修改 | `@SaCheckPermission("xxx:edit")` + `@Log(businessType=UPDATE)` + `@RepeatSubmit()` + `@PutMapping` |
| 删除 | `@SaCheckPermission("xxx:remove")` + `@Log(businessType=DELETE)` + `@DeleteMapping("/{ids}")` |
| 状态切换 | `@SaCheckPermission("xxx:edit")` + `@Log(businessType=UPDATE)` + `@PutMapping("/changeStatus")` |

## 3. 下一步

→ 进入 [08-system业务模块](./08-system业务模块.md)
