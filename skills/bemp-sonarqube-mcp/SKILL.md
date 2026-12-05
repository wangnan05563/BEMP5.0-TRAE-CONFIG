---
name: "bemp-sonarqube-mcp"
description: "BEMP项目SonarQube代码质量扫描与问题修复技能。基于SonarQube MCP对BEMP新增代码进行质量门禁检查、问题扫描、代码片段分析、问题分类与修复建议。"
whenToUse: "编码/开发/缺陷 修复后调用、BEMP工作流中代码 Review 与修复阶段、用户完成新功能开发后要求代码质量检查、代码 Review 环节需要 SonarQube 扫描结果、提交代码前需要质量门禁验证、用户想要在合并 PR 前检查项目是否通过质量门禁、用户想要在一个或多个 SonarQube 项目中查找严重或阻断性问题、用户想要在推送到 CI 前分析代码片段中的问题、用户想要理解为什么特定的 Sonar 规则标记了他们的代码、用户请求提交前或推送前的质量反馈"
triggers:
  - "sonar/sonarqube/sonarcloud/质量门禁/代码质量"
  - "增量/全量/代码/sonar/sonarquebe 扫描"
  - "quality gate"
  - "sonar issues"
  - "analyze with sonar"
  - "check sonar"
  - "sonar rule"
  - "pre-push analysis"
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

### Token 获取铁律（2026-09-01 修订）

Sonar 服务器 Token（`SONARQUBE_TOKEN`）获取链与脚本实现（`scripts/resolve-sonar-token.ps1` → `Resolve-SonarToken`）保持一致：

1. 环境变量 `SONARQUBE_TOKEN`（首选）；`SONAR_TOKEN` 为兼容项
2. （可选探测）MCP server 进程环境块中的 `SONARQUBE_TOKEN`（W9-02 实战来源）
3. `_shared/env-config.json#environmentDefaults.SONARQUBE_TOKEN` —— 会话无关的永久兜底（结构化 `ConvertFrom-Json` 解析优先，仅解析失败时退化为按 `SONARQUBE_TOKEN` 键名文本搜索）

强约束：
- 本技能任何文件**禁止硬编码 Token 真值**，只能经 `${ENV:SONARQUBE_TOKEN}` 占位符引用或运行时从 `_shared` 读取；不得修改 `_shared/env-config.json` 本身
- PowerShell 动态环境变量名必须用 `[Environment]::GetEnvironmentVariable($name)`（禁 `$env:$Var` 语法）；技能脚本均为 UTF-8 with BOM 编码（PS5.1 中文兼容）
- Token 有效性实测端点：`GET {host}/api/authentication/validate`，`valid:true` 才算通过（401 ≠ 服务不可用，是按解析链换下一来源的信号）

## Skill 职责

1. **服务器检测与启动**：自动检测本地 SonarQube 服务状态，未启动时自动启动
2. **连接验证**：确认 SonarQube MCP 可用，项目可访问
3. **代码定位**：根据功能模块自动定位新增代码文件
4. **质量门禁检查**：验证项目是否通过质量门禁
5. **问题扫描**：按严重级别扫描新增代码的 SonarQube 问题
6. **代码片段分析**：对核心实现文件进行逐文件分析
7. **问题分类与报告**：按安全/可靠性/可维护性分类输出报告
8. **修复建议**：针对每个问题提供修复方案和代码示例
9. **修复验证**：修复后重新扫描确认问题已解决

## 执行步骤

### 第零步：SonarQube 服务器检测与启动（前置条件）

> **必须在所有扫描步骤之前执行**。SonarQube 服务未运行时，MCP 工具无法连接服务器。

```
1. 读取 config/scan_config.json 获取 sonarqube_server 配置
2. 检测 SonarQube 服务端口（默认9000）是否在监听
   - 调用 HTTP GET {host}/api/system/status 验证服务健康
3. 如果服务已运行且健康 → 跳过启动，继续下一步
4. 如果服务未运行 → 执行自动启动流程：
   a. 在 IDE 终端中执行 scripts/start-sonarqube.ps1
   b. 脚本自动设置 JAVA_HOME 和 PATH
   c. 脚本启动 StartSonar.bat 并等待服务就绪
   d. 轮询健康检查接口，最长等待 startup_timeout_seconds（默认120秒）
5. 启动成功 → 继续下一步
6. 启动失败 → 输出排查建议，终止流程
```

**自动启动命令（Agent 执行）**：
```powershell
cd scripts/
.\start-sonarqube.ps1
```

**仅检测状态（不启动）**：
```powershell
.\start-sonarqube.ps1 -StatusOnly
```

**强制重启**：
```powershell
.\start-sonarqube.ps1 -ForceRestart
```

**可配置项**（config/scan_config.json → sonarqube_server）：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| java_home | ${ENV:JAVA_HOME_SONAR} | SonarQube 运行所需的 JDK 路径（真值见 _shared/env-config.json） |
| install_path | ${ENV:SONARQUBE_HOME} | SonarQube 安装目录（真值见 _shared/env-config.json） |
| start_script | bin\windows-x86-64\StartSonar.bat | 启动脚本相对路径 |
| port | 9000 | SonarQube 服务端口 |
| host | http://localhost:9000 | SonarQube 服务地址 |
| startup_timeout_seconds | 120 | 启动超时时间 |
| health_check_interval_seconds | 5 | 健康检查轮询间隔 |

### 第一步：连接验证与项目确认

```
1. MCP 工具粒度优先判定（访问链第一优先级，详见 references/degradation-chain.md L1.5）：
   - 检查当前项目 MCP 服务器列表是否包含 SonarQube MCP（run_mcp → mcp_sonarqube 服务）
   - 鉴权验证通过（/api/authentication/validate 返回 valid:true）即视为 MCP 可用 → 优先用 MCP 工具
   - 查询类 API 403（如 projects/search 权限受限）不代表 MCP 全链不可用：受限查询改走 HTTP API，
     analyze_code_snippet 等分析类工具继续走 MCP（按工具粒度降级，不整链降级）
   - 仅当 MCP 不可用/鉴权失败/所需工具全部受限 → 降级 CLI（见"降级处理"章节）

2. MCP 可用时：
   - 调用 search_my_sonarqube_projects 确认 MCP 连接（若该查询工具 403，改走 HTTP API
     GET {host}/api/projects/search 实测，不影响 MCP 全链判定）
   - 确认目标项目存在（默认：bemp-ext-hnnxbank）
   - 读取 config/scan_config.json 获取项目配置

3. Token 验证（解析链，与 scripts/resolve-sonar-token.ps1 一致）：
   - 按序解析：环境变量 SONARQUBE_TOKEN > MCP 进程环境块 > _shared/env-config.json#environmentDefaults.SONARQUBE_TOKEN
   - 有 Token → GET {host}/api/authentication/validate 实测（期望 {"valid":true}）
   - 401/valid:false → 继续按解析链取下一来源；全部无效 → 输出修复建议，终止流程
```

### 降级处理（MCP 不可用/所需工具全部受限时）

> **重要**：降级前提是 L1.5 工具粒度判定确认 MCP 无可用工具（查询类 403 不触发整链降级），不得跳过智能体，必须执行降级处理。

```
1. 输出警告："SonarQube MCP 不可用/鉴权失败/所需工具全部受限，将使用 sonar-scanner 命令行工具"
2. 读取 config/scan_config.json 获取 sonar_scanner 配置
3. 生成 sonar-project.properties 配置文件（如不存在）
4. 执行 scripts/run-sonar-scanner.ps1 作为降级方案
   （脚本内置：Token 解析链取值 → validate 前置实测 → 扫描 → Token 明文临时文件自动清理）
5. 扫描完成后，验证结果上传到 SonarQube Web 界面
6. 输出引导用户配置 MCP 的建议
```

**降级执行命令（Agent 执行）**：
```powershell
cd scripts/
.\run-sonar-scanner.ps1 -ProjectKey "bemp-ext-hnnxbank-org-management" -Sources "hnnxbank-biz-as/src/main/java"
```

**可配置项**（config/scan_config.json → sonar_scanner）：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| scanner_home | ${ENV:SONAR_SCANNER_HOME} | sonar-scanner 安装目录 |
| scanner_bin | bin\sonar-scanner.bat | 扫描器可执行文件路径 |
| project_properties_template | sonar-project.properties.template | 项目配置模板文件 |
| wait_timeout_seconds | 180 | 扫描等待超时时间 |

### 结果验证（必须执行）

> **重要**：扫描完成后，必须验证结果是否成功上传到 SonarQube Web 界面。

```
1. 检查扫描结果是否上传：
   - 调用 HTTP GET {host}/api/projects/search?projects={project_key}
   - 项目存在 → 扫描成功上传
   - 项目不存在 → 扫描未上传，输出排查建议

2. 获取质量门禁状态：
   - 调用 HTTP GET {host}/api/qualitygates/project_status?projectKey={project_key}
   - 解析门禁状态：OK / ERROR
   - 输出门禁详情

3. 输出标准化扫描报告（见"输出标准"章节）

4. 输出访问地址：
   - SonarQube Dashboard: {host}/dashboard?id={project_key}
```

### 第二步：功能模块代码定位

```
1. 根据用户描述的功能模块，使用 SearchCodebase 定位相关 Java 文件
2. 按层级分类：Controller / Service / DAO / DTO / Util / Aspect
3. 输出文件清单供用户确认扫描范围
```

### 第三步：质量门禁检查

```
1. 调用 get_project_quality_gate_status 检查项目整体门禁状态
2. 解析门禁条件：新代码覆盖率、重复率、新增问题数
3. 输出门禁通过/未通过状态及具体差距
```

### 第四步：问题扫描（按文件级别）

```
1. 调用 search_sonar_issues_in_projects 按严重级别扫描
   - 优先扫描 BLOCKER / HIGH
   - 其次扫描 MEDIUM / LOW / INFO
2. 对每个核心文件调用 analyze_code_snippet 进行增量分析
3. 记录问题到分类表
```

### 第五步：问题分类与报告输出

```
1. 按类别分组：SECURITY / RELIABILITY / MAINTAINABILITY
2. 按严重级别排序：BLOCKER > HIGH > MEDIUM > LOW > INFO
3. 使用 assets/report-template.md 输出标准化报告
4. 标注 BEMP 项目特有的问题模式
```

### 第六步：修复建议（可选）

```
1. 对每个问题调用 show_rule 获取规则详情
2. 结合 BEMP 项目规范给出修复方案
3. 提供修复代码示例
4. 等待用户确认后执行修复
```

### 第七步：修复验证

```
1. 修复后重新调用 analyze_code_snippet 验证
2. 确认问题状态已变更
3. 输出修复前后对比报告
```

## 输出标准

### 质量门禁报告格式

| 指标 | 当前值 | 阈值 | 状态 |
|------|--------|------|------|
| 新代码覆盖率 | X% | ≥80% | ✅/❌ |
| 新代码重复率 | X% | ≤3% | ✅/❌ |
| 新增问题数 | X | 0 | ✅/❌ |

### 问题扫描报告格式

| 严重级别 | 规则 | 文件 | 行号 | 问题描述 | 分类 |
|----------|------|------|------|----------|------|
| BLOCKER | java:S2068 | XxxConfig.java | 45 | 硬编码密码 | SECURITY |

### 修复建议格式

- **问题**：[规则ID] 问题描述
- **严重级别**：BLOCKER/HIGH/MEDIUM/LOW
- **修复方案**：具体修复步骤
- **修复代码**：代码示例
- **验证方法**：如何确认修复有效

## 关键设计原则

1. **服务器先行**：所有扫描操作前必须确保 SonarQube 服务已启动，否则自动启动
2. **先定位后扫描**：先确认扫描范围再执行扫描，避免无效查询
3. **按严重级别优先**：BLOCKER > HIGH > MEDIUM > LOW，优先修复高危问题
4. **BEMP 上下文感知**：结合项目规范（如 AOP 切面、CloudReference 注解等）判断问题是否为误报
5. **增量扫描**：只扫描新增/修改的文件，不重复扫描全量代码
6. **修复闭环**：修复后必须重新验证，确保问题真正解决
7. **不自动变更问题状态**：标记 falsepositive/accept 前必须用户确认
8. **项目规范优先**：BEMP 框架的注解和模式（如 @CloudComponent、@CloudReference）可能触发 SonarQube 误报，需结合上下文判断
9. **配置集中管理**：所有路径和参数集中在 config/scan_config.json，修改配置无需改代码

## 参考文档

- `references/scan-workflow.md` — 完整扫描工作流程与操作手册
- `references/issue-classification.md` — BEMP 项目常见问题分类与判断标准
- `references/bemp-rule-overrides.md` — BEMP 项目规则豁免与误报处理
- `references/mcp-tool-guide.md` — SonarQube MCP 工具选择与参数映射

## 配置文件

- `config/scan_config.json` — 项目配置、SonarQube 服务器配置、模块路径映射、扫描参数

## 自动化脚本

- `scripts/start-sonarqube.ps1` — SonarQube 服务器检测与启动
- `scripts/resolve-sonar-token.ps1` — Token 解析链与三层占位符解析共享模块（供 dot-source：`Resolve-SonarToken` / `Resolve-SqPlaceholder` / `Test-SonarToken` / `Resolve-AndTestSonarToken`）
- `scripts/verify-connection.ps1` — MCP 连接验证（内置 Token 解析链 + validate 实测）
- `scripts/generate-scan-scope.ps1` — 扫描范围自动生成
