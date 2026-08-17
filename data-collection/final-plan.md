# 企业内部数据补录平台 · 最终方案

> 综合 7 份 LLM 方案评审与补充研究后的定稿
> 日期：2026-07-29

---

## 第一部分：七份文档评估结论

### 1.1 总排名

| 排名 | 文档 | 评分(10) | 一句话评价 |
|---|---|---|---|
| 🥇 1 | **k.md** | 9.0 | 最专业、最有决断力，核心抽象最正确，且深度契合你的技术上下文 |
| 🥈 2 | **h.md** | 8.8 | 领域模型最严谨，工程细节最扎实，决策点提得好 |
| 🥉 3 | **q.md** | 8.2 | 覆盖面最全、坑清单最丰富，但冗长且选型不决断 |
| 4 | z.md | 7.5 | 实战派清单，"下游消费"观点是全场亮点，深度一般 |
| 5 | d.md | 7.0 | 精炼正确，SQL 示例实在，但整体偏薄 |
| 6 | c.md | 6.5 | 战略视野最好（数据治理定位），战术深度不足 |
| 7 | s.md | 6.0 | 广度尚可，但有粘贴杂质、工期过于乐观、个别判断矛盾 |

### 1.2 评估维度与逐份点评

评估维度：核心抽象正确性、技术准确性、决断力、覆盖面、与你现有上下文（RuoYi 选型 / DataEase / 银行内网）的契合度、可落地性。

**k.md（最佳）**
- 亮点一：提出**「一个数据集 + 三条写入通道 + 统一写入服务」**的抽象——三种录入方式写入同一份数据，校验/流程/审计收敛到唯一的 `DataWriteService`。这是 7 份文档里架构上最深刻的洞察，直接决定了系统后期的可维护性。
- 亮点二：**高频字段物化**警告——"纯 JSONB 全表扫描 + 报表超时，是这个架构半夜报警的头号原因"，并要求设计期就定好物化字段。这是只有踩过坑的人才会写的建议。
- 亮点三：**风险清单**——范围蔓延（"这个平台本质是半个低代码平台，要克制"）、权限矩阵 UI 地狱、流程粒度选错、Excel 脏数据，全部命中要害。
- 亮点四：与你现有积累的协同——直接建议以 RuoYi-Vue-Plus 为底座、Casbin 思路做三层权限、补录数据物化视图接 DataEase，形成"采集→治理→消费"闭环。
- 小瑕疵：Univer 放到 V2 略保守（但结合"范围蔓延"的警告，这个保守是对的）。

**h.md（极强，第二）**
- 亮点一：**Submission（提交/批次）作为一等公民**——表单=1 条、Excel=1 批次、在线编辑每次保存=1 次提交，流程挂在 Submission 上。比 k 的流程粒度分析更精细。
- 亮点二：**Zod 单一事实源**——一份 schema 驱动表单校验、Excel 行校验、在线编辑校验、后端入库校验，"杜绝规则漂移"。
- 亮点三：审计表**时间分区 + 冷归档**的性能提醒；末尾 **6 个待确认决策问题**非常专业。
- 风险点：主推 TanStack Start（全栈 Node）+ TanStack DB，这两个都偏新，对银行内网项目和你的 Java 栈积累不是最优；文档有"飞书/飞书"重复笔误。若你最终决定走 Node 全栈路线，h.md 就是最佳方案。

**q.md（最全，第三）**
- 覆盖无人能及：Excel 公式注入、日期格式混乱、枚举值不统一、字段停用策略、管理员权限过大、**草稿态/正式态/变更态**（解决"审批中的数据还能不能改"这一灵魂问题）、导出治理（脱敏/水印/审批）。
- 缺点：1.4 万字冗长重复；技术选型给三套方案（A/B/C）没有替你拍板；"先做配置后做设计器"的判断正确但散在文中不突出。

**z.md（第四）**
- 全场最佳观点：**"没有下游，平台就是数据坟墓"**——补录数据的 API 开放、推送数仓、Webhook 必须一期就规划。
- AI 辅助（Excel 列智能匹配、异常检测）、监控告警、数据质量看板是它独有的补充。
- 缺点：核心设计（权限三层、流程、审计）深度不如 k/h/q。

**d.md（第五）**
- 正确、精炼，JSONB 的 GIN 索引、授权表、审计表 SQL 都给了；模板版本化、乐观锁、异步导入都点到。
- 缺点：后端"Node/Go/Java 皆可"没有决断；缺批次回滚、组织同步、下游消费。

**c.md（第六）**
- 战略定位最高：把系统定义为"企业数据采集与治理平台"，提出**数据发布机制（采集库→审核→正式库）**和数据字典，并联想到与你 DataEase / AI Control Plane 的关联，视野值钱。
- 缺点：流程直接推荐 Flowable/Camunda 过重；技术细节最浅；排版碎片化。

**s.md（第七）**
- 优点：动态字段方案对比多给了"宽表预留列"和 ClickHouse 两个选项；表单设计器"IT 配置 vs 业务自建"的决策分析务实；打分形式直观。
- 硬伤：文中夹带"06:05 回复 white: + 完整提问原文"的聊天粘贴杂质，审稿不仔细；MVP 2-4 周工期严重乐观；一边说 TanStack Table 不是电子表格、一边说它是在线编辑核心，自相矛盾。

### 1.3 最终方案的取材

以 **k.md 为骨架**（统一写入服务、三层权限、风险清单、RuoYi/DataEase 协同），吸收 **h.md** 的领域模型与批次抽象、**q.md** 的坑清单与变更态设计、**z.md** 的下游消费与监控、**c.md** 的数据发布机制，并修正各文档的偏差（流程不上 BPMN、一期不上 Univer、后端锁定 Java 栈）。以下为定稿。

---

## 第二部分：最终方案

## 1. 产品定位与核心抽象

### 1.1 定位

**企业级数据补录与采集平台**——一个以"动态 Schema"为核心、聚焦"采集 + 权限 + 流程 + 审计"的轻量级低代码平台。

两条边界（防止范围蔓延，务必守住）：
- ❌ 不做通用页面搭建、不做报表设计器——报表和可视化是 DataEase 的事
- ❌ 不做完整 BPMN 工作流平台——只做补录场景的线性轻审批

### 1.2 命名

- 平台：**数据补录平台**（Data Collection Platform）
- 你说的"上传入口"，定名为：**数据集（Dataset）**，管理端菜单可叫"采集管理"。业界对应物：简道云的"表单应用"、DataEase 的"数据集"、多维表格的"数据表"。用"数据集"命名还有个好处：与你们 BI 语境一致，后续接 DataEase 天然顺畅。

### 1.3 核心抽象（整个系统最重要的一张图）

```mermaid
flowchart TB
    DS["数据集 Dataset<br/>版本化 Schema：字段 / 校验 / 主键策略 / 字典"]
    DS --> CH1["数据填报<br/>单笔表单录入"]
    DS --> CH2["批量上传<br/>Excel 模板导入"]
    DS --> CH3["在线编辑<br/>表格增删改查"]
    CH1 --> UWS["统一写入服务 DataWriteService<br/>鉴权 → 校验 → 流程 → 审计 → 入库"]
    CH2 --> UWS
    CH3 --> UWS
    UWS --> DB[("PostgreSQL<br/>data_record (JSONB)")]
    UWS --> AUDIT["审计：change_log + record_version"]
    UWS --> FLOW["流程：workflow_instance"]
```

**关键认知修正**：三种录入方式不是三个入口，而是**一个数据集的三条写入通道**。所有数据必须经统一写入服务入库——这就是权限、校验、流程、审计只需要建一套的原因。

### 1.4 六条设计原则（贯穿全文）

1. **一切录入方式共享同一套 Schema**——填报、导入、在线编辑的数据完全同构
2. **一切写入必经统一写入服务**——不允许任何旁路直接写库
3. **一切数据变更都有来源**——form / import / inline / approval / api / admin
4. **一切配置变更都版本化**——Schema、Excel 模板、流程定义
5. **历史数据按历史 Schema 渲染**——不用新结构强行解释旧数据
6. **前端只做展示控制，后端统一鉴权**——永不靠隐藏按钮做权限

---

## 2. 领域模型与核心表结构

### 2.1 核心实体

| 实体 | 说明 |
|---|---|
| `dataset` | 数据集：名称、编码、状态（设计/发布/停用/归档）、开关（三种通道、流程、导出）、填报时间窗口 |
| `dataset_schema` | Schema 版本：字段定义 JSON，每次变更产生新版本（draft/published/archived） |
| `data_record` | 数据记录：固定系统列 + `data JSONB`，全平台统一一张表 |
| `submission` | 提交/批次：填报=1 条、导入=1 文件、在线编辑每次保存=1 次；流程与审计的挂载点 |
| `import_job` | 导入任务：异步解析状态、成功/失败数、错误报告文件、冲突策略 |
| `record_version` | 行版本快照：每次变更的整行快照，支持查看/对比/回滚 |
| `change_log` | 字段级变更日志（append-only）：谁、何时、哪个字段、旧值→新值、来源通道 |
| `workflow_instance / workflow_task` | 流程实例与节点任务：当前节点、处理人、意见、耗时 |
| `grant` | 授权：主体(部门/岗位/员工/用户组) × 数据集 × 能力 × 数据范围 × 字段策略 |
| `dict / dict_item` | 数据字典：下拉枚举统一维护，模板下拉与表单下拉同源 |
| `org_snapshot` | 组织快照：从 HR/AD/认证中心定时同步的部门/岗位/人员 |
| `operation_log` | 操作日志：登录、查看、导出、授权变更、Schema 发布等 |

### 2.2 核心表 DDL（PostgreSQL）

```sql
-- 数据集
CREATE TABLE dataset (
  id              BIGSERIAL PRIMARY KEY,
  code            VARCHAR(64) NOT NULL UNIQUE,
  name            VARCHAR(128) NOT NULL,
  status          VARCHAR(16) NOT NULL DEFAULT 'design',  -- design/published/disabled/archived
  current_schema_version INT NOT NULL DEFAULT 0,
  allow_form      BOOLEAN NOT NULL DEFAULT TRUE,
  allow_import    BOOLEAN NOT NULL DEFAULT TRUE,
  allow_inline    BOOLEAN NOT NULL DEFAULT TRUE,
  flow_enabled    BOOLEAN NOT NULL DEFAULT FALSE,
  flow_def        JSONB,                    -- 流程定义（节点/审批人规则/驳回策略）
  unique_keys     JSONB,                    -- 业务唯一键 ["store_code"] 或联合唯一
  import_conflict_strategy VARCHAR(16) DEFAULT 'error',   -- error/skip/upsert
  time_window     JSONB,                    -- 填报时间窗口（如月底关账后禁止补录）
  owner_dept_id   VARCHAR(64),
  created_by      VARCHAR(64) NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ
);

-- Schema 版本
CREATE TABLE dataset_schema (
  id              BIGSERIAL PRIMARY KEY,
  dataset_id      BIGINT NOT NULL REFERENCES dataset(id),
  version         INT NOT NULL,
  status          VARCHAR(16) NOT NULL DEFAULT 'draft',  -- draft/published/archived
  fields          JSONB NOT NULL,           -- 字段定义数组（见 3.2）
  published_by    VARCHAR(64),
  published_at    TIMESTAMPTZ,
  UNIQUE (dataset_id, version)
);

-- 数据记录（统一数据堆表）
CREATE TABLE data_record (
  id              BIGSERIAL PRIMARY KEY,
  dataset_id      BIGINT NOT NULL REFERENCES dataset(id),
  schema_version  INT NOT NULL,             -- 写入时的 schema 版本
  data            JSONB NOT NULL DEFAULT '{}',
  status          VARCHAR(16) NOT NULL DEFAULT 'draft',  -- draft/pending_review/pending_approve/effective/rejected
  submission_id   BIGINT,                   -- 最近一次提交批次
  owner_id        VARCHAR(64),              -- 创建人
  dept_id         VARCHAR(64),              -- 归属部门（数据权限过滤）
  version         INT NOT NULL DEFAULT 1,   -- 乐观锁
  deleted_at      TIMESTAMPTZ,              -- 软删除
  created_by      VARCHAR(64) NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_by      VARCHAR(64),
  updated_at      TIMESTAMPTZ
);
CREATE INDEX idx_record_dataset ON data_record (dataset_id, dept_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_record_status  ON data_record (dataset_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_record_data    ON data_record USING GIN (data jsonb_path_ops);

-- 提交/批次
CREATE TABLE submission (
  id              BIGSERIAL PRIMARY KEY,
  dataset_id      BIGINT NOT NULL,
  channel         VARCHAR(16) NOT NULL,     -- form/import/inline
  file_id         VARCHAR(64),              -- 导入时的文件
  file_hash       VARCHAR(64),              -- 幂等：防重复上传
  total_count     INT,
  status          VARCHAR(16) NOT NULL,     -- draft/in_flow/approved/rejected/rolled_back
  submitted_by    VARCHAR(64) NOT NULL,
  submitted_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 导入任务
CREATE TABLE import_job (
  id              BIGSERIAL PRIMARY KEY,
  submission_id   BIGINT NOT NULL,
  dataset_id      BIGINT NOT NULL,
  schema_version  INT NOT NULL,             -- 模板版本校验
  mode            VARCHAR(16) NOT NULL,     -- insert/update/upsert/skip
  status          VARCHAR(16) NOT NULL,     -- parsing/validating/importing/done/failed
  total_rows      INT, success_rows INT, failed_rows INT,
  error_file_id   VARCHAR(64),              -- 行级错误报告（Excel）
  created_by      VARCHAR(64) NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at     TIMESTAMPTZ
);

-- 行版本快照
CREATE TABLE record_version (
  id              BIGSERIAL PRIMARY KEY,
  record_id       BIGINT NOT NULL,
  version         INT NOT NULL,
  schema_version  INT NOT NULL,
  data            JSONB NOT NULL,           -- 整行快照
  change_summary  VARCHAR(512),
  source          VARCHAR(16) NOT NULL,     -- form/import/inline/approval/api
  submission_id   BIGINT,
  created_by      VARCHAR(64) NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (record_id, version)
);

-- 字段级变更日志（按月分区）
CREATE TABLE change_log (
  id              BIGSERIAL PRIMARY KEY,
  dataset_id      BIGINT NOT NULL,
  record_id       BIGINT NOT NULL,
  field_key       VARCHAR(64),              -- NULL = 整行/状态变更
  old_value       JSONB,
  new_value       JSONB,
  change_type     VARCHAR(16) NOT NULL,     -- create/update/delete/status_change
  source          VARCHAR(16) NOT NULL,
  submission_id   BIGINT,
  flow_instance_id BIGINT,
  operator_id     VARCHAR(64) NOT NULL,
  operator_name   VARCHAR(64),
  operated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  ip              VARCHAR(64)
) PARTITION BY RANGE (operated_at);

-- 授权矩阵
CREATE TABLE grant (
  id              BIGSERIAL PRIMARY KEY,
  dataset_id      BIGINT NOT NULL,
  subject_type    VARCHAR(16) NOT NULL,     -- dept/post/user/group
  subject_id      VARCHAR(64) NOT NULL,
  can_view        BOOLEAN DEFAULT FALSE,
  can_form        BOOLEAN DEFAULT FALSE,
  can_import      BOOLEAN DEFAULT FALSE,
  can_inline      BOOLEAN DEFAULT FALSE,
  can_export      BOOLEAN DEFAULT FALSE,
  can_approve     BOOLEAN DEFAULT FALSE,
  can_admin       BOOLEAN DEFAULT FALSE,    -- 项目级管理员
  row_scope       VARCHAR(16) DEFAULT 'all',-- all/dept/dept_tree/self/custom
  row_scope_value JSONB,                    -- custom 时的部门集合
  field_rules     JSONB,                    -- [{"field":"phone","policy":"masked"|"readonly"|"hidden"}]
  UNIQUE (dataset_id, subject_type, subject_id)
);

-- 流程实例与任务
CREATE TABLE workflow_instance (
  id              BIGSERIAL PRIMARY KEY,
  dataset_id      BIGINT NOT NULL,
  target_type     VARCHAR(16) NOT NULL,     -- record/submission
  target_id       BIGINT NOT NULL,
  status          VARCHAR(16) NOT NULL,     -- running/approved/rejected/cancelled
  current_node    VARCHAR(64),
  started_by      VARCHAR(64) NOT NULL,
  started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at     TIMESTAMPTZ
);
CREATE TABLE workflow_task (
  id              BIGSERIAL PRIMARY KEY,
  instance_id     BIGINT NOT NULL,
  node_key        VARCHAR(64) NOT NULL,
  node_name       VARCHAR(64),
  assignee_type   VARCHAR(16),              -- user/role/post/dept_leader/parent
  assignee_id     VARCHAR(64),
  action          VARCHAR(16),              -- approve/reject/transfer
  comment         VARCHAR(1024),
  handled_by      VARCHAR(64),
  handled_at      TIMESTAMPTZ
);
```

### 2.3 ER 关系图

```mermaid
erDiagram
    dataset ||--o{ dataset_schema : "版本化"
    dataset ||--o{ data_record : "包含"
    dataset ||--o{ grant : "授权"
    dataset ||--o{ submission : "接收"
    submission ||--o{ data_record : "写入"
    submission ||--o| import_job : "导入任务"
    data_record ||--o{ record_version : "快照"
    data_record ||--o{ change_log : "字段变更"
    submission ||--o| workflow_instance : "批次流程"
    data_record ||--o| workflow_instance : "行流程"
    workflow_instance ||--o{ workflow_task : "节点"
```

---

## 3. 动态结构方案：不改表结构怎么做到（你最关心的问题）

### 3.1 四方案终评

| 方案 | 原理 | 优点 | 致命伤 | 结论 |
|---|---|---|---|---|
| EAV | 每字段值一行 | 最灵活 | 查询 Join 爆炸、报表没法写 | ❌ |
| 动态 DDL | 真 ALTER TABLE | 查询性能最好 | DDL 风险、多表管理复杂、版本回滚难 | ❌（不做主方案） |
| 宽表预留列 | str1~str50 | 可索引 | 字段上限、语义混乱 | ❌ |
| **元数据 + JSONB** | 结构存元数据，数据存 JSONB | 加字段=改元数据，零 DDL | JSONB 内字段筛选性能弱 | ✅ **采用，配字段物化** |

### 3.2 推荐设计的五个关键决策点

**① Schema 版本化**
每次字段变更（新增/停用/改类型/改枚举/改必填）产生一个新 Schema 版本；每条 `data_record` 记录写入时的 `schema_version`。历史数据永远按当时的 Schema 渲染，新数据按新 Schema 校验——改结构不伤历史数据。

**② 字段 Key 用不可变标识**
JSONB 里的 key 用 `field_api_name`（如 `f_amount`），**不用中文显示名**，避免改名丢数据。显示名只是 key 上的 label 属性。

**③ 高频字段物化（设计期就要规划，不要等报警）**
管理员可把高频筛选/排序/报表字段"提升"为真实列：

```sql
-- 方式一：生成列（推荐）
ALTER TABLE data_record
  ADD COLUMN v_store_code TEXT GENERATED ALWAYS AS (data->>'store_code') STORED;
CREATE INDEX idx_record_store_code ON data_record (dataset_id, v_store_code);

-- 方式二：表达式索引（轻量）
CREATE INDEX idx_record_amount ON data_record (((data->>'amount')::numeric));
```

列表筛选、BI 报表只走物化列；通用检索走 GIN。**业务唯一键必须物化并建唯一索引**（或在统一写入服务中应用层查重）。

**④ 新增必填字段的存量数据策略（最容易踩的坑）**
Schema 发布新版本时若含新增必填字段，必须三选一：
- 存量数据允许为空（查询展示为"-"）
- 发布时批量回填默认值（异步任务）
- 下次编辑该记录时强制补录

**⑤ MySQL 退路**
若行里强制 MySQL 8：用 `JSON` 列 + 生成列 + 虚拟列索引，能力约为 PG 的 80%，方案架构不变。

### 3.3 Schema 字段定义示例（dataset_schema.fields）

```json
[
  {
    "key": "store_code",
    "label": "门店编码",
    "type": "text",
    "required": true,
    "unique": true,
    "materialized": true,
    "searchable": true,
    "validation": { "maxLength": 32, "regex": "^[A-Z0-9]+$" }
  },
  {
    "key": "open_date",
    "label": "开业日期",
    "type": "date",
    "required": false
  },
  {
    "key": "store_type",
    "label": "门店类型",
    "type": "select",
    "dictCode": "store_type",
    "required": true
  },
  {
    "key": "contract_file",
    "label": "合同扫描件",
    "type": "file",
    "required": false
  },
  {
    "key": "commission_rate",
    "label": "佣金比例",
    "type": "number",
    "validation": { "min": 0, "max": 100 },
    "visibleIf": "store_type == 'direct'"
  }
]
```

字段类型体系一期支持：`text / textarea / number / money / date / datetime / select / multi_select / radio / checkbox / file / image / user / dept / cascader / sub_table(二期)`。

---

## 4. 三条写入通道的详细设计

### 4.1 数据填报（单笔录入）

- **一期做"结构化字段配置"，不做自由拖拽画布**。字段列表 + 类型 + 校验 + 显示顺序 + 简单分栏，已解决 80% 企业补录需求；自由画布是成本黑洞，二期再评估。
- 渲染器：**Formily 2.x**（JSON Schema 驱动、有官方设计器 `@formily/designable`、与 AntD 官方桥接）。若 UI 选 shadcn 则 TanStack Form + 自研薄渲染层（见 §11 决策点）。
- 必备能力：草稿暂存（status=draft）、必填/格式实时校验、字段联动（visibleIf）、防重复提交（提交令牌 + 按钮防抖）、提交后按配置进入流程。

### 4.2 批量上传（重点设计，绝不等于"上传→入库"）

```mermaid
flowchart LR
    A["下载模板<br/>绑定 schema_version"] --> B["用户填写 Excel"]
    B --> C["上传文件<br/>file_hash 幂等校验"]
    C --> D["创建 import_job<br/>异步队列解析"]
    D --> E["逐行校验<br/>类型/必填/枚举/唯一键/跨字段"]
    E --> F{"校验结果"}
    F -->|全部通过| G["写入 data_record<br/>生成 record_version + change_log"]
    F -->|部分错误| H["部分成功 + 错误报告 Excel<br/>行号+列+原因，可下载"]
    H --> B
    G --> I{"数据集开启流程?"}
    I -->|是| J["批次级流程：复核→审批<br/>通过后整批生效"]
    I -->|否| K["直接生效"]
```

关键设计点：
1. **模板绑定 Schema 版本**：模板内嵌隐藏 `schema_version`，Schema 变更后旧模板拒收并提示重新下载——否则错列/丢字段
2. **异步任务**：上传即返回 jobId，后端 EasyExcel 流式解析（10 万行不爆内存），前端轮询进度
3. **行级错误报告**：标注行号 + 字段 + 原因的可下载 Excel，用户修正后重传
4. **冲突策略可配**：遇到业务唯一键已存在 → 报错 / 跳过 / 覆盖更新（upsert），管理员按数据集配置
5. **幂等**：文件 hash 防重复上传；同一 job 重试不产生重复数据
6. **批次回滚**：按 submission 整批回滚（软删除 + 审计记录），导入错误有后悔药
7. **Excel 脏数据防御**：模板加列保护 + 数据验证下拉；后端二次强校验（用户会粘贴合并单元格、公式、隐藏列）；导出时防公式注入（`=`/`+`/`-`/`@` 开头转义）

### 4.3 在线编辑（少量数据改动）

- **一期：TanStack Table 行内编辑**——分页/虚拟滚动、单元格校验、行保存、乐观锁。够用且可控。
- **二期（可选）：Univer**——若用户强烈要求类 Excel 体验（复制粘贴、批量填充、公式）。Luckysheet 已停更，Univer 是其继任者（Apache-2.0）。注意其包体积与集成复杂度。
- **乐观锁**：`UPDATE ... WHERE id=? AND version=?`，冲突时提示"数据已被他人修改，请刷新"。不要上 CRDT 协同编辑。
- **变更集提交**：单元格编辑在本地累积，失焦/定时批量提交，change_log 记录到单元格级而非整行覆盖。
- **与流程的交互**：已生效数据的修改，按数据集配置走"直接改+留痕"或"生成变更草稿重新审批"（见 §6.4）。

---

## 5. 统一校验引擎

校验规则定义在 Schema 里，**三条通道 + 服务端共用同一份规则**——否则 Excel 导入会绕过表单校验灌进脏数据。

| 层级 | 规则 | 示例 |
|---|---|---|
| 字段级 | 类型/必填/长度/范围/正则/枚举/唯一 | 手机号格式、金额 ≥ 0 |
| 跨字段 | 字段间逻辑 | 结束日期 ≥ 开始日期 |
| 跨系统 | 外部数据存在性 | 客户号须在核心系统存在、人员须在职 |
| 业务规则 | 可配置表达式（二期脚本沙箱） | `amount <= budget` |

实现：Java 侧写一个 Schema 驱动的 `ValidationEngine`（规则编译为校验器链），前端渲染器从同一 Schema 生成实时校验。**服务端校验是最终防线，前端校验只是体验优化。**

---

## 6. 权限体系（三层，缺一不可）

### 6.1 三层模型

```
第 1 层 平台角色   → 谁能进管理端、建数据集：平台管理员 / 数据集管理员 / 审计员 / 普通用户
第 2 层 对象授权   → 数据集 × 主体(部门/岗位/员工/用户组) × 能力(查看/填报/导入/编辑/导出/审批/管理)
第 3 层 数据权限   → 行级（全部/本部门/本部门及下级/仅本人/自定义）+ 字段级（可见/只读/脱敏/隐藏）
```

你原设的"角色：只能查看/填报/上传/编辑/管理员"本质是第 2 层的能力项，一人可持有多个。**导出是独立能力项**——查看脱敏数据、导出明文是银行场景最常见的泄露路径，导出必须单独授权 + 水印 + 审计日志。

### 6.2 落地要点

- 后端统一鉴权切面：所有数据接口先算"当前用户对该数据集的有效能力集 + 行范围 SQL 条件 + 字段策略"，查询时注入 WHERE（复用 RuoYi-Vue-Plus 数据权限切面思路，你的 Casbin 研究可用在这里）
- 授权配置 UI 防"矩阵地狱"：提供用户组默认模板 + 按部门整组授权
- **项目级管理员**：某部门的老白可以被设为单个数据集的管家，不必什么都是超管

### 6.3 组织同步（权限的前提，多数人漏掉）

OAuth2/OIDC 只解决"你是谁"，**不给你完整组织架构**。必须建组织同步任务：
- 来源：HR 系统 / AD / 认证中心目录 API，定时同步到 `org_snapshot`（部门树、岗位、人员、在职状态、上下级）
- 授权主体引用快照中的稳定 ID；人员离职/调岗后权限自动失效或回收
- 流程的动态审批人（"发起人的部门负责人"）也依赖这份快照

### 6.4 流程中数据的可编辑模型（q.md 的重要洞察）

进入审批的数据必须锁定，否则审批形同虚设：

- **草稿态**：用户暂存，可随意改
- **流程中**：锁定，不可编辑/删除/重复提交；管理员可强制撤回（留痕）
- **已生效（正式态）**：修改策略按数据集配置——不重要数据可直接改（留痕）；重要数据生成**变更草稿**，审批通过后覆盖正式版
- **已驳回**：解锁，修改后重新提交

---

## 7. 流程引擎

### 7.1 选型：自研可配置状态机，不上 BPMN

你的场景（录入→复核→审批）是线性轻审批，自研状态机 2~3 周落地、完全可控；Flowable/Camunda 学习成本高且引入几十张引擎表，是杀鸡用牛刀。**但把引擎抽象成 `FlowEngine` 接口**——未来若出现会签/条件分支/自由跳转等复杂需求，可平滑替换为 warm-flow（国产轻量、RuoYi 生态有现成集成）。

### 7.2 状态机

```mermaid
stateDiagram-v2
    [*] --> 草稿
    草稿 --> 待复核: 提交
    待复核 --> 待审批: 复核通过
    待复核 --> 已驳回: 驳回
    待审批 --> 已生效: 审批通过
    待审批 --> 已驳回: 驳回
    已驳回 --> 草稿: 修改后重新提交
    待复核 --> 草稿: 发起人撤回
    已生效 --> [*]
```

### 7.3 两个关键设计决策

1. **流程粒度**（选错会出生产事故）：填报/在线编辑**按行**走流程；批量导入**按批次**走一次流程（万行导入生成万条流程实例是灾难），驳回时可整批驳回或标注错误行
2. **流程配置绑定在数据集上**：每个数据集独立开关流程、配置节点，不做全局一套

### 7.4 节点配置能力

- 处理人类型：指定人 / 角色 / 岗位 / 部门负责人 / 发起人上级（依赖组织快照）
- 处理模式：单人 / 会签 / 或签（二期）
- 驳回策略：退回发起人 / 退回上一节点 / 退回指定节点
- 超时：提醒 / 自动转交（二期）
- **通知待办是流程的生命线**：待办列表 + 驳回/待审通知（邮件/企业微信），没有通知流程会死等人

---

## 8. 审计与版本（不用犹豫：必须做，是立身之本）

**没有审计留痕的补录平台，和群发 Excel 收数据没有区别。** 银行场景下这是内控刚需。

### 8.1 三层审计模型

| 层 | 表 | 内容 | 回答的问题 |
|---|---|---|---|
| 操作日志 | `operation_log` | 登录/查看/导出/授权变更/Schema 发布 | 谁用过系统、干过什么 |
| 版本快照 | `record_version` | 每次变更的整行快照 + 来源 + 关联批次/审批单 | 这条数据某时点全貌、可对比可回滚 |
| 字段级变更 | `change_log` | 字段级 diff：旧值→新值、来源通道 | 这个字段谁在何时从什么改成什么 |

### 8.2 实现方式：应用层拦截（不要触发器/CDC）

- ❌ 数据库触发器：拿不到操作人、通道、审批单号等业务上下文
- ❌ CDC（Debezium/binlog）：技术华丽，同样丢业务上下文，运维成本高
- ✅ **统一写入服务在事务内同时写业务表 + record_version + change_log（JSON diff 生成字段级变更）**——"统一写入服务"抽象的第二重价值在这里兑现

### 8.3 配套设计

- 任何一条数据可展示**完整时间线**：谁创建（从哪个通道）→ 谁改了什么 → 谁复核谁审批（意见）→ 谁导出过
- `change_log` 增长极快：**按月分区 + 定期冷归档**；审计写入异步/批量，不阻塞主流程
- 版本回滚一期只做"查看历史 + 对比 + 复制旧值"，一键回滚涉及权限/审批/关联数据，二期再做
- 管理员操作同样全量审计；删除/导出需二次确认

---

## 9. 认证接入（OAuth 2.0 / OIDC）

- 前端：**授权码 + PKCE**；token 不落地 localStorage，HttpOnly Cookie 承载会话
- 后端：Spring Security OAuth2 Resource Server，JWKS 端点校验 JWT
- **确认认证中心是否支持 OIDC**（标准 userinfo / id_token）；若只是裸 OAuth2，需约定用户信息接口
- 本地用户表只存工号映射，不存密码；部门/岗位依赖 §6.3 的组织快照

---

## 10. 数据下游消费（补录的数据给谁用——没有下游，平台就是数据坟墓）

一期就要规划好出口，按优先级：

1. **物化视图 → DataEase**：一键把 JSONB 摊平为物化视图/宽表（物化字段在 §3.2 已规划），DataEase 直接建数据集做仪表盘——与你们现有 BI 闭环，**这是最快产生管理价值的路径**
2. **定时推送 MPP 数仓**：补录数据落入贴源层 base 表，供佣金台账等下游作业消费
3. **开放 API**：REST 查询接口（按数据集 + 行权限过滤），供其他系统调用或"机器补录"写入
4. **Webhook**：审批生效后通知下游系统（二期）

---

## 11. 技术选型定案

| 层 | 选型 | 备选/说明 |
|---|---|---|
| 前端框架 | React 18 + TypeScript + Vite | — |
| 路由/数据/表格/表单/虚拟滚动 | **TanStack Router / Query / Table / Form / Virtual** | 题设既定 |
| UI 组件库 | **Ant Design 5** | Formily 官方桥接；备选 shadcn + Tailwind（则表单用 TanStack Form + 自研渲染层） |
| 表单渲染/设计器 | **Formily 2.x + @formily/designable** | 省 2-3 个月自研工作量 |
| 在线表格 | 一期 **TanStack Table 行内编辑**；二期可选 **Univer** | Handsontable/AG Grid Enterprise 收费 |
| Excel | 后端 **EasyExcel**（流式解析/模板生成/列保护/下拉）；前端 SheetJS 仅做预览 | 模板生成放后端，保证与 Schema 一致 |
| **后端** | **Spring Boot 3 + Java 21，基于 RuoYi-Vue-Plus 底座** | 用户/角色/部门/字典/参数/定时任务/Sa-Token 白送；与你 DataEase 二开同栈；比从 0 写后端省一半时间 |
| ORM | MyBatis-Plus（RuoYi 自带） | JSONB 用 TypeHandler |
| **数据库** | **PostgreSQL 16**（JSONB + GIN + 生成列 + 分区） | MySQL 8 退路：JSON + 生成列，能力 80% |
| 流程 | 自研状态机（`FlowEngine` 接口） | 复杂化后换 warm-flow |
| 异步/任务 | RuoYi 定时任务 + 数据库队列表起步；量大后 RabbitMQ/RocketMQ | 导入解析、通知、组织同步、回填任务 |
| 缓存/锁 | Redis（字典缓存、提交令牌、分布式锁） | RuoYi 自带 |
| 对象存储 | MinIO（Excel 模板/导入文件/错误报告/附件字段） | — |
| 认证 | OIDC 授权码 + PKCE；Spring Resource Server 校验 JWT | — |

---

## 12. 风险清单与对策

| # | 风险 | 对策 |
|---|---|---|
| 1 | JSONB 查询性能（报表超时） | 设计期定物化字段；唯一键必物化；BI 走物化视图 |
| 2 | 范围蔓延成"半个低代码平台" | 守住边界：不做页面搭建、不做报表设计器、一期不做自由画布 |
| 3 | Excel 脏数据（合并单元格/公式/隐藏列） | 模板列保护 + 数据验证 + 后端强校验 + 导出防公式注入 |
| 4 | 流程粒度选错（万行导入=万条流程） | 行流程与批次流程分开 |
| 5 | 权限矩阵 UI 复杂 | 用户组默认模板 + 整组授权 |
| 6 | Univer 体积与集成复杂度 | 一期不上，TanStack Table 行内编辑兜底 |
| 7 | Schema 变更影响在途审批数据 | Schema 版本化 + 在途数据按提交时版本走完流程 |
| 8 | 组织同步缺失导致授权失效 | org_snapshot 定时同步 + 离职自动回收 |
| 9 | 审计表膨胀拖垮主库 | 按月分区 + 异步写 + 冷归档 |

---

## 13. 分期路线图（按 1 后端 + 1 前端估算）

| 阶段 | 内容 | 工期 |
|---|---|---|
| **P1 · MVP** | OIDC 登录 + 组织同步；数据集 CRUD + 字段配置 + Schema 版本发布；数据填报（Formily）；数据列表/详情/导出；对象授权（第 2 层）+ 基础角色；统一写入服务 + 基础 change_log；**建议首个试点：境外佣金台账补录** | 6~8 周 |
| **P2 · 批量上传** | Excel 模板生成（绑定版本）+ 异步导入 + 行级错误报告 + 冲突策略 + 批次回滚；record_version 快照；导出水印与审计 | 3~4 周 |
| **P3 · 流程 + 在线编辑** | 状态机（行/批次双粒度）+ 待办 + 通知；在线编辑（行内编辑 + 乐观锁）；行级数据权限 + 字段级只读/脱敏；审批锁定与变更草稿 | 4~6 周 |
| **P4 · 价值放大** | 物化视图接 DataEase；MPP 数仓推送；开放 API / Webhook；数据质量看板（填报率/驳回率/错误率）；监控告警；按需：Univer、H5 填报、AI 辅助（Excel 列智能匹配/异常检测） | 持续 |

到 P3 结束约 3.5~4.5 个月，平台即具备完整企业级能力；P1 结束就能用真实业务试点验证。

---

## 14. 待你确认的关键决策点

1. **数据库**：能否用 PostgreSQL？（强制 MySQL 则按 §3.2⑤ 降级）
2. **后端底座**：确认以 RuoYi-Vue-Plus 为底座？（你的选型研究结论直接复用）
3. **UI 体系**：AntD 5 + Formily（推荐）还是 shadcn + TanStack Form？
4. **审批粒度**：确认"填报/编辑按行、导入按批次"？
5. **行级数据权限**：首个试点（佣金台账）是否需要"分行只看本分行"？
6. **认证中心**：是否支持 OIDC？能否提供组织/岗位同步接口？
7. **数据去向**：下游第一优先级是 DataEase 物化视图，还是 MPP 贴源层推送？
8. **规模预估**：单数据集最大行数（万级/十万级/百万级）？影响索引与分区策略

---

## 附：一条数据的完整生命周期（端到端走查）

```
管理员创建数据集「境外佣金台账」→ 配置字段(schema v1) + 唯一键(机构号+月份)
  → 授权：分行岗[填报+导入, 本分行数据]；总行岗[查看全部+导出+审批]
  → 开启流程：复核(分行主管) → 审批(总行)
        ↓
分行用户 OIDC 登录 → 按 grant 看到入口
  → [填报] Formily 渲染 → 校验 → 统一写入服务 → data_record(v1) + change_log
  → [导入] 下载模板(v1) → 上传 → import_job 异步解析 → 错误报告 → 批次提交
        ↓
提交后记录锁定 → 分行主管待办通知 → 复核通过 → 总行审批 → 已生效
        ↓
每次变更：record_version 快照 + change_log 字段级 diff（来源/批次/审批单号齐全）
        ↓
物化视图 → DataEase 数据集 → 佣金监控仪表盘；定时推送 MPP base 层
```
