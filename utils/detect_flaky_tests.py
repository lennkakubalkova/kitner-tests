#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
detect_flaky_tests.py
---------------------
Spustí automatizované testy N-krát za sebou (výchozí: 3×), porovná výsledky
jednotlivých testů napříč běhy a označí všechny náhodně padající (flaky) testy,
jejichž výsledek se mezi běhy liší (střídavě prošel / spadl).

Výsledky uloží do:
- `docs/flaky_report.json` (strukturovaný přehled 3× běhu s přesným `soubor:řádek` a vzorem `P / F / P`),
- `reports/run_history.json` (připojí běhy do rolling historie),
a přegeneruje `docs/tests_asserts_overview.html`, aniž by přepisoval `reports/junit_temp_report.xml`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from utils.generate_tests_asserts_report import (  # noqa: E402
    _build_test_location_index,
    collect_project_inventory,
    configure_console_encoding,
    generate_report,
)


def parse_junit_outcomes(junit_path: str, loc_index: dict[str, dict]) -> tuple[dict[str, dict], dict]:
    """Načte výsledky všech testů z JUnit XML a namapuje je na `soubor:řádek`."""
    outcomes: dict[str, dict] = {}
    summary = {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0, "duration_sec": 0.0}
    if not os.path.exists(junit_path):
        return outcomes, summary

    tree = ET.parse(junit_path)
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))

    for suite in suites:
        try:
            summary["duration_sec"] += float(suite.get("time") or 0.0)
        except ValueError:
            pass
        for tc in suite.findall("testcase"):
            summary["total"] += 1
            raw_name = tc.get("name") or ""
            clean_name = raw_name.split("[")[0]
            classname = tc.get("classname") or ""
            fname_guess = ""
            for part in classname.split("."):
                if part.startswith("test_"):
                    fname_guess = f"{part}.py"
                    break

            matched = loc_index.get(f"{fname_guess}::{clean_name}") or loc_index.get(clean_name)
            rel_file = matched["rel_path"] if matched else (f"tests/{fname_guess}" if fname_guess else "tests/")
            line_no = matched["line"] if matched else 1
            key = f"{rel_file}::{clean_name}"

            fail_el = tc.find("failure")
            err_el = tc.find("error")
            skip_el = tc.find("skipped")
            if fail_el is not None:
                status = "failed"
                summary["failed"] += 1
                msg = (fail_el.get("message") or fail_el.text or "").strip().splitlines()[0][:200]
            elif err_el is not None:
                status = "error"
                summary["errors"] += 1
                msg = (err_el.get("message") or err_el.text or "").strip().splitlines()[0][:200]
            elif skip_el is not None:
                status = "skipped"
                summary["skipped"] += 1
                msg = ""
            else:
                status = "passed"
                summary["passed"] += 1
                msg = ""

            outcomes[key] = {
                "file": rel_file,
                "line": line_no,
                "name": clean_name,
                "raw_name": raw_name,
                "status": status,
                "message": msg,
            }

    summary["duration_sec"] = round(summary["duration_sec"], 2)
    return outcomes, summary


def status_short(status: str) -> str:
    return {"passed": "P", "failed": "F", "error": "E", "skipped": "S"}.get(status, "?")


def run_flaky_detection(
    target: str = "tests",
    runs: int = 3,
    k_expr: str | None = None,
    output_rel: str = os.path.join("docs", "flaky_report.json"),
    update_overview: bool = True,
) -> dict:
    """Spustí testy `runs`-krát za sebou a vyhodnotí náhodně padající (flaky) testy."""
    inventory = collect_project_inventory(PROJECT_ROOT)
    loc_index = _build_test_location_index(inventory["tests"])

    reports_dir = os.path.join(PROJECT_ROOT, "reports")
    os.makedirs(reports_dir, exist_ok=True)

    python_exe = sys.executable
    run_records: list[dict] = []
    per_test: dict[str, dict] = {}
    started_at = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    t0_all = time.time()

    print("=" * 78)
    print(f"DETEKCE NÁHODNĚ PADAJÍCÍCH (FLAKY) TESTŮ ({runs}× za sebou)")
    print("=" * 78)
    print(f"Cíl:        {target}" + (f" (-k {k_expr})" if k_expr else ""))
    print(f"Start:      {started_at}")
    print("-" * 78)

    for run_idx in range(1, runs + 1):
        junit_file = os.path.join(reports_dir, f"flaky_run_{run_idx}.xml")
        if os.path.exists(junit_file):
            try:
                os.remove(junit_file)
            except OSError:
                pass

        cmd = [
            python_exe,
            "-m",
            "pytest",
            target,
            f"--junitxml={junit_file}",
            "--tb=short",
            "-q",
        ]
        if k_expr:
            cmd.extend(["-k", k_expr])

        print(f"▶ Běh {run_idx}/{runs}: spouštím pytest ({target})...")
        t_start = time.time()
        proc = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True)
        elapsed = round(time.time() - t_start, 2)

        outcomes, summary = parse_junit_outcomes(junit_file, loc_index)
        run_ts = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        print(
            f"  ✓ Běh {run_idx}/{runs} dokončen za {elapsed} s | "
            f"celkem: {summary['total']}, prošlo: {summary['passed']}, "
            f"spadlo: {summary['failed'] + summary['errors']}"
        )

        run_records.append({
            "run": run_idx,
            "timestamp": run_ts,
            "duration_sec": elapsed,
            "exit_code": proc.returncode,
            **summary,
            "outcomes": {k: v["status"] for k, v in outcomes.items()},
        })

        for key, info in outcomes.items():
            entry = per_test.setdefault(
                key,
                {
                    "key": key,
                    "file": info["file"],
                    "line": info["line"],
                    "name": info["name"],
                    "statuses": [],
                    "last_error": "",
                },
            )
            entry["statuses"].append(info["status"])
            if info["message"]:
                entry["last_error"] = info["message"]

    # Klasifikace testů napříč běhy
    flaky_tests: list[dict] = []
    stable_passed: list[dict] = []
    stable_failed: list[dict] = []

    for key in sorted(per_test.keys()):
        item = per_test[key]
        statuses = item["statuses"]
        passes = sum(1 for st in statuses if st == "passed")
        fails = sum(1 for st in statuses if st in ("failed", "error"))
        pattern = " / ".join(status_short(st) for st in statuses)

        record = {
            "file": item["file"],
            "line": item["line"],
            "name": item["name"],
            "runs": len(statuses),
            "passes": passes,
            "fails": fails,
            "statuses": statuses,
            "pattern": pattern,
            "last_error": item["last_error"],
        }
        if passes > 0 and fails > 0:
            flaky_tests.append(record)
        elif fails > 0:
            stable_failed.append(record)
        else:
            stable_passed.append(record)

    finished_at = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    total_elapsed = round(time.time() - t0_all, 2)

    report = {
        "schema_version": 1,
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_sec": total_elapsed,
        "target": target,
        "k_filter": k_expr or "",
        "runs_count": runs,
        "tests_evaluated": len(per_test),
        "flaky_count": len(flaky_tests),
        "stable_passed_count": len(stable_passed),
        "stable_failed_count": len(stable_failed),
        "flaky_tests": flaky_tests,
        "stable_failed_tests": stable_failed,
        "runs": [
            {k: v for k, v in r.items() if k != "outcomes"}
            for r in run_records
        ],
    }

    output_abs = output_rel if os.path.isabs(output_rel) else os.path.join(PROJECT_ROOT, output_rel)
    os.makedirs(os.path.dirname(output_abs), exist_ok=True)
    with open(output_abs, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # Doplní všechny 3 běhy do rolling historie `reports/run_history.json` (pokud běžela celá sada `tests`)
    if os.path.normpath(target) == "tests" and not k_expr:
        history_path = os.path.join(reports_dir, "run_history.json")
        history: list[dict] = []
        if os.path.exists(history_path):
            try:
                with open(history_path, "r", encoding="utf-8") as hf:
                    loaded = json.load(hf)
                    if isinstance(loaded, list):
                        history = loaded
            except Exception:
                history = []
        for rec in run_records:
            rid = f"flaky:{started_at}:run{rec['run']}:{rec['total']}:{rec['passed']}:{rec['failed'] + rec['errors']}"
            history.append({
                "run_id": rid,
                "timestamp": rec["timestamp"],
                "total": rec["total"],
                "passed": rec["passed"],
                "failed": rec["failed"] + rec["errors"],
                "outcomes": rec["outcomes"],
            })
        history = history[-20:]
        try:
            with open(history_path, "w", encoding="utf-8") as hf:
                json.dump(history, hf, ensure_ascii=False, indent=2)
        except OSError:
            pass

    print("-" * 78)
    print(
        f"VÝSLEDEK ({runs}× běh, {total_elapsed} s): "
        f"vyhodnoceno {len(per_test)} testů | "
        f"FLAKY: {len(flaky_tests)} | "
        f"stabilně prošlo: {len(stable_passed)} | "
        f"stabilně spadlo: {len(stable_failed)}"
    )
    if flaky_tests:
        print("\n⚠️ NALEZENÉ NÁHODNĚ PADAJÍCÍ (FLAKY) TESTY:")
        for ft in flaky_tests:
            print(f"  - {ft['file']}:L{ft['line']} · {ft['name']} [{ft['pattern']}] ({ft['passes']}P / {ft['fails']}F)")
    else:
        print("\n✅ Žádný test neměl rozdílný výsledek napříč všemi běhy.")
    print(f"Uloženo do: {output_abs}")
    print("=" * 78)

    if update_overview:
        generate_report(
            project_root=PROJECT_ROOT,
            trigger=f"flaky-detector:{runs}x",
            quiet=True,
            write_run_log=True,
        )

    return report


def main() -> None:
    configure_console_encoding()
    parser = argparse.ArgumentParser(
        description="Spustí pytest N-krát za sebou (výchozí 3×) a označí náhodně padající (flaky) testy."
    )
    parser.add_argument("--target", default="tests", help="Cíl pro pytest (výchozí: tests).")
    parser.add_argument("--runs", type=int, default=3, help="Počet opakovaných běhů (výchozí: 3).")
    parser.add_argument("-k", dest="k_expr", default=None, help="Volitelný pytest -k filtr.")
    parser.add_argument(
        "--output",
        default=os.path.join("docs", "flaky_report.json"),
        help="Cesta k výstupnímu JSON reportu (výchozí: docs/flaky_report.json).",
    )
    parser.add_argument("--no-overview", action="store_true", help="Nepřegenerovávat docs/tests_asserts_overview.html.")
    args = parser.parse_args()

    run_flaky_detection(
        target=args.target,
        runs=max(2, args.runs),
        k_expr=args.k_expr,
        output_rel=args.output,
        update_overview=not args.no_overview,
    )


if __name__ == "__main__":
    main()
