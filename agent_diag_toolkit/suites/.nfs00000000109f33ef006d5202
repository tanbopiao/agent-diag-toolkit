"""SOP 文档库体检（SOP-*）。扫 SOP/流程文档的版本冲突、元数据、过期与覆盖缺口。"""

import os
import re
from datetime import datetime, timedelta

from ..engine import Finding, ProjectFile, Rule, Suite

WP = "https://www.huodouai.com/whitepaper/sop-retrieval-diagnostic-package-20261125.html"

_DOC_EXTS = {".md", ".txt", ".rst", ".html"}
_STALE_DAYS = 180


def _sop_files(files: list) -> list:
    return [f for f in files
            if os.path.splitext(f.relpath)[1].lower() in _DOC_EXTS
            and any(h in f.relpath.lower()
                    for h in ("sop", "sop", "流程", "手册", "playbook", "procedure", "runbook"))]


def _check(root: str, files: list) -> list:
    findings = []
    sops = _sop_files(files)
    # 版本冲突：同名流程（文件名去版本号后）存在多个不同版本号
    by_proc = {}
    for f in sops:
        name = os.path.splitext(os.path.basename(f.relpath))[0]
        proc = re.sub(r"[-_ ]?v?\d+(\.\d+)*$", "", name, flags=re.I)
        ver = re.search(r"v?(\d+(?:\.\d+)+)", name, flags=re.I)
        by_proc.setdefault(proc.lower(), []).append((ver.group(1) if ver else None, f.relpath))
    for proc, versions in by_proc.items():
        if len(versions) > 1:
            findings.append(Finding(
                id="SOP-VERSION-CONFLICT", severity="high", suite="",
                message=f"同一流程存在 {len(versions)} 个版本并存：{proc}（" +
                        "、".join(v[1] for v in versions) + "）",
                suggestion="只保留唯一生效版本，旧版归档并从检索源移除。"))

    # 元数据缺失与过期
    now = datetime.now()
    for f in sops:
        has_meta = re.search(r"(版本|version|生效|effective|更新|updated)[::]?\s*\S", f.text[:2000], re.I)
        if not has_meta:
            findings.append(Finding(
                id="SOP-META-MISSING", severity="medium", suite="",
                message=f"SOP 文档缺版本/生效日期元数据：{f.relpath}",
                suggestion="文档头部补「版本 / 生效日期 / 负责人」三件套。"))
            continue
        m = re.search(r"(20\d{2})[-/年](\d{1,2})", f.text[:3000])
        if m:
            try:
                updated = datetime(int(m.group(1)), int(m.group(2)), 1)
                if now - updated > timedelta(days=_STALE_DAYS):
                    findings.append(Finding(
                        id="SOP-STALE", severity="medium", suite="",
                        message=f"SOP 文档超过 {_STALE_DAYS} 天未更新：{f.relpath}",
                        suggestion="复核内容仍有效则更新日期，否则修订或下线。"))
            except ValueError:
                pass

    # 覆盖缺口：有 SOP 库但没有任何主题索引/目录
    if sops and not any("index" in f.relpath.lower() or "目录" in f.relpath or "README" in f.relpath
                        for f in files):
        findings.append(Finding(
            id="SOP-COVERAGE-GAP", severity="low", suite="",
            message="SOP 库没有主题索引/目录——覆盖缺口与检索入口都缺失",
            suggestion="建主题目录（README/index），每篇 SOP 挂主题标签。"))
    return findings


SUITE = Suite(
    name="sop_retrieval",
    title="SOP 文档库体检",
    whitepaper=WP,
    custom_check=_check,
    rules=[
        Rule(
            fid="SOP-RETRIEVAL-NO-INTEGRATION", severity="medium", scope="all",
            message="SOP 库没有接入检索——文档躺在目录里，AI 用不上",
            suggestion="把 SOP 库接入检索/RAG，回答流程类问题优先引用 SOP。",
            kind="absence",
            good=[r"rag|retriev|检索|向量|embedding|index|知识库"],
        ),
    ],
)
