#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_tests_asserts_hook.py
--------------------------
Lifecycle hook (PostToolUse / Stop) pro sub-agenta `test-assert-auditor`.
Při každé změně v projektu automaticky přegeneruje dynamický HTML přehled
všech automatizovaných testů a assertů (`docs/tests_asserts_overview.html`)
s Auto-refreshem po 10 sekundách.

Dodržuje vstupní/výstupní JSON kontrakt Antigravity hooks.json:
- PostToolUse -> vrací `{}` na stdout
- Stop        -> vrací `{"decision": "allow"}` na stdout
"""

import json
import os
import sys
import threading

# Zajistí import z kořene projektu bez ohledu na CWD
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_FROM_SCRIPT = os.path.dirname(SCRIPT_DIR)
if PROJECT_FROM_SCRIPT not in sys.path:
    sys.path.insert(0, PROJECT_FROM_SCRIPT)

from utils.generate_tests_asserts_report import (  # noqa: E402
    compute_watched_snapshot,
    find_project_root,
    generate_report,
)


def read_stdin_with_timeout(timeout_sec: float = 0.5) -> dict:
    """Bezpečně přečte JSON payload ze stdin s krátkým timeoutem."""
    raw: list[str] = []

    def _reader() -> None:
        try:
            raw.append(sys.stdin.read())
        except Exception:
            pass

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    t.join(timeout_sec)

    if raw and raw[0].strip():
        try:
            return json.loads(raw[0])
        except Exception:
            return {}
    return {}


def resolve_project_root(hook_input: dict) -> str:
    """Určí kořenový adresář projektu z hook kontextu nebo ze skriptu."""
    ws_paths = hook_input.get("workspacePaths", [])
    if ws_paths and os.path.exists(ws_paths[0]):
        return os.path.abspath(ws_paths[0])

    cwd = hook_input.get("cwd")
    if cwd and os.path.exists(cwd):
        return find_project_root(cwd)

    return PROJECT_FROM_SCRIPT


def should_regenerate(hook_input: dict, project_root: str, output_abs: str) -> bool:
    """
    Rozhodne, zda je nutné přegenerovat přehled:
    - Vždy pokud HTML přehled ještě neexistuje.
    - Při PostToolUse: pokud změněný soubor není samotný HTML přehled a leží v projektu.
    - Při Stop (nebo jiných událostech): pokud je libovolný sledovaný .py soubor novější než HTML přehled.
    """
    if not os.path.exists(output_abs):
        return True

    event = hook_input.get("hookEventName", "")
    if event == "PostToolUse":
        tool_call = hook_input.get("toolCall", {}) or {}
        args = tool_call.get("args", {}) or {}
        changed_path = args.get("Path") or args.get("path") or ""
        if changed_path:
            norm_changed = os.path.normcase(os.path.abspath(changed_path))
            norm_output = os.path.normcase(os.path.abspath(output_abs))
            if norm_changed == norm_output:
                return False
            # Reaguje na každou změnu v projektu (tests/, pages/, data/, docs/testcases/, utils/ apod.)
            return True
        return True

    # Pro Stop / ostatní události: porovná mtime sledovaných souborů oproti výstupnímu HTML
    try:
        html_mtime = os.path.getmtime(output_abs)
    except OSError:
        return True

    snapshot = compute_watched_snapshot(project_root)
    return any(mtime > html_mtime for mtime in snapshot.values())


def main() -> None:
    hook_input = read_stdin_with_timeout(timeout_sec=0.5)
    project_root = resolve_project_root(hook_input)
    event = hook_input.get("hookEventName", "PostToolUse")
    output_rel = os.path.join("docs", "tests_asserts_overview.html")
    output_abs = os.path.join(project_root, output_rel)

    try:
        if should_regenerate(hook_input, project_root, output_abs):
            inventory = generate_report(
                project_root=project_root,
                output_rel=output_rel,
                refresh_seconds=10,
                quiet=True,
                trigger=f"hook:{event}",
                write_run_log=True,
            )
            s = inventory["summary"]
            sys.stderr.write(
                f"🔄 test-assert-auditor ({event}): aktualizován přehled "
                f"({s['tests_count']} testů, {s['total_asserts']} assertů) -> {output_rel}\n"
            )
    except Exception as exc:
        sys.stderr.write(f"⚠️ test-assert-auditor hook warning: {exc}\n")

    if event == "Stop":
        print(json.dumps({"decision": "allow"}, ensure_ascii=False))
    else:
        print(json.dumps({}, ensure_ascii=False))


if __name__ == "__main__":
    main()
