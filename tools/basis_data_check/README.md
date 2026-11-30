# Basis Data Check

Basis Data Check 用于调查 Annualized Basis Distribution 中的可疑样本。它报告哪些样本命中本次阈值、各样本对应的真实合约和标的指数日线，以及 DataLake 和外部行情在哪些日期、标的与价格字段存在差异。

当前唯一支持的研究结果是 `AnnualizedBasisDistributionResult`。筛选、校验和交付语义见 [CONTRACT.md](CONTRACT.md)。独立工具边界见 [Tools catalog](../README.md)。

## Agent 操作流程

1. 将用户的自然语言请求整理为明确的 Case 参数和年化基差百分数阈值。
2. 从仓库根目录调用下方命令。工具运行 Case、筛选样本、获取并核对关联行情，完成后更新本地 `output/latest.json`。
3. 读取本次执行状态与结构化结果，报告样本数量、状态、具体差异和未核验原因。需要时开展独立补充调查。执行失败时依据本次诊断汇报，已有 Artifact 属于上一次完整执行。

## 从仓库根目录执行

使用仓库唯一的根 Poetry 项目、锁文件和 `.venv`。可选组仅决定是否将 AKShare 安装到同一个根环境。

```bash
poetry install --with basis-data-check
poetry run python -m tools.basis_data_check.main --help
poetry run python -m tools.basis_data_check.main --product IM --price-type close --start-date 2024-09-02 --end-date 2024-11-01 --min-dte 4 --max-dte 30 --above-pct 30
```

使用 `--below-pct=-50` 检查严格低于 −50% 的样本。可以只传一侧，或者同时传入 `--below-pct=-50 --above-pct 30` 检查两侧。日期、DTE、品种和价格口径的默认行为沿用 Case。

成功时标准输出给出一行 JSON，包含实际窗口、筛选前样本数、命中数、三态计数与 Artifact 路径。打开 `tools/basis_data_check/output/latest.json` 可查看原始行情、具体字段差异及未核验原因。退出码 `0` 表示完整交付，`1` 表示本次执行失败，`130` 表示中断。失败诊断输出到标准错误。

定向测试从仓库根目录运行 `poetry run python -m pytest -q tools/basis_data_check/tests/test_basis_data_check.py`。

## 文件布局

| 路径 | 职责 |
| --- | --- |
| `main.py` | 独立入口、命令行参数、Pipeline 编排与执行摘要 |
| `models.py` | 工具内部输入、样本、行情与判定结构 |
| `result_adapters/annualized_basis_distribution.py` | 执行已知 Case，解析结果与样本引用，筛选并保留研究上下文 |
| `query.py` | 关联样本与目标行情，生成查询条件并对请求去重 |
| `source_adapters/data_lake.py` | 读取两个 Dataset 的公开日线导出，提取目标原始记录 |
| `source_adapters/akshare.py` | 调用 AKShare、映射查询和行情身份、记录来源与目标原始记录 |
| `normalize.py` | 将两源行情转换为可比较的身份、日期与数值 |
| `compare.py` | 确定性字段比较、研究价格关联核对与状态汇总 |
| `artifact.py` | 构造并原子替换最新完整 Artifact |
| `tests/` | 工具定向验收 |
| `output/latest.json` | Git 忽略的本地运行产物 |

## 当前状态

工具可通过根环境运行。接口映射、来源实查边界和价格比较规则见 [CONTRACT.md](CONTRACT.md)。
