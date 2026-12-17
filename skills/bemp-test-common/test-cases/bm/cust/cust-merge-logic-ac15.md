# 客户号合并逻辑优化 AC-01～AC-15 现行全量测试用例

| 属性 | 值 |
|---|---|
| 需求 | 票据系统客户号合并逻辑优化（河南农信） |
| 版本 | v2.3-20261217，独立评审修复稿；001～087 原编号不重排，088～098 保留；修正 TC006/012/028/048/080/089/095 等执行口径 |
| 当前执行银行 | `hnnxbank`（test_config 与 generator 配置经 load_config 解析一致；URL 前缀 `/hnnxbank/`） |
| 环境锚点 | 本地前端 `127.0.0.1:8091`、后端 `127.0.0.1:8010`；实际 host/账号执行前重新解析，配置占位符字面值不得作为运行参数。本轮只盘点/设计，未启动服务、未执行 Maven、未操作数据库或真实合并 |
| 唯一执行集 | `TC-CMRG-001`～`TC-CMRG-098`，共 98 条（001～087 保留，新增 088～098） |
| 优先级 | P0 50 条、P1 47 条、P2 1 条（TC012 自 P1 提升为 P0；以 v2.3 实际条目解析复核为准） |
| 执行属性 | L=本地可执行 76 条；L-S=本地可测但最终结论受签认/字典/数据/外部依赖阻塞 19 条；E=外部环境或上线/核心链路 BLOCKED 3 条。TC006 的 ECIF 回执分层、TC028 的外部报备零报文观测单列阻塞子项；TC079 含真实 MQ 子项、TC075/095 含外部告警子项，均不另计纯 E 条目；023/028/030/058/083/098 另标“上线/AC/端到端验收阻塞” |
| 证据分层 | 执行结果必须分别登记：`R-HTTP-DB`=真实服务 HTTP/UI+DB；`C-STUB`=真实编译类+Mockito/JDK 代理/桩依赖；`S-STATIC`=源码/脚本/档案静态核验；`H-SUREFIRE`=已有 surefire 历史结果；`E-BLOCKED`=外部环境/签认阻塞。低层证据不得冒充高层端到端 PASS，历史轮次 PASS 不得直接结转到新制品 |
| 结论分层 | `local_implementation_result`=本地代码/运行实测 PASS/FAIL；`requirement_acceptance`=需求/生产验收结论。凡 `design_assumption` 或 `signoff_blocked`，本地实测通过也只能记“本地实现符合/偏离当前推定”，不得据此宣称对应 AC 全量验收 PASS |
| 基准 | R 原始需求修订版、T 表结构、S 303 行样例、D 详细设计 v1.3、P PRD 最终版第 11 章 AC-01～15 及第 12/13 章未决项。2026-12-17 只读核实：`票据系统客户号合并逻辑优化-PRD-最终版.md` 当前 **137,311 字节、1,410 行、含 AC-01～AC-15**，mtime=2026-12-16 17:48:26；与 CMF1216 §3.1 记载的 136,919 字节不是同一指纹。当前内容可用于 AC 骨架，但版本差异须由评审确认；工作区非 Git 仓库，无法核查 Git 历史，未做任何恢复或改写 |
| 历史资产 | `ecif-customer-merge.md` 11 条、`custAcct-sign-check.md` 15 条仅作子步骤/历史证据，不加入本轮条数；历史报告不是本轮 PASS |
| 数据方案 | `bemp-test-common/test-data/cust-merge-logic-ac15-data.md`；所有 `{R}`、`{M}` 等均为隔离数据变量，不是可直接执行的客户号 |
| 生产禁令 | 禁止真实客户合并、4002 破坏性修改、生产 MQ/ECIF 发送、恢复 `TK020143`、执行 `9999xx` 清理、裁剪本地 78 表；故障注入仅限隔离环境且可回滚 |

## 0. 执行约定与断言锚点

1. 每条用例的“零变化”默认排除预期新增的审计记录/任务历史；必须按主键比较业务行全列，不能只比较总行数。
2. 数据库三要素统一写为“表.字段=期望值 + SQL 锚点”。SQL 编号见数据方案第 2 章：`Q-CUST/Q-ACCT/Q-SIGN/Q-CFG/Q-REC/Q-SNAP/Q-LOG/Q-FILE/Q-META/Q-AUTH/Q-BIZ`。
3. 代码锚点仅证明当前实现位置；若与 P/R 冲突，执行时记录“需求-实现差异”，不得修改 AC 预期迁就代码。
4. 关键锚点：
   - A1 `HnnxbankEcif4001ServiceImpl.java#L56-L107`：`custNo=保留号`、`mrgdCustNo=被合并号`、`operType=0/1`、`reqFlowNo`。
   - A2 `HnnxCustMergeServiceImpl.java#L239-L391`：幂等→链解析→四项检查→改号；`#L461-L480` 仅成功记录参与幂等；`#L577-L625` 检查顺序及排除自身计数。
   - A3 `HnnxCustMergeServiceImpl.java#L177-L191`：失败/转人工文案；`#L1200-L1212` 快照；`#L1277-L1294` 主键级还原 SQL；`#L1397-L1419` 记录字段。
   - A4 `HnnxbankCustAcctServiceImpl.java#L225-L241、L273-L305、L329-L412、L727-L779`：三入口、最新签约、fail-close、日终 continue 与汇总。
   - A5 `HnnxbankCustCorpServiceImpl.java#L213-L219、L237-L280、L448-L468`：客户合并拦截、双数据源、页面归并拒绝。
   - A6 `HnnxCustMergeRecordDao.xml#L42-L49、L102-L138`：**34 列**（20 源字段 + 14 扩展字段，含 `EXECUTE_BATCH_ID`）、查询条件与 `MERGE_OPER_TIME` 区间；纯日期上界由 Controller 转次日零点开区间。
   - A7 `HnnxBankCustMergeRecordController.java#L42-L147`：只读 `func_queryPage` 与菜单权限反查。
   - A8 `PICE070701MessageConverter.java#L53-L109、L116-L149`：服务码、XML 字段映射、主证件选择与响应组装。
   - A9 `HnnxCustMergeRecordFileJobServiceImpl.java`：GBK/ETX、20 列、整批回滚、质量标记、`SYS_ECIF`。
5. 历史可用但须重新探活的入口：ECIF HTTP `/ce/channel/ecif/operCustMergeByCustNo`；查询 `/hnnxbank/bm/cust/mergeRecord/func_queryPage`、台账 `/hnnxbank/bm/cust/mergeRecord/func_queryTrail`；页面防绕过精确核对产品 Controller `CustCorpController.java#L310-L337` 的 `/custCorp/func_checkMergeCustNoIsBusiness` 与 `/custCorp/func_mergeCustNo`（结合部署 context-path 与 `/hnnxbank` 个性化前缀）；账号批量 `/bm/cust/acct/showCustAcct/func_collCustAcct`。实际 URI 以部署映射为准，路由 404 不得直接判业务缺陷，也不得绕过权限。
6. **登录角色继承**：凡 Playwright/普通 HTTP 用例，除条目明确使用 `{TELLER}`、无权限角色或匿名外，统一使用 G-AUTH 的 `{ADMIN}` 法人管理员（历史本地机构号 233、法人 000010 仅作查重线索）；执行前通过 load_config 解析账号并完成真实登录，禁止以“已登录系统”代替。ECIF 通道使用经批准的模拟 ECIF 请求头，不套用柜员菜单登录；代码审查/JUnit/独立进程用例无需登录，但必须具备源码、部署 jar 或测试夹具。
7. **测试方式规则 ID**：代码审查对应 RULE-01（调用/分支，high）、RULE-03（文案，high）、RULE-04（配置，high）、RULE-05（DAO/SQL，high）；Playwright 对应 RULE-07（回归，high）、RULE-08（页面，high）、RULE-09（UI，high）；数据库查询对应 RULE-05/RULE-06（SQL/表结构，high）；定时/文件运行时对应 RULE-10（high）/RULE-11（medium），接口集成与故障注入采用“运行时测试+DB”组合并以 DB 结果为最终断言。各条“测试方式”均按此映射。
8. **跨模块可执行性预标注**：TC-CMRG-020、024、081、093 为“独立可执行”或“真实编译类+桩依赖”（源码/单元/受控探针）；其余 94 条均为“需专项数据”，090 的单测部分可独立执行但 HTTP/DB 部分仍需 G34。其中 001、004、005、013、028、040、041、045、049、051、056、058、063、070、071、079、080、082、083、087、088、092、094、095、098 同时为“需跨模块操作/模拟器”；004、027、055、058、071、087、092、094、095、098 同时为“需时间条件”（调度、观察窗口、重跑、先后导入、营业日构造或故障恢复）。每条前置中的 G 编号即数据准备组，详见数据方案。
9. **消息三段断言**：涉及 Controller 异常响应的 034、035、040、046、047、077 等，必须分别记录：①外层 `retCode`；②部署版本完整 `retMsg`（含产品错误码/前缀/国际化模板，以实际部署异常处理器和逐字报文为锚点）；③业务文案后缀。禁止把裸业务常量直接等同于完整 `retMsg`，也不得仅凭历史 `000002` 推定所有部署一致。
10. **评审修订锚点 A10（历史问题须按新制品复验）**：早期版本曾存在“按 `REQ_FLOW_NO` 回放但不校验 pair”和“同步拦截提示原号”问题；当前工作区 `HnnxCustMergeServiceImpl` 已增加 `MSG_FLOW_CONFLICT=请求流水已被其他合并对使用` 及流水归属校验，`HnnxbankCustCorpServiceImpl` 已实现最终保留号解析。`RECOVER_SQL` 仍按部署实际 SQL 核对：快照表子查询须同时含 `batch_id` 与 `table_name`。实时操作人依次取 reqDto.reqUserNo、请求头 reqUserNo、`ECIF`，机构取 reqDto/请求头 reqBrchNo，缺失可为 NULL；超长审计值按 A11 截断。不得以历史缺陷现象替代当前代码/运行证据。
11. **修复回归锚点 A11（2026-12-17 盘点）**：①合并锁 `HnnxCustMergeServiceImpl`：有 `reqFlowNo` 用 `hnnxbank:custMerge:flow:`，无流水用 `hnnxbank:custMerge:pair:`，默认等待 3 秒/锁 60 秒，失败返回“客户号合并正在处理中，请稍后重试”；②客户同步锁 `HnnxbankCustCorpServiceImpl`：key 前缀 `hnnxbank:custSync:corp:`，等待 0 秒/60 秒，失败文案“该客户正在处理中，请稍后”；③Q10：营业日+`TT_TASK_HIS` 中 `HNNXTK020104` 成功状态 `'2'` 计数，缺失时文案“客户合并记录缺失，暂无法确认客户号[{custNo}]，请转人工核实”，命中实时/文件合并记录优先；④空 `custNo`：`collCustAcct` 入口及 `queryAndCollCustAcct` 均抛 `INPUT_NULL/客户号输入为空`；⑤审计：`HnnxCustMergeAuditUtil` 按 UTF-8 字节截断，`UPD_TLR_NO` 等维护人列上限 10 字节，记录操作人 20、台账机构 30；⑥查询：`EXECUTE_BATCH_ID` 已入 34 列 Base_Column_List，`func_queryTrail` 返回台账七字段。行号会随提交变化，执行报告须重新锚定文件:行号与部署 jar SHA。

---

## 1. AC-01 入口唯一

### TC-CMRG-001 页面归并入口下线
- AC/优先级/方式/属性：AC-01｜P0｜Playwright+DB｜L，需角色与页面数据；方法规则=RULE-09/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：G-AUTH 法人管理员 `{ADMIN}`、普通柜员 `{TELLER}`；Q-AUTH；经菜单进入 `/#/bm/cust/corp/custCorp`。
- 步骤：分别用两角色打开企业客户维护，查询隔离客户，检查工具条、更多菜单和归并弹窗；记录实际按钮权限响应。
- 量化预期：两角色可见按钮集合中均无“归并”；不存在可提交的归并弹窗；页面无 TypeError/ReferenceError/ChunkLoadError；查询、重置、同步等既有按钮按原权限显示。证据=截图、DOM、`func_queryButtonByAuthId` 响应。
- 风险/清理：只查询，不修改角色；不得为显示按钮临时授权。

### TC-CMRG-002 柜面归并 HTTP 与服务检查接口均拒绝
- AC/优先级/方式/属性：AC-01｜P0｜运行时测试+DB｜L，需隔离假号；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：`{R_NOT_EXIST}`、`{M_NOT_EXIST}` 为执行前确认不存在的专用号；Q-CUST/Q-REC/Q-LOG。
- 步骤：登录后分别 POST 实际部署的 `func_mergeCustNo`、`func_checkMergeCustNoIsBusiness`；再以无会话请求探测。
- 量化预期：分别向精确路径 `/custCorp/func_mergeCustNo`、`/custCorp/func_checkMergeCustNoIsBusiness`（实际 URL 结合 context-path/个性化前缀）提交隔离假号，已登录两请求均被个性化 Service 拒绝，业务文案逐字为“客户号合并仅由客户信息系统发起”；外层 `retCode/retMsg` 按第0章第9条记录部署完整值，不预设裸文案；无会话请求被鉴权拦截；Q-CUST 0 行变化、Q-REC 中两假号 0 新增、Q-SNAP/Q-LOG 0 新增。证据=HTTP 原文、后端告警、前后指纹。锚点=A5、`CustCorpController.java#L310-L337`。
- 风险/清理：只用不存在假号；禁止对真实客户调用。

### TC-CMRG-003 内部 CustCorpService.mergeCustNo 直调防绕过
- AC/优先级/方式/属性：AC-01｜P0｜代码审查+独立进程运行时测试｜L；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：目标分支源码、部署 jar、服务调用脚手架；Q-CUST/Q-LOG。
- 步骤：核对唯一 `HnnxbankCustCorpServiceImpl` 继承关系；在隔离测试进程或受控 RPC 通道以产品 DTO 直调 `mergeCustNo` 与 `checkMergeCustNoIsBusiness`，注意产品 DTO 的 `custNo=被合并号`、`currentMergeCustNo=保留号`。
- 量化预期：两个方法均不调用 `super`，均抛 `BempRuntimeException`，消息逐字为“客户号合并仅由客户信息系统发起”；告警含两号；主档/业务表/台账 0 写入。若 ZK 无提供者导致 RPC 不可达，只能记“静态通过、运行 BLOCKED”，不得伪造直调成功。锚点=A5。
- 风险/清理：禁止向生产注册测试服务；独立进程退出即清理。

### TC-CMRG-004 日终自动客户合并任务停用且不误恢复
- AC/优先级/方式/属性：AC-01｜P0｜数据库查询（RULE-06/high）+运行时测试（RULE-10/high）｜L，需实施工程师配合任务只读核查；service_direct_reject 独立判定。
- 前置数据/SQL（分类按第0章第8条）：Q-FILE 中 `TT_TASK` 按 `TK020143` 及实际 `custCorpMergeTask` 功能号查询；停用脚本已定位为 `deploy/bemp-script/src/main/resources/banks/河南农信/V202301.03.105_202612141100_T202612140002_停用日终自动合并任务.dml.sql`；先枚举 `custCorpMergeTask` 的 Controller/定时调度/内部服务全部可达入口；不得插入该任务。
- 步骤：①只读核查 `SELECT COUNT(1) FROM TT_TASK WHERE TASK_NO='TK020143'` 与 `FUNCTION_ID='TK020143'` 反向查，核对脚本06按 TASK_NO 删除且可重复执行；②核对产品补丁重装后的监控/复查机制；③在隔离环境若存在可安全调用的误触发实例，仅调用该任务一次，不调用“全部任务”；④若无可调用实例，运行项标 BLOCKED，但代码/入口审查必须完成。
- 量化预期：分三项独立结论：A.调度停用：目标环境 `TASK_NO='TK020143'` 查询 **0 行**，`FUNCTION_ID='TK020143'` 也无其他注册行；脚本06第31行按 `TASK_NO` 删除、重复执行不报错，仅证明调度入口关闭；B.任务直调拒绝：若存在可达直调入口，必须拒绝且 Q-BIZ/Q-SNAP/Q-LOG 0 改号，无拒绝实现则按 PRD 10.3/AC-01 记缺口，不得用“脚本已删”替代；C.告警：任务被重新启用或误触发时产生可检索告警。无 RPC/HTTP 提供者导致无法运行直调时，B=BLOCKED，不得记 PASS，也不得以 A 替代 B。
- 风险/清理：禁止在生产恢复 `TK020143`；隔离环境测试后恢复到原停用状态。

### TC-CMRG-005 非 ECIF 来源调用执行器被拒绝
- AC/优先级/方式/属性：AC-01｜P1｜代码审查（RULE-01/high）+运行时测试（RULE-01/high）｜L；可达调用面清单必做，source_authentication 独立判定。
- 前置数据/SQL（分类按第0章第8条）：`HnnxCustMergeService` 为 `@CloudService` 的接口契约；专用隔离客户 G01；Q-REC/Q-BIZ；建立“调用方文件:行号→协议→是否可达→是否鉴权→实测结果”清单。
- 步骤：枚举 Controller、Atom、Job、内部 `@CloudReference`、通用 RPC/HTTP 路由及其他系统调用方；对每个可达非 ECIF 入口分别做拒绝测试与告警核查；无提供者的入口记录 BLOCKED，不得从清单删除。
- 量化预期：A.清单完整：每个候选入口有可达性证据和调用链；B.直调拒绝：所有可达非 ECIF 改号入口均返回明确拒绝、0 改号、Q-SNAP/Q-LOG 0 新增；C.告警：每次拒绝产生含来源/流水/客户号的独立告警证据。代码无来源鉴权或存在未受控 `@CloudService` 直调面时，B=FAIL、AC-01 不满足，不能仅登记“已知管控缺口”后放行；无 RPC 提供者的运行子项=BLOCKED，代码无鉴权仍按 FAIL 记录。
- 风险/清理：不得暴露生产测试端口；只使用隔离环境。

### TC-CMRG-006 报文要素缺失、空白、同号和非法操作类型
- AC/优先级/方式/属性：AC-01、AC-03｜P0｜运行时测试+DB｜L-S，需专项数据；`response_layer=Q1_RECEIPT_CONTRACT`；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：G01 有效 R/M；Q-CUST/Q-REC；逐组使用新 `reqFlowNo`；区分 ECIF HTTP 入口与 `HnnxCustMergeService` 直调。
- 步骤：分别发送缺 custNo、缺 suspectCustNo/mrgdCustNo、两号相同、含非法字符/超长号、`operType` 缺失/空白/非 0/1 的请求；每组后回读，并抓取实际校验入口。
- 量化预期：按协议校验、执行器校验和业务检查分层，不把所有拒收硬写成业务码3：①ECIF HTTP 的缺失/空白客户号、非法 `operType`、非法格式或超长客户号，在 `baseValidate`/Bean Validation 层拒收；完整 `retCode/retMsg` 以部署报文锚定，缺参/非法 operType 历史 `0BE128800001` 仅作线索，格式错误不得套用该码，`retData` 为空。②两号相同必须在幂等回放、链式解析和四项检查之前作为要素异常拒收；执行器直调固定 `chkRsltRetCd=3`、原因“保留客户号与被合并客户号不能相同”，ECIF HTTP 实际外层/业务回执分层及完整码值单独记录，Q1 回执契约签认前不得宣称跨系统最终响应验收 PASS。③合法格式但客户不存在/失效才进入检查项1。所有组均不得改号；除已实现且可审计的业务失败记录外，Q-CUST/Q-BIZ 0 变化、Q-SNAP 0 新增。外层参数拒收是否另写审计按实现事实登记，不得因未写记录判失败；不得留下半批。锚点=A1/A2、`Ecif4001ServiceImpl#baseValidate`、rerun3 `evidence/http/01,14,15,16`；历史 ABC123 证据是“不存在”而非非法格式证据，不能替代特殊字符/超长用例。
- 风险/清理：非法字符串不得拼接进 SQL；使用参数化请求。

### TC-CMRG-007 operType=0 只检查不落合并记录
- AC/优先级/方式/属性：AC-01、AC-02、AC-03｜P1｜运行时测试+DB｜L，需 G01；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：G01 全部检查通过；新流水 `{FLOW_CHECK_ONLY}`；Q-REC/Q-SNAP/Q-LOG。
- 步骤：发送 `operType=0`，随后用相同流水发送 `operType=1`。
- 量化预期：首次 `chkRsltRetCd=0`、`chkRsltRetRsn` 为空；按 `REQ_FLOW_NO={FLOW_CHECK_ONLY}` 查 Q-REC 为 0 行，Q-SNAP/Q-LOG 0 新增，R/M 状态不变；第二次按 TC-CMRG-009 正常执行。
- 风险/清理：第二次才产生真实合并，必须使用一次性 G01。

### TC-CMRG-008 重复通知与失败重试边界
- AC/优先级/方式/属性：AC-02｜P1｜代码审查+运行时测试｜L，需 G02/G03；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：G02 成功 pair；G03 社信不一致 pair；每轮新流水；Q-REC。
- 步骤：成功后用相同 `reqFlowNo` 重发，再用新流水重发；失败后修正为可合并数据并用新流水重发。
- 量化预期：同流水与同成功 pair 均只回放首次成功结果，Q-REC 成功记录不新增，Q-SNAP/Q-LOG/影响范围不重复增长；失败记录不参与成功幂等，修正后新流水可重新检查并生成新记录；失败原记录保持 `PROCESS_RESULT=1` 不变。
- 风险/清理：失败重试需另备可修正的隔离 SOC_CODE，禁止改真实客户资料。

### TC-CMRG-009 同 reqFlowNo 幂等回放
- AC/优先级/方式/属性：AC-02｜P0｜运行时测试+DB｜L，需 G02；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：记录首次成功后的 `MERGE_RECORD_ID、CREATE_TIME、IMPACT_RECORD_CNT`；Q-REC/Q-SNAP/Q-LOG/Q-BIZ。
- 步骤：以完全相同报文和 `reqFlowNo` 连续发送 2 次，其中一次模拟响应丢失后重发。
- 量化预期：两次 `chkRsltRetCd=0`，返回首次保留/被合并号；按 `REQ_FLOW_NO` 仅 1 条 `PROCESS_RESULT=0`；第二次前后业务行 `CUST_NO/CUST_ID`、M 的 `ACTIVE_FLAG=0/MERGE_CUST_NO={R}`、快照数、台账数、`IMPACT_RECORD_CNT` 全部相同。锚点=A2 `findIdempotentRecord`。
- 风险/清理：每轮使用新流水，禁止复用历史成功流水。

### TC-CMRG-010 新 reqFlowNo 同合并对事实幂等
- AC/优先级/方式/属性：AC-02｜P0｜运行时测试+DB（RULE-01/high、RULE-05/high）｜L-S，需 G02；audit_row_count=signoff_blocked。
- 前置数据/SQL（分类按第0章第8条）：TC-CMRG-009 已成功；新流水 `{FLOW_PAIR}`；Q-REC。
- 步骤：更换 `reqFlowNo`，保持原始 R/M 再发一次；再交换流水但仍使用原始 pair。
- 量化预期：硬断言=返回首次结果，业务 `CUST_NO/CUST_ID/ACTIVE_FLAG/MERGE_CUST_NO` 0 变化，Q-SNAP/Q-LOG 不新增，首次记录 `IMPACT_RECORD_CNT/IMPACT_BUSI_TYPES` 不增长、原记录不被更新。审计行独立项：以“同 reqFlowNo/同成功 pair 重发是否允许新增请求审计行”为待签认口径，签认 AC-02“不新建状态”的唯一最终预期；未签认前 `audit_row_count=BLOCKED`，本地新增 0 或 1 均只记实现事实，不判该项 PASS，也不得把两种结果同时写成验收通过。
- 风险/清理：不把反向（M,R）当作同 pair；反向场景见 TC-CMRG-069。

### TC-CMRG-011 实时先于文件：跨通道幂等与 DUP_FLAG 实现口径
- AC/优先级/方式/属性：AC-02、AC-09｜P1｜运行时测试+DB（RULE-05/high、RULE-11/medium）｜L-S，需 G04-RT-FIRST；`cross_channel_dup_scope=signoff_blocked`。
- 前置数据/SQL（分类按第0章第8条）：独立 pair（R_RTF,M_RTF），先完成实时成功并保留 `MERGE_RECORD_ID/REQ_FLOW_NO`；再准备同 pair、两个不同源 ID 的文件行 F1/F2；执行前确认 Q-REC 无这两个源 ID。另准备 G04-FILE-ONLY 供 TC-CMRG-053/087，不得混用。
- 步骤：先实时成功→导入含 F1/F2 的文件→同文件重跑；按源 ID 回读两行 DUP_FLAG，并核对实时记录、业务行、快照和台账。
- 量化预期：硬断言=实时只改号一次；F1/F2 均保留、`SOURCE_CHANNEL='02'`、实时记录 `SOURCE_CHANNEL='01'` 不被覆盖，同 ID 重跑跳过且不改 DUP_FLAG，文件导入不触发第二次改号。DUP_FLAG 分口径记录：本地实现若“查全通道同 pair”，F1/F2 可均为 1；若“仅文件内先后”，则 F1=0、F2=1。执行前将当前实现口径登记为 `local_implementation_result`；PRD 4.2“保留首条、其余 DUP_FLAG=1”是否限文件内须签认，未签认前 `requirement_acceptance=BLOCKED`，不得把 0/1 两种值都判 PASS，也不得预设 F1 必为 0。
- 风险/清理：文件只含隔离 ID/客户号；保留精确源 ID 作证据，清理需审批和备份，禁止按来源02全删。

### TC-CMRG-012 并发同 pair 只允许一个改号批次
- AC/优先级/方式/属性：AC-02、AC-12｜P0｜运行时测试（隔离并发）+DB｜L，需 G05；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：同一 R/M、两个不同流水；Q-REC/Q-SNAP/Q-LOG；确认无历史成功记录。
- 步骤：用并发器同时发送 2 个不同流水请求，收集响应；等待全部事务结束后按 pair 回读，再分别用原流水在首事务提交后重发，并补一组“首事务提交后再发”的顺序对照。
- 量化预期：恰好 1 个请求产生有效改号批次，业务数据与单批次快照一致，M 仅 1 行且指向 R。同时竞争时，未获合并锁者可返回“客户号合并正在处理中，请稍后重试”；不同 flow 锁不互斥而发生数据库状态竞争时，后到者可在未更新任何业务行且整体回滚的前提下返回明确状态变化失败，不得产生第二个有效批次。上述竞争失败不是最终幂等响应：待首事务提交后以原流水重发，必须回放首次成功且不新增影响范围；顺序对照的后发请求必须直接回放首次成功。不得把“处理中”与“提交后仍非幂等成功”混判，也不得把 TC088 的锁占用分支在本条重复判为缺陷；若两个事务均有效改号或出现重复保留行，记 P0 数据一致性缺陷。
- 风险/清理：并发只针对专用号；不得对共享库压测。

---

## 2. AC-03 四项检查、失败零写入与老数据

### TC-CMRG-013 客户不存在检查
- AC/优先级/方式/属性：AC-03｜P0｜运行时测试+DB｜L，需 G06；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：分别准备 R 不存在、M 不存在两组；Q-CUST；另备 ECIF/核心兜底查询的可控模拟器或独立进程代理，并记录本地资料缺失/陈旧而远端存在的夹具。
- 步骤：逐组 `operType=1`，使用新流水；先令本地与远端均无有效资料，再执行“本地缺失/陈旧、远端有效”的兜底组；捕获实际查询顺序、参数与返回。
- 量化预期：本地与远端均不能提供有效 R/M 时，每组 `chkRsltRetCd=3`、原因逐字为“保留号或被合并号不存在或已失效，不能合并”；`PROCESS_RESULT=1`；除该失败记录外，主档/账户/业务行 0 变化，Q-SNAP=0、改号台账=0。Q8 要求“本地优先、实时 ECIF/核心兜底”：存在兜底通道时必须验证本地未命中后的调用及采用远端有效资料继续检查；若目标实现只有本地查询，登记 Q8 需求-实现缺口，不得仅因本地不存在就把“未调用兜底”判为通过。兜底不可用/超时的 fail-close 另以代理验证，不得静默当作不存在。锚点=A2#L577-L584、P §3.3 Q8。
- 风险/清理：不存在号必须先查重，避免误碰真实客户。

### TC-CMRG-014 已失效且无合并去向按失败处理
- AC/优先级/方式/属性：AC-03、AC-11｜P0｜运行时测试+DB｜L，需 G07-F；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：M 为 `ACTIVE_FLAG='0'`、`MERGE_CUST_NO IS NULL` 且无成功记录；R 有效有账户。
- 步骤：发送合并请求并回读链解析结果。
- 量化预期：返回 TC-CMRG-013 同一失败文案，`PROCESS_RESULT=1`，不得返回“转人工”；M 的两个状态字段不变，R 不变，Q-SNAP/Q-LOG 0 新增。锚点=A2#L508-L517、L552-L562。
- 风险/清理：禁止直接更新真实失效客户；使用隔离主档。

### TC-CMRG-015 同一法人检查：SOC_CODE 不一致
- AC/优先级/方式/属性：AC-03｜P0｜运行时测试+DB｜L，需 G08；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：R/M 均有效但 `SOC_CODE` 不同；R 故意无有效账户以验证短路；Q-CUST/Q-ACCT。
- 步骤：发送 `operType=1`；核对原因与是否进入账户查询。
- 量化预期：返回“两个客户号不属于同一法人，不能合并”，`PROCESS_RESULT=1`；不得返回无账户或老数据原因；两 SOC_CODE 不变，业务数据 0 变化，Q-SNAP=0。锚点=A2#L586-L596。
- 风险/清理：只改隔离客户 SOC_CODE，测试后按快照还原。

### TC-CMRG-016 SOC_CODE 任一为空 fail-close
- AC/优先级/方式/属性：AC-03、Q-02｜P0｜运行时测试+DB（RULE-01/high、RULE-05/high）｜L，需 G09-R空/G09-M空；`caliber=CONFIRMED_REVIEW_20261217(SOC_NULL_FAIL_CLOSE)`。
- 前置数据/SQL（分类按第0章第8条）：两组分别仅 R、M 的 SOC_CODE 为 NULL 或空串；另一号非空；Q-CUST。
- 步骤：逐组发起合并，检查日志与记录。
- 量化预期：按本轮已确认的 fail-close 口径：均返回“客户社会信用代码缺失，无法确认同一法人，不能合并”，`PROCESS_RESULT=1`，不得按“空值计数0”通过；数据0改号，FAIL_REASON 与回执一致，日志含缺失方客户号。NULL 与空串小组分别断言；`operType=1` 落失败记录，`operType=0` 按 TC021 不落记录。PRD/详设中遗留“待签认”文字由文档负责人回写，不作为本条接受其他行为的理由。
- 风险/清理：空值修改仅限隔离行并记录旧值。

### TC-CMRG-017 检查项3正常边界：排除 M 自身后计数=1
- AC/优先级/方式/属性：AC-03、Q-02｜P0｜运行时测试+DB（RULE-01/high、RULE-05/high）｜L，需 G01；`caliber=CONFIRMED_REVIEW_20261217(Q02_EXCLUDE_MERGED_SELF)`。
- 前置数据/SQL（分类按第0章第8条）：同 SOC_CODE 仅 R/M 两个有效号；`SELECT COUNT(1) ... CUST_NO<>{M}` 应=1；R 有有效账户。
- 步骤：执行 `operType=0` 与一次独立的 `operType=1`（不同隔离组），核对计数 SQL。
- 量化预期：按本轮已确认口径 `Q02_EXCLUDE_MERGED_SELF`，`countActiveCustNoExcludeMerged` 实查=1，`operType=0` 成功且 0 记录，`operType=1` 可进入改号并成功；满足则本条 PASS。不得再把“原文直译 count=2 即拦截”作为可同时接受的第二预期。PRD 3.3 已写入排除 M 的规则，但同章仍保留“待签认”旧注，须作为文档一致性差异登记并回写，不影响本测试口径的唯一性。
- 风险/清理：每组只能成功合并一次。

### TC-CMRG-018 第三有效号触发老数据转人工
- AC/优先级/方式/属性：AC-03、AC-11、Q-02｜P0｜运行时测试+DB（RULE-01/high、RULE-05/high）｜L，需 G10；`caliber=CONFIRMED_REVIEW_20261217(Q02_THIRD_ACTIVE_COUNT)`；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：同 SOC_CODE 有 R/M/T 三个有效号，排除 M 后=2；R 无有效账户以验证先于检查项4；Q-CUST。
- 步骤：发起合并；查询老数据清单/记录；尝试用相同 pair 新流水自动重试。
- 量化预期：按已确认口径排除 M 自身后计数=2，首次 `chkRsltRetCd=3`、原因逐字“该客户属于历史遗留数据，转人工处理”，`PROCESS_RESULT=2`；不进入账户检查或改号，Q-BIZ 0变化、Q-SNAP=0；新流水仍转人工且不改变原终态记录。清单至少含 R/M、SOC_CODE、有效号列表、原因、发现时间；若无清单载体记实现缺口。`operType=0` 只回转人工结论、不落记录；`operType=1` 才写 PROCESS_RESULT=2。PRD/详设旧“待签认”注记按文档差异处理，不再设置第二套计数预期。
- 风险/清理：第三号必须为隔离号，不得用真实同社信客户凑数。

### TC-CMRG-019 保留号无有效账户
- AC/优先级/方式/属性：AC-03｜P0｜运行时测试+DB｜L，需 G11；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：R/M 同 SOC_CODE、计数=1；R 仅有 `ACTIVE_FLAG='0'` 账户或 0 账户；M 有账户。
- 步骤：发起 `operType=1`，执行 `ExtCustAcctDao.xml#L217-L222` 同口径查询。
- 量化预期：有效账户查询返回 0；返回“合并后保留号名下没有可用账户，暂不能合并”，`PROCESS_RESULT=1`；R/M 与账户 `CUST_NO/CUST_ID/ACTIVE_FLAG` 不变，Q-SNAP=0。
- 风险/清理：不得停用真实账户；仅插入隔离失效账户。

### TC-CMRG-020 四项检查顺序与短路
- AC/优先级/方式/属性：AC-03｜P0｜代码审查+独立单元测试｜L；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：构造同时违反后续多项的夹具：号失效、SOC 不同/空、第三号、无账户；Mockito 验证 DAO 调用。
- 步骤：分别在第 1、2、3、4 项制造失败，验证后续 DAO 是否调用；核对顺序为存在有效→SOC 非空且一致→排除 M 计数→R 有效账户。
- 量化预期：命中第 N 项时，第 N+1 项及改号 DAO 调用次数=0；每次仅产生对应失败结论；检查阶段 `executeUpdate`、快照、台账写入调用=0。锚点=A2#L577-L609。
- 风险/清理：单元测试不连接生产；测试数据在内存/独立 schema。

### TC-CMRG-021 operType=0 检查失败也不落记录
- AC/优先级/方式/属性：AC-02、AC-03｜P1｜运行时测试+DB｜L，需 G08/G10/G11；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：三类失败 pair；Q-REC 按流水查询。
- 步骤：分别发送 `operType=0`，记录回执；随后以新流水 `operType=1` 复核同一失败原因。
- 量化预期：`operType=0` 可返回失败/转人工原因，但按该流水 Q-REC=0、Q-SNAP/Q-LOG=0；`operType=1` 才写对应 `PROCESS_RESULT=1/2` 记录。
- 风险/清理：只读检查可重复执行，不得为通过而修改数据。

### TC-CMRG-022 老数据清单字段、汇总与业务确认状态
- AC/优先级/方式/属性：AC-03、AC-13｜P1｜运行时测试+DB/文件核查｜L，需 G10；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：至少 2 个不同 SOC_CODE 的老数据 pair；Q-REC、清单文件/页面（实际载体待实施确认）。
- 步骤：触发转人工，执行设计的日终汇总或清单查询；业务人员确认后查看状态。
- 量化预期：每个命中 pair 在清单中恰好 1 条待确认记录，字段含被合并号、SOC_CODE、有效客户号完整列表、拦截原因、发现时间；重复通知不重复生成待办；确认操作不触发自动合并，不修改原 `PROCESS_RESULT=2` 终态。若仅有日志而无清单，记 P1 缺失。
- 风险/清理：清单只含测试客户；不得导出真实客户资料到非授权目录。

### TC-CMRG-023 老数据人工脚本闭环档案核查
- AC/优先级/方式/属性：AC-03、AC-13｜P1｜代码审查/档案核查+隔离演练（运行时测试）｜L，需人工流程证据；manual_script_closure=上线/AC验收阻塞；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：业务确认单、隔离备份、专用脚本、执行日志、核对表、留档位置；无生产脚本执行。
- 步骤：按“名单确认→备份→双人复核→隔离执行→前后核对→留档”桌面演练并核查模板。
- 量化预期：六项档案一一对应同一 SOC_CODE/客户清单/批次；备份可读取且含执行前主键级快照；执行后核对每个主键符合预期，失败有停止与恢复记录；台账含执行人/时间/结果。脚本本体未交付时标“人工闭环 BLOCKED”，不得以自动合并替代。
- 风险/清理：禁止在生产试跑未评审脚本；禁止整号反向 UPDATE/DELETE。

---

## 3. AC-04/05/06 改号边界、不重报与全量范围

### TC-CMRG-024 改号 SQL 仅含 NO 字段并排除 NAME
- AC/优先级/方式/属性：AC-04｜P0｜代码审查+单元测试｜L；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：Q-CFG 全量配置；构造含 `CUST_NAME、CERT_NO、ADDRESS、CUST_NO、CUST_ID` 的字段串；A2/A3。
- 步骤：审查 `resolveCustNoFields`、`buildModifyPlan`；对每组配置生成 SQL 文本并做字段白名单断言。
- 量化预期：客户号字段仅为配置中含 `NO` 且不含 `NAME` 的字段；`CUST_NAME` 及任意 `*_NAME` 出现次数=0；证件、地址字段不在 UPDATE SET 中；`CUST_ID` 只允许在账户/签约等确有内部客户 ID 关联且 R/M ID 已核实时作为独立的必要关联更新，不得把它归入 NO 白名单，也不得扩展到无关表；`TM_CUST_CORP` 不进入批量改号计划；WHERE 使用 M/主键集合，不使用“R→M”反向条件。
- 风险/清理：只读源码和 SQL 文本；不执行生成的 SQL。

### TC-CMRG-025 成功合并方向、客户标记与主键级快照
- AC/优先级/方式/属性：AC-04、AC-06、AC-12｜P0｜运行时测试+DB｜L，需 G12；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：R/M、R 有效账户、M 的账户/签约/票据各至少 1 行，其中至少 1 行是旧 `custAcctBusiCheck` 会命中的“未办完票据业务”夹具；记录全部业务主键和全列指纹；Q-BIZ/Q-SNAP。
- 步骤：执行 `operType=1`，按 `{BATCH_ID}` 回读各表、快照与主档，并采集 4001 合并链路是否调用 `custAcctBusiCheck`。
- 量化预期：4001 合并不再因该在途票据夹具被旧校验拦截，能够通过前四项检查并执行；M 名下受管业务行 `CUST_NO` 全部变为 R，账户/签约 `CUST_ID` 变为 R 的 ID；R 原有行不被改写；M 主档仅 `ACTIVE_FLAG:1→0`、`MERGE_CUST_NO:NULL→R`（审计 UPDATE_TIME 除外，须单列）；Q-SNAP 每个受影响主键恰好 1 行，`OLD_CUST_NO={M}`，`BATCH_ID` 相同；业务表总行数不变。若仍出现旧在途业务拦截，记 R4 回归缺陷；该结论不影响 TC080 对六个非合并调用方保持原校验的要求。
- 风险/清理：一次性隔离数据；不得按 R 全号反向更新。

### TC-CMRG-026 名称、证件、地址及票面要素零更新
- AC/优先级/方式/属性：AC-04｜P0｜数据库查询（全列前后比对）｜L，需 G12；方法规则=RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：为 R/M 及业务行写入可辨识的名称、证件类型/号码、地址、票面金额/日期/状态；Q-CUST/Q-ACCT/Q-SIGN/Q-BIZ。
- 步骤：合并后按主键比较全部非客户号字段，重点核对 `CUST_NAME/ACCT_NAME/CUST_ADDR/MAIN_BUSI_ADDR/CORP_LEGAL_NAME/CERT_NO/AGENCY_CERT_*` 与票据金额、出票日、到期日、票据状态。
- 量化预期：除 `CUST_NO`、必要的 `CUST_ID`、主档 `ACTIVE_FLAG/MERGE_CUST_NO` 及框架审计时间外，其余列差异数=0；R 名称不覆盖 M 名称，M 名称不回刷 R；不发生名称/证件/地址二次同步。
- 风险/清理：全列指纹含 CLOB 时使用 DBMS_CRYPTO 或导出比对，禁止只抽查 CUST_NAME。

### TC-CMRG-027 禁止合并后二次资料回刷
- AC/优先级/方式/属性：AC-04｜P1｜代码审查+运行时日志/DB｜L，需 G12；方法规则=RULE-01/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：检查 `bm.cust.is_data_refresh_after_merge` 实际值、`custNoDataRefresh`/`cust_no_upd.properties` 调用链；Q-CUST。
- 步骤：跟踪成功合并后的调用栈和 SQL 日志，等待超过历史回刷任务窗口，再次采集全列指纹。
- 量化预期：不存在名称/证件/地址回刷调用；若复用 `custNoDataRefresh`，执行 SQL 全部仅改客户号字段；在观察窗口内业务行全列指纹稳定，无第二次非预期 UPDATE。参数实际值必须记录，不得仅凭配置名称推断。
- 风险/清理：不得为测试开启未知远程刷数开关。

### TC-CMRG-028 已报备客户/账户只改号且不重报
- AC/优先级/方式/属性：AC-05｜P0｜运行时测试+DB+报文/日志核查｜L-S，需 G13；`external_no_report_observe=BLOCKED`；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：M 名下至少 `CPES_SIGN_STATUS='1'` 与 `'2'` 各 1 条；准备报文代理/日志检索；Q-SIGN。
- 步骤：执行 ECIF 合并；采集合并时段报备、CPES、票交所相关 MQ/HTTP/任务日志；比较签约行全列和行数。
- 量化预期：签约行仅 `CUST_NO/CUST_ID` 按范围变化，`CPES_SIGN_STATUS、CPES_OPER_TELLER_NO、CPES_OPER_BRCH_NO、CREATE_TIME、报备日期` 不变；签约表新增报备记录=0；合并调用链中重报任务调用=0；合并记录/详情可显示“只改客户号，不重新报备”。“发往报备/CPES/票交所的新增报文=0”必须由隔离 MQ/HTTP 接收器、代理或完整出口日志证明，未覆盖全部出口时该子项=BLOCKED，不得仅凭 DB 无新增或应用日志判 PASS；本地 DB 与调用链结论和外部零报文结论分账。证据=DB 差异、报文计数、调用链。
- 风险/清理：禁止连接生产票交所；外部报文核查仅在模拟/隔离环境。

### TC-CMRG-029 本地 78 条配置范围逐表实测
- AC/优先级/方式/属性：AC-06、Q-06/R7｜P0｜DB+运行时测试｜L，需实施工程师准备覆盖数据；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：执行时重新读取 Q-CFG，不把历史 78 当固定值；记录本地基线 78 配置/76 交集/28 漂移仅为 2026-12-15 本地结果；Q-META/Q-BIZ。
- 步骤：对配置内每张表拆解 `TABLE_NAME/KEY_FIELD/MODIFY_FIELD`；在隔离 schema 给可造数表放置 M 行，执行一次成功合并；逐表核对实际 SQL、影响行数与快照。
- 量化预期：所有纳入本地执行范围且有 M 数据的表均按 NO 字段改到 R；无 M 数据的表执行前后计数=0；缺表/缺字段按 TC-CMRG-032 fail-close；输出表级“配置数、实测表数、有数据表数、未覆盖数”。78/76/28 只能作为本地基线，不能写成生产全量验收。
- 风险/清理：禁止为凑覆盖在真实业务表插数；无法造数的表标“SQL 审查+空表实测”，不得声称有数据验证。

### TC-CMRG-030 生产全量改号范围签认核查
- AC/优先级/方式/属性：AC-06、Q-06/R7｜P1｜文档/DB 核查｜L-S，生产范围签认阻塞；R7=上线/AC-06全量验收阻塞；方法规则=RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：R7-1～R7-5、生产 `TM_CUSTCORP_CONTINUE_CONFIG` 导出、51 条 `cust_no_upd.properties` 映射、全库元数据扫描和《改号范围签认单》。
- 步骤：逐项核对现网 86/实际配置、51 条 SQL、ECIF 五类对象、元数据漂移表/字段/数据量级/建议动作及业务签认。
- 量化预期：R7-1～R7-5 全部有书面输出；签认范围每张表/字段有“纳入/排除”结论及责任人；生产扫描出的每张漂移表均有书面批准的纳入/排除结论，未决项=0。本地 78/76/28 不满足本用例；未签认时状态=“本地可测/生产范围签认阻塞”，不得判全量生产 PASS。
- 风险/清理：只读取生产元数据和配置导出，禁止在生产执行扫描 DDL、改号或裁剪配置。

### TC-CMRG-031 漂移检测、清单与告警
- AC/优先级/方式/属性：AC-06、R7-3｜P1｜代码审查+运行时测试+DB｜L，需隔离元数据夹具；方法规则=RULE-01/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：Q-META 反向差集“含 CUST_NO 表−配置范围−审计/主档排除表”；登记本地历史 28 张；准备一张隔离新增漏配表或模拟元数据。
- 步骤：触发设计的漂移扫描/合并前扫描；核对清单字段与告警；确认漏配表不会被自动改号。
- 量化预期：输出表名、字段名、数据量级、建议动作、扫描时间；新增漏配表在清单中恰好出现 1 次并产生可检索告警；扫描异常不得被当作“无漂移”；漂移表不进入本次 UPDATE，也不混入本次 `IMPACT_BUSI_TYPES` 实际改号明细。若仅有静态文档，记“运行时漂移检测未实现”，不能判通过。
- 风险/清理：隔离表用后删除须经评审；禁止删除本地 28 张漂移表或裁剪 78 条配置。

### TC-CMRG-032 配置为空、缺表、缺字段 fail-close
- AC/优先级/方式/属性：AC-06、AC-12｜P0｜运行时/独立进程故障注入+DB｜L，需隔离配置副本或 mock；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：分别模拟配置 0 行、目标表不存在、目标 NO/KEY 字段不存在；禁止删除共享配置或业务表；Q-REC/Q-SNAP。
- 步骤：逐组在独立测试环境触发合并；优先用 DAO mock/临时隔离 schema，若用临时对象须限定名称并可回滚。
- 量化预期：均不得返回成功或标记 M 失效；配置 0 行/不可读时 `PROCESS_RESULT='1'`、原因=“客户号合并改号配置不可用，未执行改号”；缺表/缺字段时 `PROCESS_RESULT='2'`、原因前缀=“改号配置存在本地未建表或缺字段，本次未执行改号，转人工处理：”且 `FAIL_REASON` 含具体表/字段。所有已执行的前置更新整体回滚，Q-SNAP=0，业务数据与主档 0 变化；未执行台账 `RESERVE1='NOT_EXECUTED'`，异常回滚台账 `RESERVE1='ROLLED_BACK'`。
- 风险/清理：禁止对生产配置/表做破坏性修改；故障注入后立即恢复并回读。

### TC-CMRG-033 影响记录数与业务类型口径
- AC/优先级/方式/属性：AC-06、AC-13｜P1｜数据库查询+HTTP（RULE-05/high、RULE-09/high）｜L-S，需 G12；design_assumption=IMPACT_UPDATE_AFFECTED_COUNT，signoff_blocked。
- 前置数据/SQL（分类按第0章第8条）：记录每张表实际 UPDATE 影响行数、NO 字段数和主键快照数；Q-REC/Q-SNAP；测试假设=当前实现“UPDATE 影响次数”口径。
- 步骤：成功合并后按 `REQ_FLOW_NO` 查记录与查询接口；逐表求和并比较 `IMPACT_RECORD_CNT/IMPACT_BUSI_TYPES`。
- 量化预期：`design_assumption=IMPACT_UPDATE_AFFECTED_COUNT`。本地实现结论：`IMPACT_RECORD_CNT`=各 NO 字段及必要 CUST_ID UPDATE 的实际影响次数之和，`IMPACT_BUSI_TYPES` 每表计数与执行 SQL 影响次数一致，例如 `TM_CUST_ACCT` 同 row 的 `CUST_NO+CUST_ID` 计 2，总计数=明细总和；满足则记 `local_implementation_result=PASS（UPDATE次数口径）`。主键级物理行数另以 Q-SNAP 计数。需求验收：该口径未签认前 `requirement_acceptance=BLOCKED`，不得宣称 AC-06/13 的“受影响记录数”全量验收 PASS；若签认为去重物理行数，须走口径变更并修订本条。
- 风险/清理：不得用全表 COUNT 代替本次批次影响数。

---

## 4. AC-07 同步账号拦截

### TC-CMRG-034 collCustAcct 最新状态1且改号拦截
- AC/优先级/方式/属性：AC-07｜P0｜Playwright/HTTP+DB（RULE-09/high、RULE-03/high、RULE-05/high）｜L，需 G14-S1；message_contract 以部署实测锚定。
- 前置数据/SQL（分类按第0章第8条）：账号 `{ACCT}` 有效，存量 `CUST_NO={OLD}`，同步 `custNo={NEW}`；同账号+`LEGAL_NO` 最新签约 `CPES_SIGN_STATUS='1'`；Q-SIGN/Q-ACCT。
- 步骤：经企业账号管理页面点击同步，或使用同 Controller 的受控 HTTP 请求；核对进入 Atom 前后数据。
- 量化预期：分三层断言并保存原始响应：①`retCode`=部署版本业务失败码（历史线索 `000002`，执行前由异常处理器+实测确认）；②完整 `retMsg` 与该部署版本异常模板逐字一致，记录是否含错误码/产品前缀，不预设等于裸文案；③业务文案后缀逐字=`{ACCT}账号已报备，不允许修改客户号`，锚点 A4 `MSG_ACCT_SIGNED_SUFFIX`。`TM_CUST_ACCT.CUST_NO={OLD}`、`CUST_ID` 保持旧 ID；签约/客户主档 0 变化；目标 `{NEW}` 不被新建；未进入 Atom 保存。
- 风险/清理：账号/客户均为隔离数据；不得用真实已报备账号测试。

### TC-CMRG-035 最新状态2报备中同样拦截
- AC/优先级/方式/属性：AC-07｜P0｜Playwright/HTTP+DB（RULE-09/high、RULE-03/high、RULE-05/high）｜L，需 G14-S2；message_contract 同034。
- 前置数据/SQL（分类按第0章第8条）：最新签约状态 2，其余同 TC-CMRG-034。
- 步骤：经 `collCustAcct` 提交改号同步。
- 量化预期：按034同样三层断言：失败 `retCode` 为部署确认值；完整 `retMsg` 与034同模板；业务后缀逐字=`{ACCT}账号已报备，不允许修改客户号`。`CUST_NO/CUST_ID` 和全部业务字段保持请求前值；不得因“报备中”而放行。锚点=A4。
- 风险/清理：隔离数据，按快照恢复。

### TC-CMRG-036 状态1/2但客户号相同放行
- AC/优先级/方式/属性：AC-07｜P0｜运行时测试+DB｜L，需 G14-S4；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：两个账号最新状态分别 1、2，同步号均等于存量 `{OLD}`；准备仅名称等非客户号字段变化的请求。
- 步骤：逐账号同步并回读。
- 量化预期：两次均返回同步成功，`CUST_NO={OLD}`、`CUST_ID=旧ID`；非客户号字段仅按合法同步请求变化；不出现报备拦截文案，不新增签约/报备记录。
- 风险/清理：请求字段以存量行快照构造，避免把其他字段意外置空。

### TC-CMRG-037 未报备状态0及无签约记录放行
- AC/优先级/方式/属性：AC-07｜P0｜运行时测试+DB｜L，需 G14-S3/S3N；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：账号 A 最新状态 0，对应 S3A 且目标客户已存在；账号 B 在同 `CUST_ACCT_NO+LEGAL_NO` 无签约，对应 S3B 且目标客户不存在；两者同步号均不同于存量号，分别记录 `{TARGET_EXIST_ID}` 与新增目标预检结果。
- 步骤：S3A 核对已存在目标的 Atom 改号；S3B 核对目标不存在时产品既有新增客户分支及账号指向，两行分别保存响应和主键证据。
- 量化预期：拆为两个固定数据行：S3A=状态0且目标 `{SYNC_NEW_EXIST}` 已存在，同步成功后 `CUST_NO={SYNC_NEW_EXIST}`、`CUST_ID={TARGET_EXIST_ID}`；S3B=无签约且目标 `{SYNC_NEW_ABSENT}` 不存在，按产品既有 Atom 新增客户分支处理，同步成功后账号指向实际新建目标 ID，Q-CUST 可按该 ID 查到目标主档。两行均不出现报备拦截、签约表不新增记录；不得在同一行里同时预设“目标存在/不存在”。
- 风险/清理：目标号使用专用号；新增客户纳入精确清理清单。

### TC-CMRG-038 新增账号与账号为空边界（空客户号另见096）
- AC/优先级/方式/属性：AC-07、AC-15｜P1｜运行时测试+DB｜L，需 G15；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：两组分别为有效存量账号不存在（新增账号，可配孤立状态1签约）、custAcctNo 为 NULL/空串且 custNo 非空；Q-ACCT。**syncCustNo/custNo 为 NULL、空串、纯空白的 BUG-SYNC-001 回归统一在 TC-CMRG-096 验证，不在本条预设“放行”。**
- 步骤：新增账号走正常同步保存；空账号只使用不会误入真实落库的受控 DTO/独立进程夹具；不得向生产发送空账号。
- 量化预期：新增账号不按“存量改号”做报备拦截，可按产品既有新增流程保存；账号为空时不得因报备状态查询产生 NPE，后续产品必输校验/保存结果按部署真实契约记录，且不得新增 CUST_NO 为空的客户或把既有账号 CUST_NO/CUST_ID 清空。本条不再包含“空客户号跳过校验并继续保存”的旧预期。
- 风险/清理：空账号 DTO 不得发往生产；新增行按主键清理。

### TC-CMRG-039 多条签约按 CREATE_TIME DESC, ID DESC 首条判定
- AC/优先级/方式/属性：AC-07｜P1｜运行时测试+DB｜L，需 G16；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：G16-A 旧1新0；G16-B 旧0新1；另造同一 CREATE_TIME、ID 不同的两条验证 ID 次序；Q-SIGN。
- 步骤：分别同步 A/B/并列时间组；抓取实际查询 SQL 与参数。
- 量化预期：实际 SQL 含 `ORDER BY create_time DESC, id DESC`，首条决定结果；旧1新0放行，旧0新1拦截；同时间取 ID 较大者状态；不得“任意一条为1即拦截”。
- 风险/清理：时间戳使用专用固定值，避免与真实记录混淆。

### TC-CMRG-040 queryAndCollCustAcct 单笔入口拦截
- AC/优先级/方式/属性：AC-07｜P0｜Playwright/HTTP+DB（RULE-09/high、RULE-03/high、RULE-05/high）｜L，需 G14-I；message_contract 同034。
- 前置数据/SQL（分类按第0章第8条）：账号最新状态1、同步号不同；确认核心查询能返回该账号；Q-ACCT/Q-SIGN。
- 步骤：从单笔同步/签约审核实际入口触发 `queryAndCollCustAcct`，检查核心查询后、Atom 前拦截点。
- 量化预期：按034记录失败 `retCode`、部署完整 `retMsg` 和业务后缀 `{ACCT}账号已报备，不允许修改客户号`；账号 `CUST_NO/CUST_ID` 不变，未调用 Atom 保存。若核心环境不可用，只能用独立进程 mock 验证并标 HTTP BLOCKED，不得宣称页面链路通过。
- 风险/清理：禁止调用真实核心；使用核心模拟器/隔离测试数据。

### TC-CMRG-041 collCustAcctByAcctNo 日终逐条隔离并继续
- AC/优先级/方式/属性：AC-07、AC-13｜P1｜受控方法运行时测试+日志｜L，需 G17；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：三条 DTO：A 状态1且改号、B 状态0且合法、C 状态2且改号；Q-ACCT；不得运行整个日终 Job。
- 步骤：在隔离测试进程直接调用实际 `collCustAcctByAcctNo(List)`；核对每条结果、批末日志和告警。
- 量化预期：A/C 各跳过 1 条且 `CUST_NO/CUST_ID` 不变；B 继续处理并按请求更新；循环未因 A 异常中断；日志含账号、操作员、原因，批末文本为“本批账号[3]条，其中报备拦截跳过[2]条”；拦截计数=2，告警场景被调用 1 次。真实日终未触发时标“方法级通过、真实调度未覆盖”。
- 风险/清理：只调用受控方法，禁止“立即运行全部任务”。

### TC-CMRG-042 签约状态查询异常 fail-close
- AC/优先级/方式/属性：AC-07｜P0｜独立进程故障注入+代码审查｜L，需可代理服务；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：满足改号前提；通过动态代理令 `queryCustElecSign` 抛异常；不得停库/锁表；Q-ACCT。
- 步骤：分别调用 `collCustAcct`、`queryAndCollCustAcct` 的校验路径，并观察日终单条 catch。
- 量化预期：页面/单笔均抛“账号报备状态查询失败，暂不允许修改客户号”，Atom 保存=0、账号 0 变化；日终仅跳过当前条、计数+1 并继续后续账号；原始异常写 error 日志，不得按无签约放行。
- 风险/清理：代理仅在独立测试进程；不得向运行中共享服务注入故障。

### TC-CMRG-043 存量账号查询异常 fail-close
- AC/优先级/方式/属性：AC-07｜P0｜独立进程故障注入+DB｜L；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：令 `CustAcctDao.selectByExample` 或实际存量查询抛异常；准备同步号非空 DTO。
- 步骤：调用列表校验和单笔校验；与“查询成功但无记录”的新增分支对照。
- 量化预期：查询异常向上抛出并返回“账号报备状态查询失败，暂不允许修改客户号”，Atom=0；成功查询且 0 行才按新增放行；日志含“查询存量账号失败”及原始 DAO 异常。
- 风险/清理：禁止删表、锁表或停止数据库；故障代理随进程退出销毁。

### TC-CMRG-044 账号拦截失败路径零后续写入
- AC/优先级/方式/属性：AC-07、AC-12｜P0｜DB 全列比对+调用链｜L，需 G18 多账号；方法规则=RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：同一请求列表前几条合法、后面命中状态1/2；记录所有账号、目标客户、签约及自动签约/扣款表主键快照。
- 步骤：调用 `collCustAcct`，使拦截发生在 Atom 前；检查本请求所有账号而非只看命中行。
- 量化预期：抛异常后未进入 Atom，本请求全部账号 `CUST_NO/CUST_ID` 及其他字段保持请求前值；目标客户未新建，签约/扣款/业务表 0 新增、0 更新；不得表述为“已保存数据整体回滚”，因为预期是校验先于保存。
- 风险/清理：若实现改为先保存后校验，必须重新验证事务边界并按实际缺陷处理。

### TC-CMRG-045 ECIF 合并不走账号同步报备拦截
- AC/优先级/方式/属性：AC-07、AC-05｜P1｜运行时测试+调用链/DB｜L，需 G13；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：M 的已报备账号存在且客户号将由 ECIF 合并改为 R；Q-SIGN。
- 步骤：执行 ECIF `operType=1`，检查是否调用 `validateSignStatusBeforeSave/collCustAcct*`。
- 量化预期：合并不因状态1/2报“账号已报备”而失败；账号仅按合并范围改号；不经过三个同步入口，不触发同步 Atom 的名称更新或重报；同步拦截日志在该合并 trace 中出现 0 次。
- 风险/清理：只使用隔离 ECIF 请求。

---

## 5. AC-08 同步客户拦截

### TC-CMRG-046 实时 ACTIVE_FLAG=0+MERGE_CUST_NO 命中
- AC/优先级/方式/属性：AC-08｜P0｜Playwright/HTTP+DB（RULE-09/high、RULE-03/high、RULE-05/high）｜L，需 G19-RT；最终号提示按 PRD4.3。
- 前置数据/SQL（分类按第0章第8条）：客户 `{M_RT}` 为 `ACTIVE_FLAG='0'`、`MERGE_CUST_NO={R_FINAL}`；Q-CUST/Q-REC。
- 步骤：在企业客户维护页对该号执行“同步”，提交核心返回的客户资料；核对反洗钱校验和 super 落库顺序。
- 量化预期：按第0章第9条记录外层 `retCode`、部署完整 `retMsg`、业务文案后缀；PRD4.3 唯一业务后缀=`客户号[{R_FINAL}]已被合并，不允许同步修改`，其中 R_FINAL 必须由 MERGE_CUST_NO/记录递归解析得到，不得再同时写原号 `{M_RT}` 作为可接受提示。命中来源日志=实时合并标记；先于反洗钱和 super，客户主档全列 0 变化，账户/签约 0 写入；日志含本次同步操作员与时间。当前实现若仅拼接请求原号，记 AC-08 提示缺陷。锚点=A5/A10。
- 风险/清理：使用隔离失效客户，不得用真实已注销客户做同步。

### TC-CMRG-047 文件记录 PROCESS_RESULT IS NULL 且 MERGE_STAT=1 命中
- AC/优先级/方式/属性：AC-08、AC-09｜P0｜运行时测试+DB｜L，需 G20-FILE；方法规则=RULE-05/high、RULE-01/high、RULE-11/medium
- 前置数据/SQL（分类按第0章第8条）：仅插入/导入一条 `MERGED_CUST_NO={M_FILE}`、`PROCESS_RESULT IS NULL`、`MERGE_STAT='1'`、`SOURCE_CHANNEL='02'` 的有效文件记录；主档保持 `ACTIVE_FLAG='1'` 且 MERGE_CUST_NO 空，以证明不是实时标记命中。
- 步骤：调用 `collCustCorp` 同步；检查日志来源与数据。
- 量化预期：按第0章第9条记录 `retCode`、完整 `retMsg` 和业务后缀；因该组主档无指针，最终保留号取文件记录 `RESERVE_CUST_NO={R_FILE}`，业务后缀=`客户号[{R_FILE}]已被合并，不允许同步修改`；日志命中来源=合并记录；`TM_CUST_CORP` 不改名称/SOC/地址/状态，后续 super=0；证明不会漏掉 `PROCESS_RESULT IS NULL` 文件记录。
- 风险/清理：记录 ID 必须专用；禁止按 `SOURCE_CHANNEL='02'` 全删历史样例。

### TC-CMRG-048 失败/转人工实时记录不得误拦
- AC/优先级/方式/属性：AC-08｜P1｜DB+运行时测试｜L，需 G21；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：准备三组主档有效且无实时标记的客户，分别仅有 `PROCESS_RESULT='1'、'2'、'0'` 记录；另备 `PROCESS_RESULT IS NULL AND MERGE_STAT<>'1'` 一组。除0成功组外，其余组必须处于 Q10 健康状态（当日 `HNNXTK020104` 存在成功历史）或在独立进程中仅桩掉 Q10 任务查询；两种证据分开记录。
- 步骤：逐组调用同步客户校验；用合法核心模拟数据完成后续流程或 mock super。
- 量化预期：仅 `PROCESS_RESULT='0'` 组被拦截；1/2 组及非有效状态文件组不因该历史记录被误判为已合并；Q10 健康时应继续到其他反洗钱/必填校验而不是“已被合并”。Q10 缺失时返回“客户合并记录缺失…”属于另一预期，不得据此判本用例误拦缺陷。不得将“通过合并记录校验”写成整个同步必然成功。
- 风险/清理：不得修改真实失败记录；测试记录用专用 ID。

### TC-CMRG-049 链式合并提示最终保留号与递归解析
- AC/优先级/方式/属性：AC-08、AC-11｜P1｜运行时测试+DB｜L，需 G22-CHAIN；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：`A(0→B)`、`B(0→C)`、`C(1)`；文件/记录补充一条主档无去向的历史链；Q-CUST/Q-REC。
- 步骤：分别以 A、B 作为同步客户号调用 `collCustCorp`；再构造记录链但主档无指针的场景。
- 量化预期：A/B 均被拦截，按 PRD4.3 两次业务提示均逐字为“`客户号[C]已被合并，不允许同步修改`”，日志另记录原始请求号 A/B、解析链和最终号 C；不再保留“提示原号也可”的第二预期。递归不超过 10 层；任一节点查询异常 fail-close；只返回直接 next 或原请求号均记 AC-08 缺陷。
- 风险/清理：链数据全部隔离，禁止复用样例真实客户号。

### TC-CMRG-050 客户合并记录查询异常 fail-close
- AC/优先级/方式/属性：AC-08｜P1｜独立进程故障注入｜L；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：分别令实时标记 SQL、合并记录 SQL 抛异常；客户号非空。
- 步骤：调用 `validateCustMergedBeforeColl` 或 `collCustCorp`，观察是否进入反洗钱/super。
- 量化预期：异常向上抛出并阻断同步，super=0；实时标记查询故障时日志含“实时合并标记查询”，合并记录查询故障时日志含“合并记录查询”，两者均含原始异常；不得按无记录放行。
- 风险/清理：只用独立代理/测试 schema，不锁生产表。

---

## 6. AC-09 日终文件解析

### TC-CMRG-051 303 行样例规格、解析计数与文件不改号
- AC/优先级/方式/属性：AC-09｜P0｜运行时测试+独立解析+DB｜L，样例已实测；方法规则=RULE-05/high、RULE-01/high、RULE-11/medium
- 前置数据/SQL（分类按第0章第8条）：R2 原始文件 SHA256=`814E302B18CFB1B2AC760B7AF5B55C11A92FF958BDAF984E1FEA55983F9F45E9`，65,005 字节、GBK、303 非空行、每行 20 列；Q-FILE 按 303 个**源 MERGE_RECORD_ID 逐一查重**，不是要求全表无其他历史记录；同时记录其他历史 ID 基线和 Q-BIZ。
- 步骤：复制到隔离扫描目录，以实际任务 `HNNXTK020104` 单次触发；核对 parsed/inserted/skipped/dupMarked 与业务表指纹。
- 量化预期：仅当 303 个源 ID 均不存在时，首次新增 parsed=303、inserted=303、skipped=0；文件内重复对余量 dupMarked=4（若全通道重复口径命中其他历史 pair，另行记录，不与文件内4混算）；源 ID 主键总数=303。其他历史合并记录可存在且前后不变；源客户在本环境无业务行时业务改号=0，文件任务本身不调用合并执行器。任务最终状态、ERROR_CODE/ERROR_MSG 以目标框架 `TT_TASK_HIS` 字典和本次实测锚定（历史成功状态2仅线索，不得硬编码为所有环境唯一值）；原始文件 SHA256 不变。已有源 ID 时 inserted=303-已存在数、skipped=已存在数，不得硬写303。
- 风险/清理：不得直接修改 docs 原始样例；已导入环境使用独立小文件做增量验证，禁止重复删除全量样例。

### TC-CMRG-052 20 个源字段逐列转换矩阵与本地审计字段
- AC/优先级/方式/属性：AC-09、AC-10、Q-01/Q-03｜P0｜数据库查询逐字段比对（RULE-05/high、RULE-06/high）｜L-S，需 TC-CMRG-051；source_semantics=design_assumption。
- 前置数据/SQL（分类按第0章第8条）：独立按 GBK/ETX 解析源文件，按 `MERGE_RECORD_ID` 关联 Q-REC；T 第 11～14 行中文注释错位，下列“修正含义”均为 D/P 推定，Q-01/Q-03 未关闭前不得称为权威字典结论。
- 步骤：对 303 行逐列执行下表；17 个“原值一致”字段计算差异数，3 个转换字段单独统计；再核对本地扩展字段。
- 量化预期：完整转换矩阵如下（源列序以 T/S 为准）：

| 序/字段 | 落库规则 |
|---|---|
| 1 MERGE_RECORD_ID | 原值一致；短 ID 1～6 保留 |
| 2 MERGE_CODE | 原值一致；不按客户号前缀强校验；“合并客户类型”含义为推定 |
| 3 RESERVE_CUST_ID | 原值一致；源空→NULL |
| 4 RESERVE_CUST_NO | 原值一致 |
| 5 MERGED_CUST_ID | 原值一致；源空→NULL |
| 6 MERGED_CUST_NO | 原值一致 |
| 7 MERGE_OPERATOR | 原值一致（含两条“1”） |
| 8 MERGE_OPER_TIME | 原值一致，保留源字符串及微秒 |
| 9 IMPORT_OPERATOR | **转换列**：源非空→原值；源空→`SYS_ECIF`。样例303行均走补值，不与源空做相等断言 |
| 10 IMPORT_OPER_TIME | **转换列**：源非空→原值；源空→解析任务传入的 `importOperTime`，同一文件批次的所有空值行取相同值，格式 `yyyy-MM-dd HH:mm:ss`；不得断言等于源空值 |
| 11 MERGE_STAT | 原值一致（样例均`1`）；“合并状态、1=有效”为 Q-01/Q-03 推定，不按 T 错位注释“导入机构”理解 |
| 12 SUSPECT_FLAG | 原值一致（样例空）；“疑似合并标志”为推定 |
| 13 MERGE_OPERBRC | 原值一致；“合并操作机构”为推定，不按错位注释“合并状态”理解 |
| 14 IMPORT_OPERBRC | 原值一致（样例空）；“导入机构”为推定，不按错位注释“疑似合并标志”理解 |
| 15 MERGE_DESC | 原值一致，短数字说明也保留 |
| 16 UPD_DT | **转换列**：`yyyyMMdd`→`yyyy-MM-dd`；`yyyy-MM-dd`保持；空/空白→NULL，不以当前日期补写。空日期不单独新增质量码，所在行仍按短ID/疑似测试既定规则计算并逐行核对 |
| 17 UPD_TM | 原值一致；空→NULL |
| 18 UPD_BRANCH_NO | 原值一致；空→NULL |
| 19 UPD_TLR_NO | 原值一致；空→NULL |
| 20 INFO_SRC | 原值一致；TLR/CMS/CFS/ESB/空按源保留，不用 SOURCE_CHANNEL 覆盖 |

因此第1～8、11～15、17～20共 **17 列原值差异=0**；第9/10/16列按转换规则差异=0，禁止写“20源字段与源值差异=0”。本地扩展：`SOURCE_CHANNEL='02'`；`PROCESS_RESULT/FAIL_REASON/IMPACT_*/REQ_FLOW_NO/NOTIFY_NO/MERGE_DT/CHAIN_FINAL_CUST_NO` 按文件通道设计为 NULL；`CREATE_TIME` 非空，`DUP_FLAG/DATA_QUALITY_FLAG` 按053/054。权威字典未确认前，本地映射测试可判实现符合推定，`requirement_acceptance=BLOCKED`。
- 风险/清理：字段中文含义未获权威字典前，不按错位旧注释判映射失败。

### TC-CMRG-053 仅文件基线的四组重复合并对保留并标记
- AC/优先级/方式/属性：AC-09、AC-02｜P1｜数据库查询（RULE-05/high）｜L，需 G04-FILE-ONLY 与未被实时/历史同 pair 污染的文件基线。
- 前置数据/SQL（分类按第0章第8条）：样例 299 个唯一 pair、4 组各 2 条；仅文件基线要求导入前 Q-REC 不存在这 4 组 pair 的其他通道记录，否则转入011全通道口径并单独登记；Q-REC 按 pair+CREATE_TIME/源行序排序。
- 步骤：导入后按源 ID 逐组统计 DUP_FLAG；核对数据方案列出的4组 pair；同 ID 重跑后再次回读。
- 量化预期：仅文件基线成立时，总行数不因重复 pair 删除，`DUP_FLAG='0'`=299、`'1'`=4，每组文件内首条=0、第二条=1；不同 ID 均保留，同 ID 重跑不重新计算或覆盖既有标记。若存在实时先于文件，不得套用本预期，应执行011并记录全通道实现/签认双结论。
- 风险/清理：不得按 pair 只保留一条；精确源 ID 留证，清理需审批和备份。

### TC-CMRG-054 日期双格式、短 ID 与疑似测试数据质量标记
- AC/优先级/方式/属性：AC-09｜P1｜DB+独立解析｜L，需样例；方法规则=RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：源 UPD_DT：yyyyMMdd=65、yyyy-MM-dd=229、空=9；短 ID=1～6 共 6；操作人/机构为“1”的疑似测试行 2。
- 步骤：导入后比较归一结果与 `DATA_QUALITY_FLAG`、`UPD_TM/INFO_SRC`。
- 量化预期：65 条 yyyyMMdd 全部转为 yyyy-MM-dd，229 条保持，9 条为空；`DATA_QUALITY_FLAG='1'`=6、`'2'`=2、`'0'`=295；短 ID 优先标1，不被疑似测试2覆盖；UPD_TM 与 INFO_SRC 按源保留，空值不伪造。
- 风险/清理：质量阈值“ID 长度<10”为当前实现锚点，若需求另有规则需评审。

### TC-CMRG-055 同文件重跑与同 ID 跨文件幂等
- AC/优先级/方式/属性：AC-09、AC-02｜P0｜运行时测试+DB｜L；方法规则=RULE-05/high、RULE-01/high、RULE-11/medium
- 前置数据/SQL（分类按第0章第8条）：TC-CMRG-051 后记录全表字段指纹与任务历史数。
- 步骤：原文件重跑；再将同一 ID 放入不同文件名/日期文件重跑。
- 量化预期：parsed=303、inserted=0、skipped=303；总数不变，303 行所有字段前后差异=0，任务状态=2；跨文件同 ID 同样跳过，不更新 CREATE_TIME/DUP_FLAG。
- 风险/清理：重跑前备份任务状态，禁止并发触发同一任务。

### TC-CMRG-056 坏文件整批回滚与失败可重跑
- AC/优先级/方式/属性：AC-09、AC-12｜P0｜运行时测试+DB｜L，需隔离小文件；方法规则=RULE-05/high、RULE-01/high、RULE-11/medium
- 前置数据/SQL（分类按第0章第8条）：构造 2 行文件：首行 20 列且使用全新专用 ID/pair，第二行 19 列；记录 Q-REC 总数和全表指纹。
- 步骤：单次触发文件任务；随后修复第二行并用同 ID 重跑。
- 量化预期：主夹具返回含“第2行列数为[19]，期望[20]”；首行新 ID 落库=0，Q-REC 总数与全表字段指纹不变，无半批；修复后同批可重跑且两行均落库。任务最终状态、ERROR_CODE/ERROR_MSG 以目标框架字典和实测锚定，历史 `3/000002`、成功 `2` 仅线索，不作为跨环境硬编码。
- 正式参数行（同一用例的数据行，不新增用例ID；每行使用全新专用 ID，独立执行并前后比对）：

| 参数行 | 夹具 | 确定预期 |
|---|---|---|
| FILE-BAD-COLS | 首行合法20列、次行19列 | 报第2行实际19/期望20；整批0新增 |
| FILE-BAD-ENCODING | 含非 GBK 字节且可被编码检测识别 | 任务失败；本文件0新增；不得按替换字符静默落库 |
| FILE-EMPTY-ID | 首行 MERGE_RECORD_ID 为空，其余合法 | 校验失败并指出行号/主键字段；整批0新增 |
| FILE-EMPTY-PAIR | RESERVE_CUST_NO 或 MERGED_CUST_NO 为空，拆为两个子文件 | 对应子文件失败并指出空客户号字段；整批0新增 |
| FILE-DB-CONSTRAINT | 使用专用超长/重复主键等可恢复约束冲突夹具 | 捕获 DB 异常、任务失败、整批回滚0新增；不得遗留半批 |

- 风险/清理：坏文件不得放生产扫描目录；新增行按精确 ID 清理，禁止按时间大范围删除。

### TC-CMRG-057 文件通道不驱动业务改号
- AC/优先级/方式/属性：AC-09、AC-01｜P0｜DB 指纹+调用链｜L，需专用存在客户 pair；方法规则=RULE-05/high、RULE-11/medium
- 前置数据/SQL（分类按第0章第8条）：准备一对真实隔离 R/M 及 M 名下业务行，仅让文件出现该 pair；不得同时发送实时通知。
- 步骤：导入文件并观察 `HnnxCustMergeService.merge` 调用、主档与业务表。
- 量化预期：Q-REC 新增文件记录，但 `TM_CUST_CORP` M 仍 `ACTIVE_FLAG='1'`、MERGE_CUST_NO 保持旧值，业务行仍属 M；无新快照/改号台账；该记录可用于 AC-08 拦截。
- 风险/清理：文件 pair 用专用号；**优先保留精确 MERGE_RECORD_ID 和文件副本作为证据**，确需清理时须经审批、先备份并按该 ID+SOURCE_CHANNEL 精确执行，不得按客户号/时间/来源02批量删除。

### TC-CMRG-058 真实 ECIF 文件传输、路径、文件名与调度
- AC/优先级/方式/属性：AC-09、Q-11｜P1｜外部联调/运行时测试｜E，BLOCKED；Q11=上线/AC-09真实调度验收阻塞；方法规则=RULE-01/high、RULE-11/medium、RULE-10/high
- 前置数据/SQL（分类按第0章第8条）：ECIF+运维确认的目录、GBK 文件到达时点、文件名日期含义、节假日/前一营业日规则、TT_TASK 调度与监控。
- 步骤：在联调环境完成“ECIF 落盘→任务按计划扫描→解析→告警→重传”全链路，覆盖节假日和重复文件。
- 量化预期：实际到达后调度在约定窗口内处理；文件日期只按已确认规则用于选择，不把 `MERGE_DT` 当合并时间；缺失文件产生失败/告警而非静默成功；重传幂等。Q11 未关闭时状态=“外部 BLOCKED”，本地手工目录触发不能替代本用例。
- 风险/清理：禁止生产目录放测试文件；联调文件须经行方批准。

---

## 7. AC-10 合并记录查询

### TC-CMRG-059 客户号、结果、SOURCE_CHANNEL、INFO_SRC 组合查询与分页
- AC/优先级/方式/属性：AC-10｜P1｜Playwright+HTTP+DB（RULE-09/high、RULE-05/high）｜L，需每种结果/来源及 INFO_SRC 数据行。
- 前置数据/SQL（分类按第0章第8条）：Q-REC 已知 R/M、`PROCESS_RESULT=0/1/2`、`SOURCE_CHANNEL=01/02`；另准备/选用 `INFO_SRC='TLR'、'CMS'、'CFS'、'ESB'` 各至少1条及空值1条。两类来源是不同字段：`SOURCE_CHANNEL`=01实时/02文件，`INFO_SRC`=ECIF侧渠道；Q-AUTH。
- 步骤：经菜单进入查询页，依次按保留号、被合并号、结果、SOURCE_CHANNEL、INFO_SRC 单条件及“客户号+结果+SOURCE_CHANNEL+INFO_SRC”组合查询；再验证 pageSize/pageNo。每次保存请求参数、HTTP 回显和 DB 同条件 count。
- 量化预期：成功查询外层 `retCode` 为部署确认成功码（历史`000000`仅线索）；HTTP 回显的查询条件与提交值一致，`pageInfo.count`=Q-REC 同条件 count，列表逐行满足全部条件，分页 `pageCount=ceil(count/pageSize)`；客户号精确匹配。结果翻译：0成功/1失败/2转人工；SOURCE_CHANNEL 翻译：01实时/02文件；INFO_SRC 按 TLR/CMS/CFS/ESB 原值或已确认字典展示，不得把它与 SOURCE_CHANNEL 互相替代。INFO_SRC 单条件每个非空枚举各执行1次，组合条件至少覆盖 TLR+02、ESB+01 两类数据；若某枚举无数据，先补专用记录，不得以0行代替条件生效验证。
- 风险/清理：只读；不得用真实客户号截图外发；补数记录按精确 ID 管理。

### TC-CMRG-060 20+14 字段、详情影响范围与台账批次
- AC/优先级/方式/属性：AC-10、AC-13｜P1｜Playwright+HTTP+DB｜L，需成功/失败/文件记录各 1；方法规则=RULE-09/high、RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：A6 Base_Column_List 的 **34 列**；成功记录含 `IMPACT_*、CHAIN_FINAL_CUST_NO、REQ_FLOW_NO、EXECUTE_BATCH_ID`；Q-LOG 按批次关联。
- 步骤：分别打开成功、失败、文件记录详情；核对字段键、页面值、影响范围、链最终号和批次信息；调用 `func_queryTrail?mergeRecordId={ID}` 核对台账列表、空批次、不存在 ID 与跨批次隔离。
- 量化预期：响应包含 34 个数据库字段且值与 Q-REC 一致（DTO 额外查询回显键不计缺失）；详情展示影响记录数、业务类型、失败原因、来源通道；成功记录详情展示 `EXECUTE_BATCH_ID` 及台账明细，失败无执行批次时该区域显示空状态且不展示其他批次数据。`func_queryTrail` 每行仅返回约定七字段 `id、tellerNo、brchNo、ledgerState、failReason、operTm、createTime`，不返回 `EXECUTE_SQL/RECOVER_SQL`；同批次不串数据，空批次/不存在 ID 返回空 `list`，缺省 `mergeRecordId` 的参数错误按部署契约记录。仅 DB 可查不得写成在线详情通过。
- 风险/清理：只读；客户号按需求完整展示，不自行脱敏。

### TC-CMRG-061 MERGE_OPER_TIME 日期边界
- AC/优先级/方式/属性：AC-10、F21｜P1｜HTTP+DB｜L，需边界专用记录；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：同一天插入/选用 `00:00:00`、`23:59:59`、`23:59:59.ffffff` 及次日 `00:00:00` 记录；`MERGE_DT` 均为空以证明不依赖它。
- 步骤：查询 `min=max=yyyy-MM-dd`、仅 max 日期、仅 min 日期及带完整时间的区间。
- 量化预期：同日区间包含当天 `00:00:00`、`23:59:59` 和 `23:59:59.999999` 三条记录并排除次日 `00:00:00`；纯日期 max 不得漏掉微秒记录。当前修复采用“纯日期上界转次日零点、SQL `< 次日零点`”或等价精度方案，执行时必须同时覆盖真实 UI 日期控件、HTTP 纯日期和显式 `max=yyyy-MM-dd 23:59:59`：纯日期含 Q03 微秒行；显式 `23:59:59` 闭区间不含同秒微秒行，二者不得混为同一预期。`MERGE_DT` 不参与过滤；count 与 DB 同口径一致。历史 rerun2/rerun3 证据为修复后 PASS，仍须在本轮部署制品复验。
- 风险/清理：专用记录按 ID 清理；不得改真实历史合并时间。

### TC-CMRG-062 空结果、重置与只读交互
- AC/优先级/方式/属性：AC-10｜P2｜Playwright｜L；方法规则=RULE-09/high
- 前置数据/SQL（分类按第0章第8条）：确认 `{NO_MATCH}` 无记录；经菜单进入。
- 步骤：输入不存在保留号查询；点击重置；打开详情并尝试编辑/删除；探测写路径。
- 量化预期：空态显示“未找到符合条件的合并记录”和“共 0 条”；重置恢复默认无条件列表；详情仅只读和关闭；工具条仅查询/重置，无新增/修改/删除；`func_delete/func_update/func_save/func_import` 均无可用写端点（历史为 `000009`，若返回鉴权拒绝也证明不可写，需区分证据）。
- 风险/清理：写探测只用测试记录 ID，且不得真的发出有效删除请求。

---

## 8. AC-11 链式合并与 AC-12 事务

### TC-CMRG-063 三级链解析到最终保留号
- AC/优先级/方式/属性：AC-11｜P0｜运行时测试+DB｜L，需 G22；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：A(0→B)、B(0→C)、C(1，有账户)；M 有效且有账户/业务行；Q-CUST/Q-SNAP。
- 步骤：以 A 为入参保留号、M 为被合并号执行；核对回执、M 指针和记录。
- 量化预期：回执 `custNo=C`；M 置失效且 `MERGE_CUST_NO=C`；M 的业务行改到 C；A/B 指针保持不变；`CHAIN_FINAL_CUST_NO='C'`、`PROCESS_RESULT='0'`；快照 OLD_CUST_NO=M、批次唯一。
- 风险/清理：链和 M 均一次性使用；禁止复用真实样例链。

### TC-CMRG-064 环 A↔B 转人工
- AC/优先级/方式/属性：AC-11｜P1｜运行时测试+DB｜L，需 G23；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：A(0→B)、B(0→A)、对侧 C 有效；Q-CUST/Q-SNAP/Q-LOG。
- 步骤：以 A 或 B 为入参发起合并；检查告警与记录。
- 量化预期：`chkRsltRetCd=3`、原因“客户号合并链存在循环，转人工处理”；`PROCESS_RESULT='2'`；A/B 指针和 C 状态不变，业务行/快照/改号台账 0 变化；日志含已访问节点。
- 风险/清理：环数据只存在隔离测试客户，测试后按主键清理，不得留在同步拦截数据源中。

### TC-CMRG-065 超深链阈值10转人工
- AC/优先级/方式/属性：AC-11｜P1｜运行时测试+DB｜L，需 G24；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：构造超过 10 个节点的单向链（建议 12 节点）及有效对侧号；记录全部指针。
- 步骤：发起合并并核对停止节点。
- 量化预期：返回“客户号合并链深度超过阈值，转人工处理”，`PROCESS_RESULT='2'`；所有原指针、账户、业务行、快照、台账不变；不得递归栈溢出或系统错误。
- 风险/清理：使用批量造数脚本但仅专用号段；禁止在生产构造长链。

### TC-CMRG-066 被合并号已失效但有去向
- AC/优先级/方式/属性：AC-11、AC-02｜P0｜运行时测试+DB（RULE-01/high、RULE-05/high）｜L-S，需 G25；audit_row_count=signoff_blocked。
- 前置数据/SQL（分类按第0章第8条）：D(0→E)、E 有效；入参保留号 E、被合并号 D；E 有账户。
- 步骤：发送新流水 `operType=1`。
- 量化预期：硬断言=解析后两号均为 E，返回成功且 `custNo=mrgdCustNo=E`，不得报“不存在或已失效”；业务数据 0 改号、快照 0、改号台账 0、既有影响范围不增长。请求审计行独立判定：记录本次 `REQ_FLOW_NO` 对应行数；是否允许新增 `PROCESS_RESULT=0、IMPACT_RECORD_CNT=0` 收敛审计行由 AC-02“不新建状态”签认唯一口径，未签认前 `audit_row_count=BLOCKED`。本地新增0或1均只是实现事实，不得同时判“不新增”和“新增”两种验收预期 PASS。
- 风险/清理：记录行为纳入幂等统计，避免与首次成功 pair 混淆。

### TC-CMRG-067 保留号自身已被合并
- AC/优先级/方式/属性：AC-11｜P1｜运行时测试+DB｜L，需 G26；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：A(0→B)、B 有效；M 有效有账户/业务行；A 作为入参保留号。
- 步骤：执行合并，检查最终 pair 与改号方向。
- 量化预期：解析 A→B，按（B,M）检查并改号；回执保留号 B，M 指向 B；A 指针不变；不得把 A 改名或把 B 的记录改到 A。
- 风险/清理：使用独立 G26，避免与 TC-CMRG-063 共用链。

### TC-CMRG-068 保留号不存在/不可解析与记录补链
- AC/优先级/方式/属性：AC-11、AC-03｜P1｜运行时测试+DB｜L，需 G27；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：三组：R 不存在；R 主档失效且 `MERGE_CUST_NO` 为空、无可用成功记录；R 主档失效无指针但存在本轮专用成功记录指向有效最终号。另准备文件记录不能单独作为成功补链的反例。
- 步骤：逐组合并，核对 `queryReserveCustNoFromRecord` 仅取成功记录的行为。
- 量化预期：不存在组和“失效无指针且无成功记录”组均按检查项1失败且 0 改号，不得把“R 不存在”与“R 失效无指针”合并为一个数据行；成功记录补链组解析到最终有效号后按最终 pair 执行；仅有文件 `PROCESS_RESULT IS NULL` 记录不得被当成“已成功补链”，应按不可解析/检查项1处理。
- 风险/清理：不得把文件历史记录当作本地成功事实。

### TC-CMRG-069 反向通知与已收敛 pair 的审计行为
- AC/优先级/方式/属性：AC-02、AC-11｜P1｜运行时测试+DB（RULE-01/high、RULE-05/high）｜L-S，需 G02 已成功；reverse_audit_scope=signoff_blocked。
- 前置数据/SQL（分类按第0章第8条）：首次成功 R←M 后，以 custNo=M、mrgdCustNo=R 发反向新流水；Q-REC。
- 步骤：发送并观察链式解析；核对是否产生新成功记录、是否改号。
- 量化预期：硬断言=不得把 R 的原有业务记录改到 M、不得恢复 M；最终收敛为（R,R）时返回成功、0 改号、0 快照/台账、首次影响范围不增长且首次记录不被覆盖。审计行独立项：反向新流水是否允许新增请求审计记录，须由 PRD“同 pair 不新建状态”是否适用于反向/收敛请求签认唯一结论；未签认前 `reverse_audit_scope=BLOCKED`，本地新增0或1均只记实现事实，不计为重复影响范围，也不得将两种形态都判验收 PASS。
- 风险/清理：禁止在尚未验证方向映射的环境发送反向请求到含真实数据的库。

### TC-CMRG-070 改号中途故障整体回滚
- AC/优先级/方式/属性：AC-12｜P0｜隔离故障注入运行时+DB｜L，需 G28；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：至少 2 张受管表有 M 行，故障放在后执行表；使用仅 `WHEN OLD.CUST_NO='{M}'` 的 BEFORE UPDATE 触发器或独立 DAO 代理；记录全列指纹。
- 步骤：执行合并，等待异常；核对前面已更新表、主档标记、快照、台账、失败记录。
- 量化预期：返回 `chkRsltRetCd=3` 和“客户号合并改号失败：表[{TABLE}]…”；所有业务表、账户 CUST_ID、M 标记恢复请求前值，无半批；本批次快照 0 残留；无成功记录；失败记录恰 1 条 `PROCESS_RESULT=1`，补记台账标 `ROLLED_BACK/NOT_EXECUTED`，EXECUTE_SQL/RECOVER_SQL 非空；失败审计写入不属于业务半批。
- 风险/清理：禁止锁表/停库；触发器仅隔离测试环境，名称专用，结束后 DISABLE+DROP 并回读。

### TC-CMRG-071 故障解除后重试与主键级还原 SQL
- AC/优先级/方式/属性：AC-12、AC-13｜P1｜运行时测试+SQL 文本审查｜L，需 TC-CMRG-070；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：故障对象已删除；审查同批次 RECOVER_SQL 和 Q-SNAP；不得直接执行整号反向 UPDATE。
- 步骤：用新流水重试同 pair；核对成功批次；在隔离副本按快照主键验证 RECOVER_SQL 的可回放性（如实施工程师提供恢复演练脚本）。
- 量化预期：按**部署版本真实结构**断言。A.当前源码 A10 的单列 ID 表形态必须逐字核对为 `WHERE id IN (SELECT pk_value FROM ECF_M_CUST_MERGE_SNAPSHOT WHERE batch_id='{BATCH_ID}' AND table_name='{TABLE_NAME}')`（大小写/空格以部署 SQL 归一化后比较，语义不得缺 `table_name`）；不是把显式 `ID IN (值列表)` 当成唯一合格形态。B.无 ID/组合键表：当前实现若返回人工核对说明，则断言“未生成精确反向SQL”的提示及快照/备份可定位；若部署实现改为组合键精确条件，则必须含等价唯一键条件和 BATCH_ID/TABLE_NAME，不得按客户号整号反向。C.设计差异：D R-03 写的是显式受影响主键集合，当前为快照表子查询；登记“实现采用子查询，是否满足 R-03”的设计评审结论，不能用两种形态互相替代判通过。D.重试用新流水成功，业务行只改一次；回滚演练仅在隔离副本按 RECOVER_SQL 执行，命中主键集合与 Q-SNAP 一致，R 原有行不受影响。
- 风险/清理：恢复演练只在隔离副本；生产回滚须另行审批，禁止执行通用反向脚本。

### TC-CMRG-072 文件批量与同步批量的原子范围区分
- AC/优先级/方式/属性：AC-12、AC-07、AC-09｜P1｜代码审查+运行时测试｜L；方法规则=RULE-01/high、RULE-11/medium
- 前置数据/SQL（分类按第0章第8条）：同 TC-CMRG-056 文件坏行、TC-CMRG-041 日终账号混合批次、TC-CMRG-070 合并多表故障三组证据。
- 步骤：对照三类事务边界：文件整批、单次 ECIF 合并多表、日终账号逐条容错。
- 量化预期：文件任一行失败→整文件 0 新增；ECIF 合并任一受管表失败→该合并批次所有表/标记/快照回滚；日终账号单条拦截→仅该条跳过、其他合法条继续，不宣称整批原子。三者不得混用“整体回滚”结论。
- 风险/清理：分别留存证据，不能用一类批量结果替代另一类。

---

## 9. AC-13 审计、快照与档案

### TC-CMRG-073 成功、检查失败、转人工审计要素
- AC/优先级/方式/属性：AC-13｜P0｜DB+HTTP 查询+日志｜L，需三类记录；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：模拟 ECIF 请求头显式赋 `reqUserNo={ECIF_OPERATOR}`、`reqBrchNo={ECIF_BRCH}`，并准备另一组两者均缺失的请求；已知流水；Q-REC/Q-LOG。`{ADMIN}/{BRCH}` 仅用于柜面查询，不作为实时合并操作人。
- 步骤：各执行一次成功、法人不一致失败、第三号转人工；按流水和批次查询；再执行请求头缺失组核对兜底。
- 量化预期：显式头组每类请求恰 1 条主审计记录（流水冲突等额外失败请求按实际新失败记录计数，重复请求除外），`MERGE_OPERATOR={ECIF_OPERATOR}`、`MERGE_OPERBRC={ECIF_BRCH}`、`UPD_TLR_NO={ECIF_OPERATOR_TRUNC_10B}`、`MERGE_OPER_TIME=yyyy-MM-dd HH:mm:ss`、`SOURCE_CHANNEL=01`、结果和原因与请求一致；操作人长度≤对应列宽，超过 10 字节时 `UPD_TLR_NO` 按 A11 保留 UTF-8 前缀且日志含完整原值，不得因截断吞掉“不存在/法人不一致”等原始失败原因。成功 `IMPACT_*` 非空，检查失败/转人工 `IMPACT_RECORD_CNT` 为空；原失败记录不被重试覆盖。缺失头组按 A10：操作人兜底=`ECIF`，机构=`{ECIF_BRCH_FALLBACK}`（当前源码为 NULL；执行前以部署代码+实测将该变量锚定为唯一值）；不得回填为 `{ADMIN}`。柜面同步拦截日志的操作员另按 `{ADMIN}`/实际同步柜员断言，日终无上下文时为 `SYSTEM`。
- 风险/清理：操作人不得用历史经办柜员或柜面登录人冒充；模拟头仅在隔离环境使用。

### TC-CMRG-074 CustMergeLog 批次、SQL、还原 SQL、操作柜员与精确时间
- AC/优先级/方式/属性：AC-13｜P0｜DB+代码审查｜L-S，需成功/失败批次；`conditional_signoff=OPER_TM_DATE_SOURCE_IF_WORKDAY_DIFFERS`；方法规则=RULE-01/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：Q-LOG 按 `EXECUTE_BATCH_ID`；产品表实际列为 `ID/TELLER_NO/BRCH_NO/EXECUTE_BATCH_ID/EXECUTE_SQL/RECOVER_SQL/OPER_TM/CREATE_TIME/.../RESERVE1`，以执行时 describe 为准。
- 步骤：核对成功批次每行及失败补记行；检查 `OPER_TM` 与 `CREATE_TIME` 的精度差异；检查 ID 长度和 SQL 截断。
- 量化预期：实时 ECIF 批次同 `EXECUTE_BATCH_ID`，`TELLER_NO={ECIF_OPERATOR}`、`BRCH_NO={ECIF_BRCH}`；请求头缺失时 `TELLER_NO='ECIF'`、`BRCH_NO={ECIF_BRCH_FALLBACK}`，唯一值按073锚定；柜面同步若产生独立操作日志则记 `{ADMIN}`/实际柜员，日终为 `SYSTEM`，三类通道不得混用。`EXECUTE_SQL/RECOVER_SQL` 非空且与表对应，结构按071；`OPER_TM=yyMMdd`，精确时间以 `CREATE_TIME` 为准；执行前先记录 `{WORKDAY}` 与系统日期，二者不同时须按 PRD“工作日期”取得唯一口径锚点：若确认为 BusiDate 营业日，则断言 `OPER_TM={WORKDAY yyMMdd}`，若确认沿用产品系统日期，则以书面/设计澄清后的唯一值断言；未澄清前该日期来源子项=BLOCKED，不得只验格式即判全部通过，也不得直接把任一日期写成唯一预期。保留“营业日≠系统日”的证据。`RESERVE1` 状态为 SUCCESS/ROLLED_BACK/NOT_EXECUTED；无 ORA-01438/ORA-12899，超长文本按字节截断并带可识别标记。
- 风险/清理：台账仅追加审计，不得为“清理”删除真实批次；测试台账按批准条件处理。

### TC-CMRG-075 同步拦截日志、批末汇总与告警可达
- AC/优先级/方式/属性：AC-13｜P1｜运行时日志+告警核查｜L；外部告警通道另需联调；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：账号/客户各 1 次拦截；日终混合批次；日志平台/告警 mock。
- 步骤：检索本次 trace 的账号、客户号、同步号、系统号、状态/命中来源、操作员、时间；触发告警接收端。
- 量化预期：每条拦截日志可定位上述要素；日终汇总数与实际跳过数一致；告警场景分别对应账号同步、客户同步、链异常/漂移；若仅 logger.error 而无实际上报，记“日志告警，监控通道未验证”，不得宣称邮件/短信/监控已送达。
- 风险/清理：告警测试不得向生产群发送测试噪声；使用测试接收端。

### TC-CMRG-076 主键级前后快照与按主键还原原则
- AC/优先级/方式/属性：AC-12、AC-13｜P0｜DB+代码审查｜L，需 G12/G28；方法规则=RULE-01/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：Q-SNAP、Q-BIZ、Q-LOG；无单列主键表须先核实组合唯一键及分隔符。
- 步骤：逐表核对快照主键、OLD_CUST_NO、CREATE_TIME、BATCH_ID；检查每张受影响表的主键识别与组合键口径。
- 量化预期：每个实际受影响主键在快照中恰好 1 条；`PK_VALUE` 能唯一定位业务行，`OLD_CUST_NO` 为 M；快照与改号同事务提交/回滚；无单列主键的表有经评审的组合唯一键规则；禁止仅按客户号整号反向恢复。
- 风险/清理：快照保留至审计/清理批准，不得随业务测试先删。

---

## 10. AC-14 权限与数据展示

### TC-CMRG-077 无权限菜单隐藏且 URI 越权拒绝
- AC/优先级/方式/属性：AC-14｜P0｜Playwright+HTTP+DB｜L，需 G-AUTH；方法规则=RULE-09/high、RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：准备有菜单权限法人管理员、无该菜单普通柜员/机构管理员各 1；Q-AUTH 查询 `TM_AUTHORITY` 实际 ID/PATH 与角色授权；不得复用权限不足却误判缺陷的账号。
- 步骤：分别登录检查菜单；无权限账号直接请求 `/hnnxbank/bm/cust/mergeRecord/func_queryPage`，并尝试菜单 PATH 与详情数据；再移除/模拟 authIds 验证。
- 量化预期：按 PRD“入口不显示或置灰”，无权限账号菜单不显示且无可用查询按钮。三种身份分别记录并核对**部署实际码值**，不得只写“对应码即可”：

| 身份 | 待核对 retCode/retMsg | 验收预期 |
|---|---|---|
| 匿名/失效会话 | 历史线索 `9007`、`invalid auth` | 部署鉴权字典确认的未登录码；无 `rows/count` 业务数据 |
| 已登录但无菜单权限（如 userType=5 且 authIds 不含菜单） | 历史线索 `000005`、i18n `权限不足` | 部署确认的权限不足码；HTTP 响应无查询行，后端日志含用户/菜单 PATH |
| 有菜单权限 | 历史线索 `000000`、成功 | 返回 count/rows 且与 DB 同条件一致 |

执行前从 `CommonErrorNoConst.FAIL_AUTH`、i18n `000005=权限不足`、LoginInterceptor/Controller 异常处理及实测响应建立“常量值→retCode→完整 retMsg”锚点；若实际码值与历史线索不同，以部署契约为准但不得降低“匿名/无权限均拒绝、有权限成功”的预期。权限资源不存在时当前代码会放行并告警，该环境必须先完成菜单 DML，否则本用例以“权限前置未就绪”阻塞，不能判通过。锚点=A7。
- 风险/清理：仅使用测试角色，授权变更前后留快照并恢复；不得修改真实柜员权限。

### TC-CMRG-078 授权查看、客户号完整展示与机构数据边界
- AC/优先级/方式/属性：AC-14｜P1｜Playwright+HTTP+DB（RULE-09/high、RULE-05/high）｜L-S，需跨机构隔离数据；design_assumption=ORG_DATA_SCOPE，signoff_blocked；仅“完整展示/只读”本地可测。
- 前置数据/SQL（分类按第0章第8条）：准备本机构/下级与其他机构的合并记录及客户主档；确认需求是否要求机构过滤，当前 Mapper 仅有查询条件、无机构过滤，须以 PRD/评审结论为准。
- 步骤：有权限柜员查询列表与详情，检查客户号、统一社会信用代码等是否掩码；用其他机构记录 ID/条件做越权读取。
- 量化预期：确定硬断言=客户号按原值完整展示、详情只读。机构范围分两层：`local_implementation_result` 只记录当前 Mapper/接口在本机构、下级、其他机构数据下的实际 count 与可读性，不先判“应隔离/应全行”；`design_assumption=ORG_DATA_SCOPE`，需求/生产验收在书面签认前为 `BLOCKED`。签认要求隔离时唯一预期为其他机构 count=0 且直接条件不可读；签认允许全行审计时唯一预期为授权角色可查。签认后回填唯一最终预期，不得把两种范围同时判为验收 PASS。
- 风险/清理：跨机构测试只用虚拟客户；截图不得外发。

---

## 11. AC-15 非合并回归与适配链路

### TC-CMRG-079 ECIF 4002 三要素修改非合并回归
- AC/优先级/方式/属性：AC-15、Q-18/Q20｜P1｜HTTP/运行时测试+DB（RULE-07/high、RULE-05/high）｜L-S（served HTTP 本地可测，Q18 范围签认阻塞）；真实 MQ 联调 E；design_assumption=Q18_4002_NON_MERGE_SCOPE。
- 前置数据/SQL（分类按第0章第8条）：专用隔离客户，记录名称/证件/地址全列；确认 4002 实际入口，禁止真实客户破坏性修改；Q-CUST。
- 步骤：经可用 served HTTP 入口执行一次合法 4002 名称/证件修改，再执行非法参数负向；检查 4001 合并实现未改变 4002 路由。
- 量化预期：本地实现结论：合法 4002 按既有契约更新其允许修改的三要素，不生成客户合并、不写 `ACTIVE_FLAG=0/MERGE_CUST_NO`、不产生合并快照；非法参数按原契约失败；不得把 4002 与 4001 混同。Q18 未书面确认“4002 非合并通道及本期回归范围”前，`requirement_acceptance=BLOCKED`，即使 served HTTP 本地通过也不得宣称 AC-15 全量验收 PASS。目标分支无 4002 路由时，HTTP 结果只代表 served 通道；真实 XML/MQ 标 BLOCKED。
- 风险/清理：禁止对真实客户执行 4002；测试后按主键快照恢复，不执行整号更新。

### TC-CMRG-080 正常账号/客户同步及客户页面回归
- AC/优先级/方式/属性：AC-15｜P1｜Playwright+DB｜L，需 G41 与正常回归数据包；方法规则=RULE-09/high、RULE-07/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：未合并、未报备且客户号不变的账号；未合并客户；Q10 健康（当日 HNNXTK020104 有成功历史）或独立桩仅替代任务查询；企业客户查询、账户查询、同步、详情、分页；`custAcctBusiCheck` 六个非合并调用方的部署清单与各自隔离业务夹具；Q-CUST/Q-ACCT。
- 步骤：执行正常查询、账号同步、客户同步和页面弹窗关闭；检查个性化路径、控制台和接口调用；逐入口核对 4002、CustCorpAtom、CustAcct、CustCorpSignAudit、CustCorpSign、CustElecSign 等实际仍调用 `custAcctBusiCheck` 的非合并场景，并用一个应被原校验拦截的夹具验证。
- 量化预期：Q10 健康时正常同号/未报备账号同步、未合并客户同步按原流程成功，不出现“已被合并”或 Q10 缺失误拦截；查询/分页/详情结果与 DB 一致；无 TypeError/ReferenceError/ChunkLoadError；既有机构权限与 BEMP 个性化路径无回归。R4 要求仅 4001 合并调用移除/停用该在途票据强校验，其他 6 处非合并调用保持原行为：调用面清单逐项有“仍调用/产品已不存在/已由等价校验替代”的证据，应拦截夹具仍按原契约拦截，不得将“合并不再校验”扩大为所有交易均不校验。目标产品版本调用方数量不同时按实际清单解释并登记差异，不得虚构六处均已实测。
- 风险/清理：只操作隔离数据；不把外部消息服务/打印控件的既有噪音算作本需求错误，需单独留证。

### TC-CMRG-081 PICE070701 XML 转换器字段与响应单元验证
- AC/优先级/方式/属性：AC-15、Q20｜P1｜代码审查+JUnit/独立进程｜L；方法规则=RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：构造完整/缺 mOrgCust/缺 mOrgCertInfo/多证件/缺 body 的 XML；A8；旧 TC-ECIFMRG-009 的产品合并预期不再使用。
- 步骤：调用 `fromMessage/toMessage/getFunctionIdMapping`；核对 `reqFlowNo` 所在 Header、主证件选择、响应节点。
- 量化预期：映射数组为 `ECIF.04020060.01、0402006、PICE070701`，前两 key 均解析到 PICE070701；`custNo→custNo`、`suspectCustNo→mrgdCustNo`、`operType→operType`；多证件优先 `primaryCertFlg='1'`，无标记取首条；`isCust/mAddrInfo` 仅留日志、不更新地址；响应含 `custNo/mrgdCustNo/chkRsltRetCd/chkRsltRetRsn` 且 data 为单对象；缺 body 的 NPE 是现状健壮性观察，不作为业务成功。
- 风险/清理：单元测试不得连接真实 MQ；目标分支若映射不同，以 Q20 书面基线核对并记差异。

### TC-CMRG-082 8187 JSON/HTTP 等价链路验证
- AC/优先级/方式/属性：AC-15、Q20｜P1｜运行时测试+DB｜L，需 Adapter 测试端口；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：Adapter 8187 wsjson 或 served `/ce/channel/ecif/operCustMergeByCustNo`；G01 等专用 pair；Q-REC。
- 步骤：发送 `opCode=PICE070701` 的 JSON 请求至 8187，或发送 HTTP 扁平表单至 ECIF 服务；核对后端调用、回执、`REQ_FLOW_NO` 和 DB。
- 量化预期：请求到达 `HnnxbankEcif4001ServiceImpl` 并完成对应 operType 行为；JSON 头 `reqFlowNo` 可落 `ECF_M_CUST_MERGE_RECORD.REQ_FLOW_NO`；响应 chkRsltRetCd 与 DB 结果一致。报告必须写“等价 JSON/HTTP 链路”，不得声称经过 XML 转换器或真实 ESB MQ。
- 风险/清理：只向本地/隔离 Adapter 发送；禁止生产 ECIF 模拟消息。

### TC-CMRG-083 真实 XML→Adapter→MQ→ECIF 全链路 BLOCKED 核查
- AC/优先级/方式/属性：AC-15、Q20/R5/Q1 回执｜P1｜外部联调（运行时测试+DB）｜E，BLOCKED；Q20/R5/Q1=上线/AC-01/02/15真实链路验收阻塞；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：Q20-1～Q20-5 目标分支/commit、真实路由、ESB MQ 连通性、ECIF 测试端、报文头 `ebbsHdrReq/reqFlowNo` 和回执协议确认。
- 步骤：在联调环境发送经 ECIF 批准的 0402006 XML；核对 MQ 接收、`ECIF.04020060.01` 路由、转换器、内部服务、DB、返回 XML 与 ECIF 回执；再重发同一报文。
- 量化预期：全链路同一 reqFlowNo 可追踪，XML 字段与 DB 一致，响应四字段返回 ECIF，重复报文只改号一次；Q20/R5/Q1 的未决项有书面关闭证据。生产 MQ 不可达或分支未签认时标“外部 BLOCKED”，不得以 TC-CMRG-081/082 替代或判全链路通过。
- 风险/清理：仅联调测试 ECIF 和隔离客户；禁止向生产 MQ 发测试报文。

### TC-CMRG-084 MERGE_STAT 与 T 注释错位字典确认
- AC/优先级/方式/属性：AC-08、AC-09、Q-01/Q-03｜P1｜DB+文档核查｜L-S，权威字典阻塞；方法规则=RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：T 第 11～14 行原文；P5.1 修正表；ECIF 权威数据字典；`SELECT MERGE_STAT,COUNT(1) FROM ECF_M_CUST_MERGE_RECORD GROUP BY MERGE_STAT`（只读）。
- 步骤：核对 MERGE_STAT、SUSPECT_FLAG、MERGE_OPERBRC、IMPORT_OPERBRC 的名称/含义/码值；在字典到位前以样例全为 `'1'` 和 D 推定映射做隔离行为测试。
- 量化预期：形成“字段、原注释、修正含义、权威字典值、确认人/日期”表；字典确认 `'1'=有效` 后 AC-08 文件拦截结论方可关闭。若字典给出其他有效值，必须按新口径修订 TC-CMRG-047/048 及解析校验；未确认前状态=“测试假设 MERGE_STAT=1，字典确认阻塞”，不得宣称权威字典已确认。
- 风险/清理：不得根据错位注释把 MERGE_STAT 当机构号，也不得据此更新真实数据。

### TC-CMRG-085 reqFlowNo 缺失或不可用时仍按成功 pair 事实幂等
- AC/优先级/方式/属性：AC-02、R5｜P1｜运行时测试+DB（RULE-01/high、RULE-05/high）｜L-S，需 G29；audit_row_count 同010待签认。
- 前置数据/SQL（分类按第0章第8条）：G29 独立可成功 R/M，首次分别用“无 reqFlowNo”和“reqFlowNo 空白”两个隔离组完成；记录首次记录 ID、影响范围、快照/台账。第二次仍不传可用流水，保持原始 R/M。
- 步骤：首次成功后，以相同 R/M、缺失/空白 reqFlowNo 各重发一次；再用新非空流水重发作对照。
- 量化预期：两次无可用流水请求均命中（R,M）成功事实，返回首次保留/被合并号；业务字段、M 状态、Q-SNAP/Q-LOG、首次 IMPACT_* 均不变化，不产生第二次改号。请求审计行是否新增按010同一 `audit_row_count` 签认口径单独记录，未签认则该项 BLOCKED；不得因 reqFlowNo 缺失而绕过事实幂等。
- 风险/清理：两组客户 pair 相互独立；禁止用历史真实成功记录做重放。

### TC-CMRG-086 同一 reqFlowNo 被不同合并对复用不得回放首次客户号
- AC/优先级/方式/属性：AC-02、R5｜P0｜运行时测试+DB（RULE-01/high、RULE-05/high）｜L-S，需 G30；reqflow_pair_binding=design_assumption，冲突策略待签认。
- 前置数据/SQL（分类按第0章第8条）：G30-A 首次成功（R_A,M_A）并绑定 `{FLOW_REUSE}`；G30-B 为独立有效（R_B,M_B），有可用账户且满足四项检查；Q-REC 确认 R_B/M_B 无历史成功 pair。
- 步骤：首次 A 成功后，使用完全相同 `{FLOW_REUSE}` 发送 B pair；检查响应客户号、回执原因、B 的主档/业务行、Q-REC 流水与 pair 绑定。再以第三个不存在 pair 复用流水做负向对照。
- 量化预期：硬断言=响应及回执不得把 A 的客户号当作 B 的处理结果，不得返回“B 已成功合并”的错误回放，B 不得被改到 R_A/M_A。**测试假设（流水必须绑定首次合并对，冲突 fail-close）**：B 请求 `chkRsltRetCd=3`，失败原因明确“请求流水已被其他合并对使用”（完整文案以代码常量锚定，未实现时记缺陷），B 业务数据/主档/快照/台账 0 新增，不生成 B 成功记录。若签认选择“允许同流水作为新请求处理”，须先书面修订唯一预期为按 B pair 独立执行，再复测；未签认前冲突策略 `requirement_acceptance=BLOCKED`，但“错误回放 A 客户号”在任何口径下均为 FAIL。
- 风险/清理：流水复用只在隔离库构造；不得修改真实请求流水。

### TC-CMRG-087 文件有效记录先入库后实时同 pair 的执行口径
- AC/优先级/方式/属性：AC-02、AC-08、AC-09｜P1｜运行时测试+DB（RULE-01/high、RULE-05/high、RULE-11/medium）｜L-S，需 G31-FILE-FIRST；file_first_realtime_policy=signoff_blocked，需时间顺序。
- 前置数据/SQL（分类按第0章第8条）：G31 主档 R/M 均 ACTIVE_FLAG=1、无 MERGE_CUST_NO，R 有有效账户，M 有业务行；先导入一条专用文件记录：`RESERVE_CUST_NO=R`、`MERGED_CUST_NO=M`、`PROCESS_RESULT IS NULL`、`MERGE_STAT='1'`、`SOURCE_CHANNEL='02'`；再准备新实时流水 `{FLOW_FILE_FIRST}`。
- 步骤：确认文件记录已入库且主档/业务行尚未改变；发送实时 R←M；分别记录本地执行结果、回执、实时/文件记录、快照和台账。
- 量化预期：文件 NULL 结果本身不构成“本地已成功改号”的事实幂等记录。**按当前 D/A2 的本地实现推定**：实时请求仍执行四项检查与改号，成功后新增 `SOURCE_CHANNEL='01'、PROCESS_RESULT='0'` 记录，M 指向 R、业务行改号、Q-SNAP/Q-LOG 产生对应批次；原文件记录保持 `PROCESS_RESULT IS NULL` 且不被更新。若实际直接回放成功或拒绝执行，则 `local_implementation_result=FAIL（偏离当前设计推定）`。需求若决定“文件已有效即视为合并完成并回放/不再改号”，必须先签认并修订本条；未签认前 `requirement_acceptance=BLOCKED`，两种策略不得同时判验收 PASS。
- 风险/清理：文件 ID、实时流水和客户号均专用；保留两类记录作为先后顺序证据，清理需审批备份。

---

## 11A. 2026-12-17 资产盘点后补齐的回归项（088～098）

> 本组不重排 001～087。历史证据只用于定位与复用，执行时必须登记被测 jar SHA、进程启动时间和本轮结果；`C-STUB/H-SUREFIRE` 不得写成真实服务端到端 PASS。

### TC-CMRG-088 合并执行中同流水/同客户对锁占用与锁服务异常
- AC/优先级/方式/属性：AC-02、AC-12｜P0｜运行时并发+Redis+DB，受控锁预置/独立进程故障代理｜L，需 G32；需跨模块、并发与时间条件；方法规则=RULE-01/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：G32-A 同一 R/M、同一 `{FLOW_LOCK}`；G32-B 同一 R/M、两个不同流水；Q-REC/Q-SNAP/Q-LOG；Redis 测试实例可精确设置/删除 `bemp#lock#hnnxbank:custMerge:flow:{FLOW_LOCK}` 与 pair key；另备锁服务异常代理。禁止扫描或删除其他锁 key。
- 步骤：①预置 flow 锁后发起请求；②释放锁后验证正常请求可获取并在 finally 释放；③对无流水 pair 预置锁并请求；④令 `LockUtils.getLock/addLockInTime` 抛异常；⑤在可控制执行时长的隔离夹具下并发发送同流水请求，覆盖“处理中”而非仅等待后幂等命中的分支。
- 量化预期：锁占用/异常时返回业务码3，原因逐字为“客户号合并正在处理中，请稍后重试”，不进入幂等回放、四项检查或改号，Q-CUST/Q-BIZ/Q-SNAP/Q-LOG 0 变化，不生成成功记录；锁释放后同 pair 可正常处理且结束后无本请求残留 key；有流水使用 flow key、无流水使用 `R:M` pair key；并发处理中至多 1 个执行改号，另 1 个要么明确“处理中”、要么在首事务提交后按既有幂等返回首次结果，最终只允许 1 个成功影响批次。不得把“后到者失败并回滚”与“处理中提示”混为同一分支。锚点=A11、`HnnxCustMergeFlowTest#lockFailureFailsClosedWithoutReplayOrWrite`；历史 rerun3 F3B/F3E 仅证明不双改号，未强制命中锁等待分支。
- 验证方式：HTTP 响应+Redis EXISTS/TTL+Q-REC/Q-SNAP/Q-LOG 前后比对+日志；锁服务异常可用独立进程，不得停共享 Redis。
- 本机可执行：可，但需隔离 Redis 与专用 pair；真实多实例互斥另需联调。对应 P AC-02/AC-12、D §3.3/§3.8、PRD 3.5 并发异常；残余项=多实例与锁超时。

### TC-CMRG-089 同一 CUST_NO 多行主档 fail-close
- AC/优先级/方式/属性：AC-03、AC-12｜P0｜真实 HTTP/DB+单元测试｜L，需 G33；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：仅在隔离库为 R 或 M 之一个复制同 `CUST_NO` 的第二主档行，使用新 ID 与可辨识 SOC/法人；另一号唯一；Q-CUST/Q-REC/Q-SNAP/Q-LOG 全量基线；不得使用真实重复客户。
- 步骤：发送 `operType=1` 新流水；再以 `operType=0` 复查；按本轮第二行的精确新 ID 删除该额外插入行并回读唯一性后，用新流水重试。不得仅以 `ACTIVE_FLAG=0` 冒充唯一性恢复；若确需停用而非删除，必须先由实际查询 SQL 证明状态过滤会排除该行，否则重新准备独立 pair。
- 量化预期：两类操作均不得任取首行继续；`chkRsltRetCd=3`，原因逐字为“客户资料存在多条记录，无法确定唯一客户，不能合并”；Q-CUST 两行及对侧主档 0 变化、Q-SNAP/Q-LOG 0 新增；ERROR 日志含命中行数与客户号。`operType=1` 时恰 1 条本轮新流水失败记录，`PROCESS_RESULT=1`、`EXECUTE_BATCH_ID` 为空；`operType=0` 按 TC021 不落合并记录，仅保留响应和日志，不得套用“两类均 PROCESS_RESULT=1”。恢复唯一后以新流水执行 `operType=1` 可按四项检查正常处理，原失败记录不变。锚点=`MSG_CUSTOMER_DUPLICATE`、`HnnxCustMergeFlowTest#duplicateCorpRowsFailClosedAsBusinessResult`；历史 rerun3 F3F 有真实 HTTP/DB PASS 证据。
- 验证方式：R-HTTP-DB 为主，H-SUREFIRE 为辅。
- 本机可执行：可，需 SQL 造数与精确恢复。对应 P AC-03、D §3.2 检查项1、PRD 3.3“两个客户号存在且唯一可确定”的实现补强。

### TC-CMRG-090 超长操作人/机构审计写入与原始失败原因保留
- AC/优先级/方式/属性：AC-13、AC-03｜P1｜真实编译类单测+HTTP/DB 定向回归｜L，需 G34 与超长请求头；方法规则=RULE-01/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：G34-A 不存在客户 pair；G34-B SOC 不一致 pair；准备 12、20 字符及中文/多字节 `{LONG_OPERATOR}`，机构长度覆盖 20/30 字节；Q-REC/Q-LOG；先 describe 核对 `MERGE_OPERATOR/MERGE_OPERBRC/UPD_TLR_NO/UPD_BRANCH_NO/TELLER_NO/BRCH_NO` 的 BYTE/CHAR 语义。
- 步骤：分别以超长操作人发起不存在、SOC 不一致请求；再执行成功组；检查原失败原因、审计列、日志和 ORA 错误；运行 `HnnxCustMergeAuditUtilTest` 并留存新 surefire 结果。
- 量化预期：不得发生 ORA-12899/ORA-01438，不得因审计更新异常吞掉“保留号或被合并号不存在或已失效，不能合并”或“两个客户号不属于同一法人，不能合并”；`MERGE_OPERATOR` 等 20 字节列、`UPD_TLR_NO/UPD_BRANCH_NO` 10 字节列、台账 `TELLER_NO` 20/`BRCH_NO` 30 字节按 A11 截断且不切断 UTF-8 码点；截断时 WARN 含字段名、完整原值与上限；`FAIL_REASON` 保持业务原因。`truncateByBytes` 的省略号行为与 `prefixByBytes` 不同，按实际调用分别断言，不要求所有列都带省略号。历史 rerun2 F02 7/7 与 surefire 3/0/0 仅作旧证据。
- 验证方式：H-SUREFIRE 验证字节边界，R-HTTP-DB 验证失败原因与实际列宽；两者缺一不得宣称端到端通过。
- 本机可执行：可（需隔离 ECIF 请求头）。对应 P AC-13、D §3.7/§6.4、缺陷 RR2-DEF-02。

### TC-CMRG-091 合并记录到执行台账的关联、七字段与跨批次隔离
- AC/优先级/方式/属性：AC-10、AC-13｜P1｜真实 UI/HTTP+DB｜L，需 G35；方法规则=RULE-09/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：G35 至少含成功有台账、成功零业务行（有批次无台账）、检查失败（批次 NULL）、回滚批次（多条 ROLLED_BACK）、文件记录各 1；Q-REC.EXECUTE_BATCH_ID 与 Q-LOG 按批次对齐；G-AUTH。
- 步骤：列表打开详情，核对执行批次与台账区域；逐组调用 `func_queryTrail`；用 A 批次 recordId 查询后再用 B 批次 recordId 查询；传空串、空白、缺省及不存在 ID；尝试从台账响应取 SQL 字段。
- 量化预期：成功详情显示与 Q-REC 一致的 `EXECUTE_BATCH_ID`；台账仅返回该批次记录，字段恰为 `id/tellerNo/brchNo/ledgerState/failReason/operTm/createTime`，`ledgerState` 与 `RESERVE1` 对应；不返回 `EXECUTE_SQL/RECOVER_SQL`；零业务行批次返回空列表且不串入其他批次，检查失败/文件记录无批次时不发起或展示空台账；空串/空白按现契约返回空列表，缺省参数返回明确参数错误；查询前后记录/台账/主档计数与关键字段不变。历史 rerun3 A2/A3 有真实 HTTP/UI/DB PASS 证据。
- 验证方式：Playwright+HTTP+DB；不能只查 DB 代替在线详情。
- 本机可执行：可。对应 P AC-10/AC-13、D §6.1/§6.4/§7.2/§8。

### TC-CMRG-092 文件缺失、错名、空目录、自动调度与失败告警
- AC/优先级/方式/属性：AC-09、AC-13｜P1｜真实任务 HTTP 触发+DB/日志，自动调度单独核验｜L-S（本地目录可测，Q11 生产传输/调度阻塞）；需时间条件与隔离目录；方法规则=RULE-10/high、RULE-11/medium、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：G36 专用 incoming/backup/bad 目录；从部署配置解析 `hnnxbank.custMergeRecord.fileDir`、文件名模板、营业日；记录 `TT_TASK_HIS` 基线、Q-REC 总数；准备错误名称文件、缺失日期、空目录及合法小文件各一套；禁止向生产目录投递。
- 步骤：①空目录触发 `HNNXTK020104`；②放入 `WRONG_NAME_*.txt` 或非期望日期文件触发；③放入合法文件验证处理后归档；④核对一次真实定时自动触发的 `TRIGGER_TYPE/OPER_TELLER_NO/BEGIN_GMT/END_GMT`；⑤模拟文件任务失败，检查统一告警；⑥恢复目录与任务历史到测试前状态（若临时改状态，按精确 ID 全字段恢复）。
- 量化预期：文件缺失/错名不得作为“成功解析0行”，任务历史为失败并含“客户合并记录文件不存在：…”及实际查找路径/文件名，Q-REC 0 新增、无半批；合法文件按 Q11 未签认前的当前命名约定处理，归档位置与重名策略有证据；自动触发与手工 `efire` 分开登记，不能用手工触发证明生产调度；告警含任务号、营业日、文件名和原因，外部 webhook 未配置时只能证明 ERROR/告警工具日志。Q11 的到达时点、节假日、前一营业日、增量/全量和真实传输未签认前 `requirement_acceptance=BLOCKED`。历史 rerun3 §10.4 有本地错名/自动触发证据。
- 验证方式：任务历史+Q-REC+文件 SHA/目录清单+日志；生产 ECIF 落盘/E=BLOCKED。
- 本机可执行：本地可，真实传输/调度验收不可由本地替代。对应 P AC-09、D §5、Q11。

### TC-CMRG-093 日终账号 collCustAcctByAcctNo 组件级容错与告警（不替代 TK020145）
- AC/优先级/方式/属性：AC-07、AC-13｜P1｜真实编译类+Mockito/JDK 代理/桩依赖（C-STUB）｜L；方法规则=RULE-01/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：复用 `aotutests-playwright/reports/hnnxbank/2026-12/custmerge-rerun3-20261216/scripts/BatchSyncHarness.java` 与 `aotutests-playwright/scripts/T08879BatchProbe.java` 的隔离夹具；准备状态1改号、状态2改号、状态0/同号合法、签约查询异常及空列表；记录部署类 SHA/编译产物版本。桩只替代 BranchService/CustAcctAtom/CustElecSignService 等外部依赖，不替换被测 `HnnxbankCustAcctServiceImpl#collCustAcctByAcctNo`。
- 步骤：①运行 Mockito 两/三条混合批次，验证第一条拦截后第二条仍更新；②运行 JDK 代理+本地 webhook 探针，捕获批末告警；③空列表与查询异常分别执行；④核对唯一产品调用方 `CustCorpMergeJobServiceImpl#L134`，不得把探针称为 Job 端到端。
- 量化预期：命中状态1/2且客户号变化的单条被跳过，不执行该条账户/签约/扣款更新；合法条继续且仅更新一次；批末日志逐字含“本批账号[N]条，其中报备拦截跳过[K]条”，N/K 与输入一致；告警场景=`日终账号同步报备拦截`，webhook body 的 scene/content 与日志一致；查询异常按无法判定跳过当前条且不中断后续；空列表输出 0/0 汇总。证据级别只能记 `C-STUB`，无真实 DB 行变更时不得写 R-HTTP-DB PASS。历史输出：`evidence/batch/BatchSyncHarness-output.txt` 为 PASS（2条/拦截1/更新1），`aotutests-playwright/logs/T08879_batch_probe_utf8.log` 为 RESULT=PASS（webhook REQ_COUNT=1）。
- 验证方式：受控 main/Harness 输出+mock verify+webhook 抓包；本轮只盘点不执行。
- 本机可执行：可，需 JDK8 与部署类 classpath；TK020145 端到端另见098。对应 P AC-07/AC-13、D §4.1/§4.3。

### TC-CMRG-094 同一客户并发同步锁获取/释放、互斥与 fail-close
- AC/优先级/方式/属性：AC-08、AC-15｜P0｜真实 HTTP 并发+Redis+DB｜L，需 G37；需跨模块与时间条件；方法规则=RULE-09/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：G37 三个未合并、未命中 Q10 阻断的隔离客户，分别用于连续同步、三线程并发、预置锁；Q10 健康营业日锚点先核实；记录客户名称全列/更新时间和 Redis key 基线；`{ADMIN}` 登录或受控同步会话；预置锁的实际 Redis key 以 `bemp#lock#` + 代码 key 的部署序列化规则核实，不得仅凭拼接字符串 EXISTS 就判定加锁成功。
- 步骤：①同一客户连续同步两次；②三线程 Barrier 同时提交不同名称；③预置 `bemp#lock#hnnxbank:custSync:corp:{custNo}` 后同步；④独立进程令锁服务抛异常；⑤空/空白 custNo 对照。测试结束只删除本轮预置 key 并回读。
- 量化预期：正常请求返回部署确认的成功码及“同步保存”，每次结束后该 key `EXISTS=0`；三线程恰好 1 个成功，其余返回部署确认的失败码及逐字后缀“该客户正在处理中，请稍后”，DB 仅落成功线程名称、无脏写；预置锁与锁异常均拒绝且业务零写入，锁异常不得按无锁放行；空/空白 custNo 由实际产品/个性化参数校验拒绝且不加锁、不新增空号客户，完整 retCode/retMsg 以本轮部署实测记录，历史 `0BE229802066/查询数据时客户号和法人号不能为空` 与 `INPUT_NULL/客户号输入为空` 均只是候选锚点，不得把二者同时写成唯一预期。历史 rerun4 V2 为 4/4 PASS（jar `912FF047…`），新制品必须复验；HnnxbankCustCorpSyncLockAndQ10Test 历史 11/0/0 仅作 H-SUREFIRE。
- 验证方式：HTTP+Redis+DB 全列/名称差异+日志；不能只用 UI 按钮置灰证明服务互斥。
- 本机可执行：可。对应 P PRD 3.5 并发同步/UX-003、AC-08/AC-15、rerun4 DEF-RR3-001。

### TC-CMRG-095 Q10 日终记录缺失/营业日异常时告警、阻断与恢复
- AC/优先级/方式/属性：AC-08、AC-09、AC-13｜P0｜真实 HTTP/DB/任务历史+故障恢复；单元测试补充｜L-S（Q10 已确认，真实告警通道受限）；需时间条件与精确恢复；方法规则=RULE-05/high、RULE-10/high
- 前置数据/SQL（分类按第0章第8条）：G38 未合并客户、仅实时标记客户、仅文件 NULL+STAT1 客户各 1；只读取得 `TM_BUSI_DATE.WORKDAY`，并快照 `TT_TASK_HIS` 中 `TASK_NO='HNNXTK020104' AND BUSI_DT={WORKDAY}` 的**全部状态行**（不只成功行）及本轮拟改成功行的所有列；另备无成功记录、跨营业日/其他任务成功行、查询异常、营业日为空的独立单元夹具。禁止改 `TM_BUSI_DATE`，禁止更新其他日期/任务或未列入精确 ID 清单的行；若当日原本无成功行，可直接验证缺失分支，不得为制造前置而更新其他日期/任务行。若当日成功行包含其他轮次/其他测试人员数据，必须先取得该隔离环境独占维护窗口和逐 ID 变更批准，将这些 ID 纳入本次授权变更与全字段恢复清单；无法取得时不得修改，真实 HTTP 缺失分支=BLOCKED，只能在独立 schema/进程桩中验证并保留 C-STUB 证据。
- 步骤：①健康分支同步未合并客户；②仅当存在当日成功行时，将已确认的全部成功行按精确 ID 临时置失败使 count=0；原本 count=0 则直接进入缺失分支。调用未合并客户，并分别调用两类已合并客户；③检查 ERROR 与 `[客户号合并告警]`；④finally 按原 ID 恢复全部字段并回读；⑤恢复健康后再次同步；⑥单元覆盖任务历史查询异常、营业日异常/空值，以及“仅前一营业日成功、仅当日失败、仅其他任务成功均不得计入，当日至少一条成功才放行”的 SQL 判定。
- 量化预期：健康营业日存在至少一条当日成功记录时未合并客户正常继续；count=0 时未合并客户返回部署确认的失败码及逐字后缀“客户合并记录缺失，暂无法确认客户号[{custNo}]，请转人工核实”，super=0、业务零写入，日志含“同步客户本地合并记录缺失/Q10”、任务号、营业日、操作员及原因，统一告警场景=`同步客户本地合并记录缺失`；已命中实时标记或文件有效记录的客户仍返回各自“最终保留号已被合并”文案，不被 Q10 分支覆盖；营业日/任务查询异常同样 fail-close，其他日期/任务的成功历史不得冒充当日健康证据。恢复后全部被改行的每一列与 BEFORE 一致、count 恢复，同步恢复成功；若无法构造健康基线或精确恢复，恢复后验证=BLOCKED，不得只把 PROCESS_STATUS 改回2就宣称全字段恢复。外部 webhook 未配置时只证明日志告警，不声称送达。历史 rerun4 V3/V4 为真实 HTTP/DB PASS 且13行恢复一致；本轮不得直接沿用为 PASS。
- 验证方式：R-HTTP-DB+精确恢复核验+H-SUREFIRE；E=外部告警实际投递。
- 本机可执行：可，但改任务历史属高风险操作，须实施工程师复核与批准。对应 P §3.5/第8章 Q10 已确认、D §4.2、rerun4 DEF-RR3-002。

### TC-CMRG-096 账号同步空/空白 CUST_NO fail-close 与空号客户防护
- AC/优先级/方式/属性：AC-07、AC-12、AC-15｜P0｜真实 HTTP/受控 DTO+DB｜L，需 G39；方法规则=RULE-03/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：G39 一个已有隔离账号（记录 CUST_NO/CUST_ID 全列）、一个待新增账号；分别准备 `custNo=null`、空串、纯空白；Q-CUST 仅以 `SELECT COUNT(1)` 记录空号客户总量基线，并对本轮请求/账号精确 ID 留痕；不得对全库空号行做导出、更新或删除，不得使用历史空号行做断言。
- 步骤：①经 `collCustAcct` 的 acctListJson 提交含空 custNo 的合法其他字段请求，列表中分别放首条/中间条；②经 `queryAndCollCustAcct` 提交空 custNo；③检查是否进入机构归一、签约查询、Atom 和客户新建；④用合法非空 custNo 做对照。
- 量化预期：两入口均在落库前抛 `CommonErrorNoConst.INPUT_NULL`，业务文案逐字“客户号输入为空”，外层 retCode/retMsg 记录完整部署值；Atom 保存=0、目标空号客户新增=0、既有账号 CUST_NO/CUST_ID 及其他字段 0 变化，同请求其他账号也不部分保存；合法非空对照不受影响。该预期取代 TC-CMRG-038 旧“空同步号放行”描述。锚点=`HnnxbankCustAcctServiceImpl#collCustAcct` 入口循环与 `queryAndCollCustAcct` 参数校验、BUG-SYNC-001；历史 CMF1215 的 FAIL 仅属修复前，不得作为当前缺陷结论，修复后需本轮 HTTP/DB 复验。
- 验证方式：HTTP/受控服务调用+DB 前后差异+调用链日志。
- 本机可执行：可。对应 P AC-07/AC-15、PRD 3.5“不能改一半”、缺陷 BUG-SYNC-001。

### TC-CMRG-097 真实双法人/LEGAL_NO 隔离与 SOC_CODE 口径区分
- AC/优先级/方式/属性：AC-03、AC-14｜P1｜真实 HTTP/DB+只读数据核查｜L-S（真实双法人数据/跨机构授权待就绪）；需跨模块专项数据；方法规则=RULE-05/high、RULE-01/high
- 前置数据/SQL（分类按第0章第8条）：G40 至少包含：①同 SOC_CODE 但 `LEGAL_NO` 不同的 R/M；②同 LEGAL_NO 但 SOC 不同；③请求 `reqLegalNo` 显式与为空；④跨机构查询角色。执行前核实 `queryCustCorp` 是否按 `LEGAL_NO` 过滤、`SOC_CODE` 是否仅用于检查2/3；不得把历史“同 SOC 不同 LEGAL”在请求前被改成同 SOC 的失效夹具当证据。
- 步骤：分别发送四组 `operType=0/1`，捕获实际查询 SQL/参数；再用跨机构账号查询合并记录；核对检查2返回的是 SOC 不一致还是法人不存在/多行。
- 量化预期：检查2唯一业务口径为 `SOC_CODE` 一致且任一空值 fail-close；若需求/签认另要求 `LEGAL_NO` 一致，必须先形成书面口径并修订预期，不得在同一用例同时接受“按 SOC 放行”和“按法人拦截”。当前实现事实须记录：显式 `reqLegalNo` 与空值是否导致查不到客户、是否跨法人取到唯一行；因请求法人过滤导致“不存在”的，不得写成已验证 SOC 不同。跨机构记录可见性继续受078签认约束，本条不擅自新增机构隔离预期。历史 rerun2 R06 为 PARTIAL。
- 验证方式：SQL 捕获+HTTP 回执+Q-CUST；无真实双法人时只能用隔离主档构造并标明“模拟法人”，生产法人数据=BLOCKED。
- 本机可执行：隔离库可构造，真实法人/机构验收受限。对应 P AC-03/AC-14、Q8、D §3.2、R06 风险。

### TC-CMRG-098 TK020145→collCustAcctByAcctNo 日终任务端到端补测（受限）
- AC/优先级/方式/属性：AC-07、AC-13｜P1｜真实日终 Job+核心模拟+DB｜E/BLOCKED（当前仅组件级证据）；需时间条件与核心环境；方法规则=RULE-10/high、RULE-05/high
- 前置数据/SQL（分类按第0章第8条）：TK020145「企业客户账号同步」任务注册/依赖、核心 `POBM040103` 可用模拟器或联调环境、G17 三条以上隔离账号（状态1改号/状态2改号/状态0或同号合法）；Q-ACCT/Q-SIGN/TT_TASK_HIS；禁止运行“全部任务”，只允许经批准的单次任务/受控触发。
- 步骤：①确认 `CustCorpMergeJobServiceImpl#L134` 为唯一产品调用方及任务到功能号映射；②让核心返回本组账号文件/列表；③单次触发 TK020145；④核对逐条跳过、合法更新、批末日志/告警与任务历史；⑤失败后精确恢复任务状态和账号数据。
- 量化预期：任务实际进入 `collCustAcctByAcctNo`，被拦截账号 CUST_NO/CUST_ID 不变，合法账号按请求更新，单条异常不中断整批；批末 N/K 与真实输入一致，任务最终状态按框架字典和实测锚定；不得用093的 Harness/Proxy 结果替代本端到端结论。核心不可达或无安全触发入口时标 `BLOCKED`，保留093为 `C-STUB PASS`，不得写“TK020145 端到端 PASS”。历史 rerun3 L9/L10 与 rerun4 外部限制均沿用此判定。
- 验证方式：Job 日志+核心模拟报文+DB 前后差异+TT_TASK_HIS；生产调度另需运维批准。
- 本机可执行：当前不可确认，属环境/核心依赖受限项。对应 P AC-07/AC-13、D §1.2/§4.3。

---

## 12. AC 覆盖矩阵摘要

### 12.1 文件分组统计（与 test-index.json 核对）

| 分组 | 用例范围 | 小计 |
|---|---|---:|
| AC-01/02 入口与幂等 | 001～012 | 12 |
| AC-03 四项检查/老数据 | 013～023 | 11 |
| AC-04/05/06 改号/报备/范围 | 024～033 | 10 |
| AC-07 账号拦截 | 034～045 | 12 |
| AC-08 客户拦截 | 046～050 | 5 |
| AC-09 文件解析 | 051～058 | 8 |
| AC-10 记录查询 | 059～062 | 4 |
| AC-11/12 链式/事务 | 063～072 | 10 |
| AC-13 审计 | 073～076 | 4 |
| AC-14 权限 | 077～078 | 2 |
| AC-15 回归/适配/Q-01 | 079～084 | 6 |
| 新增幂等补充 | 085～087 | 3（085/086归AC-02，087归AC-09） |
| 2026-12-17 缺口补齐 | 088～098 | 11（088归AC-02；089/097归AC-03；090归AC-13；091归AC-10；092归AC-09；093/096/098归AC-07；094/095归AC-08） |
| **合计** | **001～098** | **98** |

### 12.2 AC 覆盖（按主 AC 唯一归属；联动 AC 保留在各条元数据，不重复计数）

| AC | 主用例编号 | 条数 | 覆盖结论 |
|---|---|---:|---|
| AC-01 | 001～006 | 6 | 页面/HTTP/服务/Job/其他来源、要素校验；调度停用与直调拒绝独立判定 |
| AC-02 | 007～012、085～086、088 | 9 | reqFlowNo、pair、无流水、流水跨pair、失败重试、跨通道、并发/锁、operType=0；012 为 P0，竞争失败后必须验证提交后幂等回放 |
| AC-03 | 013～023、089、097 | 13 | 四项检查、短路、空SOC fail-close、排除M自身、主档多行、双法人/LEGAL_NO、边界、第三号、老数据清单/人工档案；Q02按本轮确认口径，Q08/LEGAL差异另列 |
| AC-04 | 024～027 | 4 | NO白名单、方向、名称/证件/地址/票面不变、禁止二次回刷 |
| AC-05 | 028 | 1 | 不重报、签约审计字段不变；045为联动回归 |
| AC-06 | 029～033 | 5 | 本地配置实测、生产签认、漂移、缺表fail-close、影响计数；025/076联动 |
| AC-07 | 034～045、093、096、098 | 15 | 状态1/2、同号、无签约、新增、最新记录、三入口、fail-close、空号防护、批量组件/Job分层证据、零后续写入 |
| AC-08 | 046～050、094～095 | 7 | 实时标记、文件NULL+STAT1、结果反例、链最终号、查询异常、同步锁、Q10缺失告警阻断；057/084联动 |
| AC-09 | 051～058、087、092 | 10 | 303行、20列转换矩阵、重复对、日期/质量、幂等、原子回滚、不改号、文件先于实时、缺失/错名、真实调度阻塞 |
| AC-10 | 059～062、091 | 5 | 客户号/结果/SOURCE_CHANNEL/INFO_SRC、分页、34字段、详情、台账七字段、MERGE_OPER_TIME、空态、只读 |
| AC-11 | 063～069 | 7 | 三级链、环、超深、双方失效、补链、反向收敛；014/018/049联动 |
| AC-12 | 070～072 | 3 | 多表回滚、恢复、真实RECOVER_SQL、三类批量原子边界；056/088/096联动 |
| AC-13 | 073～076、090 | 5 | ECIF操作人/机构、超长审计、时间、结果/原因/影响范围、台账、拦截审计、告警、快照 |
| AC-14 | 077～078 | 2 | 菜单+URI+匿名/无权限/有权限码值、完整客户号、机构范围签认；097联动 |
| AC-15 | 079～084 | 6 | 4002、正常同步/页面、Q10健康前置、R4六处非合并在途票据校验保持、转换器、JSON/HTTP等价链、真实MQ阻塞、Q01/Q03字典；094/096联动 |
| **合计** | — | **98** | 每条仅主AC计数一次；088～098为新增主归属，联动AC不重复计数 |

## 12A. 现有用例 × 功能点 × 历史证据盘点（2026-12-17）

> 本表是资产导航，不是新一轮执行结果。证据根：`A15`=本文件；`R2`=`aotutests-playwright/reports/hnnxbank/2026-12/custmerge-rerun2-20261216/`；`R3`=`.../custmerge-rerun3-20261216/`；`R4`=`.../custmerge-rerun4-20261217/`；`F1`=`.../custmerge-full-20261215/`；`D15/D16/D17`=`docs/delivery/合并客户号/` 下 CMF1215、CMF1216、CMF1217/CMF1218 报告。历史证据均受当时制品与数据污染限制，新制品必须重新核验。

| 九项功能/外部依赖 | 现有用例（主+联动） | 已有可复用证据（级别） | 缺口/执行结论 |
|---|---|---|---|
| 1. 唯一入口、防绕过、日终合并停用 | 001～005、057；004 脚本锚点 | R3 §10.2：页面无归并按钮、两 HTTP 入口拒绝、`TT_TASK` 无 TK020143（R-HTTP-DB/UI）；`CustCorpController#L310-L337` 与停用脚本为 S-STATIC；历史独立 JVM 直调=C-STUB | 003/005 的 RPC 可达面、来源鉴权与告警仍未闭环；004 直调拒绝与监控不能由删除脚本替代；生产补丁重装可能插回 TK020143 |
| 2. 四项检查、短路、SOC 空 fail-close、检查3排除 M | 013～023、089、097、020 | R3 §3/§10.5：不存在、SOC 不同、SOC 空、第三号、无账户、失效、主档多行均有真实 HTTP/DB；`HnnxCustMergeFlowTest` 历史 10/0/0；`HnnxCustMergeAuditUtilTest` 3/0/0 | 020 完整短路 Mockito 需重跑；016/017/018 按本轮确认的 Q02 唯一口径执行，PRD/详设旧“待签认”注记需文档回写；真实双法人/LEGAL_NO 与老数据清单、人工脚本档案不完整；089/097 新增 |
| 3. 只改 NO、名称/证件/地址不变、全量配置、缺表/漂移 | 024～033、070～071、076 | F1 scope 矩阵：78 配置/76 交集/28 漂移、56 个 NAME 字段被过滤；G12 全列 diff 为 **JDBC 模拟执行**，不得计 ECIF HTTP PASS；R2 10 pair×78 表 AFTER 仅 4 个账户行真实命中；R3 F3D/F3U 真实 HTTP 改号；G28 故障回滚有真实运行证据 | 大量配置表无 M 数据，不能称 78 表有数据覆盖；生产 R7、51 条 properties、漂移签认未关闭；032 缺表/空配置故障注入与033影响计数口径需复验/签认；027 二次回刷观察窗口 |
| 4. 已报备/报备中三入口、未报备或同号放行、批量容错 | 028、034～045、072、093、096、098 | F1：状态1/2、状态0、同号、最新排序、fail-close 真实 HTTP/方法证据；R3 F3R 状态1与 F3X 不重报；R3 `BatchSyncHarness-output.txt` 2条/拦截1/更新1=C-STUB；`T08879_batch_probe_utf8.log` webhook 1次=C-STUB；096 修复前 CMF1215 FAIL，当前代码已加空号 fail-close | 040 单笔真实 HTTP 未完整覆盖；042/043 故障注入为方法/代理级；041/075/093 不得称 TK020145 端到端；098 核心 POBM040103 受限；028 外部 CPES/票交所零报文需隔离模拟器或联调 |
| 5. 客户同步实时标记+文件记录、链、并发锁、Q10 | 046～050、063～069、094～095、088（合并锁） | R2 BUG2 5/5、R3 链式/文件命中；R4 V2 4/4 与 V3/V4 真实 HTTP/DB：同步锁、Q10 缺失阻断/告警/恢复；`HnnxbankCustCorpSyncLockAndQ10Test` 11/0/0；`HnnxCustCorpChainTest` 7/0/0 | 050 查询异常仍需故障代理；064/065 环/超深真实证据可复用但新制品需复验；094/095 为新增正式回归项；外部告警实际送达未证明；Q03 字典未确认前文件有效状态仍属推定 |
| 6. 幂等 reqFlowNo/事实对/文件ID/重复对、事务回滚、台账/快照 | 008～012、055～056、066、069～072、074、076、085～086、088～091 | R3 F3A/F3B/F3E/F3M：同流水/新流水/并发/失败重试/回滚；R2 F01 6/6 流水跨 pair；R2 G28 24 项检查 PASS_WITH_WARN；R3 批次/快照/台账一致；`HnnxCustMergeFlowTest` 10/0/0 | 012 同 flow 锁等待未强制命中；085 独立新 pair 的“首笔无 flow 成功”未覆盖；010/066/069/085 审计行口径待签认；071 组合键与真实 RECOVER_SQL 隔离副本演练；070 触发器 ORA-04098 告警须保留说明 |
| 7. 日终文件 GBK/ETX/20列/303行/日期/短ID/重复对/脏数据/整批失败 | 051～058、087、092、095 | 本轮重新实测样例：65,005 B、SHA256 `814E…45E9`、303行×20列、303唯一ID、299 pair、短ID6、UPD_DT 65/229/9、MERGE_STAT 全1；R3 §10.1：303-FIRST 新增303、重跑0新增、19列/空ID/空pair/非GBK 整批回滚、G57不改号；R3 §10.4 错名/自动触发 | R3 的303-FIRST使用“全新ID夹具”，DUP_FLAG 全1是因同对已存在，不得套到“仅文件基线首条0/次条1”；052 17原值+3转换列、054质量位需按新导入记录复核；058/Q11 真实传输、文件名日期、节假日、调度仍 E/BLOCKED |
| 8. 查询列表/详情/日期 MERGE_OPER_TIME/权限/只读/空态 | 059～062、077～078、091、097 | R3 A3/A6：INFO_SRC/SOURCE_CHANNEL、详情34字段/批次/七字段台账、空态、只读、匿名9007/无权限000005/管理员000000；R2 TC061 24/24 与真实 UI 微秒日期修复 PASS；`HnnxCustMergeRecordDateTest` 3/0/0 | 059 CFS/ESB/空 INFO_SRC 与组合条件需专用数据；060 34列逐值比对仍需完整执行；062 写端点否定矩阵未完整；078 机构范围待签认；097 不擅自把机构隔离当已定需求 |
| 9. ECIF operType 0/1、参数校验、回执、4002 回归 | 006～007、079～083、086、081～082 | R3 TC006 外层 `0BE128800001`、operType=0/1、F3Z Adapter 8187 JSON；R3 T09021：4002 隔离客户改名并恢复；R4 V5 主流程；转换器单测/历史资产 | 006 已区分外层拒收与业务码3；083 真实 XML→IBM MQ→ECIF E/BLOCKED（11.1.198.138:33300/33399 超时）；Q20/R5/Q1 回执未签认；079/Q18 4002 范围未签认；8187 JSON/HTTP 不等同 XML/MQ |
| 外部依赖/上线签认 | 023、030、058、078～079、083～084、092、097～098 | 已有 R7 漂移基线、ECIF 基线核实记录、CMF1217/1218 阻塞清单 | **BLOCKED/受限**：R7/Q20/Q3/Q11/Q18、R5/Q1、Q12 保留期、老数据脚本与业务确认/备份/执行/核对档案、生产范围签认、真实 IBM MQ、生产文件传输、真实核心 Job。不得虚构 PASS；Q10 已确认，不再列为未决口径 |

### 12B. 单元测试与探针资产盘点（本轮不执行 Maven）

| 测试类/探针 | 源码与覆盖点 | 已有 surefire/运行历史（非本轮） | 建议关联用例与下一轮动作 |
|---|---|---|---|
| `HnnxCustMergeFlowTest` | 10个 @Test：同 pair 回放、跨 pair 拒绝、链原始 pair、无流水幂等、审计失败不吞原因、原始/最终 pair、非法 operType/格式、主档多行、锁失败 | `target/surefire-reports/...HnnxCustMergeFlowTest.txt`：**10/0/0/0**，报告 2026-12-17 00:54:49；源码 2026-12-16 20:28:35 | 008～010、020、063、085～089；后续由测试执行智能体核对源码与报告新鲜度并重跑 |
| `HnnxCustMergeRecordDateTest` | 3个日期边界/纯日期与显式时间测试 | **3/0/0/0**，2026-12-17 00:54:48；源码 2026-12-16 13:19:55 | 061、091；重跑并补真实 UI/HTTP，不以单测替代页面 |
| `HnnxCustMergeAuditUtilTest` | 3个 UTF-8 字节截断/边界测试 | **3/0/0/0**，2026-12-17 00:54:49；源码 2026-12-16 13:13:40 | 073～074、090；补真实长操作人 HTTP/DB 与失败原因保留 |
| `HnnxbankCustCorpSyncLockAndQ10Test` | 11个：锁获取/释放、锁失败/异常、空号跳过锁、实时/记录命中不查任务、Q10 健康/缺失/任务异常/营业日异常/空 | **11/0/0/0**，2026-12-17 00:54:48；源码 2026-12-17 00:52:00 | 050、094～095；必须再跑 R-HTTP-DB 验证 Redis 与 TT_TASK_HIS 恢复 |
| `HnnxCustCorpChainTest` | 7个：无去向、实时优先、文件补链、三级链、环、深链、SQL 异常 fail-close | **7/0/0/0**，2026-12-17 00:54:48 | 049～050、063～068；环/深链单测结果不等于真实 HTTP 回执 |
| `HnnxbankCustAcctServiceImplTest` | 2个：开户机构保留/空值兜底；**不是**报备拦截全量测试 | **2/0/0/0**，2026-12-17 00:54:48；源码 2026-10-16 11:32:55 | 034～045、093、096；需补/定位报备状态1/2、空 custNo、三入口测试，不能以2条推断全覆盖 |
| `HnnxbankCustCorpServiceImplTest` | 3个：反洗钱请求/DTO/名称与 SOC 均空跳过等既有分支 | **3/0/0/0**，2026-12-17 00:54:48 | 046～050、080；仅作既有回归，不替代 Q10/锁测试 |
| `BatchSyncHarness.java`（R3 scripts） | Mockito 驱动真实 `HnnxbankCustAcctServiceImpl#collCustAcctByAcctNo`，外部依赖全桩 | `evidence/batch/BatchSyncHarness-output.txt`：`BATCH_SYNC_HARNESS_RESULT=PASS (items=2, intercepted=1, updated=1)`，2026-12-17 00:27 | 041、072、093；C-STUB，非 TK020145、非真实 DB |
| `T08879BatchProbe.java`（`aotutests-playwright/scripts/`） | JDK 动态代理+部署类+本地 webhook，验证批末告警 | `logs/T08879_batch_probe_utf8.log`：RESULT=PASS，alert REQ_COUNT=1，2026-12-15 11:50 | 075、093；C-STUB+本地 HTTP 接收器，不证明外部告警平台送达 |
| 其他历史脚本 | R2 `rr2_http_runner.py`、`run_rr2r4_incremental.py`、`db_snapshot.py`；R3 `file_job_runner.py`、`rr3_lib.py`；R4 `v2_lock_test.py`、`v3_v4_q10_test.py`、`v5_regression_test.py`、`rr4_http.py` | 各轮 results.json/md 与 evidence；脚本含历史账号、路径和请求形态，执行前必须改为新隔离变量，禁止重放历史成功 pair 或直接执行清理 | 执行阶段优先复用；脚本路径不是统一用例索引中的正式自动化映射，需在执行结果中登记实际 commit/文件 SHA 与参数 |

**历史 surefire 合计仅上述七类 = 39 条**（10+3+3+11+7+2+3），均为 0 失败/0 错误；不代表当前源码/当前制品已重跑，也不代表 98 条 TC 全部有自动化。当前 `HnnxCustMergeFlowTest` 等源码时间早于对应报告，下轮仍须按测试执行规范重新执行并核对报告新鲜度。

## 12C. 建议执行顺序、隔离号段与恢复原则

1. **评审与就绪门禁**：先由 test-lead-reviewer 评审 v2.2，重点审 006/038/060/061/073 口径修订及 088～098；实施工程师完成环境/schema/账号/菜单/任务/文件目录/Redis/核心模拟器就绪核查。未通过评审前不执行。
2. **静态与单测先行（无业务数据副作用）**：003～005、020、024、081、088～090、093～096 的代码/单测/探针部分；由后续测试执行智能体运行 Maven 并生成新 surefire，禁止在本轮直接运行。
3. **只读与查询/权限**：029～031 配置/元数据、059～062、077～078、091；先建立记录/台账/菜单基线，避免后续造数污染计数。
4. **失败检查与零写入**：006～007、013～023、032、034～039、042～044、046～050、089、096～097。失败组可复用，但每次新流水；SOC/主档/签约状态改动必须精确到本轮主键。
5. **文件通道**：先用独立小文件验证056/057/092，再做051～055、087；303 原样例只读，导入前按303源 ID 逐一查重。文件记录与实时 pair 必须分组，避免 DUP_FLAG/幂等互相污染。
6. **一次性成功合并与链式**：009～012、025～028、063～069、073～074、076、085～086、088。每个成功 pair 独立，先 operType=0 再 operType=1；并发组放最后并使用独立 Redis/DB 隔离区。
7. **故障注入与回滚**：070～072、071 恢复演练、088 锁异常、095 任务历史临时状态；必须在普通成功组之后，使用专用触发器/代理并确保 finally 清理与恢复。
8. **回归与外部项**：079～082、080、094、096 最后做非合并回归；083、098、030、058、023 及生产签认单独列 BLOCKED 清单，不以本地结果冲抵。

**建议隔离号段（只作下一轮分配起点，不是可直接使用的号）**：历史已用 `999913xx～999923xx`、`991215xxxx`、`99121620xx～99121634xx`，ID 常见 `299990…/2995…`，均已被各轮报告占用或污染。下一轮由实施工程师按“日期+轮次”分配新的 `991217xx` 之后未占用段（若跨日则顺延），客户内部 ID 使用经序列/DBA 确认的新段，SOC 使用独立测试值，账号、文件源 ID、`REQ_FLOW_NO`、批次 token 均带 `CMF<轮次><组号>`；分配前对客户号、ID、SOC、账号、流水、文件 ID、Redis key、触发器名逐项查重。禁止复用历史成功 pair 做“首次成功”“文件首条 DUP_FLAG=0”或“无历史记录”断言。

**数据恢复原则**：只针对本轮精确主键/流水/文件 ID/任务历史 ID；执行前保存全列指纹、BEFORE 计数、配置/菜单/角色/任务/Redis key/文件 SHA；成功合并和审计记录原则上保留作证据，如需清理须审批+备份并按精确 ID，不得按 `CUST_NO LIKE '9999%'`、`SOURCE_CHANNEL='02'`、时间段或整号反向 UPDATE/DELETE；禁止 `UPDATE ... SET CUST_NO=M WHERE CUST_NO=R`；触发器/代理/预置锁/任务状态在 finally 恢复并回读，095 的任务历史必须逐字段一致；生产仅允许只读元数据与经批准的签认，禁止造数、合并、4002 修改、MQ 发送和故障注入。

## 12D. 需求/设计章节与执行属性对照

> 001～098 各条“AC/优先级/方式/属性”中的 AC 编号与本表共同提供需求/设计追溯；新增088～098还在条目末尾直接列出 P/D 章节。验证方式以各条“方式”及新增“验证方式”为准，执行结果再按 R-HTTP-DB/C-STUB/S-STATIC/H-SUREFIRE/E-BLOCKED 分层。

| AC/主题 | PRD-最终版章节 | 详细设计 v1.3 章节 |
|---|---|---|
| AC-01 唯一入口 | 2.1、3.2、10.3、13.2 RK-07 | 0.1～0.3、2、3.1、8.1、9（脚本06） |
| AC-02 幂等/重复 | 3.2、4.1～4.2、6.1、10.5 | 3.3、3.8、5 |
| AC-03 四项检查/老数据/多行与法人 | 3.3、4.3、8、Q8 | 3.2、3.4、3.10 |
| AC-04 只改客户号 | 3.4、R1、10.6 | 3.6 |
| AC-05 已报备不重报 | 3.4、3.5、6.3、R2 | 3.6～3.7、4.1 |
| AC-06 全量范围/漂移 | 3.1、3.4、R7、10.4 | 3.6、6.3 |
| AC-07 账号同步拦截/批量 | 3.5、4.1、4.5、10.2、10.7 | 1.2、2、4.1、4.3 |
| AC-08 客户同步/链/Q10/并发 | 3.5、4.3、8、Q10（已确认） | 3.4、4.2 |
| AC-09 日终文件 | 3.6、5.1～5.3、6.2、10.5 | 5、6.1 |
| AC-10 查询/详情/日期 | 3.7、4.6、5.4、AC-10 | 6.1、7.2、8 |
| AC-11 链式 | 4.3 | 3.4～3.5 |
| AC-12 事务/回滚/空号零半批 | 3.4、3.5、4.1、10.2 | 3.8 |
| AC-13 审计/台账/告警 | 4.6、10.2 | 3.7～3.8、6.4 |
| AC-14 权限/数据展示 | 2.1、3.7、UX-023/UX-025 | 7.2、8 |
| AC-15 4002/正常同步/适配回归 | 3.3、6.1、10.7、AC-15、Q18/Q20 | 7.1、11 |
| 外部依赖 | 12.1～12.5、13.1～13.3；R5/R7/Q1/Q3/Q11/Q12/Q18/Q20 | 0.4、5、7.1、12～13 |

执行属性唯一定义：`L`=在本机隔离库、服务、Redis/文件目录和专项数据就绪后可执行，不表示当前已就绪；`L-S`=本机可执行实现与数据部分，但最终需求/生产/真实外部结论受签认、权威字典、真实双法人、告警通道或传输标准限制；`E`=依赖真实外部系统、生产签认或核心联调，当前只能登记 BLOCKED/受限验证。023/030 虽为 L-S，仍属上线/AC 验收阻塞；058/083/098 为 E，不能用本地替代链路判 PASS。

## 12E. P0/P1 执行清单（v2.3）

- **P0 共50条**：001、002、003、004、006、009、010、012、013、014、015、016、017、018、019、020、024、025、026、028、029、032、034、035、036、037、040、042、043、044、046、047、051、052、055、056、057、063、066、070、073、074、076、077、086、088、089、094、095、096。
- **P1 共47条**：005、007、008、011、021、022、023、027、030、031、033、038、039、041、045、048、049、050、053、054、058、059、060、061、064、065、067、068、069、071、072、075、078、079、080、081、082、083、084、085、087、090、091、092、093、097、098。
- **P2 共1条**：062。
- **新增11条优先级**：P0=088、089、094、095、096；P1=090、091、092、093、097、098。
- **P0/P1 全量执行不等于全部可在本机完成**：023/030/058/083/098 及签认类按对应条目标 BLOCKED/受限；033/052/066/069/078/079/084/085/086/087/092/095/097 等须将“本地实现结果”和“需求/外部验收结论”分账；016/017/018 按已确认 Q02 口径直接判定，不再列为签认阻塞。

## 13. 未决项与执行集排除规则

1. P 第 12/13 章 R5、R7、Q3、Q11、Q12、Q1 回执、Q16～Q20 等仍按原文“待完成/待确认”保留，本文件不将其改写为已关闭。
2. Q-02：按 2026-12-17 评审确认，检查项3排除 M 自身且 SOC_CODE 空值 fail-close；TC-CMRG-016/017/018 已改为唯一预期。PRD 3.3/详设 F02/F23 中遗留“待签认”文字仅登记为文档一致性差异，不再作为测试双口径。
3. Q-06/R7：本地 78 配置、76 交集、28 漂移仅是 2026-12-15 本地基线；TC-CMRG-029 是本地实测，TC-CMRG-030 才是生产范围签认。
4. Q20：TC-CMRG-081/082 只证明转换器单元或 JSON/HTTP 等价链路；TC-CMRG-083 才是真实 XML→Adapter→MQ 全链路。
5. 旧 `TC-ECIFMRG-001~010`（含 004b）与 `TC-CUSTACCT-010~022/032/033` 保留历史正文；执行报告只能引用 `TC-CMRG-*` 作为本轮用例 ID，旧 ID 不重复计数。
6. 测试数据缺口、就绪 SQL 锚点、快照和清理约束见独立数据方案；未完成数据就绪检查前不得宣称 P0 可执行率。
7. Q12 的性能量级、日终窗口与审计保留期数值未提供：本轮不虚构指标、不判性能/保留期 PASS，也不将其混入功能用例通过结论；待数值由行方提供后另补非功能专项，保留期核查在数值到位前为上线资料 BLOCKED。

## 14. 编制方自校验结果（v2.1 历史复评记录，当前状态见第16章）

- 统计一致性：通过。87 个唯一三级标题与编号 001～087 连续一致；P0=44、P1=42、P2=1；主 AC 唯一归属合计87；L=69、L-S=16、E=2。
- 预期结果确定性：通过。可确定行为均给字段/值/文案；Q-02/Q-03/影响计数/机构范围/流水绑定/文件先于实时/审计行等未决口径均采用“本地实现事实+需求验收阻塞”，不把两种解释同时判 PASS。
- 编号规范性：通过（001～084 不重排，新增085～087；连续、唯一、无后缀）。
- 前置条件完整性：通过（每条含角色/通道或代码环境、数据组/SQL锚点；Q-CUST 已补 LEGAL_NO，Q-SIGN 已补组合键/排序核实）。
- 跨模块可执行性预标注：通过（L/L-S/E、需专项数据、跨模块、时间条件、故障注入和外部联调均标注）。
- 单一职责：通过（085/086/087分别验证无流水事实幂等、流水跨pair冲突、文件先于实时；056异常参数行共享原子回滚规则）。
- 断言锚点：通过（A1～A10及Q锚点；RECOVER_SQL按当前源码真实子查询结构；完整retMsg/权限码/任务状态以部署契约和实测锚定，未虚构统一前缀或码值）。
- 测试方式标注：通过（87条均含 RULE ID 与 high/medium 置信度）。
- 自校验结论：可提交原评审人复评。仍需签认的不是“编制未决”，而是业务/设计口径：Q02、Q01/Q03、IMPACT计数、机构范围、Q18、审计行、流水跨pair、文件先于实时、跨通道DUP_FLAG及R7/Q11/Q20/R5/Q1。

## 15. 评审 FAIL 逐条解决对照（供仅复评变更项）

| 评审项 | 解决位置 | 处理结果 |
|---|---|---|
| 主要1 052禁止20列零差异 | TC-CMRG-052 转换矩阵 | 改为17列原值一致+IMPORT_OPERATOR/IMPORT_OPER_TIME/UPD_DT三转换列；Q01/Q03推定在案 |
| 主要2 046/049最终保留号 | 046、049，并联动047；第0章A10 | 046唯一期望 `{R_FINAL}`、049唯一期望C；删除原号/最终号双预期；原号仅留日志 |
| 主要3 011/053 DUP_FLAG | 011、053；数据G04-RT-FIRST/G04-FILE-ONLY；新增087 | 拆“实时先于文件”和“仅文件基线”；全通道实现实测与文件内需求签认分开，不双PASS |
| 主要4 059 INFO_SRC | 059；数据G-QUERY-SRC | 补TLR/CMS/CFS/ESB及空值、与SOURCE_CHANNEL分开、HTTP回显/DB count/逐行值 |
| 主要5 071真实RECOVER_SQL | 071；A10 | 断言快照表 `id IN (SELECT pk_value...)` 真实形态；组合键/无ID另列；R-03显式集合列设计差异 |
| 主要6 073/074操作人机构 | 073、074；数据G-AUDIT-ECIF | 改 `{ECIF_OPERATOR}/{ECIF_BRCH}`；补缺失兜底ECIF/`{ECIF_BRCH_FALLBACK}`；柜面/日终分开 |
| 主要7 034/035/040/046/077消息与码值 | 第0章第9条；034/035/040/046/047/077 | 拆retCode、完整retMsg、业务后缀；077列9007/000005/000000历史线索及待核实锚点 |
| 主要8 010/066/069审计行 | 010、066、069；085复用同一口径 | 业务零改号/影响不增长为硬断言；审计新增数独立签认阻塞，不双PASS |
| 主要9 004/005可达面与拒绝 | 004、005；第0章第8条 | 必做调用面清单；调度停用/直调拒绝/告警独立结论；无提供者BLOCKED，无鉴权FAIL，AC01不放行 |
| 主要10 幂等补场景与ID | 新增085、086、087；数据G29～G31；索引 | 无reqFlowNo事实幂等、同流水跨pair不得错误回放、文件先于实时；总数87 |
| 主要11 假设双结论与索引属性 | 016/017/018、033、078、079、010/011/066/069/052/085～087；文件头结论分层；索引 | 增加design_assumption/signoff_blocked/local_implementation_result/requirement_acceptance；未签认不宣称AC全量PASS |
| 一般1 RULE ID/置信度 | 87条方式字段 | 全部补齐，未改测试方式实质 |
| 一般2 037目标存在分支 | 037；G14-S3A/S3B | 固定S3A目标已存在、S3B目标不存在两个数据行及各自ID断言 |
| 一般3 056异常正式参数行 | 056 参数表 | 非GBK、空ID、空pair、DB约束失败均列正式行，整批0新增；任务码值改框架实测 |
| 一般4 051源ID查重/任务码 | 051 | 改为303源ID逐一查重、其他历史可存在；任务状态/错误码以字典实测锚定 |
| 一般5 Q-CUST/Q-SIGN | 数据方案Q-CUST/Q-SIGN | 补LEGAL_NO、链查询；核实账号/签约组合键、主键、时间类型和实际排序 |
| 一般6 057证据与清理 | 057；数据方案第5章 | 优先保留精确ID/文件/时间戳；清理审批+备份+ID+来源双重条件 |
| 一般7 023/030/058/083阻塞标识 | 对应用例属性 | 增加上线/AC验收或真实链路阻塞，不把本地结果当上线结论 |
| 一般8 覆盖矩阵清理 | 12.1/12.2 | 主AC唯一归属合计87；补INFO_SRC、085无流水、087文件先于实时；去除060/056/070等重复主归属 |

---

## 16. v2.2 口径变更清单与自校验（2026-12-17）

### 16.1 口径变更清单（既有 001～087 的预期修订）

| 既有用例 | 原预期/旧描述 | 新预期/当前锚点 | 依据与评审注意 |
|---|---|---|---|
| 002 | 只写“func_mergeCustNo/func_check…”，外层 retCode 预设 000002 | 精确绑定 `/custCorp/func_mergeCustNo`、`/custCorp/func_checkMergeCustNoIsBusiness`；外层码值按部署异常处理器实测，业务拒绝文案不变 | `CustCorpController.java#L310-L337`；避免路径/前缀错误造成假 404 或假 PASS |
| 004 | 泛称任务停用、脚本06、TT_TASK 无可调度记录 | `TASK_NO='TK020143'` 期望 COUNT=0，并反查 `FUNCTION_ID`；脚本路径与第31行 DELETE 锚点明确；直调拒绝仍独立 BLOCKED/FAIL | 用户补充线索+停用脚本原文；PRD 10.3 服务层防绕过不能由删调度替代 |
| 006 | 缺参、空号、同号、非法 operType 统一写 `chkRsltRetCd=3` | 缺参/非法 operType 为外层 `0BE128800001` 拒收且无 retData；同号/格式业务失败才是 `chkRsltRetCd=3`；审计行按实际分层 | rerun3 A7/`evidence/http/01,15,16`；ECIF 回执契约 R5/Q1 未签认，不把历史码值当所有环境唯一值 |
| 038 | 空 syncCustNo 跳过校验、继续保存；空账号跳过 | 本条只保留新增账号/空账号边界；**空/空白 custNo 一律由096验证 fail-close**，不得继续保存或产生空号客户 | BUG-SYNC-001 修复；当前 `collCustAcct` 入口循环和 `queryAndCollCustAcct` 参数校验均为 INPUT_NULL/“客户号输入为空” |
| 060 | 20+13/33列；批次关联待补；台账明细未完整定义 | **20+14/34列**含 `EXECUTE_BATCH_ID`；`func_queryTrail` 七字段、无 SQL 大字段；空批次/跨批次/缺省参数分别断言 | 当前 DAO Base_Column_List 与 rerun3 A3/A6；DDL/部署列数执行前仍须 describe，若不一致先登记环境缺口 |
| 061 | 当前实现会漏 `23:59:59.ffffff`，应记缺陷；修复后才通过 | 当前修复后预期：纯日期含微秒行、次日零点排除；显式 `23:59:59` 闭区间不含同秒微秒行；UI/HTTP/DB 三向验证 | rerun2 TC061 24/24、rerun3 B7、`HnnxCustMergeRecordDateTest`；新制品仍需复验 |
| 073/074 | `UPD_TLR_NO={ECIF_OPERATOR}` 原文等值；超长文本“带可识别标记”笼统描述 | 按实际列宽 UTF-8 字节截断：UPD_TLR_NO/UPD_BRANCH_NO=10B、记录操作人/机构=20B、台账柜员20B/机构30B；原失败原因不得被审计异常吞掉；是否带省略号按具体工具方法断言 | RR2-DEF-02、`HnnxCustMergeAuditUtil`、rerun2 F02；不是放宽业务字段，仅约束审计字段 |
| 010/066/069/085/086 等 | 旧稿把“当前实现”部分描述为不校验流水 pair 等历史状态 | A10 改为“历史问题须按新制品复验”；当前源码已有流水归属/冲突校验，086 保留“不得错误回放 A”硬断言和冲突策略签认 | rerun2 F01 6/6；不得把历史缺陷当当前 FAIL，也不得把本地实现当最终需求签认 |

### 16.2 v2.2 自校验结果

- 统计一致性（v2.3 复核）：**通过**。实际解析 98 个唯一三级标题，编号 001～098 连续无缺号/重号；文件头=12.1 分组合计=12.2 主 AC 合计=`test-index.json.case_count`=98；P0=50、P1=47、P2=1；L=76、L-S=19、E=3。
- 预期结果确定性：**通过（未决项均显式阻塞）**。正常/异常给出字段、值、文案、SQL 或证据级别；Q02 按评审确认唯一断言；Q03/Q08/机构范围/影响计数/审计行/流水绑定/文件先后/跨通道 DUP/PRD 指纹等未决项均拆“本地实现事实”和“需求验收阻塞”，没有互斥双 PASS。
- 编号规范性：**通过**。保留 001～087，新增 088～098，未使用后缀；跨文件历史 TC-ECIFMRG/TC-CUSTACCT 不计入本执行集。
- 前置条件完整性：**通过**。每条均含角色/通道/源码或数据环境、G 数据组或 SQL 锚点；095/098 等额外明确任务历史、核心模拟器和恢复要求。
- 跨模块可执行性预标注：**通过**。L/L-S/E、专项数据、跨模块、时间条件、并发/故障注入和外部依赖均已标注；020/024/081/093 为独立源码/单元/桩探针，090 为单测+HTTP/DB 组合。
- 单一职责：**通过**。088 合并锁、089 主档多行、090 审计截断、091 台账、092 文件缺失/错名、093 批量组件、094 同步锁、095 Q10、096 空客户号、097 法人/社信、098 TK020145 端到端各自独立；006 的多参数行共享“入口校验分层+零写入”同一测试点。
- 断言锚点：**通过但需执行时刷新行号**。A1～A11、Controller/脚本/DAO/测试类/报告路径已列；部署 retCode、任务状态、列宽和 jar SHA 必须在执行时重新锚定。
- 测试方式标注：**通过**。98 条均含 RULE 编号与置信度；证据级别区分 R-HTTP-DB、C-STUB、S-STATIC、H-SUREFIRE、E-BLOCKED。
- 测试数据方案一致性：**通过**。G32～G40 已加入，总数/需专项数据数与本文件一致；本轮未做 DB 就绪验证。
- 自校验结论：**可提交 test-lead-reviewer 评审**。评审重点为16.1口径修订、Q08/PRD 版本指纹、098受限级别；评审严重=0且主要=0后方可进入执行。外部依赖未关闭不影响用例评审，但影响对应 AC/上线验收。

### 16.3 PRD-最终版只读核查记录

- 路径：`d:\QJ\BEMP5.0DEV\docs\prd\合并客户号开发资料\票据系统客户号合并逻辑优化-PRD-最终版.md`。
- 2026-12-17 实测：**137,311 字节、1,410 行、mtime 2026-12-16 17:48:26**，首行为最终版标题，第11章含 AC-01～AC-15，第12/13章含 R7/Q20/Q3/Q11/Q18/R5/Q1/Q12 待办。
- CMF1216 §3.1 记载为 136,919 字节；两者相差392字节，说明当前文件与报告时版本并非完全同一字节指纹，但当前**不是空文件**。
- 未发现同主题第二份“PRD-最终版”；工作区不是 Git 仓库，`git log` 返回 `fatal: not a git repository`，无法核查 Git 历史或判断是否曾被 Revert/清空。未尝试从编辑器历史、恢复软件或卷影副本恢复，未修改该 PRD。
- 处置：当前 AC 原文可用于测试骨架；将“PRD 版本指纹差异”列为评审确认项，不宣称已完成历史版本比对。
