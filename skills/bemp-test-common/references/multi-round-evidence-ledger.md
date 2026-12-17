# 多轮测试证据台账操作手册

> 适用范围：多轮功能测试、验收、回归和缺陷修复复验。所有路径、版本、轮次、评审编号与统计值均由调用方输入，本手册不绑定具体需求或业务数据。
>
> 参数源：`bemp-test-common/config/requirement-baseline-flow.json#multiRoundLedger`；台账字段、状态集合、合并与报告校验参数源：`bemp-test-common/config/test-ledger.json`。

## 1. 目的与边界

本手册用于解决多轮测试中结论漂移、证据层级混用、评审与执行口径不一致、报告与台账版本脱节、任务状态提前回写等问题。目标是让每个用例的当前状态都能追溯到基准断言、原始证据、独立评审裁决和版本变更记录。

**适用**：

- 已有基准用例和历史台账，需要续跑、补测或多轮回归；
- 需要对 PARTIAL、FAIL、BLOCKED、NOT_RUN 项进行缺口分诊与复验；
- 需要独立评审执行证据，并对原结论升级、维持或降级；
- 缺陷修复后需要独立复验、更新缺陷与外部阻塞；
- 报告、台账、任务系统需要同版本收口。

**不适用**：

- 没有基准用例或验收口径的自由探索测试；
- 纯性能、压力或安全专项测试；
- 生产环境变更或生产验收；
- 仅做代码静态评审、没有运行证据的结论；
- 用例本身的编写评审。用例评审审查用例质量，结果评审审查执行证据和整例状态，两者不得互相替代。

## 2. 输入与唯一事实源

续跑前必须实际读取并核验以下输入，禁止凭口述、聊天摘要或上一轮结论直接登记统计：

| 输入 | 权威内容 | 读取要求 |
|---|---|---|
| 基准用例文件 | 用例 ID、名称、优先级、全部必需断言、所需证据层级、外部签认条件 | 读取当前有效版本；用例变更须有书面依据 |
| 当前台账 JSON | 用例当前状态、证据、缺陷、验收字段、汇总、AC 矩阵、评审历史 | 作为当前状态的唯一机器可读事实源 |
| 当前台账 Markdown | 台账的可读视图与统计表 | 与 JSON 同版本；冲突时停止采信并先校验修复 |
| 本轮新增证据 | 请求与响应原文、UI 截图、控制台与网络记录、DB 前后快照、日志、测试输出 | 核实文件真实存在、归属明确、时间与运行环境一致 |
| 评审裁决文件 | 评审编号、评审范围、裁决理由、逐项状态与字段更新 | 必须显式提交，脚本不根据证据自动推断状态 |
| 基准与变更文档 | PRD、需求说明、设计、书面口径变更、裁量决定 | 识别现行口径及尚未关闭的差异 |
| 运行环境记录 | 服务版本、制品与进程指纹、环境、数据库 schema、执行时间 | 证据必须对应本轮被测版本 |
| 缺陷与任务记录 | 缺陷状态、外部阻塞、MTask 原文与当前状态 | 通过查询和读取获得，不沿用记忆中的旧状态 |

口述统计、并行子智能体自述和旧报告数字只能作为盘点线索。实盘用例集合、台账重算统计、任务系统实时查询和实际文件存在性才是验收依据。

## 3. 固定闭环

```text
续跑盘点 → 缺口分诊 → 隔离补测 → 独立评审 → 修复复验（如需）
→ 显式裁决 merge → 全局一致性清扫 → 同版本报告
→ 任务回写 → 交付校验
```

### 3.1 续跑盘点

- **输入**：基准用例、当前 JSON/Markdown 台账、历史快照、旧报告、缺陷与任务记录。
- **动作**：实盘核对 ID 集合、状态分布、证据路径、未闭环项、报告版本和任务状态；保留旧版本快照。
- **输出**：盘点清单、差异列表、本轮重入范围。
- **门禁**：用例 ID 无遗漏、无未解释新增；口述或旧统计与实盘不一致时以实盘为准并登记差异。

### 3.2 缺口分诊

- **输入**：盘点差异、未执行项、失败项、证据缺口、外部阻塞、待签认项和异常归因争议。
- **动作**：逐项区分为未选择执行、证据未采全、实测违背预期、外部依赖阻塞、修复待复验、需求/用例冲突、归属待查；为每项指定补测动作、隔离数据和必需证据层级。
- **输出**：本轮补测与复验清单。
- **门禁**：每个缺口都有明确重入原因和完成判据；不得把整批用例无差别重做，也不得把状态未知项直接视为通过。

### 3.3 隔离补测

- **输入**：补测清单、独立数据号段、运行环境、原始断言。
- **动作**：按基准步骤与全部必需断言执行，采集对应层级的原始证据；涉及临时数据或状态变更时执行快照、恢复和回读。
- **输出**：新增证据、执行记录、逐项建议状态及限制说明。
- **门禁**：证据真实、可读、路径存在、与目标用例和本轮环境相关；执行方只提交建议裁决，不直接覆盖最终台账。

### 3.4 独立评审

- **输入**：当前台账、补测证据、基准断言、缺陷和异常归因材料。
- **动作**：由 `test-lead-reviewer` 或经流程指定的独立结果评审角色核对整例断言、证据层级、缺陷归属、外部签认和状态变化；执行方说明事实，不兼任最终裁决。
- **输出**：显式 `decisions` 文件，包含 `reviewRef`、`section`、`reason`、逐项 ID、目标状态和状态变化理由，以及必要的 AC、缺陷、外部阻塞和总体结论更新。
- **门禁**：证据足以支持目标状态；升、维持或降级均可，但状态变化必须有理由；同一 `reviewRef` 不得承载不同裁决内容。

### 3.5 修复复验（如需）

- **输入**：已确认缺陷、修复版本与部署指纹、原触发场景、正常与相邻回归范围。
- **动作**：修复者实施最小修复，独立验证者按原缺陷证据和基准预期复验；必要时回到隔离补测。
- **输出**：修复证据、复验证据、缺陷状态建议和残余风险。
- **门禁**：修复与验证角色分离；原触发场景、正常场景及要求的回归抽样均有证据；未通过不得关闭缺陷。

### 3.6 显式裁决 merge

- **输入**：评审通过的 decisions、当前台账、版本号和台账 Markdown 路径。
- **动作**：使用 `test_ledger.py merge` 合并；由脚本追加 note、有序去重证据/缺陷、更新显式字段、重算统计并保留评审历史和旧版本快照。
- **输出**：新版本 JSON/Markdown、变更记录、`reviewHistory`、旧版本快照。
- **门禁**：合并后 validate 无 FAIL；相同 `reviewRef` 与内容重放必须幂等，同 `reviewRef` 不同内容必须拒绝；脚本不替评审推断状态。

### 3.7 全局一致性清扫

- **输入**：新版本台账、AC 矩阵、缺陷、观察项、外部阻塞、旧报告表述和任务记录。
- **动作**：逐项核对 summary、各优先级统计、AC 矩阵、defects、observations、externalBlockers、overallConclusion、报告和 MTask；检索已被新证据推翻的旧风险、旧状态和旧结论。
- **输出**：一致性清扫记录及必要的显式补充裁决。
- **门禁**：同一事实在所有载体中一致；旧风险不得因历史段落保留而继续作为当前结论。若台账再次变更，必须重新校验并使报告版本失效或同步更新。

### 3.8 同版本报告

- **输入**：清扫后的同版本台账、报告模板和交付文件清单。
- **动作**：由该版本台账生成报告 Markdown/DOCX，保留必要的历史修订记录，但当前结论、统计、风险和阻塞必须与台账一致。
- **输出**：同版本报告 Markdown 与 DOCX。
- **门禁**：报告包含全部应出现的用例 ID 和统计 token；`validate --report-md --report-docx` 无 FAIL；报告生成时间或版本不得与当前台账错位。

### 3.9 任务回写

- **输入**：任务标识、MTask 原文、已存在且校验通过的报告和结果文件、台账版本、真实验证状态。
- **动作**：先 get 并保留原文，再按任务系统既有字段更新状态、结果摘要和附件；写后回读。
- **输出**：回写前后内容、操作结果和回读记录。
- **门禁**：目标文件实际存在且报告校验通过后，才能写“已生成”；回读 status 与 verified，`verified` 只在真实验证完成时为 true。

### 3.10 交付校验

- **输入**：最终台账、Markdown、报告、证据索引、任务回读和未闭环清单。
- **动作**：再次执行台账与报告校验，核对文件非空、证据路径、ID 集合、统计、版本、任务状态和已知问题。
- **输出**：交付摘要、WARN 处置记录、未关闭阻塞及回归条件。
- **门禁**：validate `FAIL=0`；WARN 已逐条复核、说明并登记；P0/P1 和交付前置项按流程门禁处理，未闭环事项不得被总体结论掩盖。

## 4. 状态判定

整例状态以**基准用例的全部必需断言和所需证据层级**为准，不以本次实际执行的若干步骤、某个接口或某个子项替代。

| 状态 | 判定口径 | 典型边界 |
|---|---|---|
| PASS | 全部必需断言均有符合要求的证据，无已证实的违背项，必需的外部签认已完成 | 局部步骤通过、HTTP 通过、方法级单测通过、开发自测通过均不足以单独判整例 PASS |
| PARTIAL | 已实际执行并取得部分结果，但必需断言或证据未采全，且不存在已实测确认的硬性预期违背 | 只覆盖部分分支、只有 HTTP 证据而仍需 UI 证据、截图或 DB 快照缺失 |
| FAIL | 已有真实证据证明任一硬性预期违背，或目标页面/本次操作相关缺陷导致必需断言失败 | 即使其他子项通过，也不能用局部 PASS 抵消；应登记缺陷和影响范围 |
| BLOCKED | 外部依赖、环境、权限、数据或必要签认使剩余必需断言无法执行 | 必须记录阻塞原因、责任边界和可执行的回归条件；已执行的局部结果另记 |
| NOT_RUN | 本轮选择范围内尚未执行，且没有已取得的执行结论 | 不得把未执行写成 0、PASS 或 BLOCKED；纳入后续补测范围 |

冲突处理顺序：

1. 已实测确认的硬性预期违背优先记 FAIL，同时保留其他阻塞或限制说明；
2. 没有硬性 FAIL，但剩余必需断言因外部依赖无法执行，记 BLOCKED，并单独记录已完成的局部结果；
3. 没有外部阻塞，但只完成部分断言或证据未采全，记 PARTIAL；
4. 未选择执行的项目记 NOT_RUN。

`localImplementationResult` 只描述本地实现或已执行部分；`requirementAcceptance` 描述需求验收。**新评审必须显式标注** `requirementAcceptanceBlocksCase`；若属于整例全部必需断言且仍为 `BLOCKED_SIGNOFF`，设置 `true`，整例不得 PASS。若阻塞仅涉及独立审计行、附加观察项或不影响本条硬断言的局部子项，可保留整例 `PASS` 与局部 `BLOCKED_SIGNOFF`，但必须显式设置 `false`，并通过 `requirementAcceptanceScope` 或 `requirementAcceptanceReason` 写清作用域；显式 false 缺少边界说明时校验 FAIL。

历史台账缺少 `blocksCase` 时按 `defaultBlocksCase=true` 处理，未标注的 PASS 默认 FAIL。仅对**只读读取历史台账**的过渡场景，可在 validate 命令显式追加 `--unmarked-signoff-severity WARN`，把这一类“未标注且默认阻断”的不确定性降为 WARN 并提示补评审 scope；该参数不代表签认关闭或整例验收通过。显式 true 的 PASS 即使传 WARN 仍 FAIL，显式 false 缺 scope 也不降级。merge 不提供此 WARN 开关，合并前后均严格校验，新裁决不得借历史兼容通道生成未标注的新 PASS。旧台账兼容示例：

```powershell
python ".trae/skills/bemp-test-common/scripts/test_ledger.py" validate --ledger "<historical.json>" --markdown "<historical.md>" --report-md "<report.md>" --report-docx "<report.docx>" --unmarked-signoff-severity WARN --config ".trae/skills/bemp-test-common/config/test-ledger.json"
```

用户选择挂起裁量项只代表暂停处理，不代表变更验收口径、免除签认或关闭阻塞。

## 5. 评审、升降级与回退

- 执行方提交事实、证据和**建议状态**；`test-lead-reviewer` 对证据和整例状态作最终裁决。
- 评审可以升级、维持或降级执行方建议；任何状态变化都必须写明理由和依据，不能只写“复核通过”。
- 评审打回后只从对应的缺口、证据或修复环节重入，不要求无差别重做全部用例。
- 缺陷修复与验证必须角色分离；修复者自述、并行任务完成通知和子智能体总结不能作为关闭依据。
- 回退次数与超限处理引用 `_shared/workflow-config.json → rollbackRules.maxRollbackCount` 及 `exceedAction`，本手册不另设固定次数。
- 用例量化预期是执行判定基准。与 PRD 冲突时登记差异并走需求/用例书面变更；变更前按原预期判定，执行方和开发不得自行忽略或改用宽泛解释。

## 6. 异常归因与端点语义

归因前至少收集：完整异常堆栈、请求与响应原文、前端路由和组件信息、发生阶段、操作时序、相关网络与服务日志。

- 只有与目标页面、本次操作或已证实的调用链存在因果关系的异常，才计入本用例 FAIL。
- 其他页面、后台任务或公共组件的异步异常，凭堆栈、网络请求、路由和时序另案登记并关联证据；不得一律算作当前页失败，也不得在未查清前宣布“与本用例无关”。
- 归属不清时保持待查并升级给相应页面或公共组件负责人，不能通过排除法直接关闭。
- 端点不存在或路由未注册特征，包括配置中的 HTTP 状态和约定错误码，只能按 `endpointNotFoundLabel` 记录。具体值统一读取 `test-ledger.json#uncertaintyAttribution.httpStatuses`、`endpointNotFoundCodes` 和 `endpointNotFoundLabel`；除非另有到达目标业务端点的证据，不得写成鉴权拒绝、业务校验拦截或有效写操作已被拦截。
- 安全写探针必须证明请求实际到达预期控制点，并核对响应、DB 前后状态与副作用；端点未找到、鉴权失败和业务拒绝必须分开。
- HTTP 响应字段逐项通过不等于 UI 通过。基准要求 UI 验证时，还必须有实际页面加载目标新模块、操作、渲染结果及必要的控制台/网络证据。

## 7. 数据隔离与并行时序

- 每轮使用登记的隔离键段、业务标识或数据范围，禁止复用真实客户数据和历史冲突键。
- 导入或批量写入前记录历史 COUNT 与关键基线快照，写入后按预期增量和业务键回读；COUNT 只能作为辅助证据，不能替代逐行业务断言。
- 临时 UPDATE、状态预置、锁或开关变更必须遵循“快照 → 变更 → 验证 → finally 恢复 → 回读一致”；中断和失败也不能跳过恢复。
- 并行操作同一数据库时，列表行数、汇总和中间状态必须标注事务与时序快照；终态以错开窗口、隔离数据或清理后复核为准。
- 历史证据、被合并数据和审计记录不得为了让统计或截图“干净”而删除；证据采用追加和新版本保留方式。

## 8. 版本化、幂等与字段保留

- `merge --decisions` 只应用显式输入。状态是否变化、AC 结论、缺陷更新、外部阻塞追加和总体结论均来自评审裁决，脚本不根据证据自动推断。
- 每个状态变化必须有理由；PASS 必须已有证据，非 PASS 按配置保留说明，BLOCKED 必须能追溯阻塞原因。
- `reviewRef` 是评审幂等键：相同 `reviewRef` 与规范化裁决载荷重放时不重复变更；相同 `reviewRef` 但载荷不同必须拒绝，并使用新的评审轮次标识或先纠正输入。
- note 采用追加，evidence 与 defects 按配置有序去重；未知用例字段和顶层字段原样保留，禁止因合并工具不认识而丢弃扩展信息。
- 每次合并保留旧 JSON/Markdown 快照、`previousVersion`、`reviewHistory` 和输入哈希；输出模式与快照命名以 `test-ledger.json#versioning` 为准。历史台账缺少 `ledgerVersion` 或为空白时，使用 `versioning.defaultOldVersion` 作为旧版本及 `previousVersion`，非法路径片段仍拒绝。
- `outputMode=auto` 时，若输入是调用方指定的 current 文件（例如 `results.json` 或团队约定的 `results-final.json`），通常原地更新并生成旧版本快照。若直接对版本化输入（如 `...-vX.json/md`）merge，则只生成新的 `...-vY.json/md`，**不会自动更新 current**。
- 上述版本化 merge 后，必须在交付前显式把指定的 current JSON/MD 同步为新版本，或把后续 merge 的输入改为 current 文件。同步应在新版本 validate 通过后进行，可用 `Copy-Item -LiteralPath "<new.json>" -Destination "<current.json>" -Force`（MD 同理），再用 `Get-FileHash -Algorithm SHA256` 比较源与目标哈希；未完成同步及哈希核对前，禁止声称 current 已更新。工具不预设 current 文件名，也不代替调用方选择交付路径。
- `externalBlockersAppend` 只追加新阻塞；`externalBlockersReplace` 按评审输入整体替换当前清单，二者禁止同时出现。Replace 允许显式空数组，但必须在顶层 `reason` 说明依据，且只用于旧风险确已被新证据推翻或原表述失效的场景；不得为了让报告好看而删除仍未闭环的阻塞。裁决前清单记入 `reviewHistory[].externalBlockersBefore`，旧版本快照仍保留完整历史。
- 不覆盖历史快照。直接手改 JSON 后必须重算并校验统计，但正式评审状态变更仍应留下显式裁决记录。

## 9. 全局一致性清扫

至少逐项核对：

1. `summary` 总数及各状态计数；
2. P0、P1、P2、P3 等已启用优先级的总数和状态计数；`required=false` 且 summary 未提供、用例数为 0 的优先级不强制出现，但只要 summary 或 MD 中存在该范围，就必须重算一致，报告 token 也按同一启用集合校验，ALL 始终检查；
3. 用例 ID 集合、Markdown 表格、基准用例和报告中的 ID；
4. AC 矩阵、缺陷状态、观察项、外部阻塞、总体结论；
5. 报告 Markdown/DOCX 的统计表、逐项结论、已知问题和风险；
6. MTask 的状态、结果摘要、附件与 verified；
7. 旧风险、旧缺陷描述和旧限制是否已被新证据推翻或关闭。

历史修订记录可以保留旧表述，但当前风险章节、当前结论和下一步行动不得继续引用已失效判断。发现台账再次变化后，不得只改报告数字；必须重新生成或复验报告，并重新完成任务回写核对。

## 10. 通用命令模板

以下命令从工作区根目录执行，路径均为相对路径；尖括号内容由当次调用填入。报告路径和用例路径不得写死为某个需求。

### 10.1 校验当前台账与用例 ID 集合

```powershell
python ".trae/skills/bemp-test-common/scripts/test_ledger.py" validate --ledger "<ledger.json>" --markdown "<ledger.md>" --expected-ids "<case-file.md>" --config ".trae/skills/bemp-test-common/config/test-ledger.json"
```

`validation.expectedIds.compare` 支持三种模式：`exactSet` 要求期望与台账 ID 完全一致，适用于全量套件；`expectedSubsetOfLedger` 只要求期望 ID 均存在于台账，台账可额外包含其他用例，适用于定向回归或增量用例文件；`ledgerSubsetOfExpected` 要求台账 ID 全部包含于期望集合，期望缺失于台账和台账额外 ID 均失败。非法值直接报配置错误，不会静默按 `exactSet` 处理。

### 10.2 合并显式评审裁决并生成新版本

```powershell
python ".trae/skills/bemp-test-common/scripts/test_ledger.py" merge --ledger "<ledger.json>" --decisions "<review-decisions.json>" --version "<new-version>" --markdown "<ledger.md>" --config ".trae/skills/bemp-test-common/config/test-ledger.json"
```

通用 decisions JSON 片段（尖括号内容由当次评审填写；状态完全来自显式输入，脚本不根据证据推断）：

```json
{
  "reviewRef": "<review-adjudication.md 或其他唯一评审标识>",
  "section": "<评审章节/轮次>",
  "reason": "<本轮整体裁决依据>",
  "decisions": [
    {
      "id": "TC-DEMO-001",
      "status": "PASS",
      "reason": "<升级、维持或降级的逐项理由；状态变化时必填>",
      "note": "<追加到用例的评审结论>",
      "evidence": ["<本轮新增证据路径或URL>"],
      "evidenceLevel": "<按项目证据分层填写>",
      "limitations": ["<尚未覆盖的边界>"]
    }
  ],
  "acUpdates": {
    "<AC-KEY>": {"status": "<显式AC状态>", "conclusion": "<显式结论>"}
  },
  "defectUpserts": [
    {"id": "<DEFECT-ID>", "status": "<显式状态>", "detail": "<当前说明>"}
  ],
  "externalBlockersReplace": ["<仅在评审确认旧阻塞失效或表述需整体替换时使用；空数组须显式提供>"]
}
```

`externalBlockersReplace` 与 `externalBlockersAppend` 二选一；不需要的可选顶层字段应整体省略，而不是传 `null`。

报告校验默认要求 `checkCaseTableRows=true`：MD 与 DOCX 的用例结果表按 ID 检查恰好一次、无未知/缺失，并逐字段核对名称、优先级、状态和证据级别；正文重复提及 ID 不能替代结果表。DOCX 直接读取 `w:tbl/w:tr/w:tc`。`currentOnly` 统计表策略只核对当前版本/当前章节或用例附录前最后一个完整统计表，历史修订表不作为当前值；当前标记表与 JSON 冲突仍会 FAIL。`checkLedgerVersionToken` 默认开启并做版本边界匹配；旧报告确无版本时可在自定义配置中显式关闭，但不得为通过校验而关闭逐行检查。

### 10.3 校验报告 Markdown 与 DOCX

```powershell
python ".trae/skills/bemp-test-common/scripts/test_ledger.py" validate --ledger "<ledger.json>" --report-md "<report.md>" --report-docx "<report.docx>" --config ".trae/skills/bemp-test-common/config/test-ledger.json"
```

### 10.4 由 JSON 重新渲染台账 Markdown

```powershell
python ".trae/skills/bemp-test-common/scripts/test_ledger.py" render --ledger "<ledger.json>" --markdown "<ledger.md>" --config ".trae/skills/bemp-test-common/config/test-ledger.json"
```

证据相对路径按 `test-ledger.json#validation.evidence.resolveRelativeTo` 解析：`ledgerDirectory`（默认，相对台账所在目录）、`cwd`（相对执行命令时的工作目录）或 `evidenceRoot`。`evidenceRoot` 可由配置或 `--evidence-root` 提供，CLI 优先；选择 `evidenceRoot` 但未提供根目录时输出 WARN 并回退 `ledgerDirectory`。默认证据缺失为 WARN，严格模式可追加 `--strict-evidence` 升为 FAIL；无论脚本是否检查文件存在，评审都应核实证据内容与用例的相关性。

## 11. 挂起裁量项的口径

用户明确选择“挂起、暂缓、待后续确认”时，只表示当前流程暂停推进或保留为未闭环事项。它不等于同意当前实现、不等于修改验收标准、不等于关闭外部阻塞，也不等于允许将 `requirementAcceptance` 或整例改为 PASS。恢复处理时从原缺口和原签认条件继续，并保留完整决策记录。
