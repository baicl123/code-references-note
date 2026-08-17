# 01 - Maven 多模块工程结构

> 本章解答：项目为什么有这么多 pom.xml？父子 POM 是什么关系？BOM 是什么？pluginManagement 和 plugins 有什么区别？版本号怎么统一管理？

## 1. 顶层 POM 全景

### 1.1 项目坐标

源码路径：`pom.xml`

```xml
<groupId>org.dromara</groupId>
<artifactId>ruoyi-vue-plus</artifactId>
<version>${revision}</version>
<packaging>pom</packaging>
<name>RuoYi-Vue-Plus</name>
```

关键点：
- `<packaging>pom</packaging>`：这是一个**聚合 POM**，本身不产出 jar，只用于聚合子模块
- `<version>${revision}</version>`：使用 **CI Friendly Versions** 规范，版本号通过 `${revision}` 属性统一管理

### 1.2 版本号统一管理（revision 机制）

在 `<properties>` 中定义：

```xml
<properties>
    <revision>6.0.0-BETA</revision>
    ...
</properties>
```

所有子模块的 pom.xml 都用 `<version>${revision}</version>` 引用同一个版本号。修改版本号只需改根 pom 一处。

⚠️ **重要**：Maven 3.x 原生不支持 `${revision}` 在 `<version>` 中使用，必须配合 `flatten-maven-plugin`：

```xml
<plugin>
    <groupId>org.codehaus.mojo</groupId>
    <artifactId>flatten-maven-plugin</artifactId>
    <version>${flatten-maven-plugin.version}</version>
    <configuration>
        <updatePomFile>true</updatePomFile>
        <flattenMode>resolveCiFriendliesOnly</flattenMode>
    </configuration>
    <executions>
        <execution>
            <id>flatten</id>
            <phase>process-resources</phase>
            <goals><goal>flatten</goal></goals>
        </execution>
        <execution>
            <id>flatten.clean</id>
            <phase>clean</phase>
            <goals><goal>clean</goal></goals>
        </execution>
    </executions>
</plugin>
```

**工作原理**：
- `process-resources` 阶段：把 `${revision}` 替换为实际值 `6.0.0-BETA`，生成 `.flattened-pom.xml`
- 安装/部署时用 `.flattened-pom.xml` 替代原 pom
- Maven 4.0 原生支持，未来可以移除这个插件

### 1.3 环境隔离（profiles）

```xml
<profiles>
    <profile>
        <id>local</id>
        <properties>
            <profiles.active>local</profiles.active>
            <logging.level>info</logging.level>
            <monitor.username>ruoyi</monitor.username>
            <monitor.password>123456</monitor.password>
        </properties>
    </profile>
    <profile>
        <id>dev</id>
        <properties>
            <profiles.active>dev</profiles.active>
            <logging.level>info</logging.level>
            ...
        </properties>
        <activation>
            <activeByDefault>true</activeByDefault>  <!-- 默认环境 -->
        </activation>
    </profile>
    <profile>
        <id>prod</id>
        <properties>
            <profiles.active>prod</profiles.active>
            <logging.level>warn</logging.level>
            ...
        </properties>
    </profile>
</profiles>
```

**使用方式**：
```bash
# 默认 dev 环境
mvn clean package

# 指定环境
mvn clean package -P local
mvn clean package -P prod
```

**配置文件命名约定**：
- `application.yml` - 主配置（公共）
- `application-dev.yml` - dev 环境覆盖
- `application-prod.yml` - prod 环境覆盖
- `application-local.yml` - local 环境覆盖

在 `application.yml` 中通过 `@profiles.active@` 占位符引用：

```yaml
spring:
  profiles:
    active: @profiles.active@
```

⚠️ 这里 `@...@` 是 Maven 资源过滤的占位符（不是 Spring 的 `${...}`），需要配合 `<resources>` 配置启用过滤：

```xml
<resources>
    <resource>
        <directory>src/main/resources</directory>
        <filtering>false</filtering>  <!-- 默认不过滤 -->
    </resource>
    <resource>
        <directory>src/main/resources</directory>
        <includes>
            <include>application*</include>
            <include>bootstrap*</include>
            <include>banner*</include>
        </includes>
        <filtering>true</filtering>  <!-- 仅这些文件启用过滤 -->
    </resource>
</resources>
```

### 1.4 聚合的子模块

```xml
<modules>
    <module>ruoyi-admin</module>     <!-- Web 服务入口 -->
    <module>ruoyi-common</module>    <!-- common 通用模块（聚合 26 个子模块） -->
    <module>ruoyi-extend</module>    <!-- 扩展模块（独立部署的 3 个应用） -->
    <module>ruoyi-modules</module>   <!-- 业务模块（聚合 6 个子模块） -->
    <module>ruoyi-api</module>       <!-- API 契约模块 -->
</modules>
```

注意嵌套聚合：`ruoyi-common`、`ruoyi-modules`、`ruoyi-extend` 都是聚合 POM，内部还有自己的 `<modules>`。

## 2. 依赖管理（dependencyManagement）

### 2.1 什么是 dependencyManagement

`<dependencies>` 是**直接依赖**，子模块一定会继承。
`<dependencyManagement>` 是**依赖声明**，只声明版本，子模块需要显式声明依赖才会真正引入。

**好处**：
1. 版本号统一管理在父 POM
2. 子模块不需要写版本号
3. 避免版本冲突

### 2.2 根 POM 的 dependencyManagement

源码路径：`pom.xml` L118-461

```xml
<dependencyManagement>
    <dependencies>
        <!-- SpringBoot 官方 BOM -->
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-dependencies</artifactId>
            <version>${spring-boot.version}</version>
            <type>pom</type>
            <scope>import</scope>
        </dependency>

        <!-- Spring AI BOM -->
        <dependency>
            <groupId>org.springframework.ai</groupId>
            <artifactId>spring-ai-bom</artifactId>
            <version>${spring-ai.version}</version>
            <type>pom</type>
            <scope>import</scope>
        </dependency>

        <!-- Hutool BOM -->
        <dependency>
            <groupId>cn.hutool</groupId>
            <artifactId>hutool-bom</artifactId>
            <version>${hutool.version}</version>
            <type>pom</type>
            <scope>import</scope>
        </dependency>

        <!-- Sa-Token BOM -->
        <dependency>
            <groupId>cn.dev33</groupId>
            <artifactId>sa-token-bom</artifactId>
            <version>${satoken.version}</version>
            <type>pom</type>
            <scope>import</scope>
        </dependency>

        <!-- 项目自有 BOM -->
        <dependency>
            <groupId>org.dromara</groupId>
            <artifactId>ruoyi-common-bom</artifactId>
            <version>${revision}</version>
            <type>pom</type>
            <scope>import</scope>
        </dependency>

        <!-- 单独声明的依赖（BOM 未覆盖的） -->
        <dependency>
            <groupId>com.baomidou</groupId>
            <artifactId>mybatis-plus-spring-boot4-starter</artifactId>
            <version>${mybatis-plus.version}</version>
        </dependency>
        <!-- ... 其他 -->
    </dependencies>
</dependencyManagement>
```

### 2.3 BOM（Bill of Materials）机制

**BOM 是什么**：一个只有 `<dependencyManagement>` 的 pom，集中声明一组相关依赖的版本。

**import scope**：把 BOM 的所有 `<dependencyManagement>` 条目"导入"到当前 POM，等价于复制粘贴。

**项目使用的 5 个 BOM**：

| BOM | 作用 |
|-----|------|
| `spring-boot-dependencies` | Spring Boot 全家桶版本（含 Spring、Tomcat、Jackson 等 200+ 依赖） |
| `spring-ai-bom` | Spring AI 全家桶 |
| `hutool-bom` | Hutool 工具集 |
| `sa-token-bom` | Sa-Token 全家桶 |
| `ruoyi-common-bom` | 项目自有的 26 个 common 子模块版本统一 |

### 2.4 ruoyi-common-bom 详解

源码路径：`ruoyi-common/ruoyi-common-bom/pom.xml`

```xml
<groupId>org.dromara</groupId>
<artifactId>ruoyi-common-bom</artifactId>
<version>${revision}</version>
<packaging>pom</packaging>

<dependencyManagement>
    <dependencies>
        <dependency>
            <groupId>org.dromara</groupId>
            <artifactId>ruoyi-common-core</artifactId>
            <version>${revision}</version>
        </dependency>
        <dependency>
            <groupId>org.dromara</groupId>
            <artifactId>ruoyi-common-mybatis</artifactId>
            <version>${revision}</version>
        </dependency>
        <!-- ... 共 25 个 common 子模块 -->
    </dependencies>
</dependencyManagement>
```

**设计意图**：
- 26 个 common 子模块的版本统一由 BOM 管理
- 业务模块依赖 common 子模块时**不写版本号**：

```xml
<!-- ruoyi-system/pom.xml -->
<dependency>
    <groupId>org.dromara</groupId>
    <artifactId>ruoyi-common-core</artifactId>
    <!-- 没有 <version>，从 BOM 获取 -->
</dependency>
```

### 2.5 三层 POM 结构示例

以 `ruoyi-common-mybatis` 为例：

```
根 pom.xml
  └─ dependencyManagement: 引入 ruoyi-common-bom
      └─ ruoyi-common-bom/pom.xml
          └─ dependencyManagement: 声明 ruoyi-common-mybatis 版本

ruoyi-common/pom.xml
  └─ modules: 聚合 ruoyi-common-mybatis

ruoyi-common-mybatis/pom.xml
  └─ parent: ruoyi-vue-plus（根 pom）
  └─ dependencies: ruoyi-common-core（不写版本，从 BOM 获取）
```

## 3. pluginManagement vs plugins

### 3.1 概念区别

| 标签 | 作用 | 是否默认执行 |
|------|------|-------------|
| `<plugins>` | 直接声明插件，会执行 | 是 |
| `<pluginManagement>` | 只声明插件版本和配置，子模块需要显式引用才会执行 | 否 |

类比 `<dependencies>` vs `<dependencyManagement>`。

### 3.2 根 POM 的插件配置

源码路径：`pom.xml` L477-557

```xml
<build>
    <plugins>
        <!-- 1. 编译器插件（直接声明，所有子模块生效） -->
        <plugin>
            <groupId>org.apache.maven.plugins</groupId>
            <artifactId>maven-compiler-plugin</artifactId>
            <version>${maven-compiler-plugin.version}</version>
            <configuration>
                <release>${java.version}</release>  <!-- Java 21 -->
                <encoding>${project.build.sourceEncoding}</encoding>
                <annotationProcessorPaths>
                    <!-- 注解处理器：therapi-javadoc、lombok、spring-boot-configuration-processor、mapstruct-plus -->
                </annotationProcessorPaths>
                <compilerArgs>
                    <arg>-parameters</arg>  <!-- 保留参数名，Spring 需要用于 @PathVariable -->
                </compilerArgs>
            </configuration>
        </plugin>

        <!-- 2. 单元测试插件 -->
        <plugin>
            <groupId>org.apache.maven.plugins</groupId>
            <artifactId>maven-surefire-plugin</artifactId>
            <version>${maven-surefire-plugin.version}</version>
            <configuration>
                <argLine>-Dfile.encoding=UTF-8</argLine>
                <groups>${profiles.active}</groups>  <!-- 按环境执行 @Tag 标记的测试 -->
                <excludedGroups>exclude</excludedGroups>
            </configuration>
        </plugin>

        <!-- 3. flatten-maven-plugin（${revision} 替换） -->
        <plugin>
            <groupId>org.codehaus.mojo</groupId>
            <artifactId>flatten-maven-plugin</artifactId>
            <version>${flatten-maven-plugin.version}</version>
            <configuration>
                <updatePomFile>true</updatePomFile>
                <flattenMode>resolveCiFriendliesOnly</flattenMode>
            </configuration>
            <executions>
                <execution>
                    <id>flatten</id>
                    <phase>process-resources</phase>
                    <goals><goal>flatten</goal></goals>
                </execution>
                <execution>
                    <id>flatten.clean</id>
                    <phase>clean</phase>
                    <goals><goal>clean</goal></goals>
                </execution>
            </executions>
        </plugin>
    </plugins>
</build>
```

### 3.3 注解处理器（annotationProcessorPaths）

**关键概念**：Lombok、MapStruct 等库通过注解处理器在**编译期**生成代码，必须通过 `annotationProcessorPaths` 声明（不能用普通 `<dependencies>`）。

项目声明的 5 个注解处理器：

| 处理器 | 作用 |
|--------|------|
| `therapi-runtime-javadoc-scribe` | 把 JavaDoc 注释提取为 JSON，供 SpringDoc 生成接口文档（无注解零入侵） |
| `lombok` | `@Data`、`@Slf4j` 等注解生成 getter/setter/log 字段 |
| `spring-boot-configuration-processor` | 为 `@ConfigurationProperties` 生成 IDE 配置提示元数据 |
| `mapstruct-plus-processor` | 为 `@AutoMapper` 注解生成对象转换代码 |
| `lombok-mapstruct-binding` | 解决 Lombok 和 MapStruct 同时使用的兼容性问题 |

⚠️ **顺序很重要**：Lombok 必须在 MapStruct 之前，否则 MapStruct 生成的代码可能找不到 getter/setter。

### 3.4 ruoyi-admin 的打包插件

源码路径：`ruoyi-admin/pom.xml` L153-183

```xml
<build>
    <finalName>${project.artifactId}</finalName>  <!-- 打包后文件名：ruoyi-admin.jar -->
    <plugins>
        <!-- Spring Boot 打包插件（生成可执行 jar） -->
        <plugin>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-maven-plugin</artifactId>
            <version>${spring-boot.version}</version>
            <executions>
                <execution>
                    <goals><goal>repackage</goal></goals>
                </execution>
            </executions>
        </plugin>
        <plugin>
            <groupId>org.apache.maven.plugins</groupId>
            <artifactId>maven-jar-plugin</artifactId>
            <version>${maven-jar-plugin.version}</version>
        </plugin>
        <plugin>
            <groupId>org.apache.maven.plugins</groupId>
            <artifactId>maven-war-plugin</artifactId>
            <version>${maven-war-plugin.version}</version>
            <configuration>
                <failOnMissingWebXml>false</failOnMissingWebXml>
                <warName>${project.artifactId}</warName>
            </configuration>
        </plugin>
    </plugins>
</build>
```

`spring-boot-maven-plugin` 的 `repackage` 目标会把 `ruoyi-admin.jar` 重新打包为**可执行 jar**（含所有依赖 + 内嵌 Jetty + 启动器）。

## 4. ruoyi-admin 的依赖结构

源码路径：`ruoyi-admin/pom.xml` L18-132

```xml
<dependencies>
    <!-- 数据库驱动 -->
    <dependency>
        <groupId>com.mysql</groupId>
        <artifactId>mysql-connector-j</artifactId>
    </dependency>
    <!-- 注释掉了 Oracle/PostgreSQL/SQLServer 驱动，按需启用 -->

    <!-- 接口文档 -->
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-common-doc</artifactId>
    </dependency>

    <!-- 授权认证（JustAuth） -->
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-common-social</artifactId>
    </dependency>

    <!-- 邮件 -->
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-common-mail</artifactId>
    </dependency>

    <!-- MCP -->
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-common-mcp</artifactId>
    </dependency>

    <!-- API 契约 -->
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-api</artifactId>
    </dependency>

    <!-- 业务模块 -->
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-system</artifactId>
    </dependency>
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-job</artifactId>
    </dependency>
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-ai</artifactId>
    </dependency>
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-demo</artifactId>
    </dependency>
    <dependency>
        <groupId>org.dromara</groupId>
        <artifactId>ruoyi-workflow</artifactId>
    </dependency>

    <!-- Spring Boot Admin 客户端 -->
    <dependency>
        <groupId>de.codecentric</groupId>
        <artifactId>spring-boot-admin-starter-client</artifactId>
    </dependency>

    <!-- 单元测试 -->
    <dependency>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-test</artifactId>
        <scope>test</scope>
    </dependency>
</dependencies>

<profiles>
    <!-- 代码生成器作为可选 profile -->
    <profile>
        <id>gen</id>
        <dependencies>
            <dependency>
                <groupId>org.dromara</groupId>
                <artifactId>ruoyi-gen</artifactId>
            </dependency>
        </dependencies>
        <activation>
            <activeByDefault>true</activeByDefault>  <!-- 默认激活 -->
        </activation>
    </profile>
</profiles>
```

### 4.1 代码生成器的 profile 设计

注意 `ruoyi-gen` 被放在 `<profile id="gen">` 中，但 `<activeByDefault>true</activeByDefault>` 表示默认激活。

**这样设计的原因**：
- 代码生成器依赖 AnyLine ORM（约 10MB），生产环境不需要
- 可以通过 `mvn package -P !gen` 排除代码生成器
- 默认激活是为了开发方便

### 4.2 依赖传递示例

以 `ruoyi-system` 为例（源码路径：`ruoyi-modules/ruoyi-system/pom.xml`）：

```xml
<dependencies>
    <dependency><artifactId>ruoyi-common-core</artifactId></dependency>
    <dependency><artifactId>ruoyi-api</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-doc</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-mybatis</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-translation</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-oss</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-log</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-excel</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-sms</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-security</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-web</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-sensitive</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-encrypt</artifactId></dependency>
    <dependency><artifactId>ruoyi-common-push</artifactId></dependency>
</dependencies>
```

依赖传递链：

```
ruoyi-admin
└── ruoyi-system
    ├── ruoyi-common-mybatis
    │   ├── ruoyi-common-core
    │   ├── ruoyi-common-satoken
    │   │   └── ruoyi-common-core
    │   ├── ruoyi-api
    │   └── (mybatis-plus、dynamic-datasource、jsqlparser、mpj)
    ├── ruoyi-common-web
    │   └── (spring-boot-starter-web + jetty)
    └── ...
```

## 5. 多模块设计的核心理念

### 5.1 单一职责

每个 common 子模块只负责一个领域：
- `ruoyi-common-core`：纯工具，不依赖任何 Spring Boot Starter
- `ruoyi-common-mybatis`：只关心数据库访问
- `ruoyi-common-redis`：只关心缓存
- `ruoyi-common-satoken`：只关心认证
- ...

### 5.2 依赖单向

依赖关系严格单向，不允许循环：

```
ruoyi-common-core（最底层，不依赖任何 common 子模块）
    ↑
ruoyi-common-satoken（依赖 core）
    ↑
ruoyi-common-mybatis（依赖 core + satoken + api）
    ↑
ruoyi-system（依赖所有 common 子模块）
    ↑
ruoyi-admin（依赖所有业务模块）
```

### 5.3 SPI 解耦

`ruoyi-common-core` 不能依赖 `ruoyi-system`（会循环），但 core 层的工具类（如 `DictPatternValidator` 校验字典）需要查询字典。解决方案：

```
ruoyi-common-core 定义接口 DictService
    ↓
ruoyi-system 提供 DictServiceImpl（@Service）
    ↓
DictPatternValidator 通过 SpringUtils.getBean(DictService.class) 拿到实现
```

这就是 **SPI（Service Provider Interface）模式**，core 层定义契约，业务层提供实现。

### 5.4 跨模块调用通过 ruoyi-api

`ruoyi-api` 模块定义跨业务模块调用的接口（如 `UserService`、`DeptService`、`RoleService`）和 DTO（如 `LoginUser`、`RoleDTO`）。

例如 `ruoyi-workflow` 需要查询用户信息：
- ❌ 错误：直接依赖 `ruoyi-system`（会形成业务模块互相依赖）
- ✅ 正确：依赖 `ruoyi-api`，注入 `UserService` 接口，由 `SysUserServiceImpl` 提供实现

## 6. 常用 Maven 命令

### 6.1 日常开发

```bash
# 完整编译打包（默认 dev 环境）
./mvnw clean package -DskipTests

# 指定环境
./mvnw clean package -P prod -DskipTests

# 排除代码生成器
./mvnw clean package -P !gen -DskipTests

# 仅编译不打包
./mvnw clean compile

# 启动主应用
./mvnw -pl ruoyi-admin spring-boot:run
```

### 6.2 依赖分析

```bash
# 查看依赖树
./mvnw dependency:tree

# 查看某个依赖的来源
./mvnw dependency:tree -Dincludes=cn.dev33:sa-token-core

# 检查依赖冲突
./mvnw dependency:tree -Dverbose
```

### 6.3 单元测试

```bash
# 运行所有测试
./mvnw test

# 运行 dev 环境标记的测试
./mvnw test -P dev

# 运行单个测试类
./mvnw test -Dtest=ParamUnitTest
```

测试用例通过 `@Tag("dev")` 标记，与 Maven profile 对应。

## 7. 二开后如何修改 POM

详见《14-版本升级机制》，这里先列要点：

1. **新增业务模块**：在 `ruoyi-modules` 下创建子模块，pom.xml 继承 `ruoyi-modules`
2. **新增公共模块**：在 `ruoyi-common` 下创建，并在 `ruoyi-common-bom` 中声明
3. **替换依赖版本**：只改根 pom 的 `<properties>`，不要在子模块写版本号
4. **添加新依赖**：在根 pom 的 `<dependencyManagement>` 声明版本，子模块引用不写版本

## 8. 下一步

→ 进入 [02-SpringBoot启动与配置](./02-SpringBoot启动与配置.md)
