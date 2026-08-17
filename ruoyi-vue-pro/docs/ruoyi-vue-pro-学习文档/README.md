# 芋道 ruoyi-vue-pro 学习文档（基于源码梳理）

> 本文档基于源码 `/Users/white/workspace/code/references/ruoyi-vue-pro`（版本 `2026.06-SNAPSHOT`）实际梳理。
> 所有结论可追溯到具体文件与行号，未做任何推测。
>
> **目标读者**：准备基于本项目进行二次开发的工程师。
> **范围**：聚焦默认启用的 5 个 module（dependencies / framework / server / system / infra），不深入 member/bpm/pay/mall/crm/erp/iot/mes/wms/im/ai/report/mp 等默认禁用的业务模块。

## 文档导航

按学习路径推荐阅读顺序：

| # | 文档 | 内容 | 阅读优先级 |
|---|---|---|---|
| 00 | [项目总览](./00-项目总览.md) | 项目定位、技术栈、顶层架构、SPI 解耦机制 | ⭐⭐⭐⭐⭐ 必读 |
| 01 | [快速启动](./01-快速启动.md) | 环境准备、数据库初始化、配置、启动、登录 | ⭐⭐⭐⭐⭐ 必读 |
| 02 | [目录结构与分层](./02-目录结构与分层.md) | 顶层目录、framework 15 个 starter、system/infra 内部分层 | ⭐⭐⭐⭐ 推荐 |
| 03 | [框架层 yudao-framework](./03-框架层-framework.md) | 15 个 starter 详解（common/web/security/mybatis/redis/mq/job/tenant/data-permission/ip/excel/monitor/protection/test/websocket） | ⭐⭐⭐⭐⭐ 必读 |
| 04 | [系统模块 system](./04-系统模块-system.md) | Auth/OAuth2/Permission/Tenant/User/Dict/SMS/Mail/Notify/Social/Logger | ⭐⭐⭐⭐⭐ 必读 |
| 05 | [基础设施模块 infra](./05-基础设施模块-infra.md) | 代码生成器/File/Job/API日志/数据源/Config/Redis监控/WebSocket/Admin | ⭐⭐⭐⭐ 推荐 |
| 06 | [启动与配置](./06-启动与配置.md) | application.yaml 分组、profile 差异、关键开关 | ⭐⭐⭐⭐ 推荐 |
| 07 | [数据库设计](./07-数据库设计.md) | 48 张表清单、字段规范、多数据库支持 | ⭐⭐⭐ 按需 |
| 08 | [二次开发指南](./08-二次开发指南.md) | 新增模块、代码生成器使用、手工新增 Controller、常见业务场景 | ⭐⭐⭐⭐⭐ 必读 |
| 09 | [扩展点与 SPI 速查](./09-扩展点与SPI.md) | 所有可扩展接口汇总 | ⭐⭐⭐⭐ 推荐 |
| 10 | [常见问题与避坑](./10-常见问题与避坑.md) | 启动/多租户/数据权限/安全/DB/Redis/MQ/Job/部署等坑 | ⭐⭐⭐⭐ 推荐 |

## 快速决策树

根据你的目标选择阅读路径：

```
你是初次接触本项目？
  → 00 → 01 → 02 → 03 → 04 → 05 → 08

你已熟悉，要快速做二次开发？
  → 08 → 09 → 05（代码生成器）

你遇到问题要排查？
  → 10 → 06（配置）→ 03/04（机制）

你要改造认证/权限/多租户？
  → 03（framework）→ 04（system）→ 09（SPI）

你要支持新数据库？
  → 07（数据库设计）→ sql/tools/convertor.py
```

## 核心知识点速记

### 默认启用 5 个 module
- `yudao-dependencies`（BOM，仅 pom）
- `yudao-framework`（15 个 starter）
- `yudao-server`（启动入口，几乎无业务）
- `yudao-module-system`（用户/权限/租户/字典/SMS/邮件/通知/OAuth2）
- `yudao-module-infra`（代码生成/文件/Job/API日志/Config）

### 技术栈版本
- JDK 17 / Spring Boot 3.5.15 / MyBatis Plus 3.5.16 / Druid 1.2.28
- Redisson 4.6.1 / Quartz / Lock4j 2.2.7 / Hutool 5.8.46
- 支持 MySQL/PostgreSQL/Oracle/SQLServer/DM8/Kingbase/OpenGauss/HighGo 8 套数据库

### 核心架构特点
1. **模块化**：根 pom 默认只启用 system + infra，其他业务模块注释禁用
2. **SPI 解耦**：framework 定义 `XxxCommonApi` 接口，业务模块实现，framework 反向调用
3. **多租户全链路**：Web/DB/Cache/MQ/Job 五层自动隔离
4. **数据权限 SQL 重写**：基于 MyBatis-Plus `DataPermissionInterceptor`，含内置的部门数据权限规则
5. **代码生成器**：基于数据库表一键生成 Controller/Service/Mapper/DO/VO + 前端代码
6. **三层 RBAC**：用户 → 角色 → 菜单（菜单含 permission 字段）

### 默认账号
- `admin / admin123`（超级管理员）
- 默认租户 ID = 1

### 默认端口
- yudao-server: 48080
- MySQL: 3306
- Redis: 6379

### 关键 SPI 接口（必须由 system/infra 实现）
- `OAuth2TokenCommonApi`（认证）
- `PermissionCommonApi`（权限+数据权限）
- `TenantCommonApi`（租户校验）
- `DictDataCommonApi`（字典查询）
- `OperateLogCommonApi`（操作日志）
- `ApiAccessLogCommonApi` / `ApiErrorLogCommonApi`（API 日志）

### 关键扩展点
- `BaseDO` / `TenantBaseDO`（DO 基类）
- `BaseMapperX<T>`（Mapper 基类）
- `LambdaQueryWrapperX<T>`（条件构造器，xxxIfPresent 方法）
- `@DataPermission` / `DataPermissionUtils.executeIgnore()`
- `@TenantIgnore` / `TenantUtils.executeIgnore()`
- `JobHandler`（定时任务 SPI）
- `AuthorizeRequestsCustomizer`（URL 安全规则）
- `DeptDataPermissionRuleCustomizer`（部门数据权限配置）

### 标准权限注解
```java
@PermitAll                                    // 免登录
@PreAuthorize("@ss.hasPermission('xxx')")    // 权限校验
@PreAuthorize("@ss.hasRole('super_admin')")  // 角色校验
@DataPermission(enable = false)               // 禁用数据权限
@TenantIgnore                                 // 忽略租户
@TenantJob                                    // 定时任务遍历所有租户
```

### 标准业务文件清单
```
controller/admin/{domain}/{Domain}Controller.java
controller/admin/{domain}/vo/{Domain}SaveReqVO.java
controller/admin/{domain}/vo/{Domain}PageReqVO.java
controller/admin/{domain}/vo/{Domain}RespVO.java
service/{domain}/{Domain}Service.java
service/{domain}/{Domain}ServiceImpl.java
dal/dataobject/{domain}/{Domain}DO.java
dal/mysql/{domain}/{Domain}Mapper.java
convert/{domain}/{Domain}Convert.java（可选）
enums/ErrorCodeConstants.java
```
