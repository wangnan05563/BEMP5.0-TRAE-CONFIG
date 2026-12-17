# 客户号合并逻辑优化 AC-01～AC-15 测试数据方案

| 属性 | 值 |
|---|---|
| 版本/日期 | v1.3 / 2026-12-17（独立评审后同步 Q-REC 34 列、Q10 恢复与成功 pair 复用边界） |
| 配套用例 | `bemp-test-common/test-cases/bm/cust/cust-merge-logic-ac15.md`（TC-CMRG-001～098；085～087为前轮补充，088～098为本轮新增） |
| 当前银行 | `hnnxbank`，schema 以执行环境解析为准（本地历史为 `BEMP_HNNX`，不得据此连接或修改其他环境） |
| 编制时数据库动作 | **未连接、未查询、未插入、未更新、未删除**；以下均为待实施工程师核实/准备的方案，不是数据就绪证据 |
| 数据原则 | 只用隔离测试客户、账户和报文；所有 `{R}`、`{M}`、`{ID}`、`{ACCT}` 均为变量，执行前由实施工程师分配并回填到一次性运行清单 |
| 历史号段 | `999913xx～999923xx`、`991215xxxx`、`99121620xx～99121634xx`、ID `299990…/2995…`、流水 `T088xx/RR2*/RR3*/RR4*` 均只可作查重和定位线索，**不得视为空闲、不得复用成功 pair、不得执行历史清理**。本轮未连接数据库，未验证任何新号段空闲 |

## 1. 数据隔离与准备顺序

1. 实施工程师先确认目标为隔离测试库，记录环境、schema、备份和批准单号；生产仅允许只读元数据/配置核查及经批准的签认，不允许造数或合并。
2. 优先通过 UI/正常同步创建客户、账户和签约；无法通过 UI 构造的失效、链式、第三号、指定状态签约、坏文件和故障夹具，才允许在隔离环境 SQL/专用测试进程准备。
3. 每个数据组分配独立客户号、主键、SOC_CODE、账号、文件 ID 和 `REQ_FLOW_NO`；执行前按 Q-CUST/Q-ACCT/Q-REC 验证“号段、ID、流水、文件 ID、触发器名”均无占用。
4. 准备后记录 `BEFORE`：客户/账户/签约/业务行主键清单、全列指纹、配置版本、合并记录/快照/台账基线、任务状态、文件 SHA256。
5. 每个成功 pair 只允许执行一次真实改号；跨用例、跨数据组不得复用成功 pair 充当“首次成功”“首条 DUP_FLAG=0”或“无历史记录”前置。同一已登记成功组仅供 TC009→010→069 等预定的幂等、反向、收敛步骤复用，并须沿用首次记录 ID、批次和影响范围基线；其他用例不得随意共用。失败组若需重试，必须使用新流水并保留原失败记录。不得将历史报告的记录当作本轮前置已存在或本轮通过证据。
6. 清理只针对本轮明确创建的主键和流水，经复核后由实施工程师生成精确脚本；禁止 `WHERE CUST_NO LIKE '9999%'`、按 `SOURCE_CHANNEL='02'` 全删、整号反向 UPDATE、删除真实台账/快照或执行任何历史 `9999xx` 清理。

## 2. 只读 SQL 锚点（执行前先核对表结构）

> 下列查询只用于定位、查重和前后比对。字段以当前代码 Mapper/实体和目标库 `USER_TAB_COLUMNS` 为准；若目标库缺列，先登记环境/DDL 缺口，不得自行换用历史旧表名。

### Q-META 表字段与主键核实

```sql
SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, DATA_LENGTH, NULLABLE
  FROM USER_TAB_COLUMNS
 WHERE TABLE_NAME IN ('TM_CUST_CORP','TM_CUST_ACCT','TM_CUST_ELEC_SIGN',
                      'TM_CUST_CORP_MERGE_LOG','ECF_M_CUST_MERGE_RECORD',
                      'ECF_M_CUST_MERGE_SNAPSHOT','TM_CUSTCORP_CONTINUE_CONFIG')
 ORDER BY TABLE_NAME, COLUMN_ID;

SELECT TABLE_NAME, COLUMN_NAME
  FROM USER_TAB_COLUMNS
 WHERE COLUMN_NAME = 'CUST_NO'
 ORDER BY TABLE_NAME, COLUMN_NAME;
```

无单列 `ID` 的业务表，继续查 `USER_CONSTRAINTS/USER_CONS_COLUMNS` 及实际唯一索引，确定组合唯一键；不得假设所有表都有 `ID`。

### Q-CUST 客户主档与链

```sql
SELECT ID, CUST_NO, CUST_NAME, LEGAL_NO, SOC_CODE, ACTIVE_FLAG, MERGE_CUST_NO
  FROM TM_CUST_CORP
 WHERE CUST_NO IN ({R}, {M})
 ORDER BY CUST_NO;

-- 链式解析/法人隔离还需按实际请求 legalNo 核查；调用前绑定 {LEGAL_NO}
SELECT CUST_NO, LEGAL_NO, ACTIVE_FLAG, MERGE_CUST_NO
  FROM TM_CUST_CORP
 WHERE CUST_NO IN ({CHAIN_NODES}) AND LEGAL_NO = {LEGAL_NO};

SELECT COUNT(1) AS ACTIVE_OTHER_CUST_CNT
  FROM TM_CUST_CORP
 WHERE ACTIVE_FLAG = '1'
   AND SOC_CODE = {SOC_CODE}
   AND CUST_NO <> {M};
```

证件、地址等列名由 Q-META 确认后加入全列指纹；不得只凭实体类推断数据库所有相关列。

### Q-ACCT 账户与可用账户

```sql
SELECT ID, CUST_NO, CUST_ID, CUST_ACCT_NO, ACTIVE_FLAG,
       CUST_ACCT_KIND, SUB_ACCT_SRL_NO, LEGAL_NO, OPEN_BRCH_NO
  FROM TM_CUST_ACCT
 WHERE CUST_NO IN ({R}, {M}) OR CUST_ACCT_NO = {ACCT}
 ORDER BY CUST_ACCT_NO, ID;

SELECT CUST_ACCT_NO
  FROM TM_CUST_ACCT
 WHERE CUST_NO = {R} AND ACTIVE_FLAG = '1';
```

### Q-SIGN 电子签约最新状态

```sql
SELECT ID, CUST_ACCT_NO, CUST_NO, CUST_ID, LEGAL_NO,
       CPES_SIGN_STATUS, CREATE_TIME, CPES_OPER_TELLER_NO, CPES_OPER_BRCH_NO
  FROM TM_CUST_ELEC_SIGN
 WHERE CUST_ACCT_NO = {ACCT} AND LEGAL_NO = {LEGAL_NO}
 ORDER BY CREATE_TIME DESC, ID DESC;
```

执行前必须核实并登记：①`CUST_ACCT_NO + LEGAL_NO` 是否就是应用查询组合键，`CUST_ACCT_KIND/SUB_ACCT_SRL_NO` 是否参与签约或存量账号定位；②`TM_CUST_ELEC_SIGN` 的真实主键、ID 类型和 `CREATE_TIME` 类型；③部署服务实际排序是否为 `CREATE_TIME DESC, ID DESC`，并用同 CREATE_TIME、不同 ID 的 G16 行验证。若应用查询未使用 LEGAL_NO 或排序不同，以运行 SQL+代码为锚点修订数据组，不能仅凭上条 SQL 推定。若部署版本使用其他签约表，必须先由代码/DB 核实并登记，不能改用历史草稿中的 `CUST_ELEC_SIGN`。

### Q-CFG 改号配置

```sql
SELECT TABLE_NAME, KEY_FIELD, MODIFY_FIELD
  FROM TM_CUSTCORP_CONTINUE_CONFIG
 ORDER BY TABLE_NAME;

SELECT COUNT(1) AS CFG_TABLE_CNT, COUNT(DISTINCT TABLE_NAME) AS DISTINCT_TABLE_CNT
  FROM TM_CUSTCORP_CONTINUE_CONFIG;
```

本地历史实测 78 行/78 表、无 `VALID_FLAG` 列；目标库必须重新核实。若存在 `VALID_FLAG`，启用条件以实际代码为准。

### Q-REC 合并记录 34 列（下列为完整 Base_Column_List）

```sql
SELECT MERGE_RECORD_ID, MERGE_CODE, RESERVE_CUST_ID, RESERVE_CUST_NO,
       MERGED_CUST_ID, MERGED_CUST_NO, MERGE_OPERATOR, MERGE_OPER_TIME,
       IMPORT_OPERATOR, IMPORT_OPER_TIME, MERGE_STAT, SUSPECT_FLAG,
       MERGE_OPERBRC, IMPORT_OPERBRC, MERGE_DESC, UPD_DT, UPD_TM,
       UPD_BRANCH_NO, UPD_TLR_NO, INFO_SRC, REQ_FLOW_NO, NOTIFY_NO,
       MERGE_DT, PROCESS_RESULT, FAIL_REASON, IMPACT_RECORD_CNT,
       IMPACT_BUSI_TYPES, DUP_FLAG, DATA_QUALITY_FLAG, CHAIN_FINAL_CUST_NO,
       SOURCE_CHANNEL, EXECUTE_BATCH_ID, CREATE_TIME, UPDATE_TIME
  FROM ECF_M_CUST_MERGE_RECORD
 WHERE REQ_FLOW_NO = {FLOW_NO}
    OR MERGE_RECORD_ID = {RECORD_ID}
    OR (RESERVE_CUST_NO = {R} AND MERGED_CUST_NO = {M})
 ORDER BY CREATE_TIME DESC;
```

完整 20 源字段+14 扩展字段以 `HnnxCustMergeRecordDao.xml` 的 `Base_Column_List` 为锚点；执行前仍须 describe 目标表，缺 `EXECUTE_BATCH_ID` 等列先登记 DDL/部署缺口，不得退回 33 列旧口径。日期区间查询另按 `MERGE_OPER_TIME` 和 TC061 构造条件，不以 `MERGE_DT` 替代。

### Q-SNAP 主键级快照

```sql
SELECT BATCH_ID, TABLE_NAME, PK_VALUE, OLD_CUST_NO, CREATE_TIME
  FROM ECF_M_CUST_MERGE_SNAPSHOT
 WHERE BATCH_ID = {BATCH_ID}
    OR OLD_CUST_NO = {M}
 ORDER BY BATCH_ID, TABLE_NAME, PK_VALUE;
```

### Q-LOG 合并台账

```sql
SELECT ID, TELLER_NO, BRCH_NO, EXECUTE_BATCH_ID, EXECUTE_SQL, RECOVER_SQL,
       OPER_TM, CREATE_TIME, RESERVE1, RESERVE2, RESERVE3
  FROM TM_CUST_CORP_MERGE_LOG
 WHERE EXECUTE_BATCH_ID = {BATCH_ID}
    OR RESERVE2 LIKE {TEST_RUN_TOKEN}
 ORDER BY ID;
```

`RESERVE2` 是否承载本轮标识须由实施工程师核实；不确定时只按已确认 `BATCH_ID` 或精确 ID 查询，不得用客户号文本模糊删除。

### Q-META 本地漂移基线与生产范围

```sql
-- 仅在隔离/只读账号下执行；结果需与签认范围比较，不作为生产全量结论。
SELECT c.TABLE_NAME
  FROM USER_TAB_COLUMNS c
 WHERE c.COLUMN_NAME = 'CUST_NO'
 MINUS
 SELECT DISTINCT t.TABLE_NAME
   FROM USER_TAB_COLUMNS c
   JOIN TM_CUSTCORP_CONTINUE_CONFIG t ON t.TABLE_NAME = c.TABLE_NAME;
```

上述写法仅给“含 CUST_NO 表未出现在配置”的方向；正式清单还需字段、数据量级、建议动作，并排除 `TM_CUST_CORP` 与审计表。本地历史 104 含 CUST_NO 表、76 配置交集、28 漂移只能作为核对样本。

### Q-FILE 任务与样例查重

```sql
SELECT * FROM TT_TASK WHERE TASK_NO IN ('TK020143','HNNXTK020104','TK020145');
SELECT * FROM ECF_M_CUST_MERGE_RECORD
 WHERE MERGE_RECORD_ID IN ({SOURCE_ID_LIST});
```

`TT_TASK` 状态/功能号列以实际表结构为准。`TK020143` 只做是否存在/启用核查，禁止恢复；`HNNXTK020104` 是历史文件解析任务号，目标环境须查冲突后确认。

### Q-AUTH 菜单、角色与 URI

```sql
SELECT * FROM TM_AUTHORITY WHERE PATH = '/bm/cust/corp/custMergeRecord';
-- 用户角色/授权表及 authIds 由实施工程师按目标库实际结构展开。
```

至少准备有权限法人管理员、无该菜单柜员/机构管理员，并记录用户类型、机构、法人、角色和菜单 ID；账号通过 `bemp-webapp-testing/config/test_config.json` 经 load_config 解析，不在本文保存密码。

### Q-BIZ 业务表前后指纹

对 Q-CFG 中每张表，先取得 `KEY_FIELD`、全部 NO 字段和真实主键，再生成限定本轮 R/M 的只读查询与全列导出。执行前后按“表名+主键”比较：

- 客户主档：Q-CUST；账户/签约：Q-ACCT/Q-SIGN。
- 票据至少覆盖历史已验证的 `TE_CE_DISC_BATCH`、`TM_CUST_CORP_SIGN`，但不能以这两表替代 78 表范围。
- 每张有 M 数据的表记录：执行前完整行、执行后完整行、主键、CUST_NO/CUST_ID 变化、非 NO 字段差异。
- 无 M 数据的表记录 `MATCH_ROW_COUNT=0`，不得伪造“已验证改号”。

## 3. 隔离数据组合与用例映射

| 数据组 | 必备组合（均为专用变量） | 主要用例 | 准备方式/特殊要求 |
|---|---|---|---|
| G-AUTH | 有权限管理员、无权限柜员、无权限机构管理员、跨机构记录 | 001、059～062、077～078 | 现有角色优先；临时授权须快照并恢复；073/074 使用 G-AUDIT-ECIF |
| G01 | R/M 同 SOC、两个有效号、R 有有效账户；另一组用于 operType=1 | 006～007、017、082 | UI 优先；成功组一次性 |
| G02 | 可成功 R/M、业务行、两个不同流水 | 008～010、069 | 成功后保留首次记录供幂等/反向验证 |
| G03 | 不同 SOC 的 R/M | 008 | 可只做检查失败；修正 SOC 后重试须另存旧值 |
| G04-RT-FIRST | 独立 R_RTF/M_RTF 先实时成功，再备同 pair 的两个不同文件 ID F1/F2 | 011 | 验证全通道 DUP_FLAG 实现；不得预设 F1=0；保留实时记录和源ID |
| G04-FILE-ONLY | Q-REC 中不存在该4组 pair 的任何实时/文件同 pair 记录；299 pair、4组重复 | 053 | 仅该空基线可断言文件内首条0/次条1；若已有跨通道同 pair 转011口径 |
| G05 | 同 pair、两并发流水 | 012 | 独立隔离环境，无历史成功记录 |
| G06 | R 不存在、M 不存在两组；本地缺失/陈旧但 ECIF/核心远端有效及远端超时夹具 | 013、068 | 不存在号先查重，禁止碰真实客户；Q8 兜底可用隔离模拟器/代理，远端与本地均无有效资料才能判“不存在”失败 |
| G07-F | M 失效、MERGE_CUST_NO 空、无成功记录；R 有效 | 014 | 只能更新隔离 M 的状态字段并保存旧值 |
| G08 | R/M SOC 不同；R 无有效账户 | 015、020～021 | 同时违反检查2/4以验证短路 |
| G09-R空/G09-M空 | 两组分别 R 或 M 的 SOC_CODE 为空 | 016、020～021 | NULL 与空串可再分小组，旧值必须留档 |
| G10 | R/M/T 三个有效号同 SOC，排除 M=2；R 无有效账户；另备两个 SOC 做清单汇总 | 018、020～022 | T 为隔离第三号；清单载体待核实 |
| G11 | R 仅失效账户或 0 账户，M 有账户 | 019、021 | 失效账户须专用，不停用真实账户 |
| G12 | R/M、R 有效账户；M 的账户/签约/票据各≥1，含名称/证件/地址/金额/日期/状态辨识值；至少1个旧 custAcctBusiCheck 会命中的未办完票据业务夹具 | 025～027、033、076 | 全列指纹和主键快照是核心前置；在途票据仅用于证明4001不再调用旧拦截，不得影响080的非合并入口回归 |
| G13 | M 下 CPES=1 与 2 的签约各≥1，有报文/任务观测点及覆盖报备/CPES/票交所全部出口的隔离接收器或完整出口日志 | 028、045 | 禁止连真实票交所/生产 MQ；出口未全覆盖时028零报文子项 BLOCKED |
| G14-S1/S2/S3A/S3B/S4/I | 账号级数据：S1最新1、S2最新2、S3A最新0且目标已存在、S3B无签约且目标不存在、S4同号1/2、I单笔入口；OLD≠SYNC_NEW | 034～037、040 | 每个账号独立；含 LEGAL_NO、账号类型、子账号序号；S3A/S3B不得共用“目标存在”假设 |
| G15 | 新增账号（可有孤立状态1签约）、custAcctNo 空；空 custNo 统一使用 G39 | 038 | 空账号只用于受控 DTO/单元夹具，不能误入真实保存；不得在本组预设空 custNo 放行 |
| G16 | 旧1新0、旧0新1、同 CREATE_TIME 不同 ID 三组 | 039 | 明确 T1<T2；并列时间验证 ID DESC |
| G17 | 日终三条以上 DTO：状态1改号、状态0合法、状态2改号；098另备核心 POBM040103 返回夹具 | 041、072、075、093、098 | 041/093只调受控 `collCustAcctByAcctNo`，不跑全量 Job；098仅在核心模拟与单次任务触发就绪时执行 |
| G18 | 多账号列表，前合法后命中报备拦截 | 044 | 记录整个请求的 Atom 前状态 |
| G19-RT | M ACTIVE_FLAG=0、MERGE_CUST_NO=R_FINAL | 046 | 主档名称等写入可辨识值，验证零更新 |
| G20-FILE | 仅文件记录：M_FILE、PROCESS_RESULT NULL、MERGE_STAT=1；主档有效无指针 | 047 | 专用 MERGE_RECORD_ID；不得按来源02全删 |
| G21 | 同一客户分别仅有关联结果1、2、0、NULL+STAT非1的记录，主档无实时标记 | 048 | 四组客户避免 COUNT 合并；记录 ID 专用 |
| G22-CHAIN | A→B→C 三级链、C 有效；另有文件/记录补链样本 | 049、063 | 每级独立客户；链最终号明确 |
| G23 | A↔B 环+对侧有效 C | 064 | 仅隔离库；测试后按批准方案清理 |
| G24 | 12 个以上节点单向链+有效对侧号 | 065 | 批量造数，执行后核查所有指针 |
| G25 | D(0→E)、E 有效有账户 | 066 | 验证收敛0影响 |
| G26 | A(0→B)、B 有效、M 有效有业务数据 | 067 | 与 G22 分开，避免共用已合并节点 |
| G27 | 三组：R 不存在；R 失效无指针且无可用成功记录；R 失效无指针但有本轮专用成功记录；另有文件 NULL 记录反例 | 068 | 成功记录必须专用，不能用历史真实流水；“不存在”和“失效无指针”不得合并为一组 |
| G28 | 至少两张受管表有 M 行，后执行表可注入故障 | 070～071、076 | BEFORE UPDATE 触发器仅限 OLD.CUST_NO=M；结束 DISABLE+DROP |
| G-FILE-OK/BAD | 303 行原样例及隔离小文件：重复 ID/pair、双日期、短ID、测试人、19列、非GBK、空主键等 | 051～058、072 | 原始样例只读；扫描目录与坏文件目录分离 |
| G-4002 | 一个隔离客户及三要素旧值快照 | 079 | 只允许 served HTTP/联调环境，禁止真实客户4002 |
| G-QUERY-SRC | 合并记录至少覆盖 PROCESS_RESULT=0/1/2、SOURCE_CHANNEL=01/02；INFO_SRC=TLR/CMS/CFS/ESB 各1条及空值1条；含 TLR+02、ESB+01 组合 | 059～060 | 两类来源字段分开；缺失枚举用专用记录补齐，不能以0行验证查询条件 |
| G-AUDIT-ECIF | 模拟请求头 `{ECIF_OPERATOR}/{ECIF_BRCH}` 显式一组；另一组缺失，`{ECIF_BRCH_FALLBACK}` 由部署代码+实测锚定 | 073～074 | 不使用柜面 {ADMIN} 作为实时合并操作人；柜面/日终操作员另记 |
| G29 | 两个独立可成功 R/M 组，首次无 reqFlowNo/空白；重发仍无可用流水 | 085 | 验证事实幂等；审计行数量按010待签认 |
| G30 | G30-A 成功并绑定 `{FLOW_REUSE}`；G30-B 独立有效且满足四项检查；第三个不存在 pair 作负向 | 086 | 验证同流水跨 pair 不得错误回放 A；冲突策略待签认，B不得误改到A |
| G31-FILE-FIRST | R/M 均有效、R有账户、M有业务行；先插文件 NULL+STAT1 记录，再发实时新流水 | 087 | 严格按“文件先、实时后”顺序；保留时间戳和两类精确ID；策略未签认 |
| G32-MERGE-LOCK | 两个独立成功候选 pair；A 同 flow，B 不同 flow；Redis 可精确预置 flow/pair key；另有锁异常独立进程 | 088 | 锁 key 必须带本轮 flow/R/M；并发夹具可控制首事务时长；不得停共享 Redis、不得全量扫删 key |
| G33-DUP-CORP | 同一 CUST_NO 两行不同新 ID，SOC/法人可辨识；对侧 R/M 唯一且 R 有账户；另备恢复唯一后的重试 pair | 089 | 额外主档行只能插入隔离号；记录两行 ID 与全列；验证后按额外行精确新 ID 删除并回读唯一，停用仅在查询明确过滤失效行时可用 |
| G34-LONG-AUDIT | 不存在 pair、SOC 不同 pair、可成功 pair 各1；12/20字符及中文长操作人，20/30字节机构；Q-REC/Q-LOG 列宽快照 | 090、073～074 | 先查 BYTE/CHAR 语义；请求头不得使用真实柜员；保存原始长值，验证截断与失败原因保留 |
| G35-TRAIL | 成功有台账、成功零业务行有批次无台账、检查失败 NULL 批次、并发/故障回滚多台账、文件记录各1 | 091、060 | 记录 ID/批次一一映射；跨批次数据不得混用；台账响应不应含 SQL 大字段 |
| G36-FILE-MISSING | 隔离 incoming/backup/bad 目录；空目录、错名/非期望日期文件、合法小文件；TT_TASK_HIS 与 Q-REC 基线 | 092 | 从部署配置解析实际目录/文件名；只投递专用文件；若临时改任务历史状态，按 ID 全字段恢复 |
| G37-SYNC-LOCK | 3个未合并且 Q10 健康分支可放行的客户；名称可辨识；Redis key 基线；另备锁异常代理与空 custNo DTO | 094、096 | 三线程使用同一客户不同名称；预置锁 TTL 按部署代码/Redis 实际剩余 TTL 核实（当前代码60s），测试后仅精确 DEL 本轮 key；不得影响其他客户 |
| G38-Q10 | 未合并客户、仅实时标记客户、仅文件 NULL+STAT1 客户；WORKDAY 与 HNNXTK020104 当日全部状态行、拟改成功行 ID/全列快照；跨日/其他任务/当日失败对照及查询异常、营业日异常单测夹具 | 048、080、094～095 | 禁止改 TM_BUSI_DATE；原本无当日成功行可直接测缺失；如需将含其他轮次数据的当日成功行置失败，必须有隔离环境独占窗口及逐 ID 批准，finally 全字段恢复并逐列比对；无授权则真实HTTP缺失分支 BLOCKED，仅可做独立schema/桩；外部告警用测试接收端 |
| G39-EMPTY-CUSTNO | 已有隔离账号及待新增账号各1，记录 CUST_NO/CUST_ID 全列；custNo NULL/空串/纯空白三组；空号客户总量 COUNT 基线及本轮精确 ID | 096、038 | 经 collCustAcct 列表首/中位置及 queryAndCollCustAcct 分别验证；不得对全库历史空号行做导出、更新、删除或用作本轮证据；防止 Atom 新建空号客户 |
| G40-LEGAL | 同 SOC 不同 LEGAL、同 LEGAL 不同 SOC、reqLegalNo 显式/为空四组；跨机构只读角色与记录 | 097、015～016、078 | 先查实际 queryCustCorp 过滤条件；不得在请求前把不同 SOC 改成相同；真实双法人未就绪时只记“模拟法人/受限” |
| G41-NONMERGE-REG | `custAcctBusiCheck` 六个非合并调用方的实际清单、各自合法/应拦截隔离夹具；Q10 健康或独立任务查询桩 | 079～080 | 按目标产品版本核实调用方，不得预设六处均存在；4002 仍按 G-4002 的隔离 HTTP/联调约束执行，不在真实客户上构造在途票据拦截 |

## 4. 303 行样例实测锚点（编制时重新计算）

文件：`docs/原始需求/合并客户号开发资料/ECF_M_CUST_MERGE_RECORD_20261209.txt`

| 项目 | 实测值 |
|---|---|
| 大小/SHA256 | 65,005 字节；`814E302B18CFB1B2AC760B7AF5B55C11A92FF958BDAF984E1FEA55983F9F45E9` |
| 编码/分隔 | GBK；`0x03`；303 个非空物理行，全部 20 列，无表头 |
| ID/pair | 303 个唯一 MERGE_RECORD_ID；299 个唯一 pair；4 条重复 pair 余量；短 ID 1～6 共 6 条 |
| MERGE_STAT | 303 行均为 `'1'`，仅支持测试假设，不证明权威字典 |
| UPD_DT | yyyyMMdd 65、yyyy-MM-dd 229、空 9 |
| 重复 pair | `0102000024418/0102000024970`、`0103045046531/0103045057447`、`0103114573555/0103114573563`、`0202000024523/0202000024531`（保留号/被合并号，仅用于样例核对，不得在业务表直接使用） |

样例中的 516 个客户号在历史本地业务表不存在，因此“文件解析不改号”必须另用 TC-CMRG-057 规定的专用存在客户 pair 验证，不能由样例空命中推断。

## 5. 前后快照与按主键还原契约

1. **快照范围**：客户主档、账户、签约、所有 Q-CFG 命中表、业务关联表、合并记录、快照、台账；另存任务状态、菜单/角色授权和文件 SHA256。
2. **快照粒度**：每张表记录真实主键或评审通过的组合唯一键、执行前完整行哈希/导出、CUST_NO/CUST_ID 旧值、审计字段旧值；不能只记录客户号。
3. **批次关联**：成功/失败合并均记录 `EXECUTE_BATCH_ID`，Q-SNAP 以 `(BATCH_ID,TABLE_NAME,PK_VALUE)` 定位；不同链式批次不得共用主键集合。
4. **还原原则**：仅在隔离环境且有批准时，按本轮主键集合逐行恢复；账户/签约同时恢复 CUST_ID，客户主档恢复 ACTIVE_FLAG/MERGE_CUST_NO，名称等未变字段不参与反向更新。
5. **禁止事项**：不得执行 `UPDATE ... SET CUST_NO={M} WHERE CUST_NO={R}`，不得按客户号整号反向，不得 `DELETE ... WHERE CUST_NO LIKE '9999%'`，不得删除整个 SOURCE_CHANNEL=02 的记录，不得清理历史 9999xx 数据。
6. **审计保留**：合并记录、快照、台账原则上作为审计证据保留；TC-CMRG-057 的文件记录及011/053/087先后顺序证据优先保留精确 `MERGE_RECORD_ID`、源文件和时间戳。如测试后确需清理，只能按本轮精确主键/流水生成删除清单，与备份核对并经批准后执行，且不得影响历史记录。
7. **恢复验证**：还原后按 BEFORE 指纹逐主键比对；触发器/代理/授权/任务状态单独回读，确认无测试对象残留。生产数据不做自动还原演练。

## 6. 需实施工程师通过 DB/代码核实并补充的数据缺口

| 优先级 | 缺口 | 需交付的就绪证据 | 影响用例 |
|---|---|---|---|
| P0 | 目标库/schema 与隔离性确认；号段、ID、SOC、账号、流水、文件 ID 查重 | 环境确认单+查重结果+本轮变量分配表 | 全部 |
| P0 | TM_CUST_CORP/TM_CUST_ACCT/TM_CUST_ELEC_SIGN 实际主键、法人/机构/必填字段、ACTIVE_FLAG 字典 | Q-META/Q-CUST/Q-ACCT/Q-SIGN 实测；UI 造数可行性 | 013～020、025～026、034～050 |
| P0 | G01～G18 隔离客户、账户、签约状态、票据/业务行与全列基线 | 数据清单、主键、BEFORE 指纹；目标客户是否允许 Atom 新建的说明 | 合并/检查/账号各条 |
| P0 | Q-CFG 实际表/KEY_FIELD/MODIFY_FIELD/VALID_FLAG 与本地缺表缺字段 | 配置导出、逐表覆盖清单；不得裁剪为历史78表 | 024、029、032、070、076 |
| P0 | ECF_M_CUST_MERGE_RECORD/SNAPSHOT、TM_CUST_CORP_MERGE_LOG 实际列、主键、ID 生成与长度 | describe+Mapper 列清单+V3 结论；批次查询条件 | 052、060、073～076 |
| P0 | G29/G30 无流水与流水复用数据、ECIF模拟请求头及操作人/机构变量 | 两组独立成功pair、同流水跨pair隔离数据、请求头赋值与缺失兜底证据 | 073～074、085～086 |
| P1 | G31 文件先于实时、G-QUERY-SRC 四类INFO_SRC及组合数据 | 文件/实时先后时间戳、精确文件ID；TLR/CMS/CFS/ESB各≥1及组合行 | 059、087 |
| P1 | G22～G28 链、环、超深、补链、故障注入对象与恢复审批 | 链关系图、专用触发器/代理方案、回滚脚本评审 | 049、063～071 |
| P0 | G41 非合并在途票据校验回归与 Q10 健康基线 | 六类调用方实际清单、合法/拦截夹具、当日成功任务行或隔离查询桩 | 079～080；048/094 同步前置 |
| P0 | G32～G39：锁/并发、主档多行、长审计、台账、文件缺失、同步锁、Q10、空 custNo | 专用 pair/客户/账号/流水/Redis key；Q10 成功任务行 ID 与全列快照；恢复脚本评审 | 088～096 |
| P1 | G40 双法人/LEGAL_NO、跨机构角色；G35 台账批次映射；G36 文件目录 | 实际查询 SQL、法人/机构数据、目录与任务历史基线 | 091～092、097 |
| P1 | TK020145 核心 POBM040103 模拟器/联调与安全单次触发；真实 IBM MQ/ECIF、生产文件传输 | 核心可用证据、任务映射、联调窗口；未具备则098/083/058保持 BLOCKED | 058、083、098 |
| E | PRD 版本指纹差异评审、R7/Q20/Q3/Q11/Q18/R5/Q1/Q12 与老数据档案 | 当前 PRD 137,311 B 与 CMF1216 记载136,919 B 的差异确认；书面签认/档案 | 023、030、058、079、083～084、092、097 |
| P1 | 老数据清单载体、日终汇总文件/页面、人工脚本与档案模板 | 载体位置、样例清单、备份/核对/留档模板；未交付则标 BLOCKED | 022～023 |
| P1 | 文件任务 `HNNXTK020104` 功能号/任务注册、扫描目录、文件命名与营业日参数 | TT_TASK 只读核查+隔离目录+单次触发方式；Q11 仍保持待确认 | 051～058 |
| P1 | 本地漂移清单字段/数据量级/告警接收端 | 最新反向差集、告警 mock；不得把28张当生产范围 | 031、075 |
| E | 生产配置/51条properties/元数据/签认单、ECIF字典、真实MQ和4002联调环境 | R7、Q3、Q18/Q20/R5/Q1/Q11 书面证据 | 030、058、079、083、084 |

## 7. 功能测试前数据就绪报告（编制时）

```text
用例总数：98 | 需专项数据用例数：94（TC-CMRG-020/024/081/093 为独立源码/单元/桩探针；090 含可独立单测部分但 HTTP/DB 仍需 G34；跨模块与时间条件按主文件第0章第8条重叠标注）
数据验证：未执行（本轮按任务边界未连接数据库，也未验证号段/Redis/任务历史/目录是否就绪）
缺失数据：第6章 P0/P1 项及 G32～G41 均待实施工程师核实，不能判定已就绪
补充方式：待实施工程师按“UI优先、隔离SQL其次”准备；本轮未补充、未执行 Maven、未启动服务、未做真实合并
就绪结论：需通过用例评审并补充/验证数据后执行；代码审查/单测可由后续测试执行智能体先重跑，运行时/P0 DB 用例暂不得标记可执行；098/083/058 等外部项保持 BLOCKED
```
