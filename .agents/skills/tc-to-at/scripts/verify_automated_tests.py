#!/usr/bin/env python3
"""
Skript: verify_automated_tests.py
Účel: Skript "Definice hotovo" (DoD) pro skill tc-to-at.

Kontroluje, zda vytvořené automatizované testy splňují všechny kvalitativní,
architektonické a stabilitní požadavky:
1. Každý manuální test case (TC-xx) má odpovídající automatizovaný test.
2. V testech nejsou žádná pevná čekání (time.sleep, wait_for_timeout).
3. V testovacích souborech nejsou žádné přímé selektory (page.locator, page.get_by_*).
4. V testech není žádná simulace odpovědí serveru (page.route) ani skrývání chyb (skip/xfail).
5. Stabilita a determinismus (výchozí 3× běh pytestu):
   - Všechny testy projdou 3/3 -> PASS (exit 0).
   - Stejné testy deterministicky selhávají 3/3 na aserci / chování aplikace bez
     technických chyb v kódu testu (rozpor aplikace se specifikací)
     -> PASS_WITH_BUGS (exit 0, neblokuje práci a předává test do skillu bug-report).
   - Statická chyba, technická/kódová chyba v testu nebo flakiness (nekonzistentní běhy)
     -> FAIL (exit 1, blokující).
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET


# Výjimky a vzory signalizující technickou chybu v kódu testu/Page Objectu/lokátoru
# (nikoli rozpor chování aplikace se specifikací).
TECHNICAL_ERROR_PATTERNS = [
    r"\bSyntaxError\b",
    r"\bIndentationError\b",
    r"\bTabError\b",
    r"\bImportError\b",
    r"\bModuleNotFoundError\b",
    r"\bNameError\b",
    r"\bUnboundLocalError\b",
    r"\bAttributeError\b",
    r"\bTypeError\b",
    r"\bKeyError\b",
    r"\bZeroDivisionError\b",
    r"\bFixtureLookupError\b",
    r"strict mode violation",
    r"Unexpected token .* while parsing selector",
    r"Unknown engine",
    r"Malformed selector",
]

# Výjimky typické pro rozpor aplikace se specifikací (použito při posouzení <error> ve fixtuře)
APP_BEHAVIOR_PATTERNS = [
    r"\bAssertionError\b",
    r"\bTimeoutError\b",
]


def configure_console_encoding() -> None:
    """Zajistí bezpečný UTF-8 výstup i ve Windows konzoli."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def read_file_safe(filepath: str) -> str:
    """Přečte textový soubor s fallbackem kódování."""
    for enc in ("utf-8", "utf-8-sig", "cp1250", "windows-1250", "latin1"):
        try:
            with open(filepath, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    return ""


def get_python_executable() -> str:
    """Najde vhodný interpret Pythonu (preferuje aktivní .venv)."""
    candidate_venv = os.path.join(os.getcwd(), ".venv", "Scripts", "python.exe")
    if os.path.exists(candidate_venv):
        return candidate_venv

    candidate_venv_unix = os.path.join(os.getcwd(), ".venv", "bin", "python")
    if os.path.exists(candidate_venv_unix):
        return candidate_venv_unix

    scratch_venv = r"c:\Users\Jan\.gemini\antigravity\scratch\kitner-tests\.venv\Scripts\python.exe"
    if os.path.exists(scratch_venv):
        return scratch_venv

    return sys.executable


def is_technical_failure(kind: str, message: str, body: str) -> tuple[bool, str]:
    """
    Rozhodne, zda je selhání testu technickou chybou implementace testu (True),
    nebo jde o selhání aserce / chování aplikace vůči specifikaci (False).
    """
    combined = f"{message}\n{body}"

    for pattern in TECHNICAL_ERROR_PATTERNS:
        match = re.search(pattern, combined, re.IGNORECASE)
        if match:
            return True, match.group(0)

    # U chyby ve fixtuře/setupu (<error>) vyžadujeme jasnou aserci nebo timeout aplikace;
    # ostatní setup/teardown chyby považujeme za technickou chybu testovací infrastruktury.
    if kind == "error":
        has_app_pattern = any(re.search(p, combined, re.IGNORECASE) for p in APP_BEHAVIOR_PATTERNS)
        if not has_app_pattern:
            return True, "pytest setup/teardown error"

    return False, ""


def parse_junit_results(junit_path: str) -> dict | None:
    """Načte výsledky běhu pytestu z JUnit XML souboru."""
    if not os.path.exists(junit_path):
        return None

    try:
        tree = ET.parse(junit_path)
        root = tree.getroot()
    except Exception:
        return None

    suites = root.findall(".//testsuite") if root.tag != "testsuite" else [root]

    passed: set[str] = set()
    skipped: set[str] = set()
    failed: dict[str, dict] = {}
    total = 0

    for suite in suites:
        for tc in suite.findall("testcase"):
            total += 1
            classname = tc.attrib.get("classname", "").strip()
            name = tc.attrib.get("name", "").strip()
            test_id = f"{classname}::{name}" if classname else name

            fail_el = tc.find("failure")
            err_el = tc.find("error")
            skip_el = tc.find("skipped")

            if fail_el is not None or err_el is not None:
                kind = "failure" if fail_el is not None else "error"
                el = fail_el if fail_el is not None else err_el
                message = (el.attrib.get("message") or "").strip()
                body = (el.text or "").strip()
                is_tech, tech_reason = is_technical_failure(kind, message, body)
                failed[test_id] = {
                    "name": name,
                    "kind": kind,
                    "message": message,
                    "body": body,
                    "is_technical": is_tech,
                    "tech_reason": tech_reason,
                }
            elif skip_el is not None:
                skipped.add(test_id)
            else:
                passed.add(test_id)

    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
    }


def summarize_failure_message(info: dict) -> str:
    """Vrátí stručný jednořádkový popis příčiny selhání testu."""
    msg = info.get("message", "").strip()
    if msg:
        first_line = msg.splitlines()[0].strip()
        return first_line[:180] + ("..." if len(first_line) > 180 else "")

    body = info.get("body", "").strip()
    for line in reversed(body.splitlines()):
        cleaned = line.strip()
        if cleaned.startswith("E   ") or "AssertionError" in cleaned or "TimeoutError" in cleaned:
            cleaned = cleaned.lstrip("E ").strip()
            return cleaned[:180] + ("..." if len(cleaned) > 180 else "")

    return "Selhání aserce / očekávaného chování aplikace"


def verify_automated_tests(
    tc_file: str,
    test_file: str,
    runs: int = 3,
    strict: bool = False,
) -> tuple[str, int]:
    """
    Provede kompletní kontrolu Definice hotovo (DoD).

    Vrací dvojici (status, exit_code):
      - ("PASS", 0): Všechny kontroly i všechny běhy prošly 100 %.
      - ("PASS_WITH_BUGS", 0 nebo 1 při --strict): Statika i determinismus OK,
        stejné testy stabilně selhávají na rozporu aplikace se specifikací -> předat do bug-report.
      - ("FAIL", 1): Statická chyba, technická chyba v testech nebo flakiness (blokující).
    """
    print("=" * 75)
    print("KONTROLA DEFINICE HOTOVO (DoD) PRO AUTOMATIZOVANÉ TESTY")
    print("=" * 75)
    print(f"Manuální test casy:     {tc_file}")
    print(f"Automatizovaný test:    {test_file}")
    print(f"Počet ověřovacích běhů: {runs}")
    if strict:
        print("Režim:                  STRICT (i vada aplikace vrací exit kód 1)")
    print("-" * 75)

    errors: list[str] = []

    if runs < 1:
        print(f"[CHYBA] Parametr --runs musí být alespoň 1 (zadáno: {runs}).")
        return "FAIL", 1

    # 1. Kontrola existence souborů
    if not os.path.exists(tc_file):
        print(f"[CHYBA] Soubor manuálních testů neexistuje: {tc_file}")
        return "FAIL", 1
    if not os.path.exists(test_file):
        print(f"[CHYBA] Soubor automatizovaných testů neexistuje: {test_file}")
        return "FAIL", 1

    tc_content = read_file_safe(tc_file)
    test_content = read_file_safe(test_file)

    # 2. Kontrola pokrytí manuálních TC (TC-xx)
    tc_matches = sorted(
        set(re.findall(r"\bTC[-_]?(\d+)\b", tc_content, re.IGNORECASE)),
        key=lambda x: int(x),
    )
    if not tc_matches:
        print("[VAROVÁNÍ] V manuálním souboru nebyla nalezena žádná ID typu TC-01.")
    else:
        print(f"1. KONTROLA POKRYTÍ MANUÁLNÍCH TESTŮ ({len(tc_matches)} nalezeno):")
        uncovered = []
        for tc_num in tc_matches:
            num_int = int(tc_num)
            tc_label = f"TC-{num_int:02d}"
            pattern = rf"\bTC[-_]?0*{num_int}\b"
            if re.search(pattern, test_content, re.IGNORECASE):
                print(f"   [OK] {tc_label} je pokryt v testovacím souboru.")
            else:
                uncovered.append(tc_label)
                print(f"   [CHYBA] {tc_label} NENÍ nalezen v testovacím souboru!")

        if uncovered:
            errors.append(
                f"Nenalezeny automatizované testy pro manuální scénáře: {', '.join(uncovered)}"
            )

    # 3. Statická analýza kódu a dodržení pravidel projektu
    print("\n2. STATICKÁ ANALÝZA KÓDU (Pravidla projektu z AGENTS.md):")

    # Pravidlo 1: Žádné time.sleep
    if re.search(r"\btime\.sleep\(", test_content):
        errors.append("V testovacím souboru bylo nalezeno zakázané pevné čekání 'time.sleep()'!")
        print("   ❌ time.sleep() NALEZENO")
    else:
        print("   [OK] Žádný výskyt time.sleep()")

    # Pravidlo 2: Žádné wait_for_timeout
    if re.search(r"\.wait_for_timeout\(", test_content):
        errors.append("V testovacím souboru bylo nalezeno zakázané pevné čekání 'wait_for_timeout()'!")
        print("   ❌ wait_for_timeout() NALEZENO")
    else:
        print("   [OK] Žádný výskyt wait_for_timeout()")

    # Pravidlo 3: Žádné přímé lokátory v testech
    direct_locators = re.findall(r"page\.(locator|get_by_\w+)\(", test_content)
    if direct_locators:
        errors.append(
            f"V testovacím souboru byly nalezeny přímé lokátory ({set(direct_locators)})! "
            "Všechny selektory musí být v Page Objectu."
        )
        print(f"   ❌ Přímé lokátory nalezeny: {set(direct_locators)}")
    else:
        print("   [OK] Žádné přímé lokátory v testovacím souboru (pouze Page Objecty)")

    # Pravidlo 4: Zákaz simulace odpovědí serveru
    if re.search(r"page\.route\(", test_content):
        errors.append(
            "V testovacím souboru bylo nalezeno zakázané mockování 'page.route()'! "
            "Testy musí volat reálné prostředí."
        )
        print("   ❌ page.route() NALEZENO")
    else:
        print("   [OK] Žádná simulace odpovědí serveru (reálné testování)")

    # Pravidlo 5: Zákaz skrývání padajících testů přes skip / xfail
    skip_xfail = re.findall(
        r"(?:pytest\.(?:skip|xfail)\(|(?:@|\b)pytest\.mark\.(?:skip|skipif|xfail)\b)",
        test_content,
    )
    if skip_xfail:
        errors.append(
            f"V testovacím souboru bylo nalezeno zakázané přeskakování/maskování testů ({set(skip_xfail)})! "
            "Padající test při rozporu se specifikací se předává do bug-reportu."
        )
        print(f"   ❌ Maskování testu přes skip/xfail nalezeno: {set(skip_xfail)}")
    else:
        print("   [OK] Žádné maskování testů přes skip/xfail")

    if errors:
        print("\n" + "=" * 75)
        print("VÝSLEDEK DEFINICE HOTOVO: ❌ FAIL (statická pravidla / pokrytí)")
        for e in errors:
            print(f"  ❌ {e}")
        print("=" * 75)
        return "FAIL", 1

    # 4. Stabilita a determinismus testů (ověření runs× běhů)
    print(f"\n3. STABILITA A DETERMINISMUS TESTŮ ({runs}× po sobě jdoucí běh):")
    python_exe = get_python_executable()
    run_results: list[dict] = []

    with tempfile.TemporaryDirectory(prefix="dod_verify_") as tmpdir:
        for run_idx in range(1, runs + 1):
            print(f"   Běh {run_idx}/{runs}: Spouštím pytest {test_file} ...", end=" ", flush=True)
            t0 = time.time()

            junit_path = os.path.join(tmpdir, f"junit_run_{run_idx}.xml")
            run_evidence_dir = os.path.join(tmpdir, f"evidence_run_{run_idx}")

            env = os.environ.copy()
            # Dočasný adresář a vypnutý tracing pro rychlé DoD běhy bez zásahu do docs/evidence
            env["EVIDENCE_DIR"] = run_evidence_dir
            env["PLAYWRIGHT_TRACING"] = "0"

            cmd = [
                python_exe,
                "-m",
                "pytest",
                test_file,
                "-q",
                "--tb=short",
                f"--junitxml={junit_path}",
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, cwd=os.getcwd(), env=env)
            duration = time.time() - t0

            # Exit kódy >= 2 znamenají chybu kolekce, syntaxe, importu nebo spuštění pytestu
            if res.returncode >= 2:
                print(f"❌ TECHNICAL ERROR (exit {res.returncode}, {duration:.2f} s)")
                print("\nVýstup pytestu:")
                print(res.stdout or res.stderr)
                errors.append(
                    f"Běh č. {run_idx} skončil technickou chybou pytestu (exit kód {res.returncode}) – "
                    "pravděpodobně chyba syntaxe, importu nebo kolekce testů."
                )
                break

            parsed = parse_junit_results(junit_path)
            if parsed is None or parsed["total"] == 0:
                print(f"❌ NO TESTS / PARSE ERROR ({duration:.2f} s)")
                print("\nVýstup pytestu:")
                print(res.stdout or res.stderr)
                errors.append(f"Běh č. {run_idx} nespustil žádné testy nebo nevytvořil platný JUnit XML.")
                break

            # Kontrola technických/kódových chyb uvnitř testů
            tech_failures = {
                tid: info for tid, info in parsed["failed"].items() if info["is_technical"]
            }
            if tech_failures:
                print(f"❌ CODE/TEST ERROR ({len(tech_failures)} technických chyb, {duration:.2f} s)")
                for tid, info in tech_failures.items():
                    print(f"      • {tid}: [{info['tech_reason']}] {summarize_failure_message(info)}")
                errors.append(
                    f"Běh č. {run_idx} obsahoval technickou chybu v kódu testu/Page Objectu "
                    f"({', '.join(sorted(tech_failures.keys()))}) – nutné opravit před předáním."
                )
                break

            # Kontrola přeskočených testů za běhu (skip / xfail)
            if parsed["skipped"]:
                skipped_list = sorted(parsed["skipped"])
                print(f"❌ SKIPPED ({len(skipped_list)} přeskočených testů, {duration:.2f} s)")
                for tid in skipped_list:
                    print(f"      • {tid}: test byl přeskočen (skip/xfail)")
                errors.append(
                    f"Běh č. {run_idx} obsahoval přeskočené testy ({', '.join(skipped_list)}) – "
                    "padající testy se nesmí přeskakovat ani maskovat přes skip/xfail."
                )
                break

            if res.returncode == 0 and not parsed["failed"]:
                print(f"✅ PASSED ({len(parsed['passed'])}/{parsed['total']} testů, {duration:.2f} s)")
            else:
                failed_count = len(parsed["failed"])
                print(
                    f"⚠️ ASSERTION/APP FAILURE "
                    f"(selhalo {failed_count}/{parsed['total']} testů, {duration:.2f} s)"
                )

            run_results.append(parsed)

    print("-" * 75)

    # Blokující technické chyby během běhů
    if errors:
        print("\nVÝSLEDEK DEFINICE HOTOVO: ❌ FAIL")
        for e in errors:
            print(f"  ❌ {e}")
        print("=" * 75)
        return "FAIL", 1

    # Vyhodnocení konzistence napříč všemi běhy
    failed_sets = [frozenset(r["failed"].keys()) for r in run_results]
    passed_sets = [frozenset(r["passed"]) for r in run_results]
    all_failed_ever = set().union(*failed_sets) if failed_sets else set()

    # Případ A: 100 % zelené ve všech bězích (a shodná množina testů)
    if not all_failed_ever and len(set(passed_sets)) == 1:
        print("\nVÝSLEDEK DEFINICE HOTOVO: ✅ PASS")
        print("Všechny požadavky kvality, pokrytí a stability byly 100 % splněny.")
        print("Připraveno k uložení do Gitu (Krok 5).")
        print("=" * 75)
        return "PASS", 0

    # Případ B: Flakiness – výsledky se mezi běhy liší -> BLOKUJÍCÍ FAIL
    if len(set(failed_sets)) > 1 or len(set(passed_sets)) > 1:
        flaky_tests = sorted(
            tid for tid in all_failed_ever if not all(tid in fs for fs in failed_sets)
        )
        print("\nVÝSLEDEK DEFINICE HOTOVO: ❌ FAIL (DETEKOVÁNA NESTABILITA / FLAKINESS)")
        print("Výsledky testů nejsou deterministické – liší se mezi jednotlivými běhy:")
        for tid in flaky_tests:
            fail_count = sum(1 for fs in failed_sets if tid in fs)
            print(f"  ❌ {tid}: selhal v {fail_count}/{runs} bězích (flaky)")
        if not flaky_tests:
            print("  ❌ Počet nebo množina spuštěných/prošlých testů se mezi běhy lišila.")
        print("\nNestabilní testy musí být opraveny v rámci tc-to-at (nejde o stabilní vadu aplikace).")
        print("=" * 75)
        return "FAIL", 1

    # Případ C: Deterministické selhání stejných testů ve všech bězích -> PASS_WITH_BUGS
    deterministic_failures = run_results[-1]["failed"]
    formatted_test_path = f'"{test_file}"' if " " in test_file else test_file
    print("\nVÝSLEDEK DEFINICE HOTOVO: ⚠️ PASS_WITH_BUGS (PŘEDAT DO SKILLU bug-report)")
    print(
        f"Statické kontroly, pokrytí TC i determinismus ({runs}/{runs} shodných běhů) jsou v pořádku."
    )
    print(
        "Následující testy deterministicky selhávají na rozporu chování aplikace se specifikací:"
    )
    for tid, info in sorted(deterministic_failures.items()):
        print(f"  ⚠️ {tid}")
        print(f"     Příčina: {summarize_failure_message(info)}")

    print("\nDALŠÍ POSTUP (PRÁCE NENÍ ZABLOKOVÁNA):")
    print("  1. Testy NEUPRAVUJ a neoslabuj aserce kvůli chybnému chování aplikace.")
    print("  2. Předej padající test(y) do skillu 'bug-report' spuštěním:")
    print(
        f"     python .agents/skills/bug-report/scripts/generate_bug_report.py --test-path {formatted_test_path}"
    )
    print("  3. Po vygenerování reportu vad (docs/bug_report.html) ulož test i report do Gitu.")
    print("=" * 75)

    exit_code = 1 if strict else 0
    return "PASS_WITH_BUGS", exit_code


def main() -> None:
    configure_console_encoding()
    parser = argparse.ArgumentParser(
        description=(
            "Ověření Definice hotovo (DoD) pro automatizované testy. "
            "Při deterministickém rozporu aplikace se specifikací neblokuje práci "
            "a předává padající testy do skillu bug-report."
        )
    )
    parser.add_argument(
        "--tc-file",
        required=True,
        help="Cesta k souboru s manuálními test casy (.md)",
    )
    parser.add_argument(
        "--test-file",
        required=True,
        help="Cesta k souboru s automatizovaným testem (.py)",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=3,
        help="Počet ověřovacích běhů testů (výchozí: 3)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Vrátí exit kód 1 i při stavu PASS_WITH_BUGS (výchozí: neblokující exit kód 0).",
    )

    args = parser.parse_args()
    _, exit_code = verify_automated_tests(
        args.tc_file,
        args.test_file,
        runs=args.runs,
        strict=args.strict,
    )
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
