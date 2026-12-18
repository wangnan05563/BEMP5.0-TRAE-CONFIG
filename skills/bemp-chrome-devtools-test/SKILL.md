---
name: bemp-chrome-devtools-test
description: "基于 Chrome DevTools MCP 实现 BEMP 票据系统的浏览器端自动化功能验证。利用 Chrome DevTools 的导航、快照、截图、网络监听、控制台检测能力，在真实的浏览器环境中逐步骤验证 BEMP 业务功能，适用于二轮测试验证、缺陷复现确认、状态流转端到端验证。"
whenToUse: "二轮/回归 测试/验证时、需要控制和检查实时 Chrome 浏览器、需要深入的调试和性能分析时、前端debug时调用"
triggers:
  - "二轮/浏览器/chrome/CDP/端到端/状态流转/复现/回归/弹窗验证/测试"
  - "debug菜单渲染"
  - "检查页面加载"
  - "验证路由注册"
---

## 配置加载铁律（取参前必读）

本技能 config 下 JSON 中的 `${ENV:VAR}` 是占位符，直接读文件得到的是字面量，不是参数值。取参数值必须先解析：

```powershell
# 解析整个配置 / 取单键（以解析结果为参数值，禁止拿 ${ENV:XXX} 字面量当值用）
python  "..\_shared\load_config.py"  --file "<本技能配置路径>"  --get <a.b.c>
node    "..\_shared\load-config.js"  --file "<本技能配置路径>"  --get <a.b.c>
```

- 解析链：环境变量 > `_shared/env-config.json` environmentDefaults（唯一配置入口）> `${ENV:VAR:默认值}` 内联默认值
- 解析报错 → 跑 `powershell -File "<skills根>\_shared\doctor-config.ps1"`，按 FAIL 清单修复（改 _shared 或设环境变量，禁止把真值回写技能 config）
- 完整约定见 [_shared/config-loading-guide.md](../_shared/config-loading-guide.md)

# BEMP Chrome DevTools 功能验证 Skill

## 按需加载指引

根据任务类型，选择性读取 references 文件（非全量加载）。pitfalls 已按场景拆分为 5 分片，只读命中的分片：

| 任务场景 | 必读 | 按需 |
|---------|------|------|
| 环境/登录问题 | [config](config/bemptest-config.json) + [tool-mapping](references/tool-mapping.md) §片段库 | [pitfalls/login](references/pitfalls/login.md) 陷阱1 |
| 页面导航异常 | [advanced-workflows](references/advanced-workflows.md) §1 | [pitfalls/navigation](references/pitfalls/navigation.md) 陷阱8 |
| HUI 组件操作 | [tool-mapping](references/tool-mapping.md) §片段库 | [pitfalls/datagrid](references/pitfalls/datagrid.md)、[advanced-workflows](references/advanced-workflows.md) §2 |
| 弹窗/菜单交互 | [pitfalls/dialog](references/pitfalls/dialog.md) 陷阱2 | [advanced-workflows](references/advanced-workflows.md) §5 |
| 状态流转验证 | [execution-checklist](references/execution-checklist.md) 阶段零+阶段六 | [advanced-workflows](references/advanced-workflows.md) §3 |
| 缺陷回归验证 | [execution-checklist](references/execution-checklist.md) 快速模式 + 阶段九 + [regression-patterns](references/regression-patterns.md) | [pitfalls/env](references/pitfalls/env.md) 陷阱26/27 |
| 二轮独立复核 | [independent-review](config/independent-review.json) + [requirement-baseline-flow#independentUiReview](../bemp-test-common/config/requirement-baseline-flow.json) | [output-standards](references/output-standards.md) |
| API直接验证 | [advanced-workflows](references/advanced-workflows.md) §10 + [config](config/bemptest-config.json) api_validation | [pitfalls/env](references/pitfalls/env.md) 陷阱16 |
| 批量用例执行 | [advanced-workflows](references/advanced-workflows.md) §10.4 | [config](config/bemptest-config.json) response_codes |
| 全量回归 | [execution-checklist](references/execution-checklist.md) 全部 | [全部 pitfalls 分片](references/pitfalls/) |
| 生成报告 | [output-standards](references/output-standards.md) + [report-template](assets/verification-report-template.md) | — |

**分片速查**（按症状定位陷阱）：

| 症状域 | 分片 | 包含陷阱 |
|--------|------|---------|
| 登录失败/账号锁定/密码 | [login](references/pitfalls/login.md) | 1, 12, 13, 15, 25 |
| 导航错误/页面空白/about:blank | [navigation](references/pitfalls/navigation.md) | 3, 4, 5, 8, 19 |
| 弹窗/Dropdown/关弹窗跳转 | [dialog](references/pitfalls/dialog.md) | 2, 14, 20, 21, 22 |
| DataGrid选中/表单组件绑定/v-if | [datagrid](references/pitfalls/datagrid.md) | 9, 9.5, 10, 11, 23, 24 |
| API 404/脏数据/业务日期/索引脚本/snapshot过长 | [env](references/pitfalls/env.md) | 6, 7, 16, 17, 18, 26, 27 |

## 执行铁律（token 效率，与功能铁律同级强制）

1. **snapshot 仅用于 UID 定位**：断言类检测一律 evaluate_script 返回 `JSON.stringify` 精简结果（行数/状态文本/按钮列表），禁止用全量 snapshot 做断言（依据 pitfalls/env 陷阱6）
2. **轮次合并**：单个 evaluate_script 完成"提取+比较+断言"三合一；多断言场景参照 advanced-workflows §10.4 批量模式，在单脚本内串行执行，减少 CDP 往返
3. **登录+导航一体化为默认路径**：已登录会话中直接使用 tool-mapping 模式4 一体流程，禁止拆成多轮分步叙述后再执行
4. **中间步骤极简输出**：执行中每步只输出 `步骤号 + PASS/FAIL + 一行关键证据`；完整叙述只写入落盘报告文件（模板见 assets/verification-report-template.md），不在对话中复述
5. **状态摘要协议**：多步验证全程仅维护一张紧凑状态表（当前URL/登录态/已验步骤号/缺陷清单），断言后的原始 snapshot/console 输出视为可丢弃，证据靠落盘文件路径回溯
6. **引用锚点化**：引用配置/代码一律给锚点链接，禁止整段粘贴回对话

## 验证类任务纪律

本 Skill 执行验证类任务时的行为边界（参数见 [config](config/bemptest-config.json) `verification_discipline`）：

1. **只验证不改码**（`no_code_change`）：只做验证与必要浏览器交互，不修改前端/后端/SQL 代码；发现缺陷只记录并分类，不在本技能内修复
2. **修改必须可回滚**（`modification_rollback_required`）：验证必需的修改类操作（如测试数据修复 SQL、配置临时变更）执行前必须先产出还原 SQL 或还原步骤，验证完成后执行还原
3. **阻塞不下线**（`blocked_continue_next`）：单条用例 BLOCKED 时记录原因后继续执行不依赖它的下一条，禁止整体停摆；仅当阻塞影响全部后续步骤（服务不可达/登录失败）才终止并输出报告

## 二轮独立复核模式（配置驱动）

二轮 UI 独立复核（`independent_ui_review`）的执行约束、归因规则、输出模板与门禁由 [config/independent-review.json](config/independent-review.json) 配置驱动；语义上游锚点为 [requirement-baseline-flow.json#independentUiReview](../bemp-test-common/config/requirement-baseline-flow.json)（`testFlow.phases[id=independent_ui_review]`），冲突时以流程配置为准。

**适用触发**（`trigger.when`）：
- 首轮功能测试完成并产出结果台账与证据后、缺陷登记之前
- 缺陷修复部署后需回归 UI 时
- 任务显式要求二轮独立复核 / 独立 UI 复核

**配置引用方式**（先解析再取参，禁止拿占位符字面量当值）：
```powershell
python "..\_shared\load_config.py" --file "config\independent-review.json" --get execution.freshContext
python "..\_shared\load_config.py" --file "config\independent-review.json" --get outputs.files.results.path
python "..\_shared\load_config.py" --file "config\independent-review.json" --get gate.passConditions
```

**执行要点**（键路径对应配置）：
1. 新会话/新浏览器上下文（`execution.freshContext`），不复用首轮页面状态、缓存或登录会话残留
2. 默认只读查询/详情/权限类复核（`execution.avoidWriteOperations`）；确需写入按独立号段并在复核后恢复
3. 逐项对照首轮 results.md 与 results.evidence 证据（`execution.compareAgainst`）
4. 只读红线（`execution.readOnlyChecklist`）：不改首轮台账/证据/源码/数据，二轮产物只写 `outputs.baseDir`
5. 偏差先归因（`execution.attributionRule`）：先采集控制台堆栈、网络请求原文、路由参数、操作时序；平台或其他页面已知问题只登记观察项，不判当前页缺陷；未查清保持待查，不改写首轮结论
6. 计数类断言与同一查询时点 DB 同条件计数对齐，跨轮新增数据需解释（`execution.dataDriftRule`）
7. 噪音来源引用 `knownNoise.sources`（bemp-webapp-testing 错误分类配置 + bemptest-config `error_filters`），不在本文件重复写死具体噪音列表

**输出**（`outputs.files`，路径相对证据根目录）：
| 产物 | 路径 | 说明 |
|------|------|------|
| 首轮↔二轮对照 | `two-round/results.md` | 对照表、偏差归因、观察项、待查项、数据对齐 |
| 缺陷登记 | `two-round/defects.md` | 仅登记归因确认为当前页代码缺陷的项 |
| 结构化汇总 | `two-round/checks-summary.json` | 复核项与数据对齐结构 |
| 截图/证据 | `two-round/screenshots/` | 截图失败时按 evidence 配置降级文本证据 |

**门禁**（`gate.passConditions`）：复核项逐项有结论；与首轮不一致必须解释；确定性新缺陷登记到 `two-round/defects.md`；不改首轮目录。不满足按 `gate.onFail` 回流补齐，不得带缺口收口。

## 任务接收预处理

1. **场景配置前置解析**（B1）：任务含回归场景时，第一步先解析 `config/regression-scenarios/*.json` 获得结构化参数（URL/菜单链路/断言五要素），对话中不重复拼写长参数
2. **场景匹配分流**（B2）：将任务匹配上方"按需加载指引"的 10 种场景；**均不匹配时用一次 AskUserQuestion 澄清**（目标页面/验证类型/缺陷现象），禁止凭猜测加载错误分支文件

## 核心职责

基于 Chrome DevTools MCP 在真实浏览器中逐步骤验证 BEMP 业务功能。与 `bemp-webapp-testing`(Playwright) 互补：Playwright 用于一轮测试/批量回归；本 Skill 用于二轮验证/缺陷确认/探索性测试。

### 接收 Playwright 工具切换用例（FP-08）

> **完整策略文档**：[_shared/tool-switching-strategy.md](../_shared/tool-switching-strategy.md)

当 Playwright MCP 因 HUI 组件能力限制导致用例 BLOCKED 时，本 Skill 接收移交用例并完成验证：

**接收场景**（与 Playwright 能力互补）：
- HUI隐藏组件操作（h-typefield/h-select 包裹的 input，需 evaluate_script + 原生setter + dispatchEvent）
- Vue响应式表单（fill 后未触发更新，需 evaluate_script + dispatchEvent('input')）
- 文件上传/下载（HUI 文件组件，需 evaluate_script 模拟）
- 复杂弹窗（h-dropdown 两步操作、window-layer 恢复最小化）
- DataGrid行选中（需同时设置 selects+selectIds+currentSelectList）

**移交信息接收流程**：
```
[1] 接收 bemp-auto-tester 生成的用例移交信息（JSON格式）
[2] 解析移交信息：用例ID/失败步骤/推荐模式/已完成步骤/目标URL
[3] 重建登录态（Playwright 会话不共享，需在 Chrome DevTools 中重新登录）
[4] 从失败步骤开始执行（跳过已完成步骤）
[5] 执行完成后回填结果到原用例（PASS/FAIL/BLOCKED）
[6] 记录使用的 evaluate_script 片段到 references/tool-mapping.md 片段库
```

**验证闭环要求**：切换后的结果必须回填到原用例（bemp-test-common/test-cases/），确保测试报告完整性。

## 目录结构

```
bemp-chrome-devtools-test/
├── SKILL.md                             本文件（执行框架 + 加载指引）
├── config/
│   ├── bemptest-config.json          环境/账号/超时/选择器/输出路径
│   ├── defect-classification-rules.json  缺陷自动分类规则（8类+修复推荐）
│   ├── independent-review.json       二轮独立复核模式配置（执行约束/归因/输出模板/门禁）
│   └── regression-scenarios/         回归场景配置（五段式骨架的全部参数来源，零硬编码）
│       └── <bank>-<topic>-round<N>.json  回归场景示例（可复制改业务字段）
├── references/
│   ├── execution-checklist.md           分阶段检查清单（含快速模式）
│   ├── pitfalls/                        已知陷阱分片（按场景拆分，按需加载）
│   │   ├── login.md                     登录与账号（陷阱1/12/13/15/25）
│   │   ├── navigation.md                导航与页面管理（陷阱3/4/5/8/19）
│   │   ├── dialog.md                    弹窗与Dropdown（陷阱2/14/20/21/22）
│   │   ├── datagrid.md                  DataGrid与HUI组件（陷阱9/9.5/10/11/23/24）
│   │   └── env.md                       环境数据与输出（陷阱6/7/16/17/18/26/27）
│   ├── tool-mapping.md                  CDP工具映射 + 片段库（代码 SSoT 唯一来源）
│   ├── advanced-workflows.md            实战经验与关键发现
│   ├── regression-patterns.md           回归模式沉淀：五段式骨架/J1-J5判断逻辑/W6失败点清单
│   └── output-standards.md              报告格式/PASS-FAIL标准/产出管理
├── assets/
│   ├── verification-report-template.md  报告模板
│   ├── regression-script-template.py    参数化回归脚本模板（含 ${ENV:} 解析/findComp 共享/日志落盘兜底）
│   └── test-step-template.md            单步骤模板
└── scripts/organize-screenshots.ps1     截图归档（旧版，保留兼容）

aotutests-devtools/                       项目根目录下的统一输出目录
├── index.json                            全局索引（元数据记录）
├── manage-index.ps1                      索引管理脚本
├── organize-screenshots.ps1              截图归档脚本（新版）
├── cleanup-old-tests.ps1                 过期内容清理脚本
├── reports/{日期}/                        验证报告
├── screenshots/
│   ├── _incoming/                        验证过程中临时截图
│   └── {日期}/{任务ID}/                  归档截图
├── console-logs/{日期}/                  控制台日志
└── archives/                             过期归档暂存（清理前缓冲）
```

---

## 执行步骤

### 第一步：环境预检

确认服务可达（配置见 [config](config/bemptest-config.json)）：

> **地址必须使用 127.0.0.1，禁止使用 localhost**：Windows 环境下 localhost 可能因 DNS 解析或 IPv6 优先导致连接超时

| 服务 | 端口与地址来源 | 检查方式 |
|------|------|---------|
| 后端 | `environment.runtime.backend.port` / `base_url`（配置） | `navigate_page` → 后端 `base_url` |
| 前端 | `environment.runtime.frontend.port` / `url`（配置） | `navigate_page` → 前端 `url` |
| Adapter / Redis / ZK | 端口监听（地址键见配置 `environment.runtime.*`） | 端口监听 |

服务未启动 → 调用 `bemp-automation-startserver` Skill。

### 第二步：登录系统

> 详细流程见 [tool-mapping.md 模式4](references/tool-mapping.md#模式4登录--导航一体)。**关键**：禁止 `fill_form`，HUI 组件必须 `evaluate_script` + `dispatchEvent('input')`。

**登录多策略降级**（按优先级依次尝试）：

| 策略 | 方法 | 适用场景 | 失败时降级到 |
|------|------|---------|-------------|
| A（首选） | 原生 setter + dispatchEvent | 大多数场景 | 策略B |
| B（备选） | Vue 实例 handleLogin() | 策略A密码加密未触发时 | 策略C |
| C（最终） | fill + dispatchEvent + blur | 策略B组件树查找失败时 | BLOCKED |

**策略A 标准流程**：
```
evaluate_script(原生setter设置用户名) → dispatchEvent('input'+'change') → evaluate_script(原生setter设置密码) → dispatchEvent('input'+'change'+'blur') → click(登录按钮) → 处理强制登录弹窗 → take_snapshot确认
```

**强制登录弹窗处理**（必须检测）：
```
click(登录) → wait_for_timeout(1000ms) → take_snapshot → 若出现"强制登录确认"弹窗 → click("是") → wait_for(networkidle) → take_snapshot确认
```

**密码来源**（禁止硬编码）：优先环境变量 → bemptest-config.json accounts → env-config.json 默认值。详见 [pitfalls/login](references/pitfalls/login.md) 陷阱25 与陷阱12（加密触发）。

### 第三步：导航到目标页面

**方式A — 直接URL**（已注册路由）：`navigate_page` → `wait_for(networkidle)` → 验证 `.h-form-search`/`.h-datagrid` 存在。

**方式B — 菜单点击**（Vue 懒加载路由必须）：见 [advanced-workflows.md §1](references/advanced-workflows.md#1-vue动态路由导航工作流)。核心：逐级点击菜单 → 每步 `wait_for(networkidle)` → 路由注册后可直接 `navigate_page`。

**菜单精确匹配**（避免歧义）：
```
1. 从 config selectors_by_bank.{bank_profile}.menu_tree 读取菜单层级
2. evaluate_script 遍历 DOM 精确文本匹配（非模糊搜索）
3. 每级菜单点击后 wait_for(networkidle)
4. 若菜单文本不匹配 → take_snapshot 获取实际菜单文本 → 更新配置
```

**关键注意**：
- 不同子菜单需分别点击注册；菜单文本因银行而异，先用 `take_snapshot` 确认
- 点击一级菜单可能展开错误的子菜单（如点击"场内交易"却展开了"票据池"），需精确匹配菜单文本
- 已注册路由在当前会话中有效，后续可直接 `navigate_page` 访问

### 第四步-A：UI 操作模式

操作模式速查（完整代码见 [tool-mapping.md §片段库](references/tool-mapping.md#evaluate_script-常用代码片段库)）：

| 操作 | 模式 | 详见 |
|------|------|------|
| 查询 | click(查询) → wait_for(networkidle) → take_screenshot | — |
| 下拉选择 | click(触发器) → wait_for(列表) → click(选项) | — |
| 弹窗CRUD | click(按钮) → wait_for(弹窗) → evaluate_script(填表) → click(确定) → wait_for(networkidle) | — |
| 状态变更 | 操作前截图 → click(操作)→click(确认) → wait_for(networkidle) → 操作后截图 → 提取状态文本对比 | — |
| 控制台检查 | list_console_messages → 过滤 TypeError/ReferenceError/ChunkLoadError | — |
| Dropdown操作 | evaluate_script(visible=true) → wait(300ms) → take_snapshot → click(下拉项) | [pitfalls/dialog](references/pitfalls/dialog.md) 陷阱20 / [tool-mapping](references/tool-mapping.md) 模式10 |
| Window-Layer弹窗 | take_snapshot(检测) → evaluate_script(恢复最小化) → wait(500ms) → take_screenshot(确认) | [pitfalls/dialog](references/pitfalls/dialog.md) 陷阱21 / [tool-mapping](references/tool-mapping.md) 模式11 |
| DataGrid行选中 | evaluate_script(同时设置selects+selectIds+currentSelectList) → $forceUpdate → wait(500ms) | [pitfalls/datagrid](references/pitfalls/datagrid.md) 陷阱23 / [tool-mapping](references/tool-mapping.md) 模式12 |
| v-if条件字段 | evaluate_script(检测可见性) → 设置触发条件 → wait(500ms) → 设置字段值 | [pitfalls/datagrid](references/pitfalls/datagrid.md) 陷阱24 / [tool-mapping](references/tool-mapping.md) 模式13 |
| 弹窗关闭后恢复 | click(关闭) → evaluate_script(检查URL) → 若跳转则navigate_page恢复 | [pitfalls/dialog](references/pitfalls/dialog.md) 陷阱22 / [tool-mapping](references/tool-mapping.md) 模式14 |

### 第四步-B：API 直接验证模式

> 详细工作流与代码模板见 [advanced-workflows.md §10](references/advanced-workflows.md#10-api直接验证工作流)。

**适用场景**（优先于 UI 验证）：
- 验证个性化 Controller/Service 的校验逻辑（如报备校验、参数校验）
- 批量执行 P0/P1 测试用例（API 级别效率远高于 UI 操作）
- UI 流程受阻但需确认后端逻辑是否正确
- 数据准备/修复后快速验证

**不适用场景**：
- 需验证前端 UI 渲染效果、CSS 样式、布局
- 需验证浏览器兼容性
- 需验证 Vue 组件属性覆盖是否生效（需 evaluate_script 而非 fetch）

**验证策略决策树**：

```
测试目标
├─ 核心校验逻辑验证 → 优先 API 直接验证（高效、稳定、不受 UI 干扰）
├─ UI 交互验证 → Chrome DevTools UI 操作（第四步-A）
├─ Vue 组件属性覆盖验证 → evaluate_script 读取组件实例
└─ 数据准备/修复 → Oracle MCP + 前端刷新
```

**标准流程**：

```
1. 确保已登录（有 Admin-Token cookie）
2. evaluate_script: 构造 URLSearchParams 请求体
3. evaluate_script: fetch(apiPath, {method:'POST', headers, body})
4. 解析 response.json()，比对 retCode 和 retMsg 与预期值
5. 记录结果：{pass, actual, expected}
```

**批量用例执行模板**：

| 用例ID | apiPath | params | expected_retCode | expected_retMsg_contains | 实际结果 |
|--------|---------|--------|------------------|-------------------------|---------|

> 响应码映射见 [config](config/bemptest-config.json) `response_codes`。API 路径与代理配置见 `api_validation` 和 `proxy_paths`。

### 数据网格交互模式

> 根因细节见 [pitfalls/datagrid](references/pitfalls/datagrid.md) 陷阱10/23。组件选中状态键名统一从 [config](config/bemptest-config.json) `ui_framework.grid_state_keys` 读取（默认值为常见示例占位，须探测后覆盖），禁止在流程或脚本中散落字面键名。

**行选中三级降级链**（点击后选中状态未生效时按序降级）：

| 级别 | 方式 | 适用前提 | 失败判据 → 降级动作 |
|------|------|---------|-------------------|
| 1（首选） | 点击行 checkbox | 行内存在可见 checkbox | 点击+wait(500ms) 后验证选中列表键（`grid_state_keys.selected_data_list`）长度未变化 → 降级 2 |
| 2 | 双击目标行 | 组件支持双击选中（先在单行试操作确认） | 双击后选中列表仍为空 → 降级 3 |
| 3 | DevTools evaluate 直改组件状态 | 已通过组件实例探测确认真实状态键名 | 按 `grid_state_keys` 各键（selected_data_list/selected_ids/selected_rows）赋值 → 触发实例强制刷新（Vue 实例 `$forceUpdate` 方法）→ wait(500ms) → 验证仍失败 → 标记 FAIL 并记录缺陷 |

**选中成功判据**（每级降级后必做）：evaluate_script 读取 `grid.__vue__.{grid_state_keys.selected_data_list}` 返回 JSON 精简结果（长度+首行主键），长度 >0 且主键与目标行一致才算选中成功，再执行后续操作按钮。

**弹窗未加载表单处理**（点击"修改"等操作后弹窗打开但表单为空）：

```
1. take_snapshot 确认弹窗 DOM 是否渲染（存在弹窗容器节点）
2. evaluate_script 确认表单控件是否挂载（目标 input/组件节点数量）
3. DOM 已渲染但控件未挂载 → 等待后复检一次 → 仍失败判定为组件加载缺陷（记录 BUG）
4. UI 路径无法完成表单交互时 → 允许程序化打开弹窗（evaluate_script 调组件打开方法）仅做能力验证，
   并在报告中该步骤标注"UI 路径受限"；禁止把程序化路径结果伪装为 UI 路径结果
```

**适用前提汇总**：本降级链只用于"选中状态未同步"类问题；若操作按钮点击本身无反应，先按异常处理决策树排查（弹窗残留/遮罩/最小化），不得直接进入本降级链。

### 异常处理决策树

当步骤 FAIL 或异常时，按以下决策树处理：

```
步骤异常
├─ 弹窗/遮罩残留 → 强制移除遮罩 → 重试；仍失败 → new_page 重新登录
├─ 登录态丢失 → new_page → 重新登录 → 回到失败步骤
├─ 网络超时 → 延长等待 → 重试(最多2次) → 仍失败标记 BLOCKED
├─ Vue路由未注册 → 改用菜单点击 → wait_for(networkidle) → 重试
├─ TypeError/ReferenceError → 截图留存 → 标记 FAIL → 评估是否影响后续
├─ 状态静默拒绝 → 标记 FAIL → 记录缺陷 → 跳过依赖步骤
├─ Dropdown按钮无反应 → 检测是否为h-dropdown组件 → evaluate_script设置visible=true → 重试
├─ 弹窗最小化(window-layer) → evaluate_script恢复minimized=false → 重试
├─ DataGrid选中无效 → evaluate_script同时设置selects+selectIds+currentSelectList → $forceUpdate → 重试
├─ 弹窗关闭后页面跳转 → evaluate_script检查URL → navigate_page恢复 → 重试
├─ 表单字段不存在(v-if) → 检查触发条件值 → 先设置条件使字段可见 → 重试
└─ 不可恢复(500/构建失败/DB异常) → 标记 BLOCKED → 跳过全部后续
```

**重试上限**：同一操作最多 2 次。连续 3 次失败 → BLOCKED。

### 第五步：生成验证报告与归档

详见 [output-standards.md](references/output-standards.md)。使用 [verification-report-template.md](assets/verification-report-template.md) 模板。

**强制流程**：

1. **生成报告**：按命名规范 `{模块}_{测试类型}_{日期}_v{序号}.md` 生成，保存到 `aotutests-devtools/reports/{日期}/`
2. **导出控制台日志**：将 `list_console_messages` 结果导出为 JSON，保存到 `aotutests-devtools/console-logs/{日期}/`
3. **归档截图**：运行 `.\aotutests-devtools\organize-screenshots.ps1 -TaskId "{任务ID}"`
4. **更新索引**：运行 `.\aotutests-devtools\manage-index.ps1 -Action add -TaskId "..." -Module "..." ...`

报告必须包含：步骤+状态(PASS/FAIL/BLOCKED) + 截图路径 + 控制台错误 + 缺陷汇总。

### 证据落盘降级链

> 背景（F10 教训）：MCP 截图受文件根限制可能静默失败（png 未生成），不得默认截图成功。落盘路径见 [config](config/bemptest-config.json) `evidence`（evidence_dir）。

| 级别 | 证据形态 | 触发条件 | 落盘位置 |
|------|---------|---------|---------|
| 1（首选） | png 截图 | take_screenshot 正常返回 | `screenshots.output_dir` |
| 2（降级） | 文本证据文件 | 截图失败/未生成 | `evidence.evidence_dir`，命名见 `evidence.text_naming_pattern` |

**文本证据内容**（写 evidence txt）：快照关键节点原文 / 网络响应原文 / 控制台消息原文（来源清单见 `evidence.text_evidence_sources`）。

**强制规则**：
1. 每条落盘证据必须回读确认文件存在且大小 >0；截图失败立即降级为文本证据，不得留空
2. 报告步骤表中必须标注每步"证据形态"（png / 文本 / 无），由 `evidence.record_evidence_form` 控制
3. 禁止把"内联会话截图"（对话中可见但未落盘）当作已落盘证据引用

---

## 输出标准（摘要）

- **统一输出目录**：`aotutests-devtools/`（项目根目录）
- **截图命名**：`step{序号}_{操作}_{状态}.png`，临时存放 `screenshots/_incoming/`，归档至 `screenshots/{日期}/{任务ID}/`
- **报告命名**：`{模块}_{测试类型}_{日期}_v{序号}.md`，存放至 `reports/{日期}/`
- **判定标准**：PASS = 预期结果 + 无致命JS错误；FAIL = 不符预期 或 致命错误；BLOCKED = 前置不满足
- **缺陷编号**：`BUG-{序号}`，严重度 P0(阻塞全部)/P1(阻塞模块)/P2(不影响主流程)
- **索引管理**：每次验证后更新 `index.json`，记录任务元数据
- **定期清理**：每月执行 `cleanup-old-tests.ps1`，默认保留 30 天，支持归档模式

完整标准见 [output-standards.md](references/output-standards.md)。

---

## 智能体操作指南：缺陷自动分类

二轮调试时，根据失败现象自动分类缺陷并推荐修复智能体，提升缺陷分派效率：

### 执行步骤

1. **读取配置**：加载 `config/defect-classification-rules.json`
2. **匹配规则**：对每个失败用例的错误信息，与 `classification_rules[].pattern` 做正则匹配
3. **执行检查**：对匹配到的规则，按 `checks` 列表逐项验证，确认分类
4. **检查备选分类**：若 `alternative_classification.condition` 满足，切换到备选分类
5. **生成分类结果**：
   - 缺陷编号：BUG-{序号}
   - 严重度：按 `output_format.severity_rules` 判定
   - 分类：code_defect / test_defect / data_defect / env_defect / config_defect
   - 推荐修复智能体：`classification_summary` 中对应的 `fix_agent`
   - 推荐修复技能：`classification_summary` 中对应的 `fix_skill`
6. **输出缺陷报告**：按 `output_format.defect_report_entry` 格式输出

### 分类决策流程

```
失败现象
├─ 匹配RULE-01(弹窗未出现) → test_defect → 检查前置步骤 → 满足备选条件则code_defect
├─ 匹配RULE-02(按钮名称不匹配) → data_defect → 检查实现是否缺失 → 满足备选条件则code_defect
├─ 匹配RULE-03(strict violation) → test_defect → 修复选择器
├─ 匹配RULE-04(遮罩层残留) → code_defect → 修复前端关闭事件
├─ 匹配RULE-05(超时/端口不可达) → env_defect → 启动服务
├─ 匹配RULE-06(JS运行时错误) → code_defect → 修复代码
├─ 匹配RULE-07(数据不存在) → data_defect → 准备数据
├─ 匹配RULE-08(接口返回异常) → code_defect → 检查参数则config_defect
└─ 无匹配 → code_defect(默认归因，需人工复核)
```

### 新增配置文件

| 文件 | 说明 |
|------|------|
| `config/defect-classification-rules.json` | 分类规则 + 检查清单 + 严重度判定 + 修复推荐 |

> 新增分类规则时，只需在 `classification_rules` 数组中追加条目，无需修改技能逻辑。

## 关键设计原则

| # | 原则 | 含义 |
|---|------|------|
| 1 | 先截图后断言 | 操作后先 take_screenshot 留存证据 |
| 2 | fill_form 不可信 | HUI 组件统一 evaluate_script + dispatchEvent |
| 3 | 弹窗 = 阻塞 | 关弹窗前不导航；残留则 new_page |
| 4 | 双向验证 | 状态正逆向都要验证 |
| 5 | 快照优于选择器 | take_snapshot UID 比 CSS 选择器稳定 |
| 6 | networkidle = 完成 | 每次操作后等待异步完毕 |
| 7 | 菜单点击优先URL | Vue 懒加载路由需菜单触发注册 |
| 8 | 选择后等500ms | DataGrid checkbox → currentSelectList 同步延迟 |
| 9 | API验证优先校验逻辑 | 核心校验逻辑验证用 API 直接验证，UI 验证留给交互场景 |
| 10 | 配置驱动无硬编码 | API路径/响应码/代理路径/修复SQL均从 config 读取 |
| 11 | Dropdown需两步 | h-dropdown组件先设visible=true再点击下拉项 |
| 12 | Window-Layer需恢复 | 检测最小化状态并恢复，不能假设弹窗自动可见 |
| 13 | 选中需全属性 | DataGrid行选中需同时设置selects+selectIds+currentSelectList |
| 14 | v-if字段先条件 | 条件渲染字段需先满足v-if条件再验证 |
| 15 | 关弹窗后验URL | 弹窗关闭可能触发路由跳转，需验证并恢复 |
| 16 | 密码禁止硬编码 | 从config/env-config读取，优先环境变量 |

---

## 测试结束清理规范

**【强制】** 测试验证全部完成后，必须执行以下清理操作：

1. **关闭浏览器页面**：调用 `close_page` 关闭当前测试页面，释放 Chrome DevTools 连接
2. **确认清理完成**：通过 `list_pages` 确认无残留页面

> 不关闭页面会导致：Chrome 进程持续占用内存、DevTools 连接未释放、后续测试可能因端口冲突失败

---

## 参考文件索引

| 文件 | 用途 |
|------|------|
| [config/bemptest-config.json](config/bemptest-config.json) | 环境/账号/超时/选择器 |
| [config/independent-review.json](config/independent-review.json) | 二轮独立复核模式配置（执行约束/归因/输出模板/门禁） |
| [references/execution-checklist.md](references/execution-checklist.md) | 执行检查清单（含快速模式+数据准备） |
| [references/pitfalls/](references/pitfalls/) | 已知陷阱分片：[login](references/pitfalls/login.md) / [navigation](references/pitfalls/navigation.md) / [dialog](references/pitfalls/dialog.md) / [datagrid](references/pitfalls/datagrid.md) / [env](references/pitfalls/env.md) |
| [references/tool-mapping.md](references/tool-mapping.md) | CDP工具映射 + evaluate_script 片段库（代码 SSoT 唯一来源） |
| [references/advanced-workflows.md](references/advanced-workflows.md) | 实战经验与关键发现 |
| [references/output-standards.md](references/output-standards.md) | 报告格式/PASS-FAIL标准/截图规范 |
| [assets/verification-report-template.md](assets/verification-report-template.md) | 报告模板 |
| [assets/test-step-template.md](assets/test-step-template.md) | 单步骤模板 |
| [scripts/organize-screenshots.ps1](scripts/organize-screenshots.ps1) | 截图归档 |

## 适用与不适用场景

**适用**（满足任一即进入本 Skill）：
- 任务要求在真实浏览器中验证页面交互、状态流转或弹窗行为
- 已有用例在纯接口/无头方式下被 BLOCKED，需浏览器环境复验
- 缺陷需复现确认，并留存截图或控制台证据
- 需要页面运行时错误（控制台/网络）作为判定依据

**不适用**（命中任一则改用其他方式）：
- 目标是纯后端逻辑校验且无 UI 断言要求 → 优先接口级直接验证
- 目标是批量执行大量用例（批量场景效率优先） → 交给一轮批量回归通道
- 任务性质是修复代码而非验证 → 转修复通道，本 Skill 只承担修复后的回归验证
- 无浏览器/DevTools 通道可用且无法搭建 → 降级为接口与数据层验证，并在报告标注证据缺口