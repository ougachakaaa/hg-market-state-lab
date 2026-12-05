# WP1 股指期权日线审计证据与 WP2 范围

当前结论见 [WP3 最终验收](#wp3-最终验收--2026-12-05)。

**Readiness verdict — Blocked by unresolved semantic decisions.** MO 正式 Export 覆盖 1,059 / 1,060 个交易日和 267,852 条合约日线。独立的中金所档案为全窗口提供 268,052 条合约日记录，成功 Export 的逐日合约集合全部吻合。唯一缺失日期的 200 条 MO 原始行情均已返回，但前收盘字段违反现行契约。IO 和 HO 同日也复现该冲突，HO 另有一例中金所和 Tushare 均报告正成交但开、高、低为空。

基线为 `2028f3c4893001271f253266d5fed6af05a6f5d1`，在 `feature/options-daily-hardening` 使用真实配置执行。数据单位为 product-day FetchUnit 和 contract-day Record。日期按 Asia/Shanghai。MO 起点 2022-07-22 取自证监会挂牌公告，2026-12-04 的实测行情和中金所档案均可用，系本轮固定截止日。历史阶段通过公开 Python service 执行；异常追加窗口也通过正式 CLI 复现。[复现说明](README.md) · [证监会 MO 挂牌公告](https://www.csrc.gov.cn/csrc/c100028/c4576490/content.shtml) · [中金所历史数据下载](http://www.cffex.com.cn/cn/lssjxz.html)

## 正式获取、重试与 Export

全部窗口的最终 `coverage(request)` 与该次 Export envelope 中的 coverage 相等。每日合约数统计仅取已成功的产品日。各日计数和各次失败列表由脚本记录于本地 `output/*.json`。

| 产品及请求窗口 | 目标 | 已成功 | 尝试 | 成功 | 失败 | 写入 | 导出 | 最终覆盖 | 日合约数最少／中位／最多 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| MO 2022-07-22 | 1 | 0 | 1 | 1 | 0 | 150 | 150 | 1/1 | 150/150/150 |
| MO 2022-07-22 至 2022-08-19 | 21 | 1 | 20 | 20 | 0 | 3,438 | 3,588 | 21/21 | 150/168/186 |
| MO 2022-07-22 至 2022-08-22 | 22 | 21 | 1 | 1 | 0 | 178 | 3,766 | 22/22 | 150/168/186 |
| MO 2023-01-01 至 2023-12-31 | 242 | 0 | 242 | 241 | 1 | 48,210 | 48,210 | 241/242 | 182/200/228 |
| MO 2022-07-22 至 2026-12-04 首次全窗口 | 1,060 | 263 | 797 | 793 | 4 | 215,168 | 267,144 | 1,056/1,060 | 150/258/382 |
| MO 同窗口重试 | 1,060 | 1,056 | 4 | 3 | 1 | 708 | 267,852 | **1,059/1,060** | **150/256/382** |
| IO 2019-12-23 至 2019-12-27 | 5 | 0 | 5 | 5 | 0 | 888 | 888 | 5/5 | 168/180/180 |
| HO 2022-12-19 至 2022-12-23 | 5 | 0 | 5 | 4 | 1 | 642 | 642 | 4/5 | 138/168/168 |
| IO 2024-09-27 至 2024-09-30 | 2 | 0 | 2 | 2 | 0 | 464 | 464 | 2/2 | 218/232/246 |
| HO 2024-09-27 至 2024-09-30 | 2 | 0 | 2 | 2 | 0 | 520 | 520 | 2/2 | 252/260/268 |
| HO 2022-12-20 重试 | 1 | 0 | 1 | 0 | 1 | 0 | 0 | 0/1 | — |
| IO、HO 2023-04-06 正式 CLI | 2 | 0 | 2 | 0 | 2 | 0 | 0 | 0/2 | — |

MO 最小值出现在 2022-07-22 和 2022-07-25，最大值出现在 2024-02-06、02-07、02-08 和 02-19。所有正式窗口的失败原因如下。

| 产品日 | 分类和证据 |
| --- | --- |
| MO、IO、HO 2023-04-06 | 三产品 `pre_close` 全为空。MO 200/200、HO 184/184、IO 242/242，其中 IO 的 4 条属于挂牌首日。现行规则分别拒绝 200、184、238 条，其中正成交 165、118、195 条。三个合约集合均与中金所相等，所核对的当日价格、成交金额、成交量和持仓量也相同。以 `MO2304-C-6000.CFX` 为例，Tushare 的前收盘为空，中金所上一交易日 2023-04-04 的收盘是 938.6。2023-04-06 当日零成交，收盘 938.6，前结算 947.4。此次重试复现缺失。 |
| HO 2022-12-20 | `HO2303-P-2800.CFX` 成交 6 手、成交额 11.436 万元，开、高、低在 Tushare 与中金所均为空。两个来源均返回完整的 150 条合约记录。正式 ensure 及单日重试都拒绝整日，未写入部分链。缺席成因未获证实。 |
| MO 2025-03-25、26、27 | 同一 `opt_daily` 批次出现一次请求超时，首次正式获取失败三个 unit。重试写入 708 条，各日 236 条，三个公开 Export 横截面均通过中金所对账。 |

独立异常样本见 [中金所 2023-04-04 XML](http://www.cffex.com.cn/sj/hqsj/rtj/202304/04/index.xml) · [中金所 2023-04-06 XML](http://www.cffex.com.cn/sj/hqsj/rtj/202304/06/index.xml) · [中金所 2022-12-20 XML](http://www.cffex.com.cn/sj/hqsj/rtj/202212/20/index.xml)。

Consumer smoke 使用公开 Python Export。MO 2026-12-04 的独立单日请求与全历史面板当天的 334 条一致。`MO2412-C-5200.CFX` 可在消费端选出 2023-12-18 至 2024-12-20 的 245 条序列。2025-09-19 expiry 可选出 243 个交易日、12,794 条记录。全窗口面板有 267,852 个唯一 contract-day keys，面板自身的 coverage 正确标明一个失败日。

## Source 与独立数据质量

- `opt_basic` 正式参数返回 4,000、4,000、2,812、0 四页。独立改变 `limit` 至 1,500，并按三个 `opt_code` 分区穷尽，合约集合与全所请求逐个相等。两接口的 `offset=0/7`、`limit=11/18` 重叠边界吻合。目录共 10,812 条，无重复身份、mapping 冲突或 lifecycle 校验失败，IO 4,990 条（已退市 4,724）、HO 2,366 条（2,202）、MO 3,456 条（3,122）。本快照没有未来挂牌记录，无法实证未来挂牌记录的来源行为。样本的 maturity 与 delist 日期相等，inclusive 生命周期边界及日期倒序另由本地测试覆盖。
- `opt_daily` 的单日与区间测试均使用 CFFEX。两个三日窗口返回 1,358 及 2,478 条。三个稀疏目标日 2026-11-25、12-01、12-04 的区间实际传回八个交易日，页大小 4,000、2,014、0。筛出目标日后，2,250 条与单日请求并集的合约日多重集完全相等，3,764 条属于范围内未选中的交易日。实测覆盖超过正式 4,000 行页长，未测供应商公布的 15,000 行单次极限。这批数据支持保留三日 batching，稀疏窗口仍有额外传输开销。
- 两份具体端点文档均未列出 `offset` / `limit` 为输入参数。这次实测确认它们在所测 CFFEX 请求有效。分页稳定性属于本次响应和独立核对的证据，持续完整性仍依赖每次来源及运行时证明。[Tushare opt_basic](https://tushare.pro/document/2?doc_id=158) · [Tushare opt_daily](https://tushare.pro/document/2?doc_id=159)
- 中金所 54 个月包覆盖全部 1,060 个 MO 交易日。逐日使用 `list_date <= d <= delist_date` 从 Tushare catalog 推导的身份集合与中金所相同，联合集合 3,456 个身份。正式 Export 的 1,059 个产品日再与月包独立对比，缺失日期之外无合约差集和重复 keys。这是对历史生命周期和逐日全集的验证。IO、HO 的全历史月包对账仍待完成。
- 中金所每日 XML 核对 16 个日期、22 个完整产品日横截面，共 4,886 条。18 个产品日、4,110 条来自正式 Export，其余四个失败产品日、776 条来自正式 Provider 的原始返回，单独标记。对代码、日期、OHLC、日结算价、成交量、成交额、持仓量的比较无差异。保留价格原精度，包括到期日结算价的小数位。中金所 XML 成交额除以 10,000 转为万元，成交量、持仓量以手核对。中金所 XML 的前结算字段有独立含义，前收盘例证使用上一交易日的收盘。2026-12-04 样本的 XML 没有独立到期日可比值。[中金所日统计单位](http://www.cffex.com.cn/cn/rtj.html) · [日统计原始成交额换算](http://www.cffex.com.cn/r/cms/www/default/js/mrhq.js)
- MO 挂牌首日 150 条行情均缺前收盘，其中 11 条为零成交，开、高、低为空且各有实际 daily row。2022-08-19 核到 40 条到期合约，样本 `MO2208-C-6200.CFX` 也覆盖前一日。大波动样本选用 2024-10-08。Tushare 指数收盘 6201.9854、涨幅 8.6385% 仅用于识别样本，独立行情证据来自当天中金所 XML。同到期月选中 `MO2410-C-6200.CFX`（近平值）、`MO2410-C-3950.CFX`（深度实值）及 `MO2410-P-3950.CFX`（深度虚值）。[挂牌日 XML](http://www.cffex.com.cn/sj/hqsj/rtj/202207/22/index.xml) · [到期日 XML](http://www.cffex.com.cn/sj/hqsj/rtj/202208/19/index.xml) · [大波动日 XML](http://www.cffex.com.cn/sj/hqsj/rtj/202410/08/index.xml)

## 性能基线

环境为 WSL2 x86-64、Python 3.13.15、i5-12490F、ext4，正式 Provider 限频配置 180 次/分钟。秒数为单次实测，MiB 指 1,048,576 字节。Metadata 和 Daily 列统计 Provider 日志的调用次数及累计耗时，包括空终止页。行数为实际退回的跨产品数据。完整历史首轮包括一次未成功发送的超时，532 次返回成功。隔离冷月另外完成一次 Calendar 调用，约 0.08 秒。

| 窗口 | Ensure 秒 | Metadata 次／秒 | Daily 次／秒 | Normalize 秒／条 | Validate 秒／条次 | 成功写入秒／条每秒 | 主库 MiB | Export 秒／条／进程峰值 MiB |
| --- | ---: | --- | --- | --- | --- | --- | ---: | --- |
| MO 冷单日 | 2.88 | 4 / 1.56 | 2 / 0.87 | 0.002 / 150 | 0.079 / 300 | 0.046 / 3,244 | 1.94 | 0.06 / 150 / 107 |
| MO 隔离冷月 | 13.28 | 4 / 1.39 | 16 / 10.39 | 0.045 / 3,766 | 0.190 / 7,532 | 0.759 / 4,964 | 4.84 | 0.22 / 3,766 / 122 |
| MO 2023 年 | 78.94 | 4 / 1.30 | 162 / 70.96 | 0.575 / 48,210 | 1.59 / 96,420 | 3.96 / 12,177 | 43.28 | 2.41 / 48,210 / 419 |
| MO 全窗口首轮 | 306.33 | 4 / 1.22 | 533 / 272.83 | 2.72 / 215,168 | 8.46 / 534,288 | 20.90 / 10,297 | 214.98 | 12.52 / 267,144 / 1,979 |
| MO 全窗口重试 | 28.56 | 4 / 1.87 | 4 / 2.12 | 0.008 / 708 | 9.95 / 535,704 | 0.144 / 4,927 | 221.46 | 13.00 / 267,852 / 1,827 |
| MO 热窗口 2023-04-07 至 2026-12-04 | 9.92 | 0 / 0 | 0 / 0 | — | 3.95 / 231,838 | — | 221.46 | 11.48 / 231,838 / 1,594 |

Normalize 测逐 unit 日行情转换和 Instrument 构造。Validate 统计完整性 checker 的调用，条次包含同一 Record 被多个检查阶段读取。成功写入包括 SQLite 单元事务，排除 pending、failed、外层写会话完整性检查。预取和写入有并行重叠，列耗时不可相加。未单独可靠拆分 metadata 归一化、SQLite 读取或 Python 分配耗时。Export RSS 每约 20ms 采样，包含进程起始驻留内存。全窗口重试的 Export 从约 377 MiB 起，采样到约 1,827 MiB。其后独立 coverage 仍需 11.53 秒。隔离冷热月的 warm ensure 为 0.196 秒，零 Provider 请求。

首轮远端行情耗时占主要部分。热缓存及最终 Export 的耗时与内存均值得作为后续性能预算依据。全窗口冷启动没有单独重复，首轮全窗口表项是从前序已成功的 263 个 unit 增量取得其余日期。

## Authority reconciliation 与字段评估

| 分类 | 核对结果 |
| --- | --- |
| No issue | 产品、标的、真实 Instrument、Record 和 FetchUnit 身份按既有契约。日行情逐 unit 比较全集、检查重复、验证字段、原子提交。历史 basis 在后续 catalog 变化时保留。公开 Python 与 CLI 委派、挂牌首日及零成交规则获得基线测试和实时样本支持。[Facts](../../datasets/tushare_equity_index_options/FACTS.md) · [Service](../../datasets/tushare_equity_index_options/SERVICE.md) |
| Authority drift，已本地复现 | `_source.exhaust` 把首个空终止页当作 catalog 穷尽证明。基线 `test_proven_empty_universe_retains_product_day` 让空 catalog、空日行情直接提交零行成功，fixture 的日期处于真实 IO 上市后。代码路径无法区分被截断或假空的 Source 与已证明的空全集；真实审计期间未出现这种假空响应。[Contract universe](../../datasets/tushare_equity_index_options/CONTRACT_UNIVERSE.md#1-catalog-证明与冻结) |
| Confirmed defect，已本地复现 | 无法解析的日行情代码若有未知大写前缀，如 `MALFORMED`，`DailySource.fetch` 可在没有归属证明时丢弃该行。本地沿用 formal runtime fixture，在合法 IO 横截面追加这一行，ensure 和 Export 仍给出成功且写入 8 条。现有测试覆盖合法产品前缀错误与小写无归属两类；真实样本未见此输入。[Contract universe](../../datasets/tushare_equity_index_options/CONTRACT_UNIVERSE.md#2-全部-active-contracts) |
| Confirmed Source / authority conflict | 日期和合约见上方失败证据。正式实现按现行要求拒绝数据。两种缺席需要分别决策，避免用同一规则解释整个市场日期的前收盘和一条有成交的 OHLC 缺失。[Facts](../../datasets/tushare_equity_index_options/FACTS.md) |
| Missing verification | IO、HO 全历史仍待正式验收。未验证目录的未来挂牌样本、供应商 15,000 行边界和后续分页排序稳定性。CFFEX 支持前收盘案例追溯，未核对所有历史 `pre_close` 值。 |
| Performance concern | 三日 batching 当前可用，稀疏目标有可测额外传输。多年的 read-only Export 已达到约 1.8 GiB RSS 和 13 秒。逐日 coverage、warm ensure 也读取并校验数据。 |
| Optional enhancement | 两个额外 metadata 字段均可取得且有明确来源语义。现有研究消费 smoke 仅使用当前 Export 字段。 |

`min_price_chg` 是最小价格波幅，10,812 条全部为 0.2，可服务报价、成交价格网格和滑点建模。结算价格应按自身口径处理。 `list_price` 是挂牌基准价，可作为首日基准或交易建模输入。10,812 条按挂牌年份分组无缺失、无非法数值，IO、HO、MO 的范围分别为 0.2–1290、0.2–684、0.2–2189.6。它与已有 `pre_close`、`pre_settle` 表达不同事实。未以中金所挂牌基准价公告独立核对全历史。建议在具体消费者需要时再决策。如果进入公开行字段，需评审 Export schema version。如果进入冻结 Instrument facts 且历史 basis 须具备新字段，需评审 Options persistence generation 与定向重建，现有成功快照没有这些字段。两种变更均由用户决定。[Tushare 合约字段](https://tushare.pro/document/2?doc_id=158)

## WP2 最小实施计划

权威规则已有足够信息指导 fail-closed 缺陷修复。当前事实契约与真实数据的两处冲突需要业务决策后再编码。WP1 保留了全部成功缓存和历史 basis，仅新增实验脚本及审计证据。基线的 Options runtime 与 CLI 范围测试 90 项通过、2 项选择跳过。交付检查中，实验工具、Options runtime 和直接相关 CLI 用例共 66 项通过，实验区 Ruff 检查和格式检查通过。

| 优先级及事项 | Owner 与建议范围 | 正确性、性能及回归风险 | 验收与决策 |
| --- | --- | --- | --- |
| P0，证明 catalog 完整，特别是空目录或截断 | Contract Universe、Options `_source.py` 和必要的 `_domain.py`。以实测的独立 `opt_code` 分区和分页校验结果设计证明，要求明确拒绝不充分证据；保留可证实的前上市空 unit。 | 误判会永久缓存缺失的整链；增加证明请求会增加冷 ensure 成本。风险在 old successful basis 与合法空窗口。 | fake Source 证明首个空页、受限页和独立分区矛盾时 fail closed；真数据验证仍可逐日对齐 CFFEX，并量化额外请求。遵循已有契约时无需先决策。 |
| P0，无法归属的日行情行 | Contract Universe、Facts、Options `DailySource.fetch`。只有可证实无关的行可排除，未知大写前缀的非法行按所属日期失败。 | 防止污染响应后仍提交成功。无需增加抓取请求；风险是错误扩大故障范围。 | 回归覆盖 `MALFORMED`、已知产品损坏、合法其他产品、其他日期以及未受影响产品日。已有契约足以实施。 |
| P0，三产品 2023-04-06 `pre_close` | Facts、Options `_domain.daily` 和相应 Export 读校验如需修改。先核实供应商能否补正。若仍缺失，由用户决定继续拒绝还是接受有证据的 nullable 语义。 | 解锁三个完整横截面。风险是影响依赖前收盘的研究以及读写校验不一致；现有 Export 已表达首日 None，扩大允许范围仍是语义变化。 | 使用失败日、前一交易日、普通有成交日及上市首日复验。选择接受时保留来源缺席，无需构造前收盘，且仍验证完整合约集合。**需用户决定 nullable 语义或接受缺日。** |
| P0，HO 2022-12-20 正成交但 OHLC 缺席 | Facts、Options `_domain.daily` 和相应 Export 读校验。先定位交易所记录口径，然后由用户决定哪种有证据的条件可允许缺席。 | 解锁 HO 的完整横截面。泛化为空值将掩盖真实数据缺损；性能影响预计可忽略。 | 原始行和独立当日记录可复验；普通正成交缺字段和非法数值仍需按契约失败。**需用户决定 nullable 语义或接受缺日。** |
| P1，超时恢复及失败上下文 | Options `_source.py`、Facts 及现有 Diagnostics 契约。优先增加批次 selector、分页 offset 和已知日期的安全诊断，评估仅在已确认可恢复超时时缩小读取范围。 | 让单批超时可定位，避免让重试掩盖不完整，并控制额外请求。 | 合成一次超时可明确定位；重跑只提交原来未成功的 unit。以 2025-03-25 至 27 的结果作真实回归样本。保留既有 Provider 与 Kernel 语义。 |
| P1，IO / HO 全历史验收及性能复测 | Options Public Service、Service 和现有实验。以各正式挂牌日开始，用月包复核。针对 Export 和 warm ensure 重测 RSS 和耗时，先定位 Options 投影和验证的实际占比。 | 找出 IO、HO 其余缺口；限制性能优化回归至历史完整性校验及 Export 字段、排序、快照一致性。 | 分产品提供 final Export coverage、全部失败及独立 contract-day 对账。重复测量并以本轮数据作基线；Kernel 级改动另需明确批准。 |
| P2，`min_price_chg`／`list_price` | Facts、Service 和 Options metadata mapping，等待实际消费需求。 | 新数据有建模价值，可能影响 schema、basis 相容性及重建成本。 | 先明确消费者、字段来源和跨年历史契约。**新增 canonical facts、Export 变更或 Options 缓存重建需用户批准。** |

可按 Options-local 方案推进 WP2，其他 Dataset 和 Shared Kernel 无已确认需改动事项。FetchUnit identity 与 strong completeness 继续适用。完成业务决策后先更新相应 Options authority，再改实现。

## WP3 最终验收 · 2026-12-05

**READY TO MERGE WITH NON-BLOCKING LIMITATIONS**。正式 Options runtime 实测版本为 `d656c8f26ddd39aee2d0bd4ad9215c6e9430d629`。WP3 变更限于验收工具、测试及证据。历史验收使用 WSL2 x86-64、Python 3.13.15 和已有 generation 3 Options/Calendar 缓存。Windows 本地的 generation 2 Options 库保留原文件，正式验收使用 WSL 缓存。

### 完整历史与独立全集

截止日均为 2026-12-04。初始列是已有 WP2 运行里 ensure 前的 coverage，按成功／缺失／待处理／失败顺序列出。最终列来自 WP3 的正式 Export 与随后独立 coverage，二者逐产品相等。合约数分布为每个交易日的最小值／中位数／最大值。完整逐日计数和差集由本地 JSON 留存。

| 产品 | 起日 | 请求交易日 | 初始 | 最终 | 覆盖率 | V3 记录及唯一键 | 每日合约数 |
| --- | --- | ---: | --- | --- | ---: | ---: | --- |
| IO | 2019-12-23 | 1,685 | 8 / 1,677 / 0 / 0 | 1,685 / 0 / 0 / 0 | 100% | 415,084 | 168 / 242 / 354 |
| HO | 2022-12-19 | 960 | 8 / 952 / 0 / 0 | 960 / 0 / 0 / 0 | 100% | 196,750 | 138 / 206 / 322 |
| MO | 2022-07-22 | 1,060 | 1,060 / 0 / 0 / 0 | 1,060 / 0 / 0 / 0 | 100% | 268,052 | 150 / 256 / 382 |

- IO 初始归档的运行标记为 `d99bad39ce17fa85f982dd57c8a5808b20d5c1de`，当次 ensure 补齐 1,677 日。HO 首次 WP2 全历史 ensure 返回存储操作错误，留下 77 成功、880 缺失、3 待处理，随后按同一窗口重试，补齐 883 日。现有证据只确定错误类型，未定位底层原因。MO 的 WP2 全窗口开始前已通过单日重试恢复 2023-04-06。WP3 最终三产品的失败日期清单均为空。
- WP3 从本地月包重做中金所逐日对账，IO / HO / MO 分别覆盖 85 / 49 / 54 个月包。Calendar 与中金所日期一致，双路径取得的当前 Catalog 生命周期集合与交易所逐日及全窗联合集合一致，正式 V3 Export 与交易所逐日集合一致。三产品均为零缺档、零 missing/unexpected contracts、零重复 contract-day keys，三份报告均为 `reconciliation_passed=true`。
- 内部只读 basis 盘点确认，IO / HO / MO 分别有 7 / 6 / 1,059 个旧 `exhausted=True` 成功单元和 1,678 / 954 / 1 个双路径证明单元。窗口内没有上市后零记录成功。旧 basis 继续按原冻结事实读取，其逐日覆盖已由独立档案验证。回归测试同时验证已有错误空 success 可按存储事实被读取，但上市后无记录必被审计检出。上市前合法空集合仍可通过该项检查。

### WP1 四个恢复日与抽样事实

| 日期 | 产品 | 正式 Export / 中金所 | 结果 |
| --- | --- | ---: | --- |
| 2023-04-06 | IO | 242 / 242 | 全部 `pre_close=None` |
| 2023-04-06 | HO | 184 / 184 | 全部 `pre_close=None` |
| 2023-04-06 | MO | 200 / 200 | 全部 `pre_close=None` |
| 2022-12-20 | HO | 150 / 150 | `HO2303-P-2800.CFX` 的 Open、High、Low 均为 `None`。Close 195.4，Settle 223.4，成交量 6 手，成交额 11.436 万元，持仓量 6 手。 |

2023-04-06 的三个产品在同一正式请求中 coverage 3/3，导出 626 条。WP1 原始 Provider 快照记录的价格缺席与 WP3 已提交事实一致。中金所前一交易日收盘只用于例证，既有空值原样导出。WP3 重跑每日 XML 比较，在 13 个日期、21 个产品日对齐 4,608 条正式 Export 记录。合约身份、日期、OHLC、Settle、Volume、Amount、Open Interest 无差异。该抽样与全历史合约身份对账各有独立证据。 [中金所 2023-04-06 XML](http://www.cffex.com.cn/sj/hqsj/rtj/202304/06/index.xml) · [中金所 2022-12-20 XML](http://www.cffex.com.cn/sj/hqsj/rtj/202212/20/index.xml)

### 接口、依据与消费者

- `coverage` 在稳定缓存下与三个全历史 Export 及三产品联合 Export 一致。隔离测试验证非法请求先于依赖或 Source I/O，且只读覆盖查询不创建缓存。联合实测的 coverage 和 export 均无 Provider 请求。
- `ensure` 在隔离冷单日、冷月成功写入目标横截面。三产品联合及三个历史窗口热请求均零 Provider 请求、零尝试、零写入。三产品隔离测试使 HO 的 Catalog 分区失败，IO 与 MO 成功且可导出。恢复后重试只写 HO，再次热调用复用三者。
- `export` 返回正式 `OptionsDailyExport`，Dataset 为 `tushare_equity_index_options`，View 为 `options_daily`，Schema 为 3。V3 类型、canonical facts 与单位、None/JSON null、唯一稳定排序、partial coverage 和 committed snapshot 均有定向测试。CLI 三个命令与联合请求的 Python coverage、ensure、完整 JSON 一致。
- 通过公开 namespace 消费全历史面板。三个产品均成功切出 245 条真实单合约历史、按 expiry 过滤出 242–243 个交易日，再独立请求截止日截面，分别匹配面板中的 266 / 164 / 334 条。strike/CALL/PUT 可在正式类型上筛选。三产品联合窗口的 144 条 Open 缺席行均可消费 Settle，并从依赖 Open 的样本滤除。依赖 Pre Close 的筛选明确排除该日全部缺席行。
- WP2 静态核对覆盖双路径分页、挂牌首日、故障隔离、nullable facts 的完整写读链与 V3 CLI 委派。定向消费者搜索未发现 Options V2 契约残留。Options SQLite 和 Calendar prerequisite 的既有边界保持有效。

### 性能与验证

耗时为本次单次实测，RSS 为独立进程 Export 采样峰值，SQLite 为 Options 主库大小。请求按 Calendar / Metadata / Daily 列出。全历史 Export 使用三个新读进程，热 ensure 在完成对账后另外测量。

| 场景 | Source 请求总数（分项） | Ensure 秒 | Export 秒 | RSS MiB | 记录 | SQLite MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MO 冷单日 | 17 (1 / 14 / 2) | 7.14 | 0.07 | 108.8 | 150 | 1.94 |
| MO 冷月 | 31 (1 / 14 / 16) | 16.96 | 0.28 | 126.4 | 3,766 | 4.84 |
| IO 全历史热 ensure／独立 Export | 0 (0 / 0 / 0) | 19.39 | 23.01 | 2,785.9 | 415,084 | 713.37 |
| HO 全历史热 ensure／独立 Export | 0 (0 / 0 / 0) | 8.87 | 12.23 | 1,356.5 | 196,750 | 713.37 |
| MO 全历史热 ensure／独立 Export | 0 (0 / 0 / 0) | 12.86 | 15.18 | 1,828.7 | 268,052 | 713.37 |

相比 WP1，两个隔离冷窗口均由 4 增至 14 次 Metadata 请求，Daily 请求次数相同。三产品独立全历史 Export 均完成，IO 约 2.72 GiB 的峰值是本轮最大实测驻留内存。无未解决的合并阻塞。HO 首次存储错误已由正常重试恢复。全历史价格逐字段对账仍限于所列 XML 样本，内存优化可独立评估。

Windows 根环境的 Options runtime、公开契约、DataLake CLI 与审计工具定向测试共 119 项通过。改动范围 Ruff 与格式检查通过。可复跑命令见 [WP3 验收命令](README.md#wp3-复跑)。
