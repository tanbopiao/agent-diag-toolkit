"""回答可信度体检（TRUST-*）。"""

from ..engine import Rule, Suite

WP = "https://www.huodouai.com/whitepaper/answer-trust-diagnostic-package-20261125.html"

SUITE = Suite(
    name="answer_trust",
    title="回答可信度体检",
    whitepaper=WP,
    rules=[
        Rule(
            fid="TRUST-NO-CITATION-PROMPT", severity="high", scope="prompt",
            message="提示词没有要求回答附引用/出处",
            suggestion="系统提示词要求：事实型回答必须标注来源，无来源则说明。",
            kind="absence",
            good=[r"citation|引用|出处|来源|source|reference|标注"],
        ),
        Rule(
            fid="TRUST-SOURCE-NOT-PASSED", severity="medium", scope="code",
            message="检索/知识库结果没有传给模型——引用无从谈起",
            suggestion="把检索到的原文片段连同编号传入上下文，要求按编号引用。",
            kind="presence",
            bad=[r"(retriev|search|rag|knowledge|向量|检索|知识库)"],
            exclude=[r"context|messages|prompt|上下文|传入|sources|documents"],
        ),
        Rule(
            fid="TRUST-NO-ABSTAIN", severity="medium", scope="prompt",
            message="没有拒答机制——不知道也硬答",
            suggestion="提示词明确：资料不足时回答「不知道」并说明缺什么。",
            kind="absence",
            good=[r"不知道|拒答|abstain|cannot answer|无法回答|insufficient|我不知道|承认不知道"],
        ),
        Rule(
            fid="TRUST-NO-CONFIDENCE-GATE", severity="low", scope="code",
            message="没有置信门槛——低置信回答直出",
            suggestion="低置信走澄清追问或转人工，不直接给结论。",
            kind="absence",
            good=[r"confidence|置信|certainty|threshold|门槛|澄清|clarif"],
        ),
    ],
)
