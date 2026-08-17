# 企业数据补录上传平台 — 最终方案 v2

> 综合 7 份不同 LLM 方案的精华，结合专业判断的最终版本
> 生成日期：2026-07-29

---

## 目录

- [一、文档评估与来源说明](#一文档评估与来源说明)
- [二、核心定位与命名](#二核心定位与命名)
- [三、整体架构](#三整体架构)
- [四、动态字段存储方案](#四动态字段存储方案)
- [五、权限模型（三层权限体系）](#五权限模型三层权限体系)
- [六、三种录入方式设计](#六三种录入方式设计)
- [七、流程审批](#七流程审批)
- [八、审计与版本控制](#八审计与版本控制)
- [九、认证与组织同步](#九认证与组织同步)
- [十、技术选型最终版](#十技术选型最终版)
- [十一、分阶段实施路线图](#十一分阶段实施路线图)
- [十二、关键坑点与风险防范](#十二关键坑点与风险防范)
- [十三、核心设计原则](#十三核心设计原则)

---

## 一、文档评估与来源说明

本方案综合了以下 7 份分析文档（按质量排序）：

| 文档 | 质量评级 | 核心贡献 |
|------|----------|----------|
| h.md | ⭐⭐⭐⭐⭐ | 领域建模最清晰，"单一 Schema 统一三种录入方式"是核心架构洞见；权限三层模型最完整 |
| q.md | ⭐⭐⭐⭐☆ | 最全面细致，19 章结构完整；MVP 路线图和设计原则总结很好 |
| k.md | ⭐⭐⭐⭐☆ | 三个认知修正一针见血；风险清单实用；与 RuoYi/DataEase 协同思考 |
| d.md | ⭐⭐⭐☆☆ | TanStack 生态落地最细；JSONB + GIN 索引的 SQL 示例具体 |
| s.md | ⭐⭐⭐☆☆ | 简洁务实，技术选型清晰；Univer/Formily 推荐判断准确 |
| c.md | ⭐⭐☆☆☆ | 企业级产品视角不错；混合模型提法有价值 |
| z.md | ⭐⭐☆☆☆ | 结构清晰，新手友好；但深度广度不足 |

**最佳文档：h.md** — 抓住了整个系统最核心的架构决策：三种录入方式共享同一个 Schema 和同一张数据表。

---

## 二、核心定位与命名

### 系统定位

**企业级数据补录与采集平台**

> 不是"上传系统"，而是"围绕某一类业务数据，提供多种录入方式，并支持权限、流程、审计、查询的统一数据入口"。

它是企业数据资产生命周期的采集端，价值在于：
- 替代 Excel 群传来传去的混乱模式
- 保证数据质量（校验、去重、审批）
- 全程留痕可追溯
- 统一权限管控

### 核心实体命名

**数据集（Dataset）** — 推荐

不叫"上传入口"，因为：
1. 太窄，会把架构带偏（真做成三套独立功能）
2. 它本质是"一个有结构的数据集合 + 多种录入方式 + 权限 + 流程"

一个数据集包含：
- 字段定义（Schema，版本化）
- 三种录入方式（可开关配置）
- 权限授权
- 流程配置（可选开启）
- 数据记录

### 核心架构原则（最重要的一句话）

> **一套 Schema，驱动三种录入方式、一套校验规则、一套权限、一套审计。**

三种录入方式是**同一个数据集的三条写入通道**，不是三个独立功能。

```
                    ┌─────────────────────────────┐
                    │      数据集 Dataset          │
                    │  (元数据 Schema + 版本化)     │
                    │  字段定义、校验规则、主键策略   │
                    └──────────┬──────────────────┘
            ┌──────────────────┼──────────────────┐
            ▼                  ▼                  ▼
      ┌───────────┐     ┌───────────┐     ┌───────────┐
      │  数据填报   │     │  批量上传   │     │  在线编辑   │
      │ 单笔表单录入 │     │ Excel 模板 │     │ 表格直接改 │
      └─────┬─────┘     └─────┬─────┘     └─────┬─────┘
            └──────────────────┼──────────────────┘
                               ▼
                  ┌─────────────────────────┐
                  │   统一写入服务 (唯一入口)   │
                  │  校验 → 流程 → 审计 → 入库  │
                  └─────────────────────────┘
```

---

## 三、整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                        前端层 (React + TanStack)              │
│  ┌──────────┬──────────┬──────────┬──────────┬──────────┐   │
│  │ Router   │ Query    │ Form     │ Table    │ Virtual  │   │
│  └──────────┴──────────┴──────────┴──────────┴──────────┘   │
│  ┌────────────────────┬─────────────────┬────────────────┐  │
│  │ 数据填报(Formily)   │ 批量上传(ExcelJS)│ 在线编辑(Univer)│  │
│  └────────────────────┴─────────────────┴────────────────┘  │
├─────────────────────────────────────────────────────────────┤
│                    统一写入服务 (唯一入口)                     │
│              校验 → 权限 → 流程 → 审计 → 入库                  │
├─────────────────────────────────────────────────────────────┤
│                      后端服务层                               │
│  ┌──────┬──────┬──────┬──────┬──────┬──────┬────────────┐  │
│  │元数据 │权限  │流程  │审计  │导入  │导出  │通知/待办    │  │
│  └──────┴──────┴──────┴──────┴──────┴──────┴────────────┘  │
├─────────────────────────────────────────────────────────────┤
│                    存储与中间件                               │
│  PostgreSQL(JSONB)  │  Redis  │  BullMQ  │  MinIO/S3       │
└─────────────────────────────────────────────────────────────┘
```

---

## 四、动态字段存储方案

### 方案选型：PostgreSQL JSONB + Schema 版本化 + 字段物化

这是所有文档的共识：
- ❌ EAV — 查询爆炸，性能差，不推荐
- ❌ 动态 DDL — 运维风险高，不适合配置化
- ✅ **JSONB + Schema 版本化** — 灵活性与性能的最佳平衡点

### 核心表结构

```sql
-- ============================================
-- 数据集定义
-- ============================================
CREATE TABLE datasets (
    id              UUID PRIMARY KEY,
    code            VARCHAR(64) UNIQUE NOT NULL,
    name            VARCHAR(255) NOT NULL,
    description     TEXT,
    status          VARCHAR(20) NOT NULL DEFAULT 'draft',
                    -- draft/published/archived
    current_schema_version INT NOT NULL DEFAULT 0,
    created_by      UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_by      UUID,
    updated_at      TIMESTAMPTZ
);

-- ============================================
-- Schema 版本（字段定义的版本化存储）
-- ============================================
CREATE TABLE dataset_schemas (
    id              UUID PRIMARY KEY,
    dataset_id      UUID NOT NULL REFERENCES datasets(id),
    version         INT NOT NULL,
    fields_json     JSONB NOT NULL,  -- 字段定义数组
    status          VARCHAR(20) NOT NULL DEFAULT 'draft',
    published_by    UUID,
    published_at    TIMESTAMPTZ,
    created_by      UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(dataset_id, version)
);

-- ============================================
-- 业务数据表（核心）
-- ============================================
CREATE TABLE dataset_records (
    id              UUID PRIMARY KEY,
    dataset_id      UUID NOT NULL REFERENCES datasets(id),
    schema_version  INT NOT NULL,    -- 写入时使用的 schema 版本
    data            JSONB NOT NULL DEFAULT '{}',  -- 所有业务字段
    status          VARCHAR(20) NOT NULL DEFAULT 'draft',
                    -- draft/submitted/reviewing/approved/rejected
    batch_id        UUID,            -- 批量导入时关联批次
    owner_id        UUID,            -- 数据归属人
    dept_id         UUID,            -- 归属部门（数据权限用）
    version         INT NOT NULL DEFAULT 1,  -- 乐观锁
    workflow_instance_id UUID,
    created_by      UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_by      UUID,
    updated_at      TIMESTAMPTZ,
    deleted_at      TIMESTAMPTZ      -- 软删除
);

-- 索引
CREATE INDEX idx_records_data_gin 
    ON dataset_records USING GIN (data jsonb_path_ops);
CREATE INDEX idx_records_dataset 
    ON dataset_records (dataset_id, status, dept_id);
```

### 字段定义 Schema（fields_json 结构）

```json
[
  {
    "key": "customer_code",
    "label": "客户编号",
    "type": "text",
    "required": true,
    "unique": true,
    "searchable": true,
    "materialized": true,
    "validation": {
      "maxLength": 32,
      "regex": "^[A-Z0-9]+$"
    }
  },
  {
    "key": "amount",
    "label": "金额",
    "type": "number",
    "required": true,
    "validation": {
      "min": 0,
      "precision": 2
    }
  },
  {
    "key": "industry",
    "label": "行业",
    "type": "select",
    "options": [
      { "label": "制造业", "value": "manufacturing" },
      { "label": "金融业", "value": "finance" }
    ]
  },
  {
    "key": "start_date",
    "label": "开始日期",
    "type": "date",
    "required": false
  }
]
```

### 支持的字段类型

| 类型 | 说明 |
|------|------|
| text | 单行文本 |
| textarea | 多行文本 |
| number | 数字（支持精度） |
| date / datetime | 日期 / 日期时间 |
| select | 单选下拉 |
| multi_select | 多选下拉 |
| cascader | 级联选择 |
| boolean | 开关/布尔 |
| file / image | 附件 / 图片 |
| user / dept | 人员选择 / 部门选择 |
| rich_text | 富文本（可选） |

### Schema 版本化的工作方式

1. 管理员修改字段 → 生成新的 schema 版本（v1 → v2）
2. 旧数据按 `schema_version` 用对应版本的 schema 渲染
3. 新数据用最新 schema 版本写入
4. 缺失字段显示为空或默认值，多余字段隐藏但保留
5. 可选：提供"数据补正"工具，异步将旧数据迁移到新版本

**为什么版本化很重要：**
- 字段改名后历史数据不会乱
- 表单布局变化不影响已有数据
- 可以回滚到旧版本
- 审计时知道当时的字段定义是什么样

### 字段物化（性能优化）

纯 JSONB 查询对于高频筛选/排序场景性能不足。解决方案：

**方式一：表达式索引（推荐起步）**
```sql
CREATE INDEX idx_record_customer_code 
ON dataset_records ((data->>'customer_code'));
```

**方式二：生成列（热字段提取为真实列）**
```sql
ALTER TABLE dataset_records
ADD COLUMN customer_code TEXT
GENERATED ALWAYS AS (data->>'customer_code') STORED;

CREATE INDEX idx_customer_code ON dataset_records(customer_code);
```

**管理方式：**
- 管理员在字段配置中标记"此字段需物化"
- 系统自动建表达式索引或生成列
- 访问模式稳定后，逐步优化索引策略

---

## 五、权限模型（三层权限体系）

你原来想的"五种角色"只是第一层。完整的权限是三维的：

```
第一层：平台角色        → 能不能进系统、能不能建数据集
第二层：数据集级权限    → 对某个数据集能用哪些操作
第三层：数据范围权限    → 能看到/改哪些行
第四层：字段级权限      → 能看到/改哪些字段
```

### 第一层：平台角色（全局）

| 角色 | 说明 |
|------|------|
| 平台管理员 | 全部权限，系统配置 |
| 数据集管理员 | 可创建/管理数据集 |
| 审计员 | 只读 + 审计日志查看 |
| 普通用户 | 基础访问，按授权使用数据集 |

### 第二层：数据集级授权（核心）

```sql
CREATE TABLE dataset_grants (
    id              UUID PRIMARY KEY,
    dataset_id      UUID NOT NULL REFERENCES datasets(id),
    principal_type  VARCHAR(20) NOT NULL,
                    -- user / dept / position / group / role
    principal_id    UUID NOT NULL,
    abilities       JSONB NOT NULL DEFAULT '[]',
                    -- ["view","form_fill","import","inline_edit",
                    --  "export","approve","admin"]
    data_scope      VARCHAR(20) NOT NULL DEFAULT 'all',
                    -- self / dept / dept_tree / custom / all
    field_policy_id UUID,       -- 字段权限策略（可选）
    created_by      UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(dataset_id, principal_type, principal_id)
);
```

**能力（abilities）清单：**

| 能力 | 说明 |
|------|------|
| `view` | 查看数据 |
| `form_fill` | 表单填报（新增） |
| `import` | 批量上传 |
| `inline_edit` | 在线编辑（修改/删除） |
| `export` | 导出数据 |
| `approve` | 审批 |
| `admin` | 数据集配置管理 |

### 第三层：数据范围权限

| 范围 | 说明 |
|------|------|
| `self` | 只能看自己创建/负责的数据 |
| `dept` | 本部门数据 |
| `dept_tree` | 本部门及下级部门 |
| `custom` | 自定义部门集合 |
| `all` | 全部数据 |

**实现方式对比：**

| 方式 | 优点 | 缺点 |
|------|------|------|
| 应用层 SQL 注入 WHERE | 灵活，可控，调试方便 | 依赖开发规范，容易漏 |
| PostgreSQL RLS | 数据库层面强制，最安全 | 配置复杂，调试困难 |

推荐：**应用层统一拦截 + SQL 构造**，开发快，可控性强。

### 第四层：字段级权限（进阶）

敏感字段的细粒度控制：

| 权限 | 说明 |
|------|------|
| 不可见 | 字段完全不显示 |
| 脱敏可见 | 如 138****1234 |
| 可见不可编辑 | 只读 |
| 可编辑 | 正常读写 |

使用场景：
- 手机号、身份证号对普通用户脱敏
- 金额字段仅管理层可见明文
- 薪资字段对 HR 外的人员隐藏

---

## 六、三种录入方式设计

**核心原则：共享同一套 Schema，同一套校验规则，同一张数据表。**

### 统一校验层：Zod

把字段 schema 用 **Zod** 描述 → 同时驱动：
1. 表单校验（前端实时）
2. Excel 行校验（上传后）
3. 在线编辑校验（单元格级）
4. 后端入库校验（最终防线）

**一份定义，四处复用，杜绝规则漂移。**

---

### 1. 数据填报（单笔录入）

**表单引擎：Formily 2.x + Designable**

**为什么不自己写？**
- 表单设计器 + 联动引擎 + 校验引擎 = 至少 2 个月工作量
- Formily 阿里开源，生态成熟
- 有官方设计器 `@formily/designable`
- 与 AntD 官方桥接

**功能清单：**
- 暂存草稿（支持多次编辑后提交）
- 实时校验（失焦即校验，Zod 驱动）
- 字段联动（显示/隐藏、计算、级联、默认值）
- 提交后进入审批流（如开启）
- 重复提交防护
- 提交成功后查看详情

**一期简化建议：**
- 先不做可视化拖拽设计器
- 用"字段列表配置"的方式（字段类型、必填、默认值、枚举项、显示顺序）
- 表单按栅格自动布局
- 后期再加拖拽设计器

---

### 2. 批量上传（Excel 导入）

**设计为导入任务（Import Job），不是简单接口。**

#### 完整流程

```
用户下载模板 → 填写Excel → 上传文件 → 创建导入任务
                                              ↓
                                    后端异步解析（BullMQ）
                                              ↓
                                    逐行校验（同一套 Zod 规则）
                                              ↓
                                    生成校验报告
                                    ┌───────────────┐
                                    │ 成功 N 条     │
                                    │ 失败 M 条     │
                                    │ 下载错误报告  │
                                    └───────────────┘
                                              ↓
                                    用户确认 → 正式入库
                                              ↓
                                    若开启流程 → 批次进入审批
```

#### 关键功能

| 功能 | 说明 |
|------|------|
| 模板动态生成 | 按 schema 生成 Excel，带表头说明、下拉枚举、数据验证 |
| 模板版本绑定 | 模板带 schema_version，上传时校验版本，旧模板拒绝 |
| 异步处理 | 大文件不阻塞，前端轮询进度 |
| 逐行错误报告 | 行号 + 列名 + 错误原因，精确到单元格 |
| 错误报告下载 | 导出带错误标注的 Excel，用户修正后重新上传 |
| 去重策略可配 | 新增 / 更新 / 新增或更新(upsert) / 跳过重复 / 报错 |
| 批次管理 | 谁传的、多少成功多少失败、支持整批回滚 |
| 导入模式 | 追加 / 覆盖 / 按唯一键 upsert |

#### 导入批次表结构

```sql
CREATE TABLE import_batches (
    id              UUID PRIMARY KEY,
    dataset_id      UUID NOT NULL REFERENCES datasets(id),
    file_id         UUID NOT NULL,         -- 对象存储中的文件
    schema_version  INT NOT NULL,
    mode            VARCHAR(20) NOT NULL,  -- insert / update / upsert / skip
    status          VARCHAR(20) NOT NULL,
                    -- parsing / validating / pending_confirm /
                    -- importing / success / failed
    total_rows      INT,
    success_count   INT NOT NULL DEFAULT 0,
    fail_count      INT NOT NULL DEFAULT 0,
    error_file_id   UUID,
    created_by      UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ
);

-- 导入行详情（用于错误报告）
CREATE TABLE import_records (
    id              UUID PRIMARY KEY,
    batch_id        UUID NOT NULL REFERENCES import_batches(id),
    row_no          INT NOT NULL,
    data            JSONB,
    errors          JSONB,  -- [{field, message}]
    status          VARCHAR(20) NOT NULL,  -- valid / invalid / imported
    record_id       UUID,   -- 成功后关联的记录 ID
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

---

### 3. 在线编辑

**分两期实现：**

#### 一期：轻量在线编辑

基于 **TanStack Table + 行内编辑**：
- 行内编辑单元格
- 单元格级校验，错误高亮
- 乐观锁防冲突
- 批量删除、批量修改列值
- 分页 + 筛选 + 排序
- 保存按钮提交变更集

适合：少量数据改动，简单字段

#### 二期：类 Excel 在线编辑

集成 **Univer**（Luckysheet 原团队重构，Apache-2.0）：
- 复制粘贴 Excel 区域
- 批量填充、拖拽填充
- 撤销重做（Undo/Redo）
- 冻结列、筛选、排序
- 公式支持
- 多人协同（可选）

适合：重度编辑场景，用户习惯 Excel 操作

#### 关键设计：审批中的数据不可编辑

- 数据进入审批流后 → 锁定，不可编辑
- 修改已通过的数据 → 生成变更草稿 → 重新走审批
- 这是企业数据严肃性的保障

---

## 七、流程审批

### 选型建议：自研轻量状态机

**不建议一上来就上 Flowable / Camunda：**
- 太重，学习成本高
- 95% 的补录审批场景就是线性流程
- BPMN 引擎 25~60 张表，运维复杂度高

**建议：**
- 一期：自研可配置状态机（2~3 周开发量）
- 抽象成 `FlowEngine` 接口
- 未来流程复杂了再替换为 warm-flow / Flowable

### 流程模型

```
数据集可独立配置流程：
┌──────────┐    ┌──────────┐    ┌──────────┐
│  录入/提交 │ →  │   复核   │ →  │   审批   │ → 已通过
└──────────┘    └──────────┘    └──────────┘
                      ↓               ↓
                   驳回到上一步    驳回到起点
```

### 节点配置项

每个节点可配置：
- **节点名称**（如"部门复核"、"数据管理员审批"）
- **审批人类型**：
  - 指定用户
  - 指定角色
  - 指定岗位
  - 部门负责人
  - 发起人上级
  - 发起人同部门某角色
- **处理模式**：单人处理 / 会签（全部通过） / 或签（任一通过）
- **驳回策略**：退回发起人 / 退回上一节点 / 退回指定节点
- **超时时间**（可选）：超时自动通过 / 升级到上级

### 审批粒度（重要决策）

| 录入方式 | 审批粒度 | 原因 |
|----------|----------|------|
| 表单填报 | 单条记录 | 单笔录入，逐条审批合理 |
| 在线编辑 | 单条记录 | 修改单条，逐条审批 |
| 批量上传 | **批次** | 万行数据逐条审批不现实 |

**批量上传的审批：**
- 整个批次作为一个审批对象
- 审批通过后，批次内数据正式生效
- 可配合抽样复核（审批人可抽查部分数据）

### 流程表结构

```sql
-- 流程定义（数据集级配置）
CREATE TABLE workflow_definitions (
    id              UUID PRIMARY KEY,
    dataset_id      UUID NOT NULL UNIQUE,
    enabled         BOOLEAN NOT NULL DEFAULT false,
    nodes_json      JSONB NOT NULL,  -- 节点定义数组
    transitions_json JSONB NOT NULL, -- 流转规则
    created_by      UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 流程实例
CREATE TABLE workflow_instances (
    id              UUID PRIMARY KEY,
    dataset_id      UUID NOT NULL,
    record_id       UUID,            -- 单条记录流程
    batch_id        UUID,            -- 批次流程
    current_node_id VARCHAR(64),
    status          VARCHAR(20) NOT NULL,
                    -- pending / running / approved / rejected / cancelled
    started_by      UUID NOT NULL,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ
);

-- 流转历史
CREATE TABLE workflow_history (
    id              UUID PRIMARY KEY,
    instance_id     UUID NOT NULL 
                    REFERENCES workflow_instances(id),
    from_node       VARCHAR(64),
    to_node         VARCHAR(64),
    action          VARCHAR(20) NOT NULL,
                    -- submit / approve / reject / transfer / withdraw
    comment         TEXT,
    operator_id     UUID NOT NULL,
    operator_name   VARCHAR(100),
    operated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 待办任务
CREATE TABLE workflow_tasks (
    id              UUID PRIMARY KEY,
    instance_id     UUID NOT NULL,
    node_id         VARCHAR(64) NOT NULL,
    assignee_type   VARCHAR(20) NOT NULL, -- user / role / dept / position
    assignee_id     UUID,
    status          VARCHAR(20) NOT NULL, -- pending / completed / cancelled
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at    TIMESTAMPTZ
);
```

### 通知与待办

流程不能没人通知，否则等于没流程：

- **待办列表**：我的待办、我发起的、我已办的、抄送我的
- **消息通知**：飞书 / 企业微信 / 邮件
- **超时提醒**：可配置超时时间，超时自动提醒
- **催办功能**：发起人可催办审批人

---

## 八、审计与版本控制

**这是企业级平台和玩具的分水岭，必须做。**

采用两层模型，各有分工：

```
字段级审计日志 → 回答"谁在什么时候改了哪个字段，从什么改成什么"
记录版本快照 → 回答"第 N 版的完整数据是什么样的"，支持版本对比
```

### 第一层：字段级审计日志（append-only）

```sql
CREATE TABLE audit_logs (
    id              UUID PRIMARY KEY,
    dataset_id      UUID NOT NULL,
    record_id       UUID NOT NULL,
    field_key       VARCHAR(64),
                    -- NULL 表示整行操作 / 状态变更
    old_value       JSONB,
    new_value       JSONB,
    action          VARCHAR(30) NOT NULL,
                    -- create / update / delete / status_change /
                    -- approve / reject / import / export
    channel         VARCHAR(20) NOT NULL,
                    -- form / import / inline / admin / approval / api
    batch_id        UUID,
    workflow_instance_id UUID,
    actor_id        UUID NOT NULL,
    actor_name      VARCHAR(100),
    ip              INET,
    user_agent      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 索引
CREATE INDEX idx_audit_record ON audit_logs (record_id, created_at DESC);
CREATE INDEX idx_audit_dataset ON audit_logs (dataset_id, created_at DESC);
CREATE INDEX idx_audit_actor ON audit_logs (actor_id, created_at DESC);
```

**实现方式：应用层统一拦截**
- 所有写入强制走统一的 `DataWriteService`
- 事务内同时写业务表 + audit_log + record_version
- JSON diff 生成字段级变更
- 优势：能拿到完整的业务上下文（操作人、通道、审批实例）

### 第二层：记录版本快照

```sql
CREATE TABLE record_versions (
    id              UUID PRIMARY KEY,
    record_id       UUID NOT NULL 
                    REFERENCES dataset_records(id),
    version         INT NOT NULL,
    schema_version  INT NOT NULL,
    data_snapshot   JSONB NOT NULL,
    change_summary  TEXT,              -- 本次变更概述
    source          VARCHAR(20) NOT NULL,
                    -- form / import / inline / approval / admin
    workflow_instance_id UUID,
    created_by      UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(record_id, version)
);
```

**支持的能力：**
- 查看历史版本列表
- 对比两个版本的差异（字段级 diff）
- 查看某个版本的完整数据
- 一键回滚（三期，慎重实现）

### 性能与存储考虑

- 审计写入走**异步**（不阻塞主流程）
- 按**时间分区**（月/季）
- 定期**归档**到冷存储（超过 1 年的审计日志）
- 版本快照可以只保留 N 个版本（如最近 20 版），更早的合并或归档

---

## 九、认证与组织同步

### 认证层

- 走 **OIDC 授权码 + PKCE** 模式
- 前端 SPA 不存 token，走 BFF 模式（HttpOnly Cookie）
- 后端用成熟库校验（`openid-client` / Spring Security OAuth2）
- 不自己保存密码，完全依赖企业认证中心

### 组织同步（很多人漏掉的点）

OAuth2/OIDC 主要解决"认证"（你是谁），但不提供完整的组织架构。

权限依赖部门/岗位/用户组，所以需要：

**同步来源（选一个）：**
- 企业 IAM / HR 系统 API
- 飞书 / 钉钉 / 企业微信 通讯录 API
- AD / LDAP
- SCIM 协议

**同步内容：**
- 用户（基本信息、在职状态）
- 部门树（层级关系）
- 岗位
- 用户组
- 上下级汇报关系

**实现方式：**
- 定时同步任务（如每天凌晨全量 + 每小时增量）
- 本地建快照表
- 权限计算用本地数据（不依赖实时调用 IdP）

---

## 十、技术选型最终版

### 前端（TanStack 全家桶 + 关键补位）

| 模块 | 选型 | 说明 |
|------|------|------|
| 框架 | React 18 + TypeScript + Vite | 标配 |
| 路由 | TanStack Router | 类型安全，文件式路由 |
| 服务端状态 | TanStack Query | 缓存、乐观更新、轮询 |
| 表单状态 | TanStack Form | 系统级表单（登录、配置页等） |
| 表格 | TanStack Table + Virtual | 列表、在线编辑一期 |
| 全局状态 | Zustand | 轻量够用 |
| UI 组件 | Ant Design 5 | 企业级，Formily 官方桥接 |
| 样式 | Tailwind CSS（可选） | 灵活定制 |
| **表单设计器** | **Formily 2.x + Designable** | 阿里开源，生态成熟 |
| **在线表格二期** | **Univer** | Luckysheet 团队新作，Apache-2.0 |
| Excel 前端解析 | SheetJS (xlsx) | 上传预览用 |
| 校验 | Zod | 前后端共用，一套定义四处复用 |
| 工具库 | Lodash-es / Day.js | 常用工具 |

### 后端

**主推荐：NestJS（TypeScript 全栈）**
- 前后端语言统一，Schema 定义可共享
- 模块化好，依赖注入清晰
- 适合配置化系统
- 与 TanStack 生态配合最佳

**备选：Spring Boot（Java）**
- 如果团队 Java 栈
- 或已有 RuoYi / 类似底座
- 流程引擎、权限生态更成熟

### 基础设施

| 组件 | 选型 | 说明 |
|------|------|------|
| 数据库 | PostgreSQL 16+ | JSONB + GIN + RLS，企业首选 |
| 缓存 | Redis | 会话、导入进度、权限缓存 |
| 消息队列 | BullMQ（Redis 驱动） | 批量导入、导出、通知 |
| 对象存储 | MinIO / S3 / OSS | Excel 文件、附件、导出文件 |
| 认证 | 企业 OAuth2 / OIDC | 接入现有认证中心 |

---

## 十一、分阶段实施路线图

### Phase 1 — MVP 核心闭环（6~8 周）

> 目标：先跑通"配置字段 → 填表 → 查询"的核心链路

- ✅ OAuth2 登录 + 用户/组织同步
- ✅ 数据集 CRUD + 字段配置（JSON Schema）
- ✅ 数据填报（Formily 渲染 + Zod 校验）
- ✅ 数据列表查询 + 分页 + 筛选
- ✅ 数据详情页
- ✅ 数据集级授权（功能权限）
- ✅ 基础操作审计
- ✅ 数据导出（Excel）

### Phase 2 — 批量上传 + 审计增强（4~6 周）

- ✅ Excel 模板动态生成 + 下载
- ✅ 批量上传（异步解析 + 进度 + 校验报告）
- ✅ 错误报告下载 + 修正重传
- ✅ 去重策略（upsert / skip / error）
- ✅ 导入批次管理 + 批次回滚
- ✅ 字段级变更日志 + 记录版本快照
- ✅ Schema 版本化
- ✅ 模板版本校验

### Phase 3 — 在线编辑 + 流程审批（4~6 周）

- ✅ 轻量在线编辑（TanStack Table 行内编辑）
- ✅ 乐观锁 + 冲突处理
- ✅ 自研轻量流程引擎（录入-复核-审批）
- ✅ 待办 / 已办列表
- ✅ 流程通知（飞书 / 邮件）
- ✅ 审批中数据锁定
- ✅ 草稿保存

### Phase 4 — 权限深化 + 高级特性（4~6 周）

- ✅ 行级数据权限
- ✅ 字段级权限 + 脱敏
- ✅ 软删除 + 回收站
- ✅ 附件字段
- ✅ 数据字典 / 码表
- ✅ 数据质量统计看板
- ✅ 导出权限控制 + 水印

### Phase 5 — 持续迭代

- 类 Excel 在线编辑（Univer）
- 可视化表单设计器（拖拽式）
- 复杂流程（会签、条件分支、转交、委托）
- 数据血缘 + 下游消费 API
- AI 辅助录入（智能匹配、异常检测）
- 移动端适配（H5 填报 + 审批）
- 数据质量中心 / 填报率统计
- 与 DataEase 等 BI 工具对接

---

## 十二、关键坑点与风险防范

| # | 坑点 | 严重性 | 应对方案 |
|---|------|--------|----------|
| 1 | 没有数据权限，所有人看所有数据 | 🔴 高 | 行级权限 + 部门隔离，一期不做二期必补 |
| 2 | Schema 变更后历史数据错乱 | 🔴 高 | Schema 版本化，旧数据按旧版本渲染 |
| 3 | 批量上传同步处理，大文件超时 | 🔴 高 | 异步队列 + 进度轮询 + 流式解析 |
| 4 | 三种录入方式各玩各的，数据不一致 | 🔴 高 | 统一 Schema + 统一写入服务 + 统一校验 |
| 5 | 审批中数据被修改，审批形同虚设 | 🔴 高 | 审批锁定 + 变更走新草稿 + 重新审批 |
| 6 | 没有唯一键，重复导入数据翻倍 | 🟡 中 | 业务唯一键配置 + upsert/skip 策略 |
| 7 | 在线编辑并发冲突，数据互相覆盖 | 🟡 中 | 乐观锁（version 字段）+ 冲突提示 |
| 8 | Excel 脏数据（格式混乱、枚举不统一） | 🟡 中 | 模板下拉约束 + 后端强校验 + 错误报告 |
| 9 | 导出比查看更敏感，数据泄露风险 | 🟡 中 | 导出单独授权 + 脱敏 + 水印 + 审计 |
| 10 | 审计表膨胀飞快 | 🟡 中 | 时间分区 + 冷归档 + 异步写入 |
| 11 | Excel 公式注入 | 🟢 低 | 导出转义特殊字符（= + - @ 开头） |
| 12 | 管理员权限过大，滥用风险 | 🟢 低 | 管理员操作审计 + 敏感操作二次确认 |
| 13 | 字段停用后历史数据怎么办 | 🟢 低 | 软删除字段，历史数据仍可见，新数据不校验 |
| 14 | 组织架构变动后权限不回收 | 🟡 中 | 定时同步组织 + 权限实时计算 + 离职自动回收 |
| 15 | 大数据量下 JSONB 查询性能差 | 🟡 中 | 表达式索引 + 生成列物化 + 热点字段优化 |

---

## 十三、核心设计原则

**这 7 条原则是整个系统的"宪法"，开发过程中必须遵守。**

### 1. Schema 统一原则
三种录入方式共享同一套 Schema 定义、同一套校验规则。绝不允许各玩各的。

### 2. 写入唯一原则
所有数据变更必须经过统一写入服务，不允许绕过（不允许直接操作数据库）。

### 3. 版本化原则
Schema、模板、流程定义、数据记录——一切配置变更都要版本化。

### 4. 权限后端原则
前端只控制展示，权限校验必须在后端统一做。永远不要只靠前端隐藏按钮。

### 5. 审计必达原则
一切写操作都要留痕，字段级变更可追溯。审计日志是 append-only，不可修改删除。

### 6. 批次化原则
导入导出都要有批次概念，便于追踪、回滚、审计。

### 7. 渐进增强原则
先做轻量版，再逐步加强。不要一上来就上重型方案（Univer、BPMN 引擎、拖拽设计器）。

---

*本方案为 v2 版本，基于 7 份不同 LLM 的分析文档综合提炼。*
