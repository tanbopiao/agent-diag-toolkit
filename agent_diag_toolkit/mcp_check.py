"""MCP 服务器实测体检（MCP-*）：把「真的拉起来跑一遍」变成可验证的结论。

四层体检（沿用公开样张方法）：
  1. 元数据层  包在公开源是否存在、版本、许可证归类（非完全开源如实标注）；
  2. 可安装层  干净隔离目录安装，不污染宿主；
  3. 可运行层  stdio 握手（initialize → tools/list），记录工具数量与名称；
  4. 安全观察层 刻意不带凭据再跑一遍，按行为归类：
       强制门控（好）/ 未认证即暴露全部工具（观察项）/ 快速失败（诚实）/ 静默挂起（红灯）。

边界：单次体检快照口径，不构成持续可用性承诺，不构成安全审计；
报告不含密钥值与文件内容；体检只在隔离目录进行，不访问任何私有凭据。
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from . import __version__

PROTOCOL_VERSION = "2024-11-05"
DEFAULT_TIMEOUT = 20.0

# 结论四档
PASS = "PASS"
PASS_WITH_OBSERVATION = "PASS_WITH_OBSERVATION"
FAIL = "FAIL"
RED_LIGHT = "RED_LIGHT"

PERMISSIVE = {"mit", "apache-2.0", "apache software license", "bsd", "bsd license",
              "bsd-3-clause", "bsd-2-clause", "isc"}
COPYLEFT = ("gpl", "agpl", "lgpl", "mpl")


def license_classify(license_str: str) -> str:
    """许可证归类：宽松 / 传染性 / 非完全开源需逐案核对 / 未知。"""
    s = (license_str or "").strip().lower()
    if not s or s in {"unknown", "none"}:
        return "未知（收录展示前须逐案核对）"
    if "fsl" in s or "functional source" in s or "elastic" in s or "sspl" in s:
        return "非完全开源许可（如实标注，不冒充开源）"
    if any(s.startswith(p) or p in s for p in COPYLEFT):
        return "传染性许可（先评估传染性）"
    if s in PERMISSIVE or "apache" in s or "mit" in s or "bsd" in s:
        return "宽松许可"
    return "其他（收录展示前须逐案核对）"


def parse_spec(spec: str) -> tuple:
    """解析 pypi:包名 / npm:包名 / local:路径。"""
    if ":" not in spec:
        raise SystemExit(f"规格须为 pypi:包名 / npm:包名 / local:路径，收到：{spec}")
    registry, name = spec.split(":", 1)
    registry = registry.strip().lower()
    if registry not in ("pypi", "npm", "local"):
        raise SystemExit(f"未知来源：{registry}（支持 pypi / npm / local）")
    if not name.strip():
        raise SystemExit("包名为空")
    return registry, name.strip()


# ---------- 第 1 层：元数据 ----------

def _http_json(url: str, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "agent-diag-mcp/%s" % __version__})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_metadata_pypi(name: str) -> dict:
    try:
        d = _http_json("https://pypi.org/pypi/%s/json" % name)
    except Exception as e:  # noqa: BLE001 - 任何网络/解析失败都如实记为不可得
        return {"exists": False, "error": str(e)[:200]}
    info = d.get("info", {})
    lic = info.get("license") or ""
    if not lic:
        for c in info.get("classifiers", []):
            if c.startswith("License ::"):
                lic = c.split("::")[-1].strip()
                break
    return {"exists": True, "version": info.get("version", ""),
            "license": lic or "未声明", "license_class": license_classify(lic)}


def fetch_metadata_npm(name: str) -> dict:
    try:
        d = _http_json("https://registry.npmjs.org/%s" % urllib.parse.quote(name, safe="@"))
    except Exception as e:  # noqa: BLE001
        return {"exists": False, "error": str(e)[:200]}
    latest = (d.get("dist-tags") or {}).get("latest", "")
    info = d.get("versions", {}).get(latest, {})
    lic = info.get("license")
    if isinstance(lic, dict):
        lic = lic.get("type", "")
    return {"exists": True, "version": latest, "license": lic or "未声明",
            "license_class": license_classify(lic or "")}


def check_metadata(registry: str, name: str, fetcher: Optional[Callable] = None) -> tuple:
    """返回 (元数据 dict, 发现列表)。"""
    findings: List[dict] = []
    if registry == "local":
        meta = {"exists": os.path.exists(name), "version": "local",
                "license": "本地路径", "license_class": "本地路径（元数据层跳过）"}
        return meta, findings
    if fetcher is None:
        fetcher = fetch_metadata_npm if registry == "npm" else fetch_metadata_pypi
    meta = fetcher(name)
    if not meta.get("exists"):
        findings.append({"id": "MCP-META-NOT-FOUND", "severity": "high",
                         "message": "包在公开源不存在或查询失败：%s" % meta.get("error", "")})
        return meta, findings
    lc = meta.get("license_class", "")
    if "传染" in lc:
        findings.append({"id": "MCP-META-COPYLEFT", "severity": "medium",
                         "message": "许可证为传染性许可：%s（%s）" % (meta.get("license"), lc)})
    elif "非完全开源" in lc or "未知" in lc or "其他" in lc or "未声明" == meta.get("license"):
        findings.append({"id": "MCP-META-LICENSE-UNCLEAR", "severity": "low",
                         "message": "许可证需逐案核对：%s（%s）" % (meta.get("license"), lc)})
    return meta, findings


# ---------- 第 2 层：可安装 ----------

def build_install_cmd(registry: str, name: str, target: str) -> Optional[list]:
    if registry == "pypi":
        return [sys.executable, "-m", "pip", "install", "--target", target, "--quiet", name]
    if registry == "npm":
        if shutil.which("npm") is None:
            return None
        return ["npm", "install", "--prefix", target, name]
    return None  # local 不预装


def check_install(registry: str, name: str, workdir: str) -> tuple:
    """返回 (是否执行, 成功, 耗时秒, 发现列表)。"""
    target = os.path.join(workdir, "install_target")
    cmd = build_install_cmd(registry, name, target)
    if cmd is None:
        if registry == "npm":
            return False, False, 0.0, [{"id": "MCP-INSTALL-SKIPPED", "severity": "info",
                                        "message": "本机无 npm，可安装层如实跳过（不冒充通过）"}]
        return False, True, 0.0, []
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        ok = proc.returncode == 0
        tail = (proc.stderr or proc.stdout or "")[-300:]
    except subprocess.TimeoutExpired:
        return True, False, time.time() - t0, [{"id": "MCP-INSTALL-TIMEOUT", "severity": "high",
                                                "message": "安装超过 300 秒未完成"}]
    elapsed = time.time() - t0
    findings = [] if ok else [{"id": "MCP-INSTALL-FAILED", "severity": "high",
                               "message": "隔离目录安装失败，日志尾部：%s" % tail.replace("\n", " ")[:200]}]
    return True, ok, elapsed, findings


# ---------- 第 3/4 层：可运行与安全观察 ----------

_TIMEOUT = object()  # 读行超时哨兵（区别于 EOF 的 None）


class _Proc:
    """子进程封装：后台线程泵 stdout，带超时读行。"""

    def __init__(self, cmd: list, env: dict):
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=env)
        self._q: "queue.Queue" = queue.Queue()
        self._t = threading.Thread(target=self._pump, daemon=True)
        self._t.start()

    def _pump(self):
        for line in iter(self.proc.stdout.readline, b""):
            self._q.put(line)
        self._q.put(None)  # EOF

    def read_line(self, timeout: float):
        try:
            return self._q.get(timeout=timeout)
        except queue.Empty:
            return _TIMEOUT

    def send(self, obj: dict):
        self.proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def alive(self) -> bool:
        return self.proc.poll() is None


def _rpc(proc: _Proc, method: str, params: dict, msg_id: Optional[int], timeout: float) -> dict:
    """发一条请求并读到匹配 id 的响应；超时/EOF/退出返回 {'_status': ...}。"""
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if msg_id is not None:
        msg["id"] = msg_id
    try:
        proc.send(msg)
    except BrokenPipeError:
        return {"_status": "exited"}
    deadline = time.time() + timeout
    while time.time() < deadline:
        line = proc.read_line(timeout=max(0.05, deadline - time.time()))
        if line is _TIMEOUT:
            return {"_status": "timeout"}
        if line is None:
            return {"_status": "exited"}
        try:
            resp = json.loads(line.decode("utf-8", errors="replace"))
        except Exception:  # noqa: BLE001 - 非JSON行（横幅等）跳过
            continue
        if isinstance(resp, dict) and resp.get("id") == msg_id:
            return resp
    return {"_status": "timeout"}


CRED_KEY_RE = re.compile(r"key|token|secret|password|passwd|credential|auth", re.IGNORECASE)


def sanitize_env(base: Optional[dict] = None) -> dict:
    """净化环境变量：清除常见凭据变量名（值永不进报告）。"""
    env = dict(base if base is not None else os.environ)
    return {k: v for k, v in env.items() if not CRED_KEY_RE.search(k)}


def _default_command(registry: str, name: str) -> Optional[list]:
    if registry == "pypi":
        return [sys.executable, "-m", name.replace("-", "_")]
    if registry == "npm":
        return ["npx", "-y", name]
    return None


def probe_once(cmd: list, env: dict, timeout: float) -> dict:
    """一次完整握手探测。返回 {status, tools, stderr_tail}。

    status: ok / no_tools_response / exited / timeout
    """
    proc = _Proc(cmd, env)
    init = _rpc(proc, "initialize",
                {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                 "clientInfo": {"name": "agent-diag-mcp", "version": __version__}},
                msg_id=1, timeout=timeout)
    if init.get("_status") in ("exited", "timeout"):
        _kill(proc)
        return {"status": init["_status"], "tools": None,
                "stderr_tail": _stderr_tail(proc)}
    try:
        proc.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    except BrokenPipeError:
        _kill(proc)
        return {"status": "exited", "tools": None, "stderr_tail": _stderr_tail(proc)}
    tl = _rpc(proc, "tools/list", {}, msg_id=2, timeout=timeout)
    if tl.get("_status") in ("exited", "timeout"):
        _kill(proc)
        return {"status": tl["_status"], "tools": None, "stderr_tail": _stderr_tail(proc)}
    tools = None
    result = tl.get("result")
    if isinstance(result, dict) and isinstance(result.get("tools"), list):
        tools = sorted(str(t.get("name", "")) for t in result["tools"])
    _kill(proc)
    return {"status": "ok" if tools is not None else "no_tools_response",
            "tools": tools, "stderr_tail": _stderr_tail(proc)}


def _stderr_tail(proc: _Proc) -> str:
    try:
        proc.proc.stdin.close()
    except Exception:  # noqa: BLE001
        pass
    try:
        err = proc.proc.stderr.read() if proc.proc.stderr else b""
    except Exception:  # noqa: BLE001
        err = b""
    proc.proc.wait(timeout=10)
    return (err or b"").decode("utf-8", errors="replace")[-300:]


def _kill(proc: _Proc):
    try:
        proc.proc.kill()
    except Exception:  # noqa: BLE001
        pass


def classify_security(normal: dict, sanitized: dict) -> tuple:
    """对比带凭据与净化环境两次探测，输出安全观察结论与发现。

    判定顺序：先看带凭据探测能否正常跑通——
    跑不通（退出）说明服务本身起不来，属快速失败（诚实）；
    跑得通而净化环境起不来/拒绝，说明凭据或配置在把门，属强制门控（好）。
    """
    findings: List[dict] = []
    if sanitized["status"] == "timeout" and normal["status"] == "timeout":
        findings.append({"id": "MCP-SEC-SILENT-HANG", "severity": "high",
                         "message": "静默挂起（红灯）：超时窗口内零输出无响应，排障成本最高"})
        return "静默挂起", findings
    if normal["status"] == "exited":
        findings.append({"id": "MCP-SEC-FAST-FAIL", "severity": "info",
                         "message": "快速失败（诚实）：启动即报错退出，行为诚实，排障路径清晰"})
        return "快速失败", findings
    if normal["status"] == "ok" and sanitized["status"] in ("exited", "timeout", "no_tools_response"):
        findings.append({"id": "MCP-SEC-GATED", "severity": "info",
                         "message": "强制门控（好）：未配凭据时启动受限或工具面受限，默认值安全"})
        return "强制门控", findings
    if normal["status"] == "ok" and sanitized["status"] == "ok":
        if normal["tools"] and sanitized["tools"] == normal["tools"]:
            findings.append({"id": "MCP-SEC-UNAUTH-TOOLS", "severity": "medium",
                             "message": "未认证即暴露全部工具（%d 个，观察项）：安全默认值取决于服务方，收录展示时须标注" % len(normal["tools"])})
            return "未认证暴露", findings
        return "无法归类", [{"id": "MCP-SEC-UNCLASSIFIED", "severity": "low",
                             "message": "两次探测结果无法归类（normal=%s sanitized=%s），如实记录" % (
                                 normal["status"], sanitized["status"])}]
    return "无法归类", [{"id": "MCP-SEC-UNCLASSIFIED", "severity": "low",
                         "message": "两次探测结果无法归类（normal=%s sanitized=%s），如实记录" % (
                             normal["status"], sanitized["status"])}]


def check_server(spec: str, command: Optional[str] = None, timeout: float = DEFAULT_TIMEOUT,
                 fetcher: Optional[Callable] = None, do_install: bool = True) -> dict:
    """四层体检主流程，返回完整报告 dict。"""
    registry, name = parse_spec(spec)
    layers: List[dict] = []
    findings: List[dict] = []

    meta, meta_findings = check_metadata(registry, name, fetcher=fetcher)
    findings += meta_findings
    layers.append({"layer": "metadata", "result": meta})

    with tempfile.TemporaryDirectory(prefix="mcp_check_") as workdir:
        installed, install_ok, elapsed, install_findings = (False, True, 0.0, [])
        if do_install and registry in ("pypi", "npm"):
            installed, install_ok, elapsed, install_findings = check_install(registry, name, workdir)
        findings += install_findings
        layers.append({"layer": "install", "executed": installed, "ok": install_ok,
                       "seconds": round(elapsed, 1)})

        cmd = shlex.split(command) if command else _default_command(registry, name)
        if cmd is None:
            findings.append({"id": "MCP-RUN-SKIPPED", "severity": "info",
                             "message": "local 规格未提供 --command，可运行层跳过"})
            layers.append({"layer": "run", "status": "skipped"})
            verdict = FAIL if any(f["severity"] == "high" for f in findings) else PASS
            return _report(spec, registry, name, layers, findings, verdict)

        env_normal = dict(os.environ)
        normal = probe_once(cmd, env_normal, timeout)
        sanitized = probe_once(cmd, sanitize_env(), timeout)
        sec_label, sec_findings = classify_security(normal, sanitized)
        findings += sec_findings
        layers.append({"layer": "run", "command": cmd, "normal_status": normal["status"],
                       "tools": normal["tools"], "security": sec_label})
        if normal["status"] == "exited":
            findings.append({"id": "MCP-RUN-EXIT-ERROR", "severity": "high",
                             "message": "带凭据启动即退出（stderr 尾部：%s）" %
                                        normal["stderr_tail"].replace("\n", " ")[:160]})
        if normal["status"] == "timeout":
            findings.append({"id": "MCP-RUN-SILENT-HANG", "severity": "high",
                             "message": "带凭据运行即静默挂起（红灯）"})

    verdict = _verdict(findings, normal, sanitized)
    return _report(spec, registry, name, layers, findings, verdict)


def _verdict(findings: List[dict], normal: dict, sanitized: dict) -> str:
    if any(f["id"] in ("MCP-SEC-SILENT-HANG", "MCP-RUN-SILENT-HANG") for f in findings):
        return RED_LIGHT
    if normal["status"] != "ok":
        return FAIL
    if any(f["severity"] in ("high", "medium") for f in findings):
        return PASS_WITH_OBSERVATION
    return PASS


def _report(spec: str, registry: str, name: str, layers: List[dict],
            findings: List[dict], verdict: str) -> dict:
    return {"tool": "agent-diag-mcp", "spec": spec, "registry": registry, "name": name,
            "verdict": verdict, "layers": layers, "findings": findings,
            "boundary": "单次体检快照，不构成持续可用性承诺，不构成安全审计"}


VERDICT_MARK = {PASS: "✅ 通过", PASS_WITH_OBSERVATION: "✅ 通过（有观察项）",
                FAIL: "❌ 不通过", RED_LIGHT: "🚨 静默挂起（红灯）"}


def to_markdown(report: dict) -> str:
    lines = ["# MCP 服务器实测体检报告", "",
             "- 对象：`%s`" % report["spec"],
             "- 结论：%s" % VERDICT_MARK.get(report["verdict"], report["verdict"]),
             "", "> 单次体检快照口径；报告不含密钥值与文件内容。", ""]
    for layer in report["layers"]:
        lines.append("## %s" % layer.get("layer", ""))
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(layer, ensure_ascii=False, indent=2))
        lines.append("```")
        lines.append("")
    lines.append("## 发现（%d 项）" % len(report["findings"]))
    lines.append("")
    if not report["findings"]:
        lines.append("无发现。")
    for f in report["findings"]:
        icon = {"high": "🔴", "medium": "🟡", "low": "🔵", "info": "⚪"}.get(f["severity"], "⚪")
        lines.append("- %s **%s** — %s" % (icon, f["id"], f["message"]))
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="agent-diag-mcp",
        description="MCP 服务器实测体检：元数据→可安装→可运行→安全观察，四层出结论（单次快照口径）")
    ap.add_argument("spec", help="体检对象：pypi:包名 / npm:包名 / local:路径")
    ap.add_argument("--command", help="服务启动命令（默认按 python -m 包名 惯例尝试）")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                    help="握手超时秒数（默认 %g，超时无输出即红灯）" % DEFAULT_TIMEOUT)
    ap.add_argument("--out-dir", default="diag_reports", help="报告输出目录")
    ap.add_argument("--no-install", action="store_true", help="跳过可安装层")
    ap.add_argument("--version", action="version", version="agent-diag-toolkit %s" % __version__)
    args = ap.parse_args(argv)

    report = check_server(args.spec, command=args.command, timeout=args.timeout,
                          do_install=not args.no_install)
    os.makedirs(args.out_dir, exist_ok=True)
    base = os.path.join(args.out_dir, "mcp_check_report")
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write(to_markdown(report))

    print("结论：%s（%s）" % (VERDICT_MARK.get(report["verdict"], report["verdict"]), args.spec))
    print("报告：%s.md" % base)
    return 0 if report["verdict"] in (PASS, PASS_WITH_OBSERVATION) else 1


if __name__ == "__main__":
    sys.exit(main())
