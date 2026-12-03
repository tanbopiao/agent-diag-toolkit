"""成本失控体检（COST-*）。"""

from ..engine import Rule, Suite

WP = "https://www.huodouai.com/whitepaper/cost-runaway-diagnostic-package-20261125.html"

SUITE = Suite(
    name="cost",
    title="成本失控体检",
    whitepaper=WP,
    rules=[
        Rule(
            fid="COST-NO-TRACKING", severity="high", scope="code",
            message="装了模型客户端，但每次调用的 token 用量没有存下来",
            suggestion="记录每次调用的 token 用量（API 返回的 usage 字段）并对应到业务。",
            kind="presence",
            bad=[r"(openai|anthropic|dashscope|zhipuai|ChatCompletion|completions\.create|messages\.create)"],
            exclude=[r"usage|token|prompt_tokens|completion_tokens|记账|用量"],
        ),
        Rule(
            fid="COST-NO-BUDGET", severity="medium", scope="code",
            message="没有任何花费上限或预算配置",
            suggestion="配置花费上限（日/月预算），超限告警或降级。",
            kind="absence",
            good=[r"budget|花费上限|预算|spend.?limit|cost.?limit|max_spend"],
        ),
        Rule(
            fid="COST-UNBOUNDED-RETRY", severity="high", scope="code",
            message="循环里调模型 API 又没有重试上限——业务一忙钱就烧穿",
            suggestion="循环内模型调用加最大重试次数与退避。",
            kind="presence",
            bad=[r"""while\s+True:(?s).{0,400}(completions\.create|messages\.create|chat|generate)""",
                 r"""for\s+\w+\s+in\s+(range|itertools\.count)(?s).{0,400}(completions\.create|messages\.create)"""],
            exclude=[r"max_(retries|attempts|retry)|retry_limit|重试上限|max_attempts"],
        ),
        Rule(
            fid="COST-NO-TOKEN-LIMIT", severity="medium", scope="code",
            message="调用没设 max_tokens 上限",
            suggestion="所有模型调用设 max_tokens 上限，防单次请求烧穿。",
            kind="presence",
            bad=[r"(completions\.create|messages\.create|ChatCompletion\.create)"],
            exclude=[r"max_tokens"],
        ),
        Rule(
            fid="COST-NO-CACHE", severity="low", scope="code",
            message="重复调用没有任何缓存",
            suggestion="相同请求加缓存（内存/磁盘/语义缓存），避免重复全额付费。",
            kind="absence",
            good=[r"cache|lru_cache|cached|缓存"],
        ),
        Rule(
            fid="COST-FLAGSHIP-ONLY", severity="medium", scope="code",
            message="硬编码昂贵旗舰模型、没有便宜的降级路径",
            suggestion="按任务分级选模型，八成场景用便宜模型，旗舰只留给难任务。",
            kind="presence",
            bad=[r"""["'](gpt-4o|gpt-4-turbo|gpt-4-32k|claude-3-opus|claude-opus|o1-preview|o1)["']"""],
            exclude=[r"fallback|降级|mini|haiku|lite|flash|cheap"],
        ),
    ],
)
