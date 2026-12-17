---
name: agent-diag-toolkit
description: 11 项只读安全检查，发现项统一编号、可复测可追踪
---

# 智能体诊断工具包

当需要11 项只读安全检查，发现项统一编号、可复测可追踪相关能力时使用（智能体评测、智能体体检、安全检测、安全检查）。

## 用法

```bash
pip install agent-diag-toolkit
# 见 README 快速开始
```

```python
from agent_diag_toolkit.sentry_probe import Probe, JsonlSink, wrap_tools

probe = Probe(sinks=[JsonlSink("probe.jsonl")])
with probe.task("我的任务") as t:
    registry = wrap_tools(registry, probe)      # 工具层自动记 span
    probe.note_model_call(model="...")          # 模型层手动记 span
    ...
    t["verdict"] = "done"
```

详细接入手册见 `docs/agent-setup.md`。
