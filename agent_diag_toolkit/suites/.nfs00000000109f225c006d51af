"""检索质量体检（RQ-*）。"""

import os

from ..engine import Finding, ProjectFile, Rule, Suite

WP = "https://www.huodouai.com/whitepaper/retrieval-quality-diagnostic-package-20261125.html"

_GOLDEN_HINTS = (r"golden", r"eval.{0,10}(set|questions|queries)", r"测试问题",
                 r"评测集", r"标准问", r"qa_pairs", r"ground_truth")


def _check(root: str, files: list) -> list:
    findings = []
    # 索引为空：存在向量库/索引目录但没有任何数据文件
    index_hits = [f for f in files
                  if any(h in f.relpath.lower()
                         for h in ("index", "vector", "chroma", "faiss", "kb", "知识库"))]
    if index_hits:
        nonempty = [f for f in index_hits if len(f.text.strip()) > 10]
        if not nonempty:
            findings.append(Finding(
                id="RQ-EMPTY-INDEX", severity="high", suite="",
                message="检索索引/知识库目录存在但内容为空——检索必然不回",
                suggestion="重建索引并验证文档数；索引构建加最小文档数断言。"))
    return findings


SUITE = Suite(
    name="retrieval_quality",
    title="检索质量体检",
    whitepaper=WP,
    custom_check=_check,
    rules=[
        Rule(
            fid="RQ-NO-GOLDEN", severity="high", scope="all",
            message="没有黄金评测问题集——检索质量全凭感觉",
            suggestion="建 20–50 条真实用户问题的黄金集（问题＋应命中文档）。",
            kind="absence",
            good=_GOLDEN_HINTS,
        ),
        Rule(
            fid="RQ-COVERAGE-GAP", severity="medium", scope="all",
            message="黄金集没有按主题分桶标注——覆盖缺口不可见",
            suggestion="黄金集按主题/意图分桶，定期统计每桶命中率。",
            kind="presence",
            bad=[r"golden|eval_set|评测集|测试问题"],
            exclude=[r"topic|category|bucket|主题|分类|意图|intent"],
        ),
        Rule(
            fid="RQ-LOW-PRECISION", severity="low", scope="code",
            message="检索没有相似度阈值/重排——低精度结果直入上下文",
            suggestion="设相似度下限与重排（rerank），低于阈值走拒答或澄清。",
            kind="absence",
            good=[r"rerank|重排|threshold|阈值|score_cutoff|min_score|top_k"],
        ),
    ],
)
