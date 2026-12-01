# Developer Tools

Developer Tools 面向仓库开发、研究核验与诊断，由各工具定义自己的执行与输出契约。
它们位于正式业务与交互模块之外，可以依赖明确授权的公开应用边界。依赖方向始终从工具指向公开接口。

工具从仓库根目录使用唯一的 Poetry 项目和根 `.venv`。配置遵循根 `.env` 和 `lab_config` 约定。
工具的独立脚本与正式 `lab` 命令及 Workbench Task / Run / Gate 各有独立入口。
仓库级边界见 [ARCHITECTURE.md](../ARCHITECTURE.md)，本地环境见 [DEVELOPMENT.md](../DEVELOPMENT.md)。

## Tool Catalog

| Tool | 用途 |
| --- | --- |
| [Basis Data Check](basis_data_check/README.md) | 定位年化基差研究中的命中样本，核验其对应的真实期货合约与标的指数日线。 |
