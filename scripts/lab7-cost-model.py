"""Lab 7, Task 2: build docs/lab7-cost-model.csv from measured usage x published rate.

No AWS calls. Every input below names where it came from:
  [rate]  docs/lab7-rate-card-output.txt (Price List API, pulled 2026-12-01 UTC)
  [ours]  measured in our account or repo (file named)
  [case]  northstar-scenario-overview.md
  [assume] a stated assumption, not a measurement

    python scripts/lab7-cost-model.py            # writes the CSV, prints the summary
    python scripts/lab7-cost-model.py --json     # same, summary as JSON (used by the checker)

Rows whose line_item starts with "NOT ADOPTED" carry a real usage and rate but a
monthly cost of 0.00: they are alternatives priced for comparison (Task 2d and the
MLflow note), not part of the platform, so the column still sums to the stated total.
"""
import csv
import json
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parents[1] / "docs" / "lab7-cost-model.csv"
HEADER = ["line_item", "category", "usage_quantity", "unit", "rate_usd",
          "monthly_cost_usd", "source", "assumption"]

TRAIN, INFER, DATA, BEDROCK, LABOR, TOOLS = (
    "Compute (training)", "Compute (inference)", "Data pipeline, storage and transfer",
    "Third-party APIs and services (Bedrock)", "Human labor", "Platform and tooling")
CATEGORIES = [TRAIN, INFER, DATA, BEDROCK, LABOR, TOOLS]

# ---------------------------------------------------------------- time
DAYS = 365 / 12                    # 30.4167 days per month
HOURS = 8760 / 12                  # 730 hours per month
WEEKS = 52 / 12                    # 4.3333 weeks per month

# ---------------------------------------------------------------- [case]
CUSTOMERS = 2_100_000
REVENUE = 3.2e9
ONLINE_SHARE, AOV_STORE, AOV_ONLINE = 0.28, 87.0, 112.0
BUDGET = 85_000.0
CONTACTS_PER_DAY, ROUTINE_SHARE = 14_000, 0.62
TOP_DECILE = 0.10

# ---------------------------------------------------------------- [rate]
R = dict(
    host_m5=0.115, tsform_m5=0.115, train_m5=0.115, proc_t3m=0.05,
    fs_read=0.25e-6, fs_write=1.25e-6, fs_store=0.45,
    glue_etl=0.44, glue_crawler=0.44, s3_store=0.023,
    nat_hour=0.045, nat_gb=0.045,
    cw_alarm=0.10, cw_composite=0.50, cw_metric=0.30,   # first-10,000-metrics tier
    codebuild_min=0.005, codepipeline_min=0.002, kms_key=1.0,
    lambda_gbs=0.0000166667, lambda_req=0.0000002,
    haiku_in=1.10e-6, haiku_out=5.50e-6,                # per token ($1.10 / $5.50 per 1M)
    titan_1k=0.00002, mlflow_small=0.60,
)

# ---------------------------------------------------------------- [ours]
LAB_RAW_ROWS = 163_255             # northstar-raw-sample.csv; docs/lab2-data-contract.md:68
LAB_CUSTOMERS = 9_999
LAB_WINDOW_DAYS = 456              # purchase_date 2025-04-01 .. 2026-06-30 inclusive
LAB_RAW_BYTES = 13_582_469
# Glue ETL DPU-hours for one pass (transform + feature job), five passes,
# docs/lab7-usage-output.txt section 2. Nov 22 is the first pass only: 2 DPU x (101+216) s.
ETL_PASS_DPUH = [0.167778, 0.157778, 0.164444, 0.172222, 2 * (101 + 216) / 3600]
CRAWLER_PASS_DPUH = [0.141056, 0.109167, 0.050556, 0.102444, 0.108556]
TRAIN_SPOT_HOURS, TRAIN_RUNS_OK, TRAIN_RUNS_ALL = 0.075, 4, 5      # Oct 0.046389 + Nov 0.028611
BUILD_MINUTES, BUILDS_OK, BUILDS_ALL = 30, 4, 6
PIPELINE_ACTION_MINUTES = 38       # CodePipeline, Oct 24 + Nov 14, over the same 6 runs
DRIFT_JOB_HOURS = 0.034167         # one Evidently run, ml.t3.medium, 718 records
MODEL_LATENCY_P50_S = 0.003181     # champion, docs/lab6-runbook.md:408
NAT_GB_PER_PASS = (0.027646 + 0.055926 + 0.085286) / 6             # NatGateway-Bytes over 6 passes
# docs/lab3-evidence/rag_eval.csv: 16 metered offer calls, means of input_tokens,
# output_tokens and latency_ms (2,154 ms; 11 of the 16 took longer than 2 s)
OFFER_IN_TOKENS, OFFER_OUT_TOKENS, OFFER_SECONDS = 4103.5, 124.2, 2.1543
ENDPOINT_INSTANCES = 2
ALARMS, COMPOSITE_ALARMS, CUSTOM_METRICS = 9, 1, 9                 # monitoring/alerts/main.tf + rollback alarm

# ---------------------------------------------------------------- [assume]
PIPELINE_CONSUMERS = 2             # churn model and offer generation read the feature table
RETRAINS_PER_MONTH = WEEKS         # docs/lab4-xops-assessment.md: weekly scheduled retrain
OFFERS_PER_MONTH = CUSTOMERS * TOP_DECILE * WEEKS                  # top decile, weekly campaign
LAMBDA_GB = 0.5
AGENT_CALLS_PER_CONTACT = 4
TITAN_TOKENS_PER_OFFER = 200       # 2 query embeddings per offer, 100 tokens each
FS_RECORD_KB = 1.0
S3_COPIES, RETENTION_MONTHS = 3, 24
FTE, HOURS_PER_FTE, LABOR_RATE = 3, 160, 80.0
BATCH_OVERHEAD_HOURS = 0.1         # per daily Batch Transform job: provisioning + model load

# ---------------------------------------------------------------- derived volumes
PREDICTIONS = CUSTOMERS * DAYS                                      # 63,875,000 per month
TXN_PER_YEAR = REVENUE * (1 - ONLINE_SHARE) / AOV_STORE + REVENUE * ONLINE_SHARE / AOV_ONLINE
TXN_IN_WINDOW = TXN_PER_YEAR * LAB_WINDOW_DAYS / 365
SCALE = TXN_IN_WINDOW / LAB_RAW_ROWS                                # pipeline scale factor
SCALE_CUSTOMERS = CUSTOMERS / LAB_CUSTOMERS
mean = lambda xs: sum(xs) / len(xs)
ETL_DPUH = mean(ETL_PASS_DPUH) * SCALE * DAYS
CRAWLER_DPUH = mean(CRAWLER_PASS_DPUH) * DAYS                       # not scaled, see assumption
TRAIN_HOURS = TRAIN_SPOT_HOURS / TRAIN_RUNS_OK * SCALE_CUSTOMERS * RETRAINS_PER_MONTH
AGENT_CONTACTS = CONTACTS_PER_DAY * ROUTINE_SHARE * DAYS
AGENT_CALLS = AGENT_CONTACTS * AGENT_CALLS_PER_CONTACT
S3_GB = TXN_PER_YEAR * RETENTION_MONTHS / 12 * (LAB_RAW_BYTES / LAB_RAW_ROWS) / 1e9 * S3_COPIES
BATCH_HOURS = (CUSTOMERS * MODEL_LATENCY_P50_S / 3600 + BATCH_OVERHEAD_HOURS) * DAYS

ROWS = []


def row(item, cat, usage, unit, rate, source, assumption, adopted=True):
    cost = round(usage * rate, 2) if adopted else 0.0
    ROWS.append(dict(line_item=item, category=cat, usage_quantity=usage, unit=unit,
                     rate_usd=rate, monthly_cost_usd=cost, source=source, assumption=assumption,
                     _full=usage * rate))


def split(item, usage, unit, rate, source, assumption):
    """A shared pipeline line, one row per consumer so the churn share is itself a row."""
    for who in ("churn share", "offer-generation share"):
        row(f"{item}, {who}", DATA, usage / PIPELINE_CONSUMERS, unit, rate, source,
            f"{assumption} Split evenly across the {PIPELINE_CONSUMERS} systems that read the feature table.")


CE = "Cost Explorer UsageQuantity, docs/lab7-usage-output.txt"
PL = "Price List API 2026-12-01, docs/lab7-rate-card-output.txt"

# --- Compute (training)
row("churn: weekly retrain, SageMaker training ml.m5.large", TRAIN, TRAIN_HOURS, "instance-hours",
    R["train_m5"], f"{CE} (USE1-TrSpt:ml.m5.large 0.0750 h over 5 runs, 4 succeeded); {PL}",
    f"0.0750 h / 4 successful runs = 0.01875 h per good model (the failed run is paid for), "
    f"x {SCALE_CUSTOMERS:.1f} (2.1M / 9,999 customers, linear) x {WEEKS:.4f} retrains per month. "
    "Priced at the on-demand rate although CI used spot, so this is a ceiling.")
row("offers: no model training (foundation model, no fine-tuning)", TRAIN, 0, "instance-hours",
    R["train_m5"], "rag/ in this repo", "Zero by design: prompt and retrieval changes only.")
row("agent: no model training (foundation model, no fine-tuning)", TRAIN, 0, "instance-hours",
    R["train_m5"], "not built (Track C)", "Zero by design, same reason as offers.")

# --- Compute (inference)
row("churn: real-time endpoint, 2 x ml.m5.large, 24x7", INFER, ENDPOINT_INSTANCES * HOURS,
    "instance-hours", R["host_m5"],
    f"deployment/configs/endpoint-config-canary.json (2 variants, 1 instance each); {PL}",
    "As architected in Labs 5-6. 2.1M requests per day spread evenly is 24.3 per second, or 729 per "
    "instance-minute on 2 instances, under our scaling target of 1,000 (scaling-policy.json), so no scale-out.")
row("offers: orchestration on Lambda", INFER, OFFERS_PER_MONTH * OFFER_SECONDS * LAMBDA_GB,
    "GB-seconds", R["lambda_gbs"], f"not deployed (ran on a laptop in Lab 3); {PL}",
    f"{OFFERS_PER_MONTH:,.0f} offers x 2.154 s (our measured mean call time) x {LAMBDA_GB} GB memory (assumed).")
row("offers: Lambda requests", INFER, OFFERS_PER_MONTH, "requests", R["lambda_req"],
    f"not deployed; {PL}", "One invocation per offer.")
row("agent: orchestration on Lambda", INFER, AGENT_CALLS * OFFER_SECONDS * LAMBDA_GB,
    "GB-seconds", R["lambda_gbs"], f"not built (Track C); {PL}",
    f"{AGENT_CONTACTS:,.0f} routine contacts (14,000/day x 62%) x {AGENT_CALLS_PER_CONTACT} model calls "
    f"x 2.154 s x {LAMBDA_GB} GB. Calls per contact is an assumption; nothing was measured for the agent.")
row("agent: Lambda requests", INFER, AGENT_CONTACTS, "requests", R["lambda_req"],
    f"not built (Track C); {PL}", "One invocation per routine contact.")
row("NOT ADOPTED (2d): churn daily Batch Transform, 1 x ml.m5.large", INFER, BATCH_HOURS,
    "instance-hours", R["tsform_m5"], f"docs/lab6-runbook.md:408 (p50 3,181 microseconds); {PL}",
    f"Would cost ${BATCH_HOURS * R['tsform_m5']:.2f} per month: (2.1M x 3.181 ms = 1.856 h, one record at a "
    f"time, plus {BATCH_OVERHEAD_HOURS} h start-up) x {DAYS:.4f} days. Replaces the endpoint row and the "
    "Feature Store read row.", adopted=False)

# --- Data pipeline, storage and transfer
split("pipeline: Glue ETL (transform + feature job), daily pass", ETL_DPUH, "DPU-hours", R["glue_etl"],
      f"{CE} (5 single passes, 0.1578 to 0.1761 DPU-h, mean {mean(ETL_PASS_DPUH):.4f}); {PL}",
      f"Mean pass x scale factor {SCALE:.1f} x {DAYS:.4f} passes. Scale factor = NorthStar transactions in a "
      f"456-day window ({TXN_IN_WINDOW:,.0f}) / our {LAB_RAW_ROWS:,} raw rows. Cost assumed linear in rows, which likely overstates it.")
split("pipeline: Glue crawler, daily pass", CRAWLER_DPUH, "DPU-hours", R["glue_crawler"],
      f"{CE} (5 passes, 0.0506 to 0.1411 DPU-h, mean {mean(CRAWLER_PASS_DPUH):.4f}); {PL}",
      "Not scaled: a crawler reads schema and object listings, not rows.")
split("pipeline: Feature Store writes, daily refresh", PREDICTIONS, "write request units", R["fs_write"],
      f"{CE} (9,999 write units per pass = 1 per customer); {PL}",
      "One write per customer per day, 2.1M customers.")
row("churn: Feature Store online reads", DATA, PREDICTIONS, "read request units", R["fs_read"],
    f"{PL}", "One read per prediction, 2.1M per day. Only 4 reads were ever made in the labs, so the "
    "volume is the case's, not ours.")
row("shared: Feature Store online storage", DATA, CUSTOMERS * FS_RECORD_KB / 1e6, "GB-months",
    R["fs_store"], f"monitoring/baseline/baseline.csv (62 bytes per 11-feature row); {PL}",
    f"{FS_RECORD_KB:.0f} KB per customer record including keys and metadata (assumed ceiling).")
row("shared: S3 standard storage", DATA, S3_GB, "GB-months", R["s3_store"],
    f"northstar-raw-sample.csv (83.2 bytes per row); {PL}",
    f"{TXN_PER_YEAR:,.0f} transactions per year x {RETENTION_MONTHS} months retention (case) x 83.2 bytes "
    f"x {S3_COPIES} copies (raw, processed, features and capture).")
row("shared: NAT gateway hours", DATA, HOURS, "hours", R["nat_hour"],
    f"infrastructure/modules/vpc; {PL}", "One NAT gateway up all month (the labs kept it up 13 h in total).")
row("shared: NAT gateway data processed", DATA, NAT_GB_PER_PASS * SCALE * DAYS, "GB", R["nat_gb"],
    f"{CE} (NatGateway-Bytes 0.1689 GB over 6 passes); {PL}",
    f"0.0281 GB per pass x scale factor {SCALE:.1f} x {DAYS:.4f} passes.")

# --- Bedrock
row("offers: Claude Haiku 4.5 input tokens", BEDROCK, OFFERS_PER_MONTH * OFFER_IN_TOKENS, "tokens",
    R["haiku_in"], f"docs/lab3-evidence/rag_eval.csv (mean 4,103.5 input tokens over 16 metered offers); {PL}",
    f"{OFFERS_PER_MONTH:,.0f} offers per month = top 10% of 2.1M (210,000) x {WEEKS:.4f} weekly campaigns.")
row("offers: Claude Haiku 4.5 output tokens", BEDROCK, OFFERS_PER_MONTH * OFFER_OUT_TOKENS, "tokens",
    R["haiku_out"], f"docs/lab3-evidence/rag_eval.csv (mean 124.2 output tokens over 16 metered offers); {PL}",
    "Same offer volume.")
row("offers: Titan Text Embeddings V2", BEDROCK, OFFERS_PER_MONTH * TITAN_TOKENS_PER_OFFER / 1000,
    "thousand tokens", R["titan_1k"], f"docs/lab3-evaluation-report.md 2.6 (2 query embeddings per offer); {PL}",
    "100 tokens per query is assumed; our meter recorded calls, not tokens per call.")
row("agent: Claude Haiku 4.5 input tokens", BEDROCK, AGENT_CALLS * OFFER_IN_TOKENS, "tokens",
    R["haiku_in"], f"not built (Track C); {PL}",
    f"{AGENT_CALLS:,.0f} calls at the offer system's measured 4,103.5 input tokens. Least certain line in the model.")
row("agent: Claude Haiku 4.5 output tokens", BEDROCK, AGENT_CALLS * OFFER_OUT_TOKENS, "tokens",
    R["haiku_out"], f"not built (Track C); {PL}", "Same calls at 124.2 output tokens.")

# --- Human labor
row("labor: data engineer, ML engineer, model monitor", LABOR, FTE * HOURS_PER_FTE, "hours", LABOR_RATE,
    "infrastructure/modules/iam/main.tf (the three human roles); $80/h from the lab handout",
    f"One full-time person per role we created, {HOURS_PER_FTE} h per month each. Includes the model "
    "development that the laptop training run keeps off the AWS bill.")

# --- Platform and tooling
row("monitoring: CloudWatch metric alarms", TOOLS, ALARMS, "alarm-months", R["cw_alarm"],
    f"monitoring/alerts/main.tf (8) + deployment/configs/rollback-alarm.json (1); {PL}", "As built in Lab 6.")
row("monitoring: CloudWatch composite alarm", TOOLS, COMPOSITE_ALARMS, "alarm-months", R["cw_composite"],
    f"monitoring/alerts/main.tf; {PL}", "As built in Lab 6.")
row("monitoring: CloudWatch custom metrics", TOOLS, CUSTOM_METRICS, "metric-months", R["cw_metric"],
    f"monitoring/publish_metrics.py (9 metric and dimension combinations); {PL}",
    "First-10,000-metrics tier ($0.30), not the $0.02 tier the same query also returns.")
row("monitoring: daily Evidently drift job, ml.t3.medium", TOOLS, DRIFT_JOB_HOURS * DAYS, "instance-hours",
    R["proc_t3m"], f"{CE} (0.034167 h for one run on 718 records); {PL}",
    "One run per day on a sample the size we ran; it compares distributions, so it does not need all 2.1M rows.")
row("ci: CodeBuild general1.small", TOOLS, BUILD_MINUTES / BUILDS_OK * RETRAINS_PER_MONTH, "build-minutes",
    R["codebuild_min"], f"{CE} (30 build-minutes over 6 builds, 4 green); {PL}",
    "7.5 minutes per green build (failed builds are paid for) x one build per weekly retrain.")
row("ci: CodePipeline action minutes", TOOLS, PIPELINE_ACTION_MINUTES / BUILDS_ALL * RETRAINS_PER_MONTH,
    "action-minutes", R["codepipeline_min"], f"{CE} (38 action-minutes over 6 runs); {PL}",
    "6.33 minutes per run x one run per weekly retrain.")
row("security: KMS customer managed key", TOOLS, 1, "key-months", R["kms_key"],
    f"infrastructure/modules/storage; {PL}", "One key for the data bucket.")
row("tracking: SageMaker MLflow App (serverless)", TOOLS, HOURS, "hours", 0.0,
    "docs/lab3-mlflow-app-arn.txt; lab handout: the App is serverless with no additional charge",
    "What Lab 3 uses. Artifact storage is in the S3 row.")
row("NOT ADOPTED: SageMaker MLflow Tracking Server, Small", TOOLS, HOURS, "hours", R["mlflow_small"],
    f"{PL}", f"Would cost ${HOURS * R['mlflow_small']:.2f} per month for the same capability as the free App.",
    adopted=False)


def summary():
    adopted = [r for r in ROWS if not r["line_item"].startswith("NOT ADOPTED")]
    cat = {c: round(sum(r["monthly_cost_usd"] for r in adopted if r["category"] == c), 2) for c in CATEGORIES}
    total = round(sum(cat.values()), 2)
    find = lambda s: next(r for r in ROWS if r["line_item"].startswith(s))
    churn = {
        "inference": find("churn: real-time endpoint"),
        "training": find("churn: weekly retrain"),
        "feature_reads": find("churn: Feature Store online reads"),
    }
    pipeline_rows = [r for r in ROWS if r["line_item"].endswith(", churn share")]
    comp = {k: v["monthly_cost_usd"] for k, v in churn.items()}
    comp["pipeline"] = round(sum(r["monthly_cost_usd"] for r in pipeline_rows), 2)
    per_k = {k: v / (PREDICTIONS / 1000) for k, v in comp.items()}
    etl_churn = find("pipeline: Glue ETL (transform + feature job), daily pass, churn share")["_full"]
    lo, hi = min(ETL_PASS_DPUH) / mean(ETL_PASS_DPUH), max(ETL_PASS_DPUH) / mean(ETL_PASS_DPUH)
    churn_total = sum(comp.values())
    batch = round(BATCH_HOURS * R["tsform_m5"], 2)
    before = round(comp["inference"] + comp["feature_reads"], 2)
    aws = round(total - cat[LABOR], 2)
    return {
        "predictions_per_month": PREDICTIONS, "txn_per_year": TXN_PER_YEAR,
        "txn_in_window": TXN_IN_WINDOW, "scale_factor": SCALE, "scale_customers": SCALE_CUSTOMERS,
        "etl_pass_dpu_seconds": [round(x * 3600) for x in ETL_PASS_DPUH],
        "churn_monthly": comp, "churn_monthly_total": round(churn_total, 2),
        "churn_per_1000": {k: round(v, 6) for k, v in per_k.items()},
        "churn_per_1000_total": round(churn_total / (PREDICTIONS / 1000), 6),
        "churn_per_1000_glue_low": round((churn_total + etl_churn * (lo - 1)) / (PREDICTIONS / 1000), 6),
        "churn_per_1000_glue_high": round((churn_total + etl_churn * (hi - 1)) / (PREDICTIONS / 1000), 6),
        # weekly scoring (the case's cadence): endpoint and retrain unchanged, reads and pipeline 1/7
        "churn_per_1000_weekly_scoring": round(
            (comp["inference"] + comp["training"] + (comp["feature_reads"] + comp["pipeline"]) / 7)
            / (CUSTOMERS * WEEKS / 1000), 6),
        "churn_per_1000_after_opt": round((churn_total - (before - batch)) / (PREDICTIONS / 1000), 6),
        "opt_saving_pct_if_5x_slower": round(100 * (before - (
            (CUSTOMERS * MODEL_LATENCY_P50_S / 3600 * 5 + BATCH_OVERHEAD_HOURS) * DAYS * R["tsform_m5"])) / before, 1),
        "etl_monthly_full": round(ETL_DPUH * R["glue_etl"], 2), "etl_monthly_dpuh": round(ETL_DPUH, 2),
        "churn_pct_of_budget": round(100 * churn_total / BUDGET, 1),
        "category": cat, "total": total, "total_aws_only": aws,
        "budget": BUDGET, "pct_of_budget": round(100 * total / BUDGET, 1),
        "aws_pct_of_budget": round(100 * aws / BUDGET, 1),
        "labor_pct_of_total": round(100 * cat[LABOR] / total, 1),
        "bedrock_pct_of_aws": round(100 * cat[BEDROCK] / aws, 1),
        "offers_per_month": OFFERS_PER_MONTH, "agent_contacts": AGENT_CONTACTS, "agent_calls": AGENT_CALLS,
        "cost_per_offer": round(OFFER_IN_TOKENS * R["haiku_in"] + OFFER_OUT_TOKENS * R["haiku_out"], 5),
        "opt_before": before, "opt_after": batch, "opt_saving": round(before - batch, 2),
        "opt_saving_pct": round(100 * (before - batch) / before, 1), "batch_hours": round(BATCH_HOURS, 2),
        "tracking_server": round(HOURS * R["mlflow_small"], 2),
    }


def fmt(x):
    if isinstance(x, float):
        return f"{x:.10g}"
    return str(x)


def main():
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for r in ROWS:
            w.writerow([r["line_item"], r["category"], fmt(round(r["usage_quantity"], 4)), r["unit"],
                        fmt(r["rate_usd"]), f"{r['monthly_cost_usd']:.2f}", r["source"], r["assumption"]])
    s = summary()
    if "--json" in sys.argv:
        print(json.dumps(s))
        return
    print(f"wrote {OUT} ({len(ROWS)} rows)")
    print(json.dumps(s, indent=1))
    print("\nrows:")
    for r in ROWS:
        print(f"  {r['monthly_cost_usd']:>10.2f}  {r['usage_quantity']:>18,.4f} {r['unit']:<20s} {r['line_item']}")


if __name__ == "__main__":
    main()
