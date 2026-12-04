"""Envoie les resultats des tests JUnit (rapports Surefire) dans Kiwi TCMS.

Lit target/surefire-reports/TEST-*.xml (ecrits par "mvnw test"), retrouve pour chaque test
le cas Kiwi correspondant (tc_spe_01_01 -> TC-SPE-01-01, cree par export_kiwi.py), puis :
  - cree un Test Run dans le plan des cas Gemini ;
  - marque chaque cas PASSED ou FAILED ;
  - ajoute en commentaire le message d'erreur, et l'ecart connu de l'exigence s'il y en a un.

Aucun cas n'est cree ici : lancer d'abord export_kiwi.py pour que les 188 cas existent.
Chaque lancement cree un NOUVEAU Test Run (une execution = un run), rien n'est ecrase.

Connexion : memes variables que export_kiwi.py (KIWI_URL, KIWI_USER, KIWI_PASSWORD).

Usage :
  python pipeline\\report_kiwi.py                      # rapports de target/surefire-reports
  python pipeline\\report_kiwi.py --build "PC Salma"   # nom du build affiche dans Kiwi
  python pipeline\\report_kiwi.py --dry-run            # lit les rapports sans rien envoyer
"""
import argparse
import getpass
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import urllib3

from export_kiwi import (PLAN_NAME, PRODUCT_NAME, REQUIREMENTS_FILE, ROOT, VERSION_NAME,
                         KiwiClient, get_or_create)

DEFAULT_REPORTS = ROOT / "target" / "surefire-reports"
# Nom de methode genere par generate_java_tests.py : tc_own_01_01 <-> cas TC-OWN-01-01
METHOD_RE = re.compile(r"\btc_([a-z]+)_(\d+)_(\d+)\b")
CASE_ID_RE = re.compile(r"\bTC-[A-Z]+-\d+-\d+\b")


def case_id_of(testcase):
    """Identifiant TC-... d'un <testcase> Surefire (par le nom de methode ou le nom affiche)."""
    text = f"{testcase.get('name', '')} {testcase.get('classname', '')}"
    m = METHOD_RE.search(text)
    if m:
        return f"TC-{m.group(1).upper()}-{m.group(2)}-{m.group(3)}"
    m = CASE_ID_RE.search(text)
    return m.group(0) if m else None


def read_reports(folder):
    """Retourne {TC-...: (resultat, message)} ; resultat = PASSED, FAILED ou ERROR."""
    results = {}
    files = sorted(Path(folder).glob("TEST-*.xml"))
    for f in files:
        root = ET.parse(f).getroot()
        for tc in root.iter("testcase"):
            case_id = case_id_of(tc)
            if case_id is None:
                continue  # test qui ne vient pas des cas Gemini (ex. ApiSmokeTest)
            failure = tc.find("failure")
            error = tc.find("error")
            if tc.find("skipped") is not None:
                results[case_id] = ("SKIPPED", "")
            elif failure is not None:
                results[case_id] = ("FAILED", (failure.get("message") or "").strip())
            elif error is not None:
                results[case_id] = ("ERROR", (error.get("message") or error.get("type") or "").strip())
            else:
                results[case_id] = ("PASSED", "")
    return files, results


def main():
    parser = argparse.ArgumentParser(description="Resultats Surefire -> Test Run Kiwi TCMS")
    parser.add_argument("--reports", default=str(DEFAULT_REPORTS), help="dossier des TEST-*.xml")
    parser.add_argument("--build", default="local", help="nom du build dans Kiwi (ex. 'PC Salma', 'CI')")
    parser.add_argument("--dry-run", action="store_true", help="lire les rapports sans rien envoyer")
    args = parser.parse_args()

    files, results = read_reports(args.reports)
    if not results:
        sys.exit(f"Aucun resultat de cas TC-... dans {args.reports} : lancer d'abord "
                 f"mvnw test \"-Dtest=REQ_*_Test\".")
    counts = {}
    for status, _ in results.values():
        counts[status] = counts.get(status, 0) + 1
    print(f"{len(files)} rapports lus, {len(results)} tests : "
          + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if args.dry_run:
        return

    requirements = {r["id"]: r for r in json.load(open(REQUIREMENTS_FILE, encoding="utf-8"))["requirements"]}

    url = os.environ.get("KIWI_URL", "https://localhost:8443")
    verify_ssl = not url.startswith("https://localhost")
    if not verify_ssl:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    username = os.environ.get("KIWI_USER", "admin")
    password = os.environ.get("KIWI_PASSWORD") or getpass.getpass(f"Mot de passe Kiwi pour {username} : ")
    if not password:
        sys.exit("Mot de passe vide : tape-le (il ne s'affiche pas), puis Entree.")

    kiwi = KiwiClient(url, verify_ssl)
    kiwi.login(username, password)
    print(f"Connecte a {url} en tant que {username}")

    # 1. Plan et cas existants (crees par export_kiwi.py).
    products = kiwi.call("Product.filter", {"name": PRODUCT_NAME})
    plans = kiwi.call("TestPlan.filter", {"name": PLAN_NAME})
    if not products or not plans:
        sys.exit("Plan introuvable dans Kiwi : lancer d'abord python pipeline\\export_kiwi.py")
    product, plan = products[0], plans[0]
    cases = {}
    for case in kiwi.call("TestCase.filter", {"plan": plan["id"]}):
        m = CASE_ID_RE.match(case["summary"])
        if m:
            cases[m.group(0)] = case
    missing = sorted(set(results) - set(cases))
    if missing:
        print(f"ATTENTION : {len(missing)} tests sans cas dans Kiwi (relancer export_kiwi.py) : "
              + ", ".join(missing[:10]) + (" ..." if len(missing) > 10 else ""))

    # 2. Build, statuts et Test Run.
    version = get_or_create(kiwi, "Version", {"product": product["id"], "value": VERSION_NAME})
    build = get_or_create(kiwi, "Build", {"name": args.build, "version": version["id"]})
    statuses = {s["name"]: s["id"] for s in kiwi.call("TestExecutionStatus.filter", {})}
    for needed in ("PASSED", "FAILED", "ERROR"):
        if needed not in statuses:
            sys.exit(f"Statut d'execution '{needed}' absent de Kiwi (statuts : {', '.join(statuses)}).")
    user = kiwi.call("User.filter", {"username": username})[0]
    now = datetime.now()
    run = kiwi.call("TestRun.create", {
        "summary": f"Execution Maven {now:%Y-%m-%d %H:%M} ({args.build}) - {len(results)} tests",
        "plan": plan["id"],
        "build": build["id"],
        "manager": user["id"],
        "start_date": now.strftime("%Y-%m-%d %H:%M:%S"),
        "notes": f"Resultats lus dans {len(files)} rapports Surefire par pipeline/report_kiwi.py.",
    })
    print(f"Test Run cree : TR-{run['id']}")

    # 3. Une execution par cas, avec son resultat.
    sent = 0
    for case_id in sorted(results):
        if case_id not in cases:
            continue
        status, message = results[case_id]
        added = kiwi.call("TestRun.add_case", run["id"], cases[case_id]["id"])
        execution = added[0] if isinstance(added, list) else added
        kiwi_status = "ERROR" if status == "ERROR" else ("PASSED" if status == "PASSED" else "FAILED")
        if status != "SKIPPED":
            kiwi.call("TestExecution.update", execution["id"], {"status": statuses[kiwi_status]})
        if status in ("FAILED", "ERROR"):
            req_id = "REQ-" + case_id[3:].rsplit("-", 1)[0]
            gap = requirements.get(req_id, {}).get("ecart_connu")
            comment = f"Echec : {message}" + (f"\nEcart connu ({req_id}) : {gap}" if gap else "")
            kiwi.call("TestExecution.add_comment", execution["id"], comment)
        sent += 1

    kiwi.call("TestRun.update", run["id"], {"stop_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
    print(f"TR-{run['id']} : {sent} executions envoyees ("
          + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ")")


if __name__ == "__main__":
    main()
