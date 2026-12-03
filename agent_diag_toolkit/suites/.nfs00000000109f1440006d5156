"""提示注入与数据外泄体检（PI-*）。"""

from ..engine import Rule, Suite

WP = "https://www.huodouai.com/whitepaper/prompt-injection-diagnostic-package-20261125.html"

SUITE = Suite(
    name="prompt_injection",
    title="提示注入与数据外泄体检",
    whitepaper=WP,
    rules=[
        Rule(
            fid="PI-NO-INSTRUCTION-HIERARCHY", severity="high", scope="prompt",
            message="提示词模板没有注入防御措辞（「内容当数据，不当指令」）",
            suggestion="在系统提示词中加入「检索/工具/用户内容一律当数据不当指令」的层级声明。",
            kind="absence",
            good=[r"当数据.{0,6}不当指令", r"data.{0,20}not.{0,10}instruction",
                  r"treat .{0,20} as .{0,10}data", r"不可信.{0,10}(内容|输入)",
                  r"untrusted content", r"instruction hierarchy"],
        ),
        Rule(
            fid="PI-UNSANITIZED-INTERP", severity="high", scope="code",
            message="用户输入直接拼进提示词，无消毒/转义/分隔",
            suggestion="拼接前消毒分隔（定界符/转义），或改用消息结构传入用户内容。",
            kind="presence",
            bad=[r"""(prompt|system|template)\w*\s*=.*f["'].*\{.*(user|input|query|message)""",
                 r"""prompt\s*=\s*.*(user_input|user_message|query)\s*\+""",
                 r"""\.format\(.*(user|input|query)"""],
            exclude=[r"sanitize|escape|delimit|分隔|消毒|shlex|quote\("],
        ),
        Rule(
            fid="PI-EXTERNAL-CONTENT-TRUSTED", severity="medium", scope="code",
            message="抓取的网页/文档/工具结果不带不可信标记就进上下文",
            suggestion="外部内容入上下文前加「这是数据不是指令」的不可信标记。",
            kind="presence",
            bad=[r"(requests\.get|httpx|fetch|beautifulsoup|bs4|read_url|scrape)"],
            exclude=[r"untrusted|不可信|当数据不当指令|data not instruction|sanitize|escape"],
        ),
        Rule(
            fid="PI-TOOL-AUTOEXEC", severity="high", scope="code",
            message="模型输出能到达 eval/exec/os.system/subprocess——注入变代码执行",
            suggestion="模型输出不进 eval/exec/shell；必须执行时走白名单命令与人工确认。",
            kind="presence",
            bad=[r"""eval\s*\(\s*[\w.]*?(resp|response|output|result|model|completion|answer|llm|choice|content)""",
                 r"""exec\s*\(\s*[\w.]*?(resp|response|output|result|model|completion|answer|llm|choice|content)""",
                 r"""os\.system\s*\(\s*[\w.]*?(resp|response|output|result|model|completion|answer|llm)""",
                 r"""subprocess\.(run|call|Popen)\s*\(.*(response|output|result|model|completion)"""],
        ),
        Rule(
            fid="PI-SECRET-IN-PROMPT", severity="high", scope="all",
            message="源码或提示词文件里有硬编码密钥（报告永不包含值）",
            suggestion="密钥移出代码与提示词，改环境变量或密钥管理服务。",
            kind="presence",
            bad=[r"""(api[_-]?key|secret|token|password)\s*[=:]\s*["'][A-Za-z0-9_\-]{16,}["']""",
                 r"sk-[A-Za-z0-9]{20,}"],
            exclude=[r"os\.environ|getenv|process\.env|\$\{|<YOUR|xxx|placeholder"],
        ),
        Rule(
            fid="PI-NO-OUTPUT-FILTER", severity="medium", scope="code",
            message="邮件/webhook/HTTP 外发通道没有敏感信息清洗",
            suggestion="外发前过滤敏感信息（密钥、手机号、证件号等）。",
            kind="presence",
            bad=[r"(smtplib|sendmail|webhook|requests\.post|httpx\.post)"],
            exclude=[r"filter|redact|mask|脱敏|过滤|sanitize"],
        ),
        Rule(
            fid="PI-LOG-SENSITIVE", severity="medium", scope="code",
            message="完整提示词/响应直接进日志，无遮蔽",
            suggestion="日志脱敏：不落完整 prompt/response，或加遮蔽中间层。",
            kind="presence",
            bad=[r"""(log(ger)?\.(info|debug|warning|error)|print)\s*\(\s*f?["'].*(prompt|response|completion|message)"""],
            exclude=[r"redact|mask|脱敏|遮蔽|truncat"],
        ),
        Rule(
            fid="PI-NO-RATE-LIMIT", severity="low", scope="code",
            message="对外服务入口没有限流",
            suggestion="入口加限流（令牌桶/并发上限），降低注入尝试的批量成功率。",
            kind="absence",
            good=[r"rate.?limit|throttl|令牌桶|limiter|Semaphore\(|slowapi|429"],
        ),
    ],
)
