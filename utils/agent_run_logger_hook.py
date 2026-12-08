#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agent_run_logger_hook.py
------------------------
Lifecycle hook (`Stop`) pro záznam každého běhu agenta do `reports/run.log`.

Při ukončení každého běhu (tahu) agenta zapíše jeden stručný řádek:
- přesný čas spuštění běhu (z posledního USER_INPUT kroku v transcript.jsonl, jinak aktuální lokální čas),
- stručný popis zadání (`lastUserInput`),
- stručný souhrn toho, co agent v běhu dělal (upravené soubory, spuštěné příkazy, čtení, subagenti).

Dodržuje JSON kontrakt Antigravity `Stop` hooku: vždy vrací `{"decision": "allow"}`.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from datetime import datetime, timezone


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_FROM_SCRIPT = os.path.dirname(SCRIPT_DIR)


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
    """Určí kořen projektu z hook kontextu nebo z umístění skriptu."""
    ws_paths = hook_input.get("workspacePaths") or []
    if ws_paths and os.path.exists(ws_paths[0]):
        return os.path.abspath(ws_paths[0])

    cwd = hook_input.get("cwd")
    if cwd and os.path.exists(cwd):
        return os.path.abspath(cwd)

    return PROJECT_FROM_SCRIPT


def _clean_arg_value(val: object) -> str:
    """Převede hodnotu argumentu z transcript.jsonl na čistý řetězec (odstraní případné JSON uvozovky)."""
    if val is None:
        return ""
    s = str(val).strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            parsed = json.loads(s)
            if isinstance(parsed, str):
                return parsed.strip()
        except Exception:
            return s[1:-1].strip()
    return s


def _shorten(text: str, max_len: int = 80) -> str:
    """Zkrátí text na jeden řádek maximální délky max_len."""
    one_line = re.sub(r"\s+", " ", (text or "").strip())
    one_line = one_line.strip("„“\"'")
    if len(one_line) <= max_len:
        return one_line
    return one_line[: max_len - 1].rstrip() + "…"


def _format_iso_to_local(iso_str: str) -> str | None:
    """Převede ISO UTC čas (např. 2026-12-08T10:47:38Z) na lokální DD.MM.YYYY HH:MM:SS."""
    if not iso_str:
        return None
    try:
        cleaned = iso_str.strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone().strftime("%d.%m.%Y %H:%M:%S")
    except Exception:
        return None


def _rel_or_basename(path_str: str, project_root: str) -> str:
    """Převede cestu na relativní vůči kořeni projektu (nebo basename, pokud leží mimo projekt)."""
    if not path_str:
        return ""
    try:
        abs_p = os.path.abspath(path_str)
        abs_root = os.path.abspath(project_root)
        if os.path.commonpath([os.path.normcase(abs_p), os.path.normcase(abs_root)]) == os.path.normcase(abs_root):
            return os.path.relpath(abs_p, abs_root).replace("\\", "/")
    except Exception:
        pass
    return os.path.basename(path_str)


def _is_inside_project(path_str: str, project_root: str) -> bool:
    """Vrátí True, pokud cesta leží uvnitř kořene projektu."""
    if not path_str:
        return False
    try:
        abs_p = os.path.abspath(path_str)
        abs_root = os.path.abspath(project_root)
        return os.path.commonpath([os.path.normcase(abs_p), os.path.normcase(abs_root)]) == os.path.normcase(abs_root)
    except Exception:
        return False


def analyze_current_turn(transcript_path: str, project_root: str) -> tuple[str | None, str, str]:
    """
    Z konce `transcript.jsonl` vyčte poslední běh (od posledního `USER_INPUT`):
    Vrací trojici `(started_at_local, user_prompt, actions_summary)`.
    """
    if not transcript_path or not os.path.exists(transcript_path):
        return None, "", ""

    try:
        with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
            # Čteme max posledních ~512 KB, aby byl hook vždy bleskový
            f.seek(0, os.SEEK_END)
            size = f.tell()
            if size > 512 * 1024:
                f.seek(size - 512 * 1024)
                f.readline()  # zahodí neúplný první řádek
            else:
                f.seek(0)
            raw_lines = f.read().splitlines()
    except OSError:
        return None, "", ""

    steps: list[dict] = []
    for ln in raw_lines:
        ln = ln.strip()
        if not ln:
            continue
        try:
            steps.append(json.loads(ln))
        except Exception:
            continue

    if not steps:
        return None, "", ""

    # Najdeme poslední uživatelský vstup (začátek aktuálního běhu)
    last_user_idx = -1
    for i in range(len(steps) - 1, -1, -1):
        st = steps[i]
        if st.get("type") == "USER_INPUT" or str(st.get("source", "")).startswith("USER"):
            last_user_idx = i
            break

    turn_steps = steps[last_user_idx:] if last_user_idx >= 0 else steps[-10:]
    started_at: str | None = None
    user_prompt = ""

    if last_user_idx >= 0:
        user_step = steps[last_user_idx]
        started_at = _format_iso_to_local(str(user_step.get("created_at", "")))
        user_prompt = str(user_step.get("content", "") or "")
    elif turn_steps:
        started_at = _format_iso_to_local(str(turn_steps[0].get("created_at", "")))

    edited_files: list[str] = []
    commands: list[str] = []
    read_files: set[str] = set()
    subagents = 0
    web_searches = 0

    edit_tools = {
        "write_file",
        "edit_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
    }

    for st in turn_steps:
        for tc in st.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            name = str(tc.get("name", "")).strip()
            args = tc.get("args") or {}
            if not isinstance(args, dict):
                args = {}

            if name in edit_tools:
                p = _clean_arg_value(args.get("Path") or args.get("path") or args.get("TargetFile") or "")
                if p and _is_inside_project(p, project_root):
                    rel = _rel_or_basename(p, project_root)
                    if rel and rel not in edited_files:
                        edited_files.append(rel)
            elif name == "run_command":
                summary = _clean_arg_value(args.get("toolSummary") or "")
                if not summary:
                    cmd = _clean_arg_value(args.get("CommandLine") or "")
                    summary = _shorten(cmd, 40)
                if summary and summary not in commands:
                    commands.append(summary)
            elif name in ("read_file", "view_file"):
                p = _clean_arg_value(args.get("Path") or args.get("path") or args.get("AbsolutePath") or "")
                if p:
                    read_files.add(_rel_or_basename(p, project_root))
            elif name in ("invoke_subagent", "swarm"):
                subagents += 1
            elif name == "search_web":
                web_searches += 1

    parts: list[str] = []
    if edited_files:
        shown = ", ".join(edited_files[:4])
        extra = f" (+{len(edited_files) - 4})" if len(edited_files) > 4 else ""
        parts.append(f"úpravy ({len(edited_files)}): {shown}{extra}")
    if commands:
        shown = ", ".join(commands[:3])
        extra = f" (+{len(commands) - 3})" if len(commands) > 3 else ""
        parts.append(f"příkazy ({len(commands)}): {shown}{extra}")
    if subagents:
        parts.append(f"subagenti ({subagents})")
    if web_searches:
        parts.append(f"web ({web_searches})")
    if read_files and not edited_files and not commands:
        parts.append(f"čtení ({len(read_files)} souborů)")
    elif read_files:
        parts.append(f"čtení ({len(read_files)})")

    actions_summary = "; ".join(parts) if parts else "přímá odpověď bez nástrojů"
    return started_at, user_prompt, actions_summary


def build_log_entry(hook_input: dict, project_root: str) -> str:
    """Sestaví jeden stručný řádek záznamu do reports/run.log."""
    transcript_path = str(hook_input.get("transcriptPath") or "")
    started_at, transcript_prompt, actions_summary = analyze_current_turn(transcript_path, project_root)

    ts = started_at or datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    raw_prompt = str(hook_input.get("lastUserInput") or transcript_prompt or "").strip()
    prompt_short = _shorten(raw_prompt, 80) if raw_prompt else "běh agenta"

    term_reason = str(hook_input.get("terminationReason") or "NO_TOOL_CALL").strip()
    err_msg = str(hook_input.get("error") or "").strip()
    continuation = bool(hook_input.get("continuationActive", False))

    if err_msg or term_reason == "ERROR":
        tag = "agent:ERROR"
    elif term_reason == "USER_CANCELED":
        tag = "agent:CANCELED"
    elif continuation:
        tag = "agent:pokračování"
    else:
        tag = "agent"

    actions = actions_summary or "běh dokončen"
    if err_msg:
        actions = f"{actions}; chyba: {_shorten(err_msg, 60)}"

    return f'[{ts}] [{tag}] Zadání: "{prompt_short}" | Co dělal: {actions}'


def append_to_run_log(project_root: str, entry: str) -> str:
    """Zapíše řádek na konec `reports/run.log` (dle AGENTS.md) a vrátí jeho cestu."""
    run_log_path = os.path.join(project_root, "reports", "run.log")
    os.makedirs(os.path.dirname(run_log_path), exist_ok=True)
    with open(run_log_path, "a", encoding="utf-8") as lf:
        lf.write(entry + "\n")
    return run_log_path


def main() -> None:
    hook_input = read_stdin_with_timeout(timeout_sec=0.5)
    project_root = resolve_project_root(hook_input)

    try:
        entry = build_log_entry(hook_input, project_root)
        append_to_run_log(project_root, entry)
    except Exception as exc:
        sys.stderr.write(f"⚠️ agent-run-logger hook warning: {exc}\n")

    # Stop hook nesmí nikdy blokovat dokončení agenta
    print(json.dumps({"decision": "allow"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
