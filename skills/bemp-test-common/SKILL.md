---
name: bemp-test-common
version: "1.2.0"
description: BEMP 测试共享资源与多轮证据台账。用于用例索引、测试标准、结果复核、统计对账、评审合并、版本快照和报告一致性校验。
whenToUse: "需要查阅 BEMP 系统功能地图、测试优先级矩阵、用例编写标准、测试数据管理指南，或需要访问 test-cases/ 目录；也适用于多轮测试台账、结果复核、统计对账、证据链、评审合并、版本快照和报告一致性校验"
triggers:
  - "功能地图"
  - "优先级矩阵"
  - "用例标准"
  - "test-cases/"
  - "test-index.json"
  - "测试数据管理"
  - "多轮测试台账"
  - "结果复核"
  - "统计对账"
  - "证据链"
  - "版本快照"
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

## 职责定位

本技能是 BEMP 测试体系的基础设施层，不独立执行任务，而是为上层两个技能提供统一的数据资源：

```
bemp-test-common（共享资源：用例文档 + 参考指南 + 用例索引）
    ├── bemp-testcase-generator（用例编写，引用 common 资源）
    └── bemp-webapp-testing（用例执行，引用 common 资源）
```

**核心原则**：功能地图、优先级矩阵、测试标准、数据管理指南、用例文档和用例索引只有一份，由本技能统一管理，避免多头维护导致版本分歧。

## 目录结构

```
bemp-test-common/
├── SKILL.md                          本文件
├── config/                           技能配置（规范参数/门禁/命名约定）
│   ├── requirement-baseline-flow.json 基准流程与多轮台账闭环参数
│   └── test-ledger.json              台账状态/校验/合并/版本化/报告校验参数
├── references/                       共享参考文档
│   ├── website-functional-map.md     功能地图：6子系统 285+ 页面清单、路由映射
│   ├── test-priority-matrix.md       优先级矩阵：P0-P3 分级、高风险场景
│   ├── testing-standards.md          用例编写标准、BEMP 特有验证点
│   ├── test-data-management.md       Oracle MCP 测试数据准备流程、核心表结构
│   └── multi-round-evidence-ledger.md 多轮补测、独立评审、显式合并与同版本交付手册
├── scripts/
│   └── test_ledger.py                台账校验/评审合并/Markdown渲染（标准库）
├── test-cases/                       用例文档（按 common/sm/bm/be/ce 子系统）
│   ├── common/                       通用/登录
│   ├── sm/                           系统管理
│   ├── bm/                           业务管理
│   ├── be/                           场内交易
│   └── ce/                           场外交易
├── test-data/                        测试数据（由 generator 第五步生成）
│   └── {模块}-test-data.md           按模块命名的测试数据文件
└── test-index.json                   用例索引：test-cases ↔ scripts 双向映射
```

## 关联技能

| 技能 | 关系 |
|:---|:---|
| `bemp-testcase-generator` | 引用本技能的 references、test-cases、test-index.json 进行用例编写 |
| `bemp-webapp-testing` | 引用本技能的 references、test-cases、test-index.json 进行用例执行 |
| `bemp-chrome-devtools-test` | 二轮验证时引用本技能的 test-cases 和 references 进行缺陷确认和回归验证 |
| `bemp-implementation-engineer` | 通过 Oracle/MySQL MCP 操作数据库，配合 test-data-management.md 准备测试数据 |

## 用例文件与索引规范（复盘沉淀）

> 来源：本轮"审批&指导利率改造"实测复盘。规范参数均走 `config/config.json`，文档只引用配置键。

### 索引自洽三处核对

用例发布前必须核对三处统计一致（配置走 `indexConsistency`）：

```
用例文件头统计 = 文件分组合计 = test-index.json case_count
```

- 任一不一致 → **视为发布阻塞**（`on_mismatch=publish_blocked`），修正后才可提交执行
- 核对清单（可脚本化的校验要点，**不新增必须运行的脚本**，走 `indexConsistency.checklist`）：
  1. 文件头"用例合计"数字 = 文件内各分组小计之和
  2. 文件分组合计 = test-index.json 对应条目 case_count（case_count=null 的条目按 1 计并与文件核对）
  3. 新增/删除用例后，文件头统计与 test-index.json 同步更新，更新后重跑三处核对
- 核对证据留档（人工核对记录或临时脚本输出均可）

### 用例文件命名与版本规范

配置走 `namingConvention`：

- 文件名：`{域}-{主题}-{用途}-{日期}.md`（用途取 full-functional/increment/defect-recheck 等，日期 YYYYMMDD）
- 用例主键：`TC-{模块}-{系列}-{序号}`（模块取 `bemp-testcase-generator/config/generator-config.json → case_id_prefixes`；存量三段式编号保留兼容，读侧兼容两种格式）
- 系列冲突检测要点（走 `series_conflict_check`）：新系列前先扫描 test-index.json 已有 series 标识，禁止复用含义不同的同名系列；同一需求迭代衍生（recheck/increment）沿用原 series、以文件名用途/日期区分；编号按 `testcase-prefix-coordination.json` 的 max+1 规则同系列连续分配

### 口径基线锚点

本轮"审批&指导利率改造"实证用法，配置走 `caliberAnchor`（开关 `anchor_snapshot: on|off`）：

- 用例预期值（字典行数/参数值/码值等）以**字典/参数实查值为锚点**，不直接写死数值
- `anchor_snapshot=on` 时在**用例文件头登记锚点快照**（字段走 `snapshot_fields`：锚点来源/查询SQL或配置键/实查值/查询日期）
- 口径变更时以快照差异定位受影响用例，配合 `bemp-testcase-generator` 的 caliber-change 清单逐条修订

## 共享操作模式

以下操作模式从实战复盘中提炼，适用于所有测试技能（Playwright 和 Chrome DevTools），确保一致性：

### 登录流程（配置驱动 + 多策略降级）

```
Step 1: 从配置读取账号密码（优先环境变量 → 配置文件 → 默认值，禁止硬编码）
Step 2: 策略A - 原生setter + dispatchEvent（首选）
Step 3: 检测强制登录弹窗 → 如有则确认
Step 4: 验证登录态
Step 5: 若策略A失败 → 降级策略B/C
```

### 菜单导航（精确匹配 + 逐级展开）

```
Step 1: 从配置读取菜单树层级
Step 2: 精确文本匹配菜单项（非模糊搜索，避免歧义）
Step 3: 逐级点击 → 每步等待加载完成
Step 4: 确认目标页面已渲染
```

### DataGrid 行选中（全属性设置 + 双重验证）

```
Step 1: 定位目标行
Step 2: 尝试 click checkbox/radio
Step 3: 等待 500ms 后验证选中状态
Step 4: 若选中无效 → 同时设置 selects + selectIds + currentSelectList + currentSelect
Step 5: 触发 $forceUpdate → 再次验证
```

### v-if 条件字段（先条件后验证）

```
Step 1: 检测字段是否可见
Step 2: 若不可见 → 先设置触发条件值（如交易类型）
Step 3: 等待 500ms → 再次检测可见性
Step 4: 字段可见后设置值并验证
```

> ⚠️ **已知设计权衡**：银行基础信息（`name`、`url_prefix`）在 `bemp-testcase-generator/config/generator-config.json` 和 `bemp-webapp-testing/config/test_config.json` 中各自维护，目前未提取到本技能。原因是两个配置的银行字段用途不同（generator 仅需 name/url_prefix，testing 还需 login/pages/component_base 等运行时字段），强行合并会导致配置臃肿。后续如冲突加剧可考虑将 name/url_prefix/active_bank 提取到本技能统一管理。

## 基准文档驱动全面测试流程（配置驱动，复盘沉淀）

流程配置唯一来源：`config/requirement-baseline-flow.json`（取参：`python "..\_shared\load_config.py" --file "config\requirement-baseline-flow.json" --get <key>`；参数名/号段/目录/环境值不在本文件重复定义）。

### 固定流程（键：`testFlow.phases` / `testFlow.order`）

```
baseline_audit → asset_inventory → delta_plan → deploy_fingerprint → incremental_verify
→ core_regression → open_item_retest → independent_ui_review → defect_register → fix_verify → closeout_report
```

- `asset_inventory` 与 `deploy_fingerprint` 可并行（`testFlow.parallelizable`）；新缺陷/用户反馈从 `defect_register`/`fix_verify` 重入（`testFlow.reEntry`）。
- `baseline_audit`：按 `baselineDocuments.roles` 解析基准文档，执行 `integrityChecks`（0 字节/缺失按动作阻断或登记），按 `openItemsExtraction` 生成 decision-register。
- `delta_plan`：需求条目 × 现有用例 × 历史证据差异矩阵，登记本轮号段与证据目录（`evidenceAndIsolation`）。
- `deploy_fingerprint`：`deploymentFreshness` 三重链（源码 mtime < 制品 mtime < 进程启动时间）+ SHA/PID/端口/日志致命扫描 + 前端生效校验。
- `incremental_verify` / `core_regression` / `open_item_retest`：无证据不得 PASS；未测量写 null 不写 0；BLOCKED 带回归条件（键：`decisionRules`、`evidenceAndIsolation`）。
- `defect_register` / `fix_verify`：统一缺陷编号与严重度；修复前裁量项先取得用户决策；修复与验证角色分离；验证项按 `fixVerification.cases`。
- `closeout_report`：按 `closeout.files` 产出 results.md/results.json/defects.md/报告 md+docx；统计以任务系统/DB 实时查询为准（`closeout.statisticsSource`），五处统计一致、证据索引路径真实存在。
- `independent_ui_review`（键：`testFlow.order` / `testFlow.phases` 中 id=`independent_ui_review` 项、`independentUiReview`）：由 `bemp-chrome-devtools-test` 在新会话/新上下文执行只读 UI 复核，逐项对照首轮证据；偏差先归因再定缺陷；输出独立 `{evidenceRoot}/two-round-{round}/` 目录与 `ui-review-summary.md`（`independentUiReview.gate` 未闭合不得进入 `defect_register`）。
- 运行制品定位（键：`runtimeArtifactLocator`）：以运行进程为主证，按 `resolutionOrder` 解析（进程命令行→工作目录→classpath→部署目录候选），记录 `recordFields`；私有 JVM 参数按 `jvmArgPreservation` 保留并回读；路径不符按 `mismatchAction` 处理。
- 可观测义务抽取（键：`observableObligationExtraction`）：按 `obligationTypes` 抽取业务记录/告警/日志/提示/审计字段类义务，逐条经 `mappingRule` 映射用例断言，`assertionRule` 落到可复核证据；缺口按 `gapRegister` 登记（并入或补充既有用例，不重排编号）。
- 数据基线与隔离（键：`evidenceAndIsolation.dataBaselineDriftRule` / `evidenceAndIsolation.preserveFixturesRule`）：UI 计数/列表断言与同一时点 DB 同条件计数对齐；本轮隔离数据与证据保留不清理，清理仅限临时变更并回读。
- 修复验证（键：`fixVerification.regressionImpactGroups` / `fixVerification.regressionMappingRule` / `fixVerification.verificationPatterns`）：按修改点关键字映射受影响用例组并全组回归；并发/时序缺陷走 `concurrentOrTimingDefect`（多轮自然并发+受控探针+清理回读），异常包装/ID 唯一性/通道语义/可观测义务按各自 pattern。
- 收口（键：`closeout.versionedOutputRule` / `closeout.fixBeforeAfterSection`）：报告与台账按版本/轮次命名不覆盖旧版；修复前后对比按 `fixBeforeAfterSection.fields` 填齐后方可交付。

### 判断逻辑摘要（键：`decisionRules`）

| 判断点 | 规则 |
|---|---|
| 文档冲突 | `baselineDocuments.roles[].priority` 小者为准并登记差异 |
| 空/缺失基准 | `integrityChecks` 动作处理，不得当作已读 |
| 实现与基准冲突 | 以基准为准；是否改代码/改用例须按裁量项确认 |
| 证据缺失 | 仅静态推断最多 PARTIAL/BLOCKED，禁止 PASS |
| 临时改造异常分支 | 快照→变更→验证→恢复→回读，失败/中断也要恢复（`decisionRules.temp_mutation_restore`） |
| 修复范围 | 仅覆盖已确认缺陷，相邻问题登记不顺手改（`decisionRules.scope_boundary_fix`） |
| 运行制品定位 | 以运行进程命令行/工作目录/classpath 为准定位实际加载制品，不按常见部署目录猜测（`runtimeArtifactLocator.mismatchAction`） |
| 可观测义务 | 记录/告警/日志/提示/审计字段逐条映射断言；仅验主行为不等于覆盖（`observableObligationExtraction.assertionRule`） |
| UI 独立复核 | 新会话只读复核并对照首轮；偏差先归因，门禁未闭合不得进入缺陷登记（`independentUiReview.gate`） |
| 数据基线漂移 | UI 计数与同一时点 DB 同条件计数对齐，禁止沿用历史总数（`evidenceAndIsolation.dataBaselineDriftRule`） |
| 修复影响面 | 按变更点映射用例组并全组回归，不只测原缺陷用例（`fixVerification.regressionImpactGroups`） |
| 并发/时序缺陷 | 多轮自然并发 + 受控探针补证，探针清理后回读残留（`fixVerification.verificationPatterns.concurrentOrTimingDefect`） |
| 通道语义差异 | 带会话调试通道与无会话外部链路的字段差异登记为通道前提/待联调，不直接定缺陷（`fixVerification.verificationPatterns.channelSemantics`） |
| 版本化交付 | 报告与台账按版本/轮次命名不覆盖旧版，含修复前后对比（`closeout.versionedOutputRule` / `fixBeforeAfterSection`） |

**适用**：有 PRD/需求说明/设计文档的功能测试、验收、回归、缺陷修复验证与多轮交付收口；运行主机/制品可追溯且可构造隔离数据与受控探针的多轮全面测试与修复部署回归（详见 `applicability.useWhen`）。
**不适用**：无基准文档的探索测试、性能测试、安全测试、纯代码静态评审、生产环境变更验收；无法获取运行主机/进程信息且禁止部署重启的黑盒环境、真实外部链路验收（详见 `applicability.avoidWhen`）。

## 多轮补测与版本化台账

适用于已有用例、历史台账和新增证据的续跑、验收、回归及修复复验。完整判定、异常归因、数据隔离、幂等合并和回写规则见 [多轮测试证据台账操作手册](references/multi-round-evidence-ledger.md)。

流程参数唯一来源为 `config/requirement-baseline-flow.json → multiRoundLedger`；状态字段、合并、版本化与报告检查参数来源为 [config/test-ledger.json](config/test-ledger.json)。固定 10 步：

1. **续跑盘点**：实盘读取用例、台账、快照、报告、缺陷和任务，不采信口述统计。
2. **缺口分诊**：区分未执行、证据不足、实测失败、外部阻塞、修复复验、口径冲突和归因待查。
3. **隔离补测**：按基准全部必需断言和证据层级补测，临时变更最终恢复并回读。
4. **独立评审**：执行方提交建议，独立结果评审核对证据并作最终裁决。
5. **修复复验（如需）**：修复与验证分离，验证原场景、正常场景及要求的回归范围。
6. **显式裁决 merge**：仅合并评审 decisions，保留理由、评审历史、未知字段和旧版本快照。
7. **全局一致性清扫**：核对统计、优先级、AC、缺陷、观察、外部阻塞、结论、报告、任务及旧风险表述。
8. **同版本报告**：由当前台账生成报告，校验用例结果表逐行状态/名称/优先级/证据级别、当前统计表和版本 token；正文 ID 提及不能替代表格逐行校验。台账再变更必须重新生成或复验。
9. **任务回写**：先 get 保留原文，文件存在且校验通过后才写“已生成”，写后回读 status/verified。
10. **交付校验**：台账与报告 validate `FAIL=0`，WARN 逐条复核，未闭环项保留回归条件。

从工作区根目录执行，尖括号参数由调用方传入：

```powershell
python ".trae/skills/bemp-test-common/scripts/test_ledger.py" validate --ledger "<ledger.json>" --markdown "<ledger.md>" --expected-ids "<case-file.md>" --config ".trae/skills/bemp-test-common/config/test-ledger.json"
python ".trae/skills/bemp-test-common/scripts/test_ledger.py" merge --ledger "<ledger.json>" --decisions "<review-decisions.json>" --version "<new-version>" --markdown "<ledger.md>" --config ".trae/skills/bemp-test-common/config/test-ledger.json"
python ".trae/skills/bemp-test-common/scripts/test_ledger.py" validate --ledger "<ledger.json>" --report-md "<report.md>" --report-docx "<report.docx>" --config ".trae/skills/bemp-test-common/config/test-ledger.json"
```

## 适用与不适用场景

**适用**：
- 用例编写/执行技能需要查阅或更新共享资源（功能地图/优先级矩阵/测试标准/用例文档/用例索引）
- 用例文件新建、统计口径变更、索引三处核对、口径锚点快照登记
- 多轮测试台账续跑、结果复核、统计对账、证据链整理、显式评审合并、版本快照与同版本交付
- 多轮迭代全面测试与缺陷修复部署回归（运行进程/制品可追溯、本地可构造隔离数据与受控探针）
- 运行制品定位、可观测义务抽取、独立 UI 复核、修复影响面矩阵与版本化修复前后对比的流程判定
- 多技能间需要单一数据源仲裁（以本技能资源为准）

**不适用**：
- 无基准探索测试、纯性能/安全专项、生产变更验收的台账闭环（按对应专项或变更流程处理）
- 无法获取运行主机/进程信息且禁止部署重启的黑盒环境（仅黑盒验证并须登记限制项）；真实外部链路验收（须专项联调）
- 直接执行测试（走 `bemp-webapp-testing` / `bemp-chrome-devtools-test`）
- 用例内容设计/生成（走 `bemp-testcase-generator`）
- 测试数据 SQL 落库执行（走 `bemp-implementation-engineer` + DB MCP 通道）