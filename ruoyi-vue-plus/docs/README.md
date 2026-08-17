# RuoYi-Vue-Plus 学习文档

> 项目版本：**6.0.0-BETA**（分支 `6.X`）
> 源码路径：`/Users/white/workspace/code/references/RuoYi-Vue-Plus`
> 文档生成日期：2026-07-18
> 文档原则：**一切以代码为真理，不做猜测与推测**

## 文档定位

这套文档面向「**有 Java 基础但没用过 Spring Boot**」的开发者，目标是：

1. 快速掌握 RuoYi-Vue-Plus 6.0.0-BETA 的整体架构
2. 深入理解权限（Sa-Token）和数据权限两大核心机制
3. 能够基于代码生成器进行二次开发
4. 掌握版本升级策略，避免二开代码被官方升级覆盖

## 阅读建议

**首次学习路径（推荐顺序）**：

```
00-总览与学习路径
  → 01-Maven多模块工程结构
  → 02-SpringBoot启动与配置
  → 03-common-core核心模块
  → 04-权限模块详解（Sa-Token）★ 重点
  → 09-数据权限专题 ★ 重点
  → 05-common-mybatis数据访问
  → 06-common-redis缓存与分布式
  → 07-common-web与log
  → 08-system业务模块
  → 10-代码生成器
  → 13-二次开发指南 ★ 实战
  → 14-版本升级机制 ★ 实战
```

**按需查阅**：11-工作流模块、12-定时任务、15-部署运维 为选读内容。

## 文档索引

| 序号 | 文档 | 内容 | 重要程度 |
|------|------|------|---------|
| 00 | [总览与学习路径](./00-总览与学习路径.md) | 项目定位、技术栈、模块全景、学习路径 | ★★★★★ |
| 01 | [Maven多模块工程结构](./01-Maven多模块工程结构.md) | 父子POM、BOM机制、版本统一、pluginManagement | ★★★★ |
| 02 | [SpringBoot启动与配置](./02-SpringBoot启动与配置.md) | 启动类、application.yml、环境隔离、自动装配 | ★★★★ |
| 03 | [common-core核心模块](./03-common-core核心模块.md) | R、PageResult、异常体系、工具类、SPI | ★★★★ |
| 04 | [权限模块详解（Sa-Token）](./04-权限模块详解.md) | 登录认证、Token存储、权限校验、客户端授权 | ★★★★★ |
| 05 | [common-mybatis数据访问](./05-common-mybatis数据访问.md) | BaseMapperPlus、PageQuery、QueryBuilder、多数据源 | ★★★★ |
| 06 | [common-redis缓存与分布式](./06-common-redis缓存与分布式.md) | Redisson、Spring Cache、限流、防重提交、分布式锁 | ★★★ |
| 07 | [common-web与log](./07-common-web与log.md) | 全局异常、XSS、CORS、操作日志、国际化 | ★★★ |
| 08 | [system业务模块](./08-system业务模块.md) | 用户/角色/菜单/部门/客户端/字典/OSS | ★★★★ |
| 09 | [数据权限专题](./09-数据权限专题.md) | @DataPermission、SpEL、SQL重写、6种数据范围 | ★★★★★ |
| 10 | [代码生成器](./10-代码生成器.md) | FreeMarker模板、AnyLine元数据、生成流程 | ★★★★ |
| 11 | [工作流模块](./11-工作流模块.md) | Warm-Flow + LiteFlow 编排 | ★★ |
| 12 | [定时任务](./12-定时任务.md) | SnailJob 客户端集成 | ★★ |
| 13 | [二次开发指南](./13-二次开发指南.md) | 新增业务模块完整步骤、命名约定、注解组合 | ★★★★★ |
| 14 | [版本升级机制](./14-版本升级机制.md) | 版本号策略、二开隔离、升级流程、冲突解决 | ★★★★★ |
| 15 | [部署运维](./15-部署运维.md) | Docker Compose、JVM参数、监控 | ★★ |

## 关键约定

为避免阅读歧义，本套文档使用以下约定：

- **代码引用**：所有代码片段均来自源码，路径标注于代码块上方
- **类名引用**：纯类名（如 `R`）指当前模块内类；全限定名（如 `org.dromara.common.core.domain.R`）指跨模块类
- **版本号**：未特别说明均指 `6.0.0-BETA`
- **路径**：相对路径相对于项目根目录 `/Users/white/workspace/code/references/RuoYi-Vue-Plus`
- **行号**：`Lxx` 表示源码第 xx 行，仅供定位参考，不同 commit 可能漂移

## 项目快速概览

```
RuoYi-Vue-Plus 6.0.0-BETA
├── Spring Boot 4.1.0 + Java 21
├── 权限认证：Sa-Token 1.45.0 + JWT
├── ORM：MyBatis-Plus 3.5.17 + MyBatis-Plus-Join
├── 缓存：Redisson 4.6.1 + Caffeine
├── 数据库：MySQL 8.4（也支持 PG/Oracle/SQLServer）
├── 工作流：Warm-Flow 1.8.9 + LiteFlow 2.16.0
├── 调度：SnailJob 2.0.0
├── AI：Snail AI 1.0.0 + Spring AI 2.0.0
├── 监控：Spring Boot Admin 4.1.2
├── 文档：SpringDoc 3.0.3
└── Excel：Apache Fesod 2.0.2（EasyExcel 孵化版）
```

模块拓扑：

```
ruoyi-admin（启动入口）
├── ruoyi-system（系统业务：用户/角色/菜单/部门/字典/OSS）
├── ruoyi-gen（代码生成器）
├── ruoyi-workflow（工作流，可选）
├── ruoyi-job（SnailJob 客户端示例）
├── ruoyi-demo（技术示例）
├── ruoyi-ai（Snail AI 客户端）
└── ruoyi-common（26 个公共子模块）
    ├── ruoyi-common-core（基础工具、常量、异常、SPI）
    ├── ruoyi-common-mybatis（MyBatis-Plus 扩展、数据权限）
    ├── ruoyi-common-redis（Redisson、缓存、限流、防重）
    ├── ruoyi-common-satoken（Sa-Token 集成）
    ├── ruoyi-common-security（路由拦截、客户端校验）
    ├── ruoyi-common-web（Web 基础、XSS、CORS、异常）
    ├── ruoyi-common-log（操作日志）
    └── ...（共 26 个子模块）

ruoyi-extend（独立部署的扩展应用）
├── ruoyi-monitor-admin（Spring Boot Admin 监控中心，端口 9090）
├── ruoyi-snailjob-server（SnailJob 调度服务端，端口 8800 + 17888）
└── ruoyi-snailai-server（Snail AI Agent 服务端，端口 8900 + 18888）
```

## 学习心态建议

1. **代码是真理**：本文档所有结论均来自源码验证，若文档与代码冲突，以代码为准
2. **不求快只求质量**：建议按推荐路径逐章精读，配合源码同步查看
3. **动手验证**：每读完一章，启动项目并在 IDE 中打断点跟踪一次完整流程
4. **二次开发先隔离**：在任何二开前，务必先阅读《14-版本升级机制》了解隔离策略
