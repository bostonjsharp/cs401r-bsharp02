# Lab 7: Value Scorecard

NorthStar AI platform, measured in Labs 1 to 6. Second system: offer generation
(Track B), built and evaluated in Lab 3, not deployed as a service.

Every number in this document is one of four kinds, and says which: **measured** (ours,
with the evidence file), **rate card** (AWS Price List API, dated), **case** (the NorthStar
case overview) or **assumption** (stated as one). The cost arithmetic is in
`docs/lab7-cost-model.csv`.

## 1. Metric Pyramid

<!-- Phase 3 -->

## 2. Unit Economics

Every dollar figure here is `usage x published rate`. None comes from an invoice: Cost
Explorer shows **$0.00 billed on every line for September, October and November 2026**
(`docs/lab7-usage-output.txt`), although the whole platform ran in those months. Usage
quantities are ours, read from Cost Explorer `UsageQuantity` and cross-checked against the
run logs from Labs 5 and 6 (the Glue job seconds, the drift job seconds and the endpoint
hours all agree). Each monthly figure below is a row of `docs/lab7-cost-model.csv`, built
by `scripts/lab7-cost-model.py`; subtotals, the total and the per-1,000 figures are sums
and quotients of those rows, and `scripts/lab7-check-cost-model.py` verifies that.

### 2a. Rate card

Pulled **2026-12-01 (UTC)** from the AWS Price List API with `scripts/lab7-pull-rates.py`.
The full output, 31 usage types with every price dimension, is
`docs/lab7-rate-card-output.txt`. The command has the same shape each time; only the
service code and the `usagetype` filter change:

```bash
aws pricing get-products --service-code AmazonSageMaker --region us-east-1 \
  --filters 'Type=TERM_MATCH,Field=regionCode,Value=us-east-1' \
            'Type=TERM_MATCH,Field=usagetype,Value=USE1-Host:ml.m5.large'
```

`--region us-east-1` picks the pricing endpoint; the `regionCode` filter picks what is
priced.

| Resource we use | `--service-code` / `usagetype` | Returned `description` | Rate |
|---|---|---|---|
| Endpoint instance | `AmazonSageMaker` / `USE1-Host:ml.m5.large` | "$0.115 per Hosting ml.m5.large hour in US East (N. Virginia)" | $0.115 per hour |
| Drift job instance | `AmazonSageMaker` / `USE1-Processing:ml.t3.medium` | "$0.05 per Processing ml.t3.medium hour in US East (N. Virginia)" | $0.05 per hour |
| Glue jobs | `AWSGlue` / `USE1-ETL-DPU-Hour` | "$0.44 per Data Processing Unit-Hour for AWS Glue ETL job" | $0.44 per DPU-hour |
| Feature Store reads | `AmazonSageMaker` / `USE1-FeatureStore:ReadRequestUnits` | "$0.25 per million SageMaker Feature Store read request units in US East (N. Virginia)" | $0.25 per million |
| Feature Store writes | `AmazonSageMaker` / `USE1-FeatureStore:WriteRequestUnits` | "$1.25 per million SageMaker Feature Store write request units in US East (N. Virginia)" | $1.25 per million |
| Custom metric | `AmazonCloudWatch` / `CW:MetricMonitorUsage` | four dimensions, see below | $0.30 per metric-month |
| Offer model, input | `AmazonBedrockFoundationModels` / `USE1-MP:USE1_InputTokenCount-Units`, plus `model=Claude Haiku 4.5` | "AWS Marketplace software usage\|us-east-1\|Million Input Tokens Regional" | $1.10 per million tokens |
| Offer model, output | same service / `USE1-MP:USE1_OutputTokenCount-Units`, plus `model=Claude Haiku 4.5` | "AWS Marketplace software usage\|us-east-1\|Million Response Tokens Regional" | $5.50 per million tokens |

Two of these needed care.

**Custom metrics return four tiers, not one.** The same query returns "$0.30 per
metric-month for the first 10,000 metrics", "$0.10 ... for the next 240,000", "$0.05 ...
for the next 750,000" and "$0.02 per metric-month for over 1,000,000 metrics". We publish
nine, so ours is the first.

**Bedrock is in the API now, under a different service code.** The handout (checked in
August) says output-token prices are missing. On 2026-12-01 they are present, but Claude
models are listed as Marketplace products under `AmazonBedrockFoundationModels`, and one
`usagetype` is shared by every model in it: without the `model` filter the input-token
query returns more than ten different prices. The usage types above are the ones our own Cost
Explorer lines carry, so no pricing-page figure is assumed anywhere in this document.

### 2b. Cost per 1,000 predictions, churn model at production scale

Volume: 2,100,000 customers scored daily x 365/12 days = **63,875,000 predictions per
month**. (The case overview says weekly scoring; the lab asks for daily. Daily is used
here and the weekly figure is given at the end.)

**Scale factor for the pipeline.** Our Glue usage was measured on 163,255 raw transaction
rows covering 456 days (2025-04-01 to 2026-06-30). From the case: $3.2B revenue, 28%
online, average order $87 in store and $112 online gives
0.72 x 3.2B / 87 + 0.28 x 3.2B / 112 = **34.5 million transactions a year**, or 43.1
million in a 456-day window. Scale factor = 43,079,830 / 163,255 = **263.9**. (By
customers it would be 2,100,000 / 9,999 = 210; the two differ by about a quarter, so the
lab sample is at least shaped like the business.)

| Component | Arithmetic | Monthly | Per 1,000 |
|---|---|---|---|
| Inference compute | 2 x `ml.m5.large` x 730 h x $0.115 | $167.90 | $0.002629 |
| Amortized training | 0.0750 spot hours over 5 runs, 4 good = 0.01875 h per good model; x 210 (customers) x 4.333 weekly retrains = 17.06 h x $0.115 | $1.96 | $0.000031 |
| Feature Store online reads | 63,875,000 reads x $0.25 per million | $15.97 | $0.000250 |
| Data pipeline, churn's half | Glue ETL $296.07 + crawler $0.68 + Feature Store writes $39.92 | $336.67 | $0.005271 |
| **Total** | | **$522.50** | **$0.008 per 1,000 predictions** ($0.00818) |

Notes on each line:

- **Inference** is the endpoint as built in Labs 5 and 6, up all month. Two instances are
  enough: 2.1M requests a day spread evenly is 24.3 per second, 729 per instance-minute,
  under the 1,000 our own scaling policy targets. In the Lab 6 run the champion's CPU
  peaked at 2.7%.
- **Training is near zero, and that is a moved cost, not a missing one.** A training run
  takes about 54 seconds of one instance, and the Lab 3 development runs took ten seconds
  on a laptop and never reached AWS at all. The real cost of getting a model is the
  engineer deciding what to train, which sits in the labor row of 2c, and the runs that
  fail: one of our five pipeline runs failed and is included, by dividing by good models
  instead of by runs. The rate is the on-demand one although CI used spot, so $1.96 is a
  ceiling.
- **Pipeline.** One Glue pass (transform plus feature job) was measured five times on
  identical data: 604, 568, 592, 620 and 634 DPU-seconds, a 12% spread. The mean, 0.1677
  DPU-hours, x 263.9 x 30.42 daily passes x $0.44, is split evenly between the two systems
  that read the feature table (the churn model and offer generation). The crawler is not
  scaled, because it reads schemas and listings, not rows. Feature Store writes are one
  per customer per pass, which is what we measured (9,999 per pass).

**How much to trust it.** Across the measured Glue range the total moves from $0.00791 to
$0.00841 per 1,000, so run-to-run noise does not change the answer. The assumption that
does is linear scaling: the pipeline is two thirds of the cost and it comes from
multiplying a 163,255-row job, most of which is Spark start-up, by 264. That almost
certainly overstates it. The honest reading is "under one cent per thousand predictions,
and more of it is data preparation than model serving", not three significant figures.

At the case's weekly cadence the same endpoint serves a seventh of the predictions and the
unit cost rises to $0.0242 per 1,000: an always-on server costs the same whether it is
asked once a day or once a week.

### 2c. Total platform cost, all three systems

| Category | Monthly cost ($) | Stated assumption |
|---|---|---|
| Compute (training) | 1.96 | Churn only: weekly retrain, scaled by customer count, failed runs included. Offer generation and the agent use a foundation model with no fine-tuning, so they train nothing. |
| Compute (inference) | 200.90 | Churn endpoint $167.90 as built. Offer generation and the agent were never deployed as services; their orchestration is priced on Lambda at 0.5 GB and 2 seconds per call (the case's response limit, used as a ceiling): $15.35 and $17.65. |
| Data pipeline, storage and transfer | 733.67 | **Glue is here, once.** Daily Glue pass at scale factor 263.9 ($592.14 ETL, $1.36 crawler), Feature Store writes $79.84, reads $15.97 and storage $0.95, S3 $0.40 (24 months of transactions, three copies), one NAT gateway all month $32.85 plus $10.16 of data through it. |
| Third-party APIs and services (Bedrock) | 9,951.93 | Offers: 910,000 a month (the top 10%, 210,000 customers, once per weekly campaign) at our measured 4,000 input and 120 output tokens, $4,608.24 with embeddings. Agent: 264,017 routine contacts a month (14,000 a day x 62%), four model calls each at the same token counts, $5,343.69. **The agent was not built; calls per contact is assumed, and this is the least certain line.** |
| Human labor (at $80/hr) | 38,400.00 | Three full-time people, one for each human role the platform defines (data engineer, ML engineer, model monitor), 160 hours a month each. |
| Platform and tooling | 5.36 | As built in Lab 6: nine alarms, one composite alarm, nine custom metrics, a daily drift job, weekly CI build and pipeline run, one KMS key. Experiment tracking is the serverless MLflow App at no charge. |
| **Total** | **49,293.82** | |

**Against the $85,000 budget.** The total is 58.0% of budget. The budget line in the case
names "compute, storage, and third-party services"; on that reading, without labor, the
platform costs **$10,893.82, or 12.8% of budget**. Either way it fits, and what the
numbers imply is more useful than the fit:

- **The churn system is a rounding error.** Everything in 2b, $522.50, is 0.6% of the
  budget. No decision about instance types or Glue settings can move the total.
- **Tokens are the AWS bill.** Bedrock is 91.4% of the non-labor cost, and it is the
  product of three numbers: calls, tokens per call and price per token. The 4,000-token
  prompt and the weekly contact volume are the decisions that matter.
- **People are the platform's cost.** Labor is 77.9% of the total. Anything that saves an
  engineer a day a month is worth more than the whole churn endpoint.
- **A billing model can matter more than usage.** SageMaker's MLflow Tracking Server does
  the job of the App we used and bills $0.60 an hour whether or not anyone logs a run:
  $438.00 a month, more than twice the churn endpoint, for nothing extra.

### 2d. One optimization: score in batch instead of keeping an endpoint up

The workload is a scheduled scoring of every customer. The endpoint that Labs 5 and 6
built for it bills around the clock and, at production volume, is idle most of every
second it is up.

**Change:** replace the persistent real-time endpoint with a daily **SageMaker Batch
Transform** job on one `ml.m5.large`, reading the day's feature file from S3 and writing
scores back to S3.

| | Arithmetic | Monthly |
|---|---|---|
| Before | endpoint $167.90 + Feature Store online reads $15.97 (batch reads the file instead) | $183.87 |
| After | (2,100,000 x 3.181 ms = 1.856 h, plus 0.1 h start-up) x 30.42 days = 59.48 h x $0.115 | $6.84 |
| **Saving** | $183.87 - $6.84 | **$177.03 a month, 96.3%** |

The 3.181 ms is our measured median model latency scoring one record per request, so the
job time is conservative; the 0.1 hour of start-up is assumed. If the job ran five times
slower than that, the saving would still be 82.2%. The churn unit cost falls from $0.00818
to $0.00541 per 1,000.

**The tradeoff, checked against the four Lab 6 SLOs** (`docs/lab6-runbook.md` section 2):

| Lab 6 SLO | Survives? | Why |
|---|---|---|
| Availability, 99.5% of requests without a 5XX | **No** | There are no requests. A failed job is not a slower service, it is no scores for anyone that day. |
| Latency, p95 `ModelLatency` <= 20,000 microseconds | **No** | Nothing waits on a single prediction any more. |
| Prediction quality, Recall@10% >= 0.25 weekly | Yes | Same model, same scores, same matured labels. |
| Fairness, tier recall gap <= 10 points | Yes | Same, and still in breach for the same reason. |

So the saving costs two of the four SLOs, and with them half of what Lab 6 built: the two
P1 and two P2 alarms watch endpoint errors, latency and CPU, and the rollback alarm
watches canary latency. It also removes the Lab 5 release method, because a canary is a
traffic split and a batch job has no traffic to split; a new model would have to be
compared by scoring the same file twice. And scores can no longer be requested for one
customer on demand. What replaces the two lost SLOs is a delivery SLO, which the case
already states and the endpoint never measured: scores in S3 by Monday 6 AM ET, with the
existing Glue-failure rule extended to the transform job.

We would accept that trade for this workload. It is also, at $177.03, about a third of one
percent of the platform's cost: the right architecture, and not where the money is.

## 3. Executive Value Scorecard

<!-- Phase 4 -->

## 4. Value Methodology Note

<!-- Phase 5 -->

## 5. Measurement Reflection

<!-- Phase 5 -->
