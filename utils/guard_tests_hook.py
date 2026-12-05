#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
guard_tests_hook.py
-------------------
PreToolUse lifecycle hook (`ochrana-testu`) pro Antigravity `.agents/hooks.json`.
Blokuje zápis nebo úpravu souborů ve složce `tests/` pomocí `{"decision": "deny"}`.
Pro dočasné povolení úprav testů nastavte `"enabled": false` u hooku `ochrana-testu`
v `.agents/hooks.json` a po dokončení jej znovu zapněte (`"enabled": true`).
"""

import json
import os
import sys
import threading

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)


def read_stdin_json(timeout_sec: float = 0.5) -> dict:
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
    """Určí kořenový adresář projektu z payloadu nebo umístění skriptu."""
    ws_paths = hook_input.get("workspacePaths") or []
    if ws_paths and os.path.exists(ws_paths[0]):
        return os.path.abspath(ws_paths[0])
    cwd = hook_input.get("cwd")
    if cwd and os.path.exists(cwd):
        return os.path.abspath(cwd)
    return PROJECT_ROOT


def is_protected_test_path(target_path: str, project_root: str) -> bool:
    """Vrátí True, pokud cílová cesta leží uvnitř složky `tests/`."""
    if not target_path:
        return False

    abs_target = (
        os.path.abspath(target_path)
        if os.path.isabs(target_path)
        else os.path.abspath(os.path.join(project_root, target_path))
    )
    tests_dir = os.path.abspath(os.path.join(project_root, "tests"))

    norm_target = os.path.normcase(abs_target)
    norm_tests = os.path.normcase(tests_dir)

    try:
        return os.path.commonpath([norm_target, norm_tests]) == norm_tests
    except ValueError:
        return False


def main() -> None:
    hook_input = read_stdin_json(timeout_sec=0.5)
    project_root = resolve_project_root(hook_input)

    tool_call = hook_input.get("toolCall") or {}
    args = tool_call.get("args") or {}
    target_path = (
        args.get("Path")
        or args.get("path")
        or args.get("TargetFile")
        or args.get("target_file")
        or ""
    )

    if is_protected_test_path(target_path, project_root):
        result = {
            "decision": "deny",
            "reason": (
                "Hook ochrana-testu blokuje zápis do složky tests/. "
                'Pro dočasné úpravy testů nastavte "enabled": false u hooku ochrana-testu '
                "v .agents/hooks.json a po dokončení jej znovu zapněte."
            ),
        }
    else:
        result = {"decision": "allow"}

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
