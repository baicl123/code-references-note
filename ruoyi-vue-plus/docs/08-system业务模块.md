# 08 - system 业务模块

> 本章解答：用户/角色/菜单/部门怎么设计？BO/VO/Entity 三层如何划分？控制器怎么统一写法？

## 1. 模块定位

`ruoyi-system` 是最核心的业务模块，承载：
- RBAC（用户/角色/菜单/部门/岗位）
- 客户端授权管理
- 字典管理
- 通知公告
- OSS 文件管理
- 配置管理
- 操作日志、登录日志
- 站内消息

## 2. 三层领域模型

### 2.1 Entity / BO / VO 划分

| 层 | 命名 | 用途 | 注解特征 | 校验/展示 |
|----|------|------|---------|----------|
| **Entity (PO)** | `SysXxx` | 数据库映射 | `@TableName` `@TableId` `@TableLogic` | 无校验，可携带业务方法 |
| **BO** | `SysXxxBo` | 接收前端入参 | `@AutoMapper(target = SysXxx.class, reverseConvertGenerate = false)` | JSR-303 校验、`@Xss`、分组校验 |
| **VO** | `SysXxxVo` | 返回前端 | `@AutoMapper(target = SysXxx.class)` | `@Sensitive` `@Translation` `@ExcelProperty` |

### 2.2 派生 VO

- `XxxExportVo` —— Excel 导出专用（避免 `@Sensitive` 影响导出）
- `XxxImportVo` —— Excel 导入专用
- `XxxInfoVo` —— 编辑回显聚合（如 `SysUserInfoVo` 聚合 user+roles+posts）
- `ProfileUserVo` —— 个人中心专用（不脱敏）
- `RouterVo` / `MetaVo` —— 前端路由专用

### 2.3 MapStruct 转换

```java
// BO: BO -> Entity 单向
@AutoMapper(target = SysUser.class, reverseConvertGenerate = false)
public class SysUserBo { ... }

// VO: Entity <-> VO 双向
@AutoMapper(target = SysUser.class)
public class SysUserVo { ... }
```

**调用**：

```java
// BO -> PO
SysUser entity = MapstructUtils.convert(bo, SysUser.class);

// PO -> VO
SysUserVo vo = MapstructUtils.convert(entity, SysUserVo.class);

// List 转换
List<SysUserVo> vos = MapstructUtils.convert(entities, SysUserVo.class);
```

## 3. SysUser 实体详解

### 3.1 实体定义

```java
@TableName("sys_user")
public class SysUser extends BaseEntity {
    @TableId(value = "user_id")
    private Long userId;
    
    @TableField(updateStrategy = FieldStrategy.NOT_EMPTY)  // 空值不更新
    private Long deptId;
    
    private String userName;
    private String nickName;
    
    @TableField(updateStrategy = FieldStrategy.NOT_EMPTY)
    private String email;
    
    @TableField(updateStrategy = FieldStrategy.NOT_EMPTY)
    private String phoneNumber;
    
    @TableField(updateStrategy = FieldStrategy.NOT_EMPTY)
    private String password;
    
    private String sex;
    private Long avatar;          // OSS ID
    private String status;
    
    @TableField(fill = FieldFill.INSERT_UPDATE)
    private String loginIp;
    
    @TableField(fill = FieldFill.INSERT_UPDATE)
    private LocalDateTime loginDate;
    
    @TableLogic                  // 逻辑删除
    private String delFlag;
    
    public boolean isSuperAdmin() {
        return SystemConstants.SUPER_ADMIN_USER_ID.equals(this.userId);
    }
}
```

### 3.2 SysUserBo（业务对象）

```java
@Data
@NoArgsConstructor
@AutoMapper(target = SysUser.class, reverseConvertGenerate = false)
public class SysUserBo implements Serializable {

    private Long userId;
    private Long deptId;

    @Xss(message = "用户账号不能包含脚本字符")
    @NotBlank(message = "用户账号不能为空")
    @Size(min = 2, max = 30, message = "用户账号长度必须在{min}到{max}个字符之间")
    private String userName;

    @Email(message = "邮箱格式不正确")
    @Size(min = 0, max = 50)
    private String email;
    
    @Size(min = 1, message = "用户角色不能为空")
    private Long[] roleIds;      // 关联子表
    private Long[] postIds;

    private Map<String, Object> params = new HashMap<>();  // 通用扩展参数

    public boolean isSuperAdmin() {
        return SystemConstants.SUPER_ADMIN_USER_ID.equals(this.userId);
    }
}
```

### 3.3 SysUserVo（视图对象）

```java
@Data
@AutoMapper(target = SysUser.class)
public class SysUserVo implements Serializable {

    private Long userId;
    private Long deptId;
    private String userName;
    private String nickName;

    @Sensitive(strategy = SensitiveStrategy.EMAIL, perms = "system:user:edit")  // 没有 system:user:edit 权限就脱敏
    private String email;

    @Sensitive(strategy = SensitiveStrategy.PHONE, perms = "system:user:edit")
    private String phoneNumber;

    private Long avatar;
    @Translation(type = TransConstant.OSS_ID_TO_URL, mapper = "avatar")  // OSS ID 自动翻译成 URL
    private String avatarUrl;

    @JsonIgnore  // 不返回前端
    @JsonProperty
    private String password;

    @Translation(type = TransConstant.DEPT_ID_TO_NAME, mapper = "deptId")  // deptId 自动翻译成 deptName
    private String deptName;

    private List<SysRoleVo> roles;   // 嵌套 VO
    private Long[] roleIds;
    private Long[] postIds;
}
```

**关键注解**：
- `@Sensitive`：脱敏，`perms` 表示有指定权限时不脱敏（管理员看完整，普通用户看脱敏）
- `@Translation`：字段翻译（OSS ID → URL、deptId → deptName）

## 4. SysUserController 标准写法

### 4.1 类级注解模板

```java
@Validated                       // 启用方法参数级校验
@RequiredArgsConstructor         // 构造器注入
@RestController
@RequestMapping("/system/user")
public class SysUserController extends BaseController {
    private final ISysUserService userService;
    private final ISysRoleService roleService;
    private final ISysPostService postService;
    private final ISysDeptService deptService;
    // ...
}
```

### 4.2 方法级"四件套"注解组合

```java
// 查询列表
@SaCheckPermission("system:user:list")
@GetMapping("/list")
public R<PageResult<SysUserVo>> list(SysUserBo user, PageQuery pageQuery) {
    Page<SysUserVo> page = userService.selectPageUserList(user, pageQuery);
    return R.ok(PageResult.build(page.getRecords(), page.getTotal()));
}

// 查询详情
@SaCheckPermission("system:user:query")
@GetMapping("/{userId}")
public R<SysUserInfoVo> getInfo(@PathVariable Long userId) {
    userService.checkUserDataScope(userId);
    return R.ok(userService.selectUserById(userId));
}

// 新增
@SaCheckPermission("system:user:add")
@Log(title = "用户管理", businessType = BusinessType.INSERT)
@RepeatSubmit()
@PostMapping
public R<Void> add(@Validated @RequestBody SysUserBo user) {
    // 1. 校验部门数据权限
    deptService.checkDeptDataScope(user.getDeptId());
    // 2. 唯一性校验
    if (!userService.checkUserNameUnique(user)) {
        return R.fail("新增用户'" + user.getUserName() + "'失败，登录账号已存在");
    } else if (StringUtils.isNotEmpty(user.getPhoneNumber())
        && !userService.checkPhoneUnique(user)) {
        return R.fail("新增用户'" + user.getUserName() + "'失败，手机号码已存在");
    } else if (StringUtils.isNotEmpty(user.getEmail())
        && !userService.checkEmailUnique(user)) {
        return R.fail("新增用户'" + user.getUserName() + "'失败，邮箱账号已存在");
    }
    // 3. 密码加密
    user.setPassword(BCrypt.hashpw(user.getPassword()));
    return toAjax(userService.insertUser(user));
}

// 修改
@SaCheckPermission("system:user:edit")
@Log(title = "用户管理", businessType = BusinessType.UPDATE)
@RepeatSubmit()
@PutMapping
public R<Void> edit(@Validated @RequestBody SysUserBo user) {
    userService.checkUserAllowed(user.getUserId());      // 不能操作超管
    userService.checkUserDataScope(user.getUserId());    // 数据权限
    deptService.checkDeptDataScope(user.getDeptId());    // 目标部门数据权限
    return toAjax(userService.updateUser(user));
}

// 删除
@SaCheckPermission("system:user:remove")
@Log(title = "用户管理", businessType = BusinessType.DELETE)
@DeleteMapping("/{userIds}")
public R<Void> remove(@PathVariable Long[] userIds) {
    if (ArrayUtil.contains(userIds, LoginHelper.getUserId())) {
        return R.fail("当前用户不能删除");
    }
    return toAjax(userService.deleteUserByIds(userIds));
}

// 导出
@SaCheckPermission("system:user:export")
@Log(title = "用户管理", businessType = BusinessType.EXPORT)
@PostMapping("/export")
public void export(SysUserBo user, HttpServletResponse response) {
    List<SysUserExportVo> list = userService.selectUserExportList(user);
    ExcelBuilder.of(list, SysUserExportVo.class)
        .sheetName("用户数据")
        .toResponse(response);
}

// 重置密码（接口加密）
@SaCheckPermission("system:user:resetPwd")
@Log(title = "用户管理", businessType = BusinessType.UPDATE)
@PutMapping("/resetPwd")
public R<Void> resetPwd(@RequestBody SysUserBo user) {
    userService.checkUserAllowed(user.getUserId());
    userService.checkUserDataScope(user.getUserId());
    user.setPassword(BCrypt.hashpw(user.getPassword()));
    return toAjax(userService.resetUserPwd(user.getUserId(), user.getPassword()));
}

// 状态切换
@SaCheckPermission("system:user:edit")
@Log(title = "用户管理", businessType = BusinessType.UPDATE)
@PutMapping("/changeStatus")
public R<Void> changeStatus(@RequestBody SysUserBo user) {
    userService.checkUserAllowed(user.getUserId());
    userService.checkUserDataScope(user.getUserId());
    return toAjax(userService.updateUserStatus(user.getUserId(), user.getStatus()));
}
```

### 4.3 返回值类型约定

| 场景 | 返回类型 |
|------|---------|
| 列表分页 | `R<PageResult<SysXxxVo>>` |
| 列表全量 | `R<List<SysXxxVo>>` |
| 详情 | `R<SysXxxVo>` |
| 写操作 | `R<Void>` |
| Excel 导出 | `void`（直接写 `HttpServletResponse`） |
| 文件下载 | `ResponseEntity<byte[]>` |
| 简单值 | `R<String>` / `R<Long>` |

### 4.4 内嵌 record VO

```java
// SysMenuController
public record MenuTreeSelectVo(List<Long> checkedKeys, List<Tree<Long>> menus) {}

// SysRoleController
public record DeptTreeSelectVo(Collection<Long> checkedKeys, List<Tree<Long>> depts) {}

// SysOssController
public record SysOssUploadVo(String url, String fileName, String ossId) {}

// SysProfileController
public record ProfileVo(ProfileUserVo user, String roleGroup, String postGroup) {}
public record SysUserPasswordBo(String oldPassword, String newPassword) {}
```

Java 16+ 的 `record` 用于接口专用的小型响应对象。

## 5. 角色管理

### 5.1 data_scope 字段

| code | 含义 | SQL 模板 |
|------|------|---------|
| 1 | 全部数据 | （空，不加条件） |
| 2 | 自定义 | `dept_id IN (角色配置的部门列表)` |
| 3 | 本部门 | `dept_id = 当前用户.deptId` |
| 4 | 本部门及以下 | `dept_id IN (本部门及所有子部门)` |
| 5 | 仅本人 | `create_by = 当前用户.userId` |
| 6 | 部门及以下或本人 | `4` OR `5` 的并集 |

详见《09-数据权限专题》。

### 5.2 角色权限更新（拆分两次）

```java
// edit：只改基础信息（名称/排序/状态等）
@PutMapping
public R<Void> edit(@Validated @RequestBody SysRoleBo role) {
    roleService.checkRoleAllowed(role);
    roleService.checkRoleDataScope(role.getRoleId());
    if (roleService.updateRoleBaseInfo(role) > 0) {
        SpringUtils.context().publishEvent(OnlineUserCleanEvent.byRole(role.getRoleId()));
        return R.ok();
    }
    return R.fail(...);
}

// editPermission：只改菜单权限 + 数据权限
@PutMapping("/permission")
public R<Void> editPermission(@RequestBody SysRoleBo role) {
    roleService.checkRoleAllowed(role);
    roleService.checkRoleDataScope(role.getRoleId());
    if (roleService.updateRolePermission(role) > 0) {
        SpringUtils.context().publishEvent(OnlineUserCleanEvent.byRole(role.getRoleId()));
        return R.ok();
    }
    return R.fail(...);
}
```

### 5.3 updateRolePermission 实现

```java
@CacheEvict(cacheNames = CacheNames.SYS_ROLE_CUSTOM, key = "#bo.roleId")
@Override
@Transactional(rollbackFor = Exception.class)
public int updateRolePermission(SysRoleBo bo) {
    SysRole role = MapstructUtils.convert(bo, SysRole.class);
    roleMapper.updateById(role);                                    // 更新 dataScope 等字段
    roleMenuMapper.lambda().eq(SysRoleMenu::getRoleId, role.getRoleId()).delete();  // 清旧菜单
    insertRoleMenu(bo);                                              // 写新菜单
    roleDeptMapper.lambda().eq(SysRoleDept::getRoleId, role.getRoleId()).delete();  // 清旧数据权限
    return insertRoleDept(bo);                                       // 写新数据权限（仅 dataScope=2 时有数据）
}
```

### 5.4 checkRoleAllowed（超管保护）

```java
public void checkRoleAllowed(SysRoleBo role) {
    if (ObjectUtil.isNotNull(role.getRoleId())
        && SystemConstants.SUPER_ADMIN_ROLE_ID.equals(role.getRoleId())) {
        throw new ServiceException("不允许操作超级管理员角色");
    }
    // 不允许使用/修改为 admin 标识符
    String[] keys = new String[]{SystemConstants.SUPER_ADMIN_ROLE_KEY};
    // ...
}
```

## 6. 菜单管理

### 6.1 菜单类型

| 类型 | 代码 | 说明 |
|------|------|------|
| 目录 | M | 树形结构的父节点 |
| 菜单 | C | 路由页面 |
| 按钮 | F | 权限标识，不出现在路由树 |

### 6.2 perms 字段格式

`模块:实体:操作`，如 `system:user:list`

`SysMenuBo.perms` 用 `@Pattern(regexp = RegexConstants.PERMISSION_STRING)` 强制格式。

### 6.3 菜单树构建

```java
public List<SysMenu> selectMenuTreeByUserId(Long userId) {
    List<SysMenu> menus;
    if (LoginHelper.isSuperAdmin(userId)) {
        menus = menuMapper.selectMenuTreeAll();         // 超管：全部 M/C 类型菜单
    } else {
        menus = menuMapper.selectMenuTreeByUserId(userId); // 普通用户：JOIN 用户角色表过滤
    }
    if (CollUtil.isEmpty(menus)) return CollUtil.newArrayList();

    List<SysMenu> menuTree = TreeBuildUtils.build(menus, Constants.TOP_PARENT_ID,
        SysMenu::getParentId,
        (menu, nodeTreeMaps) -> {
            Long menuParentId = menu.getMenuId();
            List<SysMenu> childMenus = nodeTreeMaps.getOrDefault(menuParentId, Collections.emptyList());
            menu.setChildren(childMenus);
        });
    return CollUtil.isEmpty(menuTree) ? CollUtil.newArrayList() : menuTree;
}
```

### 6.4 路由构建（buildMenus）

`SysMenu` 实体内置了路由计算方法：

```java
public String getRouteName() { ... }
public String getRouterPath() { ... }
public String getComponentInfo() { ... }
public boolean isMenuFrame() { ... }
public boolean isInnerLink() { ... }
public boolean isParentView() { ... }
```

`buildMenus` 递归转换为前端 Vue Router 需要的 `RouterVo` 树。

### 6.5 权限标识查询

`SysMenuMapper` 用 MPJ 做 m JOIN srm JOIN sur JOIN sr 四表连接查 perms：

```java
default Set<String> selectMenuPermsByUserId(Long userId) {
    List<SysMenu> list = this.selectJoinList(SysMenu.class, 
        QueryBuilder.lambdaJoin("m", SysMenu.class)
            .distinct()
            .select(SysMenu::getPerms)
            .leftJoin(SysRoleMenu.class, "srm", SysRoleMenu::getMenuId, SysMenu::getMenuId)
            .leftJoin(SysUserRole.class, "sur", SysUserRole::getRoleId, SysRoleMenu::getRoleId)
            .leftJoin(SysRole.class, "sr", SysRole::getRoleId, SysRoleMenu::getRoleId)
            .eq("sur", SysUserRole::getUserId, userId)
            .eq("sr", SysRole::getStatus, SystemConstants.NORMAL)
            .isNotNull("m", SysMenu::getPerms)
            .build());
    return new HashSet<>(StreamUtils.filter(
        StreamUtils.toList(list, SysMenu::getPerms), StringUtils::isNotBlank));
}
```

### 6.6 菜单控制器：仅超管可写

```java
@SaCheckRole(SystemConstants.SUPER_ADMIN_ROLE_KEY)   // 严格只允许超管角色
@SaCheckPermission("system:menu:add")                // 同时校验权限
@Log(title = "菜单管理", businessType = BusinessType.INSERT)
@RepeatSubmit()
@PostMapping
public R<Void> add(@Validated @RequestBody SysMenuBo menu) { ... }
```

`@SaCheckRole` + `@SaCheckPermission` 双重校验。

## 7. 部门管理

### 7.1 ancestors 字段（祖级路径）

`SysDept` 用 `ancestors`（如 `0,100,101`）表示从根到父级的全路径 ID 串。

"部门及以下"查询走 `FIND_IN_SET`：

```java
default List<SysDept> selectListByParentId(Long parentId) {
    return this.lambda()
        .select(SysDept::getDeptId)
        .findInSet(parentId, SysDept::getAncestors)   // MySQL FIND_IN_SET
        .list();
}
```

### 7.2 部门树构建

```java
public List<Tree<Long>> buildDeptTreeSelect(List<SysDeptVo> depts) {
    if (CollUtil.isEmpty(depts)) return CollUtil.newArrayList();
    return TreeBuildUtils.buildMultiRoot(
        depts,
        SysDeptVo::getDeptId,
        SysDeptVo::getParentId,
        (node, treeNode) -> treeNode
            .setId(node.getDeptId())
            .setParentId(node.getParentId())
            .setName(node.getDeptName())
            .setWeight(node.getOrderNum())
            .putExtra("disabled", SystemConstants.DISABLE.equals(node.getStatus()))
    );
}
```

### 7.3 新增/修改部门时维护 ancestors

```java
// insertDept：用父部门的 ancestors + parentId 拼出当前部门的 ancestors
public int insertDept(SysDeptBo bo) {
    SysDept info = deptMapper.selectById(bo.getParentId());
    if (ObjectUtil.isNull(info)) throw new ServiceException("父部门不存在");
    if (!SystemConstants.NORMAL.equals(info.getStatus())) throw new ServiceException("部门停用，不允许新增");
    SysDept dept = MapstructUtils.convert(bo, SysDept.class);
    dept.setAncestors(info.getAncestors() + StringUtils.SEPARATOR + dept.getParentId());
    return deptMapper.insert(dept);
}

// updateDept：父部门变更时，同步更新所有子部门的 ancestors
@Transactional(rollbackFor = Exception.class)
public int updateDept(SysDeptBo bo) {
    SysDept dept = MapstructUtils.convert(bo, SysDept.class);
    SysDept oldDept = deptMapper.selectById(dept.getDeptId());
    if (!oldDept.getParentId().equals(dept.getParentId())) {
        this.checkDeptDataScope(dept.getParentId());
        SysDept newParentDept = deptMapper.selectById(dept.getParentId());
        if (ObjectUtil.isNotNull(newParentDept)) {
            String newAncestors = newParentDept.getAncestors() + StringUtils.SEPARATOR + newParentDept.getDeptId();
            String oldAncestors = oldDept.getAncestors();
            dept.setAncestors(newAncestors);
            updateDeptChildren(dept.getDeptId(), newAncestors, oldAncestors);  // 递归替换子部门
        }
    } else {
        dept.setAncestors(oldDept.getAncestors());
    }
    int result = deptMapper.updateById(dept);
    // 启用部门时，连带启用所有上级部门
    if (SystemConstants.NORMAL.equals(dept.getStatus())
        && StringUtils.isNotEmpty(dept.getAncestors())
        && !StringUtils.equals(SystemConstants.ROOT_DEPT_ANCESTORS, dept.getAncestors())) {
        updateParentDeptStatusNormal(dept);
    }
    return result;
}
```

### 7.4 部门删除前的多重校验

```java
public R<Void> remove(@PathVariable Long deptId) {
    if (SystemConstants.DEFAULT_DEPT_ID.equals(deptId)) return R.warn("默认部门,不允许删除");
    if (deptService.hasChildByDeptId(deptId)) return R.warn("存在下级部门,不允许删除");
    if (deptService.checkDeptExistUser(deptId)) return R.warn("部门存在用户,不允许删除");
    if (postService.countPostByDeptId(deptId) > 0) return R.warn("部门存在岗位,不允许删除");
    deptService.checkDeptDataScope(deptId);
    return toAjax(deptService.deleteDeptById(deptId));
}
```

## 8. 客户端管理

详见《04-权限模块详解》第 8 章。

## 9. 权限服务（SysPermissionServiceImpl）

```java
@Service
@RequiredArgsConstructor
public class SysPermissionServiceImpl implements ISysPermissionService, PermissionService {

    private final ISysRoleService roleService;
    private final ISysMenuService menuService;

    @Override
    public Set<String> getRolePermission(Long userId) {
        Set<String> roles = new HashSet<>();
        if (LoginHelper.isSuperAdmin(userId)) {
            roles.add(SystemConstants.SUPER_ADMIN_ROLE_KEY);
        } else {
            roles.addAll(roleService.selectRolePermissionByUserId(userId));
        }
        return roles;
    }

    @Override
    public Set<String> getMenuPermission(Long userId) {
        Set<String> perms = new HashSet<>();
        if (LoginHelper.isSuperAdmin(userId)) {
            perms.add("*:*:*");   // 超管通配
        } else {
            perms.addAll(menuService.selectMenuPermsByUserId(userId));
        }
        return perms;
    }

    @Override
    public Map<String, List<Long>> getDataScopeRoleMap(List<RoleDTO> roles) {
        // 详见《09-数据权限专题》第 7 章
    }
}
```

## 10. 跨模块 SPI（ruoyi-api）

`ruoyi-system` 的服务实现同时实现两个接口：
- `ISysXxxService`：本模块内部使用的完整业务接口
- `org.dromara.system.api.XxxService`：**对其他业务模块暴露的 SPI**

| 接口（ruoyi-api） | 实现类 | 用途 |
|------|--------|------|
| `UserService` | `SysUserServiceImpl` | 按 ID 查用户名/昵称/手机/邮箱 |
| `RoleService` | `SysRoleServiceImpl` | 按角色 ID 列表查角色名映射 |
| `DeptService` | `SysDeptServiceImpl` | 按 ID 查部门名、查部门负责人 |
| `PostService` | `SysPostServiceImpl` | 按岗位 ID 列表查名映射 |
| `ConfigService` | `SysConfigServiceImpl` | 按 key 查配置 |
| `MessageService` | `SysMessageServiceImpl` | 站内消息发送 |
| `OssService` | `SysOssServiceImpl` | OSS URL 获取 |
| `TaskAssigneeService` | `SysTaskAssigneeServiceImpl` | 工作流候选人解析 |

**解耦原理**：业务模块互不依赖，workflow 等模块通过注入 `UserService`/`DeptService` 等接口拿数据。

## 11. 缓存策略

| CacheName | 用途 | 写入 | 清理 |
|-----------|------|------|------|
| `SYS_USER_NAME` | userId → userName | `selectUserNameById` `@Cacheable` | 不主动清 |
| `SYS_NICKNAME` | userId → nickName | `selectNicknameById` `@Cacheable` | `updateUser` `@CacheEvict` |
| `SYS_DEPT` | deptId → SysDeptVo | `selectDeptById` `@Cacheable` | `updateDept` `@CacheEvict` |
| `SYS_DEPT_AND_CHILD` | deptId → 子部门 ID 串 | `SysDataScopeServiceImpl.getDeptAndChild` | 部门增删改 `@CacheEvict(allEntries=true)` |
| `SYS_ROLE_CUSTOM` | roleId → 自定义部门 ID 串 | `SysDataScopeServiceImpl.getRoleCustom` | `updateRolePermission` `@CacheEvict` |
| `SYS_CLIENT` | clientId → SysClientVo | `queryByClientId` `@Cacheable` | `updateByBo` `@CacheEvict` |
| `SYS_CONFIG` | configKey → configValue | `selectConfigByKey` `@Cacheable` | `updateConfig` `@CacheEvict` |

**注意**：`SysConfigServiceImpl.updateConfig` 用 `@CachePut` 而非 `@CacheEvict`，确保缓存与 DB 同步更新。

**自调用问题**：使用 `SpringUtils.getAopProxy(this).xxx()` 调用本类的缓存方法（避免自调用导致 `@Cacheable` 失效）。

## 12. 事件机制

`OnlineUserCleanEvent` 用 Java `record` 定义：

```java
public record OnlineUserCleanEvent(Set<Long> userIds, Long roleId) {
    public static OnlineUserCleanEvent byRole(Long roleId) {
        return new OnlineUserCleanEvent(null, roleId);
    }
    public static OnlineUserCleanEvent byUsers(Collection<Long> userIds) {
        return new OnlineUserCleanEvent(new HashSet<>(userIds), null);
    }
}
```

`OnlineUserCleanListener`：

```java
@Async                                    // 异步执行
@TransactionalEventListener(phase = AFTER_COMMIT)   // 事务提交后执行
public void handleOnlineUserClean(OnlineUserCleanEvent event) {
    // 踢出在线用户
}
```

**设计要点**：
- `@TransactionalEventListener(AFTER_COMMIT)`：事务提交后才执行，避免回滚后误踢人
- `@Async`：异步执行，不阻塞业务

## 13. 下一步

→ 进入 [10-代码生成器](./10-代码生成器.md)
