# Lab 7 To-Do: Metrics + Economics & Business Value

Handout: `C:\Users\bosto\Downloads\Lab_7--Metrics & Business Value.html`. No starter kit.

## Context

Lab 7 is the last lab. It is a writing-and-arithmetic lab: no infrastructure, every AWS call
read-only, expected spend under $0.10. Due **Wed Dec 2, midnight** (updated by Boston from the
handout's Dec 1). Tag `lab7-submit`, push, paste repo URL in Canvas.

Deliverables (both graded at the tag):

- `docs/lab7-value-scorecard.md` with exactly five top-level sections (`## 1. Metric Pyramid`
  ... `## 5. Measurement Reflection`)
- `docs/lab7-cost-model.csv`, header
  `line_item,category,usage_quantity,unit,rate_usd,monthly_cost_usd,source,assumption`;
  every dollar figure in Section 2 is a row and rows sum to the stated total

Points: Pyramid 25 + Unit economics 25 + Scorecard 25 + Methodology note 15 + Reflection 10.
Hard rule from the handout: **invented figures score zero**. Every number is tagged measured
(ours or reference), rate card, case figure, or stated assumption.

## Where things stand (2026-11-30)

- **Cost Explorer is already enabled and returning data** for the `cs401r-lab` IAM user
  (tested: November `UsageQuantity` by service returns Glue, KMS, DynamoDB, EC2-Other, etc.).
  No 24-hour wait, no root action needed.
- Repo clean at `fa0370d` (= `lab6-submit`). No `docs/lab7-*` yet.
- Nothing should be billing (Lab 6 teardown ended `TEARDOWN COMPLETE`); re-verified in Phase 6.

## Time estimate

| Phase | What | Estimate |
|---|---|---|
| 0 | Setup, reconcile our measured numbers | 15 min |
| 1 | Read-only AWS pulls (rate card, usage) | 30 min |
| 2 | Unit economics + cost CSV (Task 2) | 60 min |
| 3 | Metric pyramid, two systems (Task 1) | 45 min |
| 4 | Executive scorecard (Task 3) | 40 min |
| 5 | Methodology note + reflection (Tasks 4, 5) | 35 min |
| 6 | Final teardown sweep, README, checks, tag | 30 min |
| | **Working total** | **~4 h 15 min** |
| | Boston's read-through and edits | +30 to 45 min |

Call it **4.5 to 5 hours, one sitting or two**. AWS spend: about **$0.05 to $0.10**.
These are estimates, not measurements; Phase 2 is the one most likely to run over.

## Deviations and things to watch

| # | What | What we do |
|---|---|---|
| D1 | Handout says 2.1M customers scored **daily**; the case overview says **weekly** batch (`northstar-scenario-overview.md:31,94`). | Compute 2b at daily as the handout requires; note the weekly figure in one line. It also feeds 2d. |
| D2 | Three sets of model numbers exist: handout reference (AUC 0.7696, Recall@10% 0.3106), our Lab 3 README (0.7835 / 0.3258), our Lab 6 runbook v4 (Recall@10% 0.3318). | Handout says use ours and say so. Phase 0 picks one source of record (v4 as registered) and states it once. |
| D3 | Our endpoint is 2 x `ml.m5.large` ($0.23/h), and Lab 6 SLOs assume 300,000 requests/month, not 63M. | 2b prices what we built at production volume and says whether 2 instances can carry 2.1M/day (measured p95 ~5.3 ms). |
| D4 | Git Bash: `python3` may be absent, and AWS CLI output can hit charmap errors. | Use `.venv/Scripts/python.exe` and boto3 for pulls; `MSYS_NO_PATHCONV=1` for CloudWatch. |
| D5 | Price List returns the wrong tier for `CW:MetricMonitorUsage` ($0.02 vs our $0.30); no Bedrock output-token prices. | Reproduce the `description` field for every rate; Bedrock from the pricing page with the read date, labelled assumption. |
| D6 | 18%/yr (case) vs 22%/90 days (dataset) do not reconcile. | Business math on case figures, model math on dataset figures, one bridging sentence wherever they cross. |

Second system: **offer generation (Track B)**, which we built in Lab 3.

## Phase 0 - Setup (FREE, 15 min)

- [x] Write `LAB7-TODO.md` from this plan
- [x] Settle D2: collect our measured AUC, precision/recall@10%, latency p95, cold start from
      `README.md`, `docs/lab3-evaluation-report.md`, `docs/lab6-runbook.md` §4,
      `docs/lab6-monitoring-output.txt`
- [x] Collect our own logged usage as the Cost Explorer cross-check: Glue run durations,
      Evidently job time (718 records), endpoint hours from Labs 5 and 6 teardown outputs
- [x] Create `docs/lab7-value-scorecard.md` skeleton with the five headings

Status 2026-11-30: **done, no AWS calls.**

### Numbers of record (ours, used instead of the handout's reference figures)

**Model: the CI-trained package that served as champion (v4).** Source:
`docs/lab5-build-security.log:594-630` (same config and same metrics as
`docs/lab4-build-green.log:584` and `docs/lab4-model-package.json:65-72`).

| Quantity | Ours | Handout reference |
|---|---|---|
| AUC-ROC | 0.7848 | 0.7696 |
| Recency-only baseline AUC | 0.7208 | 0.7233 |
| AUC lift, 95% CI | +0.0640, [0.0452, 0.0838] | +0.0464, [0.0254, 0.0670] |
| Precision@10% | 0.73 (219 of 300 contacted) | 0.6833 |
| Recall@10% | 0.3318 (219 of 660 churners) | 0.3106 |
| Split / validation base rate | 6,999 / 3,000, 22.0% | same |
| Recall@10% ceiling | 300 / 660 = 0.4545 | ~0.45 |
| Latency p95, champion | 5,030 us (Lab 6), 5,310 us (Lab 5) | ~4,100 us |
| Cold start, first call | ~24,000 us (`docs/lab6-runbook.md:147`) | ~24 ms |

The Lab 3 laptop run (`xgb-final`, registry v1) measured 0.7835 / 0.7167 / 0.3258; it is
the same configuration on XGBoost 3.4.1 instead of the 1.7 container and is **not** the
number of record, because v1 never served.

**Our logged usage (cross-check for Cost Explorer in Phase 1):**

| Item | Value | Source |
|---|---|---|
| Lab dataset | 163,255 raw rows, 157,627 processed, 9,999 customers (**not** the handout's 19,500) | `docs/lab2-data-contract.md:68` |
| Glue, Lab 6 sitting | transform 101 s; feature-engineer 216 s and 194 s (execution seconds, not yet DPU-seconds) | `docs/lab6-monitoring-output.txt` §7 |
| Glue pipeline runs overall | at least one per lab, Labs 2 to 6; count comes from Cost Explorer | lab pipeline outputs |
| Evidently drift job | 124 s billable on `ml.t3.medium`, Completed, 718 records | `docs/lab6-runbook.md:398` |
| Endpoint, Lab 5 | 2 x `ml.m5.large`, scaling attached 2026-11-14 03:55Z, endpoint gone by 05:07Z (at least 1.2 h each; exact hours from Cost Explorer) | `docs/lab5-deployment-output.txt` |
| Endpoint, Lab 6 | 2 x `ml.m5.large`, InService 19:42Z, deleted 20:05Z on 2026-11-22 (~0.4 h each) | `docs/lab6-runbook.md:392` |
| Endpoint load | 800 requests, 0 errors; champion CPU max 2.7%, memory 4.7% | `monitoring/reports/traffic_summary.json`, monitoring output §9 |
| CI | 4 CodeBuild builds on 2026-10-30 (2 failed), 3 SageMaker Pipeline runs (1 failed), plus the Nov 13 builds for v4/v5 | `docs/lab4-pipeline-runs.txt` |
| Training | laptop, about 10 s; CI trains on spot `ml.m5.large` | `README.md:214-215, 277` |

**Gaps found, to close in later phases:**

- Glue DPU-seconds per run are not in any evidence file (only wall seconds). Phase 1 reads
  them from `get-job-runs` if history survives, otherwise from Cost Explorer DPU-hours
  divided by run count, and says which.
- No Recall@10% for the **recency-only rule** exists (only its AUC, 0.7208). Section 4's
  counterfactual needs it. It can be computed free from `.dryrun/features.csv` with the
  same split and seed; do that in Phase 5 and label it measured-locally.
- The failed CI runs and the failed build are real usage; they go in the cost model
  (handout trap 7).

## Phase 1 - Read-only AWS pulls (~$0.05, 30 min)

- [x] `scripts/lab7-pull-rates.py`: `pricing get-products` (endpoint `us-east-1`, filter
      `regionCode`) for 26 usage types. Raw price dimensions with `description` in
      `docs/lab7-rate-card-output.txt`, dated
- [x] Cost Explorer, `UsageQuantity`, grouped by `SERVICE` + `USAGE_TYPE`, Sep to Nov 2026,
      monthly and daily: `scripts/lab7-pull-usage.py` -> `docs/lab7-usage-output.txt`
- [x] Glue DPU-seconds per pass (job history is gone with the jobs; derived from daily
      Cost Explorer DPU-hours, which match wall seconds x 2 DPU exactly)
- [x] Bedrock token prices: **from the Price List API after all** (see below)

Status 2026-11-30 evening MST (files are stamped 2026-12-01 UTC): **done.** Spend: 5 Cost Explorer requests
this lab = **$0.05**; pricing calls free.

### What Phase 1 found

**Rates all match the handout's card** (m5.large $0.115, t3.medium processing $0.05, Glue
$0.44 / Flex $0.29, Feature Store $0.25 read / $1.25 write per million, S3 $0.023,
alarm $0.10, serverless 2 GB $0.00004/s, MLflow Tracking Server Small $0.60/h). Added:
NAT $0.045/h + $0.045/GB, CodeBuild small $0.005/min.

**Custom metric tiers:** the API returns four tiers ($0.30 / $0.10 / $0.05 / $0.02). Ours is
the first, $0.30. Quote all four descriptions in 2a (handout trap 5).

**Bedrock differs from the handout.** The handout (verified Aug 1) says output-token prices
are absent. Today they are there, under a different service code:
`AmazonBedrockFoundationModels`, filter `model=Claude Haiku 4.5`. Regional on-demand
**$1.10 in / $5.50 out per 1M tokens**; batch $0.55 / $2.75. Titan Embeddings V2
**$0.00002 per 1K tokens** (`AmazonBedrock`). One usagetype is shared by every Claude model
(prices from $0.10 to $1.00 for the same usagetype), so the `model` filter is essential:
say so in 2a. The pricing web page did not render prices to a fetch, so the API is the
source and no "pricing page, read on date" assumption is needed.

**Every billed figure is $0.00** for all three months, as the handout predicted.

**Our measured usage, Sep to Nov 2026 (cumulative, all runs including failed ones):**

| Usage type | Sep | Oct | Nov | Total | x rate |
|---|---|---|---|---|---|
| Hosting `ml.m5.large` (instance-hours) | 0 | 0 | 3.1153 | 3.1153 | $0.358 |
| Training spot `ml.m5.large` (h) | 0 | 0.0464 | 0.0286 | 0.0750 | under $0.009 (on-demand rate as ceiling) |
| Processing `ml.t3.medium` (h) | 0 | 0 | 0.0342 | 0.0342 | $0.0017 |
| Glue ETL (DPU-h) | 0.1678 | 0.3222 | 0.4561 | 0.9461 | $0.416 |
| Glue crawler (DPU-h) | 0.1411 | 0.1597 | 0.2110 | 0.5118 | $0.225 |
| Feature Store writes (RU) | 9,999 | 19,998 | 29,997 | 59,994 | $0.075 |
| Feature Store reads (RU) | 4 | 0 | 0 | 4 | ~$0 |
| S3 PUT-class / GET-class requests | 271 / 1,117 | 437 / 1,952 | 1,563 / 2,309 | 2,271 / 5,378 | $0.011 / $0.002 |
| NAT gateway (h) | 1 | 3 | 9 | 13 | $0.585 |
| CodeBuild small (build-min) | 0 | 18 | 12 | 30 | $0.150 |
| CloudWatch custom metrics (metric-months) | 0 | 0.0296 | 0.2347 | 0.2643 | $0.079 |
| CloudWatch alarms (alarm-months) | 0 | 0.0008 | 0.0169 | 0.0177 | $0.002 |
| Haiku 4.5 input / output (M tokens) | ~0 | 0.6790 / 0.0914 | 0 | 0.6790 / 0.0914 | $0.747 / $0.503 |
| Titan Embed V2 (K tokens) | 0.005 | 11.613 | 0 | 11.618 | ~$0.0002 |

These lines at list price come to about **$3.2** for the whole semester; the two biggest lines are Bedrock tokens
(~$1.25) and the NAT gateway ($0.59), not the endpoint.

**Glue single pass, our measurement** (2 x G.1X = 2 DPU; daily ETL DPU-hours x 3600):

| Date | ETL DPU-seconds | Crawler DPU-h |
|---|---|---|
| 2026-09-30 | 604 | 0.1411 |
| 2026-10-16 | 568 | 0.1092 |
| 2026-10-30 | 592 | 0.0506 |
| 2026-11-13 | 620 | 0.1024 |
| 2026-11-22 | 634 for the pass (+388 for the feature-job re-run; day total 1,022) | 0.1086 |

ETL range **568 to 634 DPU-seconds, a 12% spread** on identical data (handout: 380 to 502,
32%). Ours is higher because we run 2 workers on a 163k-row file. The crawler is noisier:
0.051 to 0.141 DPU-h, a 2.8x spread. Nov 22 cross-check: 2 x (101 + 216 + 194) s = 1,022
DPU-s, exactly what Cost Explorer billed.

**Other cross-checks that hold:** drift job 0.0342 h = 123 s (logged 124 s); Feature Store
writes are 9,999 per pass, 6 passes; endpoint 2.378 instance-h on Nov 14 (1.19 h each) and
0.737 on Nov 22 (0.37 h each).

**Carry into Phase 2:**

- The handout's "19,500-row lab dataset" is not ours. Our scale factor starts from
  157,627 processed transactions and 9,999 customers.
- Units: Cost Explorer reports Haiku tokens in millions and Titan tokens in thousands.
- Training usage is spot (`TrSpt`), which the on-demand rate overstates; say so.

## Phase 2 - Unit economics, Section 2 + CSV (FREE, 60 min)

- [x] **2a** rate card table: command, returned dimension, `description`, date
- [x] **Scale factor** from the case: $3.2B revenue / blended AOV ($87 store, $112 online,
      28% online = ~$94) = ~34M transactions/yr, versus the lab dataset's row count. State it
- [x] **2b** cost per 1,000 predictions at 2.1M/day: inference (24x7 endpoint), amortized
      training (local training: near zero on the AWS bill, name the moved cost), Feature
      Store reads (one per prediction), pipeline share (Glue scaled, divided by 3 systems).
      Show low/high for the Glue range and say whether the conclusion moves
- [x] **2c** six-category monthly platform cost for all three systems, each row with an
      assumption; Glue in row 3; labor at $80/hr; MLflow App ($0) vs Tracking Server (~$438)
      called out; compare to the $85,000 budget
- [x] **2d** one optimization: replace the 24x7 real-time endpoint with scheduled Batch
      Transform for the batch scoring workload. Before/after dollars and percent. Check all
      four Lab 6 SLOs (`docs/lab6-runbook.md:118-131`): availability and p95-latency SLOs are
      request-based and stop meaning anything; quality and fairness survive; the Monday 6 AM
      deadline becomes the new SLO
- [x] `docs/lab7-cost-model.csv` + `scripts/lab7-check-cost-model.py` that asserts the rows
      sum to the Section 2 total and every Section 2 dollar figure has a row

Status 2026-11-30: **done, no AWS calls.** `scripts/lab7-check-cost-model.py` prints
`CONSISTENT` (header, usage x rate on all 35 rows, column sum = stated total, six category
subtotals, every dollar figure in Section 2 traced).

### What Phase 2 produced

- **$0.008 per 1,000 predictions** ($0.00818): inference $0.002629, training $0.000031,
  Feature Store reads $0.000250, pipeline share $0.005271. Churn system $522.50 a month.
- Scale factor **263.9** (34.5M transactions a year from the case, 456-day window, over our
  163,255 raw rows). Glue range moves the answer only from $0.00791 to $0.00841; the
  linear-scaling assumption is the real uncertainty and the text says so.
- Platform total **$49,565.61 a month, 58.3% of the $85,000 budget**; without labor
  $11,165.61, 13.1%. Labor is 77.5% of the total, Bedrock 91.5% of the non-labor cost.
  (Revised in Phase 3: offer tokens and call time now come from the 16 metered calls in
  `docs/lab3-evidence/rag_eval.csv`, 4,103.5 in / 124.2 out / 2.154 s, not rounded figures.)
- 2d: endpoint -> daily Batch Transform, $183.87 -> $6.84, saves **$177.03 (96.3%)**, and
  voids the availability and latency SLOs; quality and fairness survive.

### Decisions made here that Boston should look at

1. **CSV layout.** The two alternatives (Batch Transform, MLflow Tracking Server) are rows
   marked `NOT ADOPTED` with real usage and rate but monthly cost 0.00, so the column still
   sums to the stated total. Their dollar value is in the assumption column.
2. **Labor = 3 FTE x 160 h x $80** (one per human IAM role). Pure assumption, and it is 78%
   of the total. Change `FTE` in `scripts/lab7-cost-model.py` if you see it differently.
3. **Offer volume = 210,000 a week** (top decile, weekly campaign). It drives Bedrock.
4. **Agent = 4 model calls per routine contact** at the offer system's token counts. Not
   built, flagged in the text as the least certain line.
5. **Pipeline split in two** (churn and offer generation both read the feature table), not
   three.

## Phase 3 - Metric pyramid, Section 1 (FREE, 45 min)

- [x] Churn: at least 2 metrics in each of 4 layers, each with calculation, owner (named
      role from the stakeholder table, `northstar-scenario-overview.md:108-115`), frequency,
      threshold-and-action. Reuse what exists: `ChurnAlertVolume`,
      `ChurnAlertVolumeRatio`, `DriftDetected`, Recall@10% SLO, `ModelLatency` (microseconds)
- [x] Offer generation (Track B): same, from Lab 3 evaluation harness metrics plus the
      case's 6% to 12% redemption goal and 2-second response constraint
- [x] Causal links: every adjacent link labelled Validated or Assumed (Validated only if same
      population, same window, existing pipeline). At least 2 Assumed per system, each with
      the validating experiment

Status 2026-11-30: **done, no AWS calls.** Section 1 has 11 churn metrics and 9 offer
metrics, every one with calculation, named owner, frequency and threshold-plus-action.
Churn links: 1 Validated (narrowly), 2 Assumed. Offer links: 3 Assumed. Thresholds that are
not already in the repo are marked *Proposed*.

**Found while doing it:** `docs/lab3-evidence/rag_eval.csv` has per-call tokens and latency
for 16 offer calls. Offer generation is **already over the case's 2-second limit** (median
2,124 ms, p95 2,612 ms, 11 of 16 over 2,000 ms). That goes in the pyramid and is worth a
line in Section 3. The same file replaced the rounded token and timing inputs in the cost
model (see the Phase 2 note above).

## Phase 4 - Executive scorecard, Section 3 (FREE, 40 min)

- [x] Required structure verbatim; no AUC, PSI, recall or drift vocabulary anywhere in it
- [x] "Can We Hit the Stated Target?" arithmetic (preview, to be redone with our numbers):
      4 points of 2.1M = **84,000 customers/yr** to retain; 378,000 leave per year; the top
      10% is 210,000 contacts; at the measured catch rate (~31%) about 117,000 of the leavers
      are in the contact list (bridging assumption stated); so the offer must save roughly
      **72% of the leavers it reaches** (40% of everyone contacted). Case redemption today is
      6%, goal 12%. Verdict: target not reachable. Achievable at 12%: about 14,000 saved,
      18% to about 17.3%, worth about $4.8M/yr against a platform that costs a small
      fraction of that. Then what would have to change
- [x] One sourced external benchmark for retention-offer save rates (web search, cited)
- [x] Attribution: randomized holdout inside the top decile, counterfactual, confidence + why
- [x] Recommendations: churn and offer generation, with rationale; open questions

Status 2026-11-30: **done, no AWS calls.** Section 3 is about 1,050 words including tables (long for "one page"; trim the Open
Questions or the second attribution comparison if it must be shorter), the required
structure with its headings one level down (so the file still has exactly five `##`
sections), and no technical vocabulary (scanned).

**Final arithmetic (ours, replaces the preview above):** 84,000 needed; 0.3318 x 378,000 =
125,420 leavers on the list; required save rate 84,000 / 125,420 = **67%** (40% of all
contacted). At 12%: 15,050 kept, 18% -> 17.3%, $5.1M. At 6%: 7,525, 17.6%, $2.6M. A perfect
list still needs 40%; contacting every leaver still needs 22%.

**New measurement:** the recency-only rule's Recall@10% is **0.2998** (about 198 of 660;
AUC 0.7338), computed locally on `.dryrun/features.csv` with the training split. Caveat:
that is the Docker dry-run feature file, while the model's 0.3318 is from the CI run on
the S3 features, and the script's own "baseline AUC" (0.7208) is a fitted one-feature
model, not the raw ranking. Section 4 must say so. `churn_risk_score` ranks identically to
recency.

**For Boston to check:**

- Benchmark used: Ascarza, Iyengar and Schleicher telecom experiment (10% left with the
  offer, 6% without), as told by the authors in a Knowledge at Wharton interview that was
  read. It is the interview's account, not the paper's table.
- Benchmark not used: Godinho de Matos, Ferreira and Belo, Marketing Science 37(5) 2018,
  793-811. A search summary said proactive calls cut churn 1.9 points from 17.2%, which
  would be a better benchmark (about 11% of would-be leavers saved), but the publisher
  page refused the fetch and a second search could not confirm the figures. If you can
  open the paper through the library, it is worth adding.
- Recommendations: Churn = **Expand** (into a holdout campaign), Offers = **Redesign**.
  Change them if you read the evidence differently.

## Phase 5 - Methodology note + reflection, Sections 4 and 5 (FREE, 35 min)

- [x] 13-field note for churn prediction. Field 7 counterfactual: the recency-only rule
      (our baseline, with its measured share of the churners the model finds). Field 9 is
      90 days; reconcile field 8 against it (cohort-based reporting, leading indicators
      labelled as such)
- [x] ~300-word reflection: two weakest causal links by name, an experiment for each with
      metric, population, duration, success criterion and an n/power sketch; least-observed
      layer (user experience: no offer-send or redemption data captured), what would capture
      it and how long

Status 2026-12-01: **done, no AWS calls.** Section 4 has all 13 fields for churn prediction;
field 8 (measurement window) equals field 9 (90 days) and the gap is covered by leading
indicators labelled provisional. Section 5 names two causal links, gives an experiment
with n for each, and names User Experience as the least observed layer.

- Counterfactual uses the recency rule measured in Phase 4 (0.2998 against 0.3318, with
  the data-source caveat written into the field).
- The engineering estimate in Section 5 (two to three weeks for one data engineer) is an
  assumption; nothing in the repo measures it.

## Phase 6 - Teardown gate and submit (30 min)

- [x] `bash scripts/teardown-lab6.sh` (idempotent), then an independent sweep of every region
      touched: endpoints/configs/models, monitoring schedules, processing jobs, scalable
      targets, **anomaly detectors**, NAT gateways, unattached EIPs. Save to
      `docs/lab7-teardown-output.txt`
- [x] README: `## Lab 7: metrics and business value` section in the existing shape
- [x] Pre-tag checks: five section headings present; CSV header exact; check script passes;
      Section 3 grep for banned terms is empty; no "TBD"; `scripts/check-secrets.sh` clean
- [ ] Boston reads and edits the document
- [ ] Commit, `git tag lab7-submit`, push both. **[Boston]** paste the repo URL in Canvas

Status 2026-12-01: **teardown gate, README and pre-tag checks done. Left: Boston's
read-through, commit, tag, push, Canvas.**

- `scripts/teardown-lab6.sh` ran clean (nothing found, 8 regions, `TEARDOWN COMPLETE`).
  It overwrites `docs/lab6-teardown-output.txt`, so its output was saved as
  `docs/lab7-teardown-output.txt` and the Lab 6 file was restored to its committed state.
- `scripts/lab7-final-sweep.py` checked all 17 enabled regions, including NAT gateways,
  unattached Elastic IPs, endpoint configs, models and MLflow tracking servers, which the
  script above does not: `SWEEP CLEAN`.
- Pre-tag checks: 5 of 5 sections and no other `##` heading; CSV header exact; cost check
  `CONSISTENT`; no technical terms in Section 3; no TBD or placeholders; 13 of 13 fields;
  11 churn and 9 offer metrics with no empty cells; 5 Assumed links, 1 Validated;
  `check-secrets.sh` CLEAN.

To submit:

    git add README.md LAB7-TODO.md docs/lab7-teardown-output.txt scripts/lab7-final-sweep.py
    git commit -m "Lab 7: metrics, unit economics, value scorecard, evidence"
    git push origin main
    git tag lab7-submit
    git push origin lab7-submit

## Rubric cross-reference

| Rubric line | Pts | Where |
|---|---|---|
| Pyramid complete, both systems | 10 | Phase 3 |
| Four attributes per metric | 8 | Phase 3 |
| Causal links classified | 7 | Phase 3 |
| Rate card from API with dates | 5 | Phase 1, 2a |
| Cost per 1,000 predictions | 8 | 2b |
| Six-category cost, CSV sums | 7 | 2c + check script |
| Optimization vs Lab 6 SLOs | 5 | 2d |
| Target feasibility | 10 | Phase 4 |
| Executive readability | 8 | Phase 4 + banned-term grep |
| Attribution method | 7 | Phase 4 |
| 13 fields | 10 | Phase 5 |
| Counterfactual + timing | 5 | Phase 5 |
| Weak assumptions + experiments | 10 | Phase 5 |

## Verification

1. `scripts/lab7-check-cost-model.py` exits 0 (CSV sums to stated total, header exact).
2. `grep -c '^## [1-5]\. ' docs/lab7-value-scorecard.md` returns 5.
3. Banned-term grep over Section 3 returns nothing; `grep -i tbd` returns nothing.
4. Every number in the scorecard traces to `docs/lab7-rate-card-output.txt`,
   `docs/lab7-usage-output.txt`, a Lab 3 to 6 evidence file, the case overview, or a labelled
   assumption.
5. Teardown output shows zero resources in every swept region.
6. `git checkout lab7-submit` contains both deliverables.
