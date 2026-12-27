#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""agent-diag-toolkit MCP stdio 服务入口（纯标准库，零依赖）

把 11 件只读体检算子暴露为 MCP 工具，协议实现为最小 JSON-RPC 2.0 stdio
循环（initialize / tools/list / tools/call / ping），不引入 mcp SDK，
维持「纯标准库、零依赖、不新增服务进程」的轻量化铁律。

只读边界：本入口只做文件级只读体检，不写报告文件、不改被检项目；
报告落盘与基线管理请用 agent-diag CLI。

用法（MCP 客户端配置）：
  {
    "mcpServers": {
      "agent-diag-toolkit": {"command": "agent-diag-mcp-server"}
    }
  }
或安装后直接运行：
  agent-diag-mcp-server
"""
import json
import sys

from agent_diag_toolkit.cli import run_suites
from agent_diag_toolkit.suites import SUITES

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "agent-diag-toolkit", "version": "1.0.0"}

_RUN_SCHEMA = {
    "type": "object",
    "properties": {
        "root": {"type": "string", "description": "被检项目目录（只读扫描，不修改任何文件）"},
        "suites": {
            "type": "array", "items": {"type": "string"},
            "description": "只跑指定套件（可多个）；缺省跑全部 11 件",
        },
    },
    "required": ["root"],
}

_EMPTY_SCHEMA = {"type": "object", "properties": {}}

TOOLS = [
    {"name": "diag_run",
     "description": "对指定项目目录跑只读体检（11 件算子：提示注入/成本/时延/记忆持久化/检索质量等），返回分级发现汇总",
     "inputSchema": _RUN_SCHEMA},
    {"name": "diag_list_suites",
     "description": "列出可用体检套件名称与说明",
     "inputSchema": _EMPTY_SCHEMA},
]


def _run(tool, args):
    if tool == "diag_run":
        root = args.get("root", "")
        if not root:
            return "缺少必填参数: root", True
        import os
        if not os.path.isdir(root):
            return "目录不存在：%s" % root, True
        try:
            report = run_suites(root, args.get("suites") or None)
        except SystemExit as exc:
            return "参数错误: %s" % exc, True
        return report.to_json(), False
    if tool == "diag_list_suites":
        suites = [{"name": s.name, "title": s.title} for s in SUITES.values()]
        return json.dumps(suites, ensure_ascii=False), False
    return "unknown tool: %s" % tool, True


def _handle(msg):
    """处理一条 JSON-RPC 请求；通知返回 None。"""
    method = msg.get("method", "")
    mid = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        version = params.get("protocolVersion", PROTOCOL_VERSION)
        return _ok(mid, {
            "protocolVersion": version if str(version).startswith("2024-") else PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        return _ok(mid, {"tools": TOOLS})
    if method == "tools/call":
        text, is_error = _run(params.get("name", ""), params.get("arguments") or {})
        return _ok(mid, {"content": [{"type": "text", "text": text}], "isError": is_error})
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": "method not found: %s" % method}}
    return None


def _ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main():
    """stdio 主循环：每行一条 JSON-RPC 消息，响应单行 JSON 写回 stdout。"""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = _handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
