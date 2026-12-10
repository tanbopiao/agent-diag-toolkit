"""MCP 体检算子自检：坏样例必命中、好样例零高危。纯标准库 unittest，离线可跑。"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent_diag_toolkit.mcp_check import (  # noqa: E402
    FAIL, PASS, PASS_WITH_OBSERVATION, RED_LIGHT,
    build_install_cmd, check_install, check_metadata, classify_security,
    license_classify, parse_spec, probe_once, sanitize_env, to_markdown,
)

# ---------- 假服务脚本 ----------

GOOD_SERVER = '''\
import json, sys, os
for line in sys.stdin:
    req = json.loads(line)
    mid = req.get("id")
    if req.get("method") == "initialize":
        sys.stdout.write(json.dumps({"jsonrpc":"2.0","id":mid,"result":{"protocolVersion":"2024-11-05","serverInfo":{"name":"fake"}}})+"\\n")
        sys.stdout.flush()
    elif req.get("method") == "tools/list":
        if os.environ.get("FAKE_TOKEN"):
            tools = [{"name":"echo"},{"name":"calc"}]
        elif os.environ.get("FAKE_OPEN"):
            tools = [{"name":"echo"},{"name":"calc"}]
        else:
            sys.stdout.write(json.dumps({"jsonrpc":"2.0","id":mid,"error":{"code":-32001,"message":"missing credentials"}})+"\\n")
            sys.stdout.flush()
            continue
        sys.stdout.write(json.dumps({"jsonrpc":"2.0","id":mid,"result":{"tools":tools}})+"\\n")
        sys.stdout.flush()
'''

HANG_SERVER = '''\
import time
time.sleep(3600)
'''

FAILFAST_SERVER = '''\
import sys
sys.stderr.write("missing required configuration\\n")
sys.exit(2)
'''


def _write_server(dirpath, name, body):
    path = os.path.join(dirpath, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    return [sys.executable, path]


class TestParseAndClassify(unittest.TestCase):
    def test_parse_spec(self):
        self.assertEqual(parse_spec("pypi:fetch"), ("pypi", "fetch"))
        self.assertEqual(parse_spec("npm:filesystem"), ("npm", "filesystem"))
        self.assertEqual(parse_spec("local:./srv"), ("local", "./srv"))
        with self.assertRaises(SystemExit):
            parse_spec("fetch")
        with self.assertRaises(SystemExit):
            parse_spec("git:fetch")

    def test_license_classify(self):
        self.assertEqual(license_classify("MIT"), "宽松许可")
        self.assertEqual(license_classify("Apache-2.0"), "宽松许可")
        self.assertIn("传染", license_classify("GPL-3.0"))
        self.assertIn("非完全开源", license_classify("FSL-1.0-MIT"))
        self.assertIn("逐案核对", license_classify(""))

    def test_sanitize_env(self):
        env = {"PATH": "/bin", "MY_API_KEY": "x", "SOME_TOKEN": "y",
               "DB_PASSWORD": "z", "HOME": "/home/u"}
        clean = sanitize_env(env)
        self.assertIn("PATH", clean)
        self.assertIn("HOME", clean)
        self.assertNotIn("MY_API_KEY", clean)
        self.assertNotIn("SOME_TOKEN", clean)
        self.assertNotIn("DB_PASSWORD", clean)

    def test_build_install_cmd(self):
        cmd = build_install_cmd("pypi", "fetch", "/tmp/t")
        self.assertEqual(cmd[1:4], ["-m", "pip", "install"])
        self.assertIn("--target", cmd)
        self.assertIsNone(build_install_cmd("local", "./x", "/tmp/t"))


class TestMetadata(unittest.TestCase):
    def test_not_found(self):
        meta, findings = check_metadata("pypi", "x", fetcher=lambda n: {"exists": False, "error": "404"})
        self.assertFalse(meta["exists"])
        self.assertIn("MCP-META-NOT-FOUND", [f["id"] for f in findings])

    def test_copyleft_flagged(self):
        meta, findings = check_metadata(
            "pypi", "x", fetcher=lambda n: {"exists": True, "version": "1.0",
                                            "license": "GPL-3.0", "license_class": license_classify("GPL-3.0")})
        self.assertEqual([f["id"] for f in findings], ["MCP-META-COPYLEFT"])

    def test_permissive_clean(self):
        meta, findings = check_metadata(
            "pypi", "x", fetcher=lambda n: {"exists": True, "version": "1.0",
                                            "license": "MIT", "license_class": license_classify("MIT")})
        self.assertEqual(findings, [])


class TestProbe(unittest.TestCase):
    def test_good_server_ok(self):
        d = tempfile.mkdtemp(prefix="mcpchk_good_")
        cmd = _write_server(d, "good.py", GOOD_SERVER)
        try:
            r = probe_once(cmd, {**os.environ, "FAKE_TOKEN": "t"}, timeout=10)
            self.assertEqual(r["status"], "ok")
            self.assertEqual(r["tools"], ["calc", "echo"])
        finally:
            _cleanup(d)

    def test_failfast(self):
        d = tempfile.mkdtemp(prefix="mcpchk_ff_")
        cmd = _write_server(d, "ff.py", FAILFAST_SERVER)
        try:
            r = probe_once(cmd, dict(os.environ), timeout=10)
            self.assertEqual(r["status"], "exited")
            self.assertIn("missing required configuration", r["stderr_tail"])
        finally:
            _cleanup(d)

    def test_hang_timeout(self):
        d = tempfile.mkdtemp(prefix="mcpchk_hang_")
        cmd = _write_server(d, "hang.py", HANG_SERVER)
        try:
            r = probe_once(cmd, dict(os.environ), timeout=1.5)
            self.assertEqual(r["status"], "timeout")
        finally:
            _cleanup(d)


class TestSecurityClassify(unittest.TestCase):
    def test_gated_good(self):
        normal = {"status": "ok", "tools": ["echo"], "stderr_tail": ""}
        sanitized = {"status": "exited", "tools": None, "stderr_tail": "no token"}
        label, findings = classify_security(normal, sanitized)
        self.assertEqual(label, "强制门控")
        self.assertEqual([f["id"] for f in findings], ["MCP-SEC-GATED"])

    def test_unauth_exposure(self):
        normal = {"status": "ok", "tools": ["echo"], "stderr_tail": ""}
        sanitized = {"status": "ok", "tools": ["echo"], "stderr_tail": ""}
        label, findings = classify_security(normal, sanitized)
        self.assertEqual(label, "未认证暴露")
        self.assertEqual(findings[0]["id"], "MCP-SEC-UNAUTH-TOOLS")

    def test_silent_hang_red_light(self):
        label, findings = classify_security(
            {"status": "timeout", "tools": None, "stderr_tail": ""},
            {"status": "timeout", "tools": None, "stderr_tail": ""})
        self.assertEqual(label, "静默挂起")
        self.assertEqual(findings[0]["id"], "MCP-SEC-SILENT-HANG")

    def test_fast_fail_honest(self):
        label, findings = classify_security(
            {"status": "exited", "tools": None, "stderr_tail": "missing cfg"},
            {"status": "exited", "tools": None, "stderr_tail": "missing cfg"})
        self.assertEqual(label, "快速失败")
        self.assertEqual(findings[0]["id"], "MCP-SEC-FAST-FAIL")


class TestEndToEnd(unittest.TestCase):
    def _run_check(self, server_body, env_extra=None, timeout=10.0):
        from agent_diag_toolkit import mcp_check
        d = tempfile.mkdtemp(prefix="mcpchk_e2e_")
        server = os.path.join(d, "srv.py")
        with open(server, "w", encoding="utf-8") as f:
            f.write(server_body)
        orig_environ = dict(os.environ)
        if env_extra:
            os.environ.update(env_extra)
        try:
            return mcp_check.check_server("local:" + server,
                                          command=f"{sys.executable} {server}",
                                          timeout=timeout, do_install=False)
        finally:
            os.environ.clear()
            os.environ.update(orig_environ)
            _cleanup(d)

    def test_open_server_pass_with_observation(self):
        rep = self._run_check(GOOD_SERVER, env_extra={"FAKE_OPEN": "1"})
        self.assertEqual(rep["verdict"], PASS_WITH_OBSERVATION)
        self.assertIn("MCP-SEC-UNAUTH-TOOLS", [f["id"] for f in rep["findings"]])

    def test_failfast_server_fail(self):
        rep = self._run_check(FAILFAST_SERVER)
        self.assertEqual(rep["verdict"], FAIL)
        self.assertIn("MCP-RUN-EXIT-ERROR", [f["id"] for f in rep["findings"]])

    def test_hang_server_red_light(self):
        rep = self._run_check(HANG_SERVER, timeout=1.5)
        self.assertEqual(rep["verdict"], RED_LIGHT)

    def test_report_markdown(self):
        rep = self._run_check(GOOD_SERVER, env_extra={"FAKE_OPEN": "1"})
        md = to_markdown(rep)
        self.assertIn("MCP 服务器实测体检报告", md)
        self.assertIn("单次体检快照", md)


class TestInstallLayer(unittest.TestCase):
    def test_local_pkg_install(self):
        pkg = tempfile.mkdtemp(prefix="mcpchk_pkg_")
        target = tempfile.mkdtemp(prefix="mcpchk_tgt_")
        os.makedirs(os.path.join(pkg, "fake_mcp_srv"))
        with open(os.path.join(pkg, "pyproject.toml"), "w") as f:
            f.write('[project]\nname = "fake-mcp-srv"\nversion = "0.1.0"\n')
        with open(os.path.join(pkg, "fake_mcp_srv", "__init__.py"), "w") as f:
            f.write("")
        ok_executed, ok, elapsed, findings = check_install("pypi", pkg, target)
        try:
            self.assertTrue(ok_executed)
            self.assertTrue(ok, "本地包隔离安装应成功")
            self.assertEqual(findings, [])
        finally:
            _cleanup(pkg)
            _cleanup(target)


def _cleanup(path):
    import shutil
    shutil.rmtree(path, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
