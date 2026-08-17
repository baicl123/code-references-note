# 03 - common-core 核心模块

> 本章解答：统一响应怎么写？分页怎么处理？异常怎么抛？工具类怎么设计？common-core 是整个项目的"宪法层"。

## 1. 模块定位

`ruoyi-common-core` 是**最底层的地基模块**，被所有其他 common 子模块和业务模块依赖。

**依赖关系**：
```
ruoyi-common-core（不依赖任何 common 子模块）
    ↑
所有其他模块
```

**核心内容**：
- 统一响应对象 `R<T>`
- 分页结果 `PageResult<T>`
- 异常体系（`ServiceException` + `BaseException`）
- 工具类（`StringUtils`、`DateUtils`、`SpringUtils`、`ServletUtils` 等）
- 常量（`Constants`、`SystemConstants`、`GlobalConstants`、`CacheNames`、`HttpStatus`）
- 枚举（`LoginType`、`UserType`、`BusinessStatusEnum` 等）
- SPI 接口（`DictService`、`PermissionService`）
- 校验注解（`@Xss`、`@EnumPattern`、`@DictPattern`）
- 自定义校验分组（`AddGroup`、`EditGroup`、`QueryGroup`）

## 2. 统一响应对象 R<T>

源码路径：`ruoyi-common-core/src/main/java/org/dromara/common/core/domain/R.java`

### 2.1 设计

```java
@Data
@NoArgsConstructor
public class R<T> implements Serializable {
    private int code;       // 响应状态码
    private String msg;     // 响应提示信息
    private T data;         // 响应业务数据
}
```

只有三个字段，通过**静态工厂方法**创建实例：

```java
// 成功
R.ok()                          // code=200, msg="操作成功"
R.ok("保存成功")                 // 自定义消息
R.ok(data)                      // 携带数据
R.ok("保存成功", data)           // 自定义消息 + 数据
R.data(data)                    // 等同于 R.ok(data)

// 失败
R.fail()                        // code=500, msg="操作失败"
R.fail("用户不存在")              // 自定义消息
R.fail(401, "未授权")            // 自定义 code + 消息
R.fail(data)                    // 携带数据
R.fail("用户 {} 不存在", id)     // 支持 {} 占位符

// 警告（HTTP 200 但 code=601）
R.warn("默认部门,不允许删除")
R.warn("msg", data)
```

### 2.2 业务码体系

源码路径：`ruoyi-common-core/src/main/java/org/dromara/common/core/constant/HttpStatus.java`

```java
public interface HttpStatus {
    int SUCCESS = 200;       // 操作成功
    int CREATED = 201;
    int ACCEPTED = 202;
    int NO_CONTENT = 204;
    int BAD_REQUEST = 400;
    int UNAUTHORIZED = 401;
    int FORBIDDEN = 403;
    int NOT_FOUND = 404;
    int ERROR = 500;         // 系统内部错误
    int NOT_IMPLEMENTED = 501;
    int WARN = 601;          // 系统警告消息（自定义）
}
```

⚠️ 注意：`HttpStatus.WARN = 601` 是项目自定义的"非 4xx/5xx 但需要提示"的警告码，与 HTTP 标准 601 无关。

### 2.3 判定方法

```java
public static <T> Boolean isSuccess(R<T> ret) {
    return ret != null && SUCCESS == ret.getCode();
}
public static <T> Boolean isError(R<T> ret) {
    return !isSuccess(ret);
}
```

### 2.4 一次请求的统一响应机制

```
Controller 正常返回
    └── return R.ok(data)  → 序列化为 {"code":200,"msg":"操作成功","data":{...}}
    
Controller 抛异常
    ├── ServiceException (业务校验失败)
    │   └── GlobalExceptionHandler 捕获 → R.fail(e.getMessage())
    ├── BaseException 系 (预定义错误码，走国际化)
    │   └── GlobalExceptionHandler 捕获 → R.fail(e.getMessage())
    ├── ConstraintViolationException (JSR 校验)
    │   └── GlobalExceptionHandler 捕获 → R.fail(拼接所有错误)
    └── RuntimeException (未知异常)
        └── GlobalExceptionHandler 捕获 → R.fail("发生未知异常，错误编号: xxx")
```

## 3. 分页结果 PageResult<T>

源码路径：`ruoyi-common-core/src/main/java/org/dromara/common/core/domain/PageResult.java`

### 3.1 设计

```java
public class PageResult<T> implements Serializable {
    private long total;              // 总记录数
    private Collection<T> rows;      // 列表数据
}
```

⚠️ **注意**：6.0 版本重命名为 `PageResult`，去掉了旧版 `TableDataInfo` 的 `code`/`msg` 字段。分页数据直接作为 `R<T>` 的 `data` 返回。

### 3.2 工厂方法

```java
// 有总数
PageResult.build(list, total)

// 不分页时（total = list.size()）
PageResult.build(list)

// 空对象
PageResult.build()
```

### 3.3 分页查询完整流程

```
前端 GET /system/user/list?pageNum=1&pageSize=10&orderByColumn=id&isAsc=desc
    ↓
Controller 接收 PageQuery（来自 ruoyi-common-mybatis）
    ↓
Service 调用
    Page<SysUser> page = pageQuery.build();   // 构建 MP 分页对象
    List<SysUserVo> list = mapper.selectVoPage(page, wrapper);
    ↓
Service 返回
    PageResult<SysUserVo> result = PageResult.build(list, page.getTotal());
    ↓
Controller 包装
    return R.ok(result);
    ↓
响应 JSON
    {
      "code": 200,
      "msg": "操作成功",
      "data": {
        "total": 100,
        "rows": [...]
      }
    }
```

## 4. 异常体系

### 4.1 异常层级

```
RuntimeException
├── ServiceException (final, 业务校验异常，最常用)
├── SseException (final, SSE 专用)
└── BaseException (国际化驱动)
    ├── FileException (module="file")
    │   ├── FileNameLengthLimitExceededException
    │   └── FileSizeLimitExceededException
    └── UserException (module="user")
        ├── CaptchaException
        └── CaptchaExpireException
```

### 4.2 ServiceException（最常用）

源码路径：`ruoyi-common-core/src/main/java/org/dromara/common/core/exception/ServiceException.java`

```java
public final class ServiceException extends RuntimeException {
    private Integer code;
    private String message;
    private String detailMessage;

    public ServiceException(String message) { this.message = message; }
    public ServiceException(String message, Integer code) { ... }
    public ServiceException(String message, Throwable cause) { ... }
    public ServiceException(String message, Object... args) {
        this.message = StrFormatter.format(message, args);  // 支持 {} 占位符
    }
}
```

**特点**：
- `final` 类，禁止继承
- **不走国际化**，message 直接由调用方传入
- 支持 `Object... args` 占位符格式化（用 `{}` 占位）

**使用示例**：

```java
// 简单抛出
throw new ServiceException("用户不存在");

// 占位符
throw new ServiceException("用户 {} 不存在", userId);

// 带 code
throw new ServiceException("无权限", 403);

// 链式 setter
throw new ServiceException("xxx").setDetailMessage("详细原因");
```

### 4.3 BaseException（国际化驱动）

源码路径：`ruoyi-common-core/src/main/java/org/dromara/common/core/exception/base/BaseException.java`

```java
public class BaseException extends RuntimeException {
    private String module;             // 所属模块（"user", "file"）
    private String code;               // 国际化消息 key
    private Object[] args;             // 消息参数
    private String defaultMessage;     // 兜底默认消息

    @Override
    public String getMessage() {
        String message = null;
        if (!StringUtils.isEmpty(code)) {
            message = MessageUtils.message(code, args);   // 优先走国际化
        }
        if (message == null) {
            message = defaultMessage;                      // 找不到再走默认
        }
        return message;
    }
}
```

**核心设计**：`getMessage()` 被 override，使得异常抛出时**不需要在代码里硬编码消息文本**，只需提供 `code`（对应 `messages_xx.properties` 的 key）。

**示例**：

```java
// 抛出
throw new CaptchaException();   // 内部调 super("user", "user.jcaptcha.error", null)

// messages.properties
user.jcaptcha.error=验证码错误

// messages_en_US.properties
user.jcaptcha.error=Captcha error
```

最终消息由 `MessageUtils.message("user.jcaptcha.error")` 根据当前 Locale 解析。

### 4.4 ServiceException vs BaseException 的选择

| 场景 | 选择 | 原因 |
|------|------|------|
| 业务规则校验失败（动态消息） | `ServiceException` | 消息与上下文强相关，无需国际化 |
| 预定义错误码（静态消息） | `BaseException` 子类 | 消息固定，可国际化 |
| 验证码错误 | `CaptchaException` | 预定义错误，需要国际化 |
| 文件大小超限 | `FileSizeLimitExceededException` | 预定义错误，需要国际化 |
| 通用业务异常 | `ServiceException` | 灵活，最常用 |

## 5. 工具类设计哲学

### 5.1 门面模式 + 继承扩展

项目的工具类普遍**继承 Hutool 工具类**并扩展项目特有方法：

```java
public class StringUtils extends org.apache.commons.lang3.StringUtils {
    // 继承 commons-lang3 的所有方法
    
    public static boolean isEmpty(String str) {
        return StrUtil.isEmpty(str);    // 委托给 Hutool
    }
    
    public static boolean isMatch(String pattern, String url) {
        return ANT_PATH_MATCHER.match(pattern, url);   // 项目特有：Ant 路径匹配
    }
}
```

**好处**：调用方只记一个 `StringUtils`，底层实现可随时切换。

### 5.2 私有构造器 + 静态方法

```java
@NoArgsConstructor(access = AccessLevel.PRIVATE)   // Lombok
public class ServletUtils { ... }
```

强制工具类不可实例化。

### 5.3 SpringUtils.getBean 桥接

工具类如何获取 Spring Bean？

```java
@NoArgsConstructor(access = AccessLevel.PRIVATE)
public class MessageUtils {
    private static final MessageSource MESSAGE_SOURCE = SpringUtils.getBean(MessageSource.class);
    
    public static String message(String code, Object... args) {
        return MESSAGE_SOURCE.getMessage(code, args, LocaleContextHolder.getLocale());
    }
}
```

`SpringUtils` 是 `@Component`，启动时通过 `setApplicationContext`（来自 Hutool `SpringUtil`）持有上下文，让静态工具类也能 `getBean`。

### 5.4 空集合兜底

所有工具方法都做**空集合兜底**：

```java
public static <E> List<E> filter(Collection<E> collection, Predicate<E> function) {
    if (CollUtil.isEmpty(collection)) {
        return CollUtil.newArrayList();    // 而不是 return null
    }
    // ...
}
```

避免 NPE 传播。

## 6. 核心常量

### 6.1 SystemConstants（业务常量）

源码路径：`ruoyi-common-core/src/main/java/org/dromara/common/core/constant/SystemConstants.java`

```java
public interface SystemConstants {
    String NORMAL = "0";        // 正常状态
    String DISABLE = "1";       // 异常状态
    String YES = "Y";
    String NO = "N";
    
    String TYPE_DIR = "M";      // 菜单类型：目录
    String TYPE_MENU = "C";     // 菜单类型：菜单
    String TYPE_BUTTON = "F";   // 菜单类型：按钮
    
    String LAYOUT = "Layout";            // 前端组件标识
    String PARENT_VIEW = "ParentView";
    String INNER_LINK = "InnerLink";
    
    Long SUPER_ADMIN_USER_ID = 1761100000000000001L;     // 超管用户 ID
    Long SUPER_ADMIN_ROLE_ID = 1761300000000000001L;     // 超管角色 ID
    String SUPER_ADMIN_ROLE_KEY = "superadmin";          // 超管角色 key
    Long DEFAULT_DEPT_ID = 1761000000000000100L;         // 默认部门 ID
    
    String[] EXCLUDE_PROPERTIES = {"password", "oldPassword", "newPassword", "confirmPassword"};
}
```

⚠️ **重要**：超管 ID 不是 `1L`，而是 `1761100000000000001L`（雪花 ID 格式），避免与正常用户自增 ID 冲突。

`EXCLUDE_PROPERTIES` 在日志记录、对象序列化时用于排除敏感字段。

### 6.2 CacheNames（缓存名 + TTL 约定）

源码路径：`ruoyi-common-core/src/main/java/org/dromara/common/core/constant/CacheNames.java`

```java
/**
 * key 格式为 cacheNames#ttl#maxIdleTime#maxSize#local
 * 例子: test#60s、test#0#60s、test#0#1m#1000、test#1h#0#500、test#1h#0#500#0
 */
public interface CacheNames {
    String DEMO_CACHE = "demo:cache#60s#10m#20";
    String SYS_CONFIG = "sys_config";
    String SYS_DICT = "sys_dict";
    String SYS_DICT_TYPE = "sys_dict_type";
    String SYS_CLIENT = "sys_client#30d";
    String SYS_USER_NAME = "sys_user_name#30d";
    String SYS_NICKNAME = "sys_nickname#30d";
    String SYS_DEPT = "sys_dept#30d";
    String SYS_OSS = "sys_oss#30d";
    String SYS_ROLE_CUSTOM = "sys_role_custom#30d";
    String SYS_DEPT_AND_CHILD = "sys_dept_and_child#30d";
    String SYS_OSS_CONFIG = "sys_oss_config";
    String ONLINE_TOKEN_KEY = "online_tokens:";
    String PWD_ERR_CNT_KEY = "pwd_err_cnt:";
}
```

**字符串编码元数据约定**：单个字符串同时承载 `cacheName`、`ttl`、`maxIdleTime`、`maxSize`、`local` 五个属性，通过 `#` 分隔。

例如 `sys_user_name#30d` 表示：缓存名 `sys_user_name`、过期时间 30 天。

详见《06-common-redis缓存与分布式》的 `PlusSpringCacheManager`。

### 6.3 GlobalConstants（全局 Redis Key 前缀）

```java
public interface GlobalConstants {
    String GLOBAL_REDIS_KEY = "global:";
    String CAPTCHA_CODE_KEY = GLOBAL_REDIS_KEY + "captcha_codes:";
    String REPEAT_SUBMIT_KEY = GLOBAL_REDIS_KEY + "repeat_submit:";
    String RATE_LIMIT_KEY = GLOBAL_REDIS_KEY + "rate_limit:";
    String SOCIAL_AUTH_CODE_KEY = GLOBAL_REDIS_KEY + "social_auth_codes:";
}
```

所有"业务无关的全局 Redis Key"统一加 `global:` 前缀，便于运维按前缀批量清理。

## 7. SPI 接口

### 7.1 为什么需要 SPI

`ruoyi-common-core` 不能依赖 `ruoyi-system`（会循环依赖），但 core 层的工具类（如 `DictPatternValidator` 校验字典）需要查询字典。

**解决方案**：core 层定义接口，业务层提供实现。

### 7.2 DictService（字典服务）

```java
public interface DictService {
    String SEPARATOR = ",";

    default String getDictLabel(String dictType, String dictValue) {
        return getDictLabel(dictType, dictValue, SEPARATOR);
    }
    default String getDictValue(String dictType, String dictLabel) {
        return getDictValue(dictType, dictLabel, SEPARATOR);
    }

    String getDictLabel(String dictType, String dictValue, String separator);
    String getDictValue(String dictType, String dictLabel, String separator);
    Map<String, String> getAllDictByDictType(String dictType);
    DictTypeDTO getDictType(String dictType);
    List<DictDataDTO> getDictData(String dictType);
}
```

**实现**：`SysDictDataServiceImpl`（在 `ruoyi-system` 模块）

**使用**：

```java
// 在 core 层的工具类中
String label = SpringUtils.getBean(DictService.class).getDictLabel("sys_user_sex", "0");
// 返回 "男"
```

### 7.3 PermissionService（权限服务）

```java
public interface PermissionService {
    Set<String> getRolePermission(Long userId);
    Set<String> getMenuPermission(Long userId);
}
```

**实现**：`SysPermissionServiceImpl`（在 `ruoyi-system` 模块）

**使用**：登录时 `SaPermissionImpl` 通过此接口获取用户权限。

## 8. 校验框架

### 8.1 校验分组

```java
public interface AddGroup {}
public interface EditGroup {}
public interface QueryGroup {}
```

配合 JSR-380 分组校验：

```java
public class SysClientBo {
    @NotNull(message = "id不能为空", groups = {EditGroup.class})
    private Long id;              // 编辑时必填

    @NotBlank(message = "客户端key不能为空", groups = {AddGroup.class, EditGroup.class})
    private String clientKey;     // 新增、编辑都必填
}

// Controller
@PostMapping
public R<Void> add(@Validated(AddGroup.class) @RequestBody SysClientBo bo) { ... }

@PutMapping
public R<Void> edit(@Validated(EditGroup.class) @RequestBody SysClientBo bo) { ... }
```

### 8.2 @Xss（XSS 校验注解）

```java
public @interface Xss {
    String message() default "不允许任何脚本运行";
    Class<?>[] groups() default {};
    Class<? extends Payload>[] payload() default {};
}

public class XssValidator implements ConstraintValidator<Xss, String> {
    @Override
    public boolean isValid(String value, ConstraintValidatorContext context) {
        if (StringUtils.isBlank(value)) return true;
        return !ReUtil.contains(HtmlUtil.RE_HTML_MARK, value);
    }
}
```

**使用**：

```java
public class SysUserBo {
    @Xss(message = "用户账号不能包含脚本字符")
    private String userName;
}
```

### 8.3 @EnumPattern（枚举校验注解）

```java
@Repeatable(EnumPattern.List.class)
@Constraint(validatedBy = {EnumPatternValidator.class})
public @interface EnumPattern {
    Class<? extends Enum<?>> type();
    String fieldName();
    String message() default "输入值不在枚举范围内";
    // ...
}
```

**使用**：

```java
public class PushDto {
    @EnumPattern(type = PushTypeEnum.class, fieldName = "type", message = "非法推送类型")
    private String pushType;
}
```

校验器通过反射提取枚举所有可能值，O(1) 查找。

### 8.4 @DictPattern（字典校验注解）

```java
public @interface DictPattern {
    String dictType();
    String separator() default ",";
    String message() default "字典值无效";
    // ...
}
```

**使用**：

```java
public class UserDto {
    @DictPattern(dictType = "sys_user_gender")
    private String gender;
}
```

校验器通过 `DictService` SPI 查询字典是否存在该值。

### 8.5 ValidatorUtils（手动校验）

```java
@NoArgsConstructor(access = AccessLevel.PRIVATE)
public class ValidatorUtils {
    private static final Validator VALID = SpringUtils.getBean(Validator.class);

    public static <T> void validate(T object, Class<?>... groups) {
        if (object == null) {
            throw new RuntimeException("请求参数不能为空");
        }
        Set<ConstraintViolation<T>> validate = VALID.validate(object, groups);
        if (!validate.isEmpty()) {
            throw new ConstraintViolationException("参数校验异常", validate);
        }
    }
}
```

**使用场景**：在 Service 层手动触发校验（不局限于 Controller 的 `@Valid`）：

```java
public void doSomething(MyParam param) {
    ValidatorUtils.validate(param, AddGroup.class);
    // ...
}
```

### 8.6 ValidatorConfig（快速失败 + 国际化）

```java
@AutoConfiguration(before = ValidationAutoConfiguration.class)
public class ValidatorConfig {
    @Bean
    public Validator validator(MessageSource messageSource) {
        LocalValidatorFactoryBean factoryBean = new LocalValidatorFactoryBean();
        factoryBean.setValidationMessageSource(messageSource);    // 校验消息也走国际化
        factoryBean.setProviderClass(HibernateValidator.class);
        Properties properties = new Properties();
        properties.setProperty("hibernate.validator.fail_fast", "true");   // 遇到第一个错误即返回
        factoryBean.setValidationProperties(properties);
        return factoryBean;
    }
}
```

**关键点**：
1. `fail_fast = true`：遇到第一个错误立即停止，提升性能
2. `setValidationMessageSource`：校验消息支持 `{xxx.yyy}` 占位符国际化

## 9. 国际化（i18n）

### 9.1 MessageUtils

```java
@NoArgsConstructor(access = AccessLevel.PRIVATE)
public class MessageUtils {
    private static final MessageSource MESSAGE_SOURCE = SpringUtils.getBean(MessageSource.class);

    public static String message(String code, Object... args) {
        try {
            return MESSAGE_SOURCE.getMessage(code, args, LocaleContextHolder.getLocale());
        } catch (NoSuchMessageException e) {
            return code;       // 找不到消息时返回 code 本身
        }
    }
}
```

### 9.2 国际化资源文件

```
ruoyi-admin/src/main/resources/i18n/
├── messages.properties           (默认，中文)
├── messages_zh_CN.properties     (简体中文)
└── messages_en_US.properties     (英文)
```

**配置**（application.yml）：

```yaml
spring:
  messages:
    basename: i18n/messages
```

### 9.3 Locale 解析

源码路径：`ruoyi-common-web/src/main/java/org/dromara/common/web/core/I18nLocaleResolver.java`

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

**使用**：前端通过 `Content-Language: en-US` 请求头切换语言。

### 9.4 国际化端到端流程

```
浏览器发送请求 Content-Language: en-US
    ↓
I18nLocaleResolver 解析为 Locale("en", "US")
    ↓
LocaleContextHolder.setLocale(locale)  (ThreadLocal 绑定)
    ↓
Service 抛 new BaseException("user", "user.password.not.match", null)
    ↓
BaseException.getMessage() 调用 MessageUtils.message("user.password.not.match")
    ↓
MessageSource 从 messages_en_US.properties 读取 → "Password does not match"
    ↓
全局异常处理器把消息写入 R.fail(msg) 返回前端
    ↓
请求结束，LocaleContextHolder 清理 ThreadLocal
```

## 10. 关键工具类速查

### 10.1 StringUtils

继承 `org.apache.commons.lang3.StringUtils`，扩展方法：

| 方法 | 用途 |
|------|------|
| `isMatch(pattern, url)` | Ant 路径匹配（`?`/`*`/`**`） |
| `str2List(str, sep, trim, ignoreEmpty)` | 字符串转 List |
| `splitTo(str, sep, mapper)` | 字符串转泛型 List |
| `matches(str, strs)` | 字符串是否匹配任一 Ant 模式 |
| `toUnderScoreCase(str)` | 驼峰转下划线 |
| `toCamelCase(str)` | 下划线转驼峰 |
| `padl(num, length)` | 左补零 |
| `joinComma(iterable)` | 逗号拼接 |

### 10.2 DateUtils

继承 Hutool `DateUtil`，扩展：

| 方法 | 用途 |
|------|------|
| `formatBetweenBySecond(start, end)` | 格式化时间差（秒级） |
| `validateDateRange(start, end, max, unit)` | 校验日期范围（失败抛 ServiceException） |
| `getTodayHour(date)` | 返回 "凌晨/上午/中午/下午/晚上" |
| `formatFriendlyTime(date)` | 仿微信时间显示 |

### 10.3 ServletUtils

| 方法 | 用途 |
|------|------|
| `getRequest()` | 获取当前 HttpServletRequest（容错 null） |
| `getResponse()` | 获取 HttpServletResponse |
| `getParameter(name)` | 获取请求参数 |
| `getHeader(request, name)` | 获取请求头 |
| `renderString(response, str)` | 直接写 JSON 响应（用于过滤器/拦截器） |
| `isAjaxRequest(request)` | 判断是否 Ajax |
| `getClientIP()` | 获取客户端 IP（穿透代理） |
| `urlEncode(url)` / `urlDecode(url)` | URL 编解码 |

### 10.4 SpringUtils

继承 Hutool `SpringUtil`，扩展：

| 方法 | 用途 |
|------|------|
| `getBean(Class)` | 获取 Bean |
| `containsBean(name)` | 是否存在 Bean |
| `getAopProxy(this)` | 获取 AOP 代理对象（解决自调用注解失效） |
| `context()` | 获取 ApplicationContext |
| `isVirtual()` | 是否启用虚拟线程 |

**getAopProxy 的用途**：

```java
@Service
public class MyService {
    @Cacheable("xxx")
    public String getValue() { ... }

    public void doSomething() {
        // ❌ 错误：直接调用，@Cacheable 失效
        // String v = getValue();
        
        // ✅ 正确：通过代理对象调用
        String v = SpringUtils.getAopProxy(this).getValue();
    }
}
```

### 10.5 MapstructUtils

```java
public static <T, V> V convert(T source, Class<V> desc);
public static <T, V> List<V> convert(List<T> sourceList, Class<V> desc);
public static <T> T convert(Map<String, Object> map, Class<T> beanClass);
```

**使用**：

```java
// BO -> PO
SysUser entity = MapstructUtils.convert(bo, SysUser.class);

// PO -> VO
SysUserVo vo = MapstructUtils.convert(entity, SysUserVo.class);

// List 转换
List<SysUserVo> vos = MapstructUtils.convert(entities, SysUserVo.class);
```

详见《08-system业务模块》的 MapStruct 章节。

### 10.6 StreamUtils

| 方法 | 用途 |
|------|------|
| `filter(coll, predicate)` | 过滤 |
| `toList(coll, mapper)` | 转换 |
| `toSet(coll, mapper)` | 转换为 Set |
| `toMap(coll, keyFn, valFn)` | 转 Map |
| `toIdentityMap(coll, keyFn)` | 转 Map（value=自身） |
| `groupByKey(coll, keyFn)` | 分组 |
| `groupBy2Key(coll, key1, key2)` | 双层分组 |
| `join(coll, fn)` | 拼接字符串 |
| `findFirst(coll, predicate)` | 找第一个 |
| `sorted(coll, comparator)` | 排序 |

⚠️ **注意**：内部用 `Collectors.toList()` 而非 JDK 16+ 的 `Stream.toList()`，因为后者返回不可变 List 会导致序列化问题。

### 10.7 ThreadUtils（虚拟线程并行）

```java
public static void virtualInvokeAll(Runnable... runnableList) {
    try (ExecutorService executor = Executors.newVirtualThreadPerTaskExecutor()) {
        // 提交所有任务，等待全部完成
    }
}

public static <T> List<T> virtualSubmitAll(Supplier<T>... supplierList);
```

**使用**：JDK 21+ 虚拟线程让"每个任务一个线程"成为可行。

```java
List<Object> results = ThreadUtils.virtualSubmitAll(
    () -> userService.getInfo(),
    () -> orderService.getList(),
    () -> couponService.getAvailable()
);
```

## 11. 配置类

### 11.1 ApplicationConfig

```java
@AutoConfiguration
@EnableAspectJAutoProxy
@EnableAsync(proxyTargetClass = true)
public class ApplicationConfig {
}
```

- `@EnableAspectJAutoProxy`：开启 AOP，默认 CGLIB 代理
- `@EnableAsync(proxyTargetClass = true)`：开启异步，强制 CGLIB

### 11.2 ThreadPoolConfig

```java
@AutoConfiguration
public class ThreadPoolConfig {
    private final int core = Runtime.getRuntime().availableProcessors() + 1;

    @Bean(name = "scheduledExecutorService")
    protected ScheduledExecutorService scheduledExecutorService() {
        BasicThreadFactory.Builder builder = BasicThreadFactory.builder().daemon(true);
        if (SpringUtils.isVirtual()) {
            builder.namingPattern("virtual-schedule-pool-%d")
                   .wrappedFactory(new VirtualThreadTaskExecutor().getVirtualThreadFactory());
        } else {
            builder.namingPattern("schedule-pool-%d");
        }
        ScheduledThreadPoolExecutor executor = new ScheduledThreadPoolExecutor(
            core, builder.build(), new ThreadPoolExecutor.CallerRunsPolicy()) {
            @Override
            protected void afterExecute(Runnable r, Throwable t) {
                super.afterExecute(r, t);
                printException(r, t);    // 统一异常打印
            }
        };
        return executor;
    }

    @PreDestroy
    public void destroy() {
        // 优雅停机：shutdown → 120s → shutdownNow → 120s
    }
}
```

**设计亮点**：
1. 核心线程数 = CPU + 1
2. 虚拟线程感知
3. `daemon = true` 守护线程
4. `CallerRunsPolicy` 拒绝策略
5. `afterExecute` 异常捕获（定时任务默认会吞异常）
6. 优雅停机

## 12. 自动装配文件

路径：`ruoyi-common-core/src/main/resources/META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`

```
org.dromara.common.core.config.ApplicationConfig
org.dromara.common.core.config.ThreadPoolConfig
org.dromara.common.core.config.ValidatorConfig
org.dromara.common.core.utils.SpringUtils
```

Spring Boot 启动时扫描所有依赖的 `*.imports` 文件，按 `@AutoConfiguration` 的 before/after 排序后实例化注册。

## 13. 下一步

→ 进入 [04-权限模块详解（Sa-Token）](./04-权限模块详解.md) ★ 重点
