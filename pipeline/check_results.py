"""Compare les resultats des tests generes a la liste des echecs attendus.

Les 49 echecs analyses le 2026-12-04 (ecarts connus de PetClinic et cas mal ecrits par Gemini)
sont listes dans testcases/expected_failures.txt. Ce script lit les rapports Surefire et :
  - reussit (code 0) si les echecs sont EXACTEMENT ceux de la liste ;
  - echoue (code 1) s'il y a un echec inattendu (regression, ou nouveau cas a analyser),
    ou si un echec attendu ne se produit plus (l'ecart a disparu : mettre la liste a jour).
Ainsi la CI reste verte malgre les ecarts connus, mais detecte toute nouveaute.

Usage :
  python pipeline/check_results.py
  python pipeline/check_results.py --reports target/surefire-reports
"""
import argparse
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPORTS = ROOT / "target" / "surefire-reports"
EXPECTED_FILE = ROOT / "testcases" / "expected_failures.txt"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_kiwi import case_id_of  # noqa: E402  (meme correspondance tc_xxx_nn_nn -> TC-XXX-NN-NN)


def load_expected(path):
    expected = set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        item = line.split("#", 1)[0].strip()
        if item:
            expected.add(item)
    return expected


def read_results(folder):
    """Resultats des cas TC-... ; les autres tests (ex. ApiSmokeTest) doivent tous reussir."""
    passed, failed, other_failed = set(), {}, []
    for f in sorted(Path(folder).glob("TEST-*.xml")):
        for tc in ET.parse(f).getroot().iter("testcase"):
            if tc.find("skipped") is not None:
                continue
            problem = tc.find("failure")
            if problem is None:
                problem = tc.find("error")
            case_id = case_id_of(tc)
            if case_id is None:
                if problem is not None:
                    other_failed.append(f"{tc.get('classname')}.{tc.get('name')}")
            elif problem is None:
                passed.add(case_id)
            else:
                failed[case_id] = (problem.get("message") or problem.get("type") or "").strip()
    return passed, failed, other_failed


def main():
    parser = argparse.ArgumentParser(description="Echecs obtenus vs echecs attendus")
    parser.add_argument("--reports", default=str(DEFAULT_REPORTS))
    parser.add_argument("--expected", default=str(EXPECTED_FILE))
    args = parser.parse_args()

    expected = load_expected(args.expected)
    passed, failed, other_failed = read_results(args.reports)
    total = len(passed) + len(failed)
    if total == 0:
        sys.exit(f"Aucun resultat de test TC-... dans {args.reports}.")

    unexpected = sorted(set(failed) - expected)          # nouveaux echecs
    now_passing = sorted(expected & passed)              # ecarts disparus
    not_run = sorted(expected - passed - set(failed))    # attendus mais absents (cas supprime ?)

    lines = [
        "## Resultats des tests generes",
        "",
        f"- Tests executes : **{total}**",
        f"- Reussis : **{len(passed)}** ({100 * len(passed) / total:.0f} %)",
        f"- Echecs : **{len(failed)}**, dont **{len(failed) - len(unexpected)} attendus** "
        f"(ecarts connus et cas Gemini errones, voir testcases/expected_failures.txt)",
        f"- Echecs inattendus : **{len(unexpected)}**",
        f"- Echecs attendus qui reussissent maintenant : **{len(now_passing)}**",
    ]
    if unexpected:
        lines += ["", "### Echecs inattendus (a analyser)"]
        lines += [f"- `{c}` : {failed[c].splitlines()[-1] if failed[c] else ''}" for c in unexpected]
    if now_passing:
        lines += ["", "### Ecarts disparus (retirer de expected_failures.txt)"]
        lines += [f"- `{c}`" for c in now_passing]
    if other_failed:
        lines += ["", "### Autres tests en echec (hors cas Gemini)"]
        lines += [f"- `{t}`" for t in other_failed]
    if not_run:
        lines += ["", f"Remarque : {len(not_run)} echecs attendus n'ont pas ete executes : "
                  + ", ".join(not_run)]
    report = "\n".join(lines)
    print(report)

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:  # resume affiche sur la page du run GitHub Actions
        with open(summary, "a", encoding="utf-8") as f:
            f.write(report + "\n")

    if unexpected or now_passing or other_failed:
        sys.exit(1)
    print("\nOK : les echecs sont exactement ceux attendus.")


if __name__ == "__main__":
    main()