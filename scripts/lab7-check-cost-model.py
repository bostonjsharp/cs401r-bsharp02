"""Lab 7: check docs/lab7-cost-model.csv against Section 2 of the scorecard.

    python scripts/lab7-check-cost-model.py        # exit 0 = consistent

Checks:
  1. the CSV header is exactly the one the handout specifies
  2. every row's monthly_cost_usd equals usage_quantity x rate_usd (rows marked
     NOT ADOPTED must be 0.00)
  3. the monthly_cost_usd column sums to the Total stated in Section 2c, and each
     category subtotal in the 2c table equals the sum of that category's rows
  4. every dollar figure written in Section 2 is a row cost, a rate, a sum of rows
     the model reports, or a figure quoted from the case
"""
import csv
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSV = ROOT / "docs" / "lab7-cost-model.csv"
DOC = ROOT / "docs" / "lab7-value-scorecard.md"
HEADER = "line_item,category,usage_quantity,unit,rate_usd,monthly_cost_usd,source,assumption"
# Quoted from the case or the handout, not computed here
CASE = {"85,000", "80", "87", "112", "3.2B", "0.00"}

fails = []


def check(ok, msg):
    print(("  ok    " if ok else "  FAIL  ") + msg)
    if not ok:
        fails.append(msg)


def flatten(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from flatten(v)
    elif isinstance(x, list):
        for v in x:
            yield from flatten(v)
    elif isinstance(x, (int, float)):
        yield float(x)


def main():
    text = CSV.read_text(encoding="utf-8")
    check(text.splitlines()[0] == HEADER, "CSV header matches the handout exactly")
    rows = list(csv.DictReader(text.splitlines()))

    bad = []
    for r in rows:
        product = float(r["usage_quantity"]) * float(r["rate_usd"])
        cost = float(r["monthly_cost_usd"])
        if r["line_item"].startswith("NOT ADOPTED"):
            if cost != 0:
                bad.append(r["line_item"])
        elif abs(product - cost) > 0.006 + 1e-4 * product:   # usage is written to 4 decimals
            bad.append(f"{r['line_item']}: {product:.4f} vs {cost}")
    check(not bad, f"all {len(rows)} rows: monthly cost = usage x rate" + ("" if not bad else f" -> {bad}"))

    doc = DOC.read_text(encoding="utf-8")
    sec2 = doc.split("## 2. Unit Economics")[1].split("## 3. Executive Value Scorecard")[0]

    total_csv = round(sum(float(r["monthly_cost_usd"]) for r in rows), 2)
    m = re.search(r"\|\s*\*\*Total\*\*\s*\|\s*\*\*([\d,]+\.\d\d)\*\*", sec2)
    check(bool(m), "Section 2c states a Total")
    if m:
        stated = float(m.group(1).replace(",", ""))
        check(stated == total_csv, f"CSV column sums to the stated total ({total_csv:,.2f} vs {stated:,.2f})")

    cats = {}
    for r in rows:
        cats[r["category"]] = round(cats.get(r["category"], 0) + float(r["monthly_cost_usd"]), 2)
    for cat, value in cats.items():
        label = "Human labor" if cat == "Human labor" else cat
        line = next((l for l in sec2.splitlines() if l.startswith(f"| {label}")), "")
        cells = [c.strip() for c in line.split("|")]
        got = cells[2].replace(",", "") if len(cells) > 2 else ""
        check(got == f"{value:.2f}", f"2c row '{cat}' = {value:,.2f}")

    model = json.loads(subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "lab7-cost-model.py"), "--json"],
        capture_output=True, text=True, check=True).stdout)
    allowed = set(flatten(model))
    for r in rows:
        rate, usage = float(r["rate_usd"]), float(r["usage_quantity"])
        allowed |= {float(r["monthly_cost_usd"]), rate, rate * 1e6, usage * rate}
    # sums of rows that share a line-item stem (the two halves of a split line, or one system's rows)
    stems = {}
    for r in rows:
        for stem in (r["line_item"].rsplit(", ", 1)[0], r["category"] + r["line_item"].split(":")[0]):
            stems[stem] = stems.get(stem, 0) + float(r["monthly_cost_usd"])
    allowed |= {round(v, 2) for v in stems.values()}

    unknown = []
    for num, suffix in re.findall(r"\$([\d,]+(?:\.\d+)?)([BMK])?", sec2):
        num = num.rstrip(".")
        if num + suffix in CASE:
            continue
        decimals = len(num.split(".")[1]) if "." in num else 0
        value = float(num.replace(",", ""))
        if not any(abs(round(a, decimals) - value) < 10 ** -(decimals + 2) for a in allowed):
            unknown.append("$" + num + suffix)
    check(not unknown, "every dollar figure in Section 2 traces to the CSV or the case"
          + ("" if not unknown else f" -> not found: {sorted(set(unknown))}"))

    print("\nCONSISTENT" if not fails else f"\n{len(fails)} CHECK(S) FAILED")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
