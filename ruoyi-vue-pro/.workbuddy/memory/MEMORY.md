# 项目记忆 - ruoyi-vue-pro

## 项目位置
- 工作目录：`/Users/white/workspace/note/ruoyi-vue-pro`
- 源码位置：`/Users/white/workspace/code/references/ruoyi-vue-pro`
- 版本：2026.06-SNAPSHOT

## 学习文档
- 位置：`docs/ruoyi-vue-pro-学习文档/`
- 共 12 个 Markdown 文件，覆盖项目总览到二次开发指南
- 阅读顺序：00 → 01 → 02 → 03 → 04 → 05 → 08 → 09 → 10

## 关键技术栈
- JDK 17 / Spring Boot 3.5.15 / MyBatis Plus 3.5.16 / Druid 1.2.28
- Redisson 4.6.1 / Quartz / Lock4j 2.2.7 / Hutool 5.8.46
- 默认端口：server 48080, MySQL 3306, Redis 6379

## 默认账号
- admin / admin123（超级管理员）
- 默认租户 ID = 1

## 默认启用的 module（5 个）
- yudao-dependencies（BOM）
- yudao-framework（15 个 starter）
- yudao-server（启动入口）
- yudao-module-system（用户/权限/租户/字典/SMS/邮件/通知/OAuth2）
- yudao-module-infra（代码生成器/文件/Job/API日志/Config）

## 关键设计要点
1. **SPI 解耦**：framework 在 yudao-common 定义 `XxxCommonApi` 接口，业务模块实现
2. **多租户全链路**：Web/DB/Cache/MQ/Job 五层自动隔离，DO 继承 TenantBaseDO 即自动启用
3. **数据权限 SQL 重写**：基于 MyBatis-Plus DataPermissionInterceptor，含 DeptDataPermissionRule
4. **Token 双写**：MySQL + Redis 双写，Redis 优先读取
5. **三层 RBAC**：用户 → 角色 → 菜单（菜单含 permission 字段）

## 关键扩展点
- `BaseDO` / `TenantBaseDO`（DO 基类）
- `BaseMapperX<T>`（Mapper 基类）
- `LambdaQueryWrapperX<T>`（条件构造器）
- `JobHandler`（定时任务 SPI）
- `OAuth2TokenCommonApi` / `PermissionCommonApi` / `TenantCommonApi` 等 SPI 接口
- `@DataPermission` / `@TenantIgnore` / `@TenantJob` / `@PermitAll` / `@PreAuthorize("@ss.hasPermission(...)")`

## 数据库
- 48 张业务表 + 11 张 Quartz 表
- 表名前缀规范：system_* / infra_* / yudao_*（demo）
- 区分租户的表含 tenant_id 字段
- 全局共享表：system_menu / system_dict_type / system_tenant / system_oauth2_client / infra_*

## 二次开发流程
1. 新建 yudao-module-xxx 模块
2. 在根 pom.xml 与 yudao-server/pom.xml 注册
3. 用代码生成器生成 CRUD 代码（基于数据库表）
4. 调整生成的代码，补充业务逻辑、权限注解、错误码
5. 添加菜单和权限到 system_menu 表
