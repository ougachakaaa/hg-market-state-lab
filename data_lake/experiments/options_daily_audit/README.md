# Options Daily WP1 审计

[审计证据和 WP2 实施范围](EVIDENCE.md)记录 2026-12-04 至 2026-12-05（Asia/Shanghai）的结果。实验遵循 [DataLake Experiments](../../EXPERIMENTS.md)，使用仓库根 Python 环境及正式 Tushare Provider。Provider 通过既有配置读取凭证。下面的命令从仓库根目录执行。

```bash
audit=data_lake/experiments/options_daily_audit
last=2026-12-04
mkdir -p "$audit/output"

# 正式服务逐窗口 ensure → export → coverage。按正常规则复用成功缓存。
.venv/bin/python "$audit/history.py" --last-day "$last" --output "$audit/output/history.json"

# 在重试前保留上条命令的记录，以区分瞬时失败和稳定缺口。
.venv/bin/python "$audit/history.py" --last-day "$last" --window MO 2022-07-22 "$last" \
  --output "$audit/output/mo-final.json"
.venv/bin/python "$audit/history.py" --last-day "$last" --window HO 2022-12-20 2022-12-20 \
  --output "$audit/output/ho-retry.json"

# 直接检查另一个受同日缺失影响的产品日集合及 CLI delegation。
.venv/bin/lab datalake ensure tushare_equity_index_options --product-codes IO HO \
  --start-date 2023-04-06 --end-date 2023-04-06
.venv/bin/lab datalake export tushare_equity_index_options --product-codes IO HO \
  --start-date 2023-04-06 --end-date 2023-04-06 --output "$audit/output/io-ho-april6.json"

# 同一正式 Provider 的请求方式和参数对照，不访问 SQLite。
.venv/bin/python "$audit/source.py" --last-day "$last" --extra-day 20221220 \
  --extra-day 20250325 --extra-day 20250326 --extra-day 20250327 \
  --output "$audit/output/source-final.json"

# 中金所月包和每日 XML 独立对账，先完成正式历史调用以准备 Calendar。
.venv/bin/python "$audit/archive.py" --start 2022-07-22 --end "$last" \
  --cache-dir "$audit/output/cffex-archives" --compare-export \
  --output "$audit/output/archive-final.json"
.venv/bin/python "$audit/cffex.py" --history "$audit/output/history.json" \
  --output "$audit/output/cffex-final.json"

# 热缓存及隔离冷月。冷月目录必须是新目录，重复实验使用不同名字。
.venv/bin/python "$audit/history.py" --last-day "$last" --window MO 2023-04-07 "$last" \
  --output "$audit/output/warm.json"
.venv/bin/python "$audit/history.py" --last-day "$last" --window MO 2022-07-22 2022-08-22 \
  --isolated-root "$audit/output/cold-month" --output "$audit/output/cold-month.json"

.venv/bin/python -m pytest -q "$audit/test_audit_tools.py" \
  data_lake/datasets/tushare_equity_index_options/tests/test_options_runtime.py \
  ui_cli/tests/test_datalake.py::test_coverage_constructs_semantic_range_and_accepts_incomplete \
  ui_cli/tests/test_datalake.py::test_ensure_exit_codes_and_failures \
  ui_cli/tests/test_datalake.py::test_export_delivers_wire_types_without_terminal_records
```

`history.py` 输出所有请求窗口的 accounting、失败清单、每日已验证合约数、阶段耗时与 Export 峰值内存抽样。该脚本在单独的命令进程中计时现有 normalization、checker 和 SQLite 成功写入方法。隔离方式使用既有 service composition seam 和各 Dataset 独占 SQLite。冷月与按顺序复用缓存的首月分开计量。基准运行使用固定历史截止日。重跑时，前序成功缓存和当时供应商响应会影响请求次数、写入数和耗时。

`archive.py` 保存下载来源与 SHA-256，并核对中金所档案日期、现行 catalog 生命周期推导结果及正式 Export 的逐日合约集合。`cffex.py` 将 XML 中的前结算与前收盘分开。失败日使用标明来源的 Tushare 原始行做独立对账，覆盖仍以正式 Export 为准。`output/` 中的 JSON、日志、归档和隔离 SQLite 均为本地运行证据。实际运行产生的正式 Options 与 Calendar 缓存由各 Dataset 按正常操作维护。

## WP2 全历史验收

沿用 WP1 的中金所月包缓存。验收运行逐产品使用公开 Options 服务执行
coverage → ensure → export → coverage，并记录热 ensure 的请求数和写入数。
当初始 Calendar 不完整时，coverage 记录 prerequisite error，随后由 ensure 准备同一窗口。
分开启动各产品的读进程可比较 Export 的独立 RSS 峰值。

```bash
audit=data_lake/experiments/options_daily_audit
last=2026-12-04
mkdir -p "$audit/output"
for item in 'IO 2019-12-23' 'HO 2022-12-19' 'MO 2022-07-22'; do
  read -r product start <<< "$item"
  .venv/bin/python "$audit/history.py" --last-day "$last" --window "$product" "$start" "$last" \
    --output "$audit/output/wp2-$product.json"
  .venv/bin/python "$audit/archive.py" --product "$product" --start "$start" --end "$last" \
    --cache-dir "$audit/output/cffex-archives" --compare-export \
    --output "$audit/output/wp2-archive-$product.json"
  .venv/bin/python "$audit/history.py" --last-day "$last" --window "$product" "$start" "$last" \
    --export-only --output "$audit/output/wp2-export-$product.json"
done
.venv/bin/python "$audit/cffex.py" --output "$audit/output/wp2-cffex.json"
```

按月归档核对 Calendar、当前 catalog 生命周期、已提交 Export 的逐日合约全集和唯一 keys。
每日 XML 样本单独核对价格、成交与持仓，记录两项 WP1 空值异常的当前公开 Export。
冷单日与冷月复测沿用 `history.py --isolated-root`，每次使用新的隔离目录。

## WP3 复跑

使用有兼容 Options 和 Calendar 缓存的 WSL checkout，从仓库根目录执行。若缓存尚未准备好，对相应窗口先运行上节的正式历史调用，保留初始 coverage 与 ensure 结果。下列命令为复用缓存的读回、独立对账、热 ensure、联合请求和隔离冷测。

```bash
audit=data_lake/experiments/options_daily_audit
ds=tushare_equity_index_options
last=2026-12-04
mkdir -p "$audit/output"
out=$(mktemp -d "$audit/output/wp3-XXXXXX")
for item in 'IO 2019-12-23' 'HO 2022-12-19' 'MO 2022-07-22'; do
  read -r product start <<< "$item"
  .venv/bin/python "$audit/history.py" --last-day "$last" --window "$product" "$start" "$last" \
    --export-only --output "$out/export-$product.json"
  .venv/bin/python "$audit/archive.py" --product "$product" --start "$start" --end "$last" \
    --cache-dir "$audit/output/cffex-archives" --compare-export --output "$out/archive-$product.json"
  time .venv/bin/lab datalake --log-level DEBUG ensure "$ds" --product-codes "$product" \
    --start-date "$start" --end-date "$last"
done
.venv/bin/python "$audit/cffex.py" --output "$out/cffex.json"

for op in coverage ensure export; do
  delivery=()
  if [[ "$op" == export ]]; then delivery=(--output "$out/combined-cli.json"); fi
  .venv/bin/lab datalake "$op" "$ds" --product-codes IO HO MO \
    --start-date 2023-04-06 --end-date 2023-04-06 "${delivery[@]}"
done
.venv/bin/lab datalake export "$ds" --product-codes HO \
  --start-date 2022-12-20 --end-date 2022-12-20 --output "$out/ho-dec20-cli.json"

for end in 2022-07-22 2022-08-22; do
  .venv/bin/python "$audit/history.py" --last-day "$last" --window MO 2022-07-22 "$end" \
    --isolated-root "$out/cold-$end-store" --output "$out/cold-$end.json"
done
```

验收时检查 history 的 `coverage_agrees`、覆盖计数和 V3 版本，以及 archive 的 `reconciliation_passed`。后者要求每个 Calendar 开市日都有交易所证据、Catalog 和正式 Export 无差集、正式覆盖完整、无重复键且上市后无缺记录日。部分归档、读取失败以及 Export 或 Catalog 失败均须核对报告内的具体原因。热 ensure 应记录零尝试和零写入，DEBUG 日志应无 Provider 请求。XML 样本必须标记为正式 Export 并逐项核对差异。
