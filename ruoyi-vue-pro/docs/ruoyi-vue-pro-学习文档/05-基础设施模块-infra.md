# 05 - 基础设施模块 yudao-module-infra

> 路径：`yudao-module-infra/src/main/java/cn/iocoder/yudao/module/infra/`
> 涵盖：代码生成器、文件存储、定时任务、API 日志、数据源管理、Config、Redis 监控、WebSocket、Spring Boot Admin

## 1. 数据表清单（infra 模块共 11 张表，全部 `@TenantIgnore`）

| 表 | DO 类 | 说明 |
|---|---|---|
| `infra_codegen_table` | `CodegenTableDO` | 代码生成表定义 |
| `infra_codegen_column` | `CodegenColumnDO` | 代码生成字段定义 |
| `infra_config` | `ConfigDO` | 参数配置 |
| `infra_data_source_config` | `DataSourceConfigDO` | 数据源配置（密码加密） |
| `infra_file` | `FileDO` | 文件记录 |
| `infra_file_config` | `FileConfigDO` | 文件存储配置 |
| `infra_file_content` | `FileContentDO` | 文件内容（DB 存储专用） |
| `infra_job` | `JobDO` | 定时任务配置 |
| `infra_job_log` | `JobLogDO` | 定时任务执行日志 |
| `infra_api_access_log` | `ApiAccessLogDO` | API 访问日志 |
| `infra_api_error_log` | `ApiErrorLogDO` | API 错误日志 |

> **关键**：infra 模块的所有表都不区分租户，是全局共享的基础设施数据。

---

## 2. 代码生成器 Codegen（核心功能）

### 2.1 完整使用流程

**前端界面操作步骤**：

1. 在数据库中创建表（如 `system_order`）
2. 登录后台 → 」基础设施」→ 」代码生成」→ 」数据源配置」（默认 `master`）
3. 点击 」导入表」→ 选择刚创建的表 → 自动生成 `CodegenTableDO` + `CodegenColumnDO` 记录
4. 编辑表定义：模块名、类名、模板类型（单表/树表/主子表）、生成场景（admin/app）
5. 点击 」预览」查看生成代码
6. 点击 」下载」获取 zip 包，解压后复制到对应模块

**调用链**（基于源码梳理）：

```
用户导入表
  → CodegenController.createCodegenList()
    → CodegenServiceImpl.createCodegen()
      → DatabaseTableService.getTable()       # MyBatis Plus Generator 解析表结构
      → CodegenBuilder.buildTable()           # 推断 moduleName/businessName/className
      → CodegenBuilder.buildColumns()         # 推断 CRUD 操作、UI 类型、example
      → 持久化到 infra_codegen_table/_column

用户预览/下载
  → CodegenController.previewCodegen() / downloadCodegen()
    → CodegenServiceImpl.generationCodes()
      → 加载子表（如果是主子表）
      → CodegenEngine.execute(dbType, table, columns, subTables, subColumnsList)
        → initBindingMap()                    # 初始化 Velocity 模板变量
        → getTemplates()                      # 根据前端类型选择模板映射
        → 遍历模板，templateEngine.getTemplate(vmPath).render(bindingMap)
        → prettyCode()                        # 格式化生成的代码
```

### 2.2 表名解析规则

`CodegenBuilder.initTableDefault()`（`service/codegen/inner/CodegenBuilder.java:100-124`）：

```java
private void initTableDefault(CodegenTableDO table) {
    String tableName = table.getTableName().toLowerCase();
    // system_dept → moduleName=system, businessName=dept, className=Dept
    table.setModuleName(subBefore(tableName, '_', false).toLowerCase());
    table.setBusinessName(toCamelCase(subAfter(tableName, '_', false)).toLowerCase());
    table.setClassName(upperFirst(toCamelCase(subAfter(tableName, '_', false))));
    table.setClassComment(StrUtil.removeSuffixIgnoreCase(
        sanitizeComment(table.getTableComment()), "表"));
    table.setTemplateType(CodegenTemplateTypeEnum.ONE.getType());
}
```

**示例**：
- `system_user` → moduleName=`system`，businessName=`user`，className=`User`
- `infra_codegen_table` → moduleName=`infra`，businessName=`codegenTable`，className=`CodegenTable`

### 2.3 字段类型自动推断

`CodegenBuilder.buildColumns()`（`:126-143`）：

```java
public List<CodegenColumnDO> buildColumns(Long tableId, List<TableField> tableFields) {
    List<CodegenColumnDO> columns = CodegenConvert.INSTANCE.convertList(tableFields);
    int index = 1;
    for (CodegenColumnDO column : columns) {
        column.setTableId(tableId);
        column.setOrdinalPosition(index++);
        if (Byte.class.getSimpleName().equals(column.getJavaType())) {
            column.setJavaType(Integer.class.getSimpleName());  // Byte → Integer
        }
        processColumnOperation(column);  // CRUD 操作默认值
        processColumnUI(column);         // UI 类型推断
        processColumnExample(column);    // Swagger example
    }
    return columns;
}
```

**字段名后缀到 UI 类型的映射**（`CodegenBuilder.java:49-61`）：

| 字段名后缀 | UI 类型 |
|---|---|
| `status` / `sex` | RADIO |
| `type` | SELECT |
| `image` | IMAGE_UPLOAD |
| `file` | FILE_UPLOAD |
| `content` / `description` | EDITOR |
| `time` / `date` | DATETIME |
| 其他 | INPUT |

### 2.4 模板类型

`enums/codegen/CodegenTemplateTypeEnum.java`：

```java
ONE(1),                 // 单表（增删改查）
TREE(2),                // 树表
MASTER_NORMAL(10),      // 主子表-普通模式
MASTER_ERP(11),         // 主子表-ERP 模式（子表独立 CRUD）
MASTER_INNER(12),       // 主子表-内嵌模式
SUB(15);                // 子表
```

### 2.5 生成场景

`enums/codegen/CodegenSceneEnum.java`：

```java
ADMIN(1, "管理后台", "admin", ""),          // 生成到 controller/admin/
APP(2, "用户 APP", "app", "App");            // 生成到 controller/app/，类名带 App 前缀
```

### 2.6 模板文件清单

模板根目录：`src/main/resources/codegen/`

**后端模板**（对所有前端类型通用）：

| 模板路径 | 生成目标 |
|---|---|
| `java/controller/controller.vm` | Controller |
| `java/controller/vo/pageReqVO.vm` | 分页请求 VO |
| `java/controller/vo/listReqVO.vm` | 列表请求 VO（树表用） |
| `java/controller/vo/respVO.vm` | 响应 VO |
| `java/controller/vo/saveReqVO.vm` | 保存请求 VO |
| `java/controller/vo/importExcelVO.vm` | Excel 导入 VO |
| `java/controller/vo/importRespVO.vm` | Excel 导入响应 VO |
| `java/dal/do.vm` | DO 实体 |
| `java/dal/do_sub.vm` | 子表 DO（主子表专属） |
| `java/dal/mapper.vm` | Mapper 接口 |
| `java/dal/mapper_sub.vm` | 子表 Mapper |
| `java/dal/mapper.xml.vm` | Mapper XML |
| `java/service/service.vm` | Service 接口 |
| `java/service/serviceImpl.vm` | Service 实现 |
| `java/test/serviceTest.vm` | Service 单元测试 |
| `java/enums/errorcode.vm` | 错误码常量 |
| `sql/sql.vm` | SQL 建表语句 |
| `sql/h2.vm` | H2 建表语句 |

**前端模板**（按 `CodegenFrontTypeEnum` 选择）：

| 枚举值 | 类型 | 模板目录 |
|---|---|---|
| `10` | VUE2_ELEMENT_UI | `codegen/vue/` |
| `20` | VUE3_ELEMENT_PLUS（默认） | `codegen/vue3/` |
| `30` | VUE3_VBEN2_ANTD_SCHEMA | `codegen/vue3_vben/` |
| `40/41` | VUE3_VBEN5_ANTD_SCHEMA/GENERAL | `codegen/vue3_vben5_antd/` |
| `42/43` | VUE3_VBEN5_ANTDV_NEXT_SCHEMA/GENERAL | `codegen/vue3_vben5_antdv_next/` |
| `50/51` | VUE3_VBEN5_EP_SCHEMA/GENERAL | `codegen/vue3_vben5_ele/` |
| `60` | VUE3_ADMIN_UNIAPP_WOT | `codegen/vue3_admin_uniapp/` |

### 2.7 配置项

`application.yaml` 中：

```yaml
yudao:
  codegen:
    base-package: ${yudao.info.base-package}    # cn.iocoder.yudao
    db-schemas: ${spring.datasource.dynamic.datasource.master.name}
    front-type: 20                              # 默认 Vue3 + element-plus
    vo-type: 10                                 # VO 类型
    delete-batch-enable: true                   # 是否生成批量删除接口
    unit-test-enable: false                     # 是否生成单元测试
    import-enable: false                        # 是否生成 Excel 导入接口
```

### 2.8 API 路径

`controller/admin/codegen/CodegenController.java`（`/infra/codegen`）：

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/admin-api/infra/codegen/db/table/list` | `infra:codegen:query` | 获取数据库表列表（过滤已导入） |
| GET | `/admin-api/infra/codegen/table/list` | `infra:codegen:query` | 已导入表列表 |
| GET | `/admin-api/infra/codegen/table/page` | `infra:codegen:query` | 分页查询 |
| GET | `/admin-api/infra/codegen/detail` | `infra:codegen:query` | 获取表+字段明细 |
| POST | `/admin-api/infra/codegen/create-list` | `infra:codegen:create` | 基于数据库表创建 |
| PUT | `/admin-api/infra/codegen/update` | `infra:codegen:update` | 更新表和字段定义 |
| PUT | `/admin-api/infra/codegen/sync-from-db` | `infra:codegen:update` | 从数据库同步表结构 |
| DELETE | `/admin-api/infra/codegen/delete` | `infra:codegen:delete` | 删除表定义 |
| GET | `/admin-api/infra/codegen/preview` | `infra:codegen:preview` | **预览生成代码** |
| GET | `/admin-api/infra/codegen/download` | `infra:codegen:download` | **下载生成代码（zip）** |

---

## 3. 文件存储 File

### 3.1 核心 API

| Controller | 路径 |
|---|---|
| `FileController` | `/infra/file` |
| `FileConfigController` | `/infra/file-config` |
| `AppFileController` | `/app-api/infra/file` |

**文件管理 API**：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/admin-api/infra/file/upload` | 上传文件（模式一：后端上传） |
| GET | `/admin-api/infra/file/presigned-url` | 获取预签名地址（模式二：前端直传） |
| POST | `/admin-api/infra/file/create` | 创建文件记录（模式二：配合预签名） |
| GET | `/admin-api/infra/file/get` | 获取文件信息 |
| DELETE | `/admin-api/infra/file/delete` | 删除文件 |
| GET | `/admin-api/infra/file/{configId}/get/**` | **下载文件**（`@PermitAll @TenantIgnore`） |
| GET | `/admin-api/infra/file/page` | 文件分页 |

### 3.2 FileClient 抽象体系

`framework/file/core/client/FileClient.java`：

```java
public interface FileClient {
    Long getId();
    String upload(byte[] content, String path, String type) throws Exception;
    void delete(String path) throws Exception;
    byte[] getContent(String path) throws Exception;
    default String presignPutUrl(String path) { throw new UnsupportedOperationException(); }
    default String presignGetUrl(String url, Integer expirationSeconds) { throw new UnsupportedOperationException(); }
}
```

`AbstractFileClient<Config>`（模板方法模式）：

```java
public abstract class AbstractFileClient<Config extends FileClientConfig> implements FileClient {
    public final void init() { doInit(); }
    protected abstract void doInit();

    public final void refresh(Config config) {   // 配置变更时重新初始化
        if (config.equals(this.originalConfig)) return;
        this.config = config;
        this.originalConfig = config;
        this.init();
    }

    // local/ftp/db 客户端通过此方法生成访问 URL（经过 FileController 代理下载）
    protected String formatFileUrl(String domain, String path) {
        return StrUtil.format("{}/admin-api/infra/file/{}/get/{}", domain, getId(), HttpUtils.encodeUrlPath(path));
    }
}
```

### 3.3 5 种存储方式

`framework/file/core/enums/FileStorageEnum.java`：

```java
DB(1, DBFileClientConfig.class, DBFileClient.class),            // 数据库存储
LOCAL(10, LocalFileClientConfig.class, LocalFileClient.class),  // 本地存储
FTP(11, FtpFileClientConfig.class, FtpFileClient.class),        // FTP
SFTP(12, SftpFileClientConfig.class, SftpFileClient.class),     // SFTP
S3(20, S3FileClientConfig.class, S3FileClient.class);           // S3 协议（MinIO/阿里云/腾讯云/七牛云/华为云）
```

### 3.4 FileClientFactory

`framework/file/core/client/FileClientFactoryImpl.java` 使用 `ConcurrentMap<Long, AbstractFileClient<?>>` 缓存客户端，通过反射创建：

```java
private <Config extends FileClientConfig> AbstractFileClient<Config> createFileClient(
        Long configId, Integer storage, Config config) {
    FileStorageEnum storageEnum = FileStorageEnum.getByStorage(storage);
    return (AbstractFileClient<Config>) ReflectUtil.newInstance(storageEnum.getClientClass(), configId, config);
}
```

### 3.5 主配置缓存（Guava）

`FileConfigServiceImpl.java:54-67`：

```java
private final LoadingCache<Long, FileClient> clientCache = buildAsyncReloadingCache(
    Duration.ofSeconds(10L),
    new CacheLoader<Long, FileClient>() {
        @Override
        public FileClient load(Long id) {
            // CACHE_MASTER_ID = 0L 表示主配置
            FileConfigDO config = Objects.equals(CACHE_MASTER_ID, id)
                ? fileConfigMapper.selectByMaster()
                : fileConfigMapper.selectById(id);
            if (config != null) {
                fileClientFactory.createOrUpdateFileClient(config.getId(), config.getStorage(), config.getConfig());
            }
            return fileClientFactory.getFileClient(null == config ? id : config.getId());
        }
    });
```

**含义**：
- 主配置缓存 10 秒异步刷新
- 业务代码通过 `fileConfigService.getMasterFileClient()` 获取主客户端
- 修改主配置后最多 10 秒生效

### 3.6 S3 客户端特性

`S3FileClient.java` 基于 AWS SDK v2：
- 自动从 endpoint 解析 AWS region（支持 amazonaws.com / aliyuncs.com / myqcloud.com）
- 支持 Path-style 访问（MinIO 必须）
- 支持公开/私有桶（`enablePublicAccess`）
- 支持预签名 URL（上传和下载）

### 3.7 上传路径生成

`FileServiceImpl.generateUploadPath()`：

```
PATH_PREFIX_DATE_ENABLE = true        # 前缀加日期 yyyyMMdd
PATH_SUFFIX_TIMESTAMP_ENABLE = false  # 后缀加时间戳（默认关闭）
PATH_SUFFIX_AS_DIRECTORY = true       # 后缀作为上级目录

# 结果例如：20260117/upload/原文件名.jpg
```

### 3.8 两种上传模式

**模式一（后端上传）**：`POST /infra/file/upload` → `FileServiceImpl.createFile()` → `client.upload()` → 记录到 DB

**模式二（前端直传）**：
1. `GET /infra/file/presigned-url` 获取预签名 URL
2. 前端直接 PUT 到 S3
3. `POST /infra/file/create` 记录到 DB

### 3.9 跨模块 API

`api/file/FileApi.java`：

```java
public interface FileApi {
    String createFile(byte[] content, String name, String dir, String type);
    String presignGetUrl(String url, Integer expirationSeconds);
}
```

其他模块注入 `FileApi` 即可使用文件存储能力。

---

## 4. 定时任务 Job

### 4.1 核心 API

`controller/admin/job/JobController.java`（`/infra/job`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/admin-api/infra/job/create` | 创建定时任务 |
| PUT | `/admin-api/infra/job/update` | 更新定时任务 |
| PUT | `/admin-api/infra/job/update-status` | 更新状态（开启/暂停） |
| PUT | `/admin-api/infra/job/trigger` | **手动触发**定时任务 |
| POST | `/admin-api/infra/job/sync` | **同步**定时任务到 Quartz |
| GET | `/admin-api/infra/job/get_next_times` | 获取下 N 次执行时间 |

`JobLogController.java`（`/infra/job-log`）：日志查询

### 4.2 JobDO 与 JobHandler 协作

`JobDO.handlerName` 字段对应 Spring Bean 名称，该 Bean 必须实现 `cn.iocoder.yudao.framework.quartz.core.handler.JobHandler` 接口。

**创建 Job 流程**（`JobServiceImpl.createJob()`）：

```java
public Long createJob(JobSaveReqVO createReqVO) throws SchedulerException {
    validateCronExpression(createReqVO.getCronExpression());
    // 1.1 校验 handlerName 唯一
    if (jobMapper.selectByHandlerName(createReqVO.getHandlerName()) != null) {
        throw exception(JOB_HANDLER_EXISTS);
    }
    // 1.2 校验 JobHandler 是否存在（必须实现 JobHandler 接口）
    validateJobHandlerExists(createReqVO.getHandlerName());
    // 2. 插入 JobDO（状态 INIT）
    JobDO job = BeanUtils.toBean(createReqVO, JobDO.class);
    job.setStatus(JobStatusEnum.INIT.getStatus());
    jobMapper.insert(job);
    // 3.1 添加到 Quartz
    schedulerManager.addJob(job.getId(), job.getHandlerName(), job.getHandlerParam(),
        job.getCronExpression(), createReqVO.getRetryCount(), createReqVO.getRetryInterval());
    // 3.2 更新状态为 NORMAL
    jobMapper.updateById(JobDO.builder().id(job.getId())
        .status(JobStatusEnum.NORMAL.getStatus()).build());
    return job.getId();
}
```

`validateJobHandlerExists()`（`:94-104`）：

```java
private void validateJobHandlerExists(String handlerName) {
    try {
        Object handler = SpringUtil.getBean(handlerName);
        assert handler != null;
        if (!(handler instanceof JobHandler)) {
            throw exception(JOB_HANDLER_BEAN_TYPE_ERROR);
        }
    } catch (NoSuchBeanDefinitionException e) {
        throw exception(JOB_HANDLER_BEAN_NOT_EXISTS);
    }
}
```

### 4.3 infra 模块自带的 JobHandler

| JobHandler | 路径 | 作用 |
|---|---|---|
| `JobLogCleanJob` | `job/job/JobLogCleanJob.java` | 清理 14 天前的 Job 日志（每次 100 条） |
| `AccessLogCleanJob` | `job/logger/AccessLogCleanJob.java` | 清理 14 天前的 API 访问日志 |
| `ErrorLogCleanJob` | `job/logger/ErrorLogCleanJob.java` | 清理 14 天前的 API 错误日志 |

**关键**：这些 Job 都标注 `@TenantIgnore`，因为日志是全局的。

### 4.4 JobDO 关键字段

```java
public class JobDO extends BaseDO {
    private Long id;
    private String handlerName;       // Spring Bean 名
    private String handlerParam;      // 参数（透传给 JobHandler.execute）
    private String cronExpression;    // Cron 表达式
    private Integer retryCount;       // 失败重试次数
    private Integer retryInterval;    // 重试间隔（毫秒）
    private Integer monitorTimeout;   // 监控超时（告警用，非取消）
    private Integer status;           // JobStatusEnum: INIT/NORMAL/STOP
}
```

### 4.5 启动同步

应用启动时通过 `@PostConstruct` 调用 `syncJob()` 将 DB 中的 Job 配置同步到 Quartz（先删后建），保证 DB 与 Quartz 状态一致。

---

## 5. API 日志

### 5.1 数据表

| 表 | DO 类 | 关键字段 |
|---|---|---|
| `infra_api_access_log` | `ApiAccessLogDO` | traceId/userId/userType/applicationName/requestMethod/requestUrl/requestParams/responseBody/userIp/userAgent/operateModule/operateName/operateType/beginTime/endTime/duration/resultCode/resultMsg |
| `infra_api_error_log` | `ApiErrorLogDO` | exceptionTime/exceptionName/exceptionMessage/exceptionRootCauseMessage/exceptionStackTrace/exceptionClassName/exceptionFileName/exceptionMethodName/exceptionLineNumber/processStatus/processTime/processUserId |

### 5.2 异步记录机制

framework 的 `ApiAccessLogFilter` 在请求完成后，通过 `ApiAccessLogCommonApi.createApiAccessLog()` 异步记录。

`ApiAccessLogApiImpl` 实现 `ApiAccessLogCommonApi`：

```java
@Service
public class ApiAccessLogApiImpl implements ApiAccessLogCommonApi {
    @Resource
    private ApiAccessLogService apiAccessLogService;

    @Override
    public void createApiAccessLog(ApiAccessLogCreateReqDTO createDTO) {
        apiAccessLogService.createApiAccessLog(createDTO);
    }
}
```

`ApiAccessLogServiceImpl.createApiAccessLog()`：

```java
public void createApiAccessLog(ApiAccessLogCreateReqDTO createDTO) {
    ApiAccessLogDO apiAccessLog = BeanUtils.toBean(createDTO, ApiAccessLogDO.class);
    apiAccessLog.setRequestParams(StrUtils.maxLength(apiAccessLog.getRequestParams(), REQUEST_PARAMS_MAX_LENGTH));
    apiAccessLog.setResultMsg(StrUtils.maxLength(apiAccessLog.getResultMsg(), RESULT_MSG_MAX_LENGTH));
    if (TenantContextHolder.getTenantId() != null) {
        apiAccessLogMapper.insert(apiAccessLog);
    } else {
        // 极端情况：上下文中没有租户时，忽略租户上下文，避免插入失败
        TenantUtils.executeIgnore(() -> apiAccessLogMapper.insert(apiAccessLog));
    }
}
```

### 5.3 错误日志

`ApiErrorLogServiceImpl.createApiErrorLog()` 多了 try-catch 兜底（防止 cloud 模式下记录失败影响主流程）：

```java
public void createApiErrorLog(ApiErrorLogCreateReqDTO createDTO) {
    ApiErrorLogDO apiErrorLog = BeanUtils.toBean(createDTO, ApiErrorLogDO.class)
        .setProcessStatus(ApiErrorLogProcessStatusEnum.INIT.getStatus());
    apiErrorLog.setRequestParams(StrUtils.maxLength(apiAccessLog.getRequestParams(), REQUEST_PARAMS_MAX_LENGTH));
    try {
        if (TenantContextHolder.getTenantId() != null) {
            apiErrorLogMapper.insert(apiErrorLog);
        } else {
            TenantUtils.executeIgnore(() -> apiErrorLogMapper.insert(apiErrorLog));
        }
    } catch (Exception ex) {
        log.error("[createApiErrorLog][记录时({}) 发生异常]", createDTO, ex);
    }
}
```

### 5.4 API 路径

| Controller | 路径 |
|---|---|
| `ApiAccessLogController` | `/infra/api-access-log` |
| `ApiErrorLogController` | `/infra/api-error-log` |

错误日志支持标记为已处理/忽略（`processStatus` 字段）。

---

## 6. 数据源管理 DataSource

### 6.1 核心 API

`controller/admin/db/DataSourceConfigController.java`（`/infra/data-source-config`）：CRUD

### 6.2 DataSourceConfigDO

```java
@TableName("infra_data_source_config")
@TenantIgnore
public class DataSourceConfigDO extends BaseDO {
    public static final Long ID_MASTER = 0L;  // 主数据源固定 ID

    @TableId
    private Long id;
    private String name;
    private String url;
    private String username;
    @TableField(typeHandler = EncryptTypeHandler.class)  // 加密存储
    private String password;
}
```

**关键**：
- `id = 0` 表示主数据源（master），从 `DynamicDataSourceProperties` 读取（`application-local.yaml` 中配置的）
- `id != 0` 表示动态数据源，运行时通过 dynamic-datasource 注册
- 密码用 `EncryptTypeHandler` 加密存储

### 6.3 DatabaseTableService

`service/db/DatabaseTableServiceImpl.java`：基于 MyBatis Plus Generator 解析数据库表结构，供代码生成器使用。

```java
private List<TableInfo> getTableList0(Long dataSourceConfigId, String name) {
    DataSourceConfigDO config = dataSourceConfigService.getDataSourceConfig(dataSourceConfigId);
    DataSourceConfig.Builder dsBuilder = new DataSourceConfig.Builder(
        config.getUrl(), config.getUsername(), config.getPassword());
    StrategyConfig.Builder strategyBuilder = new StrategyConfig.Builder().enableSkipView();
    if (StrUtil.isNotEmpty(name)) {
        strategyBuilder.addInclude(name);
    } else {
        // 排除 Quartz/Flowable 等前缀的表
        strategyBuilder.addExclude("ACT_[\\S\\s]+|QRTZ_[\\S\\s]+|FLW_[\\S\\s]+|...");
    }
    GlobalConfig globalConfig = new GlobalConfig.Builder().dateType(DateType.TIME_PACK).build();
    ConfigBuilder builder = new ConfigBuilder(null, dsBuilder.build(), strategyBuilder.build(),
        null, globalConfig, null);
    return builder.getTableInfoList();
}
```

---

## 7. 参数配置 Config

### 7.1 Core API

`controller/admin/config/ConfigController.java`（`/infra/config`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/admin-api/infra/config/create` | 创建参数配置 |
| PUT | `/admin-api/infra/config/update` | 修改参数配置 |
| DELETE | `/admin-api/infra/config/delete` | 删除（SYSTEM 类型不可删） |
| GET | `/admin-api/infra/config/get` | 获取配置 |
| GET | `/admin-api/infra/config/get-value-by-key` | **按 key 查 value**（不可见配置不允许） |
| GET | `/admin-api/infra/config/page` | 分页查询 |
| GET | `/admin-api/infra/config/export-excel` | 导出 Excel |

### 7.2 ConfigDO

```java
@TableName("infra_config")
@TenantIgnore
public class ConfigDO extends BaseDO {
    @TableId
    private Long id;
    private String category;        // 分类
    private String name;            // 名称
    private String configKey;       // 唯一键
    private String value;           // 值
    private Integer type;           // ConfigTypeEnum: SYSTEM(1, 系统内置) / CUSTOM(2, 自定义)
    private Boolean visible;        // 是否可见（false 表示敏感参数）
    private String remark;
}
```

### 7.3 关键设计

1. **SYSTEM 类型保护**：`ConfigTypeEnum.SYSTEM` 为系统内置，不允许删除
2. **可见性控制**：`visible=false` 的配置通过 `get-value-by-key` 接口查询时抛异常
3. **Key 唯一性**：创建/更新时校验 `configKey` 唯一

### 7.4 初始配置示例

`sql/mysql/ruoyi-vue-pro.sql` 中初始配置（`infra_config` 表）：

| key | value | 说明 |
|---|---|---|
| `system.user.init-password` | `123456` | 用户管理-账号初始密码 |

### 7.5 跨模块 API

`api/config/ConfigApi.java`：

```java
public interface ConfigApi {
    String getConfigValueByKey(String key);
}
```

其他模块注入 `ConfigApi` 即可查询参数配置。

---

## 8. Redis 监控

### 8.1 核心 API

`controller/admin/redis/RedisController.java`：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/admin-api/infra/redis/get-monitor-info` | 获取 Redis 监控信息 |

权限标识：`infra:redis:get-monitor-info`

### 8.2 实现逻辑

```java
@GetMapping("/get-monitor-info")
@PreAuthorize("@ss.hasPermission('infra:redis:get-monitor-info')")
public CommonResult<RedisMonitorRespVO> getRedisMonitorInfo() {
    // 1. INFO 命令获取统计信息
    Properties info = stringRedisTemplate.execute((RedisCallback<Properties>) RedisServerCommands::info);
    // 2. DBSIZE 获取键数量
    Long dbSize = stringRedisTemplate.execute(RedisServerCommands::dbSize);
    // 3. INFO commandstats 获取命令统计
    Properties commandStats = stringRedisTemplate.execute(
        (RedisCallback<Properties>) connection -> connection.serverCommands().info("commandstats"));
    return success(RedisConvert.INSTANCE.build(info, dbSize, commandStats));
}
```

---

## 9. WebSocket

### 9.1 infra 模块对 WebSocket 的使用

framework 已实现核心 WebSocket 框架（`yudao-spring-boot-starter-websocket`），infra 模块只提供：

| 类 | 路径 | 说明 |
|---|---|---|
| `WebSocketSenderApi` | `api/websocket/WebSocketSenderApi.java` | 对外发送接口 |
| `WebSocketSenderApiImpl` | `api/websocket/WebSocketSenderApiImpl.java` | 实现，委托 `WebSocketMessageSender` |
| `DemoWebSocketMessageListener` | `websocket/DemoWebSocketMessageListener.java` | 示例监听器 |
| `DemoSendMessage` / `DemoReceiveMessage` | `websocket/message/` | 消息对象 |

### 9.2 WebSocketSenderApi

```java
public interface WebSocketSenderApi {
    // 发给指定用户
    void send(Integer userType, Long userId, String messageType, String messageContent);
    // 发给指定用户类型的所有用户
    void send(Integer userType, String messageType, String messageContent);
    // 发给指定 Session
    void send(String sessionId, String messageType, String messageContent);

    // 默认方法：自动序列化对象为 JSON
    default void sendObject(Integer userType, Long userId, String messageType, Object messageContent) { ... }
}
```

### 9.3 其他模块使用

注入 `WebSocketSenderApi`：

```java
@Resource
private WebSocketSenderApi webSocketSenderApi;

public void notifyUser(Long userId, String content) {
    webSocketSenderApi.sendObject(UserTypeEnum.ADMIN.getValue(), userId, "notify", content);
}
```

### 9.4 配置

```yaml
yudao:
  websocket:
    enable: true
    path: /infra/ws
    sender-type: local        # 单机用 local；多机用 redis/rocketmq/kafka/rabbitmq
```

---

## 10. Spring Boot Admin

### 10.1 实现

`framework/monitor/config/AdminServerConfiguration.java`：

```java
@Configuration(proxyBeanMethods = false)
@EnableAdminServer
@ConditionalOnClass(name = "de.codecentric.boot.admin.server.config.AdminServerProperties")
public class AdminServerConfiguration {
    // 独立的安全配置：HTTP Basic 认证，与系统 Token 认证隔离
    // @Order(1) 优先匹配 Admin Server 路径
    // InMemoryUserDetailsManager，账号密码通过配置项设置
}
```

### 10.2 配置

```yaml
spring:
  boot:
    admin:
      client:
        url: http://127.0.0.1:${server.port}/${spring.boot.admin.context-path}
        instance:
          service-host-type: IP
        username: admin
        password: admin
      context-path: /admin
      frame-ancestors: "'self' localhost localhost:48080 127.0.0.1 127.0.0.1:48080"
```

访问 `http://127.0.0.1:48080/admin/`，账号密码 `admin/admin`。

---

## 11. infra 模块提供的所有跨模块 API

| 接口 | 实现 | 用途 |
|---|---|---|
| `ApiAccessLogCommonApi` | `ApiAccessLogApiImpl` | API 访问日志记录（framework 调用） |
| `ApiErrorLogCommonApi` | `ApiErrorLogApiImpl` | API 错误日志记录（framework 调用） |
| `ConfigApi` | `ConfigApiImpl` | 参数配置查询 |
| `FileApi` | `FileApiImpl` | 文件创建/预签名 |
| `WebSocketSenderApi` | `WebSocketSenderApiImpl` | WebSocket 消息推送 |

---

## 12. 关键设计要点

1. **代码生成器是核心生产力工具**：减少 90% 重复代码工作
2. **文件存储抽象到位**：通过 `FileClient` 接口 + `FileStorageEnum` 枚举 + 反射工厂，支持 5 种存储方式无缝切换
3. **Job 与 framework 解耦**：infra 的 `JobDO` 只是配置存储，执行靠 framework 的 `JobHandler` SPI
4. **API 日志异步记录**：通过 SPI 异步写入，不影响主流程；极端情况兜底用 `TenantUtils.executeIgnore`
5. **数据源密码加密**：`EncryptTypeHandler` 自动加解密
6. **全局共享数据**：infra 所有表都 `@TenantIgnore`，不区分租户
7. **Spring Boot Admin 独立认证**：HTTP Basic，与系统 Token 认证隔离，避免冲突
