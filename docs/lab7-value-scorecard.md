# Lab 7: Value Scorecard

NorthStar AI platform, measured in Labs 1 to 6. Second system: offer generation
(Track B), built and evaluated in Lab 3, not deployed as a service.

Every number in this document is one of four kinds, and says which: **measured** (ours,
with the evidence file), **rate card** (AWS Price List API, dated), **case** (the NorthStar
case overview) or **assumption** (stated as one). The cost arithmetic is in
`docs/lab7-cost-model.csv`.

## 1. Metric Pyramid

Two systems: **churn prediction** (deployed in Labs 5 and 6, torn down since) and **offer
generation**, Track B (built and evaluated in Lab 3, never deployed as a service).

Owners are roles from the NorthStar stakeholder table. The "Today" column says what we
have actually measured; "not captured" means no pipeline in the platform records it.
Thresholds that exist in the repo are cited; the rest are proposed here and marked so.

### 1.1 Churn prediction

| Layer | Metric | Calculation | Owner | Frequency | Decision: threshold and action | Today |
|---|---|---|---|---|---|---|
| Model / System | **Recall@10%** | Churners in the top 10% of scores / all churners, on customers whose 90-day label has matured | Maya Chen (CDO) | Weekly, on predictions made 90 days earlier | Below 0.25 in a week: freeze feature and model changes, retrain. Two weeks running or any week below 0.20: roll back to the previous approved model (Lab 6 SLO 3) | 0.3318 on 3,000 validation customers (ceiling 0.4545) |
| Model / System | **AUC lift over the recency-only rule** | Model AUC minus AUC of `days_since_last_purchase` alone, bootstrap 95% interval | Maya Chen (CDO) | Every retrain (weekly) | Lower bound of the interval at or below zero: the build fails and nothing is registered (Lab 4 gate C2) | +0.0640, interval [0.0452, 0.0838] |
| Model / System | **`ModelLatency` p95** | 95th percentile of model time per request, in microseconds | James Wu (VP Technology) | Every minute | Above 200,000 microseconds for 3 minutes: page the on-call engineer. Above 500,000 for 5 minutes: page and consider rollback (Lab 6 alarms 2 and 3) | 5,030 microseconds |
| Model Output | **Churn alert volume ratio** | Today's count of scores at or above 0.5 / trailing 7-day average (`ChurnAlertVolumeRatio`) | Maya Chen (CDO) | Daily | Below 0.7: ticket (Lab 6 alarm 7); outside 0.7 to 1.3 together with drift: fall back to the rule-based score (Runbook A, option B) | One datapoint: 289 of 800 scored at or above 0.5 |
| Model Output | **Input drift** | PSI on 3 features (drift above 0.2), KS p-value on 2 (drift below 0.05), champion's captured requests against the training baseline (`DriftDetected`) | Maya Chen (CDO) | Daily | Any feature over its threshold: ticket and Runbook A (Lab 6 alarm 5). PSI above 0.5 or cause unknown: fall back to the rule-based score until a retrain is ready | No drift: PSI 0.008 to 0.033, p-values 0.61 and 0.89, on 718 records |
| Model Output | **Contact-slot share by loyalty tier** | Share of the top-decile list in each tier, and recall per tier at the global cutoff | Sarah Okafor (Chief Privacy Officer) | Weekly | Recall gap between best and worst tier above 10 points for 2 weeks: only fairness changes may ship (Lab 6 SLO 4) | In breach: Bronze holds 211 of 300 slots; recall gap 31 points |
| User Experience | **Offer redemption rate, top decile** | Offers redeemed within 30 days / offers delivered to the model's list | David Park (VP Marketing) | Weekly, per campaign | *Proposed:* below 6% (the generic offer's rate in the case) for 4 campaigns: stop and redesign the offer. At or above 12%: widen the list | Not captured. No offer has been sent |
| User Experience | **Opt-out rate after contact** | Unsubscribes and complaints within 7 days / customers contacted | Priya Nair (VP Customer Experience) | Weekly, per campaign | *Proposed:* above the opt-out rate of ordinary marketing mail for 2 campaigns: cap contact frequency to once per 90 days per customer | Not captured |
| Business Outcome | **Incremental 90-day retention** | 90-day churn rate of a random held-out tenth of the top decile (no offer) minus that of the contacted nine tenths | David Park (VP Marketing) | Monthly, on cohorts contacted 90 days earlier | *Proposed:* interval on the difference includes zero after two cohorts: Hold, no expansion. Difference above zero: convert to dollars below | Not captured. The holdout is designed (Lab 6 runbook 1.3) but nothing runs it |
| Business Outcome | **Annual churn rate** | Customers active 12 months ago and inactive now / customers active 12 months ago | Maya Chen (CDO) | Quarterly | Not on a path from 18% to 14%: re-set the target with the board (Section 3 shows why it will not be) | 18% (case). Not measured by the platform |
| Business Outcome | **Net retained value** | Customers saved (from the holdout comparison) x $340 lifetime value, minus offer discounts given, minus platform cost | Robert Hess (CFO) | Quarterly | *Proposed:* negative for 2 quarters: Redesign or Decommission | Cost side known: $522.50 a month (Section 2b). Value side not captured |

**Causal links, churn**

| Link | Claim | Status | Why, and what would validate it |
|---|---|---|---|
| Model / System -> Model Output | A model that ranks well offline produces the same ranking, and a stable alert volume, when served | **Validated**, narrowly | Both sides were measured on the same population in the same window by pipelines that exist: the Lab 6 traffic was 800 customers from the same validation split the offline metrics come from, scored by the same v4 artifact through the endpoint, captured and counted by `publish_metrics.py`. It is validated for that one day. It stays validated in production only if the weekly matured-label job (SLO 3) is actually run |
| Model Output -> User Experience | Customers the model puts in the top decile respond to a retention offer at least as well as customers chosen by the old recency rule | **Assumed** | No offer was ever sent and nothing records delivery or redemption. Being likely to leave is not the same as being persuadable; the model was trained on the first and never saw the second. **Experiment:** send the same offer to two random samples, one from the model's top decile and one from the recency rule's top decile (days since last purchase), and compare 30-day redemption |
| User Experience -> Business Outcome | A redeemed offer is a customer who would otherwise have left | **Assumed** | 27% of the top decile were never going to leave (precision 0.73), and they are the likeliest to redeem. Redemption can rise while churn does not move. **Experiment:** the randomized holdout inside the top decile, read at 90 days, which measures the difference in churn directly and does not pass through redemption at all |

### 1.2 Offer generation (Track B)

| Layer | Metric | Calculation | Owner | Frequency | Decision: threshold and action | Today |
|---|---|---|---|---|---|---|
| Model / System | **Faithfulness** | RAGAS: statements in the offer supported by the retrieved policy text and customer profile / all statements, judged by an LLM | Maya Chen (CDO) | Every prompt or retrieval change, and a weekly sample of 200 sent offers | *Proposed:* below 0.50 on the fixed test set (our value less its run-to-run range): the change does not ship | 0.554 (4 cases x 2 runs) |
| Model / System | **Response time, p95** | 95th percentile of end-to-end generation time per offer | James Wu (VP Technology) | Continuous | Above 2,000 ms (the case's limit): offers are not generated at display time; they are generated in batch ahead of the campaign | **Over the limit already:** median 2,124 ms, p95 2,612 ms; 11 of 16 calls exceeded 2,000 ms |
| Model / System | **Cost per offer** | Input tokens x input rate + output tokens x output rate | Robert Hess (CFO) | Monthly | *Proposed:* above $0.01 per offer: review prompt size before volume grows | $0.0052 (4,103.5 input and 124.2 output tokens) |
| Model Output | **Policy-violation rate** | Offers stating a benefit, discount, points rule or return term that the policy does not give that customer / offers generated, by rule check against the tier guidelines | Sarah Okafor (Chief Privacy Officer) | Every offer, before sending | *Proposed:* a violating offer is not sent. Above 1% of a day's offers: stop sending and revert the last prompt change | No rate measured. Lab 3 documented 2 failing offers (a wrong claim about points expiry, tier arithmetic from the wrong number) among 7 examined by hand |
| Model Output | **Deep-discount share to high-value customers** | Offers with a discount at or above the generic 20% that go to Gold or Platinum members / offers to those tiers | David Park (VP Marketing) | Weekly | *Proposed:* above zero: fix the tier rule; the case's margin goal is to keep deep discounts away from these customers | Not measured |
| User Experience | **Offer redemption rate** | Offers redeemed within 30 days / offers delivered | David Park (VP Marketing) | Weekly, per campaign | Below the generic offer's 6% for 4 campaigns: revert to the generic offer. At or above 12% (the case's goal): make personalized offers the default | Not captured. 6% is the case's figure for the generic offer |
| User Experience | **Offer open and click rate** | Opens and clicks / offers delivered | David Park (VP Marketing) | Weekly, per campaign | *Proposed:* below the generic offer's rate: the problem is the message, not the offer, so change the creative before the model | Not captured |
| Business Outcome | **Incremental revenue per offer sent** | 90-day revenue per customer, personalized arm minus generic arm, / offers sent | Robert Hess (CFO) | Monthly, on cohorts 90 days old | *Proposed:* at or below cost per offer plus discount given: Hold | Not captured |
| Business Outcome | **Margin per redeemed offer** | Order margin after discount, personalized offers minus generic 20% offers | David Park (VP Marketing) | Monthly | *Proposed:* below the generic offer's margin: tighten the discount rules | Not captured |

**Causal links, offer generation**

| Link | Claim | Status | Why, and what would validate it |
|---|---|---|---|
| Model / System -> Model Output | A higher faithfulness score means fewer offers that break tier policy | **Assumed** | Faithfulness was scored on 16 outputs and violations were found by reading 7; the two were never computed on the same set, and the same model writes and judges. **Experiment:** generate 400 offers, score faithfulness, and have a person apply the rule check blind; compare violation rates between the lower and upper half by faithfulness |
| Model Output -> User Experience | An offer that is policy-correct and personalized is redeemed more often than the generic 20% discount | **Assumed** | The 6% to 12% goal is the case's hope, not a measurement. **Experiment:** A/B test inside the top decile, personalized offer against the generic one, 30-day redemption |
| User Experience -> Business Outcome | More redemptions mean more revenue and margin, not just discounts given to customers who would have bought anyway | **Assumed** | A redemption by someone who was going to buy at full price is a loss. **Experiment:** the same A/B test with a third, no-offer arm, followed for 90 days on revenue and margin per customer |

No link in the offer chain is validated, because nothing downstream of generation exists
yet. The first link is the cheapest to close: it needs 400 generated offers (about $2 of
tokens at $0.0052 each) and a few hours of someone's reading. Sample sizes and success
criteria for the weakest links are in Section 5.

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
| Compute (inference) | 203.43 | Churn endpoint $167.90 as built. Offer generation and the agent were never deployed as services; their orchestration is priced on Lambda at 0.5 GB (assumed) and 2.154 seconds per call (our measured mean offer call, `docs/lab3-evidence/rag_eval.csv`): $16.52 and $19.01. |
| Data pipeline, storage and transfer | 733.67 | **Glue is here, once.** Daily Glue pass at scale factor 263.9 ($592.14 ETL, $1.36 crawler), Feature Store writes $79.84, reads $15.97 and storage $0.95, S3 $0.40 (24 months of transactions, three copies), one NAT gateway all month $32.85 plus $10.16 of data through it. |
| Third-party APIs and services (Bedrock) | 10,221.19 | Offers: 910,000 a month (the top 10%, 210,000 customers, once per weekly campaign) at our measured 4,103.5 input and 124.2 output tokens per offer (mean of 16 metered calls), $4,732.86 with embeddings. Agent: 264,017 routine contacts a month (14,000 a day x 62%), four model calls each at the same token counts, $5,488.33. **The agent was not built; calls per contact is assumed, and this is the least certain line.** |
| Human labor (at $80/hr) | 38,400.00 | Three full-time people, one for each human role the platform defines (data engineer, ML engineer, model monitor), 160 hours a month each. |
| Platform and tooling | 5.36 | As built in Lab 6: nine alarms, one composite alarm, nine custom metrics, a daily drift job, weekly CI build and pipeline run, one KMS key. Experiment tracking is the serverless MLflow App at no charge. |
| **Total** | **49,565.61** | |

**Against the $85,000 budget.** The total is 58.3% of budget. The budget line in the case
names "compute, storage, and third-party services"; on that reading, without labor, the
platform costs **$11,165.61, or 13.1% of budget**. Either way it fits, and what the
numbers imply is more useful than the fit:

- **The churn system is a rounding error.** Everything in 2b, $522.50, is 0.6% of the
  budget. No decision about instance types or Glue settings can move the total.
- **Tokens are the AWS bill.** Bedrock is 91.5% of the non-labor cost, and it is the
  product of three numbers: calls, tokens per call and price per token. The 4,100-token
  prompt and the weekly contact volume are the decisions that matter.
- **People are the platform's cost.** Labor is 77.5% of the total. Anything that saves an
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

### NorthStar AI Platform — Q4 2026 Value Scorecard

Prepared for Maya Chen (CDO) and Robert Hess (CFO).

#### Platform Summary

NorthStar loses about 18% of its 2.1 million active customers a year, $128.5M in lifetime
value (2.1M x 18% x $340). The platform ranks every customer by how likely they are to
stop buying in the next 90 days, and writes a tailored retention offer for those at the
top of the list. Both systems are built and tested. Neither has run a live campaign, so
customer-outcome figures below are projections from test results.

#### Systems in Production

| System | Business Metric | Current Performance | vs. Target | Status |
|--------|----------------|---------------------|------------|--------|
| Churn Prediction | Annual customer loss rate | 18% (no campaign has run) | Target 14%; best supportable case about 17.3% | **Action Required** (the target, not the system) |
| Churn Prediction | Departing customers who are on the 10% contact list | 33% in testing; the simple "has not bought lately" rule gets 30% | Minimum 25% | On Track |
| Offer Generation | Offers redeemed | Not measured, none sent. Today's generic 20% discount: 6% | Goal 12% | Watch |
| Offer Generation | Time to produce an offer | 2.1 seconds typical; 11 of 16 test offers over the limit | Limit 2 seconds | **Action Required** |

Estimated running cost: about $49,600 a month for the whole platform with staff, against
an $85,000 budget. Prediction is about $520 of that.

#### Can We Hit the Stated Target?

**No, and not because the prediction is weak.**

1. **The target needs 84,000 customers kept a year**: 4% of 2.1 million.
2. **We can reach about 125,000 of the 378,000 who leave.** The program contacts the
   210,000 customers ranked most at risk, and in testing that list held 33% of those who
   went on to leave. (This applies a rate measured on a 10,000-customer sample over 90
   days to the whole base over a year: an assumption, and the first thing a live campaign
   should check.)
3. **So the offer must keep 67% of the departing customers it reaches**, two in every
   three, or 40% of everyone contacted.
4. **Offers do not do that.** Today's offer is redeemed by 6% of recipients; the goal for
   the personalized one is 12%. A redemption is not always a customer saved: in one
   published telecom experiment, customers sent a retention offer left at a higher rate
   (10%) than those left alone (6%) [1].

| If the offer keeps | Customers kept a year | Loss rate becomes | Lifetime value kept |
|---|---|---|---|
| 6% of leavers reached (today's rate) | about 7,500 | 17.6% | about $2.6M |
| 12% (the goal) | about 15,000 | 17.3% | about $5.1M |
| 67% (what 14% requires) | 84,000 | 14.0% | $28.6M |

The first two rows are upper limits: they count every redemption as a customer saved.

**What would have to change is the offer, not the prediction.** A perfect list of 210,000
real leavers would still need the offer to keep 40% of them. Contacting all 378,000
leavers with a 12% offer keeps about 45,000, half of what is needed. The offer's save rate
decides this, and it is the one number nobody has measured.

**Recommendation:** replace "18% to 14% in a year" with "18% to about 17.3%, confirmed by
a controlled test". That is still about $5M of customer value a year from a platform that
costs under $0.6M a year to run.

#### Attribution

**Method: randomized holdout.** In every campaign, a random one in ten customers on the
contact list receives no offer. After 90 days we compare how many in each group are still
buying. **The counterfactual** is that untouched tenth: the same kind of customers in the
same weeks with no offer. Without it, every customer who stays looks like a success,
including the many who were never leaving. A second comparison, a list drawn by the "has
not bought lately" rule and sent the same offer, shows what the prediction adds over what
marketing would do anyway.

**Confidence: Low today**, because no customer has received an offer and everything past
that point is projected. **High once the test has run**: with 21,000 held out and 189,000
contacted, a one-point difference in customers kept is clearly visible. First reliable
reading: about four months after the first campaign.

#### Investment Recommendation

| System | Recommendation | Rationale |
|--------|----------------|-----------|
| Churn Prediction | **Expand** into a live campaign with a holdout | Costs about $6,300 a year and reaches roughly 12,000 more departing customers a year than the free rule. At today's 6% offer that is worth about $250,000 a year, forty times its cost. It cannot deliver 14% alone and should not be judged against it |
| Offer Generation | **Redesign**, then test | Costs about $57,000 a year at planned volume, and the whole case rests on it. It is slower than the 2-second limit, and 2 of 7 offers checked by hand contained an error about loyalty-program rules. Write offers ahead of each campaign, check each against the rules, then prove 6% to 12% against the generic offer before scaling |

#### Open Questions

- **Does the offer keep customers, or only get redeemed?** Closed by the holdout; first
  answer in about four months.
- **Does the personalized offer beat the generic one, and at what margin?** Send each to a
  random half of one campaign's list; compare redemptions at 30 days and revenue at 90.
  The discount given away is in no figure above.
- **Does the 33% hold on the real customer base?** The test sample loses customers faster
  than the company does. Score the full base once and count 90 days later.
- **Nothing records what customers do after contact.** Offers sent, opened and redeemed
  are not captured anywhere today. That is the first thing to build.

[1] E. Ascarza, R. Iyengar and M. Schleicher, "The Perils of Proactive Churn Prevention
Using Plan Recommendations", as described by the authors in Knowledge at Wharton, "Why
Offering Rewards to Stay Can Drive Customers Away", 11 June 2015,
https://knowledge.wharton.upenn.edu/article/why-retention-plans-dont-work/ (read
2026-11-30). The 6% and 12% redemption figures are from the NorthStar case overview.

## 4. Value Methodology Note

### Value Methodology Note: Churn Prediction

| Field | Value |
|-------|-------|
| 1. System name | NorthStar Churn Prediction: XGBoost model, registry package v4 of `northstar-churn-models`, served in Labs 5 and 6 as `northstar-churn-prod`. It scores every active customer for the probability of no purchase in the next 90 days; the top 10% by score is the retention contact list. |
| 2. Business objective | Reduce the annual customer loss rate from 18% of 2.1M active customers. The CDO's stated target is 14% within a year of deployment; Section 3 shows the supportable target is about 17.3%, to be confirmed by test. |
| 3. Value dimension (efficiency / revenue / risk / experience) | **Revenue**: lifetime value retained from customers who would otherwise have left. Not efficiency: the system replaces no labor. |
| 4. Primary metric | **Incremental 90-day retention in the contact list**: the 90-day churn rate of held-out top-decile customers minus that of contacted top-decile customers, in percentage points, converted to customers kept. |
| 5. Guardrail metrics (>=2) | (a) **Opt-out and complaint rate** within 7 days of contact: must not exceed ordinary marketing mail. (b) **Discount given per customer kept**: must stay below the $340 lifetime value it protects. (c) **Recall gap between loyalty tiers** at most 10 points (Lab 6 SLO 4); measured 31 points today, so this guardrail is already breached and the method must report results per tier. (d) **Recall@10%** on matured labels at least 0.25 (Lab 6 SLO 3; measured 0.3318). |
| 6. Attribution method | **Randomized holdout**, analysed as intent-to-treat. For each campaign, 10% of the top decile is assigned to "no offer" by a hash of `customer_id` and the quarter, so a customer stays in the same arm for a full 90 days even though the list is rebuilt weekly. Everyone assigned to "offer" counts as treated whether or not the offer was opened. |
| 7. Counterfactual | Two, answering different questions. **Without the offer:** the held-out tenth, same scores, same weeks, no contact. **Without the model:** the retention team's current practice, which is to segment on days since last purchase and send everyone the same 20% discount (redeemed by 6%, per the case). We measured that rule on the validation split: ranking by `days_since_last_purchase` and contacting the top 10% reaches 198 of 660 churners (Recall@10% 0.2998, AUC 0.7338) against the model's 219 (0.3318), so the rule surfaces about 90% as many churners as the model does. A fixed "more than 60 days" cut flags 589 of 3,000 customers (19.6%) and holds 278 churners (42%), but that is twice the contact budget. *Caveat:* the rule was scored on the local dry-run feature file (`.dryrun/features.csv`, same 6,999 / 3,000 split and 660 churners); the model's figure is from the CI run on the S3 feature table. |
| 8. Measurement window | **90 days from the date of contact, per campaign cohort.** Results are reported monthly as a rolling set of the cohorts whose 90 days have fully elapsed. No cohort is reported on before then. |
| 9. Time to observe outcome | **90 days**, because `churn_label` is "no purchase in the 90 days after the scoring date". Field 8 equals it by design. The gap is handled with labelled leading indicators, never with a shorter outcome window: at day 30 we report redemption and the share of each arm that has already purchased (a purchase settles that customer as retained, so it is a hard lower bound on final retention; Lab 6 runbook 1.3, signal B). Both are marked provisional. The first real figure exists about 97 days after the first campaign. |
| 10. Confidence level (Low / Medium / High) | **Low.** The model side is measured (0.3318 on 3,000 validation customers); the value side is not: no offer has been sent, and the save rate that the whole conversion depends on is unobserved. The method above would raise it to High after one 90-day cohort. |
| 11. Known confounders | (1) **Season and promotions**: December moves purchase behaviour for everyone; handled by comparing arms contacted in the same week. (2) **Other marketing**: both arms still receive ordinary campaigns, so the estimate is the effect of the retention offer on top of them. (3) **Treatment contaminates the label**: saved customers look like model errors in the next training set; retrain on holdout customers only, or flag treated rows. (4) **Sample against population**: the 22.0% 90-day rate in the 10,000-customer sample does not match 18% a year on 2.1M, so list composition in production will differ from testing. (5) **Tier mix**: Bronze holds 211 of 300 contact slots, so an overall result is mostly a Bronze result. (6) **Spillover**: a held-out customer in the same household as a contacted one may use the offer. |
| 12. Financial conversion logic | Customers kept = (holdout 90-day churn rate - contacted 90-day churn rate) x customers contacted. Gross value = customers kept x **$340** lifetime value (case). Net value = gross value - discounts actually redeemed - platform cost for the period (churn system $522.50 a month, Section 2b). This reconciles to the case: one point of annual churn is 21,000 customers, or $7.14M, and 18 points is $128.5M. Applying the sample's Recall@10% to the case's 378,000 annual leavers (125,420 on the list) is a stated bridging assumption, used only for projection and replaced by the holdout count once it exists. |
| 13. Metric owner and review cadence | **David Park (VP Marketing)** owns the metric and reviews it monthly with each matured cohort. **Robert Hess (CFO)** signs off the financial conversion quarterly. **Maya Chen (CDO)** reports it to the board quarterly and owns the decision to re-set the target. |

## 5. Measurement Reflection

**Two weakest assumptions.** Both are in the churn pyramid, and both sit past the point
where our measurements stop.

1. *Top-decile membership -> offer redemption rate.* The model was trained to find
   customers likely to leave. Nothing shows they are the ones an offer persuades.
2. *Offer redemption rate -> incremental 90-day retention.* 27% of the top decile were
   never leaving (precision 0.73), and they are the likeliest to redeem. Redemption can
   rise while churn stays flat.

**Experiments.** Sample sizes use n per arm = 16 p(1-p) / d^2 (80% power, 5% two-sided).

1. *Two-list test.* Metric: 30-day redemption. Population: two random samples of 2,600
   customers, one from the model's top decile and one from the recency rule's, sent the
   same offer. 2,600 per arm detects 6% against 8% (16 x 0.07 x 0.93 / 0.02^2 = 2,604).
   Duration: one campaign plus 30 days. Success: the model's list redeems at a rate no
   lower than the rule's; if lower, the link is false and ranking should target
   persuadability, not risk.
2. *Holdout test.* Metric: 90-day churn rate. Population: one campaign's top decile,
   21,000 held out at random, 189,000 contacted. The standard error of the difference is
   about 0.36 points at a 60% churn rate, so a 1.0-point effect is detectable. Duration:
   90 days plus a week to count. Success: contacted churn at least 1 point lower, interval
   excluding zero. If redemption is 6% or more and this shows nothing, the link is false.

**Least observed layer: User Experience.** The platform records scores and nothing after
them. Missing: a contact log (customer, campaign, arm, offer, time sent), delivery and
open events, and redemptions. The case's POS feed has a `promotion_code` column; our lab
dataset does not carry it, so a redemption cannot be joined to an offer. To capture it:
issue one promotion code per offer, have the offer job write the contact log to S3, add
`promotion_code` to the Glue transform and join it in the feature job, and publish
redemption rate per arm alongside `ChurnAlertVolume`. Estimate: two to three weeks for one
data engineer, then 90 days before the first outcome exists.
