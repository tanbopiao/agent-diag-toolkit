"""集成可靠性体检（IN-*）。管你依赖的第三方服务出问题时你扛不扛得住。"""

from ..engine import Rule, Suite

WP = "https://www.huodouai.com/whitepaper/integration-reliability-diagnostic-package-20261125.html"

_THIRD_PARTY = (r"requests\.(get|post)|httpx\.(get|post|client)|urllib|aiohttp|"
                r"(openai|anthropic|stripe|slack|sendgrid|twilio)")

SUITE = Suite(
    name="integration_reliability",
    title="集成可靠性体检",
    whitepaper=WP,
    rules=[
        Rule(
            fid="IN-NO-TIMEOUT", severity="high", scope="code",
            message="第三方服务调用没设超时——对方一卡你全线卡",
            suggestion="所有外部调用显式设 connect/read 超时。",
            kind="presence",
            bad=[_THIRD_PARTY],
            exclude=[r"timeout"],
        ),
        Rule(
            fid="IN-NO-RETRY-LIMIT", severity="high", scope="code",
            message="重试没有上限——对方故障时你无限重试放大故障",
            suggestion="重试设最大次数＋退避＋重试预算。",
            kind="presence",
            bad=[r"retry|重试"],
            exclude=[r"max_(retries|attempts)|retry_limit|budget|上限|times\s*[<=]|range\(\d"],
        ),
        Rule(
            fid="IN-NO-CIRCUIT-BREAKER", severity="medium", scope="code",
            message="没有熔断——对方持续故障时你持续撞墙",
            suggestion="加熔断器（连续失败 N 次即断开，半开探测恢复）。",
            kind="absence",
            good=[r"circuit|breaker|熔断|pybreaker|half.?open"],
        ),
        Rule(
            fid="IN-NO-FALLBACK", severity="medium", scope="code",
            message="没有降级路径——第三方挂了你也没有 Plan B",
            suggestion="关键依赖准备降级（备用供应商/缓存数据/功能降级提示）。",
            kind="absence",
            good=[r"fallback|降级|backup|备用|plan_b|degraded"],
        ),
        Rule(
            fid="IN-NO-IDEMPOTENCY", severity="high", scope="code",
            message="写操作没有幂等键——重试可能造成重复扣款/重复下单",
            suggestion="POST/支付类调用带幂等键（Idempotency-Key/客户端单号）。",
            kind="presence",
            bad=[r"""requests\.post|httpx\.post""",
                 r"""\.(charge|payment|order|payout|refund)s?\.create\("""],
            exclude=[r"idempoten|幂等|idempotency[_-]?key|client_?token|request_id|order_no"],
        ),
        Rule(
            fid="IN-NO-STATUS-MONITOR", severity="low", scope="code",
            message="没有依赖方状态监控——对方劣化你最后知道",
            suggestion="盯依赖方状态页/健康端点，异常即告警。",
            kind="absence",
            good=[r"status|health|监控|watchdog|heartbeat|状态页"],
        ),
    ],
)
