---
name: "bemp-advanced-doc-generator"
description: "BEMP项目技术文档自动生成：基于.docx模板和代码扫描数据，填充生成概要设计说明书、详细设计文档。支持单元测试报告(xlsx/Word)、测试用例、测试报告的模板驱动生成。支持配置驱动的Excel从零生成（excel-custom）。触发时机：用户要求生成/编制/撰写BEMP项目的概要设计、详细设计、测试文档，或要求基于模板填充文档内容，或要求将MD/JSON数据源转为格式化Excel。"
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

# BEMP 高级文档生成器 v13.0

> **v13.0 变更（2026-07-22）**：新增3项能力——(1) 图表生成混合方案（drawio-skill + mcp-server-chart，12种图表类型，5级降级链）；(2) 交付文档质量审核清单（7类审核项）；(3) 测试报告版本迭代机制。全部参数配置化，支持三级配置继承。

## 触发条件

Use this skill when:
- 用户要求**基于模板生成/填充** BEMP 概要设计说明书或详细设计文档（核心场景）
- 用户要求生成 BEMP 单元测试报告（Word 或基于 xlsx 模板填充）
- 用户要求从需求文档生成 BEMP 测试用例或测试报告
- 用户要求将 MD/JSON 数据源转为格式化 Excel（`excel-custom` 类型）

Do NOT use this skill when:
- 用户仅要求阅读/查看已有文档
- 用户要求编写代码或修复 bug
- 用户要求生成 PRD/需求文档（应使用 `bemp-generate-prd`）

## 输入输出

Input:
- `--type` (string): 文档类型，必选一：`outline-design`|`design`|`unit-test-report`|`unit-test-report-xlsx`|`testcase`|`testreport`|`excel-custom`
- `--module` (string): 模块/银行名称，必填
- `--requirement` (string): 需求文档路径（Markdown）或项目根目录
- `--template` (string): 自定义 .docx 模板路径，可选
- `--bank` (string): 银行级配置代码，自动加载配置
- `--test-filter` (string): 测试类名过滤（逗号分隔）
- `--json` (bool): 是否输出 JSON 结构化结果

Output:
- `outputPath` (string): 生成的文件绝对路径
- `success` (bool): 是否生成成功
- `validation` (object): 文档校验结果

## 执行管线（9 阶段管道）

### 阶段 1：数据准备
需求文档解析 → `_design-data-{date}.json`；项目代码扫描 → `_scan-data.json`。
**门禁**：`subsystems` 数量 > 0，否则终止。

### 阶段 2：模板预处理（不可跳过）
复制模板 → 封面替换 → `full_template_cleanup`（蓝色清理+示例清除+备注清除）→ 窜行表格修复 → 目录结构确保。

### 阶段 3：图表生成（可并行）
> v13.0 混合方案，详见 [DETAILS.md](./DETAILS.md) 的"图表生成混合方案"章节。

**智能体前置流程（preGeneration，必须先执行）**：
1. 读取 `config/chart-tools.json` 的 `chartTypes`，识别 `preferredEngine` 为 `drawio` 或 `mcp` 的图表类型
2. 对 `preferredEngine=drawio` 的图表（部署图/ER图/UML类图/时序图/活动图）：通过 Skill 工具调用 `drawio-skill`，传入对应 preset 和数据，生成 PNG 到 `output/diagrams/`
3. 对 `preferredEngine=mcp` 的图表（架构图/网络图/组件图/统计图）：检查 `mcp_mcp-server-chart` 可用性，可用则通过 `run_mcp` 调用并下载 URL 为本地 PNG，不可用则跳过由脚本降级
4. 完成前置生成后，运行文档生成脚本，脚本检测 `output/diagrams/` 已存在的 PNG 并跳过，仅处理未生成的图表类型

**降级链**：drawio→mcp→graphviz→antv→matplotlib→placeholder。drawio/mcp 由智能体调用（agentDriven），graphviz/antv/matplotlib 由脚本调用。

**门禁**：`enforceDiagramGate` 检查三图齐全 + 大小 > 10KB。

### 阶段 4：章节填充（核心管线）
> 6级优先级策略，详见 [DETAILS.md](./DETAILS.md) 的"章节填充优先级策略"章节。

特殊处理（必须在通用匹配前）→ H1+H2组合匹配 → H1匹配 → H2匹配 → 模糊匹配 → `fill_empty_chapter` 兜底。

### 阶段 5：后处理
业务子模块插入 → 架构图插入 → ER图插入 → 修订记录更新 → 术语表清理 → 正文缩进 → 表格样式 → 保存 → 目录更新注入。

### 阶段 6：文档校验
自动验证：标题层级一致性、蓝色字体残留=0、占位符残留=0、表格字体统一、ER章节位置。

### 阶段 7：迭代闭环（用户反馈时触发）
用户反馈 → 根因分析 → 修复代码 → 重新执行管线 → 校验通过 → 输出 `-v{n+1}.docx`。最多迭代5次。

### 阶段 8：交付文档质量审核（v13.0 新增）
> 详见 [DETAILS.md](./DETAILS.md) 的"交付文档质量审核"章节。

7类审核项（QC001硬编码/QC002功能号/QC003日期/QC004章节结构/QC005占位符/QC006图表完整性/QC007表格完整性）。阻断项不通过→阻断交付。

### 阶段 9：测试报告版本迭代（v13.0 新增）
> 详见 [DETAILS.md](./DETAILS.md) 的"测试报告版本迭代"章节。

仅适用于 testreport 类型。版本号 `v{major}.{minor}`，7步迭代工作流，最多迭代10次。

## 模板降级链

> 配置源：[config/template-fallback.json](config/template-fallback.json) 的 `fallback_chain`（默认值即两级：模板驱动/结构化生成）。逐级尝试，成功即停。

| 级别 | 进入条件 | 行为 | 交付登记 |
|------|---------|------|---------|
| 1 模板驱动 | 项目 .docx 模板可用，且版式结构与目标文档类型匹配（章节/表格可定位） | 走既有模板填充管线（阶段2-6） | 无需登记 |
| 2 结构化生成 | 模板缺失/损坏，或版式与目标文档类型不匹配（章节定位失败/表格结构不符） | docx 用 python-docx 从零构建、Excel 走 excel-custom 管线；正文以数据表为主 | 必须在交付 README 登记降级原因（附核验证据）、生成方式、版式差异点（字段见 `delivery_readme_registration_fields`） |

**降级判定流程**（existenceCheck）：模板存在性按命令级核验（索引命中不算存在）→ 章节定位试运行；定位失败仅重试 1 次即进入第 2 级，禁止反复重试模板路径。

**图表缺失不阻塞**（`chart_missing_policy.allow_blocking=false`）：图表全部引擎失败时以数据表呈现对应信息，不中断交付。

## 数据一致性红线

> 配置源：[config/quality-checklist.json](config/quality-checklist.json) `checks.data-consistency-check`（QC008）。阻断级（blocking），不通过不得交付。

1. **统计逐项一致**（`statisticsConsistency`）：文档中的统计值（用例数/通过率/缺陷数与缺陷 commit 引用）必须与数据源文件逐项比对一致，禁止手改数字
2. **禁止美化**（`noBeautification`）：BLOCKED/未执行/已知限制必须如实写入文档，不得转为通过或静默省略
3. **生成后自检清单**（`postGenerationSelfCheck.checklist`，全部通过才交付）：文件可打开 / 章节齐全 / 表格行数=数据源记录数 / 文件大小 >0

## 三级配置继承体系（v13.0）

所有配置文件支持三级继承：技能级（默认）→ 项目级（覆盖）→ 银行级（覆盖）。

**合并策略**：deep-merge，子级覆盖父级同名字段，数组整体替换。

**配置文件清单**：

| 配置文件 | 用途 |
|---------|------|
| `config/chart-tools.json` | 图表工具混合方案（12种图表 + 5级降级链） |
| `config/quality-checklist.json` | 交付文档质量审核清单（8类审核项，含 QC008 数据一致性） |
| `config/template-fallback.json` | 文档模板降级链（模板驱动 → 结构化生成两级，降级登记与图表缺省策略） |
| `config/report-versioning.json` | 测试报告版本迭代管理 |
| `config/excel-doc-types.json` | Excel从零生成文档类型定义 |
| `config/banks/<银行代码>.json` | 银行级个性化配置 |

**覆盖方式**：
1. 项目级：在 `config/` 下创建 `<文件名>.override.json`
2. 银行级：在 `config/banks/<银行代码>.json` 中添加对应字段

## 关键策略摘要

| 策略 | 说明 | 详细文档 |
|------|------|---------|
| 图表混合方案 | drawio+mcp 5级降级链 | [DETAILS.md](./DETAILS.md) |
| 质量审核 | 7类审核项，阻断/主要/次要三级 | [DETAILS.md](./DETAILS.md) |
| 版本迭代 | 7步工作流，7种变更类别 | [DETAILS.md](./DETAILS.md) |
| 章节填充优先级 | 6级匹配策略，特殊处理优先 | [DETAILS.md](./DETAILS.md) |
| 文档内容管理 | ContentRegistry 按需加载 | [DETAILS.md](./DETAILS.md) |
| 蓝色文本清理 | 分阶段清理+两次清理 | [DETAILS.md](./DETAILS.md) |
| xlsx模板填充 | Schema优先，6步管线 | [DETAILS.md](./DETAILS.md) |
| 银行级配置 | 参数优先级：CLI > 银行配置 > 默认 | [DETAILS.md](./DETAILS.md) |
| Excel从零生成 | 配置驱动，4步管线 | [DETAILS.md](./DETAILS.md) |
| 失败处理矩阵 | 阻断/警告/信息三级处理 | [TROUBLESHOOTING.md](./TROUBLESHOOTING.md) |
| 复盘经验 | 6种失败模式与对策 | [TROUBLESHOOTING.md](./TROUBLESHOOTING.md) |

## 注意事项

- 概要设计说明书内容基于 `_scan-data.json` 动态构建，**不硬编码**特定项目/银行业务内容
- 技术栈描述基于 `techStack` 字段动态匹配 `config/tech-descriptions.json`
- 非功能性章节条件生成（检测到 Redis → 缓存策略，检测到 Dubbo → 服务治理）
- 需求文档必须为 Markdown 格式
- BEMP 流程规范：本技能属于"输出交付文档"阶段，必须通过 `document-delivery-engineer` 智能体调用

## 命令速查

```bash
cd bemp-advanced-doc-generator

# 概要设计说明书（代码库自动扫描 + 模板填充）
node scripts/cli.js -t outline-design -m "银行名称" -r "项目根目录" --json

# 概要设计说明书（自定义模板）
node scripts/cli.js -t outline-design -m "银行名称" -r "项目根目录" --template "模板.docx" \
  --cover-placeholders "XXX信息系统/项目=项目名;XXX=项目名;2018=2026" --json

# 详细设计文档（Word — 从需求MD生成）
node scripts/cli.js -t design -m "模块名称" -r "需求.md" --template "模板.docx"

# 详细设计文档（从预生成 design_data JSON 生成，跳过需求分析）
node scripts/cli.js -t design -m "模块名称" --template "模板.docx" --design-data "_design-data.json"

# 详细设计文档（保留模式：仅替换封面，保留模板全部正文）
node scripts/cli.js -t design -m "模块名称" --template "模板.docx" --preserve

# 单元测试报告（Excel，基于 xlsx 模板填充）
node scripts/cli.js -t unit-test-report-xlsx -m "模块名称" \
  --xlsx-template "模板.xlsx" --test-source "测试代码目录" --mode unit --json

# 单元测试报告（Excel，银行级配置自动加载）
node scripts/cli.js -t unit-test-report-xlsx -m "模块名称" --bank <银行代码> --json

# SIT 测试用例（Excel，从需求文档分析生成）
node scripts/cli.js -t testcase -f excel -r "需求文件.md" -m "模块名称" --json

# 测试报告
node scripts/cli.js -t testreport -m "模块名称"

# Excel 从零生成（配置驱动）
node scripts/cli.js -t excel-custom --excel-doc-type test-case-custom --md-files "用例1.md" "用例2.md" -m "模块名称" --json
```

### 新增参数

| 参数 | 版本 | 类型 | 说明 |
|------|------|------|------|
| `--design-data` | v8.1 | string | 预生成 design_data JSON 路径，跳过 RequirementAnalyzer |
| `--preserve` | v8.1 | flag | 保留模式，仅替换封面 |
| `--excel-doc-type` | v11.0 | string | excel-custom 子类型 |
| `--md-files` | v11.0 | string[] | MD 数据源文件路径 |
| `--json-files` | v11.0 | string[] | JSON 数据源文件路径 |
| `--bank` | v9.0 | string | 银行配置代码 |
| `--test-filter` | v9.0 | string | 测试类名过滤 |

## 详细文档（渐进式披露）

| 文档 | 内容 | 何时查阅 |
|------|------|---------|
| [DETAILS.md](./DETAILS.md) | 图表混合方案、质量审核、版本迭代、章节填充策略、文档内容管理、蓝色文本清理、xlsx模板填充、银行级配置、Excel从零生成 | 需要了解详细操作逻辑、配置参数、管线细节时 |
| [TROUBLESHOOTING.md](./TROUBLESHOOTING.md) | 失败处理矩阵、复盘经验、适用/不适用场景、通用化设计原则 | 遇到失败场景需要排查、了解历史问题和对策时 |

## 测试交付收口清单（复盘沉淀，配置驱动）

流程与文件清单参数源：`bemp-test-common/config/requirement-baseline-flow.json → closeout`（`files`/`statisticsSource`/`consistencyRule`/`evidenceIndexRule`）。

- **交付物**：按 `closeout.files` 生成 results.md、results.json、defects.md、报告 md 与同名 docx；命名走 `namingTemplate`（`{prefix}`/`{topic}`/`{round}`/`{date}` 由调用方传入，不在技能内写死需求名/日期）。
- **统计以实时查询为准**：`statisticsSource`（任务系统/DB 实时快照）为准，`results.md`/`results.json`/`defects.md`/报告/任务系统五处统计一致后再交付；禁止沿用旧报告数字。
- **证据索引真实存在**：交付前对索引路径做存在性核对（`evidenceIndexRule`）。
- **报告与台账同版本**：报告必须由当前台账版本生成，当前结论、统计、风险与外部阻塞不得沿用旧版；生成后调用 `bemp-test-common/scripts/test_ledger.py validate --report-md "<report.md>" --report-docx "<report.docx>"`（同时传入当前 `--ledger` 与配置）核对全部用例 ID 和统计，具体命令以 `closeout.reportDocxValidation` 为准。
- **产物先行再回写**：若报告生成与 MTask 回写并行，任务结果只能在报告文件实际存在、非空且上述校验通过后写“已生成”；回写前先 get 保留原文，回写后回读 status/verified，verified 必须与真实验证证据一致。
- **台账后变即失效重验**：报告完成后如台账再次变更，必须重新生成或复验报告，重新核对 ID、统计和任务状态，禁止只更新台账而保留旧报告。
- **md→docx**：用 python-docx 转换并校验标题数/表格数/中文显示正常；源路径、目标路径、校验项由调用参数传入。
- **版本化不覆盖历史报告**：新版本 md/docx 按 `closeout.versionedOutputRule` 与 `config/report-versioning.json → versionRules`（`preserveHistory` / `noOverwritePrevious` / `fileNamingPattern`）另存新版本号文件，禁止覆盖或就地重写历史版本；版本增量追加写入版本历史与修订记录（`historyIncrementRule`）。
- **修复验证类报告必含修复前后对比**：命中 `config/report-versioning.json → fixVerificationReport`（`required=true`）时，报告须按 `closeout.fixBeforeAfterSection` 及 `fixVerificationReport.requiredSections` 成节呈现 `artifact_before` / `artifact_after` / `deployment_fingerprint` / `defect_behavior_before_after` / `regression_scope_results` / `ledger_status_changes` / `remaining_open_items`，字段口径引用配置不在此复述；缺项按 `onMissing` 阻断交付，补齐后出新版本。
- **报告写入的证据要素**：修复前后制品 SHA/大小/mtime 与进程 PID/启动时间/新鲜度核验（`deploymentFreshness` 口径）、二轮独立复核结论（`independentUiReview`）、未闭环外部阻塞及其回归条件，须写入报告正文与证据索引，不得以口头结论代替。
- **五处统计一致与同版本台账**：交付前按 `config/report-versioning.json → consistencyFiveWay` 逐源核对（判定以 `closeout.consistencyRule` 为准，实时口径取 `closeout.statisticsSource`）；同版本约束见 `closeout.sameVersionRequired`。本条与上文"统计以实时查询为准 / 报告与台账同版本"配套执行，不再重复展开。

## 适用与不适用场景

**适用**（满足任一即进入本技能）：
- 任务要求产出结构化交付文档（设计类/报告类/用例类），且存在可解析的数据源（需求文本/代码扫描结果/测试结果文件）
- 已有版式模板且需按模板填充内容
- 模板缺失但接受以结构化方式生成，并在交付说明中登记差异

**不适用**（命中任一则改用其他方式）：
- 任务是编写或修改业务代码 → 转开发通道
- 仅有文档阅读/摘录需求，无新文档产出 → 直接阅读，不进入生成管线
- 数据源文件缺失或为空 → 先补齐数据源；禁止虚构内容填充文档
- 输出物是交互式问答或演示说明，非正式交付文档 → 不进入本管线
