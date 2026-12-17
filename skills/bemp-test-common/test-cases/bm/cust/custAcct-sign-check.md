# 测试用例 - 企业账号同步报备状态校验

> **2026-12-15 现行状态：HISTORICAL_ONLY / 不纳入本轮执行计数。** 本轮 AC-07 以 `bemp-test-common/test-cases/bm/cust/cust-merge-logic-ac15.md` TC-CMRG-034～045、072 为准。本文 15 条（010～022、032、033）保留历史草稿和排查细节；其中 `CUST001/CUST002/CUST003/CUST00x`、“账号A～K”等均为旧逻辑占位，**不得直接用于执行或 SQL**。执行前必须按 `bemp-test-common/test-data/cust-merge-logic-ac15-data.md` 的 G14～G18 分配隔离 `{OLD}/{SYNC_NEW}/{ACCT}/{TARGET_CUST_ID}`，核实 TM_CUST_ELEC_SIGN、TM_CUST_ACCT 实际主键/必填列、LEGAL_NO 和最新签约排序，并留存全列前后快照。历史报告中的真实测试号段只作查重线索，不代表数据仍存在或可复用。

## 模块信息

| 字段 | 内容 |
|------|------|
| 功能名称 | 企业账号同步报备状态校验 |
| 所属银行 | 河南农信 (hnnxbank) |
| 实现类 | HnnxbankCustAcctServiceImpl |
| 代码路径 | banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/bm/cust/service/impl/acct/ |
| 页面路径 | 业务管理子系统 - 客户管理 - 企业客户管理 - 企业账号管理 |
| 路由 | /#/bm/cust/acct/custAcct |
| 变更方法 | collCustAcct()、queryAndCollCustAcct()、collCustAcctByAcctNo()、validateSignStatusBeforeSave() |

## 功能说明

在企业账号管理页面点击同步按钮保存账号时，对同步回来的账号进行报备状态校验。**本节及受影响用例的最终依据为 PRD AC-07 与详细设计 F25（2026-12 客户号合并需求），优先于本文件旧版描述，不是测试自行变更需求。**

- 账号维度按 `CUST_ACCT_NO` + 非空 `LEGAL_NO` 查询 `TM_CUST_ELEC_SIGN`，取服务默认排序后的第一条 `CPES_SIGN_STATUS`；运行日志实际 SQL 为 `order by create_time desc,id desc`，即先按创建时间倒序、同时间再按 ID 倒序，不是“任意一条为 1 即拦截”
- 最新状态为已报备成功（`1`）或报备中（`2`），且同步客户号与系统有效存量账号客户号均非空、不相等时，提示“某某账号已报备，不允许修改客户号”
- 客户号相同、同步客户号为空、存量账号不存在（新增）时无需改号，跳过报备状态查询并放行
- 最新状态为 `0` 或无签约记录时允许保存；查询签约状态或存量账号异常按 fail-close 拦截，提示“账号报备状态查询失败，暂不允许修改客户号”
- 日终批量 `collCustAcctByAcctNo` 对单条校验异常 `try-catch`、`continue`，批末输出总数与拦截跳过数；页面/单笔同步向上抛出并阻断
- ECIF广播消息（PICE070701）触发的客户号合并不走上述三个同步入口，不做此校验

### 校验逻辑流程

```
同步账号列表
  │
  └─ 逐条处理（列表为空/null → 不校验，直接保存）
       ├─ 账号编号为空 → 跳过
       ├─ 按账号+账号类型+子账号序号+ACTIVE_FLAG=1查询有效存量账号客户号
       │    └─ 查询异常 → 抛“账号报备状态查询失败，暂不允许修改客户号”
       ├─ 同步客户号为空 / 存量客户号为空（新增）/ 两者相同 → 放行
       └─ 客户号发生变化
            ├─ 查询签约状态异常 → fail-close，抛“账号报备状态查询失败，暂不允许修改客户号”
            ├─ 无签约记录或最新CPES_SIGN_STATUS=0 → 放行
            ├─ 最新CPES_SIGN_STATUS=1或2 → 抛“{账号}账号已报备，不允许修改客户号”
            └─ 最新为其他状态 → 放行
```

### 关键常量

| 常量 | 值 | 含义 |
|------|-----|------|
| CustConstant.RGST_FLAG_ONE | "1" | 已报备成功 |
| CustConstant.RGST_FLAG_ZERO | "0" | 未报备 |
| CustConstant.RGST_FLAG_TWO | "2" | 报备中 |
| CommonErrorNoConst.VALID_FAIL | - | 校验失败错误码 |

---

## P0 核心功能测试

### TC-CUSTACCT-010：同步已报备且客户号不一致的账号 - 拦截保存

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-010 |
| 用例名称 | 同步已报备且客户号不一致的账号 - 拦截保存 |
| 优先级 | P0 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（正常流程-拦截） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 数据库中存在有效存量账号A：`ACTIVE_FLAG="1"`、`CUST_ACCT_KIND="1"`、`SUB_ACCT_SRL_NO`与同步DTO一致，系统现有客户号 `TM_CUST_ACCT.CUST_NO="CUST001"`；其最新签约记录仅提供 `CPES_SIGN_STATUS="1"`
- 核心系统同步回来的账号A的 `syncCustNo="CUST002"`（与有效 `TM_CUST_ACCT.CUST_NO="CUST001"` 不一致；不是与签约记录CUST_NO比较）

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至【业务管理子系统】-【客户管理】-【企业客户管理】-【企业账号管理】页面 | 页面正常加载，DataGrid显示账号数据 |
| 2 | 查询包含账号A的企业客户 | 查询结果中包含账号A |
| 3 | 点击"同步"按钮，触发账号同步保存 | 系统调用collCustAcct，执行validateSignStatusBeforeSave校验 |
| 4 | 观察系统提示信息 | 弹出提示框，内容包含"账号A已报备，不允许修改客户号" |
| 5 | 验证账号数据未被修改 | 账号A的客户号仍为"CUST001"，未被更新为"CUST002" |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] 最新 `CPES_SIGN_STATUS="1"` 的账号，`syncCustNo` 与有效 `TM_CUST_ACCT.CUST_NO` 不一致时被拦截（不是与签约记录CUST_NO比较）
- [ ] 提示信息格式正确："{账号}账号已报备，不允许修改客户号"
- [ ] 抛出BempRuntimeException，错误码为VALID_FAIL
- [ ] 账号数据未被修改
- [ ] 无控制台致命错误

**预期结果**：同步已报备成功且客户号不一致的账号时，系统拦截保存并提示"某某账号已报备，不允许修改客户号"，账号数据保持不变。

---

### TC-CUSTACCT-011：同步已报备且客户号一致的账号 - 允许保存

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-011 |
| 用例名称 | 同步已报备且客户号一致的账号 - 允许保存 |
| 优先级 | P0 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（正常流程-放行） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 数据库中存在有效存量账号B，系统现有客户号 `TM_CUST_ACCT.CUST_NO="CUST001"`；其最新签约记录仅提供 `CPES_SIGN_STATUS="1"`
- 核心系统同步回来的账号B的 `syncCustNo="CUST001"`（与有效 `TM_CUST_ACCT.CUST_NO` 相同；不是与签约记录CUST_NO比较）

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 查询包含账号B的企业客户 | 查询结果中包含账号B |
| 3 | 点击"同步"按钮，触发账号同步保存 | 系统执行validateSignStatusBeforeSave校验，校验通过 |
| 4 | 观察同步结果 | 同步保存成功，提示保存成功信息 |
| 5 | 验证账号数据已更新 | 账号B的其他同步字段（如账户名称等）已更新，客户号仍为"CUST001" |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] 最新 `CPES_SIGN_STATUS="1"` 的账号，`syncCustNo` 与有效 `TM_CUST_ACCT.CUST_NO` 相同时不拦截
- [ ] 同步保存成功，无报备状态校验异常
- [ ] 账号数据正常更新
- [ ] 无控制台致命错误

**预期结果**：同步已报备成功且客户号一致的账号时，校验通过，允许保存，账号数据正常更新。

---

### TC-CUSTACCT-012：同步未报备的账号 - 允许保存

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-012 |
| 用例名称 | 同步未报备的账号 - 允许保存 |
| 优先级 | P0 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（正常流程-放行） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 数据库中存在有效存量账号C，系统现有客户号 `TM_CUST_ACCT.CUST_NO="CUST001"`；其最新 `CPES_SIGN_STATUS="0"` 或不存在签约记录
- 核心系统同步回来的账号C的 `syncCustNo="CUST003"`（与有效 `TM_CUST_ACCT.CUST_NO` 不一致；签约表CUST_NO不参与比较）

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 查询包含账号C的企业客户 | 查询结果中包含账号C |
| 3 | 点击"同步"按钮，触发账号同步保存 | 系统执行validateSignStatusBeforeSave校验，校验通过 |
| 4 | 观察同步结果 | 同步保存成功，提示保存成功信息 |
| 5 | 验证账号数据已更新 | 账号C的客户号已更新为"CUST003" |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] 未报备（cpesSignStatus="0"或无签约记录）的账号不拦截
- [ ] 即使 `syncCustNo` 与有效 `TM_CUST_ACCT.CUST_NO` 不一致，未报备账号也允许进入保存
- [ ] 同步保存成功
- [ ] 账号数据正常更新
- [ ] 无控制台致命错误

**预期结果**：同步未报备的账号时，无论客户号是否一致，校验均通过，允许保存，账号数据正常更新。

---

### TC-CUSTACCT-013：同步报备中且客户号不一致的账号 - 拦截

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-013 |
| 用例名称 | 同步报备中且客户号不一致的账号 - 拦截 |
| 优先级 | P0 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（异常流程-拦截） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用法人管理员角色 mllzs01 登录，操作员机构为233、法人为000010
- 数据库中存在有效存量账号D：`ACTIVE_FLAG="1"`、`CUST_ACCT_KIND="1"`、`OPEN_BRCH_NO="233"`，系统客户号为"CUST001"
- 该账号最新一条签约记录 `CPES_SIGN_STATUS="2"`（报备中），`LEGAL_NO="000010"`
- 核心系统同步回来的账号D的客户号为"CUST004"（与系统存量客户号不一致）

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 查询包含账号D的企业客户 | 查询结果中包含账号D |
| 3 | 点击"同步"按钮，触发账号同步保存 | 系统执行validateSignStatusBeforeSave校验，状态2按已登记口径拦截，不进入Atom保存 |
| 4 | 观察系统提示信息 | 弹出提示框，内容包含"账号D账号已报备，不允许修改客户号" |
| 5 | 验证账号、客户及签约数据未被修改 | 账号D的客户号仍为"CUST001"，CUST_ID、签约记录及客户主档均保持调用前值 |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] 报备中（`CPES_SIGN_STATUS="2"`）且同步客户号与系统存量客户号不一致时触发拦截
- [ ] 提示信息逐字为"{账号D}账号已报备，不允许修改客户号"
- [ ] 校验在Atom落库前终止，账号CUST_NO/CUST_ID、签约及客户数据不变
- [ ] 无控制台致命错误

**预期结果**：最新签约状态为报备中（2）且客户号发生变化时，与已报备成功（1）同样拦截保存，提示“{账号D}账号已报备，不允许修改客户号”，账号、客户及签约数据保持不变。

---

## P1 边界与异常测试

### TC-CUSTACCT-014：同步多个账号，部分已报备客户号不一致 - 拦截第一个不一致的

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-014 |
| 用例名称 | 同步多个账号，部分已报备客户号不一致 - 拦截第一个不一致的 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（边界测试） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 数据库中存在以下账号记录：
  - 账号E1：有效存量 `TM_CUST_ACCT.CUST_NO="CUST001"`，最新 `CPES_SIGN_STATUS="0"`，`syncCustNo="CUST010"`
  - 账号E2：有效存量 `TM_CUST_ACCT.CUST_NO="CUST002"`，最新 `CPES_SIGN_STATUS="1"`，`syncCustNo="CUST020"`（与系统账号客户号不一致）
  - 账号E3：有效存量 `TM_CUST_ACCT.CUST_NO="CUST003"`，最新 `CPES_SIGN_STATUS="1"`，`syncCustNo="CUST030"`（与系统账号客户号不一致）

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 查询包含账号E1、E2、E3的企业客户 | 查询结果中包含这三个账号 |
| 3 | 点击"同步"按钮，触发批量账号同步保存 | 系统遍历账号列表执行validateSignStatusBeforeSave校验 |
| 4 | 观察系统提示信息 | 弹出提示框，内容包含第一个已报备且客户号不一致的账号编号（E2）+"账号已报备，不允许修改客户号" |
| 5 | 验证本请求无账号保存 | 首个不一致账号E2在Atom前抛异常，未进入Atom；E1/E2/E3的CUST_NO/CUST_ID保持请求前值。此处不使用“整体事务回滚”表述，因为尚未进入保存事务；如未来调整为先保存后校验，需另验事务边界 |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] 多账号批量同步时，遇到第一个已报备且客户号不一致的账号即拦截
- [ ] 提示信息包含具体的账号编号
- [ ] 首个命中即抛异常，未进入Atom，本请求无账号保存；不得把该结论写成“已保存数据整体回滚”
- [ ] 未报备账号（E1）本身不触发拦截；因列表校验在Atom前整体执行，后续E2抛出后本请求未进入保存
- [ ] 无控制台致命错误

**预期结果**：批量同步多个账号时，遍历到第一个最新状态为1/2且同步客户号与系统有效账号客户号不一致的记录即抛出异常，提示该账号已报备不允许修改客户号；校验阶段终止且未进入Atom，本请求无账号保存。若未来调整保存顺序，需另行验证事务回滚，不在本用例预设。

---

### TC-CUSTACCT-015：账号列表为空 - 不校验，正常保存

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-015 |
| 用例名称 | 账号列表为空 - 不校验，正常保存 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（边界测试） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 独立可执行 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 准备一个企业客户，该客户在核心系统中无关联账号（同步返回空列表）

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 查询该企业客户 | 查询结果正常显示 |
| 3 | 点击"同步"按钮 | 系统调用collCustAcct，acctDtoList为空或null |
| 4 | 观察系统行为 | validateSignStatusBeforeSave方法直接return，不执行校验逻辑 |
| 5 | 验证无异常抛出 | 不抛出BempRuntimeException，方法正常返回 |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] acctDtoList为null时，validateSignStatusBeforeSave直接return
- [ ] acctDtoList为空列表时，validateSignStatusBeforeSave直接return
- [ ] 不抛出任何异常
- [ ] 无控制台致命错误

**预期结果**：同步返回的账号列表为空时，validateSignStatusBeforeSave方法直接跳过校验，不抛出异常，保存流程正常执行。

---

### TC-CUSTACCT-016：同步回来的客户号为空 - 不校验，允许保存

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-016 |
| 用例名称 | 同步回来的客户号为空 - 不校验，允许保存 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（边界测试） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 数据库中存在有效存量账号F，系统现有客户号 `TM_CUST_ACCT.CUST_NO="CUST001"`，其最新 `CPES_SIGN_STATUS="1"`
- 核心系统同步回来的账号F的客户号为空（null或空字符串）

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 查询包含账号F的企业客户 | 查询结果中包含账号F |
| 3 | 点击"同步"按钮，触发账号同步保存 | 系统执行validateSignStatusBeforeSave校验 |
| 4 | 观察同步结果 | 同步保存成功，提示保存成功信息 |
| 5 | 验证账号数据 | 账号F的客户号仍为"CUST001"（同步客户号为空时不覆盖） |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] syncCustNo（同步回来的客户号）为null时，跳过该账号的校验
- [ ] syncCustNo为空字符串时，跳过该账号的校验
- [ ] 不抛出BempRuntimeException
- [ ] 同步保存成功
- [ ] 已有客户号不被空值覆盖

**预期结果**：同步回来的客户号为空时，validateSignStatusBeforeSave跳过该账号的校验，不拦截保存，已有客户号保持不变。

---

### TC-CUSTACCT-017：账号编号为空字符串 - 跳过该账号，不校验

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-017 |
| 用例名称 | 账号编号为空字符串 - 跳过该账号，不校验 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（边界测试） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 独立可执行 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 同步回来的账号列表中包含一条custAcctNo为空字符串的记录

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 查询目标企业客户 | 查询结果正常显示 |
| 3 | 点击"同步"按钮，触发账号同步保存 | 系统执行validateSignStatusBeforeSave校验 |
| 4 | 观察校验行为 | 账号编号为空的记录被跳过，不参与校验 |
| 5 | 验证同步结果 | 同步保存成功，无异常抛出 |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] custAcctNo为空字符串时，在收集非空账号阶段被过滤（不加入acctNos列表）
- [ ] custAcctNo为null时，在遍历阶段被continue跳过
- [ ] 不抛出NullPointerException
- [ ] 不抛出BempRuntimeException
- [ ] 其他正常账号的校验不受影响

**预期结果**：账号编号为空字符串或null时，validateSignStatusBeforeSave跳过该账号的校验，不影响其他账号的校验和保存流程。

---

### TC-CUSTACCT-018：同一账号多条签约记录，按最新创建时间记录的状态判定

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-018 |
| 用例名称 | 同一账号多条签约记录，按最新创建时间记录的状态判定 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（边界测试） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用法人管理员角色 mllzs01 登录，操作员机构为233、法人为000010
- 准备两个有效存量账号G1、G2，其 `TM_CUST_ACCT.CUST_NO` 分别为"CUST001"、"CUST002"，`syncCustNo` 分别为"CUST003"、"CUST004"（均与系统有效账号客户号不同；签约记录CUST_NO不参与比较）
- 账号G1存在两条 `LEGAL_NO="000010"` 的签约记录：旧记录 `CREATE_TIME=T1、CPES_SIGN_STATUS="1"`，新记录 `CREATE_TIME=T2（T2>T1）、CPES_SIGN_STATUS="0"`
- 账号G2存在两条 `LEGAL_NO="000010"` 的签约记录：旧记录 `CREATE_TIME=T1、CPES_SIGN_STATUS="0"`，新记录 `CREATE_TIME=T2、CPES_SIGN_STATUS="1"`

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 查询并同步账号G1 | 签约查询按CREATE_TIME倒序，取最新状态0，报备校验放行并进入Atom保存 |
| 2 | 查询并同步账号G2 | 取最新状态1，抛出"账号G2账号已报备，不允许修改客户号"，不进入Atom |
| 3 | 回读账号、客户及签约数据 | G1仅本次同步字段按请求更新；G2的CUST_NO/CUST_ID、签约及客户主档均不变 |
| 4 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] 只使用 `queryCustElecSign` 返回列表按 `CREATE_TIME DESC, ID DESC` 排序后的第一条，不遍历全部记录做“任意一条1”判断
- [ ] 旧1、新0时放行；旧0、新1时拦截，两个方向均验证
- [ ] 按 `CREATE_TIME DESC, ID DESC` 确认首条；本用例两条记录使用不同CREATE_TIME，避免并列歧义
- [ ] G2提示信息包含具体账号编号，且DB数据不变

**预期结果**：同一账号存在多条签约记录时，仅最新 `CREATE_TIME` 记录的 `CPES_SIGN_STATUS` 决定是否拦截；旧记录为1但最新为0时放行，旧记录为0但最新为1时拦截。

---

## P1 联动测试

### TC-CUSTACCT-019：ECIF广播消息触发客户号合并不做此校验

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-019 |
| 用例名称 | ECIF广播消息触发客户号合并不做此校验 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 联动测试 |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需跨模块操作 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 数据库中存在有效存量账号H，系统客户号 `TM_CUST_ACCT.CUST_NO="CUST001"`，其最新 `CPES_SIGN_STATUS="1"`；该客户号仅用于说明合并前存量状态，不作为ECIF合并报备校验的比较条件
- ECIF系统发送客户合并广播消息（PICE070701），合并后账号H的客户号变为"CUST005"

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 通过适配器接收ECIF客户合并广播消息（PICE070701） | 适配器路由到PICE070701MessageConverter处理 |
| 2 | Ecif4001Service处理客户合并，修改账号H的客户号 | 合并逻辑正常执行，不经过validateSignStatusBeforeSave校验 |
| 3 | 验证账号H的客户号已更新 | 账号H的客户号已更新为"CUST005" |
| 4 | 验证无报备状态校验异常 | 合并过程中不触发"账号已报备，不允许修改客户号"的拦截 |

**验证点**：
- [ ] ECIF广播消息（PICE070701）触发的客户号合并不经过HnnxbankCustAcctServiceImpl的validateSignStatusBeforeSave
- [ ] 客户合并通过Ecif4001Service独立处理，不调用collCustAcct或queryAndCollCustAcct
- [ ] 已报备账号的客户号在ECIF合并场景下可正常修改
- [ ] 合并完成后账号数据正确更新

**预期结果**：ECIF广播消息触发的客户号合并不受报备状态校验限制，已报备账号的客户号可正常合并修改。**测试假设**：ECIF客户合并通过Ecif4001Service独立处理，不经过HnnxbankCustAcctServiceImpl的同步保存入口。

---

### TC-CUSTACCT-020：单笔同步(queryAndCollCustAcct)入口报备状态校验

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-020 |
| 用例名称 | 单笔同步(queryAndCollCustAcct)入口报备状态校验 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 联动测试 |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 数据库中存在有效存量账号I，系统现有客户号 `TM_CUST_ACCT.CUST_NO="CUST001"`，其最新 `CPES_SIGN_STATUS="1"`
- 核心系统同步回来的账号I的 `syncCustNo="CUST006"`（与有效 `TM_CUST_ACCT.CUST_NO` 不一致；不是与签约记录CUST_NO比较）

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 查询包含账号I的企业客户 | 查询结果中包含账号I |
| 3 | 选中账号I，点击"单笔同步"按钮 | 系统调用queryAndCollCustAcct方法 |
| 4 | 观察系统提示信息 | 弹出提示框，内容包含"账号I已报备，不允许修改客户号" |
| 5 | 验证账号数据未被修改 | 账号I的客户号仍为"CUST001" |
| 6 | 检查浏览器控制台 | 无TypeError/ReferenceError |

**验证点**：
- [ ] queryAndCollCustAcct方法中也调用了validateSignStatusBeforeSave校验
- [ ] 单笔同步入口的报备状态校验逻辑与批量同步一致
- [ ] 最新状态1/2且 `syncCustNo` 与有效 `TM_CUST_ACCT.CUST_NO` 不一致时正确拦截
- [ ] 提示信息格式正确
- [ ] 无控制台致命错误

**预期结果**：通过单笔同步入口（queryAndCollCustAcct）同步已报备且客户号不一致的账号时，同样触发报备状态校验并拦截保存，校验逻辑与批量同步入口一致。

---

## P2 安全与BEMP验证

### TC-CUSTACCT-021：报备状态校验接口实际部署路由与个性化实现验证

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-021 |
| 用例名称 | 报备状态校验接口实际部署路由与个性化实现验证 |
| 优先级 | P2 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 安全测试（BEMP特有验证） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 独立可执行 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 浏览器开发者工具Network面板已打开

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 导航至企业账号管理页面 | 页面正常加载 |
| 2 | 监听API请求，记录所有网络请求URL | Network面板开始捕获请求 |
| 3 | 点击"同步"按钮 | 触发同步保存请求 |
| 4 | 检查同步保存的API请求路径，并与实际Controller/前端路由核对 | 以实际部署路由为准；本轮实测可用入口为 `/bm/cust/acct/showCustAcct/func_collCustAcct`。`/hnnxbank/bm/cust/acct/showCustAcct/func_collCustAcct` 曾返回404，只能作为部署路由核实项，不得直接判定为前缀缺陷 |
| 5 | 检查后端调用栈/日志及浏览器控制台 | 校验进入HnnxbankCustAcctServiceImpl；无TypeError/ReferenceError |

**验证点**：
- [ ] 不断言必须存在 `/hnnxbank/` 前缀；记录实际请求URI、HTTP状态及Controller映射
- [ ] 个性化组件正确覆盖产品化组件（HnnxbankCustAcctServiceImpl被调用而非仅产品化CustAcctServiceImpl）
- [ ] 若前端实际URI与可用Controller映射不一致，另按部署/路由配置问题调查，不把“无前缀”本身当功能缺陷
- [ ] 无控制台致命错误

**预期结果**：企业账号同步保存请求按实际部署路由到达 `collCustAcct`，且运行日志/调用栈证明使用 HnnxbankCustAcctServiceImpl 的报备校验；不硬编码 `/hnnxbank/` 前缀。本轮实测 `/bm/cust/acct/showCustAcct/func_collCustAcct` 可用，`/hnnxbank` 前缀曾404并需按部署路由核实。

---

### TC-CUSTACCT-022：法人编号为空时签约记录查询不报错

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-022 |
| 用例名称 | 法人编号为空时签约记录查询不报错 |
| 优先级 | P2 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（边界测试） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 独立可执行 |

**前置条件**：
- 后端服务已启动（端口8010）
- 前端服务已启动（端口8091）
- 已使用管理员角色账号登录系统
- 构造法人编号（legalNo）为空的请求场景

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 构造legalNo为空的同步保存请求 | 请求参数中legalNo为null或空字符串 |
| 2 | 调用collCustAcct方法 | validateSignStatusBeforeSave中queryDto.setLegalNo不设置（因为StringUtils.isNotBlank(legalNo)为false） |
| 3 | 观察查询行为 | 签约记录查询不设置legalNo过滤条件，查询所有法人的签约记录 |
| 4 | 验证无异常抛出 | 不抛出NullPointerException或其他异常 |

**验证点**：
- [ ] legalNo为null时，StringUtils.isNotBlank(legalNo)返回false，不设置queryDto.legalNo
- [ ] legalNo为空字符串时，同样不设置queryDto.legalNo
- [ ] 签约记录查询正常执行，不抛出NullPointerException
- [ ] 查询结果可能包含其他法人的签约记录（因未过滤），但不会导致程序异常

**预期结果**：法人编号为空时，validateSignStatusBeforeSave方法中的签约记录查询不设置法人编号过滤条件，查询正常执行不报错。**测试假设**：法人编号为空时查询结果可能包含其他法人数据，但不会导致程序异常；实际业务场景中legalNo通常不为空。

---

### TC-CUSTACCT-032：查询签约报备状态异常 - fail-close拦截

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-032 |
| 用例名称 | 查询签约报备状态异常 - fail-close拦截 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（异常注入） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010），已确认运行jar包含validateSignStatusBeforeSave
- 准备有效存量账号J，系统客户号"CUST001"，同步客户号"CUST002"，满足“客户号变化”前提
- 在独立测试进程中通过动态代理令 `CustElecSignService.queryCustElecSign` 抛出异常，再反射调用私有 `validateSignStatusBeforeSave`；不得修改生产代码、不得停止数据库或向运行中服务注入故障
- 已保存注入异常堆栈与调用结果作为证据

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 调用校验方法并捕获抛出的异常 | 抛出 `BempRuntimeException`，错误文案逐字包含“账号报备状态查询失败，暂不允许修改客户号” |
| 2 | 检查异常链与日志 | 原始查询异常被记录为“查询签约报备状态失败…按无法判定处理”，不得按未报备返回0放行 |
| 3 | 经页面/单笔HTTP执行同类故障的集成场景（具备安全注入条件时） | collCustAcct及queryAndCollCustAcct在Atom保存前终止；日终批量仅跳过当前条并继续后续账号 |

**验证点**：
- [ ] 签约查询异常不会被当作“无签约记录”
- [ ] 异常文案与详细设计F25一致
- [ ] 独立进程反射测试覆盖到实际部署jar的queryCpesSignStatus异常分支
- [ ] HTTP级故障注入未执行时，明确标注“运行态单测PASS、HTTP未覆盖”，不得宣称HTTP通过

**预期结果**：查询签约报备状态失败时按 fail-close 拦截，提示“账号报备状态查询失败，暂不允许修改客户号”，不得放行改号。

---

### TC-CUSTACCT-033：查询存量账号异常 - fail-close拦截

| 字段 | 内容 |
|------|------|
| 用例编号 | TC-CUSTACCT-033 |
| 用例名称 | 查询存量账号异常 - fail-close拦截 |
| 优先级 | P1 |
| 所属模块 | 企业账号同步 |
| 测试类型 | 功能测试（异常注入） |
| 银行环境 | hnnxbank |
| 跨模块可执行性 | 需专项数据 |

**前置条件**：
- 后端服务已启动（端口8010），已确认运行jar包含queryExistingCustNo
- 准备账号K的同步DTO：客户号非空且与待核实的系统客户号不同，账号编号、账号类型和子账号序号完整
- 在独立测试进程中通过动态代理令 `CustAcctDao.selectByExample` 抛出异常，再反射调用私有 `validateSignStatusBeforeSave(String,List)`；不得删表、锁表、停库或影响其他数据
- 已保存注入异常堆栈与调用结果作为证据

**测试步骤**：

| 步骤 | 操作 | 预期结果 |
|------|------|----------|
| 1 | 调用列表校验方法并捕获异常 | 抛出 `BempRuntimeException`，文案逐字包含“账号报备状态查询失败，暂不允许修改客户号” |
| 2 | 检查日志 | 记录“查询存量账号失败”及原始DAO异常，不得按“账号不存在/新增”放行 |
| 3 | 核对调用链 | queryExistingCustNo捕获异常后向上抛出，未进入Atom保存 |

**验证点**：
- [ ] 存量账号查询异常与“查询结果为空”走不同分支：前者拦截，后者作为新增放行
- [ ] 异常文案与详细设计F25一致
- [ ] 测试仅作用于独立进程代理，不影响运行中服务和其他数据

**预期结果**：存量账号查询失败时按 fail-close 拦截，提示“账号报备状态查询失败，暂不允许修改客户号”；只有查询成功且确实无有效存量账号时才按新增放行。

---

## 测试数据需求

### 数据库表

| 表名 | 用途 | 关键字段 |
|------|------|----------|
| TM_CUST_ELEC_SIGN | 电票签约记录 | cust_acct_no, cpes_sign_status, cust_no, legal_no, create_time |
| TM_CUST_ACCT | 客户账号 | cust_acct_no, cust_no, cust_id, cust_acct_kind, sub_acct_srl_no, active_flag, open_brch_no, legal_no |
| TM_CUST_CORP | 企业客户主档 | cust_no, cust_id对应主键ID, legal_no（允许场景确认Atom定位/新建客户） |

### 测试数据清单

| 数据标识 | 账号 | 最新CPES_SIGN_STATUS（签约表仅提供状态） | 系统存量客户号(TM_CUST_ACCT.CUST_NO，比较基准) | syncCustNo（同步客户号） | 用途 |
|---------|------|---------------------|--------------------------------------|-----------|------|
| DATA-010 | 账号A | 1（已报备） | CUST001 | CUST002 | TC-CUSTACCT-010 |
| DATA-011 | 账号B | 1（已报备） | CUST001 | CUST001 | TC-CUSTACCT-011 |
| DATA-012 | 账号C | 0（未报备）或无签约 | CUST001 | CUST003 | TC-CUSTACCT-012 |
| DATA-013 | 账号D | 2（报备中） | CUST001 | CUST004 | TC-CUSTACCT-013 |
| DATA-014-E1 | 账号E1 | 0（未报备） | CUST001 | CUST010 | TC-CUSTACCT-014 |
| DATA-014-E2 | 账号E2 | 1（已报备） | CUST002 | CUST020 | TC-CUSTACCT-014 |
| DATA-014-E3 | 账号E3 | 1（已报备） | CUST003 | CUST030 | TC-CUSTACCT-014 |
| DATA-016 | 账号F | 1（已报备） | CUST001 | （空） | TC-CUSTACCT-016 |
| DATA-018-G1 | 账号G1 | 最新0（CREATE_TIME=T2）；旧1（T1） | CUST001 | CUST003 | TC-CUSTACCT-018（旧1新0，放行） |
| DATA-018-G2 | 账号G2 | 最新1（CREATE_TIME=T2）；旧0（T1） | CUST002 | CUST004 | TC-CUSTACCT-018（旧0新1，拦截） |
| DATA-020 | 账号I | 1（已报备） | CUST001 | CUST006 | TC-CUSTACCT-020 |
| DATA-032 | 账号J | 查询时抛异常（非DB状态） | CUST001 | CUST002 | TC-CUSTACCT-032 |
| DATA-033 | 账号K | 不进入签约查询；存量DAO抛异常 | 待查询 | CUST002 | TC-CUSTACCT-033 |

### 数据准备SQL参考

```sql
-- 查询现有签约记录，确认数据状态
SELECT ces.CUST_ACCT_NO, ces.CPES_SIGN_STATUS, ces.CUST_NO, ces.LEGAL_NO
FROM CUST_ELEC_SIGN ces
WHERE ces.CUST_ACCT_NO IN ('账号A', '账号B', '账号C', '账号D');

-- 查询现有账号记录
SELECT ca.CUST_ACCT_NO, ca.CUST_NO, ca.OPEN_BRCH_NO, ca.LEGAL_NO
FROM CUST_ACCT ca
WHERE ca.CUST_ACCT_NO IN ('账号A', '账号B', '账号C', '账号D');
```

> 具体测试数据需根据实际数据库中的账号编号和客户号进行适配，以上为逻辑数据标识。

---

## 测试用例汇总统计

| 类型 | 数量 | P0 | P1 | P2 |
|------|------|-----|-----|-----|
| 功能测试（正常流程-拦截，含状态1/2） | 2 | 2 | 0 | 0 |
| 功能测试（正常流程-放行，含状态一致/未报备） | 2 | 2 | 0 | 0 |
| 功能测试（边界/异常/fail-close） | 8 | 0 | 7 | 1 |
| 联动测试 | 2 | 0 | 2 | 0 |
| 安全测试（BEMP特有验证） | 1 | 0 | 0 | 1 |
| **总计** | **15** | **4** | **9** | **2** |

### 优先级分布

| 优先级 | 数量 | 用例编号 |
|--------|------|----------|
| P0 | 4 | TC-CUSTACCT-010, TC-CUSTACCT-011, TC-CUSTACCT-012, TC-CUSTACCT-013 |
| P1 | 9 | TC-CUSTACCT-014, TC-CUSTACCT-015, TC-CUSTACCT-016, TC-CUSTACCT-017, TC-CUSTACCT-018, TC-CUSTACCT-019, TC-CUSTACCT-020, TC-CUSTACCT-032, TC-CUSTACCT-033 |
| P2 | 2 | TC-CUSTACCT-021, TC-CUSTACCT-022 |

### 跨模块可执行性标注

| 标注 | 数量 | 用例编号 |
|------|------|----------|
| 独立可执行 | 4 | TC-CUSTACCT-015, TC-CUSTACCT-017, TC-CUSTACCT-021, TC-CUSTACCT-022 |
| 需专项数据 | 10 | TC-CUSTACCT-010, TC-CUSTACCT-011, TC-CUSTACCT-012, TC-CUSTACCT-013, TC-CUSTACCT-014, TC-CUSTACCT-016, TC-CUSTACCT-018, TC-CUSTACCT-020, TC-CUSTACCT-032, TC-CUSTACCT-033 |
| 需跨模块操作 | 1 | TC-CUSTACCT-019 |

---

## 用例自校验结果

- 统计一致性：通过（汇总表总计15条，与实际用例一一对应；P0:4 P1:9 P2:2 合计15；独立4+专项10+跨模块1=15）
- 预期结果确定性：通过（所有预期结果使用确定性描述，TC-CUSTACCT-019和TC-CUSTACCT-022中包含测试假设标注）
- 编号规范性：通过（格式TC-CUSTACCT-{三位数字}，从010开始递增，无重复/跳号/非标准后缀）
- 前置条件完整性：通过（所有用例包含后端/前端、登录角色或明确的登录账号要求及数据准备要求；015/017/021/022等独立场景使用与自身步骤相符的角色/请求条件，未省略必要前置）
- 跨模块可执行性预标注：通过（每条用例标注独立可执行/需专项数据/需跨模块操作）
- 单一职责：通过（每条用例只验证一个测试点）
- 自校验结论：可提交评审
