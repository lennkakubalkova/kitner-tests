#!/usr/bin/env python3
"""
Skript: generate_coverage_report.py
Účel: Skript pro skill coverage-report.
Prochází projekt (testy, manuální test casy a definice User Stories)
a generuje přehledný, opakovatelný HTML report a souhrn pokrytí.
"""

import os
import re
import sys
import json
import argparse
from datetime import datetime

# Definice User Stories projektu Kitner z pohledu uživatele (bez technických detailů, API a unit testů).
# Základní přehled na http://testovani.kitner.cz/ (US-01) je označen jako "mimo rozsah".
PROJECT_USER_STORIES = [
    {
        "id": "US-01",
        "alias": ["US01", "F16"],
        "title": "Základní přehled / rozcestník (http://testovani.kitner.cz/)",
        "module": "Mimo rozsah",
        "description": "Základní přehled projektů na http://testovani.kitner.cz/ nepatří do pokrytí E2E testů aplikace kurzů.",
        "out_of_scope": True
    },
    {
        "id": "US-02",
        "alias": ["US01-REG", "US01_REG", "F08"],
        "title": "Registrace nového účtu",
        "module": "Účet a přístup",
        "description": "Jako návštěvník si vytvořím nový účet zadáním jména, e-mailu a hesla; neplatné nebo duplicitní údaje systém odmítne."
    },
    {
        "id": "US-03",
        "alias": ["US02-LOG", "F09"],
        "title": "Přihlášení podle role",
        "module": "Účet a přístup",
        "description": "Jako student nebo lektor se přihlásím svými údaji a vidím funkce odpovídající své roli; chybné údaje systém odmítne."
    },
    {
        "id": "US-04",
        "alias": ["US02-LGT", "F14"],
        "title": "Odhlášení z aplikace",
        "module": "Účet a přístup",
        "description": "Jako přihlášený uživatel se kdykoliv bezpečně odhlásím a skryjí se privátní funkce."
    },
    {
        "id": "US-05",
        "alias": ["F10"],
        "title": "Žádost o obnovu zapomenutého hesla",
        "module": "Účet a přístup",
        "description": "Jako uživatel zadám svůj e-mail a požádám o zaslání odkazu pro obnovu zapomenutého hesla."
    },
    {
        "id": "US-06",
        "alias": ["F11"],
        "title": "Nastavení nového hesla",
        "module": "Účet a přístup",
        "description": "Jako uživatel s odkazem pro obnovu hesla si nastavím nové heslo; neplatný odkaz či neshodná hesla systém odmítne."
    },
    {
        "id": "US-07",
        "alias": ["F12"],
        "title": "Ověření e-mailové adresy",
        "module": "Účet a přístup",
        "description": "Jako registrovaný uživatel potvrdím svou e-mailovou adresu přes ověřovací odkaz."
    },
    {
        "id": "US-08",
        "alias": ["F13"],
        "title": "Znovuzaslání ověřovacího e-mailu",
        "module": "Účet a přístup",
        "description": "Jako přihlášený uživatel s neověřeným e-mailem si nechám znovu zaslat ověřovací odkaz."
    },
    {
        "id": "US-09",
        "alias": ["F01"],
        "title": "Prohlížení katalogu kurzů",
        "module": "Katalog kurzů",
        "description": "Jako návštěvník nebo přihlášený uživatel si prohlížím seznam kurzů včetně popisu, kapacity a ceny."
    },
    {
        "id": "US-10",
        "alias": ["F02"],
        "title": "Detail kurzu a vypsané termíny",
        "module": "Katalog kurzů",
        "description": "Jako zájemce o kurz si zobrazím jeho podrobný popis, cenu a vypsané termíny s obsazeností."
    },
    {
        "id": "US-11",
        "alias": ["US03"],
        "title": "Vyhledávání a filtrování kurzů",
        "module": "Katalog kurzů",
        "description": "Jako zájemce vyhledávám kurzy podle názvu a filtruji nabídku podle volné kapacity."
    },
    {
        "id": "US-12",
        "alias": ["US04", "F03"],
        "title": "Přihlášení studenta na termín kurzu",
        "module": "Zápis a Moje kurzy",
        "description": "Jako student se zapíšu na volný termín kurzu vyplněním telefonu a IČO; plně obsazený termín zápis neumožní."
    },
    {
        "id": "US-13",
        "alias": ["F04"],
        "title": "Přehled mých přihlášených kurzů",
        "module": "Zápis a Moje kurzy",
        "description": "Jako přihlášený student vidím v sekci Moje kurzy přehled kurzů a termínů, na které jsem se přihlásil."
    },
    {
        "id": "US-14",
        "alias": ["F05"],
        "title": "Vytvoření nového kurzu lektorem",
        "module": "Správa kurzů (lektor)",
        "description": "Jako lektor vytvořím nový kurz s názvem, popisem, kapacitou, cenou a obrázkem; student tuto možnost nemá."
    },
    {
        "id": "US-15",
        "alias": ["US05", "F06"],
        "title": "Vypsání nového termínu kurzu lektorem",
        "module": "Správa kurzů (lektor)",
        "description": "Jako lektor vypíšu k existujícímu kurzu nový termín (datum, den, čas, místo); student nemá přístup."
    },
    {
        "id": "US-16",
        "alias": ["F07"],
        "title": "Přehled přihlášených účastníků pro lektora",
        "module": "Správa kurzů (lektor)",
        "description": "Jako lektor si u vypsaného termínu kurzu zobrazím seznam přihlášených studentů."
    },
    {
        "id": "US-17",
        "alias": ["F17"],
        "title": "Osobní uvítání na domovské stránce",
        "module": "Profil a navigace",
        "description": "Jako přihlášený uživatel vidím na domovské stránce osobní uvítání se svým jménem."
    },
    {
        "id": "US-18",
        "alias": ["F15"],
        "title": "Úprava uživatelského profilu",
        "module": "Profil a navigace",
        "description": "Jako přihlášený uživatel si v profilu prohlédnu a upravím své osobní a fakturační údaje."
    },
    {
        "id": "US-19",
        "alias": [],
        "title": "Navigace podle přihlášení a role",
        "module": "Profil a navigace",
        "description": "Jako uživatel vidím v horním menu jen odkazy odpovídající tomu, zda jsem host, student nebo lektor."
    }
]

def read_file_safe(filepath: str) -> str:
    for enc in ("utf-8", "utf-8-sig", "cp1250", "windows-1250", "latin1"):
        try:
            with open(filepath, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    return ""

def scan_manual_test_cases(docs_dir: str) -> dict:
    """Scans docs/testcases directory and counts manual TCs per User Story."""
    tc_counts = {}
    if not os.path.exists(docs_dir):
        return tc_counts

    for root, _, files in os.walk(docs_dir):
        for f in files:
            if f.endswith(".md"):
                fpath = os.path.join(root, f)
                content = read_file_safe(fpath)
                
                tc_items = re.findall(r"(?m)^#{2,4}\s+TC[-_]?\d+", content)
                count = len(tc_items)
                
                # Zjištění správné příslušnosti k User Story (US-01 až US-19)
                assigned_us = None
                fname = f.lower()
                c_lower = content.lower()
                
                if "registrace" in fname or "registrace zákaznického" in c_lower:
                    assigned_us = "US-02"
                elif "prihlaseni" in fname or "přihlašování" in c_lower:
                    assigned_us = "US-03"
                elif "filtrovani" in fname or "filtrování" in c_lower:
                    assigned_us = "US-11"
                elif "zapis" in fname or "zápis" in c_lower:
                    assigned_us = "US-12"
                elif "moje_kurzy" in fname or "moje kurzy" in c_lower:
                    assigned_us = "US-13"
                elif "termin" in fname or "tvorba termínu" in c_lower or "vypsání termínu" in c_lower:
                    assigned_us = "US-15"
                else:
                    canonical_us = re.search(r"\bUS-(\d{2})\b", content, re.IGNORECASE)
                    if canonical_us:
                        assigned_us = f"US-{int(canonical_us.group(1)):02d}"
                    else:
                        us_match = re.search(r"\bUS[-_]?(\d+)\b", f + " " + content, re.IGNORECASE)
                        if us_match:
                            assigned_us = f"US-{int(us_match.group(1)):02d}"

                if assigned_us:
                    tc_counts[assigned_us] = tc_counts.get(assigned_us, 0) + count

    return tc_counts

def scan_automated_tests(tests_dir: str) -> dict:
    """Scans tests directory and maps automated test functions to User Stories."""
    at_mapping = {}

    if not os.path.exists(tests_dir):
        return at_mapping

    for f in os.listdir(tests_dir):
        if f.startswith("test_") and f.endswith(".py"):
            fpath = os.path.join(tests_dir, f)
            content = read_file_safe(fpath)

            test_funcs = re.split(r"(?m)^(?:\s{4}|\s{0})def\s+(test_\w+)\s*\(", content)
            file_header = test_funcs[0]

            for i in range(1, len(test_funcs), 2):
                func_name = test_funcs[i]
                func_body = test_funcs[i+1] if i+1 < len(test_funcs) else ""
                docstring = func_body[:800]
                
                assigned_us = set()
                
                if f == "test_courses.py":
                    # V test_courses.py mapujeme na odpovídající User Stories kurzů (US-09 až US-16)
                    course_us = re.findall(r"\bUS-(09|10|11|12|14|15|16)\b", docstring, re.IGNORECASE)
                    if course_us:
                        for num in course_us:
                            assigned_us.add(f"US-{int(num):02d}")
                    else:
                        if "create_course" in func_name:
                            assigned_us.add("US-14")
                        else:
                            assigned_us.add("US-09")
                elif f == "test_course_filter.py":
                    assigned_us.add("US-11")
                elif f == "test_course_enrollment.py":
                    assigned_us.add("US-12")
                elif f == "test_course_iteration.py":
                    assigned_us.add("US-15")
                elif f == "test_registration.py":
                    assigned_us.add("US-02")
                elif f == "test_login.py":
                    assigned_us.add("US-03")
                elif f == "test_logout.py":
                    assigned_us.add("US-04")
                elif f == "test_forgot_password.py":
                    assigned_us.add("US-05")
                elif f == "test_portal.py":
                    assigned_us.add("US-01")
                elif f == "test_profile.py":
                    assigned_us.add("US-18")
                elif f == "test_my_courses.py":
                    assigned_us.add("US-13")
                elif f == "test_navigation.py":
                    assigned_us.add("US-19")
                else:
                    canonical_us = re.findall(r"\bUS-(\d{2})\b", docstring, re.IGNORECASE)
                    if canonical_us:
                        for num in canonical_us:
                            assigned_us.add(f"US-{int(num):02d}")
                    else:
                        us_in_test = re.findall(r"\bUS[-_]?(\d+)\b", docstring, re.IGNORECASE)
                        if us_in_test:
                            for num in us_in_test:
                                assigned_us.add(f"US-{int(num):02d}")
                        else:
                            header_us = re.findall(r"\bUS[-_]?(\d+)\b", file_header, re.IGNORECASE)
                            if header_us:
                                for num in header_us:
                                    assigned_us.add(f"US-{int(num):02d}")

                for u_id in assigned_us:
                    if u_id not in at_mapping:
                        at_mapping[u_id] = []
                    at_mapping[u_id].append({
                        "file": f,
                        "function": func_name
                    })

    return at_mapping

def generate_html_report(us_data: list, summary: dict, output_path: str):
    """Generates a modern, clean HTML coverage report."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    
    rows_html = []
    for item in us_data:
        if item["status"] == "MIMO ROZSAH":
            status_badge = '<span class="badge badge-muted">⚪ MIMO ROZSAH</span>'
        elif item["status"] == "POKRYTO":
            status_badge = '<span class="badge badge-success">🟢 POKRYTO</span>'
        elif item["status"] == "POUZE MANUÁLNÍ":
            status_badge = '<span class="badge badge-warning">🟡 POUZE MANUÁLNÍ TC</span>'
        else:
            status_badge = '<span class="badge badge-danger">🔴 NEPOKRYTO</span>'

        if item["automated_tests"]:
            test_items = "".join([f'<li><code>{t["file"]}::{t["function"]}</code></li>' for t in item["automated_tests"]])
            test_list_html = f'<details><summary>Zobrazit testy ({len(item["automated_tests"])})</summary><ul class="test-list">{test_items}</ul></details>'
        else:
            test_list_html = '<span class="text-muted">Žádný automatizovaný test</span>'

        row = f"""
        <tr>
            <td class="font-bold">{item["id"]}</td>
            <td>
                <div class="font-semibold">{item["title"]}</div>
                <div class="text-sm text-muted">{item["description"]}</div>
            </td>
            <td><span class="module-tag">{item["module"]}</span></td>
            <td class="text-center font-bold">{item["manual_tc_count"]}</td>
            <td class="text-center font-bold text-primary">{item["at_count"]}</td>
            <td>{status_badge}</td>
            <td>{test_list_html}</td>
        </tr>
        """
        rows_html.append(row)

    coverage_pct = summary["coverage_percent"]
    bar_color = "#10b981" if coverage_pct >= 90 else "#f59e0b" if coverage_pct >= 60 else "#ef4444"

    html = f"""<!DOCTYPE html>
<html lang="cs">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Přehled pokrytí User Stories automatizovanými testy</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background-color: #f8fafc;
            color: #1e293b;
            margin: 0;
            padding: 24px;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        .header {{
            background: linear-gradient(135deg, #1e3a8a 0%, #3b82f6 100%);
            color: white;
            padding: 28px;
            border-radius: 12px;
            margin-bottom: 24px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
        }}
        .header h1 {{ margin: 0 0 8px 0; font-size: 26px; }}
        .header p {{ margin: 0; opacity: 0.9; font-size: 14px; }}
        .kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        .kpi-card {{
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
            border: 1px solid #e2e8f0;
        }}
        .kpi-label {{ font-size: 13px; color: #64748b; font-weight: 600; text-transform: uppercase; margin-bottom: 6px; }}
        .kpi-value {{ font-size: 28px; font-weight: 700; color: #0f172a; }}
        .progress-bar-container {{
            background: #e2e8f0;
            border-radius: 9999px;
            height: 10px;
            margin-top: 10px;
            overflow: hidden;
        }}
        .progress-bar {{
            height: 100%;
            background: {bar_color};
            width: {coverage_pct}%;
            transition: width 0.3s ease;
        }}
        .table-card {{
            background: white;
            border-radius: 10px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
            border: 1px solid #e2e8f0;
            overflow: hidden;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            text-align: left;
            font-size: 14px;
        }}
        th {{
            background-color: #f1f5f9;
            padding: 14px 16px;
            font-weight: 600;
            color: #475569;
            border-bottom: 1px solid #cbd5e1;
        }}
        td {{
            padding: 14px 16px;
            border-bottom: 1px solid #f1f5f9;
            vertical-align: top;
        }}
        tr:hover {{ background-color: #f8fafc; }}
        .font-bold {{ font-weight: 700; }}
        .font-semibold {{ font-weight: 600; }}
        .text-sm {{ font-size: 12px; }}
        .text-muted {{ color: #64748b; }}
        .text-center {{ text-align: center; }}
        .text-primary {{ color: #2563eb; }}
        .badge {{
            display: inline-block;
            padding: 4px 10px;
            border-radius: 9999px;
            font-size: 12px;
            font-weight: 600;
            white-space: nowrap;
        }}
        .badge-success {{ background-color: #dcfce7; color: #15803d; }}
        .badge-warning {{ background-color: #fef3c7; color: #b45309; }}
        .badge-danger {{ background-color: #fee2e2; color: #b91c1c; }}
        .badge-muted {{ background-color: #e2e8f0; color: #475569; }}
        .module-tag {{
            display: inline-block;
            background: #f1f5f9;
            color: #475569;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 600;
        }}
        details summary {{
            cursor: pointer;
            color: #2563eb;
            font-weight: 600;
            outline: none;
        }}
        .test-list {{
            margin: 8px 0 0 0;
            padding-left: 20px;
            font-size: 12px;
            color: #334155;
        }}
        .test-list li {{ margin-bottom: 4px; }}
        code {{
            background: #f1f5f9;
            padding: 2px 6px;
            border-radius: 4px;
            font-family: Consolas, Monaco, monospace;
            font-size: 11px;
        }}
        .footer {{
            text-align: center;
            margin-top: 24px;
            font-size: 13px;
            color: #94a3b8;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Matice pokrytí User Stories automatizovanými testy</h1>
            <p>Projekt: <strong>Kitner Testování (Demo Login)</strong> | Vygenerováno: <strong>{datetime.now().strftime("%d.%m.%Y v %H:%M:%S")}</strong></p>
        </div>

        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-label">Celkové pokrytí US</div>
                <div class="kpi-value">{coverage_pct:.1f} %</div>
                <div class="progress-bar-container">
                    <div class="progress-bar"></div>
                </div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Pokryté User Stories</div>
                <div class="kpi-value">{summary["covered_us_count"]} / {summary["total_us_count"]}</div>
                <div class="text-sm text-muted" style="margin-top: 6px;">{summary["total_us_count"] - summary["covered_us_count"]} zbývá pokrýt</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Celkem automatizovaných testů</div>
                <div class="kpi-value text-primary">{summary["total_at_count"]}</div>
                <div class="text-sm text-muted" style="margin-top: 6px;">Spouštěno přes pytest</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Zpracované manuální TC</div>
                <div class="kpi-value">{summary["total_manual_tc_count"]}</div>
                <div class="text-sm text-muted" style="margin-top: 6px;">V adresáři docs/testcases/</div>
            </div>
        </div>

        <div class="table-card">
            <table>
                <thead>
                    <tr>
                        <th style="width: 80px;">ID</th>
                        <th>Název a popis User Story</th>
                        <th>Modul</th>
                        <th style="width: 100px; text-align: center;">Manuální TC</th>
                        <th style="width: 100px; text-align: center;">Automat. testy</th>
                        <th style="width: 150px;">Stav pokrytí</th>
                        <th>Seznam přiřazených testů</th>
                    </tr>
                </thead>
                <tbody>
                    {"".join(rows_html)}
                </tbody>
            </table>
        </div>

        <div class="footer">
            Automaticky vygenerováno skillem <strong>coverage-report</strong> | Testovací framework: pytest + Playwright
        </div>
    </div>
</body>
</html>
"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

def generate_markdown_report(us_data: list, summary: dict, output_path: str):
    """Generates a markdown summary coverage report."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    lines = [
        "# Matice pokrytí User Stories automatizovanými testy",
        f"\n**Celkové pokrytí US:** {summary['coverage_percent']:.1f} % ({summary['covered_us_count']} / {summary['total_us_count']})",
        f"**Celkem automatizovaných testů:** {summary['total_at_count']} | **Zpracované manuální TC:** {summary['total_manual_tc_count']}\n",
        "| ID | Název User Story | Modul | Manuální TC | Automat. testy | Stav pokrytí |",
        "| :--- | :--- | :--- | :---: | :---: | :--- |"
    ]
    for item in us_data:
        status_icon = "⚪ MIMO ROZSAH" if item["status"] == "MIMO ROZSAH" else "🟢 POKRYTO" if item["status"] == "POKRYTO" else "🟡 POUZE TC" if item["status"] == "POUZE MANUÁLNÍ" else "🔴 NEPOKRYTO"
        lines.append(f"| **{item['id']}** | {item['title']} | {item['module']} | {item['manual_tc_count']} | {item['at_count']} | {status_icon} |")
    
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

def generate_json_report(us_data: list, summary: dict, output_path: str):
    """Generates a structured JSON coverage report."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    data = {
        "summary": summary,
        "user_stories": us_data,
        "generated_at": datetime.now().isoformat()
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def main():
    parser = argparse.ArgumentParser(description="Generátor přehledu pokrytí User Stories automatizovanými testy.")
    parser.add_argument("--output", default="docs/coverage_report.html", help="Cesta k výstupnímu souboru (výchozí: docs/coverage_report.html)")
    parser.add_argument("--format", choices=["html", "json", "markdown"], default="html", help="Formát výstupu: html, json nebo markdown (výchozí: html)")
    args = parser.parse_args()

    project_root = os.getcwd()
    tests_dir = os.path.join(project_root, "tests")
    docs_dir = os.path.join(project_root, "docs", "testcases")

    print("=" * 80)
    print("ANALÝZA POKRYTÍ USER STORIES TESTY (SKILL: coverage-report)")
    print("=" * 80)

    # 1. Skenování manuálních TC a automatizovaných testů
    manual_tc_map = scan_manual_test_cases(docs_dir)
    automated_test_map = scan_automated_tests(tests_dir)

    # 2. Sestavení dat pro každou User Story
    table_data = []
    covered_us = 0
    in_scope_us = 0
    out_of_scope_us = 0
    total_manual_tc = sum(manual_tc_map.values())
    all_assigned_tests = set()

    for us in PROJECT_USER_STORIES:
        u_id = us["id"]
        is_oos = bool(us.get("out_of_scope", False))

        # Manuální TC pro tuto US
        m_count = manual_tc_map.get(u_id, 0)

        # Automatizované testy pro tuto US
        at_tests = automated_test_map.get(u_id, [])
        if not is_oos:
            for a in at_tests:
                all_assigned_tests.add(f"{a['file']}::{a['function']}")

        at_count = len(at_tests)

        if is_oos:
            status = "MIMO ROZSAH"
            out_of_scope_us += 1
        else:
            in_scope_us += 1
            if at_count > 0:
                status = "POKRYTO"
                covered_us += 1
            elif m_count > 0:
                status = "POUZE MANUÁLNÍ"
            else:
                status = "NEPOKRYTO"

        table_data.append({
            "id": u_id,
            "title": us["title"],
            "module": us["module"],
            "description": us["description"],
            "manual_tc_count": m_count,
            "at_count": at_count,
            "automated_tests": at_tests,
            "status": status
        })

    total_us = in_scope_us
    coverage_pct = (covered_us / total_us * 100) if total_us > 0 else 0
    total_at_count = len(all_assigned_tests)

    summary = {
        "total_us_count": total_us,
        "covered_us_count": covered_us,
        "out_of_scope_count": out_of_scope_us,
        "coverage_percent": coverage_pct,
        "total_at_count": total_at_count,
        "total_manual_tc_count": total_manual_tc
    }

    # 3. Výpis tabulky do konzole
    print(f"{'ID':<7} {'Stav':<15} {'Manuální TC':<12} {'AT Počet':<10} {'User Story Název'}")
    print("-" * 80)
    for item in table_data:
        status_icon = "⚪ MIMO ROZSAH" if item["status"] == "MIMO ROZSAH" else "🟢 POKRYTO" if item["status"] == "POKRYTO" else "🟡 POUZE TC" if item["status"] == "POUZE MANUÁLNÍ" else "🔴 NEPOKRYTO"
        print(f"{item['id']:<7} {status_icon:<15} {item['manual_tc_count']:<12} {item['at_count']:<10} {item['title']}")
    print("-" * 80)
    print(f"CELKEM (V ROZSAHU): {covered_us}/{total_us} User Stories pokryto ({coverage_pct:.1f} %) | Mimo rozsah: {out_of_scope_us}")
    print(f"POČET AUTOMATIZOVANÝCH TESTŮ: {total_at_count} | MANUÁLNÍCH TC: {total_manual_tc}")
    print("=" * 80)

    # 4. Uložení reportu podle zvoleného formátu
    output_abs = os.path.abspath(args.output)
    if args.format == "json":
        generate_json_report(table_data, summary, output_abs)
    elif args.format == "markdown":
        generate_markdown_report(table_data, summary, output_abs)
    else:
        generate_html_report(table_data, summary, output_abs)

    print(f"\n✅ Report ({args.format.upper()}) byl úspěšně vygenerován do: {output_abs}")

if __name__ == "__main__":
    main()
