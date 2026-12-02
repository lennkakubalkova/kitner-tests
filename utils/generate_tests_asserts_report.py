#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_tests_asserts_report.py
--------------------------------
Statický AST analyzátor všech automatizovaných testů a všech assertů v projektu Kitner.
Vytváří dynamický, interaktivní HTML přehled (výchozí: docs/tests_asserts_overview.html)
s automatickým obnovováním každých 10 sekund (Auto-refresh 10s).

Evidence zahrnuje:
- Všechny testovací soubory (tests/test_*.py), třídy, testovací funkce, řádky a fixtures.
- Všechny přímé aserce v testech:
  * Playwright web-first `expect(...)` (včetně matcheru a cíle)
  * Python `assert ...` (včetně podmínky a chybové zprávy)
  * Síťové/událostní/výjimkové kontroly (`expect_response`, `expect_navigation`, `expect_event`, `pytest.raises`)
- Nepřímé aserce zapouzdřené v metodách Page Objectů (pages/*.py) volaných z testů.
- Mapování na User Stories (US-01 až US-19) a ID test casů (TC-xx / CRS-xx / ...).
- Kontrolu kvality pravidel projektu (chybějící asserty, pevné čekání, přímé lokátory, mockování, skip/xfail).

Použití:
    python utils/generate_tests_asserts_report.py
    python utils/generate_tests_asserts_report.py --output docs/tests_asserts_overview.html --refresh 10
    python utils/generate_tests_asserts_report.py --watch --interval 2
"""

import argparse
import ast
import html
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime


# Mapování testovacích souborů na výchozí User Story (shodné s coverage-report)
FILE_DEFAULT_US = {
    "test_portal.py": "US-01",
    "test_registration.py": "US-02",
    "test_login.py": "US-03",
    "test_logout.py": "US-04",
    "test_forgot_password.py": "US-05",
    "test_reset_password.py": "US-06",
    "test_email_verification.py": "US-07",
    "test_resend_verification.py": "US-08",
    "test_course_filter.py": "US-11",
    "test_course_enrollment.py": "US-12",
    "test_my_courses.py": "US-13",
    "test_course_iteration.py": "US-15",
    "test_home_welcome.py": "US-17",
    "test_profile.py": "US-18",
    "test_navigation.py": "US-19",
}


def configure_console_encoding() -> None:
    """Zajistí bezpečný UTF-8 výstup i ve Windows konzoli."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def find_project_root(start_dir: str | None = None) -> str:
    """Najde kořenový adresář projektu (obsahující pytest.ini nebo .git)."""
    curr = os.path.abspath(start_dir or os.getcwd())
    while curr and os.path.dirname(curr) != curr:
        if os.path.exists(os.path.join(curr, "pytest.ini")) or os.path.exists(os.path.join(curr, ".git")):
            return curr
        curr = os.path.dirname(curr)
    return os.path.abspath(start_dir or os.getcwd())


def read_file_safe(filepath: str) -> str:
    """Přečte textový soubor s fallbackem kódování."""
    for enc in ("utf-8", "utf-8-sig", "cp1250", "windows-1250", "latin1"):
        try:
            with open(filepath, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    return ""


def safe_unparse(node: ast.AST | None) -> str:
    """Bezpečně převede AST uzel zpět na Python zdrojový kód."""
    if node is None:
        return ""
    try:
        return ast.unparse(node).strip()
    except Exception:
        return ""


def get_git_info(project_root: str) -> dict:
    """Načte aktuální Git větev a krátký commit hash pro metadata přehledu."""
    info = {"branch": "unknown", "commit": "unknown", "dirty": False}
    try:
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if branch.returncode == 0:
            info["branch"] = branch.stdout.strip()

        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if commit.returncode == 0:
            info["commit"] = commit.stdout.strip()

        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if status.returncode == 0 and status.stdout.strip():
            info["dirty"] = True
    except Exception:
        pass
    return info


def is_expect_call_chain(node: ast.Call) -> tuple[bool, str, str]:
    """
    Rozpozná Playwright web-first volání `expect(target).to_...(...)`
    nebo `expect(target).not_to_...(...)`.
    Vrací (is_expect, target_expr, matcher_name).
    """
    if not isinstance(node.func, ast.Attribute):
        return False, "", ""

    matcher = node.func.attr
    base = node.func.value

    if isinstance(base, ast.Call) and isinstance(base.func, ast.Name) and base.func.id == "expect":
        target = safe_unparse(base.args[0]) if base.args else ""
        return True, target, matcher

    return False, "", ""


def is_context_expect_call(node: ast.Call) -> tuple[bool, str, str]:
    """
    Rozpozná kontextová očekávání Playwrightu/pytestu:
    `page.expect_response(...)`, `page.expect_navigation(...)`, `page.expect_event(...)`,
    `page.expect_popup(...)`, `pytest.raises(...)`.
    """
    if isinstance(node.func, ast.Attribute):
        attr = node.func.attr
        if attr.startswith("expect_"):
            owner = safe_unparse(node.func.value)
            return True, f"{owner}.{attr}", attr
        if attr == "raises" and isinstance(node.func.value, ast.Name) and node.func.value.id == "pytest":
            exc = safe_unparse(node.args[0]) if node.args else "Exception"
            return True, f"pytest.raises({exc})", "raises"
    return False, "", ""


def extract_assertions_from_ast_node(func_node: ast.AST, rel_path: str) -> list[dict]:
    """
    Projde tělo funkce (testu nebo Page Object metody) a v pořadí řádků vytěží
    všechny přímé aserce (`assert`, `expect(...)`, `expect_response(...)`, `pytest.raises(...)`).
    """
    assertions: list[dict] = []
    seen_spans: set[tuple[int, int, str]] = set()

    for node in ast.walk(func_node):
        if isinstance(node, ast.Assert):
            line = getattr(node, "lineno", 0)
            col = getattr(node, "col_offset", 0)
            expr = safe_unparse(node.test)
            msg = safe_unparse(node.msg) if node.msg else ""
            key = (line, col, "python_assert")
            if key not in seen_spans:
                seen_spans.add(key)
                assertions.append({
                    "line": line,
                    "file": rel_path,
                    "kind": "python_assert",
                    "kind_label": "Python assert",
                    "matcher": "assert",
                    "target": expr,
                    "expression": f"assert {expr}" + (f", {msg}" if msg else ""),
                    "message": msg.strip("'\"") if msg else "",
                })
        elif isinstance(node, ast.Call):
            is_exp, target, matcher = is_expect_call_chain(node)
            if is_exp:
                line = getattr(node, "lineno", 0)
                col = getattr(node, "col_offset", 0)
                full_expr = safe_unparse(node)
                key = (line, col, "playwright_expect")
                if key not in seen_spans:
                    seen_spans.add(key)
                    assertions.append({
                        "line": line,
                        "file": rel_path,
                        "kind": "playwright_expect",
                        "kind_label": "Playwright expect",
                        "matcher": matcher,
                        "target": target,
                        "expression": full_expr,
                        "message": "",
                    })
                continue

            is_ctx, target, matcher = is_context_expect_call(node)
            if is_ctx:
                line = getattr(node, "lineno", 0)
                col = getattr(node, "col_offset", 0)
                full_expr = safe_unparse(node)
                key = (line, col, "context_expect")
                if key not in seen_spans:
                    seen_spans.add(key)
                    assertions.append({
                        "line": line,
                        "file": rel_path,
                        "kind": "context_expect",
                        "kind_label": "Event / Exception expect",
                        "matcher": matcher,
                        "target": target,
                        "expression": full_expr,
                        "message": "",
                    })

    assertions.sort(key=lambda a: (a["line"], a["expression"]))
    return assertions


def scan_page_object_assertions(project_root: str) -> dict[str, list[dict]]:
    """
    Analyzuje všechny metody v `pages/*.py` a vyhledá v nich zapouzdřené aserce
    (`expect(...)`, `assert`). Výstup mapuje `method_name -> seznam záznamů s třídou a asercemi`.
    """
    pages_dir = os.path.join(project_root, "pages")
    method_map: dict[str, list[dict]] = {}
    if not os.path.exists(pages_dir):
        return method_map

    for root, _, files in os.walk(pages_dir):
        for fname in sorted(files):
            if not fname.endswith(".py") or fname == "__init__.py":
                continue
            fpath = os.path.join(root, fname)
            rel_path = os.path.relpath(fpath, project_root).replace("\\", "/")
            source = read_file_safe(fpath)
            try:
                tree = ast.parse(source, filename=fpath)
            except SyntaxError:
                continue

            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            if item.name.startswith("__"):
                                continue
                            po_asserts = extract_assertions_from_ast_node(item, rel_path)
                            if po_asserts:
                                method_map.setdefault(item.name, []).append({
                                    "class_name": node.name,
                                    "method_name": item.name,
                                    "file": rel_path,
                                    "line": item.lineno,
                                    "assertions": po_asserts,
                                })
    return method_map


def detect_quality_flags(func_node: ast.FunctionDef, direct_assertions: list[dict], po_assertions: list[dict]) -> list[dict]:
    """Ověří kvalitativní pravidla projektu (AGENTS.md) nad konkrétní testovací funkcí."""
    flags: list[dict] = []

    if not direct_assertions and not po_assertions:
        flags.append({"level": "error", "text": "Test neobsahuje žádný assert ani expect!"})

    has_conditional_assert = False
    has_fixed_wait = False
    has_direct_locator = False
    has_mocking = False
    has_skip_xfail = False

    # Kontrola dekorátorů (skip/xfail)
    for dec in func_node.decorator_list:
        dec_src = safe_unparse(dec)
        if re.search(r"mark\.(skip|skipif|xfail)\b", dec_src):
            has_skip_xfail = True

    for node in ast.walk(func_node):
        if isinstance(node, ast.If):
            # Kontrola, zda v obou větvích if/else nebo uvnitř if je assert/expect
            body_has_assert = any(isinstance(sub, ast.Assert) for sub in ast.walk(node))
            if body_has_assert:
                has_conditional_assert = True
        elif isinstance(node, ast.Call):
            call_src = safe_unparse(node.func)
            if call_src.endswith("time.sleep") or call_src.endswith(".wait_for_timeout"):
                has_fixed_wait = True
            if re.search(r"\bpage\.(locator|get_by_\w+)$", call_src):
                has_direct_locator = True
            if call_src.endswith("page.route"):
                has_mocking = True
            if re.search(r"\bpytest\.(skip|xfail)$", call_src):
                has_skip_xfail = True

    if has_fixed_wait:
        flags.append({"level": "error", "text": "Zakázané pevné čekání (time.sleep / wait_for_timeout)"})
    if has_direct_locator:
        flags.append({"level": "error", "text": "Přímý lokátor v testu (page.locator / page.get_by_*)"})
    if has_mocking:
        flags.append({"level": "error", "text": "Zakázané mockování odpovědí serveru (page.route)"})
    if has_skip_xfail:
        flags.append({"level": "error", "text": "Maskování testu přes skip / xfail"})
    if has_conditional_assert:
        flags.append({"level": "warn", "text": "Podmíněná aserce uvnitř if bloku"})

    return flags


def parse_docstring_metadata(docstring: str, filename: str, func_name: str, file_header: str) -> dict:
    """Extrahuje ID testu, User Story, stručný popis, kroky a očekávaný výsledek z docstringu."""
    doc = (docstring or "").strip()
    lines = [ln.strip() for ln in doc.splitlines() if ln.strip()]
    summary = lines[0] if lines else func_name.replace("_", " ")

    # TC / test ID
    tc_match = re.search(r"\b((?:TC|CRS|REG|LOG|POR|PRF|MYC|RST)[-_]?\d+)\b", doc, re.IGNORECASE)
    tc_id = tc_match.group(1).upper().replace("_", "-") if tc_match else ""

    # User Story ID
    us_id = ""
    if filename == "test_courses.py":
        m = re.search(r"\bUS-(09|10|11|12|14|15|16)\b", doc, re.IGNORECASE)
        if m:
            us_id = f"US-{int(m.group(1)):02d}"
        elif "create_course" in func_name:
            us_id = "US-14"
        else:
            us_id = "US-09"
    elif filename in FILE_DEFAULT_US:
        us_id = FILE_DEFAULT_US[filename]
    else:
        m = re.search(r"\bUS-(\d{2})\b", doc, re.IGNORECASE) or re.search(r"\bUS[-_]?(\d+)\b", doc + " " + file_header, re.IGNORECASE)
        if m:
            us_id = f"US-{int(m.group(1)):02d}"

    # Kroky
    steps: list[str] = []
    steps_match = re.search(r"(?:Kroky|Kontroly|Steps):\s*\n((?:\s*\d+\..*?\n?)+)", doc, re.IGNORECASE)
    if steps_match:
        for ln in steps_match.group(1).splitlines():
            clean = re.sub(r"^\s*\d+\.\s*", "", ln).strip()
            if clean:
                steps.append(clean)

    # Očekávaný výsledek
    expected = ""
    exp_match = re.search(r"(?:Očekávaný výsledek|Expected result):\s*(.*?)(?:\n\s*\n|\Z)", doc, re.IGNORECASE | re.DOTALL)
    if exp_match:
        expected = " ".join(ln.strip() for ln in exp_match.group(1).splitlines() if ln.strip())

    return {
        "summary": summary,
        "tc_id": tc_id,
        "us_id": us_id or "Nezařazeno",
        "steps": steps,
        "expected": expected,
    }


def extract_page_object_calls(func_node: ast.AST, po_method_map: dict[str, list[dict]]) -> list[dict]:
    """
    Identifikuje volání metod Page Objectů uvnitř testu, které samy zapouzdřují aserce
    (např. `my_courses_page.navigate_from_menu()`, `courses_page.search_courses(...)`).
    """
    indirect_assertions: list[dict] = []
    seen_calls: set[tuple[int, str]] = set()

    # Zjistí lokální proměnné a jejich odhadovanou třídu Page Objectu (`x = SomePage(page)`)
    var_to_class: dict[str, str] = {}
    for node in ast.walk(func_node):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            var_name = node.targets[0].id
            val = node.value
            # Podpora `x = SomePage(page)` i `x = SomePage(page).open()`
            if isinstance(val, ast.Call):
                if isinstance(val.func, ast.Name) and val.func.id.endswith("Page"):
                    var_to_class[var_name] = val.func.id
                elif isinstance(val.func, ast.Attribute) and isinstance(val.func.value, ast.Call):
                    inner = val.func.value
                    if isinstance(inner.func, ast.Name) and inner.func.id.endswith("Page"):
                        var_to_class[var_name] = inner.func.id

    for node in ast.walk(func_node):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            method_name = node.func.attr
            if method_name not in po_method_map:
                continue

            receiver_node = node.func.value
            receiver = safe_unparse(receiver_node)
            expected_class = var_to_class.get(receiver)
            if not expected_class and isinstance(receiver_node, ast.Call) and isinstance(receiver_node.func, ast.Name):
                if receiver_node.func.id.endswith("Page"):
                    expected_class = receiver_node.func.id

            candidates = po_method_map[method_name]
            if expected_class:
                # Přesná shoda na konkrétní Page Object nebo sdílenou nadtřídu BasePage
                matched = [c for c in candidates if c["class_name"] in (expected_class, "BasePage")]
                if not matched:
                    continue
            else:
                # Bez známé třídy nepřiřazujeme generickou metodu `open` z jiné stránky
                if method_name == "open":
                    continue
                matched = candidates

            line = getattr(node, "lineno", 0)
            key = (line, f"{receiver}.{method_name}")
            if key in seen_calls:
                continue
            seen_calls.add(key)

            po_entry = matched[0]
            for po_a in po_entry["assertions"]:
                indirect_assertions.append({
                    "line": line,
                    "file": po_entry["file"],
                    "po_line": po_a["line"],
                    "kind": "po_assert",
                    "kind_label": "Page Object assert",
                    "matcher": po_a["matcher"],
                    "target": f"{po_entry['class_name']}.{method_name}() -> {po_a['target']}",
                    "expression": f"{receiver}.{method_name}()  ⟶  {po_a['expression']}",
                    "message": f"Zapouzdřeno v {po_entry['file']}:L{po_a['line']}",
                })

    indirect_assertions.sort(key=lambda a: (a["line"], a["po_line"]))
    return indirect_assertions


def collect_project_inventory(project_root: str) -> dict:
    """Naskenuje všechny testovací soubory v `tests/` a Page Objecty v `pages/`."""
    tests_dir = os.path.join(project_root, "tests")
    po_method_map = scan_page_object_assertions(project_root)

    files_inventory: list[dict] = []
    all_tests: list[dict] = []
    all_assertions: list[dict] = []

    if os.path.exists(tests_dir):
        test_files = sorted(
            f for f in os.listdir(tests_dir)
            if f.startswith("test_") and f.endswith(".py")
        )
    else:
        test_files = []

    for fname in test_files:
        fpath = os.path.join(tests_dir, fname)
        rel_path = os.path.relpath(fpath, project_root).replace("\\", "/")
        source = read_file_safe(fpath)
        try:
            tree = ast.parse(source, filename=fpath)
        except SyntaxError as exc:
            files_inventory.append({
                "filename": fname,
                "rel_path": rel_path,
                "tests": [],
                "direct_assert_count": 0,
                "po_assert_count": 0,
                "parse_error": str(exc),
            })
            continue

        file_header = ast.get_docstring(tree) or source[:600]
        file_tests: list[dict] = []

        def _process_test_func(func_node: ast.FunctionDef, class_name: str = "") -> None:
            if not func_node.name.startswith("test_"):
                return
            doc = ast.get_docstring(func_node) or ""
            meta = parse_docstring_metadata(doc, fname, func_node.name, file_header)

            fixtures = [
                arg.arg for arg in func_node.args.args
                if arg.arg != "self"
            ]
            decorators = [safe_unparse(d) for d in func_node.decorator_list]
            direct_asserts = extract_assertions_from_ast_node(func_node, rel_path)
            po_asserts = extract_page_object_calls(func_node, po_method_map)
            flags = detect_quality_flags(func_node, direct_asserts, po_asserts)

            test_id = f"{rel_path}::{class_name}::{func_node.name}" if class_name else f"{rel_path}::{func_node.name}"

            test_record = {
                "id": test_id,
                "file": fname,
                "rel_path": rel_path,
                "class_name": class_name,
                "name": func_node.name,
                "line": func_node.lineno,
                "end_line": getattr(func_node, "end_lineno", func_node.lineno),
                "us_id": meta["us_id"],
                "tc_id": meta["tc_id"],
                "summary": meta["summary"],
                "steps": meta["steps"],
                "expected": meta["expected"],
                "fixtures": fixtures,
                "decorators": decorators,
                "direct_assertions": direct_asserts,
                "po_assertions": po_asserts,
                "total_assertions": len(direct_asserts) + len(po_asserts),
                "flags": flags,
            }
            file_tests.append(test_record)
            all_tests.append(test_record)

            for a in direct_asserts + po_asserts:
                all_assertions.append({
                    **a,
                    "test_id": test_id,
                    "test_name": func_node.name,
                    "test_file": fname,
                    "us_id": meta["us_id"],
                    "tc_id": meta["tc_id"],
                })

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        _process_test_func(item, class_name=node.name)
            elif isinstance(node, ast.FunctionDef):
                _process_test_func(node, class_name="")

        files_inventory.append({
            "filename": fname,
            "rel_path": rel_path,
            "tests": file_tests,
            "direct_assert_count": sum(len(t["direct_assertions"]) for t in file_tests),
            "po_assert_count": sum(len(t["po_assertions"]) for t in file_tests),
            "parse_error": None,
        })

    # Souhrnné metriky
    playwright_expects = sum(1 for a in all_assertions if a["kind"] == "playwright_expect")
    python_asserts = sum(1 for a in all_assertions if a["kind"] == "python_assert")
    context_expects = sum(1 for a in all_assertions if a["kind"] == "context_expect")
    po_asserts_total = sum(1 for a in all_assertions if a["kind"] == "po_assert")
    direct_total = playwright_expects + python_asserts + context_expects

    us_breakdown: dict[str, dict] = {}
    for t in all_tests:
        us = t["us_id"]
        entry = us_breakdown.setdefault(us, {
            "us_id": us,
            "tests": 0,
            "direct_asserts": 0,
            "po_asserts": 0,
            "files": set(),
        })
        entry["tests"] += 1
        entry["direct_asserts"] += len(t["direct_assertions"])
        entry["po_asserts"] += len(t["po_assertions"])
        entry["files"].add(t["file"])

    us_list = sorted(
        (
            {
                **v,
                "files": sorted(v["files"]),
                "total_asserts": v["direct_asserts"] + v["po_asserts"],
            }
            for v in us_breakdown.values()
        ),
        key=lambda x: (x["us_id"] == "Nezařazeno", x["us_id"]),
    )

    po_summary = []
    for method_name, entries in sorted(po_method_map.items()):
        for e in entries:
            po_summary.append({
                "class_name": e["class_name"],
                "method_name": e["method_name"],
                "file": e["file"],
                "line": e["line"],
                "assert_count": len(e["assertions"]),
                "assertions": e["assertions"],
            })

    total_flags = sum(len(t["flags"]) for t in all_tests)
    error_flags = sum(1 for t in all_tests for fl in t["flags"] if fl["level"] == "error")

    return {
        "generated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
        "generated_iso": datetime.now().isoformat(),
        "git": get_git_info(project_root),
        "summary": {
            "files_count": len(files_inventory),
            "tests_count": len(all_tests),
            "direct_asserts": direct_total,
            "playwright_expects": playwright_expects,
            "python_asserts": python_asserts,
            "context_expects": context_expects,
            "po_asserts": po_asserts_total,
            "total_asserts": len(all_assertions),
            "avg_asserts_per_test": round(len(all_assertions) / len(all_tests), 2) if all_tests else 0.0,
            "us_count": len([u for u in us_list if u["us_id"] != "Nezařazeno"]),
            "total_flags": total_flags,
            "error_flags": error_flags,
        },
        "files": files_inventory,
        "tests": all_tests,
        "assertions": all_assertions,
        "us_breakdown": us_list,
        "page_objects": po_summary,
    }


def render_html(inventory: dict, refresh_seconds: int = 10) -> str:
    """Vygeneruje moderní, interaktivní HTML přehled s Auto-refreshem po N sekundách."""
    s = inventory["summary"]
    git = inventory["git"]
    dirty_badge = '<span class="pill pill-warn">lokální neuložené změny</span>' if git["dirty"] else '<span class="pill pill-ok">čistý Git strom</span>'

    file_options = "\n".join(
        f'<option value="{html.escape(f["filename"])}">{html.escape(f["filename"])} ({len(f["tests"])} testů)</option>'
        for f in inventory["files"]
    )
    us_options = "\n".join(
        f'<option value="{html.escape(u["us_id"])}">{html.escape(u["us_id"])} ({u["tests"]} testů / {u["total_asserts"]} assertů)</option>'
        for u in inventory["us_breakdown"]
    )

    # 1. Karty souborů a testů
    file_blocks: list[str] = []
    for fobj in inventory["files"]:
        test_cards: list[str] = []
        for t in fobj["tests"]:
            all_t_asserts = t["direct_assertions"] + t["po_assertions"]
            kinds_set = sorted({a["kind"] for a in all_t_asserts})
            has_flags = "true" if t["flags"] else "false"

            flags_html = ""
            if t["flags"]:
                flag_pills = "".join(
                    f'<span class="pill {"pill-err" if fl["level"] == "error" else "pill-warn"}">{html.escape(fl["text"])}</span>'
                    for fl in t["flags"]
                )
                flags_html = f'<div class="flags-row">{flag_pills}</div>'

            fixtures_html = ""
            if t["fixtures"]:
                fx = "".join(f'<span class="fx-tag">{html.escape(x)}</span>' for x in t["fixtures"])
                fixtures_html = f'<div class="meta-line"><strong>Fixtures:</strong> {fx}</div>'

            expected_html = (
                f'<div class="meta-line"><strong>Očekávaný výsledek:</strong> {html.escape(t["expected"])}</div>'
                if t["expected"]
                else ""
            )

            assert_rows: list[str] = []
            for a in all_t_asserts:
                badge_cls = {
                    "playwright_expect": "badge-expect",
                    "python_assert": "badge-assert",
                    "context_expect": "badge-context",
                    "po_assert": "badge-po",
                }.get(a["kind"], "badge-assert")

                msg_cell = html.escape(a["message"]) if a["message"] else '<span class="muted">—</span>'
                assert_rows.append(
                    f'<tr data-kind="{html.escape(a["kind"])}">'
                    f'<td class="col-line">L{a["line"]}</td>'
                    f'<td><span class="badge {badge_cls}">{html.escape(a["kind_label"])}</span></td>'
                    f'<td class="col-matcher"><code>{html.escape(a["matcher"])}</code></td>'
                    f'<td class="col-expr"><code>{html.escape(a["expression"])}</code></td>'
                    f'<td class="col-msg">{msg_cell}</td>'
                    f"</tr>"
                )

            if assert_rows:
                table_html = (
                    '<table class="assert-table">'
                    "<thead><tr><th>Řádek</th><th>Typ</th><th>Matcher</th><th>Výraz kontroly</th><th>Zpráva / Zdroj</th></tr></thead>"
                    f"<tbody>{''.join(assert_rows)}</tbody>"
                    "</table>"
                )
            else:
                table_html = '<div class="empty-assert">⚠️ V tomto testu nebyly nalezeny žádné aserce!</div>'

            tc_badge = f'<span class="pill pill-tc">{html.escape(t["tc_id"])}</span>' if t["tc_id"] else ""
            us_badge = f'<span class="pill pill-us">{html.escape(t["us_id"])}</span>'
            direct_cnt = len(t["direct_assertions"])
            po_cnt = len(t["po_assertions"])
            cnt_label = f"{direct_cnt} přímých" + (f" + {po_cnt} PO" if po_cnt else "")

            search_blob = " ".join([
                t["file"],
                t["class_name"],
                t["name"],
                t["us_id"],
                t["tc_id"],
                t["summary"],
                t["expected"],
                " ".join(a["expression"] for a in all_t_asserts),
            ]).lower()

            test_cards.append(
                f'<details class="test-card" open '
                f'data-file="{html.escape(t["file"])}" '
                f'data-us="{html.escape(t["us_id"])}" '
                f'data-kinds="{html.escape(",".join(kinds_set))}" '
                f'data-flagged="{has_flags}" '
                f'data-search="{html.escape(search_blob)}">'
                f"<summary>"
                f'<div class="test-summary-left">'
                f'{us_badge}{tc_badge}'
                f'<span class="test-name">{html.escape(t["name"])}</span>'
                f'<span class="line-ref">{html.escape(t["rel_path"])}:L{t["line"]}</span>'
                f"</div>"
                f'<div class="test-summary-right">'
                f'<span class="pill pill-count">{html.escape(cnt_label)}</span>'
                f"</div>"
                f"</summary>"
                f'<div class="test-body">'
                f'<div class="test-desc">{html.escape(t["summary"])}</div>'
                f"{expected_html}"
                f"{fixtures_html}"
                f"{flags_html}"
                f"{table_html}"
                f"</div>"
                f"</details>"
            )

        file_blocks.append(
            f'<section class="file-section" data-file-section="{html.escape(fobj["filename"])}">'
            f'<div class="file-header">'
            f'<div><span class="file-title">📄 {html.escape(fobj["rel_path"])}</span></div>'
            f'<div class="file-stats">'
            f'<span class="pill pill-neutral">{len(fobj["tests"])} testů</span>'
            f'<span class="pill pill-expect">{fobj["direct_assert_count"]} přímých assertů</span>'
            f'<span class="pill pill-po">{fobj["po_assert_count"]} PO assertů</span>'
            f"</div>"
            f"</div>"
            f"{''.join(test_cards)}"
            f"</section>"
        )

    # 2. Kompletní plochý katalog všech assertů
    flat_rows: list[str] = []
    for idx, a in enumerate(inventory["assertions"], 1):
        badge_cls = {
            "playwright_expect": "badge-expect",
            "python_assert": "badge-assert",
            "context_expect": "badge-context",
            "po_assert": "badge-po",
        }.get(a["kind"], "badge-assert")
        search_txt = f"{a['test_file']} {a['test_name']} {a['us_id']} {a['tc_id']} {a['matcher']} {a['expression']} {a['message']}".lower()
        flat_rows.append(
            f'<tr class="flat-row" data-file="{html.escape(a["test_file"])}" '
            f'data-us="{html.escape(a["us_id"])}" data-kind="{html.escape(a["kind"])}" '
            f'data-search="{html.escape(search_txt)}">'
            f"<td>{idx}</td>"
            f'<td><span class="pill pill-us">{html.escape(a["us_id"])}</span></td>'
            f'<td><code>{html.escape(a["test_file"])}:L{a["line"]}</code></td>'
            f'<td><code>{html.escape(a["test_name"])}</code></td>'
            f'<td><span class="badge {badge_cls}">{html.escape(a["kind_label"])}</span></td>'
            f'<td><code>{html.escape(a["expression"])}</code></td>'
            f"</tr>"
        )

    # 3. Statistika podle User Stories
    us_rows: list[str] = []
    for u in inventory["us_breakdown"]:
        files_str = ", ".join(f'<code>{html.escape(fn)}</code>' for fn in u["files"])
        us_rows.append(
            f"<tr>"
            f'<td><span class="pill pill-us">{html.escape(u["us_id"])}</span></td>'
            f'<td class="num">{u["tests"]}</td>'
            f'<td class="num">{u["direct_asserts"]}</td>'
            f'<td class="num">{u["po_asserts"]}</td>'
            f'<td class="num"><strong>{u["total_asserts"]}</strong></td>'
            f"<td>{files_str}</td>"
            f"</tr>"
        )

    # 4. Statistika Page Object assertů
    po_rows: list[str] = []
    for p in inventory["page_objects"]:
        exprs = "<br>".join(f'<code>L{a["line"]}: {html.escape(a["expression"])}</code>' for a in p["assertions"])
        po_rows.append(
            f"<tr>"
            f'<td><strong>{html.escape(p["class_name"])}.{html.escape(p["method_name"])}()</strong></td>'
            f'<td><code>{html.escape(p["file"])}:L{p["line"]}</code></td>'
            f'<td class="num">{p["assert_count"]}</td>'
            f"<td>{exprs}</td>"
            f"</tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="cs">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="refresh" content="{refresh_seconds}">
  <title>Evidence automatizovaných testů a assertů – Kitner QA</title>
  <style>
    :root {{
      --bg: #0f172a;
      --surface: #1e293b;
      --surface-2: #162033;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --ok: #22c55e;
      --warn: #f59e0b;
      --err: #ef4444;
      --purple: #a78bfa;
      --teal: #2dd4bf;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    header {{
      background: linear-gradient(135deg, #0f172a 0%, #1e293b 60%, #172554 100%);
      border-bottom: 1px solid var(--border);
      padding: 24px 32px;
    }}
    .header-top {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 16px;
      max-width: 1440px;
      margin: 0 auto;
    }}
    h1 {{
      margin: 0 0 6px 0;
      font-size: 1.65rem;
      letter-spacing: -0.02em;
    }}
    .subtitle {{
      color: var(--muted);
      font-size: 0.92rem;
    }}
    .live-box {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
      background: rgba(15, 23, 42, 0.75);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 14px;
      font-size: 0.85rem;
    }}
    .pulse {{
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--ok);
      box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.7);
      animation: pulse 2s infinite;
    }}
    @keyframes pulse {{
      0% {{ box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.7); }}
      70% {{ box-shadow: 0 0 0 8px rgba(34, 197, 94, 0); }}
      100% {{ box-shadow: 0 0 0 0 rgba(34, 197, 94, 0); }}
    }}
    main {{
      max-width: 1440px;
      margin: 0 auto;
      padding: 24px 32px 64px;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }}
    .kpi-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
    }}
    .kpi-label {{
      font-size: 0.78rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .kpi-value {{
      font-size: 1.85rem;
      font-weight: 700;
      margin-top: 4px;
      color: var(--text);
    }}
    .kpi-sub {{
      font-size: 0.78rem;
      color: var(--muted);
      margin-top: 2px;
    }}
    .kpi-accent .kpi-value {{ color: var(--accent); }}
    .kpi-ok .kpi-value {{ color: var(--ok); }}
    .kpi-purple .kpi-value {{ color: var(--purple); }}
    .kpi-warn .kpi-value {{ color: var(--warn); }}
    .kpi-err .kpi-value {{ color: var(--err); }}

    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 16px;
      margin-bottom: 18px;
    }}
    .toolbar input, .toolbar select {{
      background: var(--bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 12px;
      font-size: 0.88rem;
    }}
    .toolbar input {{ flex: 1 1 260px; }}
    .toolbar button {{
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 12px;
      cursor: pointer;
      font-size: 0.84rem;
    }}
    .toolbar button:hover {{ border-color: var(--accent); color: var(--accent); }}

    .tabs {{
      display: flex;
      gap: 8px;
      margin-bottom: 18px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 10px;
    }}
    .tab-btn {{
      background: transparent;
      color: var(--muted);
      border: 1px solid transparent;
      border-radius: 8px;
      padding: 8px 16px;
      font-size: 0.9rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .tab-btn.active {{
      background: var(--surface);
      color: var(--accent);
      border-color: var(--border);
    }}
    .tab-panel {{ display: none; }}
    .tab-panel.active {{ display: block; }}

    .file-section {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      margin-bottom: 18px;
      overflow: hidden;
    }}
    .file-header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding: 14px 18px;
      background: var(--surface-2);
      border-bottom: 1px solid var(--border);
    }}
    .file-title {{ font-weight: 700; font-size: 1rem; }}
    .file-stats {{ display: flex; flex-wrap: wrap; gap: 6px; }}

    .test-card {{
      border-bottom: 1px solid var(--border);
    }}
    .test-card:last-child {{ border-bottom: none; }}
    .test-card summary {{
      list-style: none;
      cursor: pointer;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding: 12px 18px;
    }}
    .test-card summary:hover {{ background: rgba(56, 189, 248, 0.06); }}
    .test-summary-left {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}
    .test-name {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-weight: 600;
      font-size: 0.92rem;
      color: var(--accent);
    }}
    .line-ref {{
      font-size: 0.78rem;
      color: var(--muted);
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    }}
    .test-body {{
      padding: 0 18px 16px 18px;
    }}
    .test-desc {{
      font-size: 0.9rem;
      margin-bottom: 8px;
    }}
    .meta-line {{
      font-size: 0.83rem;
      color: var(--muted);
      margin-bottom: 6px;
    }}
    .flags-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin: 8px 0;
    }}
    .fx-tag {{
      display: inline-block;
      background: #0f172a;
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 1px 7px;
      margin-right: 4px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.78rem;
      color: #cbd5e1;
    }}
    .pill {{
      display: inline-block;
      padding: 2px 9px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 600;
    }}
    .pill-us {{ background: rgba(56, 189, 248, 0.16); color: var(--accent); border: 1px solid rgba(56, 189, 248, 0.35); }}
    .pill-tc {{ background: rgba(167, 139, 250, 0.16); color: var(--purple); border: 1px solid rgba(167, 139, 250, 0.35); }}
    .pill-count {{ background: rgba(34, 197, 94, 0.14); color: var(--ok); border: 1px solid rgba(34, 197, 94, 0.35); }}
    .pill-neutral {{ background: rgba(148, 163, 184, 0.14); color: #cbd5e1; }}
    .pill-expect {{ background: rgba(45, 212, 191, 0.14); color: var(--teal); }}
    .pill-po {{ background: rgba(167, 139, 250, 0.14); color: var(--purple); }}
    .pill-ok {{ background: rgba(34, 197, 94, 0.16); color: var(--ok); }}
    .pill-warn {{ background: rgba(245, 158, 11, 0.18); color: var(--warn); }}
    .pill-err {{ background: rgba(239, 68, 68, 0.2); color: #fca5a5; }}

    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.83rem;
      margin-top: 8px;
      background: var(--bg);
      border-radius: 8px;
      overflow: hidden;
    }}
    th, td {{
      padding: 8px 10px;
      border-bottom: 1px solid #1e293b;
      text-align: left;
      vertical-align: top;
    }}
    th {{
      background: #131d31;
      color: var(--muted);
      font-weight: 600;
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }}
    td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.8rem;
      word-break: break-word;
    }}
    .col-line {{ width: 62px; color: var(--muted); font-family: monospace; }}
    .col-matcher {{ width: 155px; }}
    .col-msg {{ color: var(--muted); max-width: 280px; }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 6px;
      font-size: 0.72rem;
      font-weight: 600;
      white-space: nowrap;
    }}
    .badge-expect {{ background: rgba(45, 212, 191, 0.16); color: var(--teal); }}
    .badge-assert {{ background: rgba(56, 189, 248, 0.16); color: var(--accent); }}
    .badge-context {{ background: rgba(245, 158, 11, 0.16); color: var(--warn); }}
    .badge-po {{ background: rgba(167, 139, 250, 0.16); color: var(--purple); }}
    .muted {{ color: var(--muted); }}
    .empty-assert {{
      padding: 12px;
      background: rgba(239, 68, 68, 0.15);
      border: 1px solid rgba(239, 68, 68, 0.35);
      border-radius: 8px;
      color: #fca5a5;
      margin-top: 8px;
    }}
    .status-line {{
      margin-bottom: 12px;
      color: var(--muted);
      font-size: 0.85rem;
    }}
    .hidden {{ display: none !important; }}
  </style>
</head>
<body>
  <header>
    <div class="header-top">
      <div>
        <h1>🧪 Evidence automatizovaných testů a assertů</h1>
        <div class="subtitle">
          Sub-agent <strong>test-assert-auditor</strong> · Automaticky udržovaný AST přehled všech testů, Playwright <code>expect()</code>, Python <code>assert</code> i zapouzdřených Page Object kontrol.
        </div>
      </div>
      <div class="live-box">
        <span class="pulse" title="Auto-refresh aktivní"></span>
        <span><strong>Auto-refresh:</strong> {refresh_seconds} s (<span id="countdown">{refresh_seconds}</span> s)</span>
        <span>·</span>
        <span><strong>Aktualizováno:</strong> {html.escape(inventory["generated_at"])}</span>
        <span>·</span>
        <span><strong>Git:</strong> <code>{html.escape(git["branch"])}@{html.escape(git["commit"])}</code></span>
        {dirty_badge}
      </div>
    </div>
  </header>

  <main>
    <section class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Testovací soubory</div>
        <div class="kpi-value">{s["files_count"]}</div>
        <div class="kpi-sub">adresář <code>tests/</code></div>
      </div>
      <div class="kpi-card kpi-accent">
        <div class="kpi-label">Automatizované testy</div>
        <div class="kpi-value">{s["tests_count"]}</div>
        <div class="kpi-sub">pokryto {s["us_count"]} User Stories</div>
      </div>
      <div class="kpi-card kpi-ok">
        <div class="kpi-label">Celkem assertů</div>
        <div class="kpi-value">{s["total_asserts"]}</div>
        <div class="kpi-sub">průměr {s["avg_asserts_per_test"]} / test</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Přímé asserty v testech</div>
        <div class="kpi-value">{s["direct_asserts"]}</div>
        <div class="kpi-sub">{s["playwright_expects"]} expect · {s["python_asserts"]} assert · {s["context_expects"]} event</div>
      </div>
      <div class="kpi-card kpi-purple">
        <div class="kpi-label">Page Object asserty</div>
        <div class="kpi-value">{s["po_asserts"]}</div>
        <div class="kpi-sub">zapouzdřeno v <code>pages/</code></div>
      </div>
      <div class="kpi-card {"kpi-ok" if s["error_flags"] == 0 else "kpi-err"}">
        <div class="kpi-label">Kvalitativní porušení</div>
        <div class="kpi-value">{s["error_flags"]}</div>
        <div class="kpi-sub">celkem upozornění: {s["total_flags"]}</div>
      </div>
    </section>

    <div class="toolbar">
      <input id="searchInput" type="search" placeholder="Hledat podle názvu testu, souboru, US/TC nebo výrazu assertu..." />
      <select id="fileFilter">
        <option value="">Všechny soubory</option>
        {file_options}
      </select>
      <select id="usFilter">
        <option value="">Všechny User Stories</option>
        {us_options}
      </select>
      <select id="kindFilter">
        <option value="">Všechny typy assertů</option>
        <option value="playwright_expect">Playwright expect</option>
        <option value="python_assert">Python assert</option>
        <option value="context_expect">Event / Exception expect</option>
        <option value="po_assert">Page Object assert</option>
      </select>
      <button type="button" id="expandAllBtn">Rozbalit vše</button>
      <button type="button" id="collapseAllBtn">Sbalit vše</button>
      <button type="button" id="resetBtn">Reset filtrů</button>
    </div>

    <div class="tabs">
      <button type="button" class="tab-btn active" data-tab="by-file">📁 Podle souborů a testů ({s["tests_count"]})</button>
      <button type="button" class="tab-btn" data-tab="all-asserts">✅ Katalog všech assertů ({s["total_asserts"]})</button>
      <button type="button" class="tab-btn" data-tab="stats">📊 Souhrn podle US a Page Objectů</button>
    </div>

    <div id="filterStatus" class="status-line"></div>

    <div id="tab-by-file" class="tab-panel active">
      {"".join(file_blocks)}
    </div>

    <div id="tab-all-asserts" class="tab-panel">
      <table>
        <thead>
          <tr><th>#</th><th>US</th><th>Soubor : Řádek</th><th>Test</th><th>Typ</th><th>Výraz kontroly</th></tr>
        </thead>
        <tbody id="flatTableBody">
          {"".join(flat_rows)}
        </tbody>
      </table>
    </div>

    <div id="tab-stats" class="tab-panel">
      <h3>Rozdělení testů a assertů podle User Stories</h3>
      <table>
        <thead>
          <tr><th>User Story</th><th class="num">Testů</th><th class="num">Přímé asserty</th><th class="num">PO asserty</th><th class="num">Celkem assertů</th><th>Testovací soubory</th></tr>
        </thead>
        <tbody>
          {"".join(us_rows)}
        </tbody>
      </table>

      <h3 style="margin-top:28px;">Aserce zapouzdřené v metodách Page Objectů (<code>pages/</code>)</h3>
      <table>
        <thead>
          <tr><th>Metoda Page Objectu</th><th>Soubor : Řádek</th><th class="num">Počet</th><th>Obsažené kontroly</th></tr>
        </thead>
        <tbody>
          {"".join(po_rows) if po_rows else '<tr><td colspan="4" class="muted">Žádné zapouzdřené asserty v Page Objectech.</td></tr>'}
        </tbody>
      </table>
    </div>
  </main>

  <script>
    (function() {{
      const REFRESH_SECONDS = {refresh_seconds};
      const STATE_KEY = "kitner_tests_asserts_overview_state_v1";

      const searchInput = document.getElementById("searchInput");
      const fileFilter = document.getElementById("fileFilter");
      const usFilter = document.getElementById("usFilter");
      const kindFilter = document.getElementById("kindFilter");
      const filterStatus = document.getElementById("filterStatus");
      const countdownEl = document.getElementById("countdown");
      const tabBtns = document.querySelectorAll(".tab-btn");
      const tabPanels = document.querySelectorAll(".tab-panel");

      let activeTab = "by-file";

      function saveState() {{
        try {{
          sessionStorage.setItem(STATE_KEY, JSON.stringify({{
            q: searchInput.value,
            file: fileFilter.value,
            us: usFilter.value,
            kind: kindFilter.value,
            tab: activeTab,
            scrollY: window.scrollY
          }}));
        }} catch (e) {{}}
      }}

      function restoreState() {{
        try {{
          const raw = sessionStorage.getItem(STATE_KEY);
          if (!raw) return;
          const st = JSON.parse(raw);
          if (st.q) searchInput.value = st.q;
          if (st.file) fileFilter.value = st.file;
          if (st.us) usFilter.value = st.us;
          if (st.kind) kindFilter.value = st.kind;
          if (st.tab) setActiveTab(st.tab, false);
          if (typeof st.scrollY === "number") {{
            setTimeout(() => window.scrollTo(0, st.scrollY), 0);
          }}
        }} catch (e) {{}}
      }}

      function setActiveTab(tabId, persist = true) {{
        activeTab = tabId;
        tabBtns.forEach(b => b.classList.toggle("active", b.dataset.tab === tabId));
        tabPanels.forEach(p => p.classList.toggle("active", p.id === "tab-" + tabId));
        if (persist) saveState();
      }}

      function applyFilters() {{
        const q = searchInput.value.trim().toLowerCase();
        const f = fileFilter.value;
        const u = usFilter.value;
        const k = kindFilter.value;

        let visibleTests = 0;
        let visibleSections = 0;

        document.querySelectorAll(".file-section").forEach(section => {{
          let sectionVisible = 0;
          section.querySelectorAll(".test-card").forEach(card => {{
            const matchFile = !f || card.dataset.file === f;
            const matchUs = !u || card.dataset.us === u;
            const matchKind = !k || (card.dataset.kinds || "").split(",").includes(k);
            const matchQ = !q || (card.dataset.search || "").includes(q);
            const ok = matchFile && matchUs && matchKind && matchQ;
            card.classList.toggle("hidden", !ok);
            if (ok) {{
              visibleTests++;
              sectionVisible++;
              card.querySelectorAll("tbody tr[data-kind]").forEach(row => {{
                row.classList.toggle("hidden", Boolean(k && row.dataset.kind !== k));
              }});
            }}
          }});
          section.classList.toggle("hidden", sectionVisible === 0);
          if (sectionVisible > 0) visibleSections++;
        }});

        let visibleFlat = 0;
        document.querySelectorAll(".flat-row").forEach(row => {{
          const matchFile = !f || row.dataset.file === f;
          const matchUs = !u || row.dataset.us === u;
          const matchKind = !k || row.dataset.kind === k;
          const matchQ = !q || (row.dataset.search || "").includes(q);
          const ok = matchFile && matchUs && matchKind && matchQ;
          row.classList.toggle("hidden", !ok);
          if (ok) visibleFlat++;
        }});

        filterStatus.textContent = `Zobrazeno ${{visibleTests}} testů v ${{visibleSections}} souborech · ${{visibleFlat}} odpovídajících assertů.`;
        saveState();
      }}

      tabBtns.forEach(btn => btn.addEventListener("click", () => setActiveTab(btn.dataset.tab)));
      [searchInput, fileFilter, usFilter, kindFilter].forEach(el => {{
        el.addEventListener("input", applyFilters);
        el.addEventListener("change", applyFilters);
      }});

      document.getElementById("expandAllBtn").addEventListener("click", () => {{
        document.querySelectorAll(".test-card:not(.hidden)").forEach(c => c.open = true);
      }});
      document.getElementById("collapseAllBtn").addEventListener("click", () => {{
        document.querySelectorAll(".test-card:not(.hidden)").forEach(c => c.open = false);
      }});
      document.getElementById("resetBtn").addEventListener("click", () => {{
        searchInput.value = "";
        fileFilter.value = "";
        usFilter.value = "";
        kindFilter.value = "";
        applyFilters();
      }});

      window.addEventListener("scroll", () => saveState(), {{ passive: true }});

      // Živý odpočet auto-refreshu po 10s
      let remaining = REFRESH_SECONDS;
      setInterval(() => {{
        remaining = remaining > 1 ? remaining - 1 : REFRESH_SECONDS;
        if (countdownEl) countdownEl.textContent = String(remaining);
      }}, 1000);

      restoreState();
      applyFilters();
    }})();
  </script>
</body>
</html>
"""


def generate_report(
    project_root: str,
    output_rel: str = os.path.join("docs", "tests_asserts_overview.html"),
    json_output_rel: str | None = None,
    refresh_seconds: int = 10,
    quiet: bool = False,
) -> dict:
    """Vygeneruje HTML (a volitelně JSON) přehled testů a assertů."""
    inventory = collect_project_inventory(project_root)
    html_content = render_html(inventory, refresh_seconds=refresh_seconds)

    output_abs = output_rel if os.path.isabs(output_rel) else os.path.join(project_root, output_rel)
    os.makedirs(os.path.dirname(output_abs), exist_ok=True)
    with open(output_abs, "w", encoding="utf-8") as f:
        f.write(html_content)

    if json_output_rel:
        json_abs = json_output_rel if os.path.isabs(json_output_rel) else os.path.join(project_root, json_output_rel)
        os.makedirs(os.path.dirname(json_abs), exist_ok=True)
        with open(json_abs, "w", encoding="utf-8") as jf:
            json.dump(inventory, jf, ensure_ascii=False, indent=2)

    if not quiet:
        s = inventory["summary"]
        print("=" * 78)
        print("EVIDENCE AUTOMATIZOVANÝCH TESTŮ A ASSERTŮ (sub-agent: test-assert-auditor)")
        print("=" * 78)
        print(f"Testovací soubory:      {s['files_count']}")
        print(f"Automatizované testy:   {s['tests_count']} (User Stories: {s['us_count']})")
        print(
            f"Přímé asserty:          {s['direct_asserts']} "
            f"(Playwright expect: {s['playwright_expects']}, Python assert: {s['python_asserts']}, Event/Exc: {s['context_expects']})"
        )
        print(f"Page Object asserty:    {s['po_asserts']}")
        print(f"CELKEM ASSERTŮ:         {s['total_asserts']} (průměr {s['avg_asserts_per_test']} / test)")
        print(f"Kvalitativní porušení:  {s['error_flags']} (upozornění celkem: {s['total_flags']})")
        print(f"Auto-refresh HTML:      každých {refresh_seconds} s")
        print(f"Výstupní soubor:        {output_abs}")
        print("=" * 78)

    return inventory


def compute_watched_snapshot(project_root: str) -> dict[str, float]:
    """Vytvoří snímek časů změny sledovaných souborů (tests/, pages/, data/)."""
    snapshot: dict[str, float] = {}
    for folder in ("tests", "pages", "data"):
        target = os.path.join(project_root, folder)
        if not os.path.exists(target):
            continue
        for root, _, files in os.walk(target):
            for fname in files:
                if fname.endswith(".py"):
                    full = os.path.join(root, fname)
                    try:
                        snapshot[full] = os.path.getmtime(full)
                    except OSError:
                        pass
    return snapshot


def main() -> None:
    configure_console_encoding()
    parser = argparse.ArgumentParser(
        description="Generátor dynamického HTML přehledu všech automatizovaných testů a assertů s Auto-refreshem."
    )
    parser.add_argument(
        "--output",
        default=os.path.join("docs", "tests_asserts_overview.html"),
        help="Cesta k výstupnímu HTML přehledu (výchozí: docs/tests_asserts_overview.html)",
    )
    parser.add_argument(
        "--json-output",
        default=None,
        help="Volitelná cesta pro JSON export evidence testů a assertů.",
    )
    parser.add_argument(
        "--refresh",
        type=int,
        default=10,
        help="Interval Auto-refresh v sekundách (výchozí: 10).",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Sleduje změny v tests/, pages/, data/ a při každé změně přehled automaticky přegeneruje.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Interval kontroly změn v režimu --watch (výchozí: 2.0 s).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Potlačí výpis do stdout (vhodné pro hooky).",
    )

    args = parser.parse_args()
    project_root = find_project_root()

    generate_report(
        project_root=project_root,
        output_rel=args.output,
        json_output_rel=args.json_output,
        refresh_seconds=max(1, args.refresh),
        quiet=args.quiet,
    )

    if args.watch:
        print(f"👀 Watch mód aktivní (interval {args.interval} s). Ukonči pomocí Ctrl+C.")
        prev = compute_watched_snapshot(project_root)
        try:
            while True:
                time.sleep(args.interval)
                curr = compute_watched_snapshot(project_root)
                if curr != prev:
                    print(f"🔄 Zjištěna změna v projektu ({datetime.now().strftime('%H:%M:%S')}) – aktualizuji přehled...")
                    generate_report(
                        project_root=project_root,
                        output_rel=args.output,
                        json_output_rel=args.json_output,
                        refresh_seconds=max(1, args.refresh),
                        quiet=args.quiet,
                    )
                    prev = curr
        except KeyboardInterrupt:
            print("\n🛑 Watch mód ukončen.")


if __name__ == "__main__":
    main()
