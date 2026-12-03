"""模型效果评估体检（EV-*）。"""

from ..engine import Rule, Suite

WP = "https://www.huodouai.com/whitepaper/model-evaluation-diagnostic-package-20261125.html"

SUITE = Suite(
    name="model_evaluation",
    title="模型效果评估体检",
    whitepaper=WP,
    rules=[
        Rule(
            fid="EV-NO-EVAL-SET", severity="high", scope="all",
            message="没有评测集——换模型/改提示词全靠手感",
            suggestion="建带标准答案的评测集，每次改动跑一遍。",
            kind="absence",
            good=[r"eval[_-]?(set|suite|cases|questions|dataset|set)", r"评测", r"benchmark",
                  r"test_set", r"评估集", r"golden"],
        ),
        Rule(
            fid="EV-NO-REGRESSION-TEST", severity="medium", scope="code",
            message="没有回归测试——改一处坏一片没人知道",
            suggestion="把历史 bad case 固化成回归用例，改动必跑。",
            kind="absence",
            good=[r"regression|回归|unittest|pytest|test_"],
        ),
        Rule(
            fid="EV-NO-HALLUCINATION-CHECK", severity="medium", scope="all",
            message="没有幻觉检查——编造答案直接出给用户",
            suggestion="对事实型回答加幻觉检查（引用核对/忠实度评估）。",
            kind="absence",
            good=[r"hallucin|幻觉|faithfulness|grounded|忠实|citation_check|事实核查"],
        ),
        Rule(
            fid="EV-NO-VERSION-PIN", severity="medium", scope="code",
            message="模型名未固定版本——供应商静默升级效果漂移",
            suggestion="模型名固定到具体版本号，升级走评测验收。",
            kind="presence",
            bad=[r"""model\s*[=:]\s*["'](gpt-[0-9a-z-]*|claude-[0-9a-z-]*|qwen[a-z0-9-]*|glm-[0-9a-z-]*)["']"""],
            exclude=[r"\d{4}|-0[0-9]{3}|latest|preview-\d|-\d{4}-\d{2}"],
        ),
        Rule(
            fid="EV-NO-HUMAN-REVIEW", severity="low", scope="all",
            message="没有人工评审环节——评测分数与真实体验脱节",
            suggestion="抽样人工评审（每周 N 条），校准自动评测。",
            kind="absence",
            good=[r"human.?review|人工评审|人工审核|annotation|标注|抽检"],
        ),
        Rule(
            fid="EV-NO-A-B", severity="low", scope="code",
            message="没有 A/B 对比——新版本好坏没有对照",
            suggestion="新旧版本并行跑同一评测集，出对比报告再切换。",
            kind="absence",
            good=[r"a/?b.?test|ab_test|对照|champion|challenger|灰度|canary"],
        ),
    ],
)
