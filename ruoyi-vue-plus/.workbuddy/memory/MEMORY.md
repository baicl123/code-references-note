# 项目长期记忆

## 项目概况
- **项目类型**：RuoYi-Vue-Plus 学习笔记项目
- **工作目录**：/Users/white/workspace/note/ruoyi-vue-plus
- **源码参考**：/Users/white/workspace/code/references/RuoYi-Vue-Plus（6.0.0-BETA，分支 6.X）

## 文档产出
- 17 个 Markdown 学习文档，约 300KB，位于 `docs/` 目录
- 重点章节：04-权限模块详解、09-数据权限专题、13-二次开发指南、14-版本升级机制
- 索引文件：docs/README.md

## 用户背景与偏好
- 用户白春礼（white），南洋商业银行技术部门
- 有 Java 基础但没用过 Spring Boot
- 香港繁体中文偏好，简洁专业风格，祈使句指令
- "代码是真理"——遇到文档冲突以代码实际状态为准
- 不求快只求质量，要求完整、彻底、全面、真实
- 食不厌精脍不厌细，文档要细

## 关键技术决策
- RuoYi-Vue-Plus 6.0.0-BETA：Spring Boot 4.1 + Java 21 + Sa-Token 1.45
- 代码生成器已从 Velocity 迁移到 FreeMarker（fm/ 目录）
- 表结构读取用 AnyLine ORM 统一抽象
- 数据权限：@DataPermission + SpEL + JSqlParser
- 工作流：Warm-Flow + LiteFlow 编排
- 二开隔离策略：独立业务模块 + 扩展点 + AOP 增强

## 后续工作
- 用户阅读文档后可能要求补充某些细节
- 可能开始实际的二次开发工作
- 版本升级相关：6.X 还在 BETA 阶段，需关注官方 release
