# agent-diag-toolkit

智能体诊断工具包：11 件只读体检算子，一条命令给 AI 应用做体检，按稳定编号出分级报告。

> 白皮书与发布页：[诊断包全家桶白皮书](https://www.huodouai.com/whitepaper/diagnostic-family-whitepaper-20261125.html)（本仓库为该系列 11 篇诊断包白皮书的统一开源实现）

- **只读**：扫描不修改任何项目文件（`--plant` 探针除外，只写随机标记）。
- **零依赖**：纯 Python 标准库，Python 3.8+ 即可。
- **报告可外发**：只含文件名、计数、模式名和建议，不含密钥值与文件内容。
- **可验收**：`--compare` 按编号对比两次报告，高危 N→0 即验收通过。

## 安装

```bash
pip install agent-diag-toolkit
```

## 一条命令体检

```bash
# 全套体检
agent-diag run /path/to/your/agent/project

# 单件体检
agent-diag run /path/to/project --suite prompt_injection

# 复跑验收（对比上次报告，新高危时退出码 1）
agent-diag run /path/to/project --compare diag_reports/last_report.json
```

报告输出在 `diag_reports/diag_report.md`（另有 JSON 版）。

## 11 件体检算子

| 套件 | 对应白皮书 | 检查面 |
|---|---|---|
| `prompt_injection` | [提示注入与数据外泄体检](https://www.huodouai.com/whitepaper/prompt-injection-diagnostic-package-20261125.html) | 指令层级、未消毒拼接、外部内容直入、输出可执行、密钥进提示词、外发不过滤、日志脱敏、无限流 |
| `cost` | [成本失控体检](https://www.huodouai.com/whitepaper/cost-runaway-diagnostic-package-20261125.html) | 用量记账、预算控制、无上限重试、token 上限、缓存、模型选择 |
| `latency` | [性能稳定性体检](https://www.huodouai.com/whitepaper/latency-stability-diagnostic-package-20261125.html) | 无超时、无重试退避、无并发上限、无指标、无健康检查、无后台队列 |
| `memory_persistence` | [记忆存活性体检](https://www.huodouai.com/whitepaper/memory-persistence-diagnostic-package-20261125.html) | 持久性地图（家目录/工作目录/记忆目录）、磁盘余量、跨重启探针 |
| `retrieval_quality` | [检索质量体检](https://www.huodouai.com/whitepaper/retrieval-quality-diagnostic-package-20261125.html) | 黄金集缺失、覆盖缺口、索引为空 |
| `model_evaluation` | [模型效果评估体检](https://www.huodouai.com/whitepaper/model-evaluation-diagnostic-package-20261125.html) | 评测集、回归测试、幻觉检查、版本固定、人工评审、A/B |
| `agent_env` | [部署环境体检](https://www.huodouai.com/whitepaper/agent-env-diagnostic-package-20261125.html) | 硬编码密钥、无日志、明文传输、无用量记账、无版本管理 |
| `answer_trust` | [回答可信度体检](https://www.huodouai.com/whitepaper/answer-trust-diagnostic-package-20261125.html) | 引用要求、来源传递、拒答机制、置信门槛 |
| `integration_reliability` | [集成可靠性体检](https://www.huodouai.com/whitepaper/integration-reliability-diagnostic-package-20261125.html) | 无超时、重试无上限、无熔断、无降级、无幂等、无状态监控 |
| `sop_retrieval` | [SOP 文档库体检](https://www.huodouai.com/whitepaper/sop-retrieval-diagnostic-package-20261125.html) | 版本冲突、元数据缺失、文档过期、覆盖缺口 |
| `drift_watch`（`compare` 命令） | [漂移监测](https://www.huodouai.com/whitepaper/drift-watch-package-20261125.html) | 基线管理、重跑对比、报警退出码、基线保护 |

## 漂移监测（drift-watch）

体检报告是快照，修完不等于永远好。把一份报告存为基线，定时重跑对比：

```bash
# 存基线（只在无新高危时接受更新，报警不会重置基线）
agent-diag run /path/to/project --save-baseline baseline.json
agent-diag run /path/to/project --compare baseline.json --update-baseline baseline.json

# 定时任务里跑：出现新高危时退出码非零，可直接报警
agent-diag run /path/to/project --compare baseline.json
```

## 自检

```bash
python -m unittest discover -s tests -v
```

每个套件自带「坏样例必命中、好样例零高危」的自检用例，共 22 项断言以上。

## 铁规矩

检测永远只读、本地运行；报告永不包含密钥值与文件内容；动手修系统的永远是你，除非签了明确的合作协议。

## License

MIT

<!-- PORTAL:START (auto portal links, do not remove) -->

---

<p align="center">🧩 <a href="https://www.modelscope.cn/profile/zongyuanroot">魔搭 · ModelScope 作品页</a></p>
<!-- PORTAL:END -->
