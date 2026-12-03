"""套件注册表：11 件体检算子（drift_watch 以 compare 命令形式内置于引擎）。"""

from .prompt_injection import SUITE as PROMPT_INJECTION
from .cost import SUITE as COST
from .latency import SUITE as LATENCY
from .memory_persistence import SUITE as MEMORY_PERSISTENCE
from .retrieval_quality import SUITE as RETRIEVAL_QUALITY
from .model_evaluation import SUITE as MODEL_EVALUATION
from .agent_env import SUITE as AGENT_ENV
from .answer_trust import SUITE as ANSWER_TRUST
from .integration_reliability import SUITE as INTEGRATION_RELIABILITY
from .sop_retrieval import SUITE as SOP_RETRIEVAL

# 建议体检顺序（全家桶白皮书第四节）：先环境与记忆，再安全与成本，后质量与流程
ALL_SUITES = [
    AGENT_ENV,
    MEMORY_PERSISTENCE,
    PROMPT_INJECTION,
    COST,
    LATENCY,
    INTEGRATION_RELIABILITY,
    RETRIEVAL_QUALITY,
    ANSWER_TRUST,
    MODEL_EVALUATION,
    SOP_RETRIEVAL,
]

SUITES = {s.name: s for s in ALL_SUITES}
