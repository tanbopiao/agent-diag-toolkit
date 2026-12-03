"""部署环境体检（ENV-*）。"""

from ..engine import Rule, Suite

WP = "https://www.huodouai.com/whitepaper/agent-env-diagnostic-package-20261125.html"

SUITE = Suite(
    name="agent_env",
    title="部署环境体检",
    whitepaper=WP,
    rules=[
        Rule(
            fid="ENV-KEYS-HARDCODED", severity="high", scope="all",
            message="密钥硬编码在代码或配置里（报告永不包含值）",
            suggestion="密钥走环境变量或密钥管理服务，仓库加扫描防回流。",
            kind="presence",
            bad=[r"""(api[_-]?key|secret|token|password)\s*[=:]\s*["'][A-Za-z0-9_\-]{16,}["']""",
                 r"sk-[A-Za-z0-9]{20,}", r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"],
            exclude=[r"os\.environ|getenv|process\.env|\$\{|<YOUR|xxx|placeholder"],
        ),
        Rule(
            fid="ENV-OBS-NO-LOGGING", severity="medium", scope="code",
            message="没有任何日志——出问题无从排查",
            suggestion="接结构化日志（时间/级别/请求号），关键路径必落日志。",
            kind="absence",
            good=[r"logging|logger|log\.|日志|structlog|loguru"],
        ),
        Rule(
            fid="ENV-DATA-NON-HTTPS", severity="high", scope="code",
            message="存在 http:// 明文数据通道",
            suggestion="外部数据通道一律 HTTPS；内网也尽量 TLS。",
            kind="presence",
            bad=[r"""http://(?!localhost|127\.0\.0\.1|0\.0\.0\.0)"""],
        ),
        Rule(
            fid="ENV-COST-NO-TRACKING", severity="medium", scope="code",
            message="模型调用没有用量记账",
            suggestion="记录每次调用 token 用量并对应业务（同成本失控体检）。",
            kind="presence",
            bad=[r"(completions\.create|messages\.create|ChatCompletion\.create)"],
            exclude=[r"usage|token|记账|用量"],
        ),
        Rule(
            fid="ENV-VCS-NO-GIT", severity="low", scope="all",
            message="项目没有纳入版本管理（无 .git）",
            suggestion="git init 并推远端；配置与提示词改动可回溯。",
            kind="absence",
            good=[r"\.git"],
        ),
    ],
)
