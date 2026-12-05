# Options Daily audit tools

实验遵循 [DataLake Experiments](../../EXPERIMENTS.md)。正式数据行为见
[Options Dataset](../../datasets/tushare_equity_index_options/ARCHITECTURE.md)。
从仓库根目录用统一 Python 环境运行；正式 Source 调用沿用 Provider 配置。

```bash
audit=data_lake/experiments/options_daily_audit
start=2022-07-22
end=2022-08-22
out=$(mktemp -d)

poetry run python "$audit/history.py" --last-day "$end" --window MO "$start" "$end" \
  --isolated-root "$out/datasets" --output "$out/history.json"
poetry run python "$audit/source.py" --last-day "$end" --extra-day 20230406 \
  --output "$out/source.json"
poetry run python "$audit/archive.py" --product MO --start "$start" --end "$end" \
  --cache-dir "$out/archives" --output "$out/archive.json"
poetry run python "$audit/cffex.py" --history "$out/history.json" --output "$out/xml.json"
```

- `history.py` 执行正式 Ensure、Export 与 Coverage 并记录覆盖、诊断和性能。`--isolated-root`
  使用新目录容纳 Options 和 Calendar。省略该选项会使用正式 Dataset 缓存；
  `--export-only` 只读兼容缓存。热缓存复跑时，已有成功事实会影响采集和写入量。
- `source.py` 对照 Provider 请求形态和原始返回，不读 SQLite。
- `archive.py` 记录中金所月包来源及 SHA-256，核对 Calendar 与逐日合约全集。
  `--compare-export` 需要正式缓存中已准备的同范围 Options 和 Calendar。检查
  `reconciliation_passed` 及缺档、集合差异、重复键和覆盖诊断。
- `cffex.py` 使用交易所每日 XML 做字段抽样，区分前结算与前收盘。指定
  `--history` 可辅助定位失败日，原始 Source 行与正式 Export 的证据分开标记。

保持实验输出在 Git 之外。工具的离线测试可用
`poetry run pytest data_lake/experiments/options_daily_audit/test_audit_tools.py` 单独执行。
