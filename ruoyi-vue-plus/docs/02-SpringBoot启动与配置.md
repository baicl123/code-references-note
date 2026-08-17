# 02 - Spring Boot 启动与配置

> 本章解答：Spring Boot 应用怎么启动？application.yml 怎么分层？环境怎么隔离？自动装配是什么？虚拟线程怎么开？

## 1. 启动类

源码路径：`ruoyi-admin/src/main/java/org/dromara/DromaraApplication.java`

```java
package org.dromara;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.metrics.buffering.BufferingApplicationStartup;

/**
 * 启动程序
 *
 * @author Lion Li
 */
@SpringBootApplication
public class DromaraApplication {

    public static void main(String[] args) {
        SpringApplication application = new SpringApplication(DromaraApplication.class);
        application.setApplicationStartup(new BufferingApplicationStartup(2048));
        application.run(args);
        System.out.println("(♥◠‿◠)ﾉﾞ  RuoYi-Vue-Plus启动成功   ლ(´ڡ`ლ)ﾞ");
    }
}
```

### 1.1 @SpringBootApplication 注解

这是 Spring Boot 的核心注解，等价于：

```java
@SpringBootConfiguration    // 标记为配置类（@Configuration）
@EnableAutoConfiguration    // 开启自动装配
@ComponentScan              // 组件扫描（默认扫描启动类所在包及子包）
public @interface SpringBootApplication { }
```

**关键点**：
- 启动类位于 `org.dromara` 包下
- `@ComponentScan` 默认扫描 `org.dromara.**`，覆盖所有 common 子模块的 `org.dromara.common.**` 和业务模块的 `org.dromara.system.**`、`org.dromara.workflow.**` 等
- 这就是为什么所有模块的包名都以 `org.dromara` 开头

### 1.2 BufferingApplicationStartup

```java
application.setApplicationStartup(new BufferingApplicationStartup(2048));
```

**作用**：缓冲应用启动过程中的事件（最多 2048 个），便于排查启动慢的问题。

**使用场景**：通过 Actuator 端点 `/actuator/startup` 查看启动各阶段耗时：

```bash
curl http://localhost:8080/actuator/startup
```

### 1.3 DromaraServletInitializer

源码路径：`ruoyi-admin/src/main/java/org/dromara/DromaraServletInitializer.java`

```java
public class DromaraServletInitializer extends SpringBootServletInitializer {

    @Override
    protected SpringApplicationBuilder configure(SpringApplicationBuilder builder) {
        return builder.sources(DromaraApplication.class);
    }
}
```

**作用**：支持 WAR 部署到外部 Servlet 容器（Tomcat/Jetty）。

**何时使用**：
- 默认打包为可执行 jar（内嵌 Jetty），不需要这个类
- 如果要部署到外部容器，需要把 packaging 改为 `war`，此时 `SpringBootServletInitializer` 是入口

## 2. application.yml 配置分层

### 2.1 文件结构

```
ruoyi-admin/src/main/resources/
├── application.yml          # 主配置（公共）
├── application-dev.yml      # dev 环境覆盖
├── application-prod.yml     # prod 环境覆盖
├── logback-plus.xml         # 日志配置
├── i18n/
│   ├── messages.properties         # 默认（中文）
│   ├── messages_zh_CN.properties   # 简体中文
│   └── messages_en_US.properties   # 英文
└── ...
```

### 2.2 application.yml 全貌

源码路径：`ruoyi-admin/src/main/resources/application.yml`

按功能分段解析：

#### 2.2.1 服务器配置

```yaml
server:
  port: 8080                          # 端口
  servlet:
    context-path: /                   # 上下文路径
  jetty:
    max-http-form-post-size: -1       # 表单大小无限制
    threads:
      min: 8                          # 最小线程
      max: 256                        # 最大线程
```

**Jetty vs Tomcat**：项目排除 Tomcat 使用 Jetty（基于 Netty），长连接（SSE/WebSocket）性能更好。

#### 2.2.2 验证码

```yaml
captcha:
  enable: true           # 是否启用验证码
  type: math             # math 数学计算 / char 字符
  numberLength: 1        # 数学计算位数
  charLength: 4          # 字符验证码长度
```

#### 2.2.3 日志

```yaml
logging:
  level:
    org.dromara: @logging.level@       # Maven profile 注入
    org.springframework: warn
    org.mybatis.spring.mapper: error
    org.apache.fury: warn
  config: classpath:logback-plus.xml
```

`@logging.level@` 是 Maven 资源过滤占位符，dev 环境为 `info`，prod 环境为 `warn`。

#### 2.2.4 用户密码策略

```yaml
user:
  password:
    maxRetryCount: 5     # 最大错误次数
    lockTime: 10         # 锁定时间（分钟）
```

#### 2.2.5 Spring 核心

```yaml
spring:
  application:
    name: RuoYi-Vue-Plus
  threads:
    virtual:
      enabled: false     # 虚拟线程开关（JDK 21+）
  task:
    execution:
      thread-name-prefix: async-
      mode: force        # springboot 3.5+ 自带线程池
  messages:
    basename: i18n/messages   # 国际化资源路径
  profiles:
    active: @profiles.active@ # Maven profile 注入
  servlet:
    multipart:
      max-file-size: 10MB       # 单文件大小
      max-request-size: 20MB    # 总请求大小
  mvc:
    static-path-pattern: /static/**  # 静态资源路径
    format:
      date-time: yyyy-MM-dd HH:mm:ss
  jackson:
    serialization:
      indent_output: false
      fail_on_empty_beans: false
    deserialization:
      fail_on_unknown_properties: false
```

**虚拟线程**（JDK 21 特性）：
- `spring.threads.virtual.enabled: true` 开启后，Spring MVC 用虚拟线程处理请求
- 虚拟线程极轻量（几 KB），单机可支持百万级并发
- **注意**：开启后 `synchronized` 可能有问题，建议改用 `ReentrantLock`
- 当前默认关闭，因为部分第三方库未完全适配

#### 2.2.6 Sa-Token 配置

```yaml
sa-token:
  token-name: Authorization       # Token 名称（Header 和 Cookie 名）
  is-concurrent: true             # 允许同一账号并发登录
  is-share: false                 # 多人登录不共用 token
  jwt-secret-key: abcdefghijklmnopqrstuvwxyz  # JWT 密钥
```

⚠️ **生产环境必须修改 `jwt-secret-key`**！

#### 2.2.7 安全排除路径

```yaml
security:
  excludes:
    - /*.html
    - /**/*.html
    - /**/*.css
    - /**/*.js
    - /favicon.ico
    - /error
    - /*/api-docs
    - /*/api-docs/**
    - /warm-flow-ui/config
    - /snail-chat/**
    - /api/snail/chat/**
```

这些路径不经过 Sa-Token 登录校验。

#### 2.2.8 MyBatis-Plus

```yaml
mybatis-plus:
  enableLogicDelete: true                    # 全局逻辑删除开关
  mapperPackage: org.dromara.**.mapper       # Mapper 扫描包
  mapperLocations: classpath*:mapper/**/*Mapper.xml  # XML 位置
  typeAliasesPackage: org.dromara.**.domain  # 实体扫描包
  global-config:
    dbConfig:
      idType: ASSIGN_ID    # 主键策略：雪花 ID
```

**主键策略选项**：
- `AUTO`：数据库自增
- `NONE`：无
- `INPUT`：用户输入
- `ASSIGN_ID`：雪花 ID（推荐）
- `ASSIGN_UUID`：UUID

#### 2.2.9 数据加密

```yaml
mybatis-encryptor:
  enable: false              # 是否开启字段加解密
  algorithm: BASE64          # 算法：BASE64/AES/RSA/SM2/SM4
  encode: BASE64             # 编码：BASE64/HEX
  password:                  # 对称算法密钥
  publicKey:                 # 非对称算法公钥
  privateKey:                # 非对称算法私钥
```

#### 2.2.10 接口加密

```yaml
api-decrypt:
  enabled: true
  headerFlag: encrypt-key
  publicKey: MIGfMA0GCSq...   # RSA 公钥
  privateKey: MIICdwIBADAN... # RSA 私钥
```

**工作机制**：
1. 前端用 RSA 公钥加密一个随机 AES 密钥，放在 Header `encrypt-key`
2. 后端用 RSA 私钥解密拿到 AES 密钥
3. 后端用 AES 密钥解密请求体
4. 响应也用同一 AES 密钥加密返回
5. **每次请求 AES 密钥都不同**，大幅降低重放攻击风险

控制器通过 `@ApiEncrypt` 注解开启：

```java
@ApiEncrypt
@PostMapping("/login")
public R<LoginVo> login(@RequestBody String body) { ... }
```

#### 2.2.11 SpringDoc 接口文档

```yaml
springdoc:
  api-docs:
    enabled: true
  info:
    title: '标题：RuoYi-Vue-Plus后台管理系统_接口文档'
    description: '描述：...'
    version: '版本号: ${project.version}'
    contact:
      name: Lion Li
      email: crazylionli@163.com
      url: https://gitee.com/dromara/RuoYi-Vue-Plus
  group-configs:
    - group: 1.演示模块
      packages-to-scan: org.dromara.demo
    - group: 2.通用模块
      packages-to-scan: org.dromara.web
    - group: 3.系统模块
      packages-to-scan: org.dromara.system
    - group: 4.代码生成模块
      packages-to-scan: org.dromara.gen
    - group: 5.工作流模块
      packages-to-scan: org.dromara.workflow
```

**访问地址**：
- Swagger UI：http://localhost:8080/doc.html
- API JSON：http://localhost:8080/v3/api-docs

**特点**：基于 JavaDoc 注释生成文档，无需 `@Operation`、`@Parameter` 等注解（依赖 `therapi-runtime-javadoc`）。

#### 2.2.12 XSS 防护

```yaml
xss:
  enabled: true
  excludeUrls:
    - /system/notice         # 通知公告允许 HTML
    - /warm-flow/save-json   # 工作流 JSON
```

#### 2.2.13 Lock4j 分布式锁

```yaml
lock4j:
  acquire-timeout: 3000    # 获取锁超时（毫秒）
  expire: 30000            # 锁超时（毫秒）
```

#### 2.2.14 Actuator 监控

```yaml
management:
  endpoints:
    web:
      exposure:
        include: '*'       # 暴露所有端点
  endpoint:
    health:
      show-details: ALWAYS
    logfile:
      external-file: ./logs/sys-console.log
```

**注意**：`/actuator/**` 路径通过 Sa-Token 的 `SaServletFilter` 加了 Basic Auth 保护（见 `SecurityConfig.getSaServletFilter`）。

#### 2.2.15 消息推送

```yaml
message:
  enabled: true
  transport: sse            # sse 或 websocket
  path: /resource/message
  allowedOrigins: '*'
  sse-timeout: 86400000     # SSE 连接超时（24 小时）
  heartbeat-interval: 60    # 心跳间隔（秒）
  web-socket-send-time-limit: 10000
  web-socket-buffer-size-limit: 64000
```

#### 2.2.16 Warm-Flow 工作流

```yaml
warm-flow:
  enabled: true             # 工作流总开关
  ui: true                  # 设计器 UI
  top-text-show: true
  node-tooltip: true
  token-name: ${sa-token.token-name},clientid
```

`warm-flow.enabled: false` 可以完全关闭工作流模块（通过 `@ConditionalOnEnable` 注解）。

#### 2.2.17 LiteFlow 规则编排

```yaml
liteflow:
  enable: ${warm-flow.enabled:true}      # 跟随工作流开关
  rule-source: classpath:liteflow/*.el.xml
  enable-virtual-thread: true
```

#### 2.2.18 MCP（Model Context Protocol）

```yaml
spring.ai.mcp:
  server:
    enabled: true
    protocol: STREAMABLE
    name: ${spring.application.name}
    version: ${project.version}
    type: SYNC
    annotation-scanner:
      enabled: true
    streamable-http:
      mcp-endpoint: /mcp
  client:
    enabled: false          # 默认关闭客户端
    name: ${spring.application.name}-mcp-client
    version: ${project.version}
    type: SYNC
    toolcallback:
      enabled: false
    streamable-http:
      connections:
        knowledge:
          url: http://localhost:9001
        crm:
          url: http://localhost:9002
    stdio:
      connections:
        filesystem:
          command: npx
          args:
            - -y
            - '@modelcontextprotocol/server-filesystem'
            - D:/data
```

## 3. application-dev.yml（环境覆盖）

源码路径：`ruoyi-admin/src/main/resources/application-dev.yml`

主要包含**环境相关**配置（主从库、Redis、Minio、SnailJob 等）：

```yaml
--- # 数据源
spring:
  datasource:
    dynamic:
      primary: master
      strict: true  # 严格模式，未匹配到数据源抛异常
      datasource:
        master:
          lazy: true
          type: com.zaxxer.hikari.HikariDataSource
          driver-class-name: com.mysql.cj.jdbc.Driver
          url: jdbc:mysql://localhost:3306/ry-vue?...
          username: root
          password: root
        # 从库示例（注释）
        # slave:
        #   lazy: true
        #   type: ...
        #   url: jdbc:mysql://localhost:3307/ry-vue?...
      hikari:
        # HikariCP 连接池配置
        max-lifetime: 1800000       # 连接最大生命周期 30 分钟
        connection-timeout: 5000    # 连接超时 5 秒
        idle-timeout: 3600000       # 空闲超时 1 小时
        max-pool-size: 12
        min-idle: 4
        connection-test-query: SELECT 1

--- # Redis
spring:
  data:
    redis:
      host: localhost
      port: 6379
      database: 0
      password:                    # 无密码
      timeout: 10s
      ssl:
        enabled: false

# Redisson 定制
redisson:
  threads: 4
  nettyThreads: 8
  keyPrefix:                       # 全局 key 前缀（多实例隔离）
  singleServerConfig:
    idleConnectionTimeout: 10000
    connectTimeout: 10000
    timeout: 3000
    retryAttempts: 3
    retryInterval: 1500
    password: null
    subscriptionsPerConnection: 5
    subscriptionConnectionMinimumIdleSize: 1
    subscriptionConnectionPoolSize: 50
    connectionMinimumIdleSize: 8
    connectionPoolSize: 32
    dnsMonitoringInterval: 30000

--- # Minio
minio:
  enable: true
  endpoint: http://localhost:9000
  accessKey: ruoyi
  secretKey: ruoyi123
  bucketName: ruoyi

--- # JustAuth 第三方登录
justauth:
  enabled: true
  type:
    GITEE:
      client-id: xxx
      client-secret: xxx
      redirect-uri: http://localhost:8080/auth/social/gitee/callback
    # GITHUB、DINGTALK、WECHAT_OPEN 等

--- # SnailJob
snail-job:
  enabled: false                # 默认关闭
  group: "ruoyi_group"
  token: "SJ_cKqBTPzCsWA3VyuCfFoccmuIEGXjr5KT"
  server:
    host: 127.0.0.1
    port: 17888
  namespace: ${spring.profiles.active}
  port: 2${server.port}        # 客户端端口 = 2 + 8080 = 28080
  host:

--- # Spring Boot Admin 客户端
spring:
  boot:
    admin:
      client:
        url: http://localhost:9090/admin
        username: ruoyi
        password: 123456
        instance:
          name: ${spring.application.name}
          service-host-type: IP

--- # Snail AI
snail-ai:
  open-api:
    enabled: false              # 默认关闭
    base-url: http://localhost:8900
```

## 4. Spring Boot 自动装配机制

### 4.1 什么是自动装配

**传统 Spring**：每个 Bean 都要在 XML 或 Java 配置中显式声明。
**Spring Boot**：通过 `@AutoConfiguration` + `META-INF/spring/...imports` 文件，根据 classpath 自动注册 Bean。

### 4.2 自动装配文件

路径：`{模块}/src/main/resources/META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`

内容是每行一个全限定类名：

```
# ruoyi-common-core
org.dromara.common.core.config.ApplicationConfig
org.dromara.common.core.config.ThreadPoolConfig
org.dromara.common.core.config.ValidatorConfig
org.dromara.common.core.utils.SpringUtils
```

```
# ruoyi-common-satoken
org.dromara.common.satoken.config.SaTokenConfig
```

```
# ruoyi-common-mybatis
org.dromara.common.mybatis.config.MybatisPlusConfig
```

### 4.3 @AutoConfiguration 注解

```java
@AutoConfiguration                    // Spring Boot 3+ 的新注解
@PropertySource(value = "classpath:common-satoken.yml", factory = YmlPropertySourceFactory.class)
public class SaTokenConfig {
    @Bean
    public StpLogic getStpLogicJwt() {
        return new StpLogicJwtForSimple();
    }
    // ...
}
```

`@AutoConfiguration` 等价于 `@Configuration`，但额外声明这是一个自动配置类。

### 4.4 条件装配

Spring Boot 提供多种条件注解控制 Bean 是否装配：

| 注解 | 条件 |
|------|------|
| `@ConditionalOnProperty(prefix="x", name="enabled", havingValue="true")` | 配置项为指定值 |
| `@ConditionalOnClass(DataSource.class)` | classpath 存在指定类 |
| `@ConditionalOnMissingBean(Xxx.class)` | 容器中不存在指定 Bean |
| `@ConditionalOnBean(DataSource.class)` | 容器中存在指定 Bean |
| `@ConditionalOnWebApplication` | 是 Web 应用 |

**项目中的典型应用**：

```java
// ruoyi-common-job
@AutoConfiguration
@ConditionalOnProperty(prefix = "snail-job", name = "enabled", havingValue = "true")
@EnableScheduling
@EnableSnailJob
public class SnailJobConfig { ... }

// ruoyi-workflow 的所有类
@ConditionalOnEnable   // 自定义注解 = @ConditionalOnProperty("warm-flow.enabled"="true")
@Configuration
public class WarmFlowConfig { ... }
```

### 4.5 自定义 @PropertySource 加载 yml

Spring 默认 `@PropertySource` 只支持 `.properties` 文件。项目通过 `YmlPropertySourceFactory` 扩展支持 yml：

```java
@PropertySource(value = "classpath:common-satoken.yml", factory = YmlPropertySourceFactory.class)
public class SaTokenConfig { ... }
```

`YmlPropertySourceFactory` 源码路径：`ruoyi-common-core/src/main/java/org/dromara/common/core/factory/YmlPropertySourceFactory.java`

```java
public class YmlPropertySourceFactory extends DefaultPropertySourceFactory {
    @Override
    public PropertySource<?> createPropertySource(@Nullable String name, EncodedResource resource) throws IOException {
        String sourceName = resource.getResource().getFilename();
        if (StringUtils.isNotBlank(sourceName) && StringUtils.endsWithAny(sourceName, ".yml", ".yaml")) {
            YamlPropertiesFactoryBean factory = new YamlPropertiesFactoryBean();
            factory.setResources(resource.getResource());
            factory.afterPropertiesSet();
            return new PropertiesPropertySource(sourceName, Objects.requireNonNull(factory.getObject()));
        }
        return super.createPropertySource(name, resource);
    }
}
```

这样每个 common 子模块可以自带 `common-xxx.yml` 默认配置，业务方无需重复配置。

## 5. 启动后的初始化

### 5.1 SystemApplicationRunner

源码路径：`ruoyi-modules/ruoyi-system/src/main/java/org/dromara/system/runner/SystemApplicationRunner.java`

```java
@Component
@RequiredArgsConstructor
public class SystemApplicationRunner implements ApplicationRunner {
    private final ISysOssConfigService ossConfigService;

    @Override
    public void run(ApplicationArguments args) {
        ossConfigService.init();   // 启动时加载 OSS 配置到内存
        log.info("初始化OSS配置成功");
    }
}
```

`ApplicationRunner` 在 Spring Boot 启动完成后执行，适合做初始化任务。

### 5.2 SnailJob 启动监听器

```java
@EventListener(SnailClientStartingEvent.class)
public void onStarting(SnailClientStartingEvent event) {
    // 挂载远程日志 appender
    LoggerContext lc = (LoggerContext) LoggerFactory.getILoggerFactory();
    SnailLogbackAppender<ILoggingEvent> ca = new SnailLogbackAppender<>();
    ca.setName("snail_log_appender");
    ca.start();
    Logger rootLogger = lc.getLogger(Logger.ROOT_LOGGER_NAME);
    rootLogger.addAppender(ca);
}
```

监听 SnailJob 客户端启动事件，挂载远程日志 appender，让任务日志能上报到调度中心。

## 6. 日志配置（logback-plus.xml）

源码路径：`ruoyi-admin/src/main/resources/logback-plus.xml`

主要特点：
- 控制台彩色输出
- 按天滚动文件：`sys-console.log`、`sys-error.log`、`sys-user.log`
- 异步日志（AsyncAppender）
- SQL 完整日志单独输出到 `sql.log`（通过 `SqlLogInterceptor`）

## 7. JVM 参数

源码路径：`script/bin/ry.sh`

```bash
JVM_OPTS="-Dname=$AppName -Duser.timezone=Asia/Shanghai
  -Xms512m -Xmx1024m
  -XX:MetaspaceSize=128m -XX:MaxMetaspaceSize=512m
  -XX:+HeapDumpOnOutOfMemoryError
  -XX:+UseZGC"
```

**关键参数**：
- `-Xms512m -Xmx1024m`：堆内存 512M~1024M
- `-XX:+UseZGC`：使用 ZGC（低延迟垃圾回收器，JDK 21 推荐）
- `-XX:+HeapDumpOnOutOfMemoryError`：OOM 时自动 dump
- `-Duser.timezone=Asia/Shanghai`：时区

## 8. 启动流程图

```
main() 启动
    ↓
SpringApplication 实例化
    ↓
setApplicationStartup(BufferingApplicationStartup)  // 启动事件缓冲
    ↓
run(args)
    ↓
创建 ApplicationContext
    ↓
扫描 META-INF/spring/*.imports  // 装配所有 @AutoConfiguration
    ↓
注册所有 @Component / @Service / @Bean
    ↓
@PostConstruct / @Autowired  // 依赖注入完成
    ↓
ApplicationRunner.run()  // SystemApplicationRunner 初始化 OSS
    ↓
SnailClientStartingEvent  // SnailJob 客户端启动（如果 enabled）
    ↓
SpringApplication.run() 返回
    ↓
打印 "RuoYi-Vue-Plus启动成功"
    ↓
主线程阻塞，Jetty 监听 8080
```

## 9. 多环境配置最佳实践

### 9.1 环境划分

| 环境 | profile | 用途 | 日志级别 |
|------|---------|------|---------|
| local | local | 本地开发 | info |
| dev | dev | 开发联调（默认） | info |
| prod | prod | 生产 | warn |

### 9.2 配置覆盖规则

`application.yml` 是基础配置，`application-{profile}.yml` 会**覆盖**同名配置。

例如：
- `application.yml`：`logging.level.org.dromara: @logging.level@`
- `application-dev.yml`：（不配置，沿用主配置）
- `application-prod.yml`：（不配置，沿用主配置）

`@logging.level@` 由 Maven profile 注入：dev=`info`，prod=`warn`。

### 9.3 启动指定环境

```bash
# 命令行参数
java -jar ruoyi-admin.jar --spring.profiles.active=prod

# 环境变量
export SPRING_PROFILES_ACTIVE=prod
java -jar ruoyi-admin.jar

# JVM 参数
java -DSpring.profiles.active=prod -jar ruoyi-admin.jar

# Maven 打包时指定
mvn package -P prod
```

## 10. 常见配置问题

### 10.1 端口冲突

```yaml
server:
  port: 8080    # 改成其他端口
```

### 10.2 数据库连接失败

检查 `application-dev.yml` 的 `spring.datasource.dynamic.datasource.master` 配置：
- URL 是否正确
- 用户名密码是否正确
- MySQL 是否启动
- 防火墙是否放行 3306

### 10.3 Redis 连接失败

检查 `spring.data.redis` 配置：
- host/port 是否正确
- password 是否正确（无密码留空，不要写 null）
- Redis 是否启动

### 10.4 Sa-Token 报错"Token 无效"

检查：
- 请求头是否携带 `Authorization: Bearer xxx`
- `jwt-secret-key` 是否一致（多实例部署时所有实例必须相同）
- Token 是否过期

### 10.5 启动后访问 404

- 确认端口正确（默认 8080）
- 确认 context-path（默认 `/`）
- 访问 http://localhost:8080/ 应返回首页
- 访问 http://localhost:8080/doc.html 是接口文档

## 11. 下一步

→ 进入 [03-common-core核心模块](./03-common-core核心模块.md)
