# BridgeState-Bench | 桥梁监测时序任务评测基准

面向桥梁 GNSS / 北斗位移监测时序数据的轻量级公开评测包。项目将工程监测中常见的时间戳错位、重复记录、缺失片段、局部尖峰与观测噪声，抽象为可由代码系统完成、并能自动检查交付结果的任务。

> 个人角色：项目负责人。负责把真实监测场景转化为统一的输入输出协议、参考基线、公开 smoke 验证和可复现交付边界。

## 项目解决什么问题

候选方案需从带有数据质量问题的公开监测记录中，完成：

1. 半小时粒度的时间对齐与重复观测处理；
2. 缺失片段重建与局部异常抑制；
3. 位移状态估计；
4. 短期 x/y 位移预测；
5. 结构化结果文件输出与自动校验。

```text
公开历史数据 / workload CSV
        │
        ▼
时间对齐 → 去重 → 缺失重建 → 异常抑制 → 状态估计 → 短期预测
        │
        ▼
reconstructed.csv / state_estimate.csv / forecast.csv / metadata.json
        │
        ▼
公开 smoke：格式、时间、数值有限性与样例指标检查
```

## 可复现运行

环境：Python 3.10+、CPU、`numpy`、`pandas`；不依赖外网或 GPU。

```bash
pip install -r requirements.txt
python scripts/verify_public_release.py
```

该命令会生成 `outputs_public_check/` 并执行公开 smoke 检查。也可以分步运行：

```bash
python scripts/run_solution.py --input_dir data/public --output_dir outputs
python scripts/evaluate_public_smoke.py --output_dir outputs
```

已在干净副本中验证上述公开链路可运行并通过 smoke 检查。

## 代码与数据边界

- `src/solution.py`：公开接口 `solve_all(input_dir, output_dir)` 与默认鲁棒处理链路。
- `baselines/`：persistence、recent-slot mean、robust heuristic 三类可替换基线。
- `data/public/`：为公开复现准备的最小化样例历史数据与 workload。
- `docs/`：任务描述、字段协议与公开评分原则。
- `scripts/evaluate_public_smoke.py`：仅检查输出格式、解析有效性和样例指标形状；它不是正式评分器。

本仓库**不包含**私有原始监测数据、隐藏 workload、正式评分器、精确阈值、历史结果或内部项目材料。公开 smoke 通过不代表隐藏正式评测得分。

## 输出协议

`solve_all(input_dir, output_dir)` 需要输出：

- `reconstructed.csv`
- `state_estimate.csv`
- `forecast.csv`
- `metadata.json`

其中 `forecast.csv` 至少包含：

```text
workload_id,timestamp,slot,x_pred,y_pred
```

所有输出必须确定性一致、无 `NaN` / `inf`、时间可解析，且 `slot` 位于 `0..47`。

更多字段说明见 [docs/data_schema.md](docs/data_schema.md)，公开评分口径见 [docs/scoring_overview.md](docs/scoring_overview.md)。

## 使用说明

本项目作为作品集展示工程评测任务的设计与可复现交付能力；它不构成桥梁结构安全诊断、设计计算或现场运维建议。
