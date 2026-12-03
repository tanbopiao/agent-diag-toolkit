"""统一扫描引擎：发现项、套件、报告、对比（漂移监测）。

设计纪律（沿用 constraint-runtime）：
- 只读：除 --plant 探针外不写任何被检项目文件；
- 报告永不包含密钥值与文件内容，只含文件名、计数、模式名和建议；
- 每条发现带稳定编号，compare 按编号对比，高危 N→0 即验收通过。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field, asdict
from typing import Callable, List, Optional

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}

# 扫描时跳过的目录
SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "node_modules", ".tox",
    "dist", "build", ".egg-info", ".mypy_cache", ".pytest_cache",
    "diag_reports", ".diag_baselines",
}

# 纳入扫描的扩展名（代码 + 配置 + 文档 + 提示词）
SCAN_EXTS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rb", ".sh",
    ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".env", ".txt",
    ".md", ".rst", ".prompt", ".j2", ".jinja", ".jinja2", ".tpl",
    ".html", ".css", ".sql",
}

MAX_FILE_BYTES = 2 * 1024 * 1024  # 单文件 2MB 上限
MAX_FILES = 5000


@dataclass
class Finding:
    """一条体检发现。id 稳定可对比；报告不含密钥值与文件内容。"""

    id: str
    severity: str  # high / medium / low / info
    suite: str
    message: str
    file: str = ""
    suggestion: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SuiteResult:
    suite: str
    title: str
    findings: List[Finding] = field(default_factory=list)


@dataclass
class ProjectFile:
    relpath: str
    text: str


def collect_files(root: str) -> List[ProjectFile]:
    """只读收集项目文件文本。跳过依赖目录、二进制与超大文件。"""
    files: List[ProjectFile] = []
    root = os.path.abspath(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
        for name in sorted(filenames):
            ext = os.path.splitext(name)[1].lower()
            if ext not in SCAN_EXTS:
                continue
            full = os.path.join(dirpath, name)
            try:
                if os.path.getsize(full) > MAX_FILE_BYTES:
                    continue
                with open(full, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                continue
            files.append(ProjectFile(relpath=os.path.relpath(full, root), text=text))
            if len(files) >= MAX_FILES:
                return files
    return files


@dataclass
class Rule:
    """一条检查规则。

    kind="absence": 项目中任何文件都不含任一 good 模式时报发现（缺机制）。
    kind="presence": 文件命中任一 bad 模式时报发现（坏味道），可带 exclude。
    """

    fid: str
    severity: str
    message: str
    suggestion: str
    kind: str  # "absence" | "presence"
    good: List[str] = field(default_factory=list)   # absence: 机制存在的证据模式
    bad: List[str] = field(default_factory=list)    # presence: 坏味道模式
    exclude: List[str] = field(default_factory=list)  # presence: 同文件出现则豁免
    scope: str = "code"  # code=代码与配置, prompt=提示词/文档, all


def _compile(patterns: List[str]) -> List[re.Pattern]:
    out = []
    for p in patterns:
        try:
            out.append(re.compile(p, re.IGNORECASE | re.MULTILINE))
        except re.error:
            out.append(re.compile(re.escape(p), re.IGNORECASE | re.MULTILINE))
    return out


def run_rule(rule: Rule, files: List[ProjectFile]) -> List[Finding]:
    scope_files = [f for f in files if _in_scope(rule.scope, f.relpath)]
    if rule.kind == "absence":
        goods = _compile(rule.good)
        for f in scope_files:
            if any(g.search(f.text) for g in goods):
                return []
        return [Finding(id=rule.fid, severity=rule.severity, suite="", message=rule.message,
                        suggestion=rule.suggestion)]
    # presence
    bads = _compile(rule.bad)
    excludes = _compile(rule.exclude)
    findings = []
    for f in scope_files:
        hits = [b for b in bads if b.search(f.text)]
        if not hits:
            continue
        if excludes and any(e.search(f.text) for e in excludes):
            continue
        findings.append(Finding(id=rule.fid, severity=rule.severity, suite="",
                                message=rule.message, file=f.relpath,
                                suggestion=rule.suggestion))
    return findings


def _in_scope(scope: str, relpath: str) -> bool:
    ext = os.path.splitext(relpath)[1].lower()
    if scope == "code":
        return ext in {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rb", ".sh",
                       ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".env"}
    if scope == "prompt":
        return ext in {".md", ".txt", ".rst", ".prompt", ".j2", ".jinja", ".jinja2",
                       ".tpl", ".yaml", ".yml", ".json", ".py", ".html"}
    return True


@dataclass
class Suite:
    name: str
    title: str
    whitepaper: str  # 官网白皮书页 URL
    rules: List[Rule] = field(default_factory=list)
    custom_check: Optional[Callable[[str, List[ProjectFile]], List[Finding]]] = None

    def run(self, root: str, files: Optional[List[ProjectFile]] = None) -> SuiteResult:
        if files is None:
            files = collect_files(root)
        findings: List[Finding] = []
        for rule in self.rules:
            for f in run_rule(rule, files):
                f.suite = self.name
                findings.append(f)
        if self.custom_check is not None:
            for f in self.custom_check(root, files):
                f.suite = self.name
                findings.append(f)
        findings.sort(key=lambda x: (SEVERITY_ORDER.get(x.severity, 9), x.id, x.file))
        return SuiteResult(suite=self.name, title=self.title, findings=findings)


@dataclass
class Report:
    root: str
    results: List[SuiteResult]

    @property
    def findings(self) -> List[Finding]:
        return [f for r in self.results for f in r.findings]

    def by_severity(self) -> dict:
        out = {"high": 0, "medium": 0, "low": 0, "info": 0}
        for f in self.findings:
            out[f.severity] = out.get(f.severity, 0) + 1
        return out

    def to_json(self) -> str:
        return json.dumps({
            "tool": "agent-diag-toolkit",
            "root": self.root,
            "summary": self.by_severity(),
            "results": [
                {"suite": r.suite, "title": r.title,
                 "findings": [f.to_dict() for f in r.findings]}
                for r in self.results
            ],
        }, ensure_ascii=False, indent=2)

    def to_markdown(self) -> str:
        sev = self.by_severity()
        lines = [
            "# 智能体体检报告",
            "",
            f"- 目标：`{self.root}`",
            f"- 汇总：🔴 高危 {sev.get('high', 0)} · 🟡 中危 {sev.get('medium', 0)}"
            f" · 🔵 低危 {sev.get('low', 0)} · ⚪ 信息 {sev.get('info', 0)}",
            "",
            "> 报告只含文件名、计数、模式名和建议，不含密钥值与文件内容。",
            "",
        ]
        for r in self.results:
            lines.append(f"## {r.title}（{r.suite}）— {len(r.findings)} 项发现")
            lines.append("")
            if not r.findings:
                lines.append("未发现问题。")
                lines.append("")
                continue
            for f in r.findings:
                icon = {"high": "🔴", "medium": "🟡", "low": "🔵", "info": "⚪"}.get(f.severity, "⚪")
                loc = f"（`{f.file}`）" if f.file else ""
                lines.append(f"- {icon} **{f.id}**{loc} — {f.message}")
                if f.suggestion:
                    lines.append(f"  - 建议：{f.suggestion}")
            lines.append("")
        lines.append("验收标准：高危 N→0（复跑加 `--compare 上次报告.json`）。")
        return "\n".join(lines)


# ---------- 漂移监测（drift-watch） ----------

def compare_reports(baseline: dict, current: dict) -> dict:
    """按编号对比两次报告：新增 / 已解决 / 严重度变化 / 持续。"""

    def index(rep: dict) -> dict:
        out = {}
        for r in rep.get("results", []):
            for f in r.get("findings", []):
                out[f["id"]] = f["severity"]
        return out

    base, cur = index(baseline), index(current)
    added = {k: v for k, v in cur.items() if k not in base}
    resolved = {k: v for k, v in base.items() if k not in cur}
    changed = {k: (base[k], v) for k, v in cur.items() if k in base and base[k] != v}
    persisting = {k: v for k, v in cur.items() if k in base and base[k] == v}
    new_high = [k for k, v in added.items() if v == "high"]
    return {
        "added": added, "resolved": resolved, "changed": changed,
        "persisting": persisting, "new_high": new_high,
        "has_new_high": bool(new_high),
    }


def load_baseline(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_baseline(path: str, report_json: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(report_json)
