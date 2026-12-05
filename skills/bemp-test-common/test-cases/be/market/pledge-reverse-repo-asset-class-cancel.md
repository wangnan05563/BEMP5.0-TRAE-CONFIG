# 测试用例 - 质押式逆回购取消资产分类（河南农商）

## 1. 文档信息

| 属性 | 内容 |
|------|------|
| 需求基线 | `docs/prd/日常优化需求/附件1：业务需求说明书（日常优化需求-简单变更类）-v2.md`（PRD v2，Q-01～Q-15 闭环，验收标准 2 条） |
| 技术方案 | `docs/prd/日常优化需求/质押取消三分类-技术方案设计.md`（改造点 FE-1/FE-2/BE-1/AD-1） |
| 银行环境 | hnnxbank（河南农商），url_prefix=`/hnnxbank/`，前端端口 8091，后端端口 8010 |
| 被测代码 | [quoteRebuyChange.vue](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue)、[HnnxRebuyApplyServiceImpl.java](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/be/market/service/impl/quote/rebuy/HnnxRebuyApplyServiceImpl.java)、[POPC050101MessageConverter.java](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java) |
| 用例编号规则 | `TC-MARKET-PRB-{三位序号}`（MARKET=场内交易，PRB=Pledge Reverse repo asset class BAN；与 test-index.json 中已有 TC-MARKET-* 编号无冲突） |
| 用例总数 | 27 条（P0 9 / P1 13 / P2 5） |

## 2. 适用范围与判定口径

| 项 | 口径 |
|---|---|
| 本次生效范围 | 报价业务类型=BT02 质押式回购 **且** 交易方向=CRD01 逆回购 **且** 产品号=00101004 |
| 交叉校验口径 | 前端 `isPledgeReverseRepoBatch`：`bt==='BT02' && trDir==='CRD01'`，批次带回 prodNo 后收紧为 `prodNo==='00101004'`（[L755-L760](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L755-L760)）；后端 `busiType=BT02 && prodNo=00101004`（[L288-L295](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/be/market/service/impl/quote/rebuy/HnnxRebuyApplyServiceImpl.java#L288-L295)） |
| 明确不生效 | 正回购（BT02+CRD02）、转贴现（BT01）、买断式回购（BT03）、再贴现（RBT01）、点击成交/匿名点击通道 |
| 字段保留 | `asset_industry`、`book_type`、`servClassification` 结构、`saveRebuyAssetIndustry` 接口、`assetIndustry.vue` 弹窗组件均保留，仅关闭本业务入口与校验 |
| 存量数据 | 存量及在途批次分类保留原值不清空（Q-04），空值不自动填充（Q-03） |
| 逾期口径 | 质押式逆回购逾期走 00103004 质押逾期返售（`ProductNoConstant.ZY_OVERDUE_SALE_BACK_PROD_NO`，[L196](file:///d:/code/QJ/BEMP5.0DEV/served/api/cs/common-api/src/main/java/com/hundsun/bemp/bm/prod/common/ProductNoConstant.java#L196)），其分录查询无分类校验，本期无需改造；00103008 逾期转买断分录校验维持现状（Q-02），本文件不对其做放宽断言 |

## 3. 全局前置条件

1. 已通过统一登录入口登录 hnnxbank 操作员账号（账号见 `bemp-webapp-testing/config/test_config.json` 解析结果），具备"场内业务子系统-市场交易-对话报价"菜单权限。
2. 前端服务（8091）、后端服务（8010）状态正常，登录后 `window.sessionStorage.getItem('isOpenI9')` 可读取。
3. 参数键 `bm.valuate.is_open_i9`（常量 `ValuateParam.IS_OPEN_I9`、`ParameterConstant.IS_OPEN_I9`，常量值即键名，锚点 [ValuateParam.java L56](file:///d:/code/QJ/BEMP5.0DEV/served/api/cs/common-api/src/main/java/com/hundsun/bemp/bm/valuate/common/constants/ValuateParam.java#L56)）为可控值；"i9 开启组"用例前置其值=1，"i9 关闭组"前置其值=0。
4. 菜单路径以实际系统为准：场内业务子系统 → 市场交易 → 对话报价（成交变更页组件 [quoteRebuyChange.vue](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue)）。
5. 每轮执行前记录同参数、同审批路线下对照批次的状态迁移基线，作为状态断言参照。

## 4. 一、验收标准 1：不再设置资产分类且不强制校验（5 条）

| 编号 | 标题 | 优先级 | 前置条件 | 测试步骤 | 预期结果 | 测试方式 | 可执行性 |
|---|---|---|---|---|---|---|---|
| TC-MARKET-PRB-001 | 逆回购成交页-工具栏"设置资产分类"按钮不可见 | P0 | 1. 已登录 hnnxbank 操作员账号<br>2. `bm.valuate.is_open_i9=1`<br>3. 存在 BT02+CRD01（prodNo=00101004）、状态为 QBS001 已接收的批次 | 1. 进入场内业务子系统 → 市场交易 → 对话报价<br>2. 选中该质押式逆回购批次，进入回购成交页<br>3. 在工具栏区域检索文本含"设置资产分类"的按钮 | 1. 页面加载无 JS 报错<br>2. 成交页打开，批次号/票面总额/回购利率正常显示<br>3. 页面中文本为"设置资产分类"的按钮数量为 0（v-if 三个条件的第三项 `!isPledgeReverseRepo` 为 false，锚点 [L37](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L37)） | Playwright | 需专项数据 |
| TC-MARKET-PRB-002 | 逆回购成交页-资产分类列与账簿类型列不可见 | P0 | 同 PRB-001 | 1. 打开同一批次成交页<br>2. 读取票据明细表格全部表头文本 | 1. 表格正常渲染明细行<br>2. 表头不含"资产分类"<br>3. 表头不含"账簿类型"<br>4. 票据号码、票面金额、承兑行等其他列照常显示 | Playwright | 需专项数据 |
| TC-MARKET-PRB-003 | 逆回购-资产分类为空提交申请成功且无必填提示 | P0 | 1. 同 PRB-001<br>2. 该批次全部非预删除明细 `te_rebuy_bill.asset_industry` 为空<br>3. 利息已计算、结算日合法、交易对手有效、额度充足 | 1. 进入成交页<br>2. 点击"计算利息"，确认首期应付利息非 0<br>3. 点击"提交申请"<br>4. 在确认弹窗点击"确认"<br>5. 记录页面提示与批次状态 | 1. 页面无"资产分类不能为空""请设置资产分类"类提示<br>2. 提交返回成功提示，无错误码弹窗<br>3. 批次状态由 QBS001 迁移，迁移后状态码与全局前置第 5 条记录的同类型正回购对照批次状态码一致（PRD 6.2 期望 QBS010 已申请待审批）<br>4. 页面不再出现"资产分类设置成功"类提示 | Playwright | 需专项数据 |
| TC-MARKET-PRB-004 | 逆回购提交后明细分类保持空值且账簿类型未被联动改写 | P1 | 1. PRB-003 提交成功<br>2. 具备数据库查询权限；已保存提交前 `TE_REBUY_BILL` 快照 | 1. 执行 `SELECT BILL_NO, ASSET_INDUSTRY, BOOK_TYPE FROM TE_REBUY_BILL WHERE BATCH_ID='{batchId}'`<br>2. 统计非空分类行数<br>3. 比对提交前后 `BOOK_TYPE` | 1. 非预删除明细行数>0<br>2. `SELECT COUNT(*) FROM TE_REBUY_BILL WHERE BATCH_ID='{batchId}' AND ASSET_INDUSTRY IS NOT NULL AND ASSET_INDUSTRY<>' '` 结果为 0<br>3. `BOOK_TYPE` 与提交前快照逐行一致，未被分类联动赋值 | 数据库查询 | 需专项数据 |
| TC-MARKET-PRB-005 | 代码审查-提交链路对 BT02+00101004 跳过资产分类处理 | P1 | 源代码已同步到当前工作区 | 1. Read [HnnxRebuyApplyServiceImpl.java L288-L295](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/be/market/service/impl/quote/rebuy/HnnxRebuyApplyServiceImpl.java#L288-L295)<br>2. Read [ProductNoConstant.java L86](file:///d:/code/QJ/BEMP5.0DEV/served/api/cs/common-api/src/main/java/com/hundsun/bemp/bm/prod/common/ProductNoConstant.java#L86)<br>3. Read 提交链路调用点 [L190](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/be/market/service/impl/quote/rebuy/HnnxRebuyApplyServiceImpl.java#L190) | 1. 存在 `@Override protected void buildAssetIndustry(RebuyBatchDto, List<RebuyBillDto>)`<br>2. 判定条件为 `CpesDataTypeConstants.BUSI_TYPE_BT02.equals(rebuyBatchDto.getBusiType()) && ProductNoConstant.ZY_REBUY_PROD_NO.equals(rebuyBatchDto.getProdNo())`，命中时 `return` 不调用 `super`<br>3. 常量 `ZY_REBUY_PROD_NO = "00101004"`<br>4. 调用点仍为提交链路第 8 步 `buildAssetIndustry(...)`，其余业务经 `super` 走入产品基线逻辑 | 代码审查 | 独立可执行 |

## 5. 二、验收标准 2：核心记账成功（5 条）

| 编号 | 标题 | 优先级 | 前置条件 | 测试步骤 | 预期结果 | 测试方式 | 可执行性 |
|---|---|---|---|---|---|---|---|
| TC-MARKET-PRB-006 | 逆回购首期记账成功（分类为空） | P0 | 1. PRB-003 提交成功且批次可记账<br>2. `bm.valuate.is_open_i9=1`<br>3. 核心系统联调环境可用 | 1. 进入回购记账（首期）页面<br>2. 选中该批次，点击查询分录<br>3. 提交记账<br>4. 查看页面提示与批次记账状态<br>5. 执行 `SELECT ACCT_STATUS FROM TE_REBUY_BATCH WHERE ID='{batchId}'` | 1. 分录查询返回成功，无"资产分类不能为空"提示<br>2. 记账返回成功码（retCode=`000000`），页面提示记账成功<br>3. 批次 `ACCT_STATUS` 为记账成功<br>4. 后续到期/提前返售批次状态可正常推进，无因分类缺失新增阻断 | 运行时测试（辅以数据库查询） | 需专项数据 |
| TC-MARKET-PRB-007 | 代码审查-报文在分类为空时不创建 servClassification 节点 | P0 | 源代码已同步 | 1. Read [POPC050101MessageConverter.java L2458-L2475](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L2458-L2475)<br>2. Read [L2555-L2565](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L2555-L2565)（xtwztAcountBoby 方法尾）<br>3. 在该方法体内检索 `createElement("servClassification")` 出现次数 | 1. L2465 为 `i9type=jsonObject.getJSONArray("acountBillList").getJSONObject(0).getString("assetIndustry")`<br>2. L2560-L2562 为 `if (i9type != null && i9type.trim().length() > 0) { messageXmlBuilder.createElement("servClassification").addText(i9type); }`<br>3. 该方法体内 `createElement("servClassification")` 仅 1 处且位于判空分支内<br>4. 分类为空时最终 XML 不含 servClassification 节点 | 代码审查 | 独立可执行 |
| TC-MARKET-PRB-008 | 记账后业务/余额登记簿生成且分类为空 | P0 | 1. PRB-006 记账成功<br>2. 具备数据库查询权限 | 1. 按 `TB_BUSI_REGISTER.BUSI_BATCH_NO`、`TB_BALANCE_REGISTER.BUSI_BATCH_NO` = `{batchNo}` 查询两表（BusiRegister 另有 `BUSI_BATCH_ID` 可按批次 ID 精确核对）<br>2. 统计两表 `ASSET_INDUSTRY` 非空行数；**实测 `TB_BALANCE_REGISTER` 库表无 `ASSET_INDUSTRY` 列（实体 BalanceRegister L652 有该属性，库表版本差异），该表跳过分类断言并记入待确认**<br>3. 核对登记簿记录存在性与机构、金额 | 1. `TB_BUSI_REGISTER` 该批次记录数≥1；`TB_BALANCE_REGISTER` 该批次记录数≥1<br>2. `SELECT COUNT(*) FROM TB_BUSI_REGISTER WHERE BUSI_BATCH_NO='{batchNo}' AND ASSET_INDUSTRY IS NOT NULL AND ASSET_INDUSTRY<>' '` 结果为 0；`TB_BALANCE_REGISTER` 无该列时改为断言"记录存在且金额/机构与原批次一致"<br>3. 两表分类字段与实体属性一一对应：`BUSI_BATCH_NO`→`busiBatchNo`、`ASSET_INDUSTRY`→`assetIndustry`（锚点 [BusiRegister.java L431-L473](file:///d:/code/QJ/BEMP5.0DEV/served/tk/job-as/src/main/java/com/hundsun/bemp/tk/job/dao/acctbusi/entity/BusiRegister.java#L431-L473)、[BalanceRegister.java L624-L652](file:///d:/code/QJ/BEMP5.0DEV/served/pc/acct-as/src/main/java/com/hundsun/bemp/pc/acct/dao/acctbusi/entity/BalanceRegister.java#L624-L652)，两表均无 `BUSI_NO` 列）<br>4. 登记簿机构、金额与批次信息一致，未因取消分类改变借方/贷方配对 | 数据库查询 | 需专项数据 |
| TC-MARKET-PRB-009 | 代码审查-分类有值时映射规则保持不变 | P1 | 源代码已同步 | 1. Read [POPC050101MessageConverter.java L2465-L2475](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L2465-L2475)<br>2. 核对三个分支赋值 | 1. `"1".equals(i9type)` 赋 `"1"`<br>2. `"2".equals(i9type)` 赋 `"3"`<br>3. `"3".equals(i9type)` 赋 `"2"`<br>4. `"00408001".equals(jsonObject.get("prodNo"))` 强置 `"3"` 的分支保留<br>5. 上述四段未被本次改造删除或改写 | 代码审查 | 独立可执行 |
| TC-MARKET-PRB-010 | 存量批次（分类有值）首期记账报文仍上送 servClassification | P2 | 1. 存在 `asset_industry` 有值（1/2/3）的 BT02+00101004 存量批次（Q-04 保留原值）<br>2. 可抓取核心 POPC050101 请求报文 | 1. 对该批次发起首期记账<br>2. 抓取 2112 交易码 POPC050101 请求 XML<br>3. 读取 `servClassification` 节点文本<br>4. 对照批次明细 `asset_industry` 实际值 | 1. 报文存在 `servClassification` 节点<br>2. 明细分类=1 时节点文本为 `1`；明细分类=2 时节点文本为 `3`；明细分类=3 时节点文本为 `2`（按批次实际值断言对应一条，不跨值推断）<br>3. 报文其他必填节点（payAmt、discountPrcsType、inAcctBranch 等）与改造前报文一致 | 接口测试 | 需专项数据（联调环境） |

## 6. 三、回归：不得误伤其他业务（6 条）

| 编号 | 标题 | 优先级 | 前置条件 | 测试步骤 | 预期结果 | 测试方式 | 可执行性 |
|---|---|---|---|---|---|---|---|
| TC-MARKET-PRB-011 | 正回购（BT02+CRD02）不受本次改动影响（页面入口口径以实测为准） | P0 | 1. `bm.valuate.is_open_i9=1`<br>2. 存在 BT02+CRD02 质押式正回购、状态允许进入成交页的批次<br>3. **口径说明：实测正回购"修改"进入 quoteSaleChange（接口 func_findSaleBatchById），不经 quoteRebuyChange；因此断言以"正回购页面行为与改造前一致"为准，不引用 quoteRebuyChain 的 L1520/L1524 锚点** | 1. 对话报价列表选中正回购批次<br>2. 进入实际打开的成交/修改页面（据实测为 quoteSaleChange）<br>3. 读取工具栏与明细表头<br>4. 如页面存在"设置资产分类"入口则点击<br>5. 附加代码审查：Read [quoteRebuyChange.vue L755-L760](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L755-L760) 代入 trDir='CRD02' | 1. 正回购实际页面未因本次改造出现入口缺失或报错（与改造前截图/行为一致）<br>2. 若走 quoteSaleChange，该文件本次零改动（git 无差异）<br>3. 代码审查：`isPledgeReverseRepoBatch` 在 `trDir='CRD02'` 时返回 false，不会隐藏任何列<br>4. 结论表述为"正回购未被误伤"，不强行断言其页面必含资产分类按钮（页面归属由产品现状决定） | Playwright（辅以代码审查） | 需专项数据 |
| TC-MARKET-PRB-012 | BT01 转贴现买入首期记账-分类为空仍被拦截 | P0 | 1. `bm.valuate.is_open_i9=1`<br>2. 存在 BT01 转贴现买入已成交、待首期记账且明细 `asset_industry` 为空的批次 | 1. 进入回购/买入记账页面选中该批次<br>2. 点击查询分录<br>3. 观察提示信息<br>4. 复核代码条件 | 1. 分录查询被拦截，提示文案为"资产分类不能为空"（锚点 [L591-L594](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/be/market/atom/quote/rebuy/impl/HnnxBankRebuyAcctAtomImpl.java#L591-L594)）<br>2. 记账未发起，批次保持未记账、可重试<br>3. 代码校验条件仍为 `BillConst.LOGIC_YES.equals(value) && CpesDataTypeConstants.BUSI_TYPE_BT01.equals(rebuyBatchDto.getBusiType())`，未被加宽或删除 | Playwright（辅以代码审查） | 需专项数据 |
| TC-MARKET-PRB-013 | BT03 买断式回购成交页入口与列正常 | P1 | 1. `bm.valuate.is_open_i9=1`<br>2. 存在 BT03 买断式回购、状态允许进入成交页的批次 | 1. 选中 BT03 批次进入回购成交页<br>2. 读取工具栏与明细表头<br>3. 点击"设置资产分类"并保存分类=1 | 1. 工具栏显示"设置资产分类"按钮（判定 `bt!=='BT02'` 返回 false）<br>2. 明细表格显示"资产分类"列<br>3. 弹窗正常打开，保存成功并提示成功<br>4. 数据库 `TE_REBUY_BILL.ASSET_INDUSTRY` 对该批次明细更新为 `1` | Playwright | 需专项数据 |
| TC-MARKET-PRB-014 | 逾期转买断页按钮显示逻辑与改造前一致 | P1 | 1. `bm.valuate.is_open_i9=1`<br>2. 存在可进入逾期转买断页的批次（含系统内交易批次） | 1. 进入逾期转买断页（rebuyOverAccount）<br>2. 读取工具栏按钮及禁用态<br>3. 复核页面源码判定条件 | 1. "设置资产分类"按钮显示（条件仅 `openI9flag`）<br>2. 系统内交易批次（`isShowInner==='0'`）该按钮为 `disabled=true`，系统外批次可点击<br>3. 页面未引入 `isPledgeReverseRepo` 判定，与改造前一致（锚点 [L47](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/be/market/quote/rebuy/rebuyOverAccount.vue#L47)）<br>4. 本页功能未出现本次需求相关新增提示 | Playwright | 需专项数据 |
| TC-MARKET-PRB-015 | 代码审查-另两处 servClassification 上送点未被改动 | P1 | 源代码已同步 | 1. Read [L1553](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L1553)（txAcountBoby）<br>2. Read [L2207](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L2207)（xtnztAcountBoby） | 1. L1553 仍为 `messageXmlBuilder.createElement("servClassification").addText(i9type);`（无判空，2111 直贴/系统外买断链路）<br>2. L2207 仍为无条件上送（2105 系统内转贴现链路）<br>3. 全文件 `createElement("servClassification")` 共 3 处，仅 L2558 一带被改造为判空 | 代码审查 | 独立可执行 |
| TC-MARKET-PRB-016 | 共用资产分类弹窗对其他业务仍可保存 | P1 | 1. `bm.valuate.is_open_i9=1`<br>2. 存在可设置分类的正回购或 BT03 批次 | 1. 在成交页点击"设置资产分类"<br>2. 选择分类=1 并保存<br>3. 观察接口响应与页面提示<br>4. 查询数据库明细分类 | 1. 弹窗打开，分类下拉可选项包含 1/2/3<br>2. 保存接口 `/be/market/quote/quoteManager/func_saveRebuyAssetIndustry` 返回成功码，无 404/405<br>3. 页面提示保存成功<br>4. 数据库对应明细 `ASSET_INDUSTRY` 更新为所选值 | Playwright | 需专项数据 |

## 7. 四、开关与边界（5 条）

| 编号 | 标题 | 优先级 | 前置条件 | 测试步骤 | 预期结果 | 测试方式 | 可执行性 |
|---|---|---|---|---|---|---|---|
| TC-MARKET-PRB-017 | i9 开启组-四类业务入口与列展示矩阵 | P2 | 1. `bm.valuate.is_open_i9=1`<br>2. 分别存在 BT02+CRD01、BT02+CRD02、BT01、BT03 可用批次 | 1. 依次打开四个批次成交页<br>2. 逐页记录"设置资产分类"按钮是否存在、资产分类列与账簿类型列是否可见<br>3. 汇总为展示矩阵 | 1. BT02+CRD01：按钮不存在、两列均不可见<br>2. BT02+CRD02：按钮存在、列按 `isNeedAssetIndustry`/`isNeedBookType` 展示<br>3. BT01：按钮与列按 i9 参数展示（本页行为不变）<br>4. BT03：按钮与列展示<br>5. 四页均无控制台 TypeError/ReferenceError/ChunkLoadError | Playwright | 需专项数据 |
| TC-MARKET-PRB-018 | i9 关闭组-全业务不展示分类入口且逆回购提交不受影响 | P1 | 1. `bm.valuate.is_open_i9=0`（`sessionStorage.isOpenI9='0'`）<br>2. 存在 BT02+CRD01 可用批次 | 1. 重新登录使参数生效<br>2. 打开逆回购成交页，读取工具栏与表头<br>3. 打开正回购/BT01/BT03 成交页做对照<br>4. 对逆回购批次计算利息并提交申请 | 1. 逆回购页无"设置资产分类"按钮、无资产分类列（`openI9flag=false`）<br>2. 正回购、BT01、BT03 页同样不展示该按钮与列<br>3. 逆回购提交成功，页面无资产分类相关提示<br>4. `TE_REBUY_BILL.ASSET_INDUSTRY` 保持空值 | Playwright | 需专项数据（参数切换） |
| TC-MARKET-PRB-019 | 存量有值/新增空值-展示口径正确 | P1 | 1. `bm.valuate.is_open_i9=1`<br>2. 存量批次 A：明细 `asset_industry=1`；新增批次 B：明细分类为空 | 1. 打开批次 A 的详情页，查看资产分类列单元格文本<br>2. 打开批次 B 的详情页，查看同一单元格文本<br>3. 检查单元格 DOM 文本与 title 属性 | 1. 批次 A 单元格文本等于字典组 `AssetIndustry` 中值 `1` 对应文案（渲染锚点 [L455-L459](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L455-L459) `getDictValueFromMap(..., 'AssetIndustry', ...)`）<br>2. 批次 B 单元格文本为空字符串，title 属性为空<br>3. 批次 B 单元格不含 `0`、不含"自动匹配"、不含错误码 | Playwright | 需专项数据 |
| TC-MARKET-PRB-020 | 审批页空值不出现"0/自动匹配" | P2 | 1. `bm.valuate.is_open_i9=1`<br>2. PRB-003 提交后批次处于待审批状态 | 1. 进入回购审批页，打开该批次审批详情<br>2. 读取票据明细资产分类列各行文本<br>3. 在页面文本中检索"自动匹配" | 1. 资产分类列存在（列显隐由 `obj.isNeedAssetIndustry` 覆盖为 false，取值来自参数 `bm.valuate.is_open_i9=1`，锚点 [L956-L960](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/be/market/quote/rebuy/quoteRebuyAudit.vue#L956-L960)、[RebuyApplyController L189-L190](file:///d:/code/QJ/BEMP5.0DEV/served/be/market-as/src/main/java/com/hundsun/bemp/be/market/controller/quote/rebuy/RebuyApplyController.java#L189-L190)）<br>2. 各行分类单元格文本为空字符串（`getDictValueFromMap` 空值渲染，锚点 [L714-L724](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/be/market/quote/rebuy/quoteRebuyAudit.vue#L714-L724)）<br>3. 页面文本不含"自动匹配"，分类列无 `0` 值<br>4. 审批操作可正常执行 | Playwright | 需专项数据 |
| TC-MARKET-PRB-021 | 导出/打印保留空列且不输出自动匹配 | P2 | 1. PRB-003 批次已完成审批<br>2. 导出模板可用 | 1. 在成交页点击"导出Excel"<br>2. 打开导出文件，定位资产分类列<br>3. 点击"打印票据"并查看打印预览 | 1. 导出文件存在资产分类列（明细字段 key=`assetIndustry`；列头文案取自导出模板 `BUY_BILL_INFO`，锚点 [RebuyApplyController L603](file:///d:/code/QJ/BEMP5.0DEV/served/be/market-as/src/main/java/com/hundsun/bemp/be/market/controller/quote/rebuy/RebuyApplyController.java#L603)、[L625](file:///d:/code/QJ/BEMP5.0DEV/served/be/market-as/src/main/java/com/hundsun/bemp/be/market/controller/quote/rebuy/RebuyApplyController.java#L625)，列头文案待确认 K-01），空值单元格为空<br>2. 文件中检索不到"自动匹配"文本<br>3. 打印预览资产分类列为空白<br>4. 导出/打印其他列数据与页面一致 | Playwright | 需专项数据（K-01 待确认） |

## 8. 五、异常与并发（6 条）

| 编号 | 标题 | 优先级 | 前置条件 | 测试步骤 | 预期结果 | 测试方式 | 可执行性 |
|---|---|---|---|---|---|---|---|
| TC-MARKET-PRB-022 | 取消提交确认弹窗-不落库且数据保留 | P1 | 1. 逆回购批次状态 QBS001，明细分类为空<br>2. 已记录提交前 `TE_REBUY_BILL` 与 `TE_REBUY_BATCH` 快照 | 1. 点击"提交申请"<br>2. 确认弹窗点击"取消"<br>3. 查询批次状态与明细更新时间<br>4. 比对提交前后快照 | 1. 弹窗关闭，页面无成功提示<br>2. 批次状态仍为 QBS001<br>3. 明细 `UPDATE_TIME`、`ASSET_INDUSTRY` 与提交前快照一致，无新增行<br>4. 页面已录入的票据与利息数据保留，可再次提交 | Playwright | 需专项数据 |
| TC-MARKET-PRB-023 | 重复点击提交-仅受理一次 | P1 | 1. 逆回购批次状态 QBS001，分类为空<br>2. 网络延迟可控（DevTools 限速可选） | 1. 连续点击"提交申请"3 次<br>2. 确认弹窗逐次确认<br>3. 查询该批次生成的申请记录数量<br>4. 查看页面提示 | 1. 后端仅受理 1 次提交，批次生成 1 条申请记录<br>2. 其余请求返回操作进行中/重复提交类提示（提示文案以现状批次锁实现为准，待确认项 K-02）<br>3. 批次状态仅迁移 1 次，不出现状态错乱<br>4. 无线程异常日志，无重复记账流水 | Playwright | 需专项数据 |
| TC-MARKET-PRB-024 | 核心拒绝时批次保留可重试状态并展示核心错误 | P1 | 1. 逆回购批次已提交、可首期记账、明细分类为空<br>2. 联调环境可注入核心失败响应或使用无效核心参数 | 1. 发起首期记账<br>2. 观察页面提示与错误码<br>3. 查询批次 `ACCT_STATUS`<br>4. 恢复核心正常后重新发起记账 | 1. 页面展示核心返回的错误码与错误信息<br>2. 批次 `ACCT_STATUS` 未置为记账成功，保持未记账/失败可重试<br>3. 系统未自动补填 `asset_industry` 伪造成功<br>4. 恢复后重新记账可成功，且分类仍为空 | 运行时测试 | 需跨模块操作（核心异常注入，不可自动执行） |
| TC-MARKET-PRB-025 | 代码审查-前后端判定口径与列显隐表达式一致且不误伤正回购 | P2 | 源代码已同步 | 1. Read [quoteRebuyChange.vue L755-L760](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L755-L760)<br>2. Read [HnnxRebuyApplyServiceImpl.java L288-L295](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/be/market/service/impl/quote/rebuy/HnnxRebuyApplyServiceImpl.java#L288-L295)<br>3. 代入四组入参推演：BT02+CRD01+00101004、BT02+CRD02、BT01、BT03<br>4. Read [quoteRebuyChange.vue L1516-L1525](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L1516-L1525) 列显隐赋值 | 1. 前端首个判定为 `this.bt !== 'BT02' || this.trDir !== 'CRD01'` 时返回 false<br>2. 前端第二个判定为 `!batch || !batch.prodNo || batch.prodNo === '00101004'`，即批次带回非 00101004 产品号时返回 false<br>3. 后端判定为 `BUSI_TYPE_BT02` 与 `ProductNoConstant.ZY_REBUY_PROD_NO` 双条件同时成立<br>4. 四组入参中仅 BT02+CRD01+00101004 命中；BT02+CRD02、BT01、BT03 均不命中<br>5. 后端未使用 busiType 单条件判定，未散落 `"00101004"` 字面量<br>6. 列显隐表达式为 `assetIndustryCol.hiddenCol = this.isPledgeReverseRepoBatch(obj) || obj.isNeedAssetIndustry != "1"`（L1520）、`bookTypeCol.hiddenCol = this.isPledgeReverseRepoBatch(obj) || obj.isNeedBookType != "1"`（L1524），两列均先判 `isPledgeReverseRepoBatch(obj)` | 代码审查 | 独立可执行 |
| TC-MARKET-PRB-026 | 空值不被自动填充-三表联动核对 | P1 | 1. PRB-006 记账成功<br>2. 具备数据库查询权限 | 1. 按批次定位三表分类字段：`TE_REBUY_BILL.BATCH_ID`、`TB_BUSI_REGISTER.BUSI_BATCH_NO`、`TB_BALANCE_REGISTER.BUSI_BATCH_NO`，查询各自 `ASSET_INDUSTRY`<br>2. 等待到期日口径推进后（或选择已到期对照批次）再次查询<br>3. 检索是否存在 `ASSET_INDUSTRY` 被写为 `0` 的记录 | 1. 三表该批次全部记录 `ASSET_INDUSTRY` 为空<br>2. 无记录被写入 `0`、`1`、`2`、`3` 中任一默认值<br>3. 与方案 Q-03"空值如实落库、不自动填充"一致<br>4. 未发现因分类缺失导致的空指针异常日志 | 数据库查询 | 需专项数据 |
| TC-MARKET-PRB-027 | 质押式逆回购逾期返售（00103004）分录查询与记账不被"资产分类不能为空"拦截 | P0 | 1. 已登录 hnnxbank 操作员账号<br>2. `bm.valuate.is_open_i9=1`<br>3. 存在 BT02+CRD01 已到期未记账的**逾期返售批次（prodNo=00103004，由到期处理生成，锚点 RebuyMatureApplyServiceImpl L691）**，其非预删除明细 `asset_industry` 为空 | 1. 进入到期记账页（rebuyDueAccount，分录接口 `/rebuyDueAccount/func_getDueAcctRecord`）选中该批次<br>2. 点击查询分录<br>3. 提交记账<br>4. Read [queryDueAcctRecord L396-L406](file:///d:/code/QJ/BEMP5.0DEV/served/be/market-as/src/main/java/com/hundsun/bemp/be/market/service/impl/quote/rebuy/RebuyAccountServiceImpl.java#L396-L406)、[queryDueOverAcctRecord L570-L595](file:///d:/code/QJ/BEMP5.0DEV/served/be/market-as/src/main/java/com/hundsun/bemp/be/market/service/impl/quote/rebuy/RebuyAccountServiceImpl.java#L570-L595) | 1. 分录查询返回成功，页面无"资产分类不能为空"提示<br>2. 记账提交成功，页面返回 retCode=`000000`<br>3. `queryDueAcctRecord` 方法体（L396-L406）不含 `getAssetIndustry()` 判空、不含"资产分类不能为空"异常抛出<br>4. 分类校验仅存在于 `queryDueOverAcctRecord`（L588-L595，i9 开启且明细分类为空时抛异常），该链路为逾期转买断（产品号 `MD_REBUY_MATURITY_OVER_PROD_NO="00103008"`，锚点 [ProductNoConstant L201](file:///d:/code/QJ/BEMP5.0DEV/served/api/cs/common-api/src/main/java/com/hundsun/bemp/bm/prod/common/ProductNoConstant.java#L201)）；逾期返售产品号为 `ZY_OVERDUE_SALE_BACK_PROD_NO="00103004"`（锚点 [L196](file:///d:/code/QJ/BEMP5.0DEV/served/api/cs/common-api/src/main/java/com/hundsun/bemp/bm/prod/common/ProductNoConstant.java#L196)），两链路互不影响 | 运行时测试（辅以代码审查） | 需专项数据 |

## 9. 用例统计

### 9.1 优先级分布

| 优先级 | 数量 | 用例编号 |
|---|---|---|
| P0 | 9 | PRB-001、002、003、006、007、008、011、012、027 |
| P1 | 13 | PRB-004、005、009、013、014、015、016、018、019、022、023、024、026 |
| P2 | 5 | PRB-010、017、020、021、025 |
| **合计** | **27** | — |

### 9.2 测试方式分布（按主测试方式）

| 测试方式 | 数量 | 用例编号 |
|---|---|---|
| Playwright | 15 | PRB-001、002、003、011、012、013、014、016、017、018、019、020、021、022、023 |
| 代码审查 | 5 | PRB-005、007、009、015、025 |
| 数据库查询 | 3 | PRB-004、008、026 |
| 运行时测试 | 3 | PRB-006、024、027 |
| 接口测试 | 1 | PRB-010 |
| **合计** | **27** | — |

### 9.3 可执行性分布

| 标注 | 数量 | 说明 |
|---|---|---|
| 独立可执行 | 5 | PRB-005、007、009、015、025（纯代码审读，无需登录与业务数据） |
| 需专项数据 | 21 | PRB-001、002、003、004、006、008、010、011、012、013、014、016、017、018、019、020、021、022、023、026、027（需预置 BT02+CRD01 / CRD02 / BT01 / BT03 / 逾期返售批次及分类空值数据；PRB-021 另含导出模板列名 K-01 待确认） |
| 需跨模块操作 | 1 | PRB-024（核心异常注入，不可自动执行） |
| 待确认 | 0 | 无（K-01 已并入 PRB-021 的"需专项数据"标注） |

## 10. 覆盖矩阵

| 覆盖范围 | 用例数 | 用例编号 |
|---|---|---|
| A 验收标准 1（不再设置且不强制校验） | 5 | PRB-001～005 |
| B 验收标准 2（核心记账成功） | 5 | PRB-006～010 |
| C 回归（不得误伤） | 6 | PRB-011～016 |
| D 开关与边界 | 5 | PRB-017～021 |
| E 异常与并发 | 6 | PRB-022～027 |
| **合计** | **27** | — |

需求点对照：

| 需求点 | 对应用例 |
|---|---|
| 成交页隐藏"设置资产分类"按钮 | PRB-001、017、018 |
| 成交页隐藏资产分类列、账簿类型列 | PRB-002、017、018 |
| 分类为空可提交、无"资产分类不能为空" | PRB-003、004、022、023 |
| 提交链路不回写分类/不联动 bookType | PRB-005、004 |
| 首期记账成功（分类为空） | PRB-006、008、026 |
| 报文 servClassification 空值缺省 | PRB-007 |
| 报文有值仍按 1→1、2→3、3→2 映射 | PRB-009、010 |
| 正回购 CRD02 不误伤 | PRB-011、025 |
| BT01 转贴现仍拦截"资产分类不能为空" | PRB-012 |
| BT03 买断式不误伤 | PRB-013、016 |
| 逾期转买断页保持现状 | PRB-014 |
| 逾期返售（00103004）链路无分类校验 | PRB-027 |
| 另两处报文上送点不改 | PRB-015 |
| i9 开关两组 | PRB-017、018 |
| 存量有值/空值展示 | PRB-019、020、021 |
| 核心拒绝可重试 | PRB-024 |
| 空值落库不自动填充 | PRB-026 |

## 11. 测试数据准备

| 数据项 | 要求 | 用途 |
|---|---|---|
| BT02+CRD01 批次（prodNo=00101004） | 状态 QBS001，明细≥2 张，`asset_industry` 为空，利息可计算 | PRB-001～004、018、022、023 |
| BT02+CRD01 存量批次 | 明细 `asset_industry=1`（另备 =2、=3 各一条） | PRB-010、019 |
| BT02+CRD02 正回购批次 | 状态允许进入成交页 | PRB-011、025 |
| BT01 转贴现买入批次 | 已成交待首期记账，明细 `asset_industry` 为空 | PRB-012 |
| BT03 买断式回购批次 | 状态允许进入成交页 | PRB-013、016 |
| 逾期转买断批次 | 可进入逾期转买断页（rebuyOverAccount），含系统内/系统外各一条 | PRB-014 |
| 逾期返售批次（prodNo=00103004） | BT02+CRD01 已到期未记账，明细 `asset_industry` 为空，可进入到期记账页（rebuyDueAccount） | PRB-027 |
| 参数 `bm.valuate.is_open_i9` | 可切换 1/0；切换后重新登录生效 | PRB-017、018 |
| 参数 `be.market.is_need_book_type` | 记录当前值作为列显隐基线 | PRB-011、017 |

关键字段造数步骤（PRB-001～006、027 前置，每项 ≤3 步）：

1. **利息**：成交页点击工具栏"计算利息"（[quoteRebuyChange.vue L34](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L34) `calcInterest()`），确认 `TE_REBUY_BATCH.FIRST_PAY_INTEREST` 非 0；批次已不可编辑时改选已计算利息的对照批次（该情形需数据工厂支持）。
2. **结算日**：将 `TE_REBUY_BATCH.FIRST_SETTLE_DT` 录为下一工作日（页面日期控件录入后保存），使 `FIRST_SETTLE_DT` 早于 `DUE_SETTLE_DT`。
3. **交易对手与额度**：在额度管理-同业授信为本次对手方新增/调增授信额度，覆盖票面总额 `TOTAL_AMT`，保存后回成交页重新校验通过。

> 状态类数据（QBS001 已接收、QBS090 已清算未记账、已到期未记账）若系统内无自然形成的批次，标注"需数据工厂支持"，须走既有交易流程或数据工厂生成，禁止直接 UPDATE `BATCH_STATUS`/`ACCT_STATUS`（会绕过状态机与记账流水）。

数据就绪校验 SQL（执行前）：

```sql
-- 1. 逆回购批次与明细
SELECT B.ID, B.BUSI_TYPE, B.PROD_NO, B.BATCH_STATUS, B.ACCT_STATUS,
       BL.BILL_NO, BL.ASSET_INDUSTRY, BL.BOOK_TYPE
  FROM TE_REBUY_BATCH B
  LEFT JOIN TE_REBUY_BILL BL ON BL.BATCH_ID = B.ID
 WHERE B.BUSI_TYPE = 'BT02'
   AND B.PROD_NO = '00101004'
 ORDER BY B.ID DESC;

-- 2. 首期记账落库核对（batchNo 取 TE_REBUY_BATCH.BATCH_NO；BusiRegister 亦可用 BUSI_BATCH_ID 核对）
SELECT ASSET_INDUSTRY, COUNT(*) FROM TB_BUSI_REGISTER
 WHERE BUSI_BATCH_NO = '{batchNo}' GROUP BY ASSET_INDUSTRY;
SELECT ASSET_INDUSTRY, COUNT(*) FROM TB_BALANCE_REGISTER
 WHERE BUSI_BATCH_NO = '{batchNo}' GROUP BY ASSET_INDUSTRY;
```

> 注：K-03 已关闭——`TB_BUSI_REGISTER` 与 `TB_BALANCE_REGISTER` 均以 `BUSI_BATCH_NO`（实体属性 `busiBatchNo`）定位批次，BusiRegister 另有 `BUSI_BATCH_ID`（实体属性 `busiBatchId`）；两表均无 `BUSI_NO` 列。

## 12. 断言锚点汇总

| 锚点 | 文件:行 | 断言内容 |
|---|---|---|
| 按钮隐藏 | [quoteRebuyChange.vue L37](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L37) | `v-if="openI9flag && isShowInner==='1' && !isPledgeReverseRepo"` |
| 计算属性 | [L664-L669](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L664-L669) | `isPledgeReverseRepo()` 委托 `isPledgeReverseRepoBatch(this.formItem)` |
| 判定函数 | [L755-L760](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L755-L760) | `bt!=='BT02' \|\| trDir!=='CRD01'` 返回 false；`!batch \|\| !batch.prodNo \|\| batch.prodNo==='00101004'` |
| 列隐藏 | [L1516-L1525](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/quoteRebuyChange.vue#L1516-L1525) | `assetIndustryCol.hiddenCol = isPledgeReverseRepoBatch(obj) \|\| obj.isNeedAssetIndustry != "1"`；`bookTypeCol` 同理 |
| 提交跳过 | [HnnxRebuyApplyServiceImpl L288-L295](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/be/market/service/impl/quote/rebuy/HnnxRebuyApplyServiceImpl.java#L288-L295) | BT02 + `ZY_REBUY_PROD_NO` 命中即 `return`，不调 `super` |
| 产品号常量 | [ProductNoConstant L86](file:///d:/code/QJ/BEMP5.0DEV/served/api/cs/common-api/src/main/java/com/hundsun/bemp/bm/prod/common/ProductNoConstant.java#L86) | `ZY_REBUY_PROD_NO = "00101004"` |
| 报文取值 | [POPC050101MessageConverter L2465](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L2465) | `i9type = acountBillList[0].getString("assetIndustry")` |
| 报文映射 | [L2466-L2475](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L2466-L2475) | 1→1、2→3、3→2；00408001 强置 3 |
| 报文判空 | [L2558-L2562](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L2558-L2562) | 非空才 `createElement("servClassification")` |
| 报文未改点 | [L1553](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L1553)、[L2207](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-adapter-as/src/main/java/com/hundsun/bemp/hnnxbank/adapter/msg/client/core/POPC050101MessageConverter.java#L2207) | 仍无条件上送 |
| BT01 校验 | [HnnxBankRebuyAcctAtomImpl L589-L595](file:///d:/code/QJ/BEMP5.0DEV/banks/ext-hnnxbank/hnnxbank-biz-as/src/main/java/com/hundsun/bemp/hnnxbank/biz/be/market/atom/quote/rebuy/impl/HnnxBankRebuyAcctAtomImpl.java#L589-L595) | 条件含 `BUSI_TYPE_BT01`，空值抛"资产分类不能为空" |
| 逾期转买断校验 | [RebuyAccountServiceImpl queryDueOverAcctRecord L570-L595](file:///d:/code/QJ/BEMP5.0DEV/served/be/market-as/src/main/java/com/hundsun/bemp/be/market/service/impl/quote/rebuy/RebuyAccountServiceImpl.java#L570-L595) | L588-L595 在 i9 开启时对空分类抛"资产分类不能为空"，仅作用于逾期转买断链路 |
| 逾期返售无校验 | [RebuyAccountServiceImpl queryDueAcctRecord L396-L406](file:///d:/code/QJ/BEMP5.0DEV/served/be/market-as/src/main/java/com/hundsun/bemp/be/market/service/impl/quote/rebuy/RebuyAccountServiceImpl.java#L396-L406) | 方法体无 `getAssetIndustry()` 判空，逾期返售（00103004）分录查询不因分类为空被拦截 |
| 逾期页按钮 | [rebuyOverAccount.vue L47](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/be/market/quote/rebuy/rebuyOverAccount.vue#L47) | `v-if="openI9flag" :disabled="isShowInner==='0'"` |
| 审批页列/渲染 | [quoteRebuyAudit.vue L956-L960](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/be/market/quote/rebuy/quoteRebuyAudit.vue#L956-L960)、[L714-L724](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/be/market/quote/rebuy/quoteRebuyAudit.vue#L714-L724) | 列按 `obj.isNeedAssetIndustry`（来源参数 `bm.valuate.is_open_i9`，见 [RebuyApplyController L189-L190](file:///d:/code/QJ/BEMP5.0DEV/served/be/market-as/src/main/java/com/hundsun/bemp/be/market/controller/quote/rebuy/RebuyApplyController.java#L189-L190)）；空值经字典 `AssetIndustry` 渲染为空文本 |
| 详情页列 | [rebuyDetail.vue L861-L864](file:///d:/code/QJ/BEMP5.0DEV/frontend/src/views/bizViews/banks/hnnxbank/be/market/quote/rebuy/rebuyDetail.vue#L861-L864) | 列按 `isNeedAssetIndustry` |

## 13. 待确认项

| 编号 | 事项 | 影响用例 | 处理 |
|---|---|---|---|
| K-01 | 导出/打印模板中资产分类列名与是否含该列 | PRB-021 | 执行前核对导出模板列定义，回填列名后断言 |
| K-02 | 重复提交时批次锁的提示文案 | PRB-023 | 首轮执行记录实际文案作为基线，后续按基线断言 |
| K-03 | `TB_BUSI_REGISTER`/`TB_BALANCE_REGISTER` 定位批次的业务编号字段名 | PRB-008、PRB-026 | 已关闭：字段为 `BUSI_BATCH_NO`（BusiRegister 另有 `BUSI_BATCH_ID`），两表无 `BUSI_NO`，SQL 已回填 |
| K-04 | 核心系统对 servClassification 节点缺省的受理性（方案 R-1） | PRB-006、PRB-007、PRB-010 | 联调阶段实测；若核心拒绝，按方案 R-3 回退并登记缺陷 |
| K-05 | 菜单"对话报价"实际层级与名称 | 全部 Playwright 用例 | 执行前页面巡检记录，回填菜单路径 |

## 14. 自校验结果

```
## 用例自校验结果（修订后复核）
- 统计一致性：通过（27 = P0 9 + P1 13 + P2 5；测试方式 Playwright 15 + 代码审查 5 + 数据库查询 3 + 运行时 3 + 接口 1 = 27；覆盖矩阵 27）
- 预期结果确定性：通过（PRB-002 已删除 `hiddenCol` 内部变量断言，仅保留可观测表头断言；PRB-003 状态改为对照批次状态码一致 + PRD 6.2 QBS010；PRB-001 仅断言按钮数量为 0；PRB-019 回填字典编码 `AssetIndustry`；PRB-021 列头文案标注 K-01 待确认）
- 编号规范性：通过（TC-MARKET-PRB-001～027 连续无跳号，新增用 PRB-027，与 test-index.json 已有 TC-MARKET-* 无冲突）
- 前置条件完整性：通过（参数键更正为 `bm.valuate.is_open_i9`；PRB-020 前置固定其值=1，与列显隐来源一致）
- 跨模块可执行性预标注：通过（PRB-024 降为 P1 并标"需跨模块操作·不可自动执行"，与 9.3 一致；PRB-021 统一为"需专项数据（K-01 待确认）"）
- SQL 字段与实体一致性：通过（登记簿 `BUSI_BATCH_NO`/`BUSI_BATCH_ID`、明细 `UPDATE_TIME`、批次 `BATCH_NO` 均已按实体与 Mapper 核实，无 `BUSI_NO`）
- 单一职责：通过（一条用例仅验证一个测试点；列显隐变量逻辑已从 Playwright 用例剥离至 PRB-025 代码审查）
- 自校验结论：可提交评审（严重=0、主要=0）
```

## 15. 修订记录

| 序 | PRB 编号 | 处理动作 |
|---|---|---|
| 1 | PRB-008、PRB-026 | 严重：SQL 定位字段由 `BUSI_NO` 更正为 `BUSI_BATCH_NO`（BusiRegister L431-L438 另有 `BUSI_BATCH_ID`；BalanceRegister L624 仅 `busiBatchNo`），并注明两表无 `BUSI_NO`；K-03 关闭 |
| 2 | PRB-020 | 严重：前置明确 `bm.valuate.is_open_i9=1`，"列存在"断言与 `isNeedAssetIndustry` 来源（RebuyApplyController L189-L190）一致 |
| 3 | PRB-002 | 严重：删除 `hiddenCol` 内部变量断言，仅保留"表头不出现资产分类/账簿类型"两条可观测断言；变量逻辑并入 PRB-025 第 6 条（文件+行号 L1520/L1524+表达式） |
| 4 | PRB-003 | 主要：状态断言由"审批链首节点状态"改为"与同类型正回购对照批次状态码一致（PRD 6.2 期望 QBS010 已申请待审批）" |
| 5 | PRB-024 | 主要：P0→P1，可执行性改为"需跨模块操作（核心异常注入，不可自动执行）"，与 9.3 一致 |
| 6 | PRB-001 | 主要：删除工具栏完整清单断言（含按权限渲染项），仅断言"设置资产分类"按钮数量为 0 |
| 7 | 第 11 节 | 主要：补利息/结算日/交易对手与额度 3 步可执行造数；状态类数据明确标注"需数据工厂支持"并禁止直接 UPDATE 状态字段 |
| 8 | PRB-019、PRB-021 | 主要：PRB-019 回填字典组 `AssetIndustry` 及渲染锚点；PRB-021 回填列定位 key=`assetIndustry` 与模板 `BUY_BILL_INFO`（L603/L625），列头文案保留 K-01 待确认 |
| 9 | PRB-027（新增） | 缺失场景：新增 P0"逾期返售（00103004）分录查询与记账不被资产分类为空拦截"，锚点 `queryDueAcctRecord` L396-L406 无校验、`queryDueOverAcctRecord` L570-L595 校验仅作用于逾期转买断 |
| 10 | PRB-013 | 次要：P0→P1 |
| 11 | PRB-017 | 次要：P1→P2（与 PRB-001/002/011/013 重复的矩阵式用例，保留一条并降级） |
| 12 | PRB-021 | 次要：可执行性由"需专项数据 + 待确认"统一为"需专项数据（K-01 待确认）"，9.3 待确认项归零 |
| 13 | 全文参数键 | 自查发现：`be.market.is_open_i9` 更正为实际键值 `bm.valuate.is_open_i9`（ValuateParam.java L56 / ParameterConstant.java L67） |
| 14 | PRB-022 | 自查发现：明细更新时间字段 `UPD_TM` 更正为 `UPDATE_TIME`（RebuyBillDao.xml L71） |
| 15 | 第 11 节 | 自查发现：逾期批次用途笔误 `PRD-014` 更正为 `PRB-014` |
| 16 | PRB-027 表述 | 口径核实：L588-L595 位于 `queryDueOverAcctRecord`（逾期转买断），产品号常量为 `MD_REBUY_MATURITY_OVER_PROD_NO="00103008"`；评审所述 00101005 实为 `MD_REBUY_PROD_NO`（买断式回购），用例按代码事实书写 |
| 17 | PRB-027 前置 | 复验意见：前置 product no 由 `00101004` 更正为 `00103004`（到期处理后 prodNo 置为逾期返售，锚点 RebuyMatureApplyServiceImpl L691），避免取不到批次导致 P0 不可执行 |
| 18 | PRB-027 分录入口 | 复验意见核对：`/rebuyDueAccount/func_getDueAcctRecord` 映射存在（RebuyAccountController L307），其调用 `queryDueAcctRecord`（L326），与用例断言一致，无需修改 |
