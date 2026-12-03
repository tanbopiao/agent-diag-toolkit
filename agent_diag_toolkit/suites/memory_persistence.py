"""记忆存活性体检（MEM-*）。环境检查：家目录/工作目录/记忆目录的持久性与磁盘余量。

跨重启探针：--plant 播种随机标记（不含用户数据），--check 收获验证后即删。
"""

import os
import shutil
import uuid

from ..engine import Finding, ProjectFile, Suite

WP = "https://www.huodouai.com/whitepaper/memory-persistence-diagnostic-package-20261125.html"

# 常见易失路径特征
_VOLATILE_HINTS = ("/tmp", "/var/tmp", "/dev/shm", "temp", "tmp", "cache",
                   "ephemeral", "scratch", "sandbox")
_MEMDIR_HINTS = ("memory", "memories", "记忆", "recall", "sessions", "state",
                 "conversation", "chat_history")


def _is_volatile(path: str) -> bool:
    p = path.lower()
    return any(h in p for h in _VOLATILE_HINTS)


def _check(root: str, files: list) -> list:
    findings = []
    home = os.path.expanduser("~")
    cwd = os.path.abspath(root)

    if _is_volatile(home):
        findings.append(Finding(
            id="MEM-HOME-EPHEMERAL", severity="high", suite="",
            message=f"家目录疑似在易失卷上，重启即失：{home}",
            suggestion="把记忆与项目迁到持久卷；用 --plant/--check 探针实测。"))
    if _is_volatile(cwd):
        findings.append(Finding(
            id="MEM-CWD-EPHEMERAL", severity="high", suite="",
            message=f"工作目录疑似随实例销毁，项目文件全丢：{cwd}",
            suggestion="项目与状态迁到持久卷，并纳入版本管理。"))

    # 记忆目录：项目内名为 memory/sessions 等的目录落在易失路径
    for f in files:
        parts = f.relpath.lower().split(os.sep)
        if any(h in part for part in parts for h in _MEMDIR_HINTS):
            full = os.path.join(cwd, f.relpath)
            base = full
            for part in parts:
                if any(h in part for h in _MEMDIR_HINTS):
                    base = os.path.join(cwd, os.sep.join(parts[:parts.index(part) + 1]))
                    break
            if _is_volatile(base):
                findings.append(Finding(
                    id="MEM-MEMDIR-VOLATILE", severity="high", suite="",
                    message=f"AI 存记忆的目录落在会丢的卷上：{base}",
                    suggestion="记忆目录迁到持久卷；磁盘满时写入会静默失败，一并检查余量。"))
            break

    # 磁盘余量
    try:
        usage = shutil.disk_usage(cwd)
        free_pct = usage.free / usage.total * 100
        if free_pct < 10:
            findings.append(Finding(
                id="MEM-DISK-LOW", severity="medium", suite="",
                message=f"磁盘余量仅 {free_pct:.1f}%——AI 写记忆可能静默失败",
                suggestion="清理或扩容；写入失败要有显式报错而非静默。"))
    except OSError:
        pass
    return findings


def plant_probe(target_dirs: list) -> list:
    """播种跨重启探针：写随机标记文件，返回标记文件路径。不含任何用户数据。"""
    planted = []
    token = uuid.uuid4().hex
    for d in target_dirs:
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, f".diag_probe_{token}")
            with open(p, "w", encoding="utf-8") as f:
                f.write("probe:" + token)
            planted.append(p)
        except OSError:
            continue
    return planted


def check_probe(planted: list) -> dict:
    """收获探针：还在的目录就是真能活的；验证后即删。"""
    alive, lost = [], []
    for p in planted:
        if os.path.exists(p):
            alive.append(os.path.dirname(p))
            try:
                os.remove(p)
            except OSError:
                pass
        else:
            lost.append(os.path.dirname(p))
    return {"alive": sorted(set(alive)), "lost": sorted(set(lost))}


SUITE = Suite(
    name="memory_persistence",
    title="记忆存活性体检",
    whitepaper=WP,
    custom_check=_check,
)
