"""Lab 7: read our own usage quantities from Cost Explorer.

Read-only. Two GetCostAndUsage requests at $0.01 each = $0.02 per run.
Writes docs/lab7-usage-output.txt.

    python scripts/lab7-pull-usage.py

UsageQuantity is the field that matters. UnblendedCost is requested alongside it
only to show what the invoice says next to what was consumed (credits and free
tier make it small or zero); no dollar figure in the cost model comes from it.
"""
import datetime
import pathlib

import boto3

START, END = "2026-09-01", "2026-12-01"          # End is exclusive
DAILY_START = START
OUT = pathlib.Path(__file__).resolve().parents[1] / "docs" / "lab7-usage-output.txt"
GROUP = [{"Type": "DIMENSION", "Key": "SERVICE"}, {"Type": "DIMENSION", "Key": "USAGE_TYPE"}]
# Usage types worth seeing day by day, to count runs and sittings
DAILY_KEEP = ("Host:ml", "TrSpt:", "Train:ml", "Processing:ml", "Tsform", "DPU-Hour",
              "NatGateway-Hours", "Build-Min", "FeatureStore", "TokenCount", "input-tokens")


def fetch(ce, start, granularity):
    results, token = [], None
    while True:
        kwargs = dict(TimePeriod={"Start": start, "End": END}, Granularity=granularity,
                      Metrics=["UsageQuantity", "UnblendedCost"], GroupBy=GROUP)
        if token:
            kwargs["NextPageToken"] = token
        resp = ce.get_cost_and_usage(**kwargs)
        results.extend(resp["ResultsByTime"])
        token = resp.get("NextPageToken")
        if not token:
            return results


def main():
    ce = boto3.client("ce", region_name="us-east-1")
    now = datetime.datetime.now(datetime.timezone.utc)
    lines = [
        "Lab 7 usage: AWS Cost Explorer, GetCostAndUsage, grouped by SERVICE and USAGE_TYPE",
        f"Pulled: {now:%Y-%m-%dT%H:%M:%SZ}   window {START} to {END} (end exclusive)",
        "Quantities are in each usage type's own unit (hours, DPU-hours, requests, GB-months).",
        "",
        "===== 1. Monthly usage quantity by service and usage type =====",
    ]
    for period in fetch(ce, START, "MONTHLY"):
        lines.append(f"-- {period['TimePeriod']['Start']} to {period['TimePeriod']['End']}")
        rows = sorted(period["Groups"], key=lambda g: g["Keys"])
        for g in rows:
            qty = float(g["Metrics"]["UsageQuantity"]["Amount"])
            cost = float(g["Metrics"]["UnblendedCost"]["Amount"])
            if qty == 0 and cost == 0:
                continue
            lines.append(f"{g['Keys'][0][:44]:44s} {g['Keys'][1][:52]:52s} "
                         f"qty {qty:16.6f}   billed ${cost:.4f}")
        lines.append("")
    lines.append("===== 2. Daily usage quantity, compute and pipeline usage types only =====")
    for period in fetch(ce, DAILY_START, "DAILY"):
        for g in sorted(period["Groups"], key=lambda g: g["Keys"]):
            qty = float(g["Metrics"]["UsageQuantity"]["Amount"])
            if qty == 0 or not any(k in g["Keys"][1] for k in DAILY_KEEP):
                continue
            lines.append(f"{period['TimePeriod']['Start']}  {g['Keys'][1][:52]:52s} qty {qty:14.6f}")
    lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
