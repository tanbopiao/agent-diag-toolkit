"""过程探针（sentry probe）：智能体运行过程的观测算子。

设计铁律：探针只观测、不拦截。任何检测信号都只写事件流，
绝不改变被观测任务的执行路径；探针自身出错也不能拖垮任务。

四类过程信号：
  think_idle   连续 2 次模型调用之间没有任何工具动作（空转）
  repeat_loop  同一 (工具名, 参数指纹) 连续调用 >= 3 次（近同循环）
  tool_error   工具调用抛出异常
  gate_halt    闸门裁决拦截（由宿主在裁决点上报）

事件落两档：
  local  JsonlSink，本地 JSONL 文件，完整实现；
  live   LiveSink，第二圈占位实现，send() 明确抛 NotImplementedError，
         未验证前不假装可用。

默认不记录原始工具参数，只记录参数指纹与参数概型（键名集合），
防止密钥等敏感值进入报告；include_args=True 可显式打开。

纯标准库，零依赖。
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import hashlib
import json
import os
import sys
import tempfile
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

__all__ = [
    "param_fingerprint",
    "param_shape",
    "JsonlSink",
    "LiveSink",
    "Probe",
    "wrap_tools",
    "run_selftest",
    "main",
]

# ---------------------------------------------------------------------------
# 指纹与概型
# ---------------------------------------------------------------------------


def _stable_json(obj: Any) -> str:
    """稳定序列化：键排序、无空格、非 ASCII 不转义，保证同参同串。"""

    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def param_fingerprint(tool: str, args: Optional[Dict[str, Any]]) -> str:
    """工具名 + 参数稳定 JSON 的 sha256 指纹（16 位十六进制短指纹）。

    同一工具、同一参数必然得到同一指纹；参数顺序无关。
    """

    payload = _stable_json({"tool": tool, "args": args if args is not None else {}})
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def param_shape(args: Optional[Dict[str, Any]]) -> List[str]:
    """参数概型：只取键名集合（排序），不取值。"""

    if not args:
        return []
    return sorted(str(k) for k in args.keys())


# ---------------------------------------------------------------------------
# 事件接收端
# ---------------------------------------------------------------------------


class JsonlSink:
    """本地档：事件逐行追加写入 JSONL 文件。"""

    def __init__(self, path: str) -> None:
        self.path = path
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)

    def send(self, event: Dict[str, Any]) -> None:
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(_stable_json(event) + "\n")


class LiveSink:
    """live 档占位：远端上报尚未实现、未验证。

    如实抛 NotImplementedError，不做假发送；探针总线会吞掉该异常，
    任务照跑，事件仍可由并行挂载的 JsonlSink 落盘。
    """

    def __init__(self, endpoint: str = "") -> None:
        self.endpoint = endpoint

    def send(self, event: Dict[str, Any]) -> None:  # pragma: no cover - 占位
        raise NotImplementedError("LiveSink 为第二圈占位实现，远端上报尚未实现与验证")


# ---------------------------------------------------------------------------
# 探针本体
# ---------------------------------------------------------------------------

THINK_IDLE_THRESHOLD = 2  # 连续 2 次模型调用无工具动作
REPEAT_LOOP_THRESHOLD = 3  # 同指纹连续调用 >= 3 次


class Probe:
    """过程探针：事件总线 + 四类检测器。

    用法（与 wrap_tools / task 配合）::

        probe = Probe(sinks=[JsonlSink("probe.jsonl")])
        with probe.task("我的任务") as t:
            registry = wrap_tools(registry, probe)
            probe.note_model_call(model="gpt-x")
            ...  # 工具调用经包装后自动记 tool span / tool_error
            t.verdict = "done"
    """

    def __init__(self, sinks: Optional[List[Any]] = None, include_args: bool = False) -> None:
        self.sinks: List[Any] = list(sinks or [])
        self.include_args = include_args  # 默认 False：原始参数不进事件
        # 检测器状态
        self._model_streak_no_tool = 0  # think_idle 计数
        self._last_fp: Optional[str] = None  # repeat_loop 当前指纹
        self._fp_streak = 0  # repeat_loop 连用计数
        self._task: Optional[Dict[str, Any]] = None
        self.events: List[Dict[str, Any]] = []  # 内存留档（供自检/演示）

    # -- 总线 ---------------------------------------------------------------

    def emit(self, event: Dict[str, Any]) -> None:
        """发事件到所有 sink；sink 异常一律吞掉（探针坏了任务照跑）。"""

        event.setdefault("ts", time.time())
        event.setdefault("event_id", uuid.uuid4().hex[:12])
        self.events.append(event)
        for sink in self.sinks:
            try:
                sink.send(event)
            except Exception:
                pass  # 只观测：上报失败不影响任务

    # -- 模型层 -------------------------------------------------------------

    def note_model_call(self, model: str = "", tokens: Optional[int] = None) -> None:
        """模型调用 span；同时推进 think_idle 检测。"""

        self._model_streak_no_tool += 1
        event: Dict[str, Any] = {"type": "model_span", "model": model}
        if tokens is not None:
            event["tokens"] = tokens
        if self._model_streak_no_tool >= THINK_IDLE_THRESHOLD:
            event["signal"] = "think_idle"
            event["streak"] = self._model_streak_no_tool
        self.emit(event)

    def note_tool_action(self, tool: str = "") -> None:
        """真实工具动作（非包装层也可显式上报）；重置 think_idle。"""

        self._model_streak_no_tool = 0
        self.emit({"type": "tool_action", "tool": tool})

    # -- 工具层 -------------------------------------------------------------

    def note_tool_span(
        self, tool: str, args: Optional[Dict[str, Any]], ok: bool, err: str = ""
    ) -> None:
        """工具调用 span；同时推进 repeat_loop / tool_error 检测。"""

        fp = param_fingerprint(tool, args)
        event: Dict[str, Any] = {
            "type": "tool_span",
            "tool": tool,
            "fingerprint": fp,
            "param_keys": param_shape(args),
            "ok": ok,
        }
        if self.include_args and args is not None:
            event["args"] = args
        if not ok:
            event["signal"] = "tool_error"
            event["err"] = str(err)[:200]
        # repeat_loop：近同调用连用计数
        if fp == self._last_fp:
            self._fp_streak += 1
        else:
            self._last_fp = fp
            self._fp_streak = 1
        if self._fp_streak >= REPEAT_LOOP_THRESHOLD:
            event["signal"] = event.get("signal") or "repeat_loop"
            event["fp_streak"] = self._fp_streak
        self.emit(event)

    # -- 闸门层 -------------------------------------------------------------

    def gate_halt(self, verdict: str = "", reason: str = "") -> None:
        """闸门裁决拦截（宿主在裁决点上报，探针不参与裁决本身）。"""

        self.emit({"type": "gate_span", "signal": "gate_halt", "verdict": verdict, "reason": reason})

    # -- 任务层 -------------------------------------------------------------

    @contextlib.contextmanager
    def task(self, name: str = ""):
        """任务事务：记步数、时长、裁决；退出时落 task_end 事件。"""

        rec: Dict[str, Any] = {"name": name, "steps": 0, "verdict": "", "start": time.time()}
        self._task = rec
        self.emit({"type": "task_start", "task": name})
        try:
            yield rec
        finally:
            rec["duration_s"] = round(time.time() - rec["start"], 3)
            self.emit(
                {
                    "type": "task_end",
                    "task": name,
                    "steps": rec["steps"],
                    "verdict": rec.get("verdict", ""),
                    "duration_s": rec["duration_s"],
                }
            )
            self._task = None

    def bump_step(self, n: int = 1) -> None:
        if self._task is not None:
            self._task["steps"] += n


# ---------------------------------------------------------------------------
# 工具包装
# ---------------------------------------------------------------------------


def wrap_tools(registry: Dict[str, Callable], probe: Probe) -> Dict[str, Callable]:
    """包装工具注册表：返回替换后的新 dict，不改原表。

    包装保持返回值与异常语义：异常先记 tool_error 再原样 re-raise
    （只观测、不拦截）。
    """

    wrapped: Dict[str, Callable] = {}
    for name, fn in registry.items():
        probe_ref = probe
        tool_name = name

        @functools.wraps(fn)
        def wrapper(*a, _fn=fn, _name=tool_name, _p=probe_ref, **kw):
            _p.bump_step()
            try:
                result = _fn(*a, **kw)
            except Exception as e:
                _p.note_tool_span(_name, kw or None, ok=False, err=repr(e))
                raise
            _p.note_tool_span(_name, kw or None, ok=True)
            return result

        wrapped[name] = wrapper
    return wrapped


# ---------------------------------------------------------------------------
# 自检
# ---------------------------------------------------------------------------


def run_selftest(verbose: bool = True) -> bool:
    """自检：约 13 项断言，覆盖指纹、四类信号、落盘、包装与容错。"""

    checks: List[tuple] = []

    def check(name: str, cond: bool) -> None:
        checks.append((name, bool(cond)))
        if verbose:
            print(("PASS " if cond else "FAIL ") + name)

    # 1. 指纹稳定性：同参同串、参数顺序无关、异参异串
    check("指纹稳定：同参同串", param_fingerprint("t", {"a": 1, "b": 2}) == param_fingerprint("t", {"b": 2, "a": 1}))
    check("指纹区分：异参异串", param_fingerprint("t", {"a": 1}) != param_fingerprint("t", {"a": 2}))
    check("指纹区分：异工具异串", param_fingerprint("t1", {"a": 1}) != param_fingerprint("t2", {"a": 1}))

    # 2. think_idle：连续 2 次模型调用触发，工具动作重置
    p = Probe()
    p.note_model_call(model="m")
    p.note_model_call(model="m")
    idle_events = [e for e in p.events if e.get("signal") == "think_idle"]
    check("think_idle：连续2次模型调用触发", len(idle_events) >= 1)
    p.note_tool_action()
    p.note_model_call(model="m")
    check("think_idle：工具动作后重置", p.events[-1].get("signal") != "think_idle")

    # 3. repeat_loop：同指纹第 3 次触发
    p2 = Probe()
    for _ in range(3):
        p2.note_tool_span("search", {"q": "x"}, ok=True)
    check("repeat_loop：同指纹第3次触发", any(e.get("signal") == "repeat_loop" for e in p2.events))
    p2.note_tool_span("search", {"q": "y"}, ok=True)
    check("repeat_loop：换参后不触发", not any(e.get("signal") == "repeat_loop" for e in p2.events[3:]))

    # 4. tool_error
    p3 = Probe()
    p3.note_tool_span("run", {"x": 1}, ok=False, err="boom")
    check("tool_error：异常span带signal", any(e.get("signal") == "tool_error" for e in p3.events))

    # 5. gate_halt
    p3.gate_halt(verdict="halt", reason="风险")
    check("gate_halt：裁决拦截上报", any(e.get("signal") == "gate_halt" for e in p3.events))

    # 6. JsonlSink 落盘
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "probe.jsonl")
        p4 = Probe(sinks=[JsonlSink(path)])
        p4.note_tool_span("t", {"a": 1}, ok=True)
        with open(path, "r", encoding="utf-8") as f:
            lines = [json.loads(x) for x in f if x.strip()]
        check("JsonlSink：事件落盘可回读", len(lines) >= 1 and lines[-1]["tool"] == "t")

    # 7. LiveSink 占位抛 NotImplementedError
    live_hit = {"n": 0}
    p5 = Probe(sinks=[LiveSink(), JsonlSink(os.path.join(tempfile.gettempdir(), "unused_probe.jsonl"))])
    try:
        p5.sinks[0].send({"type": "x"})
    except NotImplementedError:
        live_hit["n"] = 1
    check("LiveSink：占位实现如实抛错", live_hit["n"] == 1)

    # 8. sink 异常被吞、任务照跑
    class BadSink:
        def send(self, event: Dict[str, Any]) -> None:
            raise RuntimeError("sink down")

    p6 = Probe(sinks=[BadSink()])
    p6.note_model_call(model="m")
    check("容错：sink异常被吞不外抛", len(p6.events) >= 1)

    # 9. 包装保返回值 + 步数计数
    p7 = Probe()

    def add(x: int, y: int = 0) -> int:
        return x + y

    reg = {"add": add}
    w = wrap_tools(reg, p7)
    check("包装：返回值保持", w["add"](2, y=3) == 5)
    check("包装：原注册表未被修改", "add" in reg and reg["add"] is add)

    # 10. 包装记异常后 re-raise
    def boom() -> int:
        raise ValueError("x")

    w2 = wrap_tools({"boom": boom}, p7)
    raised = False
    try:
        w2["boom"]()
    except ValueError:
        raised = True
    check("包装：异常记tool_error后re-raise", raised and any(e.get("signal") == "tool_error" for e in p7.events))

    # 11. 默认不记原始参数
    check("隐私：默认不记原始参数", all("args" not in e for e in p7.events))
    p8 = Probe(include_args=True)
    p8.note_tool_span("t", {"k": "v"}, ok=True)
    check("隐私：include_args=True才带参数", any(e.get("args") == {"k": "v"} for e in p8.events))

    # 12. 任务事务：步数/时长/裁决
    p9 = Probe()
    with p9.task("demo") as t:
        p9.bump_step()
        p9.bump_step()
        t["verdict"] = "done"
    end = [e for e in p9.events if e["type"] == "task_end"]
    check("任务事务：步数与裁决落事件", end and end[-1]["steps"] == 2 and end[-1]["verdict"] == "done")

    # 13. e2e：demo 场景 repeat_loop 当场被逮
    p10 = Probe()

    def flaky_search(q: str) -> str:
        return "r:" + q

    wr = wrap_tools({"search": flaky_search}, p10)
    with p10.task("e2e") as t:
        for _ in range(3):
            wr["search"](q="same")
        t["verdict"] = "halted"
    e2e_hit = any(e.get("signal") == "repeat_loop" for e in p10.events)
    check("e2e：演示场景repeat_loop被逮", e2e_hit)

    ok_all = all(c for _, c in checks)
    if verbose:
        print(f"selftest: {sum(c for _, c in checks)}/{len(checks)} PASS" + ("" if ok_all else "  <-- 有失败项"))
    return ok_all


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

_DEMO_USAGE = """用法:
  agent-diag-probe demo [--out-dir DIR]   内置假运行器演示四类信号
  agent-diag-probe selftest               运行自检
"""


def _run_demo(out_dir: str) -> int:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "probe_demo.jsonl")
    probe = Probe(sinks=[JsonlSink(path)])

    def search_web(q: str) -> str:
        return "result:" + q

    def read_file(path_arg: str) -> str:
        if path_arg == "missing.txt":
            raise FileNotFoundError(path_arg)
        return "content"

    registry = wrap_tools({"search_web": search_web, "read_file": read_file}, probe)

    with probe.task("演示任务") as t:
        # 段1：空转 —— 连续两次模型调用无工具动作
        probe.note_model_call(model="demo-model", tokens=120)
        probe.note_model_call(model="demo-model", tokens=120)
        # 段2：同参连调 —— repeat_loop 当场被逮
        for _ in range(3):
            registry["search_web"](q="同一个问题")
        # 段3：工具异常
        try:
            registry["read_file"](path_arg="missing.txt")
        except FileNotFoundError:
            pass
        # 段4：闸门拦截
        probe.gate_halt(verdict="halt", reason="演示：触发风险闸门")
        t["verdict"] = "halted"

    signals = [e.get("signal") for e in probe.events if e.get("signal")]
    print(f"demo 事件 {len(probe.events)} 条 -> {path}")
    print(f"demo 信号: {signals}")
    print("演示结论：repeat_loop / tool_error / gate_halt / think_idle 均被探针观测到，任务路径未被改变。")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(_DEMO_USAGE)
        return 0
    if argv[0] == "selftest":
        return 0 if run_selftest() else 1
    if argv[0] == "demo":
        out_dir = "."
        if "--out-dir" in argv:
            i = argv.index("--out-dir")
            out_dir = argv[i + 1] if i + 1 < len(argv) else out_dir
        return _run_demo(out_dir)
    print(_DEMO_USAGE)
    return 2


if __name__ == "__main__":
    sys.exit(main())
