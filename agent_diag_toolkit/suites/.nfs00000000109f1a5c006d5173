"""性能稳定性体检（ST-*）。"""

from ..engine import Rule, Suite

WP = "https://www.huodouai.com/whitepaper/latency-stability-diagnostic-package-20261125.html"

SUITE = Suite(
    name="latency",
    title="性能稳定性体检",
    whitepaper=WP,
    rules=[
        Rule(
            fid="ST-NO-TIMEOUT", severity="high", scope="code",
            message="模型 API 调用没设超时——卡死的连接永远占住工人",
            suggestion="所有模型/HTTP 调用显式设 timeout。",
            kind="presence",
            bad=[r"(completions\.create|messages\.create|requests\.(get|post)|httpx\.(get|post)|ChatCompletion\.create)"],
            exclude=[r"timeout"],
        ),
        Rule(
            fid="ST-NO-RETRY-BACKOFF", severity="medium", scope="code",
            message="对 429/5xx 瞬时错误没有有界重试退避",
            suggestion="瞬时错误加有界重试＋指数退避（带 jitter）。",
            kind="absence",
            good=[r"backoff|retry|重试|tenacity|exponential|退避"],
        ),
        Rule(
            fid="ST-NO-CONCURRENCY-LIMIT", severity="medium", scope="code",
            message="没有信号量/连接池上限——尖峰变限流风暴",
            suggestion="加并发上限（信号量/连接池/队列深度）。",
            kind="absence",
            good=[r"Semaphore|BoundedSemaphore|max_workers|pool_size|连接池|并发上限|semaphore"],
        ),
        Rule(
            fid="ST-NO-METRICS", severity="medium", scope="code",
            message="没有延迟/错误率指标——劣化不可见",
            suggestion="补 p50/p95/p99 延迟与错误率指标，接监控。",
            kind="absence",
            good=[r"p95|p99|latency|histogram|prometheus|metrics|指标|延迟统计|opentelemetry|otel"],
        ),
        Rule(
            fid="ST-NO-HEALTH-CHECK", severity="low", scope="code",
            message="没有就绪探针，负载均衡/编排器无从判断",
            suggestion="加 /healthz 或 /ready 就绪探针。",
            kind="absence",
            good=[r"healthz|health_check|/ready|readiness|liveness|就绪探针|健康检查"],
        ),
        Rule(
            fid="ST-NO-QUEUE", severity="low", scope="code",
            message="长任务跑在请求周期里，没有后台队列",
            suggestion="长任务挪进后台队列（celery/rq/任务表），请求立即返回任务号。",
            kind="absence",
            good=[r"celery|rq|queue|任务队列|background|asyncio\.create_task|threading\.Thread"],
        ),
    ],
)
