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
import importlib.metadata
import json
import os
import platform
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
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

# Katalog User Stories projektu z pohledu uživatele (bez technických detailů, API a unit testů).
# Základní přehled na http://testovani.kitner.cz/ (US-01) do E2E pokrytí nepatří -> "mimo rozsah".
USER_STORY_CATALOG = [
    {"id": "US-01", "title": "Základní přehled / rozcestník (http://testovani.kitner.cz/)", "module": "Mimo rozsah", "critical": False, "out_of_scope": True, "scope_reason": "Základní přehled na http://testovani.kitner.cz/ nepatří do pokrytí E2E testů"},
    {"id": "US-02", "title": "Registrace nového účtu", "module": "Účet a přístup", "critical": True, "out_of_scope": False},
    {"id": "US-03", "title": "Přihlášení podle role", "module": "Účet a přístup", "critical": True, "out_of_scope": False},
    {"id": "US-04", "title": "Odhlášení z aplikace", "module": "Účet a přístup", "critical": True, "out_of_scope": False},
    {"id": "US-05", "title": "Žádost o obnovu zapomenutého hesla", "module": "Účet a přístup", "critical": True, "out_of_scope": False},
    {"id": "US-06", "title": "Nastavení nového hesla", "module": "Účet a přístup", "critical": True, "out_of_scope": False},
    {"id": "US-07", "title": "Ověření e-mailové adresy", "module": "Účet a přístup", "critical": False, "out_of_scope": False},
    {"id": "US-08", "title": "Znovuzaslání ověřovacího e-mailu", "module": "Účet a přístup", "critical": False, "out_of_scope": False},
    {"id": "US-09", "title": "Prohlížení katalogu kurzů", "module": "Katalog kurzů", "critical": True, "out_of_scope": False},
    {"id": "US-10", "title": "Detail kurzu a vypsané termíny", "module": "Katalog kurzů", "critical": True, "out_of_scope": False},
    {"id": "US-11", "title": "Vyhledávání a filtrování kurzů", "module": "Katalog kurzů", "critical": True, "out_of_scope": False},
    {"id": "US-12", "title": "Přihlášení studenta na termín kurzu", "module": "Zápis a Moje kurzy", "critical": True, "out_of_scope": False},
    {"id": "US-13", "title": "Přehled mých přihlášených kurzů", "module": "Zápis a Moje kurzy", "critical": True, "out_of_scope": False},
    {"id": "US-14", "title": "Vytvoření nového kurzu lektorem", "module": "Správa kurzů (lektor)", "critical": True, "out_of_scope": False},
    {"id": "US-15", "title": "Vypsání nového termínu kurzu lektorem", "module": "Správa kurzů (lektor)", "critical": True, "out_of_scope": False},
    {"id": "US-16", "title": "Přehled přihlášených účastníků pro lektora", "module": "Správa kurzů (lektor)", "critical": True, "out_of_scope": False},
    {"id": "US-17", "title": "Osobní uvítání na domovské stránce", "module": "Profil a navigace", "critical": False, "out_of_scope": False},
    {"id": "US-18", "title": "Úprava uživatelského profilu", "module": "Profil a navigace", "critical": False, "out_of_scope": False},
    {"id": "US-19", "title": "Navigace podle přihlášení a role", "module": "Profil a navigace", "critical": False, "out_of_scope": False},
]

# Kritické byznysové scénáře (E2E jádro aplikace z pohledu uživatele)
CRITICAL_BUSINESS_SCENARIOS = [
    {
        "id": "CBS-01",
        "name": "Registrace nového studenta",
        "us_ids": ["US-02"],
        "description": "Vytvoření účtu, kontrola povinných údajů, shoda hesel a odmítnutí duplicitního e-mailu.",
    },
    {
        "id": "CBS-02",
        "name": "Přihlášení podle role a odhlášení",
        "us_ids": ["US-03", "US-04"],
        "description": "Přihlášení studenta i lektora, oddělení funkcí podle role a bezpečné odhlášení.",
    },
    {
        "id": "CBS-03",
        "name": "Obnova a nastavení nového hesla",
        "us_ids": ["US-05", "US-06"],
        "description": "Žádost o odkaz pro obnovu hesla, zadání nového hesla a odmítnutí neplatného odkazu.",
    },
    {
        "id": "CBS-04",
        "name": "Prohlížení, vyhledávání, filtrování a detail kurzu",
        "us_ids": ["US-09", "US-10", "US-11"],
        "description": "Výběr kurzu v katalogu, hledání podle názvu a kapacity a zobrazení vypsaných termínů.",
    },
    {
        "id": "CBS-05",
        "name": "Přihlášení studenta na termín a Moje kurzy",
        "us_ids": ["US-12", "US-13"],
        "description": "Zápis na volný termín, zablokování plného termínu a zobrazení kurzu v Moje kurzy.",
    },
    {
        "id": "CBS-06",
        "name": "Správa kurzů, termínů a účastníků lektorem",
        "us_ids": ["US-14", "US-15", "US-16"],
        "description": "Založení kurzu, vypsání termínu a zobrazení přihlášených studentů výhradně pro lektora.",
    },
]

COVERAGE_STATUS_META = {
    "full": ("Plně", "cov-full", "🟢"),
    "partial": ("Částečně", "cov-partial", "🟡"),
    "missing": ("Chybí test", "cov-missing", "🔴"),
    "out_of_scope": ("Mimo rozsah", "cov-oos", "⚪"),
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


def resolve_run_log_path(project_root: str, explicit_path: str | None = None) -> str:
    """Určí cestu k souboru run.log (výchozí reports/run.log dle AGENTS.md)."""
    if explicit_path:
        return explicit_path if os.path.isabs(explicit_path) else os.path.join(project_root, explicit_path)

    candidates = [
        os.path.join(project_root, "reports", "run.log"),
        os.path.join(project_root, "docs", "run.log"),
        os.path.join(project_root, "run.log"),
    ]
    existing = [p for p in candidates if os.path.exists(p)]
    if existing:
        existing.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        return existing[0]
    return candidates[0]


def append_run_log_entry(run_log_path: str, inventory: dict, trigger: str = "cli") -> str:
    """Zapíše aktuální záznam o aktualizaci přehledu na konec run.log a vrátí jej."""
    s = inventory["summary"]
    ts = inventory["generated_at"]
    entry = (
        f"[{ts}] [{trigger}] Aktualizace přehledu: "
        f"{s['files_count']} souborů | {s['tests_count']} testů | "
        f"{s['total_asserts']} assertů ({s['direct_asserts']} přímých, {s['po_asserts']} PO) | "
        f"porušení: {s['error_flags']}"
    )
    try:
        os.makedirs(os.path.dirname(os.path.abspath(run_log_path)), exist_ok=True)
        with open(run_log_path, "a", encoding="utf-8") as lf:
            lf.write(entry + "\n")
    except OSError:
        pass
    return entry


def read_last_run_log_entry(project_root: str, explicit_path: str | None = None) -> dict:
    """Načte poslední neprázdný řádek ze souboru run.log pro zobrazení v hlavičce HTML."""
    run_log_path = resolve_run_log_path(project_root, explicit_path=explicit_path)
    rel_path = os.path.relpath(run_log_path, project_root).replace("\\", "/")

    if not os.path.exists(run_log_path):
        return {
            "path": rel_path,
            "last_entry": "Žádný záznam v run.log (soubor zatím neexistuje)",
            "found": False,
        }

    content = read_file_safe(run_log_path)
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    if not lines:
        return {
            "path": rel_path,
            "last_entry": "Žádný záznam v run.log (soubor je prázdný)",
            "found": False,
        }

    return {
        "path": rel_path,
        "last_entry": lines[-1],
        "found": True,
    }


def _seed_metrics_history_from_run_log(project_root: str) -> list[dict]:
    """
    Pokud ještě neexistuje `docs/metrics_history.json`, vytěží skutečné historické body
    z dosavadních řádků `Aktualizace přehledu:` v `reports/run.log` (bez duplicitních sousedů).
    """
    run_log_path = resolve_run_log_path(project_root)
    if not os.path.exists(run_log_path):
        return []

    pattern = re.compile(
        r"^\[(?P<ts>\d{2}\.\d{2}\.\d{4}\s+\d{2}:\d{2}:\d{2})\]\s+\[(?P<trigger>[^\]]+)\]\s+"
        r"Aktualizace přehledu:\s+(?P<files>\d+)\s+souborů\s*\|\s*(?P<tests>\d+)\s+testů\s*\|\s*"
        r"(?P<asserts>\d+)\s+assertů\s*\((?P<direct>\d+)\s+přímých,\s*(?P<po>\d+)\s+PO\)\s*\|\s*"
        r"porušení:\s*(?P<flags>\d+)"
    )
    seeded: list[dict] = []
    for raw in read_file_safe(run_log_path).splitlines():
        m = pattern.match(raw.strip())
        if not m:
            continue
        point = {
            "timestamp": m.group("ts"),
            "iso": "",
            "trigger": m.group("trigger"),
            "commit": "hist",
            "files": int(m.group("files")),
            "tests": int(m.group("tests")),
            "asserts": int(m.group("asserts")),
            "direct_asserts": int(m.group("direct")),
            "po_asserts": int(m.group("po")),
            "error_flags": int(m.group("flags")),
            "fragile_locators": None,
            "resilient_pct": None,
            "us_full": None,
            "passed": None,
            "failed": None,
            "pass_rate_pct": None,
            "defects": None,
        }
        try:
            dt = datetime.strptime(point["timestamp"], "%d.%m.%Y %H:%M:%S")
            point["iso"] = dt.isoformat()
        except Exception:
            pass

        # Sloučí identické sousední body ze stejného dne (ponechá všechny reálné změny i přechody dnů)
        if seeded:
            prev = seeded[-1]
            same_day = prev["timestamp"][:10] == point["timestamp"][:10]
            same_vals = (
                prev["tests"] == point["tests"]
                and prev["asserts"] == point["asserts"]
                and prev["error_flags"] == point["error_flags"]
            )
            if same_day and same_vals:
                continue
        seeded.append(point)
    return seeded


def update_metrics_history(
    project_root: str,
    inventory: dict,
    trigger: str = "cli",
    record: bool = True,
    max_entries: int = 200,
) -> dict:
    """
    Ukládá snímek klíčových metrik při každém běhu do `docs/metrics_history.json`
    a vrací strukturu historie pro vykreslení trendových grafů v přehledu.
    """
    hist_rel = "docs/metrics_history.json"
    hist_abs = os.path.join(project_root, "docs", "metrics_history.json")
    entries: list[dict] = []

    if os.path.exists(hist_abs):
        try:
            with open(hist_abs, "r", encoding="utf-8") as hf:
                parsed = json.load(hf)
            if isinstance(parsed, dict) and isinstance(parsed.get("entries"), list):
                entries = parsed["entries"]
            elif isinstance(parsed, list):
                entries = parsed
        except Exception:
            entries = []
    else:
        entries = _seed_metrics_history_from_run_log(project_root)

    s = inventory["summary"]
    run = inventory.get("run_status", {})
    defects = inventory.get("defects", {})
    git = inventory.get("git", {})

    current_point = {
        "timestamp": inventory["generated_at"],
        "iso": inventory["generated_iso"],
        "trigger": trigger,
        "commit": git.get("commit", "unknown"),
        "files": s["files_count"],
        "tests": s["tests_count"],
        "asserts": s["total_asserts"],
        "direct_asserts": s["direct_asserts"],
        "po_asserts": s["po_asserts"],
        "error_flags": s["error_flags"],
        "fragile_locators": s["locators_fragile"],
        "resilient_pct": s["locators_resilient_pct"],
        "us_full": s["us_full"],
        "passed": run.get("passed", 0),
        "failed": run.get("failed", 0) + run.get("errors", 0),
        "pass_rate_pct": run.get("pass_rate_pct", 0.0),
        "defects": defects.get("count", 0),
    }

    if record:
        should_append = True
        if entries:
            prev = entries[-1]
            same_metrics = (
                prev.get("tests") == current_point["tests"]
                and prev.get("asserts") == current_point["asserts"]
                and prev.get("error_flags") == current_point["error_flags"]
                and prev.get("fragile_locators") == current_point["fragile_locators"]
                and prev.get("passed") == current_point["passed"]
                and prev.get("failed") == current_point["failed"]
                and prev.get("defects") == current_point["defects"]
            )
            # Zabraňuje zaplavení identickými snímky během několika sekund při sérii PostToolUse hooků
            within_30s = False
            try:
                dt_prev = datetime.fromisoformat(str(prev.get("iso", "")))
                dt_curr = datetime.fromisoformat(str(current_point["iso"]))
                within_30s = abs((dt_curr - dt_prev).total_seconds()) < 30
            except Exception:
                within_30s = False

            if same_metrics and within_30s:
                entries[-1] = current_point
                should_append = False

        if should_append:
            entries.append(current_point)

        if len(entries) > max_entries:
            entries = entries[-max_entries:]

        try:
            os.makedirs(os.path.dirname(hist_abs), exist_ok=True)
            payload = {
                "schema_version": 1,
                "source": hist_rel,
                "updated_at": inventory["generated_at"],
                "entries": entries,
            }
            with open(hist_abs, "w", encoding="utf-8") as hf:
                json.dump(payload, hf, ensure_ascii=False, indent=2)
        except OSError:
            pass

    return {
        "source": hist_rel,
        "count": len(entries),
        "entries": entries,
    }


def _render_svg_trend_chart(
    entries: list[dict],
    series: list[dict],
    title: str,
    subtitle: str,
    width: int = 620,
    height: int = 215,
) -> str:
    """
    Vygeneruje samostatný responzivní SVG spojnicový graf (bez externích knihoven, funguje offline).
    Podporuje více řad, normovanou nebo sdílenou škálu (`dual_axis=True` pro druhou osu Y),
    mřížku, popisky osy X a interaktivní `<title>` tooltips u každého datového bodu.
    """
    if not entries:
        return (
            f'<div class="trend-card">'
            f'<div class="trend-head"><strong>{html.escape(title)}</strong><span class="muted">{html.escape(subtitle)}</span></div>'
            f'<div class="muted" style="padding:24px 0;">Zatím není zaznamenána žádná historie metrik.</div>'
            f"</div>"
        )

    pad_l, pad_r, pad_t, pad_b = 44, 44, 18, 34
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    n = len(entries)

    def _x(idx: int) -> float:
        if n <= 1:
            return pad_l + plot_w / 2.0
        return pad_l + (idx / (n - 1)) * plot_w

    # Výpočet rozsahů pro levou (axis=0) a pravou (axis=1) osu Y
    axis_vals: dict[int, list[float]] = {0: [], 1: []}
    for sr in series:
        ax = int(sr.get("axis", 0))
        key = sr["key"]
        for e in entries:
            v = e.get(key)
            if isinstance(v, (int, float)):
                axis_vals[ax].append(float(v))

    def _axis_bounds(vals: list[float], force_zero: bool = False) -> tuple[float, float]:
        if not vals:
            return 0.0, 10.0
        lo = 0.0 if force_zero else min(vals)
        hi = max(vals)
        if hi == lo:
            pad = max(1.0, abs(hi) * 0.15)
            return max(0.0, lo - pad), hi + pad
        span = hi - lo
        lo_out = 0.0 if force_zero else max(0.0, lo - span * 0.12)
        hi_out = hi + span * 0.12
        return lo_out, hi_out

    left_force_zero = any(sr.get("force_zero") for sr in series if int(sr.get("axis", 0)) == 0)
    right_force_zero = any(sr.get("force_zero") for sr in series if int(sr.get("axis", 0)) == 1)
    y0_min, y0_max = _axis_bounds(axis_vals[0], force_zero=left_force_zero)
    has_right = bool(axis_vals[1])
    y1_min, y1_max = _axis_bounds(axis_vals[1], force_zero=right_force_zero) if has_right else (0.0, 10.0)

    def _y(val: float, ax: int) -> float:
        ymin, ymax = (y1_min, y1_max) if (ax == 1 and has_right) else (y0_min, y0_max)
        if ymax == ymin:
            return pad_t + plot_h / 2.0
        ratio = (val - ymin) / (ymax - ymin)
        return pad_t + plot_h - ratio * plot_h

    grid_svg: list[str] = []
    steps = 4
    for i in range(steps + 1):
        gy = pad_t + (i / steps) * plot_h
        grid_svg.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{width - pad_r}" y2="{gy:.1f}" '
            f'stroke="#334155" stroke-dasharray="3 3" stroke-width="1" />'
        )
        lv = y0_max - (i / steps) * (y0_max - y0_min)
        lv_txt = f"{lv:.0f}" if abs(lv) >= 10 or lv == int(lv) else f"{lv:.1f}"
        grid_svg.append(
            f'<text x="{pad_l - 6}" y="{gy + 3:.1f}" text-anchor="end" fill="#94a3b8" font-size="10">{lv_txt}</text>'
        )
        if has_right:
            rv = y1_max - (i / steps) * (y1_max - y1_min)
            rv_txt = f"{rv:.0f}" if abs(rv) >= 10 or rv == int(rv) else f"{rv:.1f}"
            grid_svg.append(
                f'<text x="{width - pad_r + 6}" y="{gy + 3:.1f}" text-anchor="start" fill="#94a3b8" font-size="10">{rv_txt}</text>'
            )

    # Popisky osy X (max ~6 rovnoměrně rozložených)
    x_labels_svg: list[str] = []
    if n <= 6:
        label_idxs = list(range(n))
    else:
        label_idxs = sorted({round(i * (n - 1) / 5) for i in range(6)})
    for idx in label_idxs:
        ts = str(entries[idx].get("timestamp", ""))
        # Zkrátí "08.12.2026 15:54:03" -> "08.12 15:54"
        short_ts = f"{ts[:5]} {ts[11:16]}" if len(ts) >= 16 else ts[:10]
        x_labels_svg.append(
            f'<text x="{_x(idx):.1f}" y="{height - 10}" text-anchor="middle" fill="#94a3b8" font-size="9.5">{html.escape(short_ts)}</text>'
        )

    # Křivky a body
    paths_svg: list[str] = []
    legend_items: list[str] = []
    for sr in series:
        key = sr["key"]
        color = sr["color"]
        label = sr["label"]
        ax = int(sr.get("axis", 0))
        unit = sr.get("unit", "")
        pts: list[tuple[int, float, float, float]] = []
        for idx, e in enumerate(entries):
            v = e.get(key)
            if isinstance(v, (int, float)):
                pts.append((idx, _x(idx), _y(float(v), ax), float(v)))

        latest_val = pts[-1][3] if pts else None
        latest_txt = (
            f"{int(latest_val) if latest_val == int(latest_val) else round(latest_val, 1)}{unit}"
            if latest_val is not None
            else "—"
        )
        axis_hint = " (pravá osa)" if (ax == 1 and has_right) else ""
        legend_items.append(
            f'<span class="cat-chip"><span class="dot" style="background:{color}"></span>'
            f'{html.escape(label)}{axis_hint}: <strong>{html.escape(latest_txt)}</strong></span>'
        )

        if len(pts) >= 2:
            d_path = " ".join(f"{'M' if j == 0 else 'L'} {px:.1f} {py:.1f}" for j, (_, px, py, _) in enumerate(pts))
            paths_svg.append(
                f'<path d="{d_path}" fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />'
            )

        for idx, px, py, val in pts:
            ts = str(entries[idx].get("timestamp", ""))
            trig = str(entries[idx].get("trigger", ""))
            val_fmt = f"{int(val) if val == int(val) else round(val, 1)}{unit}"
            tip = f"{label}: {val_fmt} ({ts} · {trig})"
            paths_svg.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{color}" stroke="#0f172a" stroke-width="1.5">'
                f"<title>{html.escape(tip)}</title></circle>"
            )

    svg = (
        f'<svg class="trend-svg" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">'
        f"{''.join(grid_svg)}"
        f"{''.join(x_labels_svg)}"
        f"{''.join(paths_svg)}"
        f"</svg>"
    )
    return (
        f'<div class="trend-card">'
        f'<div class="trend-head"><strong>{html.escape(title)}</strong><span class="muted">{html.escape(subtitle)}</span></div>'
        f"{svg}"
        f'<div class="cat-legend" style="margin-top:8px;">{"".join(legend_items)}</div>'
        f"</div>"
    )


def get_git_info(project_root: str) -> dict:
    """Načte aktuální Git větev, poslední commit (hash, datum, zpráva) a necommitnuté změny."""
    info: dict = {
        "branch": "unknown",
        "commit": "unknown",
        "commit_date": "",
        "commit_msg": "",
        "dirty": False,
        "uncommitted_files": [],
    }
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
            ["git", "log", "-1", "--format=%h|%ci|%s"],
            cwd=project_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if commit.returncode == 0 and "|" in commit.stdout:
            parts = commit.stdout.strip().split("|", 2)
            info["commit"] = parts[0]
            info["commit_date"] = parts[1][:19]
            info["commit_msg"] = parts[2] if len(parts) > 2 else ""

        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=project_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if status.returncode == 0 and status.stdout.strip():
            info["dirty"] = True
            for raw_ln in status.stdout.splitlines():
                if not raw_ln.strip():
                    continue
                code = raw_ln[:2].strip() or "??"
                path = raw_ln[3:].strip().strip('"')
                info["uncommitted_files"].append({"status": code, "path": path})
    except Exception:
        pass
    return info


ASSERT_CATEGORIES = [
    ("business", "Byznysové pravidlo / API / Data", "cat-business"),
    ("text", "Text na stránce / Validace", "cat-text"),
    ("navigation", "Navigace / URL", "cat-nav"),
    ("auth_rbac", "Autentizace / Role (RBAC)", "cat-auth"),
    ("ui_state", "Viditelnost / Stav UI", "cat-ui"),
    ("noop", "Nic neověřující assert", "cat-noop"),
]
ASSERT_CATEGORY_META = {cid: (label, css) for cid, label, css in ASSERT_CATEGORIES}


def classify_test_polarity(func_name: str, docstring: str) -> str:
    """
    Rozliší pozitivní test (happy path / funkční ověření) od negativního / hraničního testu
    (validace, odmítnutí neplatného vstupu, blokace oprávnění, plná kapacita, prázdné pole).
    Vrací 'positive' nebo 'negative'.
    """
    name_low = func_name.lower()
    doc_low = (docstring or "").lower()

    neg_name_keywords = (
        "invalid",
        "empty",
        "missing",
        "mismatch",
        "duplicate",
        "nonexistent",
        "cannot",
        "rejected",
        "disabled",
        "unauthorized",
        "not_see",
        "full_capacity",
        "not_found",
        "forbidden",
        "wrong",
        "fail",
    )
    if any(kw in name_low for kw in neg_name_keywords):
        return "negative"

    neg_doc_keywords = (
        "typ testu: negativní",
        "typ testu: hraniční",
        "typ testu: bezpečnostní",
        "odmítnutí",
        "znemožnění",
        "nemá přístup",
        "není dostupný",
        "nevidí",
        "nesmí",
    )
    if any(kw in doc_low for kw in neg_doc_keywords):
        return "negative"

    return "positive"


def scan_manual_tc_counts(project_root: str) -> dict[str, int]:
    """Naskenuje docs/testcases/*.md a spočítá manuální TC přiřazené k jednotlivým US."""
    docs_dir = os.path.join(project_root, "docs", "testcases")
    counts: dict[str, int] = {}
    if not os.path.exists(docs_dir):
        return counts

    for root, _, files in os.walk(docs_dir):
        for fname in sorted(files):
            if not fname.endswith(".md"):
                continue
            fpath = os.path.join(root, fname)
            content = read_file_safe(fpath)
            tc_items = re.findall(r"(?m)^#{2,4}\s+TC[-_]?\d+", content)
            cnt = len(tc_items)
            if cnt == 0:
                continue

            fl = fname.lower()
            cl = content.lower()
            assigned_us = None
            if "registrace" in fl or "registrace zákaznického" in cl:
                assigned_us = "US-02"
            elif "prihlaseni" in fl or "přihlašování" in cl:
                assigned_us = "US-03"
            elif "filtrovani" in fl or "filtrování" in cl:
                assigned_us = "US-11"
            elif "zapis" in fl or "zápis" in cl:
                assigned_us = "US-12"
            elif "moje_kurzy" in fl or "moje kurzy" in cl:
                assigned_us = "US-13"
            elif "termin" in fl or "tvorba termínu" in cl or "vypsání termínu" in cl:
                assigned_us = "US-15"
            else:
                m = re.search(r"\bUS-(\d{2})\b", content, re.IGNORECASE) or re.search(r"\bUS[-_]?(\d+)\b", fname + " " + content, re.IGNORECASE)
                if m:
                    assigned_us = f"US-{int(m.group(1)):02d}"

            if assigned_us:
                counts[assigned_us] = counts.get(assigned_us, 0) + cnt
    return counts


def detect_noop_assert_reason(assert_node: ast.Assert) -> str:
    """
    Rozpozná Python `assert`, který reálně nic neověřuje:
    - konstantní pravdivá hodnota (např. `assert True`, `assert 1`, `assert "ok"`),
    - porovnání hodnoty se sebou samou (např. `assert x == x`, `assert a is a`, `assert len(x) == len(x)`),
    - triviální tautologie (`assert x or True`, `assert True or x`, `assert x or not x`).
    """
    test = assert_node.test

    # 1. Konstanta (`assert True`, `assert 1`, `assert "abc"`)
    if isinstance(test, ast.Constant) and bool(test.value):
        return f"Konstantně pravdivý výraz (`assert {safe_unparse(test)}`)"

    # 2. Porovnání hodnoty se sebou samou (`x == x`, `x is x`, `x <= x`, `x >= x`)
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
        op = test.ops[0]
        if isinstance(op, (ast.Eq, ast.Is, ast.LtE, ast.GtE)):
            left_src = safe_unparse(test.left)
            right_src = safe_unparse(test.comparators[0])
            if left_src and left_src == right_src:
                return f"Porovnání hodnoty se sebou samou (`{left_src}` vs `{right_src}`)"

    # 3. Tautologie v `or` (`x or True`, `x or not x`)
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
        for val in test.values:
            if isinstance(val, ast.Constant) and bool(val.value):
                return "Tautologie s konstantou True v `or`"
        pos_exprs = {safe_unparse(v) for v in test.values if not isinstance(v, ast.UnaryOp)}
        for val in test.values:
            if isinstance(val, ast.UnaryOp) and isinstance(val.op, ast.Not):
                if safe_unparse(val.operand) in pos_exprs:
                    return "Tautologie typu `x or not x`"

    return ""


def classify_assertion_category(kind: str, matcher: str, target: str, expression: str, noop_reason: str = "") -> str:
    """Zařadí každý assert do jedné z byznysově-technických kategorií kvality."""
    if noop_reason:
        return "noop"

    m = (matcher or "").lower()
    t = (target or "").lower()
    e = (expression or "").lower()

    # 1. Navigace / URL
    if (
        m in ("to_have_url", "expect_navigation")
        or "page.url" in e
        or "response.url" in e
        or ".url" in e
        or "verified_query_param" in e
        or "href" in e
        or any(path in e for path in ('"/courses', '"/login', '"/register', '"/home', '"/my-courses', '"/profile', '"/forgot-password'))
    ):
        return "navigation"

    # 2. Text na stránce / Validace
    if (
        m in ("to_have_text", "to_contain_text")
        or any(
            kw in e
            for kw in (
                "errormessages",
                "statusmessages",
                "error_texts",
                "get_error_texts",
                "phone_error",
                "ico_error",
                "password_errors",
                "token_error",
                "welcome",
                "expected_title",
                "expected_heading",
                "success_alert_text",
                "invalid_token_error",
                "dialog_messages",
                "inner_text",
                "title()",
                "první lekce",
                "poslední lekce",
            )
        )
    ):
        return "text"

    # 3. Autentizace / Role (RBAC)
    if any(
        kw in e
        for kw in (
            "is_logged_in",
            "is_logged_out",
            "nav_logout",
            "nav_login",
            "nav_my_courses",
            "nav_profile",
            "add_course_button",
            "add_iteration_buttons",
            "participants_buttons",
            "has_lector_controls",
        )
    ):
        return "auth_rbac"

    # 4. Byznysové pravidlo / API / Data
    if (
        kind == "context_expect"
        or m in ("to_have_count", "to_have_value", "expect_response", "raises")
        or any(
            kw in e
            for kw in (
                "response.status",
                "response.text",
                "response.json",
                "created[",
                "capacity",
                "enroll_requests",
                "len(",
                ".count()",
                "all(",
                "any(",
                "get_values",
                "input_value",
                "full_iteration",
                "available_iteration",
                "success_api_message",
                "expected_resend_status",
            )
        )
    ):
        return "business"

    # 5. Viditelnost / Stav UI
    if (
        m in ("to_be_visible", "not_to_be_visible", "to_be_hidden", "to_be_enabled", "to_be_disabled", "to_be_checked", "to_be_attached")
        or "is_visible" in e
    ):
        return "ui_state"

    return "business"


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
    všechny přímé aserce (`assert`, `expect(...)`, `expect_response(...)`, `pytest.raises(...)`),
    včetně jejich kategorie a detekce nic neověřujících assertů.
    """
    assertions: list[dict] = []
    seen_spans: set[tuple[int, int, str]] = set()

    for node in ast.walk(func_node):
        if isinstance(node, ast.Assert):
            line = getattr(node, "lineno", 0)
            col = getattr(node, "col_offset", 0)
            expr = safe_unparse(node.test)
            msg = safe_unparse(node.msg) if node.msg else ""
            full_expr = f"assert {expr}" + (f", {msg}" if msg else "")
            noop_reason = detect_noop_assert_reason(node)
            category = classify_assertion_category("python_assert", "assert", expr, full_expr, noop_reason=noop_reason)
            cat_label, _ = ASSERT_CATEGORY_META[category]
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
                    "expression": full_expr,
                    "message": msg.strip("'\"") if msg else "",
                    "category": category,
                    "category_label": cat_label,
                    "noop_reason": noop_reason,
                })
        elif isinstance(node, ast.Call):
            is_exp, target, matcher = is_expect_call_chain(node)
            if is_exp:
                line = getattr(node, "lineno", 0)
                col = getattr(node, "col_offset", 0)
                full_expr = safe_unparse(node)
                noop_reason = "Prázdné volání expect() bez cíle" if not target.strip() else ""
                category = classify_assertion_category("playwright_expect", matcher, target, full_expr, noop_reason=noop_reason)
                cat_label, _ = ASSERT_CATEGORY_META[category]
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
                        "category": category,
                        "category_label": cat_label,
                        "noop_reason": noop_reason,
                    })
                continue

            is_ctx, target, matcher = is_context_expect_call(node)
            if is_ctx:
                line = getattr(node, "lineno", 0)
                col = getattr(node, "col_offset", 0)
                full_expr = safe_unparse(node)
                category = classify_assertion_category("context_expect", matcher, target, full_expr)
                cat_label, _ = ASSERT_CATEGORY_META[category]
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
                        "category": category,
                        "category_label": cat_label,
                        "noop_reason": "",
                    })

    assertions.sort(key=lambda a: (a["line"], a["expression"]))
    return assertions


def classify_selector_resilience(method_name: str, selector: str) -> tuple[str, str, str]:
    """
    Klasifikuje lokátor na odolný vs. křehký:
    Vrací (resilience: 'resilient'|'fragile', subtype, subtype_label).
    """
    if method_name == "get_by_test_id":
        return "resilient", "test_id", "test-id (get_by_test_id)"
    if method_name == "get_by_role":
        return "resilient", "role", "role (get_by_role)"
    if method_name in ("get_by_text", "get_by_label", "get_by_placeholder", "get_by_title", "get_by_alt_text"):
        return "resilient", "text", f"text / label ({method_name})"

    sel = (selector or "").strip()
    sel_low = sel.lower()

    # XPath detekce
    if sel_low.startswith("xpath=") or sel.startswith("//") or sel.startswith("(//") or sel.startswith(".."):
        return "fragile", "xpath", "XPath"

    # Obsahuje data-test / data-testid
    has_testid = "data-test" in sel_low or "data-testid" in sel_low
    has_fragile_css = (
        ":nth-child" in sel_low
        or ":nth-of-type" in sel_low
        or sel.count(">") >= 2
    )
    if has_testid and not has_fragile_css:
        return "resilient", "test_id", "test-id (data-test / data-testid)"

    if sel_low.startswith("role="):
        return "resilient", "role", "role"
    if sel_low.startswith("text="):
        return "resilient", "text", "text"

    # Ostatní CSS selektory (třídy, dlouhé CSS cesty, atributové selektory mimo data-test)
    return "fragile", "css_fragile", "Křehké / dlouhé CSS"


def extract_selector_string(arg_node: ast.AST | None) -> str:
    """Extrahuje textovou reprezentaci selektoru z AST argumentu (řetězec nebo f-string)."""
    if arg_node is None:
        return ""
    if isinstance(arg_node, ast.Constant) and isinstance(arg_node.value, str):
        return arg_node.value
    if isinstance(arg_node, ast.JoinedStr):
        parts: list[str] = []
        for v in arg_node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value)
            elif isinstance(v, ast.FormattedValue):
                parts.append("{" + safe_unparse(v.value) + "}")
        return "".join(parts)
    return safe_unparse(arg_node)


def scan_locators_and_waits(project_root: str) -> dict:
    """
    Naskenuje všechny soubory v `pages/` a `tests/` pro:
    1. Kompletní evidenci lokátorů a jejich typů (odolné: test-id, role, text vs. křehké: CSS, XPath).
    2. Lokátory použité přímo v testech mimo Page Object Model (`tests/test_*.py`).
    3. Natvrdo zadaná čekání (`time.sleep`, `wait_for_timeout`, `asyncio.sleep`) v `tests/` i `pages/`.
    """
    locator_methods = {
        "locator",
        "get_by_role",
        "get_by_text",
        "get_by_test_id",
        "get_by_label",
        "get_by_placeholder",
        "get_by_title",
        "get_by_alt_text",
        "query_selector",
        "query_selector_all",
        "wait_for_selector",
        "eval_on_selector",
        "eval_on_selector_all",
    }

    locators: list[dict] = []
    direct_locators_in_tests: list[dict] = []
    hardcoded_waits: list[dict] = []

    for scope in ("pages", "tests"):
        folder = os.path.join(project_root, scope)
        if not os.path.exists(folder):
            continue
        for root, _, files in os.walk(folder):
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

                is_test_file = scope == "tests" and fname.startswith("test_")

                # Uložíme mapování line -> enclosing funkce pro přehledný kontext
                func_ranges: list[tuple[int, int, str]] = []
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        func_ranges.append((node.lineno, getattr(node, "end_lineno", node.lineno), node.name))

                def _enclosing_func(lineno: int) -> str:
                    matches = [name for start, end, name in func_ranges if start <= lineno <= end]
                    return matches[-1] if matches else "<module>"

                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call):
                        continue
                    line = getattr(node, "lineno", 0)
                    call_src = safe_unparse(node.func)

                    # A) Natvrdo zadaná čekání
                    if (
                        call_src.endswith("time.sleep")
                        or call_src.endswith(".wait_for_timeout")
                        or call_src.endswith("asyncio.sleep")
                    ):
                        hardcoded_waits.append({
                            "file": rel_path,
                            "line": line,
                            "scope": scope,
                            "context": _enclosing_func(line),
                            "expression": safe_unparse(node),
                        })

                    # B) Lokátory
                    if isinstance(node.func, ast.Attribute) and node.func.attr in locator_methods:
                        method = node.func.attr
                        selector = extract_selector_string(node.args[0] if node.args else None)
                        resilience, subtype, subtype_label = classify_selector_resilience(method, selector)
                        ctx = _enclosing_func(line)
                        loc_entry = {
                            "file": rel_path,
                            "line": line,
                            "scope": scope,
                            "context": ctx,
                            "method": method,
                            "selector": selector or safe_unparse(node),
                            "resilience": resilience,
                            "subtype": subtype,
                            "subtype_label": subtype_label,
                            "expression": safe_unparse(node),
                        }
                        locators.append(loc_entry)

                        if is_test_file:
                            direct_locators_in_tests.append(loc_entry)

    resilient = [l for l in locators if l["resilience"] == "resilient"]
    fragile = [l for l in locators if l["resilience"] == "fragile"]
    total_loc = len(locators)

    by_subtype = {
        "test_id": sum(1 for l in locators if l["subtype"] == "test_id"),
        "role": sum(1 for l in locators if l["subtype"] == "role"),
        "text": sum(1 for l in locators if l["subtype"] == "text"),
        "css_fragile": sum(1 for l in locators if l["subtype"] == "css_fragile"),
        "xpath": sum(1 for l in locators if l["subtype"] == "xpath"),
    }

    return {
        "locators": locators,
        "fragile_locators": fragile,
        "direct_locators_in_tests": direct_locators_in_tests,
        "hardcoded_waits": hardcoded_waits,
        "stats": {
            "total": total_loc,
            "resilient": len(resilient),
            "fragile": len(fragile),
            "resilient_pct": round((len(resilient) / total_loc) * 100, 1) if total_loc else 100.0,
            "fragile_pct": round((len(fragile) / total_loc) * 100, 1) if total_loc else 0.0,
            "by_subtype": by_subtype,
            "direct_in_tests": len(direct_locators_in_tests),
            "hardcoded_waits": len(hardcoded_waits),
        },
    }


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
        flags.append({"level": "error", "text": "Test bez ověření (neobsahuje žádný assert ani expect)"})

    for a in direct_assertions:
        if a.get("noop_reason"):
            flags.append({"level": "error", "text": f"Nic neověřující assert (L{a['line']}): {a['noop_reason']}"})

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
                    "category": po_a.get("category", "ui_state"),
                    "category_label": po_a.get("category_label", "Viditelnost / Stav UI"),
                    "noop_reason": po_a.get("noop_reason", ""),
                })

    indirect_assertions.sort(key=lambda a: (a["line"], a["po_line"]))
    return indirect_assertions


def _build_test_location_index(all_tests: list[dict]) -> dict[str, dict]:
    """Vytvoří index názvu testu -> metadata souboru a řádku pro přesné dohledání soubor:řádek."""
    by_name: dict[str, dict] = {}
    for t in all_tests:
        fname = os.path.basename(t["rel_path"])
        by_name[t["name"]] = t
        by_name[f"{fname}::{t['name']}"] = t
    return by_name


def collect_last_run_and_flaky(project_root: str, all_tests: list[dict]) -> dict:
    """
    Sekce Běh (rozšíření):
    - Načte výsledek posledního běhu testů z JUnit XML (`reports/junit_temp_report.xml` nebo `reports/junit_report.xml`).
    - Zaznamená běh do rolling historie (`reports/run_history.json`) a detekuje náhodně padající (flaky) testy
      (testy, které napříč posledními běhy střídavě prošly i selhaly).
    """
    candidates = [
        os.path.join(project_root, "reports", "junit_temp_report.xml"),
        os.path.join(project_root, "reports", "junit_report.xml"),
    ]
    existing = [p for p in candidates if os.path.exists(p)]
    if existing:
        existing.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        junit_path = existing[0]
    else:
        junit_path = candidates[0]

    rel_junit = os.path.relpath(junit_path, project_root).replace("\\", "/")
    loc_index = _build_test_location_index(all_tests)

    result: dict = {
        "available": False,
        "source": rel_junit,
        "timestamp": "",
        "duration_sec": 0.0,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "pass_rate_pct": 0.0,
        "failed_tests": [],
        "history_runs_count": 0,
        "flaky_tests": [],
    }

    if not os.path.exists(junit_path):
        return result

    try:
        tree = ET.parse(junit_path)
        root = tree.getroot()
    except Exception:
        return result

    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    if not suites:
        return result

    run_mtime = int(os.path.getmtime(junit_path))
    run_ts = datetime.fromtimestamp(run_mtime).strftime("%d.%m.%Y %H:%M:%S")
    total_time = 0.0
    outcomes_by_key: dict[str, str] = {}
    failed_list: list[dict] = []

    total = failed = errors = skipped = 0
    for suite in suites:
        try:
            total_time += float(suite.get("time") or 0.0)
        except ValueError:
            pass
        for tc in suite.findall("testcase"):
            total += 1
            raw_name = tc.get("name") or ""
            clean_name = raw_name.split("[")[0]
            classname = tc.get("classname") or ""
            # Odvození názvu souboru z classname (např. tests.test_profile.TestProfile)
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
                failed += 1
                outcomes_by_key[key] = "failed"
                msg = (fail_el.get("message") or fail_el.text or "").strip().splitlines()[0][:220]
                failed_list.append({
                    "file": rel_file,
                    "line": line_no,
                    "name": raw_name,
                    "clean_name": clean_name,
                    "kind": "failure",
                    "message": msg,
                    "duration": float(tc.get("time") or 0.0),
                })
            elif err_el is not None:
                errors += 1
                outcomes_by_key[key] = "error"
                msg = (err_el.get("message") or err_el.text or "").strip().splitlines()[0][:220]
                failed_list.append({
                    "file": rel_file,
                    "line": line_no,
                    "name": raw_name,
                    "clean_name": clean_name,
                    "kind": "error",
                    "message": msg,
                    "duration": float(tc.get("time") or 0.0),
                })
            elif skip_el is not None:
                skipped += 1
                outcomes_by_key[key] = "skipped"
            else:
                outcomes_by_key[key] = "passed"

    passed = max(0, total - failed - errors - skipped)
    pass_rate = round((passed / total) * 100, 1) if total else 0.0

    # Aktualizace rolling historie běhů pro detekci flaky testů
    history_path = os.path.join(project_root, "reports", "run_history.json")
    history: list[dict] = []
    if os.path.exists(history_path):
        try:
            with open(history_path, "r", encoding="utf-8") as hf:
                loaded = json.load(hf)
                if isinstance(loaded, list):
                    history = loaded
        except Exception:
            history = []

    run_id = f"{run_mtime}:{total}:{passed}:{failed + errors}"
    if not any(h.get("run_id") == run_id for h in history):
        history.append({
            "run_id": run_id,
            "timestamp": run_ts,
            "total": total,
            "passed": passed,
            "failed": failed + errors,
            "outcomes": outcomes_by_key,
        })
        history = history[-20:]
        try:
            os.makedirs(os.path.dirname(history_path), exist_ok=True)
            with open(history_path, "w", encoding="utf-8") as hf:
                json.dump(history, hf, ensure_ascii=False, indent=2)
        except OSError:
            pass

    # Detekce náhodně padajících (flaky) testů napříč historií běhů + načtení dedikovaného 3× běhu (`docs/flaky_report.json`)
    flaky_by_key: dict[str, dict] = {}
    if len(history) >= 2:
        per_test_hist: dict[str, list[str]] = {}
        for h in history:
            for k, st in (h.get("outcomes") or {}).items():
                per_test_hist.setdefault(k, []).append(st)
        for k, states in sorted(per_test_hist.items()):
            has_pass = "passed" in states
            has_fail = any(st in ("failed", "error") for st in states)
            if has_pass and has_fail:
                rel_f, _, cname = k.partition("::")
                m = loc_index.get(f"{os.path.basename(rel_f)}::{cname}") or loc_index.get(cname)
                short_map = {"passed": "P", "failed": "F", "error": "E", "skipped": "S"}
                pattern = " / ".join(short_map.get(st, "?") for st in states[-5:])
                flaky_by_key[k] = {
                    "file": m["rel_path"] if m else rel_f,
                    "line": m["line"] if m else 1,
                    "name": cname,
                    "passes": sum(1 for st in states if st == "passed"),
                    "fails": sum(1 for st in states if st in ("failed", "error")),
                    "runs": len(states),
                    "pattern": pattern,
                    "source": "run_history.json",
                }

    flaky_report_meta: dict = {"exists": False, "source": "docs/flaky_report.json"}
    flaky_report_path = os.path.join(project_root, "docs", "flaky_report.json")
    if os.path.exists(flaky_report_path):
        try:
            with open(flaky_report_path, "r", encoding="utf-8") as ff:
                fr = json.load(ff)
            if isinstance(fr, dict):
                flaky_report_meta = {
                    "exists": True,
                    "source": "docs/flaky_report.json",
                    "finished_at": fr.get("finished_at", ""),
                    "target": fr.get("target", "tests"),
                    "runs_count": fr.get("runs_count", 3),
                    "tests_evaluated": fr.get("tests_evaluated", 0),
                    "flaky_count": fr.get("flaky_count", 0),
                    "stable_passed_count": fr.get("stable_passed_count", 0),
                    "stable_failed_count": fr.get("stable_failed_count", 0),
                    "duration_sec": fr.get("duration_sec", 0.0),
                }
                for ft in fr.get("flaky_tests") or []:
                    fk = f"{ft.get('file', '')}::{ft.get('name', '')}"
                    flaky_by_key[fk] = {
                        "file": ft.get("file", "tests/"),
                        "line": ft.get("line", 1),
                        "name": ft.get("name", ""),
                        "passes": ft.get("passes", 0),
                        "fails": ft.get("fails", 0),
                        "runs": ft.get("runs", fr.get("runs_count", 3)),
                        "pattern": ft.get("pattern", ""),
                        "source": f"{fr.get('runs_count', 3)}× běh (flaky-test-detector)",
                    }
        except Exception:
            pass

    flaky_tests = [flaky_by_key[k] for k in sorted(flaky_by_key.keys())]

    result.update({
        "available": True,
        "timestamp": run_ts,
        "duration_sec": round(total_time, 1),
        "total": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "pass_rate_pct": pass_rate,
        "failed_tests": failed_list,
        "history_runs_count": len(history),
        "flaky_tests": flaky_tests,
        "flaky_check": flaky_report_meta,
    })
    return result


def collect_defects_and_escaped(project_root: str, all_tests: list[dict]) -> dict:
    """
    Sekce Chyby (rozšíření):
    - Načte chyby z reportu z DÚ 6 (`docs/bug_report.html`) a jejich závažnost + soubor:řádek.
    - Načte ručně udržovanou evidenci chyb uniklých do produkce (`docs/escaped_bugs.json`) s datem aktualizace.
    """
    bug_report_path = os.path.join(project_root, "docs", "bug_report.html")
    escaped_path = os.path.join(project_root, "docs", "escaped_bugs.json")
    loc_index = _build_test_location_index(all_tests)

    defects: list[dict] = []
    severity_counts = {"Blocker": 0, "Critical": 0, "Major": 0, "Minor": 0}
    report_mtime = ""

    if os.path.exists(bug_report_path):
        report_mtime = datetime.fromtimestamp(os.path.getmtime(bug_report_path)).strftime("%d.%m.%Y %H:%M:%S")
        raw_html = read_file_safe(bug_report_path)
        card_pattern = re.compile(
            r'<div class="defect-card[^"]*" id="(BUG-\d+)">(.*?)(?=<div class="defect-card|<footer|\Z)',
            re.DOTALL,
        )
        for m in card_pattern.finditer(raw_html):
            bug_id = m.group(1)
            block = m.group(2)
            sev_m = re.search(r'<span class="badge badge-[^"]+">\s*([^<]+?)\s*</span>', block)
            severity = html.unescape(sev_m.group(1).strip()) if sev_m else "Minor"
            us_m = re.search(r'<span class="badge badge-us">\s*([^<]+?)\s*</span>', block)
            us_id = html.unescape(us_m.group(1).strip()) if us_m else "Neznámá US"
            file_m = re.search(r'<span class="defect-file"><code>([^<]+)</code>\s*::\s*<strong>([^<]+)</strong></span>', block)
            raw_file = html.unescape(file_m.group(1).strip()).replace("\\", "/") if file_m else "tests/"
            raw_test = html.unescape(file_m.group(2).strip()) if file_m else ""
            clean_test = raw_test.split("[")[0]
            title_m = re.search(r'<h3 class="defect-title">\s*([^<]+?)\s*</h3>', block)
            title = html.unescape(title_m.group(1).strip()) if title_m else ""

            matched = loc_index.get(f"{os.path.basename(raw_file)}::{clean_test}") or loc_index.get(clean_test)
            rel_file = matched["rel_path"] if matched else raw_file
            line_no = matched["line"] if matched else 1

            if severity in severity_counts:
                severity_counts[severity] += 1
            else:
                severity_counts[severity] = 1

            defects.append({
                "id": bug_id,
                "severity": severity,
                "us_id": us_id,
                "file": rel_file,
                "line": line_no,
                "test_name": raw_test,
                "title": title,
            })

    escaped_data: dict = {
        "source": "docs/escaped_bugs.json",
        "exists": os.path.exists(escaped_path),
        "last_updated": "Nezadáno",
        "owner": "QA tým",
        "note": "Soubor docs/escaped_bugs.json zatím neexistuje.",
        "bugs": [],
    }
    if os.path.exists(escaped_path):
        try:
            with open(escaped_path, "r", encoding="utf-8") as ef:
                parsed = json.load(ef)
            escaped_data.update({
                "last_updated": parsed.get("last_updated") or "Nezadáno",
                "owner": parsed.get("owner") or "QA tým",
                "note": parsed.get("note") or "",
                "bugs": parsed.get("bugs") if isinstance(parsed.get("bugs"), list) else [],
            })
        except Exception as exc:
            escaped_data["note"] = f"Chyba při čtení docs/escaped_bugs.json: {exc}"

    return {
        "report_exists": os.path.exists(bug_report_path),
        "report_path": "docs/bug_report.html",
        "report_updated_at": report_mtime,
        "count": len(defects),
        "severity_counts": severity_counts,
        "items": defects,
        "escaped": escaped_data,
    }


def _pkg_version(pkg_name: str) -> str:
    try:
        return importlib.metadata.version(pkg_name)
    except Exception:
        return "nainstalováno"


def collect_project_overview(project_root: str, files_inventory: list[dict], git_info: dict) -> dict:
    """
    Sekce Projekt (rozšíření):
    - Tech stack (Python, pytest, playwright, pytest-html, cílové prostředí).
    - Testovací soubory, poslední commit, necommitnuté změny, dokumentace v repozitáři.
    """
    base_url = "http://testovani.kitner.cz"
    cfg_path = os.path.join(project_root, "config", "config.py")
    if os.path.exists(cfg_path):
        cfg_txt = read_file_safe(cfg_path)
        m = re.search(r'BASE_URL[^=]*=.*?(https?://[^"\']+)', cfg_txt)
        if m:
            base_url = m.group(1)

    tech_stack = [
        {"name": "Python", "version": platform.python_version(), "role": "Běhové prostředí testů a analyzátorů"},
        {"name": "Playwright (Python)", "version": _pkg_version("playwright"), "role": "E2E automatizace prohlížeče Chromium + web-first aserce"},
        {"name": "pytest", "version": _pkg_version("pytest"), "role": "Test runner, fixtures a JUnit XML export"},
        {"name": "pytest-html", "version": _pkg_version("pytest-html"), "role": "Generování HTML reportů z běhu pytestu"},
        {"name": "Architektura", "version": "5 vrstev (POM)", "role": "config/ · data/ · pages/ · tests/ · utils/"},
        {"name": "Testovaná aplikace", "version": base_url, "role": "Demo login / Kurzy (reálné prostředí bez mockování)"},
    ]

    # Sken dokumentace v repozitáři (kořen + docs/ + docs/testcases/)
    docs_list: list[dict] = []
    root_docs = ("README.md", "AGENTS.md", "lokatory.md", "kontroly_asserty.md")
    for fn in root_docs:
        p = os.path.join(project_root, fn)
        if os.path.exists(p):
            st = os.stat(p)
            docs_list.append({
                "path": fn,
                "category": "Kořenová dokumentace",
                "updated": datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y %H:%M"),
                "size_kb": round(st.st_size / 1024, 1),
            })

    docs_dir = os.path.join(project_root, "docs")
    if os.path.exists(docs_dir):
        for fn in sorted(os.listdir(docs_dir)):
            p = os.path.join(docs_dir, fn)
            if os.path.isfile(p) and (fn.endswith(".md") or fn.endswith(".html") or fn.endswith(".json")):
                st = os.stat(p)
                cat = "HTML report" if fn.endswith(".html") else ("Data (JSON)" if fn.endswith(".json") else "Markdown dokument")
                docs_list.append({
                    "path": f"docs/{fn}",
                    "category": cat,
                    "updated": datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y %H:%M"),
                    "size_kb": round(st.st_size / 1024, 1),
                })

        tc_dir = os.path.join(docs_dir, "testcases")
        if os.path.exists(tc_dir):
            for fn in sorted(os.listdir(tc_dir)):
                p = os.path.join(tc_dir, fn)
                if os.path.isfile(p) and fn.endswith(".md"):
                    st = os.stat(p)
                    docs_list.append({
                        "path": f"docs/testcases/{fn}",
                        "category": "Manuální Test Casy",
                        "updated": datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y %H:%M"),
                        "size_kb": round(st.st_size / 1024, 1),
                    })

    test_files_summary = [
        {
            "path": f["rel_path"],
            "line_count": len(read_file_safe(os.path.join(project_root, f["rel_path"])).splitlines()),
            "tests": len(f["tests"]),
            "asserts": f["direct_assert_count"] + f["po_assert_count"],
        }
        for f in files_inventory
    ]

    return {
        "tech_stack": tech_stack,
        "git": git_info,
        "test_files": test_files_summary,
        "docs": docs_list,
    }


def _parse_frontmatter(md_text: str) -> dict[str, str]:
    """Jednoduchý parser YAML frontmatteru (name, description, tools) z SKILL.md / agent .md."""
    meta: dict[str, str] = {}
    m = re.match(r"^---\s*\n(.*?)\n---", md_text, re.DOTALL)
    if not m:
        return meta
    for ln in m.group(1).splitlines():
        if ":" in ln and not ln.startswith(" "):
            k, _, v = ln.partition(":")
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def collect_agentic_layer(project_root: str) -> dict:
    """
    Sekce Agentická vrstva (rozšíření – k obhajobě v lekci 9):
    - Hooky z `.agents/hooks.json` (stav zapnuto/vypnuto, událost, matcher, soubor:řádek, co hlídá).
    - Skilly z `.agents/skills/*/SKILL.md` (+ jejich pomocné skripty).
    - Subagenti z `.agents/agents/*.md` (+ povolené nástroje a scope).
    """
    known_hook_purposes = {
        "ochrana-testu": "Blokuje agentovi přímý zápis a úpravy ve složce tests/ (PreToolUse -> deny), chrání integritu testů.",
        "ochrana-hooku": "Blokuje agentovi úpravu, vypnutí či přepis samotného .agents/hooks.json a ochranných guard skriptů (PreToolUse -> deny).",
        "bug-report-dod": "Hlídá Definici hotovo reportu vad (Stop hook): nepustí agenta skončit bez aktuálního bug_report.html a důkazů pro každou vadu.",
        "test-assert-overview-sync": "Při úpravách souborů a na konci běhu automaticky přegeneruje přehled docs/tests_asserts_overview.html.",
        "agent-run-logger": "Při každém běhu agenta (Stop hook) stručně zapíše čas spuštění, zadání a souhrn akcí do reports/run.log.",
    }

    hooks_list: list[dict] = []
    hooks_path = os.path.join(project_root, ".agents", "hooks.json")
    if os.path.exists(hooks_path):
        raw_hooks = read_file_safe(hooks_path)
        raw_lines = raw_hooks.splitlines()
        try:
            hooks_json = json.loads(raw_hooks)
        except Exception:
            hooks_json = {}

        for hname, hcfg in hooks_json.items():
            if not isinstance(hcfg, dict):
                continue
            line_no = 1
            for idx, ln in enumerate(raw_lines, 1):
                if f'"{hname}"' in ln:
                    line_no = idx
                    break
            enabled = hcfg.get("enabled", True)
            events: list[str] = []
            matchers: list[str] = []
            commands: list[str] = []
            for ev in ("SessionStart", "PreToolUse", "PostToolUse", "PreInvocation", "PostInvocation", "Stop"):
                if ev not in hcfg:
                    continue
                events.append(ev)
                entries = hcfg.get(ev) or []
                for entry in entries:
                    if isinstance(entry, dict):
                        if "matcher" in entry and entry["matcher"]:
                            matchers.append(str(entry["matcher"]))
                        if "command" in entry:
                            commands.append(str(entry["command"]))
                        for sub_h in entry.get("hooks") or []:
                            if isinstance(sub_h, dict) and "command" in sub_h:
                                commands.append(str(sub_h["command"]))
            hooks_list.append({
                "name": hname,
                "enabled": bool(enabled),
                "events": ", ".join(events) or "—",
                "matcher": ", ".join(dict.fromkeys(matchers)) or "*",
                "command": commands[0] if commands else "",
                "file": ".agents/hooks.json",
                "line": line_no,
                "purpose": known_hook_purposes.get(hname, "Vlastní lifecycle hook projektu."),
            })

    # Skilly v .agents/skills/*/SKILL.md
    skills_list: list[dict] = []
    skills_dir = os.path.join(project_root, ".agents", "skills")
    if os.path.exists(skills_dir):
        for folder in sorted(os.listdir(skills_dir)):
            skill_md = os.path.join(skills_dir, folder, "SKILL.md")
            if not os.path.isfile(skill_md):
                continue
            txt = read_file_safe(skill_md)
            fm = _parse_frontmatter(txt)
            scripts_dir = os.path.join(skills_dir, folder, "scripts")
            scripts = (
                sorted(f for f in os.listdir(scripts_dir) if f.endswith(".py"))
                if os.path.isdir(scripts_dir)
                else []
            )
            skills_list.append({
                "name": fm.get("name") or folder,
                "file": f".agents/skills/{folder}/SKILL.md",
                "line": 1,
                "description": fm.get("description") or "Specializovaný skill projektu.",
                "scripts": scripts,
            })

    # Subagenti v .agents/agents/*.md
    agents_list: list[dict] = []
    agents_dir = os.path.join(project_root, ".agents", "agents")
    if os.path.exists(agents_dir):
        for fn in sorted(os.listdir(agents_dir)):
            if not fn.endswith(".md"):
                continue
            ap = os.path.join(agents_dir, fn)
            txt = read_file_safe(ap)
            fm = _parse_frontmatter(txt)
            agents_list.append({
                "name": fm.get("name") or os.path.splitext(fn)[0],
                "file": f".agents/agents/{fn}",
                "line": 1,
                "tools": fm.get("tools") or "read-only",
                "description": fm.get("description") or "Specializovaný sub-agent projektu.",
            })

    return {
        "hooks": hooks_list,
        "skills": skills_list,
        "subagents": agents_list,
        "rules_file": "AGENTS.md",
    }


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
            polarity = classify_test_polarity(func_node.name, doc)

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
                "polarity": polarity,
                "polarity_label": "Pozitivní" if polarity == "positive" else "Negativní / Hraniční",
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

    # Rozdělení assertů do kategorií
    category_counts = {cid: 0 for cid, _, _ in ASSERT_CATEGORIES}
    for a in all_assertions:
        cat = a.get("category", "business")
        category_counts[cat] = category_counts.get(cat, 0) + 1

    total_a = len(all_assertions)
    category_breakdown = [
        {
            "id": cid,
            "label": label,
            "css": css,
            "count": category_counts.get(cid, 0),
            "pct": round((category_counts.get(cid, 0) / total_a) * 100, 1) if total_a else 0.0,
        }
        for cid, label, css in ASSERT_CATEGORIES
    ]

    # Asserty, které nic neověřují & testy bez ověření
    noop_asserts = [
        {
            "file": a["test_file"],
            "line": a["line"],
            "test_name": a["test_name"],
            "expression": a["expression"],
            "reason": a["noop_reason"],
        }
        for a in all_assertions
        if a.get("noop_reason")
    ]
    tests_without_asserts = [
        {
            "file": t["rel_path"],
            "line": t["line"],
            "test_name": t["name"],
            "us_id": t["us_id"],
        }
        for t in all_tests
        if t["total_assertions"] == 0
    ]

    # Lokátory (odolné vs. křehké), přímé lokátory v testech a tvrdá čekání
    loc_wait_audit = scan_locators_and_waits(project_root)

    # Pokrytí (jádro): User Stories (plně / částečně / chybí test / mimo rozsah), pozitivní vs. negativní, kritické scénáře
    manual_tc_counts = scan_manual_tc_counts(project_root)
    tests_by_us: dict[str, list[dict]] = {}
    for t in all_tests:
        tests_by_us.setdefault(t["us_id"], []).append(t)

    story_coverage: list[dict] = []
    for us_def in USER_STORY_CATALOG:
        us_id = us_def["id"]
        us_tests = tests_by_us.get(us_id, [])
        manual_tc = manual_tc_counts.get(us_id, 0)
        pos_cnt = sum(1 for t in us_tests if t["polarity"] == "positive")
        neg_cnt = sum(1 for t in us_tests if t["polarity"] == "negative")
        assert_cnt = sum(t["total_assertions"] for t in us_tests)

        if us_def.get("out_of_scope"):
            status = "out_of_scope"
            status_note = us_def.get("scope_reason", "Mimo rozsah E2E testování")
        elif len(us_tests) == 0:
            status = "missing"
            status_note = "Chybí automatizovaný test"
        elif manual_tc > 0 and len(us_tests) >= manual_tc:
            status = "full"
            status_note = f"Pokryty všechny manuální TC ({manual_tc}/{manual_tc})"
        elif manual_tc > 0 and len(us_tests) < manual_tc:
            status = "partial"
            status_note = f"Pokryto jen {len(us_tests)} z {manual_tc} manuálních TC"
        elif len(us_tests) >= 2:
            status = "full"
            status_note = f"{len(us_tests)} automatizované testy (pozitivní: {pos_cnt}, negativní: {neg_cnt})"
        else:
            status = "partial"
            status_note = "Pouze 1 základní test bez samostatné sady manuálních TC / negativních scénářů"

        st_label, st_css, st_icon = COVERAGE_STATUS_META[status]
        story_coverage.append({
            "id": us_id,
            "title": us_def["title"],
            "module": us_def["module"],
            "critical": us_def["critical"],
            "out_of_scope": us_def["out_of_scope"],
            "status": status,
            "status_label": st_label,
            "status_css": st_css,
            "status_icon": st_icon,
            "status_note": status_note,
            "manual_tc_count": manual_tc,
            "at_count": len(us_tests),
            "positive_count": pos_cnt,
            "negative_count": neg_cnt,
            "assert_count": assert_cnt,
            "tests": [
                {
                    "file": t["file"],
                    "rel_path": t["rel_path"],
                    "name": t["name"],
                    "line": t["line"],
                    "tc_id": t["tc_id"],
                    "polarity": t["polarity"],
                    "polarity_label": t["polarity_label"],
                    "total_assertions": t["total_assertions"],
                }
                for t in us_tests
            ],
        })

    cov_by_id = {c["id"]: c for c in story_coverage}
    status_counts = {
        "full": sum(1 for c in story_coverage if c["status"] == "full"),
        "partial": sum(1 for c in story_coverage if c["status"] == "partial"),
        "missing": sum(1 for c in story_coverage if c["status"] == "missing"),
        "out_of_scope": sum(1 for c in story_coverage if c["status"] == "out_of_scope"),
    }
    in_scope_total = len([c for c in story_coverage if not c["out_of_scope"]])

    positive_tests_count = sum(1 for t in all_tests if t["polarity"] == "positive")
    negative_tests_count = sum(1 for t in all_tests if t["polarity"] == "negative")
    tests_total = len(all_tests)
    positive_pct = round((positive_tests_count / tests_total) * 100, 1) if tests_total else 0.0
    negative_pct = round((negative_tests_count / tests_total) * 100, 1) if tests_total else 0.0

    # Kritické byznysové scénáře
    critical_scenarios: list[dict] = []
    for cbs in CRITICAL_BUSINESS_SCENARIOS:
        linked_stories = [cov_by_id[uid] for uid in cbs["us_ids"] if uid in cov_by_id]
        linked_tests = [t for st in linked_stories for t in st["tests"]]
        linked_asserts = sum(st["assert_count"] for st in linked_stories)
        statuses = {st["status"] for st in linked_stories}
        if not linked_tests or statuses == {"missing"}:
            cbs_status = "missing"
        elif statuses == {"full"}:
            cbs_status = "full"
        else:
            cbs_status = "partial"
        st_label, st_css, st_icon = COVERAGE_STATUS_META[cbs_status]
        critical_scenarios.append({
            "id": cbs["id"],
            "name": cbs["name"],
            "description": cbs["description"],
            "us_ids": cbs["us_ids"],
            "status": cbs_status,
            "status_label": st_label,
            "status_css": st_css,
            "status_icon": st_icon,
            "tests_count": len(linked_tests),
            "positive_count": sum(1 for t in linked_tests if t["polarity"] == "positive"),
            "negative_count": sum(1 for t in linked_tests if t["polarity"] == "negative"),
            "asserts_count": linked_asserts,
            "tests": linked_tests,
        })

    git_info = get_git_info(project_root)
    run_status = collect_last_run_and_flaky(project_root, all_tests)
    defects_info = collect_defects_and_escaped(project_root, all_tests)
    project_info = collect_project_overview(project_root, files_inventory, git_info)
    agentic_layer = collect_agentic_layer(project_root)

    return {
        "generated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
        "generated_iso": datetime.now().isoformat(),
        "git": git_info,
        "run_status": run_status,
        "defects": defects_info,
        "project_info": project_info,
        "agentic_layer": agentic_layer,
        "summary": {
            "files_count": len(files_inventory),
            "tests_count": tests_total,
            "direct_asserts": direct_total,
            "playwright_expects": playwright_expects,
            "python_asserts": python_asserts,
            "context_expects": context_expects,
            "po_asserts": po_asserts_total,
            "total_asserts": total_a,
            "avg_asserts_per_test": round(total_a / tests_total, 2) if tests_total else 0.0,
            "us_count": len([u for u in us_list if u["us_id"] != "Nezařazeno"]),
            "us_in_scope_total": in_scope_total,
            "us_full": status_counts["full"],
            "us_partial": status_counts["partial"],
            "us_missing": status_counts["missing"],
            "us_out_of_scope": status_counts["out_of_scope"],
            "positive_tests": positive_tests_count,
            "negative_tests": negative_tests_count,
            "positive_pct": positive_pct,
            "negative_pct": negative_pct,
            "critical_total": len(critical_scenarios),
            "critical_full": sum(1 for c in critical_scenarios if c["status"] == "full"),
            "critical_partial": sum(1 for c in critical_scenarios if c["status"] == "partial"),
            "critical_missing": sum(1 for c in critical_scenarios if c["status"] == "missing"),
            "total_flags": total_flags,
            "error_flags": error_flags,
            "noop_asserts_count": len(noop_asserts),
            "tests_without_asserts_count": len(tests_without_asserts),
            "hardcoded_waits_count": loc_wait_audit["stats"]["hardcoded_waits"],
            "direct_locators_in_tests_count": loc_wait_audit["stats"]["direct_in_tests"],
            "locators_total": loc_wait_audit["stats"]["total"],
            "locators_resilient": loc_wait_audit["stats"]["resilient"],
            "locators_fragile": loc_wait_audit["stats"]["fragile"],
            "locators_resilient_pct": loc_wait_audit["stats"]["resilient_pct"],
            "locators_fragile_pct": loc_wait_audit["stats"]["fragile_pct"],
        },
        "coverage": {
            "stories": story_coverage,
            "status_counts": status_counts,
            "critical_scenarios": critical_scenarios,
            "positive_tests": positive_tests_count,
            "negative_tests": negative_tests_count,
            "positive_pct": positive_pct,
            "negative_pct": negative_pct,
        },
        "quality": {
            "category_breakdown": category_breakdown,
            "noop_asserts": noop_asserts,
            "tests_without_asserts": tests_without_asserts,
            "hardcoded_waits": loc_wait_audit["hardcoded_waits"],
            "direct_locators_in_tests": loc_wait_audit["direct_locators_in_tests"],
            "locators": loc_wait_audit["locators"],
            "fragile_locators": loc_wait_audit["fragile_locators"],
            "locator_stats": loc_wait_audit["stats"],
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
    q = inventory["quality"]
    loc_stats = q["locator_stats"]
    sub = loc_stats["by_subtype"]

    category_options = "\n".join(
        f'<option value="{html.escape(c["id"])}">{html.escape(c["label"])} ({c["count"]})</option>'
        for c in q["category_breakdown"]
    )

    # Vizuální pruh rozdělení kategorií assertů
    cat_segments = "".join(
        f'<div class="bar-seg {c["css"]}" style="width:{c["pct"]}%" title="{html.escape(c["label"])}: {c["count"]} ({c["pct"]} %)"></div>'
        for c in q["category_breakdown"]
        if c["count"] > 0
    )
    cat_legend = "".join(
        f'<span class="cat-chip {c["css"]}-chip">'
        f'<span class="dot {c["css"]}"></span>'
        f'{html.escape(c["label"])}: <strong>{c["count"]}</strong> ({c["pct"]} %)'
        f"</span>"
        for c in q["category_breakdown"]
    )

    # Kvalita testů: tabulky nálezů
    noop_rows = "".join(
        f'<tr><td><code>{html.escape(x["file"])}:L{x["line"]}</code></td>'
        f'<td><code>{html.escape(x["test_name"])}</code></td>'
        f'<td><code>{html.escape(x["expression"])}</code></td>'
        f'<td>{html.escape(x["reason"])}</td></tr>'
        for x in q["noop_asserts"]
    )
    empty_test_rows = "".join(
        f'<tr><td><code>{html.escape(x["file"])}:L{x["line"]}</code></td>'
        f'<td><span class="pill pill-us">{html.escape(x["us_id"])}</span></td>'
        f'<td><code>{html.escape(x["test_name"])}</code></td></tr>'
        for x in q["tests_without_asserts"]
    )
    wait_rows = "".join(
        f'<tr><td><code>{html.escape(x["file"])}:L{x["line"]}</code></td>'
        f'<td>{html.escape(x["scope"])}</td>'
        f'<td><code>{html.escape(x["context"])}</code></td>'
        f'<td><code>{html.escape(x["expression"])}</code></td></tr>'
        for x in q["hardcoded_waits"]
    )
    direct_loc_rows = "".join(
        f'<tr><td><code>{html.escape(x["file"])}:L{x["line"]}</code></td>'
        f'<td><code>{html.escape(x["context"])}</code></td>'
        f'<td><code>{html.escape(x["method"])}</code></td>'
        f'<td><code>{html.escape(x["selector"])}</code></td></tr>'
        for x in q["direct_locators_in_tests"]
    )
    fragile_loc_rows = "".join(
        f'<tr><td><code>{html.escape(x["file"])}:L{x["line"]}</code></td>'
        f'<td>{html.escape(x["scope"])}</td>'
        f'<td><code>{html.escape(x["context"])}</code></td>'
        f'<td><span class="badge badge-fragile">{html.escape(x["subtype_label"])}</span></td>'
        f'<td><code>{html.escape(x["selector"])}</code></td></tr>'
        for x in q["fragile_locators"]
    )

    # Pokrytí (jádro): stavy US, poměr pozitivních/negativních, kritické scénáře, konkrétní testy u každé US
    cov = inventory["coverage"]
    total_catalog = len(cov["stories"]) or 1
    us_full_pct = round((s["us_full"] / total_catalog) * 100, 1)
    us_partial_pct = round((s["us_partial"] / total_catalog) * 100, 1)
    us_missing_pct = round((s["us_missing"] / total_catalog) * 100, 1)
    us_oos_pct = round((s["us_out_of_scope"] / total_catalog) * 100, 1)

    critical_cards_html = "".join(
        f'<div class="cbs-card">'
        f'<div class="cbs-top">'
        f'<span class="pill pill-us">{html.escape(c["id"])}</span>'
        f'<span class="pill {c["status_css"]}">{c["status_icon"]} {html.escape(c["status_label"])}</span>'
        f"</div>"
        f'<div class="cbs-name">{html.escape(c["name"])}</div>'
        f'<div class="cbs-desc">{html.escape(c["description"])}</div>'
        f'<div class="cbs-meta">'
        f'<span>US: <strong>{html.escape(", ".join(c["us_ids"]))}</strong></span> · '
        f'<span>Testy: <strong>{c["tests_count"]}</strong> (+{c["positive_count"]} / -{c["negative_count"]})</span> · '
        f'<span>Asserty: <strong>{c["asserts_count"]}</strong></span>'
        f"</div>"
        f"</div>"
        for c in cov["critical_scenarios"]
    )

    story_matrix_rows: list[str] = []
    for st in cov["stories"]:
        crit_badge = (
            '<span class="pill pill-crit">Kritická</span>'
            if st["critical"]
            else ('<span class="pill cov-oos">Mimo rozsah</span>' if st["out_of_scope"] else '<span class="pill pill-neutral">Standardní</span>')
        )
        if st["tests"]:
            test_items_html = "".join(
                f'<li>'
                f'<span class="pill {"pol-pos" if t["polarity"] == "positive" else "pol-neg"}">{html.escape("+" if t["polarity"] == "positive" else "−")}</span> '
                f'<code>{html.escape(t["file"])}::{html.escape(t["name"])}</code> '
                f'<span class="muted">(L{t["line"]}, {t["total_assertions"]} assertů)</span>'
                f"</li>"
                for t in st["tests"]
            )
            concrete_tests_html = f'<ul class="us-tests-list">{test_items_html}</ul>'
        else:
            concrete_tests_html = f'<span class="muted">{html.escape(st["status_note"])}</span>'

        story_matrix_rows.append(
            f'<tr data-cov-status="{html.escape(st["status"])}">'
            f'<td><strong>{html.escape(st["id"])}</strong><br>{crit_badge}</td>'
            f'<td><div><strong>{html.escape(st["title"])}</strong></div>'
            f'<div class="muted" style="font-size:0.78rem;">{html.escape(st["module"])} · {html.escape(st["status_note"])}</div></td>'
            f'<td><span class="pill {st["status_css"]}">{st["status_icon"]} {html.escape(st["status_label"])}</span></td>'
            f'<td class="num">{st["manual_tc_count"]}</td>'
            f'<td class="num"><strong>{st["at_count"]}</strong><br><span class="muted" style="font-size:0.74rem;">+{st["positive_count"]} / −{st["negative_count"]}</span></td>'
            f'<td class="num">{st["assert_count"]}</td>'
            f'<td>{concrete_tests_html}</td>'
            f"</tr>"
        )

    # 1. Karty souborů a testů
    file_blocks: list[str] = []
    for fobj in inventory["files"]:
        test_cards: list[str] = []
        for t in fobj["tests"]:
            all_t_asserts = t["direct_assertions"] + t["po_assertions"]
            kinds_set = sorted({a["kind"] for a in all_t_asserts})
            cats_set = sorted({a.get("category", "business") for a in all_t_asserts})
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
                cat_id = a.get("category", "business")
                cat_lbl, cat_css = ASSERT_CATEGORY_META.get(cat_id, ("Byznysové pravidlo / API / Data", "cat-business"))
                assert_rows.append(
                    f'<tr data-kind="{html.escape(a["kind"])}" data-cat="{html.escape(cat_id)}">'
                    f'<td class="col-line">L{a["line"]}</td>'
                    f'<td><span class="badge {badge_cls}">{html.escape(a["kind_label"])}</span></td>'
                    f'<td><span class="badge {cat_css}-badge">{html.escape(cat_lbl)}</span></td>'
                    f'<td class="col-matcher"><code>{html.escape(a["matcher"])}</code></td>'
                    f'<td class="col-expr"><code>{html.escape(a["expression"])}</code></td>'
                    f'<td class="col-msg">{msg_cell}</td>'
                    f"</tr>"
                )

            if assert_rows:
                table_html = (
                    '<table class="assert-table">'
                    "<thead><tr><th>Řádek</th><th>Typ</th><th>Kategorie</th><th>Matcher</th><th>Výraz kontroly</th><th>Zpráva / Zdroj</th></tr></thead>"
                    f"<tbody>{''.join(assert_rows)}</tbody>"
                    "</table>"
                )
            else:
                table_html = '<div class="empty-assert">⚠️ V tomto testu nebyly nalezeny žádné aserce!</div>'

            tc_badge = f'<span class="pill pill-tc">{html.escape(t["tc_id"])}</span>' if t["tc_id"] else ""
            us_badge = f'<span class="pill pill-us">{html.escape(t["us_id"])}</span>'
            pol_badge = f'<span class="pill {"pol-pos" if t["polarity"] == "positive" else "pol-neg"}">{html.escape(t["polarity_label"])}</span>'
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
                f'data-cats="{html.escape(",".join(cats_set))}" '
                f'data-flagged="{has_flags}" '
                f'data-search="{html.escape(search_blob)}">'
                f"<summary>"
                f'<div class="test-summary-left">'
                f'{us_badge}{tc_badge}{pol_badge}'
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
        cat_id = a.get("category", "business")
        cat_lbl, cat_css = ASSERT_CATEGORY_META.get(cat_id, ("Byznysové pravidlo / API / Data", "cat-business"))
        search_txt = f"{a['test_file']} {a['test_name']} {a['us_id']} {a['tc_id']} {a['matcher']} {cat_lbl} {a['expression']} {a['message']}".lower()
        flat_rows.append(
            f'<tr class="flat-row" data-file="{html.escape(a["test_file"])}" '
            f'data-us="{html.escape(a["us_id"])}" data-kind="{html.escape(a["kind"])}" '
            f'data-cat="{html.escape(cat_id)}" '
            f'data-search="{html.escape(search_txt)}">'
            f"<td>{idx}</td>"
            f'<td><span class="pill pill-us">{html.escape(a["us_id"])}</span></td>'
            f'<td><code>{html.escape(a["test_file"])}:L{a["line"]}</code></td>'
            f'<td><code>{html.escape(a["test_name"])}</code></td>'
            f'<td><span class="badge {badge_cls}">{html.escape(a["kind_label"])}</span></td>'
            f'<td><span class="badge {cat_css}-badge">{html.escape(cat_lbl)}</span></td>'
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

    # 5. Sekce Běh (rozšíření)
    run = inventory.get("run_status", {})
    run_failed_rows = "".join(
        f"<tr>"
        f'<td><code>{html.escape(ft["file"])}:L{ft["line"]}</code></td>'
        f'<td><code>{html.escape(ft["name"])}</code></td>'
        f'<td><span class="pill pill-err">{html.escape(ft["kind"])}</span></td>'
        f'<td class="num">{ft["duration"]:.2f} s</td>'
        f'<td><code>{html.escape(ft["message"])}</code></td>'
        f"</tr>"
        for ft in run.get("failed_tests", [])
    )
    run_flaky_rows = "".join(
        f"<tr>"
        f'<td><code>{html.escape(fl["file"])}:L{fl["line"]}</code></td>'
        f'<td><code>{html.escape(fl["name"])}</code></td>'
        f'<td class="num">{fl["passes"]} / {fl["runs"]}</td>'
        f'<td class="num">{fl["fails"]} / {fl["runs"]}</td>'
        f'<td><code>{html.escape(fl.get("pattern", "—"))}</code></td>'
        f'<td class="muted">{html.escape(fl.get("source", "run_history.json"))}</td>'
        f"</tr>"
        for fl in run.get("flaky_tests", [])
    )
    fc = run.get("flaky_check") or {}
    flaky_check_banner = (
        f'<p class="muted">Poslední opakovaný test stability (<code>docs/flaky_report.json</code>): '
        f'<strong>{fc.get("runs_count", 3)}× běh</strong> cíle <code>{html.escape(str(fc.get("target", "tests")))}</code> '
        f'({html.escape(str(fc.get("finished_at", "")))}, {fc.get("duration_sec", 0.0)} s) — '
        f'vyhodnoceno <strong>{fc.get("tests_evaluated", 0)}</strong> testů: '
        f'FLAKY <strong>{fc.get("flaky_count", 0)}</strong> · '
        f'stabilně prošlo <strong>{fc.get("stable_passed_count", 0)}</strong> · '
        f'stabilně spadlo <strong>{fc.get("stable_failed_count", 0)}</strong>.</p>'
        if fc.get("exists")
        else '<p class="muted">Dedikovaný 3× běh stability lze kdykoli spustit přes subagenta <code>flaky-test-detector</code> nebo <code>.venv\\Scripts\\python utils/detect_flaky_tests.py --runs 3</code>.</p>'
    )

    # 6. Sekce Chyby (rozšíření – DÚ 6 + uniklé do produkce)
    defects = inventory.get("defects", {})
    sev_counts = defects.get("severity_counts", {})
    defect_rows = "".join(
        f"<tr>"
        f'<td><a href="./bug_report.html#{html.escape(d["id"])}" style="color:var(--accent);font-weight:700;">{html.escape(d["id"])}</a></td>'
        f'<td><span class="pill {"pill-err" if d["severity"] in ("Blocker", "Critical") else ("pill-warn" if d["severity"] == "Major" else "pill-neutral")}">{html.escape(d["severity"])}</span></td>'
        f'<td><span class="pill pill-us">{html.escape(d["us_id"])}</span></td>'
        f'<td><code>{html.escape(d["file"])}:L{d["line"]}</code></td>'
        f'<td><code>{html.escape(d["test_name"])}</code></td>'
        f'<td>{html.escape(d["title"])}</td>'
        f"</tr>"
        for d in defects.get("items", [])
    )
    escaped = defects.get("escaped", {})
    escaped_rows = "".join(
        f"<tr>"
        f'<td><strong>{html.escape(str(eb.get("id", "PROD")))}</strong></td>'
        f'<td><span class="pill pill-err">{html.escape(str(eb.get("severity", "Major")))}</span></td>'
        f'<td>{html.escape(str(eb.get("detected_at", "")))}</td>'
        f'<td>{html.escape(str(eb.get("title", "")))}</td>'
        f'<td>{html.escape(str(eb.get("root_cause", "")))}</td>'
        f'<td><code>{html.escape(str(eb.get("linked_test", "—")))}</code></td>'
        f"</tr>"
        for eb in escaped.get("bugs", [])
    )

    # 7. Sekce Projekt (rozšíření)
    proj = inventory.get("project_info", {})
    tech_rows = "".join(
        f"<tr><td><strong>{html.escape(ts['name'])}</strong></td><td><code>{html.escape(ts['version'])}</code></td><td>{html.escape(ts['role'])}</td></tr>"
        for ts in proj.get("tech_stack", [])
    )
    uncommitted_rows = "".join(
        f'<tr><td><span class="pill pill-warn">{html.escape(uf["status"])}</span></td><td><code>{html.escape(uf["path"])}</code></td></tr>'
        for uf in git.get("uncommitted_files", [])
    )
    proj_test_file_rows = "".join(
        f'<tr><td><code>{html.escape(tf["path"])}</code></td><td class="num">{tf["line_count"]}</td><td class="num">{tf["tests"]}</td><td class="num">{tf["asserts"]}</td></tr>'
        for tf in proj.get("test_files", [])
    )
    proj_doc_rows = "".join(
        f'<tr><td><code>{html.escape(doc["path"])}</code></td><td><span class="pill pill-neutral">{html.escape(doc["category"])}</span></td><td>{html.escape(doc["updated"])}</td><td class="num">{doc["size_kb"]} KB</td></tr>'
        for doc in proj.get("docs", [])
    )

    # 8. Sekce Agentická vrstva (rozšíření – k obhajobě v lekci 9)
    agentic = inventory.get("agentic_layer", {})
    hook_rows = "".join(
        f"<tr>"
        f'<td><strong>{html.escape(hk["name"])}</strong></td>'
        f'<td><span class="pill {"pill-ok" if hk["enabled"] else "pill-warn"}">{"Zapnuto" if hk["enabled"] else "Vypnuto"}</span></td>'
        f'<td><code>{html.escape(hk["events"])}</code></td>'
        f'<td><code>{html.escape(hk["file"])}:L{hk["line"]}</code></td>'
        f'<td>{html.escape(hk["purpose"])}</td>'
        f"</tr>"
        for hk in agentic.get("hooks", [])
    )
    skill_rows = "".join(
        f"<tr>"
        f'<td><strong>{html.escape(sk["name"])}</strong></td>'
        f'<td><code>{html.escape(sk["file"])}:L{sk["line"]}</code></td>'
        f'<td>{", ".join(f"<code>{html.escape(sc)}</code>" for sc in sk["scripts"]) or "<span class=muted>—</span>"}</td>'
        f'<td>{html.escape(sk["description"])}</td>'
        f"</tr>"
        for sk in agentic.get("skills", [])
    )
    subagent_rows = "".join(
        f"<tr>"
        f'<td><strong>{html.escape(sa["name"])}</strong></td>'
        f'<td><code>{html.escape(sa["file"])}:L{sa["line"]}</code></td>'
        f'<td><code>{html.escape(sa["tools"])}</code></td>'
        f'<td>{html.escape(sa["description"])}</td>'
        f"</tr>"
        for sa in agentic.get("subagents", [])
    )

    # Inline lokalizace problémů přímo v kartách metrik (soubor + řádek + název testu/metody)
    def _render_metric_findings(entries: list[str], label: str, ok_text: str = "✅ Žádný problém") -> str:
        if not entries:
            return f'<div class="metric-ok">{html.escape(ok_text)}</div>'
        li_html = "".join(f"<li>{item}</li>" for item in entries)
        return (
            f'<details class="metric-details" open>'
            f'<summary>{html.escape(label)} ({len(entries)})</summary>'
            f'<ul class="metric-list">{li_html}</ul>'
            f"</details>"
        )

    flagged_kpi_entries = [
        f'<code>{html.escape(t["rel_path"])}:L{t["line"]}</code> · <strong>{html.escape(t["name"])}</strong> ({html.escape(fl["text"])})'
        for t in inventory["tests"]
        for fl in t["flags"]
    ]
    noop_and_empty_entries = [
        f'<code>{html.escape(a["file"])}:L{a["line"]}</code> · <strong>{html.escape(a["test_name"])}</strong> — {html.escape(a["reason"])}'
        for a in q["noop_asserts"]
    ] + [
        f'<code>{html.escape(t["file"])}:L{t["line"]}</code> · <strong>{html.escape(t["test_name"])}</strong> — 0 assertů'
        for t in q["tests_without_asserts"]
    ]
    wait_metric_entries = [
        f'<code>{html.escape(w["file"])}:L{w["line"]}</code> · <strong>{html.escape(w["context"])}</strong> — <code>{html.escape(w["expression"])}</code>'
        for w in q["hardcoded_waits"]
    ]
    direct_loc_metric_entries = [
        f'<code>{html.escape(l["file"])}:L{l["line"]}</code> · <strong>{html.escape(l["context"])}</strong> — <code>{html.escape(l["selector"])}</code>'
        for l in q["direct_locators_in_tests"]
    ]
    fragile_loc_metric_entries = [
        f'<code>{html.escape(l["file"])}:L{l["line"]}</code> · <strong>{html.escape(l["context"])}</strong> — <code>{html.escape(l["selector"])}</code>'
        for l in q["fragile_locators"]
    ]
    us_oos_ids = [st["id"] for st in cov["stories"] if st["status"] == "out_of_scope"]
    us_ok_msg = (
        f"✅ Všechny US v rozsahu pokryty (mimo rozsah: {', '.join(us_oos_ids)})"
        if us_oos_ids
        else "✅ Všechny US v rozsahu pokryty"
    )
    us_gap_entries = []
    for st in cov["stories"]:
        if st["status"] in ("partial", "missing"):
            refs = ", ".join(
                f'<code>{html.escape(t["rel_path"])}:L{t["line"]}</code> ({html.escape(t["name"])})'
                for t in st["tests"][:2]
            )
            ref_suffix = f" · {refs}" if refs else " · žádný test v <code>tests/</code>"
            us_gap_entries.append(
                f'<strong>{html.escape(st["id"])}</strong> ({html.escape(st["status_label"])}) — {html.escape(st["title"])}{ref_suffix}'
            )
    polarity_gap_entries = []
    for st in cov["stories"]:
        if st["status"] == "out_of_scope":
            continue
        if st["negative_count"] == 0 or st["positive_count"] == 0:
            missing_side = "0 negativních testů" if st["negative_count"] == 0 else "0 pozitivních testů"
            first_ref = (
                f'<code>{html.escape(st["tests"][0]["rel_path"])}:L{st["tests"][0]["line"]}</code> · <strong>{html.escape(st["tests"][0]["name"])}</strong>'
                if st["tests"]
                else "<code>tests/</code> (chybí test)"
            )
            polarity_gap_entries.append(
                f'<strong>{html.escape(st["id"])}</strong> ({missing_side}) — {first_ref}'
            )
    cbs_gap_entries = [
        f'<strong>{html.escape(c["id"])}</strong> ({html.escape(c["status_label"])}) — {html.escape(c["name"])} ({", ".join(c["us_ids"])})'
        for c in cov["critical_scenarios"]
        if c["status"] != "full"
    ]
    run_fail_metric_entries = [
        f'<code>{html.escape(ft["file"])}:L{ft["line"]}</code> · <strong>{html.escape(ft["clean_name"])}</strong>'
        for ft in run.get("failed_tests", [])
    ] + [
        f'<span class="pill pill-warn">FLAKY</span> <code>{html.escape(fl["file"])}:L{fl["line"]}</code> · <strong>{html.escape(fl["name"])}</strong> ({fl["fails"]}/{fl["runs"]} pádů)'
        for fl in run.get("flaky_tests", [])
    ]
    bug_metric_entries = [
        f'<a href="./bug_report.html#{html.escape(d["id"])}" style="color:var(--accent);font-weight:700;">{html.escape(d["id"])}</a> [{html.escape(d["severity"])}] · <code>{html.escape(d["file"])}:L{d["line"]}</code> · <strong>{html.escape(d["test_name"].split("[")[0])}</strong>'
        for d in defects.get("items", [])
    ] + [
        f'<span class="pill pill-err">PROD</span> <strong>{html.escape(str(eb.get("id", "PROD")))}</strong> — {html.escape(str(eb.get("title", "")))} (<code>{html.escape(str(eb.get("linked_test", "chybí test")))}</code>)'
        for eb in escaped.get("bugs", [])
    ]
    git_dirty_entries = [
        f'<span class="pill pill-warn">{html.escape(uf["status"])}</span> <code>{html.escape(uf["path"])}</code>'
        for uf in git.get("uncommitted_files", [])
    ]
    disabled_hook_entries = [
        f'<code>{html.escape(hk["file"])}:L{hk["line"]}</code> · <strong>{html.escape(hk["name"])}</strong> (vypnuto)'
        for hk in agentic.get("hooks", [])
        if not hk["enabled"]
    ]

    kpi_flags_inline = _render_metric_findings(flagged_kpi_entries, "Kde je porušení", "✅ 0 porušení")
    noop_inline = _render_metric_findings(noop_and_empty_entries, "Kde je problém")
    waits_inline = _render_metric_findings(wait_metric_entries, "Kde je tvrdé čekání")
    direct_loc_inline = _render_metric_findings(direct_loc_metric_entries, "Kde je lokátor mimo POM")
    fragile_loc_inline = _render_metric_findings(fragile_loc_metric_entries, "Kde jsou křehké lokátory")
    us_gap_inline = _render_metric_findings(us_gap_entries, "Nepokryté / částečné US", us_ok_msg)
    polarity_gap_inline = _render_metric_findings(
        polarity_gap_entries,
        "US bez negativních / pozitivních testů",
        "✅ Každá US v rozsahu má pozitivní i negativní testy",
    )
    cbs_gap_inline = _render_metric_findings(cbs_gap_entries, "Neúplné kritické scénáře", "✅ Všech 6 kritických scénářů plně pokryto")
    run_fail_inline = _render_metric_findings(run_fail_metric_entries, "Padající / flaky testy (soubor + test)", "✅ Všechny testy v posledním běhu prošly")
    bugs_inline = _render_metric_findings(bug_metric_entries, "Nalezené vady (soubor + test)", "✅ Žádné otevřené vady")
    git_dirty_inline = _render_metric_findings(git_dirty_entries, "Necommitnuté soubory", "✅ Čistý Git strom")
    agentic_warn_inline = _render_metric_findings(disabled_hook_entries, "Vypnuté hooky", "✅ Všechny ochranné hooky zapnuty")

    # Doporučení prvního kroku ke zlepšení u každé metriky (pouze návrh – přehled kód nikdy nemění)
    def _render_metric_rec(step_html: str) -> str:
        return (
            f'<div class="metric-rec">'
            f'<span class="metric-rec-label">💡 První krok ke zlepšení (jen návrh):</span> '
            f"{step_html}"
            f"</div>"
        )

    flagged_tests = [t for t in inventory["tests"] if t["flags"]]
    if flagged_tests:
        ft0 = flagged_tests[0]
        rec_kpi_flags = _render_metric_rec(
            f'Otevřít <code>{html.escape(ft0["rel_path"])}:L{ft0["line"]}</code> '
            f'(<strong>{html.escape(ft0["name"])}</strong>) a odstranit porušení: {html.escape(ft0["flags"][0]["text"])}.'
        )
    else:
        rec_kpi_flags = _render_metric_rec(
            "Udržet 0 porušení zapnutým hookem <code>ochrana-testu</code> a občasnou revizí přes subagenta <code>test-assert-auditor</code>."
        )

    if q["noop_asserts"]:
        na0 = q["noop_asserts"][0]
        rec_noop = _render_metric_rec(
            f'Nahradit prázdný/triviální assert v <code>{html.escape(na0["file"])}:L{na0["line"]}</code> '
            f'(<strong>{html.escape(na0["test_name"])}</strong>) konkrétním web-first <code>expect(...)</code> dle akceptačního kritéria.'
        )
    elif q["tests_without_asserts"]:
        ta0 = q["tests_without_asserts"][0]
        rec_noop = _render_metric_rec(
            f'Doplnit alespoň jednu jednoznačnou aserci do <code>{html.escape(ta0["file"])}:L{ta0["line"]}</code> '
            f'(<strong>{html.escape(ta0["test_name"])}</strong>).'
        )
    else:
        rec_noop = _render_metric_rec(
            "Při revizi testů zkontrolovat, že všechny sliby v docstrinzích (např. editovatelnost vstupů) mají odpovídající web-first <code>expect(...)</code>."
        )

    if q["hardcoded_waits"]:
        hw0 = q["hardcoded_waits"][0]
        rec_waits = _render_metric_rec(
            f'Nahradit <code>{html.escape(hw0["expression"])}</code> v <code>{html.escape(hw0["file"])}:L{hw0["line"]}</code> '
            f'(<strong>{html.escape(hw0["context"])}</strong>) automatickým čekáním Playwrightu (<code>expect(...).to_be_visible()</code>).'
        )
    else:
        rec_waits = _render_metric_rec(
            "Sjednotit ručně předávané <code>timeout=10000</code> v testech na sdílenou konstantu <code>Config.DEFAULT_TIMEOUT</code> a web-first aserce."
        )

    if q["direct_locators_in_tests"]:
        dl0 = q["direct_locators_in_tests"][0]
        rec_direct_loc = _render_metric_rec(
            f'Přesunout přímý lokátor <code>{html.escape(dl0["selector"])}</code> z <code>{html.escape(dl0["file"])}:L{dl0["line"]}</code> '
            f'do příslušného Page Objectu ve složce <code>pages/</code>.'
        )
    else:
        rec_direct_loc = _render_metric_rec(
            "Udržet nulový počet přímých lokátorů v <code>tests/</code> a postupně zapouzdřit i sdílené navigační kroky (např. klik na profil) do metod v <code>pages/</code>."
        )

    if q["fragile_locators"]:
        fl0 = q["fragile_locators"][0]
        rec_fragile_loc = _render_metric_rec(
            f'Začít u <code>{html.escape(fl0["file"])}:L{fl0["line"]}</code> (<code>{html.escape(fl0["selector"])}</code>): '
            f'podle STOP pravidla vyžádat u vývoje doplnění <code>data-test</code> atributu a poté selektor nahradit.'
        )
    else:
        rec_fragile_loc = _render_metric_rec(
            "Všechny lokátory jsou odolné — při přidávání nových prvků trvat na atributu <code>data-test</code> / <code>data-testid</code>."
        )

    gap_stories = [st for st in cov["stories"] if st["status"] in ("partial", "missing")]
    if gap_stories:
        gs0 = gap_stories[0]
        rec_us = _render_metric_rec(
            f'Navrhnout a doplnit chybějící scénář pro <strong>{html.escape(gs0["id"])}</strong> '
            f'({html.escape(gs0["title"])}) podle akceptačních kritérií.'
        )
    else:
        rec_us = _render_metric_rec(
            "Pravidelně porovnávat dílčí akceptační kritéria v <code>docs/pokryti-testy.md</code> (např. nahrání obrázku u US-14 či odhlášení kurzu u US-13)."
        )

    pol_gap_stories = [
        st for st in cov["stories"]
        if st["status"] != "out_of_scope" and (st["negative_count"] == 0 or st["positive_count"] == 0)
    ]
    if pol_gap_stories:
        pg0 = pol_gap_stories[0]
        missing_kind = "negativní" if pg0["negative_count"] == 0 else "pozitivní"
        rec_polarity = _render_metric_rec(
            f'Doplnit první {missing_kind} test pro <strong>{html.escape(pg0["id"])}</strong> '
            f'({html.escape(pg0["title"])}), aby měla každá US v rozsahu oba typy kontrol.'
        )
    else:
        rec_polarity = _render_metric_rec(
            "Poměr pozitivních a negativních testů je vyvážený — u každého nového test casu dál navrhovat alespoň 1 hraniční nebo negativní scénář."
        )

    gap_cbs = [c for c in cov["critical_scenarios"] if c["status"] != "full"]
    if gap_cbs:
        cb0 = gap_cbs[0]
        rec_cbs = _render_metric_rec(
            f'Prioritně pokrýt kritický scénář <strong>{html.escape(cb0["id"])}</strong> ({html.escape(cb0["name"])}) přes {", ".join(cb0["us_ids"])}.'
        )
    else:
        rec_cbs = _render_metric_rec(
            "Všech 6 kritických scénářů je pokryto — spouštět je jako povinnou smoke regresi po každém nasazení aplikace."
        )

    if run.get("flaky_tests"):
        flk0 = run["flaky_tests"][0]
        rec_run = _render_metric_rec(
            f'Izolovat nestabilní test <code>{html.escape(flk0["file"])}:L{flk0["line"]}</code> '
            f'(<strong>{html.escape(flk0["name"])}</strong>) spuštěním <code>flaky-test-detector</code> 3× za sebou a zjistit příčinu kolísání.'
        )
    elif run.get("failed_tests"):
        rf0 = run["failed_tests"][0]
        rec_run = _render_metric_rec(
            f'Zkontrolovat příčinu selhání prvního padajícího testu <code>{html.escape(rf0["file"])}:L{rf0["line"]}</code> '
            f'(<strong>{html.escape(rf0["clean_name"])}</strong>) v <code>docs/bug_report.html</code> bez oslabování asercí.'
        )
    else:
        rec_run = _render_metric_rec(
            "Pravidelně ověřovat stabilitu přes <code>flaky-test-detector</code> (3× běh) a sledovat trend v <code>docs/metrics_history.json</code>."
        )

    crit_defects = [d for d in defects.get("items", []) if d.get("severity") in ("Blocker", "Critical")]
    if crit_defects:
        cd0 = crit_defects[0]
        rec_bugs = _render_metric_rec(
            f'Prioritně eskalovat vývojářům <strong>{html.escape(cd0["id"])}</strong> [{html.escape(cd0["severity"])}] '
            f'(<code>{html.escape(cd0["file"])}:L{cd0["line"]}</code>) včetně screenshotu a trace z <code>docs/bug_report.html</code>.'
        )
    elif defects.get("items"):
        cd0 = defects["items"][0]
        rec_bugs = _render_metric_rec(
            f'Předat <strong>{html.escape(cd0["id"])}</strong> (<code>{html.escape(cd0["file"])}:L{cd0["line"]}</code>) k opravě a po fixu ověřit regresním během.'
        )
    else:
        rec_bugs = _render_metric_rec(
            "Průběžně aktualizovat <code>docs/escaped_bugs.json</code> při každém incidentu z produkce a doplňovat regresní testy."
        )

    dirty_files = git.get("uncommitted_files", [])
    if dirty_files:
        df0 = dirty_files[0]
        rec_project = _render_metric_rec(
            f'Zkontrolovat změny v <code>{html.escape(df0["path"])}</code> (<code>git diff</code>) a po ověření je uložit do čistého commitu.'
        )
    else:
        rec_project = _render_metric_rec(
            "Pracovní strom je čistý — udržovat malé tematické commity a aktuální matici v <code>docs/pokryti-testy.md</code>."
        )

    disabled_hks = [hk for hk in agentic.get("hooks", []) if not hk["enabled"]]
    if disabled_hks:
        dh0 = disabled_hks[0]
        rec_agentic = _render_metric_rec(
            f'Znovu zapnout ochranný hook <strong>{html.escape(dh0["name"])}</strong> v <code>{html.escape(dh0["file"])}:L{dh0["line"]}</code> '
            f'(<code>&quot;enabled&quot;: true</code>).'
        )
    else:
        rec_agentic = _render_metric_rec(
            "Všechny hooky jsou aktivní — jako další krok lze přidat Git <code>pre-commit</code> nebo CI workflow pro kontrolu i při ručních úpravách mimo agenta."
        )

    # Trend v čase (historie metrik uložená v docs/metrics_history.json)
    mh = inventory.get("metrics_history", {"source": "docs/metrics_history.json", "count": 0, "entries": []})
    mh_entries = mh.get("entries", [])
    trend_scope_svg = _render_svg_trend_chart(
        mh_entries,
        series=[
            {"key": "tests", "label": "Počet testů", "color": "#38bdf8", "axis": 0},
            {"key": "asserts", "label": "Celkem assertů", "color": "#22c55e", "axis": 1},
        ],
        title="Vývoj rozsahu: Testy vs. Asserty",
        subtitle=f"{len(mh_entries)} snímků · levá osa: testy, pravá osa: asserty",
    )
    trend_quality_svg = _render_svg_trend_chart(
        mh_entries,
        series=[
            {"key": "error_flags", "label": "Kvalitativní porušení", "color": "#ef4444", "axis": 0, "force_zero": True},
            {"key": "fragile_locators", "label": "Křehké lokátory", "color": "#f59e0b", "axis": 0, "force_zero": True},
            {"key": "defects", "label": "Otevřené vady (DÚ 6)", "color": "#a78bfa", "axis": 0, "force_zero": True},
            {"key": "pass_rate_pct", "label": "Úspěšnost běhu", "color": "#2dd4bf", "axis": 1, "unit": " %", "force_zero": True},
        ],
        title="Vývoj kvality a stability v čase",
        subtitle="levá osa: porušení / křehké lokátory / vady · pravá osa: % úspěšnosti",
    )

    def _fmt_delta(curr: int | float | None, first: int | float | None, invert: bool = False) -> str:
        if curr is None or first is None:
            return '<span class="delta-flat">—</span>'
        diff = curr - first
        if diff == 0:
            return '<span class="delta-flat">±0</span>'
        sign = "+" if diff > 0 else ""
        good = (diff < 0) if invert else (diff > 0)
        cls = "delta-up" if good else "delta-down"
        val_txt = f"{sign}{int(diff) if diff == int(diff) else round(diff, 1)}"
        return f'<span class="{cls}">{val_txt}</span>'

    if mh_entries:
        first_pt, last_pt = mh_entries[0], mh_entries[-1]
        first_date = str(first_pt.get("timestamp", ""))[:10]
        max_flags = max(int(e.get("error_flags") or 0) for e in mh_entries)
        trend_summary_pills = (
            f'<span class="cat-chip">Od <strong>{html.escape(first_date)}</strong> do <strong>{html.escape(str(last_pt.get("timestamp", ""))[:16])}</strong> ({len(mh_entries)} snímků)</span>'
            f'<span class="cat-chip">Testy: <strong>{last_pt.get("tests", 0)}</strong> ({_fmt_delta(last_pt.get("tests"), first_pt.get("tests"))})</span>'
            f'<span class="cat-chip">Asserty: <strong>{last_pt.get("asserts", 0)}</strong> ({_fmt_delta(last_pt.get("asserts"), first_pt.get("asserts"))})</span>'
            f'<span class="cat-chip">Porušení: <strong>{last_pt.get("error_flags", 0)}</strong> (max. v historii: {max_flags})</span>'
        )
    else:
        trend_summary_pills = '<span class="muted">Historie zatím neobsahuje žádné snímky.</span>'

    trend_table_rows_list: list[str] = []
    for idx_rev in range(len(mh_entries) - 1, -1, -1):
        pt = mh_entries[idx_rev]
        prev_pt = mh_entries[idx_rev - 1] if idx_rev > 0 else None
        d_tests = _fmt_delta(pt.get("tests"), prev_pt.get("tests")) if prev_pt else '<span class="delta-flat">start</span>'
        d_asserts = _fmt_delta(pt.get("asserts"), prev_pt.get("asserts")) if prev_pt else '<span class="delta-flat">start</span>'
        flags_v = pt.get("error_flags", 0)
        flags_badge = f'<span class="pill {"pill-ok" if flags_v == 0 else "pill-err"}">{flags_v}</span>'
        frag_v = pt.get("fragile_locators")
        frag_txt = str(frag_v) if frag_v is not None else '<span class="muted">—</span>'
        pr_v = pt.get("pass_rate_pct")
        pr_txt = f"{pr_v} %" if pr_v is not None else '<span class="muted">—</span>'
        def_v = pt.get("defects")
        def_txt = str(def_v) if def_v is not None else '<span class="muted">—</span>'
        trend_table_rows_list.append(
            f"<tr>"
            f'<td><code>{html.escape(str(pt.get("timestamp", "")))}</code></td>'
            f'<td><span class="pill pill-neutral">{html.escape(str(pt.get("trigger", "")))}</span></td>'
            f'<td><code>{html.escape(str(pt.get("commit", "—")))}</code></td>'
            f'<td class="num"><strong>{pt.get("tests", 0)}</strong> ({d_tests})</td>'
            f'<td class="num"><strong>{pt.get("asserts", 0)}</strong> ({d_asserts})</td>'
            f'<td class="num">{flags_badge}</td>'
            f'<td class="num">{frag_txt}</td>'
            f'<td class="num">{pr_txt}</td>'
            f'<td class="num">{def_txt}</td>'
            f"</tr>"
        )
    trend_table_rows = "".join(trend_table_rows_list)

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
      flex-direction: column;
      gap: 8px;
      background: rgba(15, 23, 42, 0.78);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 16px;
      font-size: 0.84rem;
      max-width: 760px;
    }}
    .live-row {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }}
    .run-log-bar {{
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: 8px;
      padding-top: 8px;
      border-top: 1px solid rgba(51, 65, 85, 0.8);
      font-size: 0.8rem;
      color: var(--muted);
    }}
    .run-log-bar code {{
      color: #e2e8f0;
      background: rgba(30, 41, 59, 0.9);
      padding: 2px 7px;
      border-radius: 6px;
      border: 1px solid var(--border);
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
    .badge-fragile {{ background: rgba(239, 68, 68, 0.2); color: #fca5a5; }}
    .badge-resilient {{ background: rgba(34, 197, 94, 0.16); color: var(--ok); }}

    .cat-business, .cat-business-badge {{ background: rgba(56, 189, 248, 0.2); color: #7dd3fc; }}
    .cat-text, .cat-text-badge {{ background: rgba(167, 139, 250, 0.2); color: #c4b5fd; }}
    .cat-nav, .cat-nav-badge {{ background: rgba(245, 158, 11, 0.2); color: #fcd34d; }}
    .cat-auth, .cat-auth-badge {{ background: rgba(244, 114, 182, 0.2); color: #f9a8d4; }}
    .cat-ui, .cat-ui-badge {{ background: rgba(45, 212, 191, 0.2); color: #5eead4; }}
    .cat-noop, .cat-noop-badge {{ background: rgba(239, 68, 68, 0.24); color: #fca5a5; }}

    .bar-seg.cat-business {{ background: #38bdf8; }}
    .bar-seg.cat-text {{ background: #a78bfa; }}
    .bar-seg.cat-nav {{ background: #f59e0b; }}
    .bar-seg.cat-auth {{ background: #f472b6; }}
    .bar-seg.cat-ui {{ background: #2dd4bf; }}
    .bar-seg.cat-noop {{ background: #ef4444; }}
    .bar-seg.loc-resilient {{ background: #22c55e; }}
    .bar-seg.loc-fragile {{ background: #ef4444; }}

    .quality-panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 20px;
      margin-bottom: 22px;
    }}
    .quality-panel h2 {{
      margin: 0 0 14px 0;
      font-size: 1.08rem;
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .quality-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }}
    .q-box {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
    }}
    .q-title {{
      font-size: 0.76rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }}
    .q-val {{
      font-size: 1.5rem;
      font-weight: 700;
      margin-top: 4px;
    }}
    .q-val.ok {{ color: var(--ok); }}
    .q-val.warn {{ color: var(--warn); }}
    .q-val.err {{ color: var(--err); }}
    .q-sub {{ font-size: 0.78rem; color: var(--muted); margin-top: 3px; }}
    .metric-ok {{
      margin-top: 8px;
      font-size: 0.75rem;
      color: var(--ok);
    }}
    .metric-details {{
      margin-top: 8px;
      border-top: 1px dashed var(--border);
      padding-top: 6px;
    }}
    .metric-details summary {{
      cursor: pointer;
      font-size: 0.75rem;
      font-weight: 600;
      color: var(--warn);
      list-style: none;
    }}
    .metric-details summary::-webkit-details-marker {{ display: none; }}
    .metric-list {{
      margin: 6px 0 0;
      padding-left: 16px;
      max-height: 170px;
      overflow-y: auto;
      font-size: 0.74rem;
      line-height: 1.45;
      color: var(--text);
    }}
    .metric-list li {{
      margin-bottom: 3px;
      word-break: break-word;
    }}
    .metric-list code {{
      font-size: 0.71rem;
      color: var(--accent);
    }}
    .metric-rec {{
      margin-top: 8px;
      padding: 7px 9px;
      background: rgba(56, 189, 248, 0.08);
      border-left: 3px solid var(--accent);
      border-radius: 6px;
      font-size: 0.74rem;
      line-height: 1.45;
      color: #cbd5e1;
    }}
    .metric-rec-label {{
      color: var(--accent);
      font-weight: 700;
    }}
    .metric-rec code {{
      font-size: 0.71rem;
      color: #e2e8f0;
    }}
    .trend-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
      gap: 14px;
      margin-top: 12px;
    }}
    .trend-card {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
    }}
    .trend-head {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px;
      margin-bottom: 8px;
      font-size: 0.84rem;
    }}
    .trend-head .muted {{ font-size: 0.75rem; }}
    .trend-svg {{
      width: 100%;
      height: auto;
      display: block;
      background: rgba(15, 23, 42, 0.55);
      border: 1px solid rgba(51, 65, 85, 0.7);
      border-radius: 8px;
    }}
    .delta-up {{ color: var(--ok); font-weight: 700; }}
    .delta-down {{ color: var(--err); font-weight: 700; }}
    .delta-flat {{ color: var(--muted); }}

    .stacked-bar {{
      display: flex;
      height: 12px;
      width: 100%;
      border-radius: 999px;
      overflow: hidden;
      background: #0f172a;
      border: 1px solid var(--border);
      margin: 8px 0 10px;
    }}
    .cat-legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .cat-chip {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 0.78rem;
    }}
    .dot {{
      width: 9px;
      height: 9px;
      border-radius: 50%;
      display: inline-block;
    }}
    .dot.cat-business {{ background: #38bdf8; }}
    .dot.cat-text {{ background: #a78bfa; }}
    .dot.cat-nav {{ background: #f59e0b; }}
    .dot.cat-auth {{ background: #f472b6; }}
    .dot.cat-ui {{ background: #2dd4bf; }}
    .dot.cat-noop {{ background: #ef4444; }}
    .dot.loc-resilient {{ background: #22c55e; }}
    .dot.loc-fragile {{ background: #ef4444; }}
    .ok-banner {{
      padding: 10px 14px;
      border-radius: 8px;
      background: rgba(34, 197, 94, 0.12);
      border: 1px solid rgba(34, 197, 94, 0.35);
      color: #86efac;
      font-size: 0.85rem;
      margin-top: 6px;
    }}
    .cov-full {{ background: rgba(34, 197, 94, 0.16); color: #86efac; border: 1px solid rgba(34, 197, 94, 0.35); }}
    .cov-partial {{ background: rgba(245, 158, 11, 0.18); color: #fcd34d; border: 1px solid rgba(245, 158, 11, 0.35); }}
    .cov-missing {{ background: rgba(239, 68, 68, 0.2); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.35); }}
    .cov-oos {{ background: rgba(148, 163, 184, 0.16); color: #cbd5e1; border: 1px solid rgba(148, 163, 184, 0.35); }}
    .pill-crit {{ background: rgba(244, 63, 94, 0.16); color: #fda4af; border: 1px solid rgba(244, 63, 94, 0.35); }}
    .pol-pos {{ background: rgba(34, 197, 94, 0.14); color: #86efac; border: 1px solid rgba(34, 197, 94, 0.3); }}
    .pol-neg {{ background: rgba(245, 158, 11, 0.16); color: #fcd34d; border: 1px solid rgba(245, 158, 11, 0.3); }}

    .bar-seg.cov-full, .dot.cov-full {{ background: #22c55e; }}
    .bar-seg.cov-partial, .dot.cov-partial {{ background: #f59e0b; }}
    .bar-seg.cov-missing, .dot.cov-missing {{ background: #ef4444; }}
    .bar-seg.cov-oos, .dot.cov-oos {{ background: #64748b; }}
    .bar-seg.pol-pos, .dot.pol-pos {{ background: #22c55e; }}
    .bar-seg.pol-neg, .dot.pol-neg {{ background: #f59e0b; }}

    .cbs-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 12px;
      margin-top: 12px;
    }}
    .cbs-card {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
    }}
    .cbs-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 6px;
    }}
    .cbs-name {{ font-weight: 700; font-size: 0.9rem; margin-bottom: 4px; }}
    .cbs-desc {{ font-size: 0.8rem; color: var(--muted); margin-bottom: 8px; }}
    .cbs-meta {{ font-size: 0.78rem; color: #cbd5e1; }}
    .us-tests-list {{
      list-style: none;
      margin: 0;
      padding: 0;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}
    .us-tests-list li {{ font-size: 0.79rem; }}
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
      <div class="live-box" data-section="report-header-meta">
        <div class="live-row">
          <span class="pulse" title="Auto-refresh aktivní"></span>
          <span><strong>Datum a čas aktualizace přehledu:</strong> <time id="updatedAt" datetime="{html.escape(inventory["generated_iso"])}">{html.escape(inventory["generated_at"])}</time></span>
          <span>·</span>
          <span><strong>Auto-refresh:</strong> {refresh_seconds} s (<span id="countdown">{refresh_seconds}</span> s)</span>
          <span>·</span>
          <span><strong>Git:</strong> <code>{html.escape(git["branch"])}@{html.escape(git["commit"])}</code></span>
          {dirty_badge}
        </div>
        <div class="run-log-bar" data-section="last-run-log">
          <strong>Poslední záznam z <code>{html.escape(inventory["run_log"]["path"])}</code>:</strong>
          <code id="lastRunLogEntry">{html.escape(inventory["run_log"]["last_entry"])}</code>
        </div>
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
        {kpi_flags_inline}
        {rec_kpi_flags}
      </div>
    </section>

    <section class="quality-panel" data-section="test-quality-core">
      <h2>🛡️ Kvalita testů (jádro)</h2>
      <div class="quality-grid">
        <div class="q-box">
          <div class="q-title">Asserty, které nic neověřují / testy bez ověření</div>
          <div class="q-val {"ok" if (s["noop_asserts_count"] + s["tests_without_asserts_count"]) == 0 else "err"}">{s["noop_asserts_count"] + s["tests_without_asserts_count"]}</div>
          <div class="q-sub">prázdné / x==x / True: <strong>{s["noop_asserts_count"]}</strong> · testy bez assertu: <strong>{s["tests_without_asserts_count"]}</strong></div>
          {noop_inline}
          {rec_noop}
        </div>
        <div class="q-box">
          <div class="q-title">Natvrdo zadaná čekání</div>
          <div class="q-val {"ok" if s["hardcoded_waits_count"] == 0 else "err"}">{s["hardcoded_waits_count"]}</div>
          <div class="q-sub"><code>time.sleep</code> / <code>wait_for_timeout</code> (tests/ i pages/)</div>
          {waits_inline}
          {rec_waits}
        </div>
        <div class="q-box">
          <div class="q-title">Lokátory přímo v testech mimo POM</div>
          <div class="q-val {"ok" if s["direct_locators_in_tests_count"] == 0 else "err"}">{s["direct_locators_in_tests_count"]}</div>
          <div class="q-sub">přímá volání <code>page.locator</code> / <code>get_by_*</code> v <code>tests/</code></div>
          {direct_loc_inline}
          {rec_direct_loc}
        </div>
        <div class="q-box">
          <div class="q-title">Odolné vs. křehké lokátory ({s["locators_total"]} celkem)</div>
          <div class="q-val {"ok" if s["locators_fragile"] == 0 else "warn"}">{s["locators_resilient"]} / {s["locators_fragile"]}</div>
          <div class="q-sub">odolné: <strong>{s["locators_resilient_pct"]} %</strong> (test-id {sub["test_id"]}, role {sub["role"]}, text {sub["text"]}) · křehké: <strong>{s["locators_fragile_pct"]} %</strong> (CSS {sub["css_fragile"]}, XPath {sub["xpath"]})</div>
          {fragile_loc_inline}
          {rec_fragile_loc}
        </div>
      </div>

      <div>
        <div class="q-title">Rozdělení assertů do kategorií ({s["total_asserts"]} celkem)</div>
        <div class="stacked-bar">{cat_segments}</div>
        <div class="cat-legend">{cat_legend}</div>
      </div>

      <div style="margin-top:14px;">
        <div class="q-title">Poměr odolných a křehkých lokátorů v projektu</div>
        <div class="stacked-bar">
          <div class="bar-seg loc-resilient" style="width:{s["locators_resilient_pct"]}%" title="Odolné lokátory: {s["locators_resilient"]} ({s["locators_resilient_pct"]} %)"></div>
          <div class="bar-seg loc-fragile" style="width:{s["locators_fragile_pct"]}%" title="Křehké lokátory: {s["locators_fragile"]} ({s["locators_fragile_pct"]} %)"></div>
        </div>
        <div class="cat-legend">
          <span class="cat-chip"><span class="dot loc-resilient"></span>Odolné – test-id: <strong>{sub["test_id"]}</strong></span>
          <span class="cat-chip"><span class="dot loc-resilient"></span>Odolné – role: <strong>{sub["role"]}</strong></span>
          <span class="cat-chip"><span class="dot loc-resilient"></span>Odolné – text/label: <strong>{sub["text"]}</strong></span>
          <span class="cat-chip"><span class="dot loc-fragile"></span>Křehké – dlouhé/křehké CSS: <strong>{sub["css_fragile"]}</strong></span>
          <span class="cat-chip"><span class="dot loc-fragile"></span>Křehké – XPath: <strong>{sub["xpath"]}</strong></span>
        </div>
      </div>
    </section>

    <section class="quality-panel" data-section="coverage-core">
      <h2>🎯 Pokrytí (jádro)</h2>
      <div class="quality-grid">
        <div class="q-box">
          <div class="q-title">User Stories – stavy pokrytí</div>
          <div class="q-val ok">{s["us_full"]} plně · {s["us_partial"]} částečně</div>
          <div class="q-sub">chybí test: <strong>{s["us_missing"]}</strong> · mimo rozsah: <strong>{s["us_out_of_scope"]}</strong> (celkem {len(cov["stories"])} položek)</div>
          {us_gap_inline}
          {rec_us}
        </div>
        <div class="q-box">
          <div class="q-title">Poměr pozitivních a negativních testů</div>
          <div class="q-val">{s["positive_tests"]} / {s["negative_tests"]}</div>
          <div class="q-sub">pozitivní: <strong>{s["positive_pct"]} %</strong> · negativní / hraniční: <strong>{s["negative_pct"]} %</strong></div>
          {polarity_gap_inline}
          {rec_polarity}
        </div>
        <div class="q-box">
          <div class="q-title">Kritické byznysové scénáře ({s["critical_total"]})</div>
          <div class="q-val {"ok" if s["critical_missing"] == 0 else "err"}">{s["critical_full"]} plně · {s["critical_partial"]} částečně</div>
          <div class="q-sub">nepokryté kritické scénáře: <strong>{s["critical_missing"]}</strong></div>
          {cbs_gap_inline}
          {rec_cbs}
        </div>
      </div>

      <div>
        <div class="q-title">Rozdělení User Stories podle stavu</div>
        <div class="stacked-bar">
          <div class="bar-seg cov-full" style="width:{us_full_pct}%" title="Plně: {s['us_full']} ({us_full_pct} %)"></div>
          <div class="bar-seg cov-partial" style="width:{us_partial_pct}%" title="Částečně: {s['us_partial']} ({us_partial_pct} %)"></div>
          <div class="bar-seg cov-missing" style="width:{us_missing_pct}%" title="Chybí test: {s['us_missing']} ({us_missing_pct} %)"></div>
          <div class="bar-seg cov-oos" style="width:{us_oos_pct}%" title="Mimo rozsah: {s['us_out_of_scope']} ({us_oos_pct} %)"></div>
        </div>
        <div class="cat-legend">
          <span class="cat-chip"><span class="dot cov-full"></span>Plně: <strong>{s["us_full"]}</strong></span>
          <span class="cat-chip"><span class="dot cov-partial"></span>Částečně: <strong>{s["us_partial"]}</strong></span>
          <span class="cat-chip"><span class="dot cov-missing"></span>Chybí test: <strong>{s["us_missing"]}</strong></span>
          <span class="cat-chip"><span class="dot cov-oos"></span>Mimo rozsah: <strong>{s["us_out_of_scope"]}</strong></span>
        </div>
      </div>

      <div style="margin-top:14px;">
        <div class="q-title">Poměr pozitivních vs. negativních / hraničních testů</div>
        <div class="stacked-bar">
          <div class="bar-seg pol-pos" style="width:{s["positive_pct"]}%" title="Pozitivní: {s['positive_tests']} ({s['positive_pct']} %)"></div>
          <div class="bar-seg pol-neg" style="width:{s["negative_pct"]}%" title="Negativní / Hraniční: {s['negative_tests']} ({s['negative_pct']} %)"></div>
        </div>
        <div class="cat-legend">
          <span class="cat-chip"><span class="dot pol-pos"></span>Pozitivní testy (Happy path): <strong>{s["positive_tests"]}</strong> ({s["positive_pct"]} %)</span>
          <span class="cat-chip"><span class="dot pol-neg"></span>Negativní / Hraniční / RBAC testy: <strong>{s["negative_tests"]}</strong> ({s["negative_pct"]} %)</span>
        </div>
      </div>

      <div style="margin-top:16px;">
        <div class="q-title">Kritické byznysové scénáře</div>
        <div class="cbs-grid">{critical_cards_html}</div>
      </div>
    </section>

    <section class="quality-panel" data-section="extensions-overview">
      <h2>🧩 Rozšíření přehledu (Běh · Chyby · Projekt · Agentická vrstva)</h2>
      <div class="quality-grid">
        <div class="q-box">
          <div class="q-title">🏃 Poslední běh testů</div>
          <div class="q-val {"ok" if run.get("failed", 0) + run.get("errors", 0) == 0 else "warn"}">{run.get("passed", 0)} / {run.get("total", 0)}</div>
          <div class="q-sub">prošlo: <strong>{run.get("passed", 0)}</strong> ({run.get("pass_rate_pct", 0.0)} %) · spadlo: <strong>{run.get("failed", 0) + run.get("errors", 0)}</strong> · flaky: <strong>{len(run.get("flaky_tests", []))}</strong></div>
          {run_fail_inline}
          {rec_run}
        </div>
        <div class="q-box">
          <div class="q-title">🐛 Chyby (DÚ 6 &amp; Produkce)</div>
          <div class="q-val {"ok" if defects.get("count", 0) == 0 else "err"}">{defects.get("count", 0)} vad · {len(escaped.get("bugs", []))} prod</div>
          <div class="q-sub">Critical: <strong>{sev_counts.get("Critical", 0)}</strong> · Major: <strong>{sev_counts.get("Major", 0)}</strong> · Minor: <strong>{sev_counts.get("Minor", 0)}</strong> · uniklé aktualizovány: <strong>{html.escape(str(escaped.get("last_updated", "—")))}</strong></div>
          {bugs_inline}
          {rec_bugs}
        </div>
        <div class="q-box">
          <div class="q-title">🗂️ Projekt &amp; Git stav</div>
          <div class="q-val">{html.escape(git["commit"])}</div>
          <div class="q-sub">větev <code>{html.escape(git["branch"])}</code> · dokumentů: <strong>{len(proj.get("docs", []))}</strong> · necommitnutých změn: <strong>{len(git.get("uncommitted_files", []))}</strong></div>
          {git_dirty_inline}
          {rec_project}
        </div>
        <div class="q-box">
          <div class="q-title">🤖 Agentická vrstva (Lekce 9)</div>
          <div class="q-val ok">{len(agentic.get("hooks", []))}H · {len(agentic.get("skills", []))}S · {len(agentic.get("subagents", []))}A</div>
          <div class="q-sub">hooků: <strong>{len(agentic.get("hooks", []))}</strong> ({sum(1 for h in agentic.get("hooks", []) if h["enabled"])} zap.) · skillů: <strong>{len(agentic.get("skills", []))}</strong> · subagentů: <strong>{len(agentic.get("subagents", []))}</strong></div>
          {agentic_warn_inline}
          {rec_agentic}
        </div>
      </div>
    </section>

    <section class="quality-panel" data-section="metrics-trend">
      <h2>📈 Trend v čase (historie metrik · <code>{html.escape(mh.get("source", "docs/metrics_history.json"))}</code>)</h2>
      <div class="cat-legend">{trend_summary_pills}</div>
      <div class="trend-grid">
        {trend_scope_svg}
        {trend_quality_svg}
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
      <select id="catFilter">
        <option value="">Všechny kategorie assertů</option>
        {category_options}
      </select>
      <button type="button" id="expandAllBtn">Rozbalit vše</button>
      <button type="button" id="collapseAllBtn">Sbalit vše</button>
      <button type="button" id="resetBtn">Reset filtrů</button>
    </div>

    <div class="tabs">
      <button type="button" class="tab-btn active" data-tab="by-file">📁 Podle souborů a testů ({s["tests_count"]})</button>
      <button type="button" class="tab-btn" data-tab="coverage">🎯 Pokrytí User Stories ({len(cov["stories"])})</button>
      <button type="button" class="tab-btn" data-tab="all-asserts">✅ Katalog všech assertů ({s["total_asserts"]})</button>
      <button type="button" class="tab-btn" data-tab="quality">🛡️ Audit kvality &amp; Lokátory ({s["locators_fragile"]} křehkých)</button>
      <button type="button" class="tab-btn" data-tab="run">🏃 Běh ({run.get("passed", 0)}/{run.get("total", 0)})</button>
      <button type="button" class="tab-btn" data-tab="bugs">🐛 Chyby ({defects.get("count", 0)} + {len(escaped.get("bugs", []))} prod)</button>
      <button type="button" class="tab-btn" data-tab="project">🗂️ Projekt</button>
      <button type="button" class="tab-btn" data-tab="agentic">🤖 Agentická vrstva</button>
      <button type="button" class="tab-btn" data-tab="trend">📈 Trend v čase ({len(mh_entries)})</button>
      <button type="button" class="tab-btn" data-tab="stats">📊 Souhrn podle US a Page Objectů</button>
    </div>

    <div id="filterStatus" class="status-line"></div>

    <div id="tab-by-file" class="tab-panel active">
      {"".join(file_blocks)}
    </div>

    <div id="tab-coverage" class="tab-panel">
      <h3>Matice pokrytí User Stories – stavy a konkrétní testy u každé US</h3>
      <table>
        <thead>
          <tr><th>ID / Priorita</th><th>User Story &amp; Modul</th><th>Stav</th><th class="num">Manuální TC</th><th class="num">AT (+ / −)</th><th class="num">Asserty</th><th>Konkrétní testy u této User Story</th></tr>
        </thead>
        <tbody>
          {"".join(story_matrix_rows)}
        </tbody>
      </table>
    </div>

    <div id="tab-all-asserts" class="tab-panel">
      <table>
        <thead>
          <tr><th>#</th><th>US</th><th>Soubor : Řádek</th><th>Test</th><th>Typ</th><th>Kategorie</th><th>Výraz kontroly</th></tr>
        </thead>
        <tbody id="flatTableBody">
          {"".join(flat_rows)}
        </tbody>
      </table>
    </div>

    <div id="tab-quality" class="tab-panel">
      <h3>1. Asserty, které nic neověřují (prázdné, <code>x == x</code>, <code>assert True</code>)</h3>
      {('<table><thead><tr><th>Soubor : Řádek</th><th>Test</th><th>Výraz</th><th>Důvod</th></tr></thead><tbody>' + noop_rows + '</tbody></table>') if noop_rows else '<div class="ok-banner">✅ Žádné nic neověřující asserty nebyly nalezeny.</div>'}

      <h3 style="margin-top:24px;">2. Testy bez ověření (0 assertů)</h3>
      {('<table><thead><tr><th>Soubor : Řádek</th><th>US</th><th>Test</th></tr></thead><tbody>' + empty_test_rows + '</tbody></table>') if empty_test_rows else '<div class="ok-banner">✅ Všechny automatizované testy obsahují alespoň jedno ověření.</div>'}

      <h3 style="margin-top:24px;">3. Natvrdo zadaná čekání (<code>time.sleep</code> / <code>wait_for_timeout</code>)</h3>
      {('<table><thead><tr><th>Soubor : Řádek</th><th>Vrstva</th><th>Funkce</th><th>Výraz</th></tr></thead><tbody>' + wait_rows + '</tbody></table>') if wait_rows else '<div class="ok-banner">✅ Žádná natvrdo zadaná čekání v <code>tests/</code> ani <code>pages/</code> nebyla nalezena.</div>'}

      <h3 style="margin-top:24px;">4. Lokátory přímo v testech mimo POM (<code>tests/test_*.py</code>)</h3>
      {('<table><thead><tr><th>Soubor : Řádek</th><th>Test</th><th>Metoda</th><th>Selektor</th></tr></thead><tbody>' + direct_loc_rows + '</tbody></table>') if direct_loc_rows else '<div class="ok-banner">✅ Žádné přímé lokátory mimo Page Object Model nebyly nalezeny.</div>'}

      <h3 style="margin-top:24px;">5. Přehled křehkých lokátorů ({s["locators_fragile"]} z {s["locators_total"]})</h3>
      {('<table><thead><tr><th>Soubor : Řádek</th><th>Vrstva</th><th>Metoda / Test</th><th>Typ</th><th>Selektor</th></tr></thead><tbody>' + fragile_loc_rows + '</tbody></table>') if fragile_loc_rows else '<div class="ok-banner">✅ Všechny lokátory v projektu jsou odolné (test-id / role / text).</div>'}
    </div>

    <div id="tab-run" class="tab-panel" data-section="run-extension">
      <h3>1. Výsledek posledního běhu testů (zdroj: <code>{html.escape(run.get("source", "reports/junit_temp_report.xml"))}</code>)</h3>
      <p class="muted">Čas běhu: <strong>{html.escape(run.get("timestamp", "Neznámý"))}</strong> · Délka: <strong>{run.get("duration_sec", 0.0)} s</strong> · Celkem: <strong>{run.get("total", 0)}</strong> · Prošlo: <strong>{run.get("passed", 0)}</strong> ({run.get("pass_rate_pct", 0.0)} %) · Spadlo: <strong>{run.get("failed", 0) + run.get("errors", 0)}</strong> · Přeskočeno: <strong>{run.get("skipped", 0)}</strong></p>
      {('<table><thead><tr><th>Soubor : Řádek</th><th>Test</th><th>Typ</th><th class="num">Čas</th><th>Příčina selhání</th></tr></thead><tbody>' + run_failed_rows + '</tbody></table>') if run_failed_rows else '<div class="ok-banner">✅ V posledním zaznamenaném běhu nepadl žádný test.</div>'}

      <h3 style="margin-top:24px;">2. Náhodně padající (flaky) testy (historie: {run.get("history_runs_count", 0)} zaznamenaných běhů v <code>reports/run_history.json</code> + <code>docs/flaky_report.json</code>)</h3>
      {flaky_check_banner}
      {('<table><thead><tr><th>Soubor : Řádek</th><th>Test</th><th class="num">Prošlo</th><th class="num">Spadlo</th><th>Vzor běhů</th><th>Zdroj</th></tr></thead><tbody>' + run_flaky_rows + '</tbody></table>') if run_flaky_rows else '<div class="ok-banner">✅ V zaznamenané historii běhů nebyly zjištěny žádné náhodně padající (flaky) testy.</div>'}
    </div>

    <div id="tab-bugs" class="tab-panel" data-section="bugs-extension">
      <h3>1. Chyby z reportu z DÚ 6 (<a href="./bug_report.html" style="color:var(--accent);"><code>{html.escape(defects.get("report_path", "docs/bug_report.html"))}</code></a> · aktualizováno: {html.escape(defects.get("report_updated_at", "—"))})</h3>
      <p class="muted">Celkem vad: <strong>{defects.get("count", 0)}</strong> · Blocker: <strong>{sev_counts.get("Blocker", 0)}</strong> · Critical: <strong>{sev_counts.get("Critical", 0)}</strong> · Major: <strong>{sev_counts.get("Major", 0)}</strong> · Minor: <strong>{sev_counts.get("Minor", 0)}</strong></p>
      {('<table><thead><tr><th>ID</th><th>Závažnost</th><th>US</th><th>Soubor : Řádek</th><th>Test</th><th>Popis chyby</th></tr></thead><tbody>' + defect_rows + '</tbody></table>') if defect_rows else '<div class="ok-banner">✅ Report vad neobsahuje žádné otevřené chyby.</div>'}

      <h3 style="margin-top:28px;">2. Chyby uniklé do produkce (ruční vstup: <code>{html.escape(escaped.get("source", "docs/escaped_bugs.json"))}</code>)</h3>
      <p class="muted">Datum poslední aktualizace: <strong>{html.escape(str(escaped.get("last_updated", "Nezadáno")))}</strong> · Správce: <strong>{html.escape(str(escaped.get("owner", "QA tým")))}</strong> · {html.escape(str(escaped.get("note", "")))}</p>
      {('<table><thead><tr><th>ID</th><th>Závažnost</th><th>Zjištěno</th><th>Popis incidentu</th><th>Příčina úniku</th><th>Doplněný regresní test</th></tr></thead><tbody>' + escaped_rows + '</tbody></table>') if escaped_rows else '<div class="ok-banner">✅ Žádné chyby uniklé do produkce nebyly nahlášeny (poslední revize: ' + html.escape(str(escaped.get("last_updated", "—"))) + ').</div>'}
    </div>

    <div id="tab-project" class="tab-panel" data-section="project-extension">
      <h3>1. Tech stack a architektura projektu</h3>
      <table>
        <thead><tr><th>Technologie / Vrstva</th><th>Verze / Cíl</th><th>Účel v projektu</th></tr></thead>
        <tbody>{tech_rows}</tbody>
      </table>

      <h3 style="margin-top:24px;">2. Git stav (poslední commit a necommitnuté změny)</h3>
      <p class="muted">Větev: <code>{html.escape(git["branch"])}</code> · Poslední commit: <code>{html.escape(git["commit"])}</code> ({html.escape(git.get("commit_date", ""))}) — <strong>{html.escape(git.get("commit_msg", ""))}</strong></p>
      {('<table><thead><tr><th>Stav</th><th>Necommitnutý soubor</th></tr></thead><tbody>' + uncommitted_rows + '</tbody></table>') if uncommitted_rows else '<div class="ok-banner">✅ Pracovní kopie Gitu je čistá (žádné necommitnuté změny).</div>'}

      <h3 style="margin-top:24px;">3. Testovací soubory ({len(proj.get("test_files", []))})</h3>
      <table>
        <thead><tr><th>Soubor</th><th class="num">Řádků</th><th class="num">Testů</th><th class="num">Assertů</th></tr></thead>
        <tbody>{proj_test_file_rows}</tbody>
      </table>

      <h3 style="margin-top:24px;">4. Dokumentace v repozitáři ({len(proj.get("docs", []))})</h3>
      <table>
        <thead><tr><th>Soubor</th><th>Kategorie</th><th>Poslední úprava</th><th class="num">Velikost</th></tr></thead>
        <tbody>{proj_doc_rows}</tbody>
      </table>
    </div>

    <div id="tab-agentic" class="tab-panel" data-section="agentic-extension">
      <h3>1. Lifecycle Hooky (<code>.agents/hooks.json</code>)</h3>
      {('<table><thead><tr><th>Název hooku</th><th>Stav</th><th>Událost</th><th>Soubor : Řádek</th><th>Co hlídá</th></tr></thead><tbody>' + hook_rows + '</tbody></table>') if hook_rows else '<div class="muted">Žádné hooky nenalezeny.</div>'}

      <h3 style="margin-top:24px;">2. Projektové Skilly (<code>.agents/skills/</code>)</h3>
      {('<table><thead><tr><th>Skill</th><th>Soubor : Řádek</th><th>Skripty</th><th>Účel / Kdy se aktivuje</th></tr></thead><tbody>' + skill_rows + '</tbody></table>') if skill_rows else '<div class="muted">Žádné skilly nenalezeny.</div>'}

      <h3 style="margin-top:24px;">3. Subagenti (<code>.agents/agents/</code>)</h3>
      {('<table><thead><tr><th>Subagent</th><th>Soubor : Řádek</th><th>Povolené nástroje</th><th>Scope a zodpovědnost</th></tr></thead><tbody>' + subagent_rows + '</tbody></table>') if subagent_rows else '<div class="muted">Žádní vlastní subagenti nenalezeni.</div>'}

      <h3 style="margin-top:24px;">4. Závazná pravidla projektu</h3>
      <p class="muted">Architektura 5 vrstev, zákaz přímých lokátorů v testech, STOP pravidlo pro <code>data-test</code>, zákaz fixních čekání a zákaz mockování jsou trvale vynucovány přes <code>{html.escape(agentic.get("rules_file", "AGENTS.md"))}:L1</code>.</p>
    </div>

    <div id="tab-trend" class="tab-panel" data-section="trend-history-table">
      <h3>Historie uložených snímků metrik (<code>{html.escape(mh.get("source", "docs/metrics_history.json"))}</code> · {len(mh_entries)} záznamů, od nejnovějšího)</h3>
      <p class="muted">Při každém běhu generátoru nebo synchronizačního hooku (<code>test-assert-overview-sync</code>) se automaticky uloží snímek metrik a překreslí se trendové grafy.</p>
      {('<table><thead><tr><th>Datum a čas</th><th>Spouštěč</th><th>Commit</th><th class="num">Testy (Δ)</th><th class="num">Asserty (Δ)</th><th class="num">Porušení</th><th class="num">Křehké lok.</th><th class="num">Úspěšnost</th><th class="num">Vady</th></tr></thead><tbody>' + trend_table_rows + '</tbody></table>') if trend_table_rows else '<div class="muted">Historie metrik je zatím prázdná.</div>'}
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
      const catFilter = document.getElementById("catFilter");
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
            cat: catFilter.value,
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
          if (st.cat) catFilter.value = st.cat;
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
        const c = catFilter.value;

        let visibleTests = 0;
        let visibleSections = 0;

        document.querySelectorAll(".file-section").forEach(section => {{
          let sectionVisible = 0;
          section.querySelectorAll(".test-card").forEach(card => {{
            const matchFile = !f || card.dataset.file === f;
            const matchUs = !u || card.dataset.us === u;
            const matchKind = !k || (card.dataset.kinds || "").split(",").includes(k);
            const matchCat = !c || (card.dataset.cats || "").split(",").includes(c);
            const matchQ = !q || (card.dataset.search || "").includes(q);
            const ok = matchFile && matchUs && matchKind && matchCat && matchQ;
            card.classList.toggle("hidden", !ok);
            if (ok) {{
              visibleTests++;
              sectionVisible++;
              card.querySelectorAll("tbody tr[data-kind]").forEach(row => {{
                const hideKind = Boolean(k && row.dataset.kind !== k);
                const hideCat = Boolean(c && row.dataset.cat !== c);
                row.classList.toggle("hidden", hideKind || hideCat);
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
          const matchCat = !c || row.dataset.cat === c;
          const matchQ = !q || (row.dataset.search || "").includes(q);
          const ok = matchFile && matchUs && matchKind && matchCat && matchQ;
          row.classList.toggle("hidden", !ok);
          if (ok) visibleFlat++;
        }});

        filterStatus.textContent = `Zobrazeno ${{visibleTests}} testů v ${{visibleSections}} souborech · ${{visibleFlat}} odpovídajících assertů.`;
        saveState();
      }}

      tabBtns.forEach(btn => btn.addEventListener("click", () => setActiveTab(btn.dataset.tab)));
      [searchInput, fileFilter, usFilter, kindFilter, catFilter].forEach(el => {{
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
        catFilter.value = "";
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
    run_log_path: str | None = None,
    trigger: str = "cli",
    write_run_log: bool = True,
) -> dict:
    """Vygeneruje HTML (a volitelně JSON) přehled testů a assertů a aktualizuje run.log."""
    inventory = collect_project_inventory(project_root)

    resolved_log = resolve_run_log_path(project_root, explicit_path=run_log_path)
    if write_run_log:
        append_run_log_entry(resolved_log, inventory, trigger=trigger)
    inventory["run_log"] = read_last_run_log_entry(project_root, explicit_path=resolved_log)
    inventory["metrics_history"] = update_metrics_history(
        project_root,
        inventory,
        trigger=trigger,
        record=True,
    )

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
        print(f"Aktualizace přehledu:   {inventory['generated_at']}")
        print(f"Poslední run.log:       {inventory['run_log']['last_entry']}")
        print(f"Testovací soubory:      {s['files_count']}")
        print(f"Automatizované testy:   {s['tests_count']} (User Stories: {s['us_count']})")
        print(
            f"Přímé asserty:          {s['direct_asserts']} "
            f"(Playwright expect: {s['playwright_expects']}, Python assert: {s['python_asserts']}, Event/Exc: {s['context_expects']})"
        )
        print(f"Page Object asserty:    {s['po_asserts']}")
        print(f"CELKEM ASSERTŮ:         {s['total_asserts']} (průměr {s['avg_asserts_per_test']} / test)")
        cats_line = ", ".join(f"{c['label']}: {c['count']}" for c in inventory["quality"]["category_breakdown"])
        print(f"Kategorie assertů:      {cats_line}")
        print(
            f"Kvalita testů (jádro):  nic neověřující={s['noop_asserts_count']}, "
            f"testy bez assertu={s['tests_without_asserts_count']}, "
            f"tvrdá čekání={s['hardcoded_waits_count']}, "
            f"přímé lokátory v testech={s['direct_locators_in_tests_count']}"
        )
        sub = inventory["quality"]["locator_stats"]["by_subtype"]
        print(
            f"Lokátory ({s['locators_total']}):         "
            f"odolné={s['locators_resilient']} ({s['locators_resilient_pct']} %: test-id={sub['test_id']}, role={sub['role']}, text={sub['text']}) | "
            f"křehké={s['locators_fragile']} ({s['locators_fragile_pct']} %: CSS={sub['css_fragile']}, XPath={sub['xpath']})"
        )
        print(
            f"Pokrytí US (jádro):     plně={s['us_full']}, částečně={s['us_partial']}, "
            f"chybí test={s['us_missing']}, mimo rozsah={s['us_out_of_scope']} | "
            f"pozitivní/negativní={s['positive_tests']}/{s['negative_tests']} ({s['positive_pct']}%/{s['negative_pct']}%) | "
            f"kritické scénáře: {s['critical_full']}/{s['critical_total']} plně"
        )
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
        "--run-log",
        default=None,
        help="Volitelná cesta k souboru run.log (výchozí: reports/run.log).",
    )
    parser.add_argument(
        "--no-write-run-log",
        action="store_true",
        help="Pouze přečte poslední záznam z run.log bez připsání nového řádku.",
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
        run_log_path=args.run_log,
        trigger="watch:init" if args.watch else "cli",
        write_run_log=not args.no_write_run_log,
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
                        run_log_path=args.run_log,
                        trigger="watch",
                        write_run_log=not args.no_write_run_log,
                    )
                    prev = curr
        except KeyboardInterrupt:
            print("\n🛑 Watch mód ukončen.")


if __name__ == "__main__":
    main()
