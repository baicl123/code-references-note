# 06 - common-redis 缓存与分布式

> 本章解答：Redis 怎么用？Spring Cache 怎么扩展？限流怎么实现？防重提交怎么实现？分布式锁怎么用？

## 1. 模块依赖

源码路径：`ruoyi-common-redis/pom.xml`

```xml
<dependency><artifactId>ruoyi-common-core</artifactId></dependency>
<dependency><artifactId>ruoyi-common-json</artifactId></dependency>
<dependency>
    <groupId>org.redisson</groupId>
    <artifactId>redisson-spring-boot-starter</artifactId>          <!-- Redisson -->
</dependency>
<dependency>
    <groupId>org.redisson</groupId>
    <artifactId>redisson-spring-cache</artifactId>                 <!-- Spring Cache 整合 -->
</dependency>
<dependency>
    <groupId>com.baomidou</groupId>
    <artifactId>lock4j-redisson-spring-boot-starter</artifactId>   <!-- 分布式锁 -->
</dependency>
<dependency>
    <groupId>com.github.ben-manes.caffeine</groupId>
    <artifactId>caffeine</artifactId>                              <!-- 本地缓存 -->
</dependency>
```

## 2. RedisUtils（核心工具类）

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/utils/RedisUtils.java

通过 `SpringUtils.getBean(RedissonClient.class)` 静态持有客户端，全部方法都是 `static`。

### 2.1 主要方法分组

| 分组 | 方法 | 用途 |
|------|------|------|
| **限流** | `rateLimiter(key, rateType, rate, rateInterval, timeout)` | Redisson RRateLimiter |
| **发布订阅** | `publish(channel, msg)` / `subscribe(channel, clazz, consumer)` | Redisson RTopic |
| **基本对象** | `setCacheObject` / `getCacheObject` / `deleteObject` / `expire` | RBucket |
| **List** | `setCacheList` / `addCacheList` / `getCacheList` | RList |
| **Set** | `setCacheSet` / `addCacheSet` / `getCacheSet` | RSet |
| **Map/Hash** | `setCacheMap` / `setCacheMapValue` / `getCacheMapValue` | RMap |
| **原子计数** | `setAtomicValue` / `getAtomicValue` / `incrAtomicValue` / `decrAtomicValue` | RAtomicLong |
| **键扫描** | `keys(pattern)` | 流式扫描 |
| **监听器** | `addObjectListener` / `addListListener` / `addSetListener` / `addMapListener` | 键空间通知 |

### 2.2 使用示例

```java
// 设置缓存（带过期时间）
RedisUtils.setCacheObject("user:1001", user, Duration.ofMinutes(30));

// 获取缓存
User user = RedisUtils.getCacheObject("user:1001");

// 删除
RedisUtils.deleteObject("user:1001");

// 原子计数
RedisUtils.incrAtomicValue("seq:order");

// 限流（每秒 100 次）
long remaining = RedisUtils.rateLimiter("api:/test", RateType.OVERALL, 100, 1, 86400);
if (remaining == -1) {
    throw new ServiceException("请求过于频繁");
}

// 发布订阅
RedisUtils.subscribe("chat:room:1", String.class, msg -> {
    System.out.println("收到消息: " + msg);
});
RedisUtils.publish("chat:room:1", "Hello World");
```

## 3. RedisConfig（Redisson 定制）

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/config/RedisConfig.java

```java
@Bean
public RedissonAutoConfigurationCustomizer redissonCustomizer() {
    return config -> {
        // Jackson 3 序列化（处理 LocalDateTime）
        SimpleModule simpleModule = new SimpleModule();
        DateTimeFormatter formatter = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");
        simpleModule.addSerializer(LocalDateTime.class, new LocalDateTimeSerializer(formatter));
        simpleModule.addDeserializer(LocalDateTime.class, new LocalDateTimeDeserializer(formatter));
        
        JsonMapper jsonMapper = JsonMapper.builder()
            .addModules(simpleModule)
            .defaultTimeZone(TimeZone.getDefault())
            .changeDefaultVisibility(...)
            .activateDefaultTyping(BasicPolymorphicTypeValidator.builder()
                .allowIfSubType((ctxt, clazz) -> true).build(),
                DefaultTyping.NON_FINAL)
            .build();
        
        // 组合编码：key 用 String，value 用 JSON
        TypedJsonJackson3Codec jsonCodec = new TypedJsonJackson3Codec(Object.class, jsonMapper);
        CompositeCodec codec = new CompositeCodec(StringCodec.INSTANCE, jsonCodec, jsonCodec);
        
        config.setThreads(redissonProperties.getThreads())
            .setNettyThreads(redissonProperties.getNettyThreads())
            .setUseScriptCache(true)                       // 缓存 Lua 脚本
            .setNameMapper(new KeyPrefixHandler(redissonProperties.getKeyPrefix()))
            .setCodec(codec);
        
        // 单机 / 集群二选一
        if (singleServerConfig != null) { config.useSingleServer()... }
        if (clusterServersConfig != null) { config.useClusterServers()... }
    };
}
```

**关键设计**：
- **组合编码**：key 用 StringCodec（可读性好），value 用 JSON（支持复杂对象）
- **KeyPrefixHandler**：所有 key 加全局前缀（多实例隔离）
- **BasicPolymorphicTypeValidator**：Jackson 3 的安全策略，替代 `LaissezFaireSubTypeValidator`
- **useScriptCache**：缓存 Lua 脚本，减少网络开销

## 4. PlusSpringCacheManager（Spring Cache 扩展）

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/manager/PlusSpringCacheManager.java

### 4.1 cacheName#TTL#maxIdle#maxSize#local 格式

```java
@Override
public Cache getCache(String name) {
    String cacheName = name;
    String[] array = StringUtils.delimitedListToStringArray(name, "#");
    name = array[0];
    // ...
    CacheConfig config = resolveCacheConfig(cacheName, name, array);
    int local = resolveLocal(array);   // 第 5 段：1 启用本地缓存，0 不启用
    
    if (config.getMaxIdleTime() == 0 && config.getTTL() == 0 && config.getMaxSize() == 0) {
        return createMap(cacheName, name, config, local);    // 用 RMap（无过期）
    }
    return createMapCache(cacheName, name, config, local);   // 用 RMapCache（带 TTL）
}
```

### 4.2 格式说明

```
cacheName#ttl#maxIdleTime#maxSize#local

例子:
test                 → 无 TTL（永久）
test#60s             → TTL 60 秒
test#60s#10m         → TTL 60 秒，最大空闲 10 分钟
test#0#1m#1000       → 无 TTL，最大空闲 1 分钟，最大 1000 条
test#1h#0#500        → TTL 1 小时，最大 500 条
test#1h#0#500#0      → 同上，不启用本地缓存
test#1h#0#500#1      → 同上，启用本地缓存（Caffeine）
```

### 4.3 使用示例

```java
@Cacheable(cacheNames = "sys_user_name#30d", key = "#userId")
public String selectUserNameById(Long userId) {
    return userMapper.selectById(userId).getUserName();
}

@Cacheable(cacheNames = "sys_dept#30d", key = "#deptId")
public SysDeptVo selectDeptById(Long deptId) {
    return MapstructUtils.convert(deptMapper.selectById(deptId), SysDeptVo.class);
}

@CacheEvict(cacheNames = "sys_dept#30d", key = "#bo.deptId")
public int updateDept(SysDeptBo bo) {
    return deptMapper.updateById(MapstructUtils.convert(bo, SysDept.class));
}
```

## 5. CaffeineCacheDecorator（一二级缓存）

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/manager/CaffeineCacheDecorator.java

**装饰器模式**实现二级缓存（Caffeine 一级 + Redis 二级）：

```java
@Override
public ValueWrapper get(Object key) {
    // 命中本地直接返回；未命中走 Redis 二级，结果回填本地
    Object o = caffeine.get(getUniqueKey(key), k -> cache.get(key));
    return (ValueWrapper) o;
}

@Override
public void put(Object key, Object value) {
    caffeine.invalidate(getUniqueKey(key));   // 失效本地
    cache.put(key, value);                     // 写 Redis
}

@Override
public boolean evictIfPresent(Object key) {
    boolean b = cache.evictIfPresent(key);
    if (b) { caffeine.invalidate(getUniqueKey(key)); }
    return b;
}
```

### 5.1 CacheConfig 配置

```java
@AutoConfiguration
@EnableCaching
public class CacheConfig {
    @Bean
    public Cache<Object, Object> caffeine() {
        return Caffeine.newBuilder()
            .expireAfterWrite(30, TimeUnit.SECONDS)   // 本地缓存 30s 过期
            .initialCapacity(100)
            .maximumSize(1000)
            .build();
    }
    @Bean
    public CacheManager cacheManager() {
        return new PlusSpringCacheManager();
    }
}
```

**本地缓存 30 秒过期**，避免多实例数据不一致时间过长。

## 6. RateLimiter（限流）

### 6.1 注解定义

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/annotation/RateLimiter.java

```java
@Target(ElementType.METHOD)
public @interface RateLimiter {
    String key() default "";              // 支持 SpEL
    int time() default 60;                // 时间窗口（秒）
    int count() default 100;              // 次数
    LimitType limitType() default LimitType.DEFAULT;
    String message() default "{rate.limiter.message}";   // 国际化
    int timeout() default 86400;          // 策略存活时间
}
```

### 6.2 LimitType 枚举

```java
public enum LimitType {
    DEFAULT,    // 全局
    IP,         // 按 IP
    CLUSTER     // 按客户端实例
}
```

### 6.3 使用示例

```java
// 全局限流：每秒 100 次
@RateLimiter(time = 1, count = 100)
@GetMapping("/test1")
public R<String> test1() { ... }

// 按 IP 限流：每分钟 10 次
@RateLimiter(time = 60, count = 10, limitType = LimitType.IP)
@GetMapping("/test2")
public R<String> test2() { ... }

// 自定义 key（SpEL）：每用户每分钟 5 次
@RateLimiter(key = "#userId", time = 60, count = 5)
@GetMapping("/test3")
public R<String> test3(Long userId) { ... }

// 自定义提示
@RateLimiter(time = 1, count = 10, message = "操作过于频繁，请稍后再试")
@GetMapping("/test4")
public R<String> test4() { ... }
```

## 7. RepeatSubmit（防重提交）

### 7.1 注解定义

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/annotation/RepeatSubmit.java

```java
@Inherited
@Target(ElementType.METHOD)
public @interface RepeatSubmit {
    int interval() default 5000;                       // 间隔（ms）
    TimeUnit timeUnit() default TimeUnit.MILLISECONDS;
    String message() default "{repeat.submit.message}";
}
```

### 7.2 工作机制

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/aspectj/RepeatSubmitAspect.java

```java
@Before("@annotation(repeatSubmit)")
public void doBefore(JoinPoint point, RepeatSubmit repeatSubmit) {
    long interval = repeatSubmit.timeUnit().toMillis(repeatSubmit.interval());
    if (interval < 1000) {
        throw new ServiceException("重复提交间隔时间不能小于'1'秒");
    }
    
    HttpServletRequest request = ServletUtils.getRequest();
    String nowParams = argsArrayToString(point.getArgs());   // 序列化参数
    String url = request.getRequestURI();
    String submitKey = StringUtils.trimToEmpty(
        request.getHeader(SaManager.getConfig().getTokenName()));
    submitKey = SecureUtil.md5(submitKey + ":" + nowParams);  // token + 参数 MD5
    
    String cacheRepeatKey = GlobalConstants.REPEAT_SUBMIT_KEY + url + submitKey;
    
    // 用 setIfAbsent 原子操作（成功返回 true，已存在返回 false）
    if (RedisUtils.setObjectIfAbsent(cacheRepeatKey, "", Duration.ofMillis(interval))) {
        KEY_CACHE.set(cacheRepeatKey);   // ThreadLocal 缓存
    } else {
        throw new ServiceException(message);
    }
}

@AfterReturning(pointcut = "@annotation(repeatSubmit)", returning = "jsonResult")
public void doAfterReturning(JoinPoint joinPoint, RepeatSubmit repeatSubmit, Object jsonResult) {
    if (jsonResult instanceof R<?> r) {
        if (r.getCode() == HttpStatus.SUCCESS) {
            return;   // ★ 成功不删除 key，保证 interval 内无法重复提交
        }
        deleteRepeatKey();   // 失败删除，允许重试
    }
    KEY_CACHE.remove();
}

@AfterThrowing(value = "@annotation(repeatSubmit)", throwing = "e")
public void doAfterThrowing(...) {
    deleteRepeatKey();   // 异常也删除
}
```

### 7.3 关键设计

- **key = MD5(token + 参数)**：相同用户相同参数才算重复
- **参数序列化排除**：`MultipartFile`、`HttpServletRequest`、`HttpServletResponse`、`BindingResult`
- **成功不删 key**：保证在 interval 内即使前端重复点击也拒绝
- **失败/异常删 key**：允许用户重试

### 7.4 使用示例

```java
@RepeatSubmit()                // 默认 5 秒
@PostMapping
public R<Void> add(@Validated @RequestBody SysUserBo user) { ... }

@RepeatSubmit(interval = 10, timeUnit = TimeUnit.SECONDS)   // 10 秒
@PostMapping
public R<Void> addSlow(@Validated @RequestBody SysUserBo user) { ... }
```

## 8. Lock4j（分布式锁）

### 8.1 注解使用

```java
@Lock4j                              // 默认锁 key = 类名+方法名+参数
public void doSomething() { ... }

@Lock4j(keys = {"#userId"})          // 自定义 key（SpEL）
public void updateUser(Long userId) { ... }

@Lock4j(keys = {"#user.id", "#user.name"})  // 多 key
public void updateUser(User user) { ... }
```

### 8.2 编程式使用

```java
@Autowired
private LockTemplate lockTemplate;

public void doSomething() {
    String lockKey = "order:lock:" + orderId;
    TimeInterval interval = lockTemplate.lock(lockKey, 30000L, 5000L, () -> 
        new ServiceException("业务处理中，请稍后再试..."));
    if (interval == null) return;
    try {
        // 业务逻辑
    } finally {
        lockTemplate.releaseLock(interval);
    }
}
```

### 8.3 Lock4jConfig

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/config/Lock4jConfig.java

```java
@AutoConfiguration(before = LockAutoConfiguration.class)
public class Lock4jConfig {
    @Bean
    public LockFailureStrategy defaultLockFailureStrategy() {
        return (key, method, arguments) -> {
            throw new ServiceException("业务处理中，请稍后再试...", HttpStatus.HTTP_UNAVAILABLE);
        };
    }
}
```

获取锁失败时抛 `ServiceException`，由全局异常处理器统一返回 503。

## 9. KeyPrefixHandler（全局 key 前缀）

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/handler/KeyPrefixHandler.java

```java
public class KeyPrefixHandler implements NameMapper {
    private final String keyPrefix;
    
    @Override
    public String map(String name) {
        if (StringUtils.isBlank(name)) return name;
        return keyPrefix == null ? name : keyPrefix + name;
    }
    
    @Override
    public String unmap(String name) {
        if (StringUtils.isBlank(name)) return name;
        return keyPrefix == null ? name : name.substring(keyPrefix.length());
    }
}
```

**作用**：给所有 Redis key 加全局前缀，多实例隔离。

**配置**：

```yaml
redisson:
  keyPrefix: "prod:"    # 所有 key 自动加 "prod:" 前缀
```

## 10. QueueUtils（分布式队列）

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/utils/QueueUtils.java

```java
// 普通队列
QueueUtils.addQueueObject("order:queue", order);
Order order = QueueUtils.getQueueObject("order:queue");

// 阻塞队列订阅
String listenerId = QueueUtils.subscribeBlockingQueue("order:queue", Order.class, order -> {
    // 处理订单
});
// 取消订阅
QueueUtils.unsubscribeBlockingQueue("order:queue", listenerId);

// 优先队列
QueueUtils.addPriorityQueueObject("task:queue", task, priority);
```

## 11. SequenceUtils（发号器）

源码路径：`ruoyi-common-redis/src/main/java/org/dromara/common/redis/utils/SequenceUtils.java

```java
// 简单自增 ID
Long id = SequenceUtils.getNextId("order:seq");

// 日期前缀 ID（按日重置）
String orderId = SequenceUtils.getDateId("ORD", true, 6);
// 返回：ORD20260718000001

// 日期时间前缀 ID（按分钟重置）
String id = SequenceUtils.getDateTimeId("LOG", true, 6);
// 返回：LOG202607181200000001
```

## 12. 自动装配

5 个 AutoConfiguration：

```
org.dromara.common.redis.config.RedisConfig          # Redisson 定制
org.dromara.common.redis.config.CacheConfig          # Spring Cache + Caffeine
org.dromara.common.redis.config.IdempotentConfig     # 幂等
org.dromara.common.redis.config.RateLimiterConfig    # 限流切面
org.dromara.common.redis.config.Lock4jConfig         # 分布式锁
```

## 13. 下一步

→ 进入 [07-common-web与log](./07-common-web与log.md)
