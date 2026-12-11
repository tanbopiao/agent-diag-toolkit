"""过程探针（sentry_probe）单元测试：镜像自检 + 补充边界用例。"""

import json
import os
import tempfile
import unittest

from agent_diag_toolkit.sentry_probe import (
    JsonlSink,
    LiveSink,
    Probe,
    param_fingerprint,
    param_shape,
    run_selftest,
    wrap_tools,
)


class FingerprintTest(unittest.TestCase):
    def test_same_args_same_fingerprint(self):
        self.assertEqual(param_fingerprint("t", {"a": 1, "b": 2}), param_fingerprint("t", {"b": 2, "a": 1}))

    def test_different_args_different_fingerprint(self):
        self.assertNotEqual(param_fingerprint("t", {"a": 1}), param_fingerprint("t", {"a": 2}))

    def test_different_tool_different_fingerprint(self):
        self.assertNotEqual(param_fingerprint("t1", {"a": 1}), param_fingerprint("t2", {"a": 1}))

    def test_none_args_matches_empty(self):
        self.assertEqual(param_fingerprint("t", None), param_fingerprint("t", {}))

    def test_param_shape_only_keys(self):
        self.assertEqual(param_shape({"b": 1, "a": 2}), ["a", "b"])
        self.assertEqual(param_shape(None), [])


class ThinkIdleTest(unittest.TestCase):
    def test_triggers_at_two(self):
        p = Probe()
        p.note_model_call()
        self.assertFalse(any(e.get("signal") == "think_idle" for e in p.events))
        p.note_model_call()
        self.assertTrue(any(e.get("signal") == "think_idle" for e in p.events))

    def test_tool_action_resets(self):
        p = Probe()
        p.note_model_call()
        p.note_model_call()
        p.note_tool_action()
        p.note_model_call()
        self.assertEqual([e for e in p.events if e.get("signal") == "think_idle"].__len__(), 1)


class RepeatLoopTest(unittest.TestCase):
    def test_triggers_at_third(self):
        p = Probe()
        p.note_tool_span("s", {"q": 1}, ok=True)
        p.note_tool_span("s", {"q": 1}, ok=True)
        self.assertFalse(any(e.get("signal") == "repeat_loop" for e in p.events))
        p.note_tool_span("s", {"q": 1}, ok=True)
        self.assertTrue(any(e.get("signal") == "repeat_loop" for e in p.events))

    def test_resets_on_new_args(self):
        p = Probe()
        for _ in range(3):
            p.note_tool_span("s", {"q": 1}, ok=True)
        p.note_tool_span("s", {"q": 2}, ok=True)
        self.assertEqual(len([e for e in p.events if e.get("signal") == "repeat_loop"]), 1)


class SignalTest(unittest.TestCase):
    def test_tool_error_signal(self):
        p = Probe()
        p.note_tool_span("t", {}, ok=False, err="boom")
        self.assertTrue(any(e.get("signal") == "tool_error" for e in p.events))

    def test_gate_halt_signal(self):
        p = Probe()
        p.gate_halt(verdict="halt", reason="r")
        self.assertTrue(any(e.get("signal") == "gate_halt" for e in p.events))


class SinkTest(unittest.TestCase):
    def test_jsonl_sink_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "p.jsonl")
            p = Probe(sinks=[JsonlSink(path)])
            p.note_tool_span("t", {"a": 1}, ok=True)
            with open(path, encoding="utf-8") as f:
                lines = [json.loads(x) for x in f if x.strip()]
            self.assertGreaterEqual(len(lines), 1)
            self.assertEqual(lines[-1]["tool"], "t")

    def test_live_sink_raises(self):
        with self.assertRaises(NotImplementedError):
            LiveSink().send({"type": "x"})

    def test_sink_exception_swallowed(self):
        class Bad:
            def send(self, event):
                raise RuntimeError("down")

        p = Probe(sinks=[Bad()])
        p.note_model_call()  # 不应外抛
        self.assertGreaterEqual(len(p.events), 1)


class WrapToolsTest(unittest.TestCase):
    def test_return_value_preserved(self):
        p = Probe()

        def add(x, y=0):
            return x + y

        w = wrap_tools({"add": add}, p)
        self.assertEqual(w["add"](2, y=3), 5)

    def test_original_registry_untouched(self):
        p = Probe()

        def f():
            return 1

        reg = {"f": f}
        wrap_tools(reg, p)
        self.assertIs(reg["f"], f)

    def test_exception_recorded_and_reraised(self):
        p = Probe()

        def boom():
            raise ValueError("x")

        w = wrap_tools({"boom": boom}, p)
        with self.assertRaises(ValueError):
            w["boom"]()
        self.assertTrue(any(e.get("signal") == "tool_error" for e in p.events))

    def test_wraps_metadata(self):
        p = Probe()

        def docd():
            """my doc"""

        w = wrap_tools({"docd": docd}, p)
        self.assertEqual(w["docd"].__doc__, "my doc")


class PrivacyTest(unittest.TestCase):
    def test_no_raw_args_by_default(self):
        p = Probe()
        p.note_tool_span("t", {"secret": "v"}, ok=True)
        self.assertTrue(all("args" not in e for e in p.events))

    def test_include_args_true(self):
        p = Probe(include_args=True)
        p.note_tool_span("t", {"k": "v"}, ok=True)
        self.assertTrue(any(e.get("args") == {"k": "v"} for e in p.events))


class TaskTest(unittest.TestCase):
    def test_task_records_steps_and_verdict(self):
        p = Probe()
        with p.task("demo") as t:
            p.bump_step()
            p.bump_step(2)
            t["verdict"] = "done"
        end = [e for e in p.events if e["type"] == "task_end"]
        self.assertEqual(len(end), 1)
        self.assertEqual(end[0]["steps"], 3)
        self.assertEqual(end[0]["verdict"], "done")

    def test_task_end_on_exception(self):
        p = Probe()
        try:
            with p.task("demo"):
                raise RuntimeError("inside")
        except RuntimeError:
            pass
        end = [e for e in p.events if e["type"] == "task_end"]
        self.assertEqual(len(end), 1)


class SelftestTest(unittest.TestCase):
    def test_selftest_all_pass(self):
        self.assertTrue(run_selftest(verbose=False))


if __name__ == "__main__":
    unittest.main()
