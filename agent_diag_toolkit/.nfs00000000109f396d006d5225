"""命令行入口：agent-diag run <path> [--suite ...] [--compare ...] [--save-baseline ...]

drift-watch 能力内置于 --compare / --save-baseline / --update-baseline：
- 出现新高危时退出码非零，定时任务可直接报警；
- --update-baseline 只在无新高危时接受新基线，报警不会重置基线。
"""

import argparse
import json
import os
import sys

from . import __version__
from .engine import Report, SuiteResult, compare_reports, load_baseline, save_baseline
from .suites import ALL_SUITES, SUITES


def run_suites(root: str, suite_names: list) -> Report:
    names = suite_names or [s.name for s in ALL_SUITES]
    unknown = [n for n in names if n not in SUITES]
    if unknown:
        raise SystemExit(f"未知套件：{', '.join(unknown)}。可用：{', '.join(SUITES)}")
    results = [SUITES[n].run(root) for n in names]
    return Report(root=os.path.abspath(root), results=results)


def write_report(report: Report, out_dir: str) -> tuple:
    os.makedirs(out_dir, exist_ok=True)
    md_path = os.path.join(out_dir, "diag_report.md")
    json_path = os.path.join(out_dir, "diag_report.json")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(report.to_markdown())
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(report.to_json())
    return md_path, json_path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="agent-diag", description="智能体诊断工具包：11 件只读体检算子")
    ap.add_argument("path", help="被检项目目录")
    ap.add_argument("--suite", action="append", help="只跑指定套件（可多次）")
    ap.add_argument("--compare", help="对比基线/上次报告 JSON（漂移监测）")
    ap.add_argument("--save-baseline", help="把本次报告存为基线")
    ap.add_argument("--update-baseline", help="无新高危时才更新基线（基线保护）")
    ap.add_argument("--out-dir", default="diag_reports", help="报告输出目录")
    ap.add_argument("--version", action="version", version=f"agent-diag-toolkit {__version__}")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.path):
        raise SystemExit(f"目录不存在：{args.path}")

    report = run_suites(args.path, args.suite)
    md_path, json_path = write_report(report, args.out_dir)

    print(report.to_markdown().splitlines()[0])
    print(f"报告：{md_path}")
    print(f"JSON：{json_path}")

    exit_code = 0
    if args.compare:
        baseline = load_baseline(args.compare)
        cmp_result = compare_reports(baseline, json.loads(report.to_json()))
        print("\n[漂移对比]")
        print(f"  新增：{len(cmp_result['added'])}  已解决：{len(cmp_result['resolved'])}"
              f"  严重度变化：{len(cmp_result['changed'])}  持续：{len(cmp_result['persisting'])}")
        for k in sorted(cmp_result["added"]):
            print(f"  + {k}")
        for k in sorted(cmp_result["resolved"]):
            print(f"  - {k}（已解决）")
        if cmp_result["has_new_high"]:
            print("  ⚠ 出现新的高危发现，验收不通过。")
            exit_code = 1
        if args.update_baseline:
            if not cmp_result["has_new_high"]:
                save_baseline(args.update_baseline, report.to_json())
                print(f"  基线已更新：{args.update_baseline}")
            else:
                print(f"  存在新高危，基线保持不变（基线保护）：{args.update_baseline}")
                exit_code = 1
    elif args.save_baseline:
        save_baseline(args.save_baseline, report.to_json())
        print(f"基线已保存：{args.save_baseline}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
