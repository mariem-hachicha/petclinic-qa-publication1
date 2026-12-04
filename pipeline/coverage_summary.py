"""Resume de la couverture JaCoCo (target/site/jacoco/jacoco.csv), par package et au total.

Le fichier CSV est ecrit par "mvnw ... jacoco:report". Le resume est affiche, et ajoute
a la page du run GitHub Actions quand la variable GITHUB_STEP_SUMMARY existe.

Usage :
  python pipeline/coverage_summary.py
"""
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_FILE = ROOT / "target" / "site" / "jacoco" / "jacoco.csv"
PREFIX = "org.springframework.samples.petclinic"


def pct(covered, missed):
    total = covered + missed
    return f"{100 * covered / total:.0f} %" if total else "n/a"


def main():
    if not CSV_FILE.exists():
        sys.exit(f"{CSV_FILE} introuvable : lancer d'abord mvnw ... jacoco:report")
    packages = {}
    for row in csv.DictReader(open(CSV_FILE, encoding="utf-8")):
        p = packages.setdefault(row["PACKAGE"], [0, 0, 0, 0])  # lignes couv./manq., branches couv./manq.
        p[0] += int(row["LINE_COVERED"])
        p[1] += int(row["LINE_MISSED"])
        p[2] += int(row["BRANCH_COVERED"])
        p[3] += int(row["BRANCH_MISSED"])
    total = [sum(p[i] for p in packages.values()) for i in range(4)]

    lines = ["## Couverture JaCoCo (tests generes)", "",
             "| Package | Lignes | Branches |", "|---|---|---|"]
    for name, p in sorted(packages.items(), key=lambda kv: kv[1][0] / max(1, kv[1][0] + kv[1][1])):
        short = name.replace(PREFIX, "") or "(racine)"
        lines.append(f"| `{short.lstrip('.') or '(racine)'}` | {pct(p[0], p[1])} | {pct(p[2], p[3])} |")
    lines.append(f"| **Total** | **{pct(total[0], total[1])}** ({total[0]}/{total[0] + total[1]}) "
                 f"| **{pct(total[2], total[3])}** ({total[2]}/{total[2] + total[3]}) |")
    report = "\n".join(lines)
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(report + "\n")


if __name__ == "__main__":
    main()