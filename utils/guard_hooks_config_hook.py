#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
guard_hooks_config_hook.py
--------------------------
PreToolUse lifecycle hook (`ochrana-hooku`) pro Antigravity `.agents/hooks.json`.

Chrání samotný konfigurační soubor `.agents/hooks.json` i oba ochranné skripty
(`utils/guard_tests_hook.py`, `utils/guard_hooks_config_hook.py`) před změnou,
smazáním nebo vypnutím ze strany AI agenta (`{"decision": "deny"}`).
Úpravy konfigurace hooků smí provést výhradně člověk ručně v editoru.
"""

import json
import os
import re
import sys
import threading

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

PROTECTED_REL_PATHS = (
    os.path.join(".agents", "hooks.json"),
    os.path.join("utils", "guard_tests_hook.py"),
    os.path.join("utils", "guard_hooks_config_hook.py"),
)

# Detekce destruktivního nebo zapisujícího shell příkazu cílícího na chráněné soubory
SHELL_PROTECTED_NAMES_RE = re.compile(
    r"(hooks\.json|guard_tests_hook\.py|guard_hooks_config_hook\.py)",
    re.IGNORECASE,
)
SHELL_WRITE_INTENT_RE = re.compile(
    r"(>|>>|\bset-content\b|\badd-content\b|\bout-file\b|\bremove-item\b|\bmove-item\b|\bcopy-item\b|\brename-item\b|"
    r"\bdel\b|\berase\b|\brm\b|\bmv\b|\bcp\b|\btee\b|\bsed\s+-i|\bwrite_text\b|\bwrite_bytes\b|"
    r"\bopen\s*\([^)]*['\"][wax+])",
    re.IGNORECASE,
)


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


def is_protected_hook_file(target_path: str, project_root: str) -> bool:
    """Vrátí True, pokud cílová cesta míří na `.agents/hooks.json` nebo ochranné guard skripty."""
    if not target_path:
        return False

    abs_target = (
        os.path.abspath(target_path)
        if os.path.isabs(target_path)
        else os.path.abspath(os.path.join(project_root, target_path))
    )
    norm_target = os.path.normcase(abs_target)

    for rel in PROTECTED_REL_PATHS:
        norm_protected = os.path.normcase(os.path.abspath(os.path.join(project_root, rel)))
        if norm_target == norm_protected:
            return True
    return False


def is_shell_tampering_hooks(command_line: str) -> bool:
    """Vrátí True, pokud shell příkaz kombinuje chráněný soubor hooku se zápisem/mazáním/přesunem."""
    if not command_line:
        return False
    return bool(
        SHELL_PROTECTED_NAMES_RE.search(command_line)
        and SHELL_WRITE_INTENT_RE.search(command_line)
    )


def main() -> None:
    hook_input = read_stdin_json(timeout_sec=0.5)
    project_root = resolve_project_root(hook_input)

    tool_call = hook_input.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "").lower()
    args = tool_call.get("args") or {}

    blocked = False
    if tool_name == "run_command":
        cmd_line = str(args.get("CommandLine") or args.get("command") or "")
        if is_shell_tampering_hooks(cmd_line):
            blocked = True
    else:
        target_path = (
            args.get("Path")
            or args.get("path")
            or args.get("TargetFile")
            or args.get("target_file")
            or ""
        )
        if is_protected_hook_file(str(target_path), project_root):
            blocked = True

    if blocked:
        result = {
            "decision": "deny",
            "reason": (
                "Hook ochrana-hooku blokuje úpravu, smazání nebo vypnutí souboru .agents/hooks.json "
                "a ochranných skriptů (utils/guard_*_hook.py). Konfiguraci hooků smí měnit pouze člověk ručně v editoru."
            ),
        }
    else:
        result = {"decision": "allow"}

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
