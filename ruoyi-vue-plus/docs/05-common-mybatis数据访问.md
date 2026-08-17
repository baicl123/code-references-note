# 05 - common-mybatis 数据访问

> 本章解答：BaseMapperPlus 是什么？怎么用？分页怎么处理？查询构造器怎么用？多数据源怎么切换？

## 1. 模块依赖

源码路径：`ruoyi-common-mybatis/pom.xml`

```xml
<dependency><artifactId>ruoyi-common-core</artifactId></dependency>
<dependency><artifactId>ruoyi-common-satoken</artifactId></dependency>  <!-- 数据权限需要登录用户 -->
<dependency><artifactId>ruoyi-api</artifactId></dependency>            <!-- LoginUser 等跨模块 API -->
<dependency>
    <groupId>com.baomidou</groupId>
    <artifactId>dynamic-datasource-spring-boot4-starter</artifactId>  <!-- 多数据源 -->
</dependency>
<dependency>
    <groupId>com.baomidou</groupId>
    <artifactId>mybatis-plus-spring-boot4-starter</artifactId>         <!-- MyBatis-Plus -->
</dependency>
<dependency>
    <groupId>com.baomidou</groupId>
    <artifactId>mybatis-plus-jsqlparser</artifactId>                   <!-- SQL 重写（数据权限） -->
</dependency>
<dependency>
    <groupId>com.github.yulichang</groupId>
    <artifactId>mybatis-plus-join-boot-starter</artifactId>            <!-- 联表查询 -->
</dependency>
```

## 2. BaseMapperPlus（核心扩展）

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/core/mapper/BaseMapperPlus.java`

### 2.1 双泛型设计

```java
public interface BaseMapperPlus<T, V> extends BaseMapper<T> {
    // T: 数据库实体类
    // V: VO 视图对象
}
```

**关键特性**：所有 Mapper 默认拥有"实体查询 + 自动 VO 转换"能力。

### 2.2 核心方法

#### 链式 CRUD 入口

```java
default LambdaCrudChainWrapper<T, V> lambda() {
    return new LambdaCrudChainWrapper<>(this);
}
```

#### 批量操作

```java
default boolean insertBatch(Collection<T> entityList) {
    return Db.saveBatch(entityList);
}
default boolean updateBatchById(Collection<T> entityList) {
    return Db.updateBatchById(entityList);
}
default boolean insertOrUpdateBatch(Collection<T> entityList) {
    return Db.saveOrUpdateBatch(entityList);
}
```

#### VO 查询系列（核心特性）

```java
// 按主键查（返回 VO）
default V selectVoById(Serializable id) {
    T obj = this.selectById(id);
    if (ObjectUtil.isNull(obj)) return null;
    return MapstructUtils.convert(obj, this.currentVoClass());
}

// 按条件查列表（返回 VO 列表）
default List<V> selectVoList(Wrapper<T> wrapper) {
    List<T> list = this.selectList(wrapper);
    if (CollUtil.isEmpty(list)) return CollUtil.newArrayList();
    return MapstructUtils.convert(list, this.currentVoClass());
}

// 分页查询（返回 VO 分页）
default <C, P extends IPage<C>> P selectVoPage(IPage<T> page, Wrapper<T> wrapper, Class<C> voClass) {
    List<T> list = this.selectList(page, wrapper);
    IPage<C> voPage = new Page<>(page.getCurrent(), page.getSize(), page.getTotal());
    if (CollUtil.isEmpty(list)) return (P) voPage;
    voPage.setRecords(MapstructUtils.convert(list, voClass));
    return (P) voPage;
}

// 默认 VO 类型版本
default <P extends IPage<V>> P selectVoPage(IPage<T> page, Wrapper<T> wrapper) {
    return this.selectVoPage(page, wrapper, this.currentVoClass());
}
```

### 2.3 使用示例

```java
// Mapper 定义
public interface SysUserMapper extends BaseMapperPlus<SysUser, SysUserVo>, MPJBaseMapper<SysUser> {
}

// Service 调用
// 1. 按 ID 查询（自动转 VO）
SysUserVo vo = userMapper.selectVoById(1001L);

// 2. 条件查询（自动转 VO 列表）
List<SysUserVo> list = userMapper.selectVoList(
    Wrappers.<SysUser>lambdaQuery().eq(SysUser::getStatus, "0")
);

// 3. 分页查询（自动转 VO 分页）
Page<SysUser> page = new Page<>(1, 10);
Page<SysUserVo> voPage = userMapper.selectVoPage(page, wrapper);

// 4. 链式调用
SysUserVo vo = userMapper.lambda()
    .eq(SysUser::getUserName, "admin")
    .voOne();   // 返回单个 VO

List<SysUserVo> list = userMapper.lambda()
    .eq(SysUser::getStatus, "0")
    .voList();  // 返回 VO 列表

// 5. 批量插入
userMapper.insertBatch(userList);

// 6. 更新
userMapper.lambda()
    .set(SysUser::getStatus, "1")
    .eq(SysUser::getUserId, userId)
    .updateCount();   // 返回影响行数
```

### 2.4 双泛型的优势

**传统方式**：
```java
// 每个 Service 都要手动转 VO
SysUser user = userMapper.selectById(id);
SysUserVo vo = new SysUserVo();
BeanUtil.copyProperties(user, vo);
return vo;
```

**BaseMapperPlus 方式**：
```java
// 自动转 VO
return userMapper.selectVoById(id);
```

## 3. BaseEntity（基础实体）

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/core/domain/BaseEntity.java`

```java
@Data
public class BaseEntity implements Serializable {
    @TableField(fill = FieldFill.INSERT)
    private Long createDept;        // 创建部门（用于数据权限）

    @TableField(fill = FieldFill.INSERT)
    private Long createBy;          // 创建者

    @TableField(fill = FieldFill.INSERT)
    private LocalDateTime createTime;

    @TableField(fill = FieldFill.INSERT_UPDATE)
    private Long updateBy;

    @TableField(fill = FieldFill.INSERT_UPDATE)
    private LocalDateTime updateTime;
}
```

⚠️ **注意**：比传统 RuoYi 多了 `createDept`，配合 `InjectionMetaObjectHandler` 自动从登录用户中拿部门 ID 填充。

## 4. InjectionMetaObjectHandler（自动填充）

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/handler/InjectionMetaObjectHandler.java`

```java
@Component
public class InjectionMetaObjectHandler implements MetaObjectHandler {

    @Override
    public void insertFill(MetaObject metaObject) {
        if (metaObject.getOriginalObject() instanceof BaseEntity baseEntity) {
            LocalDateTime current = ObjectUtils.notNull(baseEntity.getCreateTime(), LocalDateTime.now());
            baseEntity.setCreateTime(current);
            baseEntity.setUpdateTime(current);

            if (ObjectUtil.isNull(baseEntity.getCreateBy())) {
                LoginUser loginUser = getLoginUser();
                if (ObjectUtil.isNotNull(loginUser)) {
                    baseEntity.setCreateBy(loginUser.getUserId());
                    baseEntity.setUpdateBy(loginUser.getUserId());
                    baseEntity.setCreateDept(ObjectUtils.notNull(baseEntity.getCreateDept(), loginUser.getDeptId()));
                } else {
                    // 未登录场景（定时任务、初始化）填 -1L
                    baseEntity.setCreateBy(DEFAULT_USER_ID);
                    baseEntity.setUpdateBy(DEFAULT_USER_ID);
                    baseEntity.setCreateDept(ObjectUtils.notNull(baseEntity.getCreateDept(), DEFAULT_USER_ID));
                }
            }
        } else {
            // 兼容非 BaseEntity 的旧式字段填充
            LocalDateTime date = LocalDateTime.now();
            this.strictInsertFill(metaObject, "createTime", LocalDateTime.class, date);
            this.strictInsertFill(metaObject, "updateTime", LocalDateTime.class, date);
        }
    }

    @Override
    public void updateFill(MetaObject metaObject) {
        // 类似 insertFill，更新 updateTime 和 updateBy
    }
}
```

**亮点**：
1. 优先保留业务方主动设置的 `createTime`，避免覆盖
2. 未登录场景填 `-1L` 而不是抛异常（适合定时任务、初始化场景）
3. 兼容老的 `java.util.Date` 字段

## 5. PageQuery（分页对象）

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/core/page/PageQuery.java`

```java
@Data
public class PageQuery implements Serializable {
    private Integer pageNum;       // 当前页
    private Integer pageSize;      // 每页条数
    private String orderByColumn;  // 排序字段（多列逗号分隔）
    private String isAsc;          // 升降序（多列逗号分隔：asc,desc）

    public <T> Page<T> build() {
        Integer pageNum = ObjectUtil.defaultIfNull(getPageNum(), DEFAULT_PAGE_NUM);
        Integer pageSize = ObjectUtil.defaultIfNull(getPageSize(), DEFAULT_PAGE_SIZE);
        if (pageNum <= 0) { pageNum = DEFAULT_PAGE_NUM; }
        Page<T> page = new Page<>(pageNum, pageSize);
        List<OrderItem> orderItems = buildOrderItem();
        if (CollUtil.isNotEmpty(orderItems)) {
            page.addOrder(orderItems);
        }
        return page;
    }

    private List<OrderItem> buildOrderItem() {
        // 多列排序：orderByColumn="id,createTime" + isAsc="asc,desc"
        // 自动驼峰转下划线 + SQL 注入防护
    }
}
```

**DEFAULT_PAGE_SIZE = Integer.MAX_VALUE**：不传分页参数时默认"查全部"，规避 MP 默认 10 条的限制。

### 5.1 使用示例

```java
// Controller
@GetMapping("/list")
public R<PageResult<SysUserVo>> list(SysUserBo user, PageQuery pageQuery) {
    Page<SysUserVo> page = userService.selectPageUserList(user, pageQuery);
    return R.ok(PageResult.build(page.getRecords(), page.getTotal()));
}

// Service
public Page<SysUserVo> selectPageUserList(SysUserBo user, PageQuery pageQuery) {
    Page<SysUser> page = pageQuery.build();   // 构建 MP 分页对象
    return userMapper.selectPageUserList(page, buildQueryWrapper(user));
}
```

### 5.2 前端请求示例

```
GET /system/user/list?pageNum=1&pageSize=10&orderByColumn=id,createTime&isAsc=desc,asc
```

## 6. QueryBuilder 查询构造器体系

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/core/query/QueryBuilder.java`

### 6.1 入口

```java
public final class QueryBuilder {
    // 单表 Lambda 查询
    public static <T> LambdaQueryBuilder<T> lambda(Class<T> entityClass) {
        return new LambdaQueryBuilder<>(new AggregateLambdaQueryWrapper<>(entityClass));
    }
    
    // MPJ 联表查询（无别名）
    public static <T> LambdaJoinQueryBuilder<T> lambdaJoin(Class<T> entityClass) {
        return new LambdaJoinQueryBuilder<>(JoinWrappers.lambda(entityClass));
    }
    
    // MPJ 联表查询（带别名）
    public static <T> LambdaJoinQueryBuilder<T> lambdaJoin(String alias, Class<T> entityClass) {
        return new LambdaJoinQueryBuilder<>(JoinWrappers.lambda(alias, entityClass));
    }
}
```

### 6.2 LambdaCrudChainWrapper（Mapper 级链式）

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/core/mapper/LambdaCrudChainWrapper.java`

```java
public class LambdaCrudChainWrapper<T, V> 
    implements LambdaQuery<T, V>, LambdaUpdate<T> {
    
    // 查询终结方法
    default List<T> list() { ... }
    default List<V> voList() { ... }          // 返回 VO 列表
    default <C> List<C> list(Class<C> clz) { ... }
    
    default T one() { ... }
    default V voOne() { ... }                  // 返回单个 VO
    default <C> C one(Class<C> clz) { ... }
    
    default Page<T> page(IPage<T> page) { ... }
    default Page<V> voPage(IPage<T> page) { ... }
    
    default long count() { ... }
    default boolean exists() { ... }
    
    // 更新终结方法
    default int update() { ... }
    default int updateCount() { ... }
    
    // 删除终结方法
    default int delete() { ... }
}
```

### 6.3 典型用法

#### 简单查询

```java
// 等价于 SELECT * FROM sys_user WHERE user_name = 'admin' AND status = '0'
SysUserVo vo = userMapper.lambda()
    .eq(SysUser::getUserName, "admin")
    .eq(SysUser::getStatus, "0")
    .voOne();
```

#### 条件查询（ifPresent 系列）

```java
// 值非空才追加条件（避免 null 导致全表扫描）
List<SysUserVo> list = userMapper.lambda()
    .likeIfText(SysUser::getUserName, bo.getUserName())      // 非空且非空白才 like
    .eqIfPresent(SysUser::getStatus, bo.getStatus())         // 非空才 eq
    .eqIfPresent(SysUser::getDeptId, bo.getDeptId())
    .betweenIfPresent(SysUser::getCreateTime, bo.getParams().get("beginTime"), bo.getParams().get("endTime"))
    .voList();
```

#### 更新

```java
// 等价于 UPDATE sys_user SET status = '1' WHERE user_id = 1001
userMapper.lambda()
    .set(SysUser::getStatus, "1")
    .eq(SysUser::getUserId, userId)
    .updateCount();

// 字段自增
userMapper.lambda()
    .setIncrBy(SysUser::getLoginCount, 1)
    .eq(SysUser::getUserId, userId)
    .updateCount();
```

### 6.4 联表查询（MPJ）

```java
// 查询用户列表（带部门名称）
List<SysUserExportVo> list = userMapper.selectJoinList(SysUserExportVo.class,
    QueryBuilder.lambdaJoin("u", SysUser.class)
        .selectAll(SysUser.class)                                         // 查询 u.*
        .selectAs("d", SysDept::getDeptName, SysUserExportVo::getDeptName)  // d.dept_name AS deptName
        .leftJoin(SysDept.class, "d", SysDept::getDeptId, SysUser::getDeptId)
        .eq("u", SysUser::getStatus, "0")
        .build()
);
```

### 6.5 SubQuery（子查询）

```java
// 查询用户及其角色数量
userMapper.lambda()
    .select(SysUser::getUserId, SysUser::getUserName)
    .selectSub(SysUserRole.class, sub -> sub
        .selectCountAll()
        .eqColumn(SysUserRole::getUserId, SysUser::getUserId),
        UserStatVo::getRoleCount)
    .voList();
```

## 7. 多数据源

### 7.1 配置

```yaml
spring:
  datasource:
    dynamic:
      primary: master       # 默认数据源
      strict: true          # 严格模式，未匹配到数据源抛异常
      datasource:
        master:
          lazy: true
          type: com.zaxxer.hikari.HikariDataSource
          driver-class-name: com.mysql.cj.jdbc.Driver
          url: jdbc:mysql://localhost:3306/ry-vue?...
          username: root
          password: root
        slave:
          lazy: true
          type: com.zaxxer.hikari.HikariDataSource
          driver-class-name: com.mysql.cj.jdbc.Driver
          url: jdbc:mysql://localhost:3307/ry-vue?...
          username: root
          password: root
```

### 7.2 切换数据源

**注解方式**：

```java
@DS("slave")    // 整个方法用 slave 数据源
public List<Xxx> selectFromSlave() { ... }

@DS("#genTable.dataName")    // SpEL 动态指定（从参数取）
public List<GenTable> selectDbTableList(GenTable genTable) { ... }
```

**编程方式**：

```java
DynamicDataSourceContextHolder.push("slave");
try {
    // 用 slave 数据源执行
} finally {
    DynamicDataSourceContextHolder.poll();
}
```

### 7.3 跨数据源事务

```java
@DSTransactional    // 跨数据源事务（注意：不是 @Transactional）
public void insertMultiDs() {
    // master 插入
    userMapper.insert(user);
    // slave 插入
    logMapper.insert(log);
}
```

⚠️ `@DSTransactional` 不是真正的分布式事务，是基于"多数据源本地事务协调"实现，任一数据源失败则全部回滚。

## 8. MybatisPlusConfig 配置类

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/config/MybatisPlusConfig.java`

```java
@Role(BeanDefinition.ROLE_INFRASTRUCTURE)
@EnableTransactionManagement(proxyTargetClass = true)
@MapperScan("${mybatis-plus.mapperPackage}")     // 通过 yml 动态配置 mapper 包路径
@PropertySource(value = "classpath:common-mybatis.yml", factory = YmlPropertySourceFactory.class)
@EnableConfigurationProperties(SqlLogProperties.class)
public class MybatisPlusConfig {

    @Bean
    public MybatisPlusInterceptor mybatisPlusInterceptor() {
        MybatisPlusInterceptor interceptor = new MybatisPlusInterceptor();
        // 注意顺序：数据权限 → 分页 → 乐观锁
        interceptor.addInnerInterceptor(dataPermissionInterceptor());
        interceptor.addInnerInterceptor(paginationInnerInterceptor());
        interceptor.addInnerInterceptor(optimisticLockerInnerInterceptor());
        return interceptor;
    }
}
```

### 8.1 拦截器顺序

```
HTTP 请求
    ↓
Mapper.selectPage
    ↓
拦截器 1: PlusDataPermissionInterceptor  (重写 SQL 加数据权限条件)
    ↓
拦截器 2: PaginationInnerInterceptor     (改写 SELECT 加 LIMIT)
    ↓
拦截器 3: OptimisticLockerInnerInterceptor (UPDATE 时检查 version 字段)
    ↓
JDBC 执行
```

**为什么是这个顺序**：
1. 数据权限先于分页：先过滤数据再分页，否则分页结果不准确
2. 乐观锁最后：只影响 UPDATE，与 SELECT 无关

### 8.2 雪花 ID 生成器

```java
@Bean
public DefaultIdentifierGenerator defaultIdentifierGenerator() {
    return new DefaultIdentifierGenerator(NetUtil.getLocalhost());
    // 基于网卡 IP 生成 workerId，防集群重复
}
```

## 9. 逻辑删除

### 9.1 全局开关

```yaml
mybatis-plus:
  enableLogicDelete: true   # 全局开关
```

### 9.2 字段标记

```java
@TableName("sys_user")
public class SysUser extends BaseEntity {
    // ...
    
    @TableLogic    // 标记逻辑删除字段
    private String delFlag;
}
```

### 9.3 PlusPostInitTableInfoHandler（动态控制）

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/handler/PlusPostInitTableInfoHandler.java`

```java
@Override
public TableInfo postTableInfo(TableInfo tableInfo, Configuration configuration) {
    String flag = SpringUtils.getProperty("mybatis-plus.enableLogicDelete", "true");
    if (!Convert.toBool(flag)) {
        ReflectUtils.setFieldValue(tableInfo, "withLogicDelete", false);  // 反射关闭
    }
    return tableInfo;
}
```

通过 `mybatis-plus.enableLogicDelete=false` 可以**全局关闭逻辑删除**。

## 10. 字段加解密

### 10.1 配置

```yaml
mybatis-encryptor:
  enable: false              # 默认关闭
  algorithm: BASE64          # 算法：BASE64/AES/RSA/SM2/SM4
  encode: BASE64             # 编码：BASE64/HEX
  password:                  # 对称算法密钥
  publicKey:                 # 非对称算法公钥
  privateKey:                # 非对称算法私钥
```

### 10.2 使用

```java
@TableName("sys_user")
public class SysUser {
    @EncryptField
    private String phoneNumber;    // 写入加密，读取解密
    
    @EncryptField(algorithm = EncryptAlgorithm.AES)
    private String idCard;
}
```

详见 `ruoyi-common-encrypt` 模块。

## 11. SqlLogInterceptor（完整 SQL 日志）

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/interceptor/SqlLogInterceptor.java`

### 11.1 配置

```yaml
mybatis-plus:
  sql-log:
    enabled: false     # 默认关闭
    output: console    # console 控制台打印 / log 走 logback
```

### 11.2 功能

- 拦截 `StatementHandler.query/update/batch/queryCursor` 四种方法
- 把 `?` 占位符替换为实际参数值（处理单引号转义、日期格式化等）
- **超长 SQL 分片输出**：`CHUNK_SIZE = 8000`，分配 `sqlLogId` 关联多片
- 支持两种输出方式：`console`（System.err + ReentrantLock）和 `log`（logback 日志系统）

### 11.3 输出示例

```
==> [SQL_ID: org.dromara.system.mapper.SysUserMapper.selectPageUserList]
==> [FULL_SQL]: 
SELECT u.user_id, u.dept_id, u.user_name, u.email, u.phonenumber, u.status, 
       d.dept_name
FROM sys_user u
LEFT JOIN sys_dept d ON u.dept_id = d.dept_id
WHERE u.del_flag = '0' AND u.status = '0' AND d.dept_id IN (100, 101, 102)
ORDER BY u.user_id DESC
LIMIT 10
```

## 12. DataBaseHelper（多数据库方言）

源码路径：`ruoyi-common-mybatis/src/main/java/org/dromara/common/mybatis/helper/DataBaseHelper.java`

```java
public static String findInSet(Object var1, String var2) {
    String var = Convert.toStr(var1);
    SqlUtil.filterKeyword(var);
    SqlUtil.filterKeyword(var2);
    return switch (getDataBaseType()) {
        case ORACLE -> "instr(','||%s||',' , ',%s,') <> 0".formatted(var2, var);
        case POSTGRE_SQL -> "(select strpos(','||%s||',' , ',%s,')) <> 0".formatted(var2, var);
        case SQL_SERVER -> "charindex(',%s,' , ','+%s+',') <> 0".formatted(var, var2);
        default -> "find_in_set('%s' , %s) <> 0".formatted(var, var2);   // MySQL
    };
}
```

通过 `DynamicRoutingDataSource` 获取当前线程绑定的数据源，缓存其数据库类型，支持多数据源不同方言。

## 13. common-mybatis.yml 默认配置

```yaml
mybatis-plus:
  checkConfigLocation: false
  configuration:
    mapUnderscoreToCamelCase: true       # 驼峰转换
    autoMappingBehavior: FULL
    autoMappingUnknownColumnBehavior: NONE
    logImpl: org.apache.ibatis.logging.nologging.NoLoggingImpl   # 默认关日志
  global-config:
    banner: true
    dbConfig:
      idType: ASSIGN_ID                  # 雪花 ID
      logicDeleteValue: 1
      logicNotDeleteValue: 0
      insertStrategy: NOT_NULL
      updateStrategy: NOT_NULL
      whereStrategy: NOT_NULL
```

## 14. 下一步

→ 进入 [06-common-redis缓存与分布式](./06-common-redis缓存与分布式.md)
