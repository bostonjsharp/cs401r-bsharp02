# NorthStar Retail AI Platform - CS 401R

Terraform-managed ML platform for NorthStar's customer churn model, built up one
lab at a time. Lab 1 laid the foundation (VPC, S3, IAM, SageMaker Studio); Lab 2
hardened it and added the data pipeline that turns raw transactions into
labeled feature vectors.

```
raw/customers/ (CSV)
   -> Glue crawler -> catalog table northstar_dev.customers
   -> Glue job northstar-dev-transform          -> processed/customers/ (Parquet, 1 row per transaction)
   -> Glue job northstar-dev-feature-engineer   -> features/customers/  (Parquet, 1 row per customer)
                                                -> Feature Group northstar-dev-customer-features
```

Lineage diagram: `docs/lab2-data-lineage.png`. Data contract for the processed
dataset: `docs/lab2-data-contract.md`.

## Repository layout

```
infrastructure/
  environments/dev/      real AWS (remote state in S3 + DynamoDB lock)
  environments/local/    LocalStack: vpc, storage, iam only
  modules/
    vpc/                 VPC, public + private subnets, IGW, NAT Gateway, S3 gateway endpoint, Studio SG
    storage/             one versioned encrypted data bucket, four prefixes, five lifecycle rules
    iam/                 MLEngineer, DataEngineer, ModelMonitor roles and policies
    sagemaker/           Studio Domain (VpcOnly, private subnet) and the MLEngineer profile
    glue/        (Lab 2) catalog DB, CSV classifier, crawler, NETWORK connection + SG,
                         script + sample uploads, two ETL jobs, log groups, workflow + triggers
    feature_store/(Lab 2) the customer-features Feature Group (16 definitions, online + offline)
glue-scripts/
  transform.py           raw -> processed: trim, cast, parse dates, drop null customer_id, impute, dedup
  feature_engineer.py    processed -> features: temporal split at 2026-04-01, RFM features, tier, churn label
  local_dry_run.py       runs both scripts in the Glue 4.0 Docker image against the sample CSV
churn_training_skeleton.py  (Lab 3) churn model: Athena -> XGBoost -> MLflow -> Model Registry
evaluation_harness.py       (Lab 3) kit's RAGAS harness; its Track B hook is wired to rag/
rag/                        (Lab 3) Track B offer generator: corpus.py, index.py, retrieve.py,
                            generate.py, pipeline.py, run_eval.py, prompts/
notebooks/lab3-demo.ipynb   (Lab 3) end-to-end demo, committed with outputs
data/feature_engineering.py (Lab 4) pandas twin of glue-scripts/feature_engineer.py; what the tests exercise
models/churn/                (Lab 4) churn_model.py (our train()), train_sagemaker.py + pipeline_definition.py (kit, unedited)
tests/                       (Lab 4) test_data.py, test_features.py, test_model.py, test_fairness.py, conftest.py
buildspec.yml / pipeline.yaml (Lab 4) CodeBuild phases and the CodePipeline/CodeBuild/SNS/alarm stack
requirements.txt / pytest.ini (Lab 4) CodeBuild's install list; pythonpath=. so `pytest tests/` imports data/
deployment/                  (Lab 5) deploy-canary.sh and configs/: endpoint config, scaling, rollback alarm + action, sample payload
scripts/
  bootstrap-state.sh     one-time remote state setup
  run-lab2-pipeline.sh   runs crawler -> transform -> feature-engineer using terraform outputs
  verify-lab1.sh / verify-lab2.sh   rubric checks
  teardown-lab2.sh       terraform destroy plus the six orphans destroy leaves behind
  collect_lab3_evidence.py / collect-lab3-evidence.sh   (Lab 3) exports and checks docs/lab3-evidence/
  teardown-lab3.sh       (Lab 3) checks endpoints, training jobs, tracking servers are gone; keeps the free MLflow App
  teardown-lab5.sh       (Lab 5) deletes scaling, rollback alarm, endpoints, configs, models; writes docs/lab5-teardown-output.txt
  check-secrets.sh       run before every commit
docs/                    diagrams, ADR, cost estimate, apply/verify/destroy evidence
  lab3-evidence/         (Lab 3) the files the evidence collector checks (see below)
northstar-raw-sample.csv 163,255 deliberately dirty transaction rows; uploaded to raw/ by Terraform
```

## Lab 2 additions

### Platform hardening (modules changed)

| Module | Change | Why |
|---|---|---|
| `vpc` | private subnet `10.0.1.0/24`, Elastic IP + NAT Gateway in the public subnet, private route table (`0.0.0.0/0 -> NAT`), S3 gateway endpoint | SageMaker and Glue now run with no inbound path from the internet; the NAT gives them outbound access, the endpoint keeps S3 traffic off the NAT |
| `storage` | `aws_s3_bucket_lifecycle_configuration` with five rules | raw data expires after 90 days; old object versions are pruned on every prefix; `datacapture/` retention exists before Lab 5 writes there |
| `iam` | `DataEngineer` (trusts Glue, Lambda, SageMaker) and `ModelMonitor` (trusts SageMaker) | DataEngineer writes `raw/ processed/ features/` and the Feature Group, reads `artifacts/glue/`, cannot write `artifacts/`. ModelMonitor writes CloudWatch metrics and cannot write S3 at all |
| `sagemaker` | `app_network_access_type = VpcOnly`, subnet moved to the private subnet | Studio egress now routes through the VPC and the NAT |

Both NAT resources and the lifecycle configuration sit behind `enable_*`
variables that `environments/local` turns off, since LocalStack Community
emulates neither.

### Data pipeline (modules added)

`modules/glue` builds everything from one `dataset` variable (`customers`):
the crawler targets `raw/customers/`, names the catalog table `customers` (no
table prefix), the transform job writes `processed/customers/`, and the
feature job writes `features/customers/`. Both jobs run as DataEngineer on two
G.1X workers inside the private subnet through a Glue NETWORK connection, with
`max_retries = 0` and a 30-minute timeout. A Glue workflow chains the three
stages so one command runs the whole pipeline.

`modules/feature_store` declares the Feature Group: record identifier
`customer_id`, event time `event_time` (Fractional, epoch seconds), online
store on, offline store at `features/offline-store/` (kept apart from the job's
own `features/customers/` output), execution role DataEngineer.

### Beyond the handout

- The sample CSV, both Glue scripts, and the CloudWatch log groups are
  Terraform-managed (`aws_s3_object` with `source_hash`, `aws_cloudwatch_log_group`
  with retention), so `terraform apply` is the only setup step and
  `terraform destroy` leaves nothing behind.
- `aws_glue_workflow` + three triggers: `aws glue start-workflow-run` runs
  crawler -> transform -> feature-engineer, each stage gated on the previous
  one succeeding.
- Every name the scripts need is a Terraform output; `scripts/run-lab2-pipeline.sh`
  reads them instead of hardcoding.
- `glue-scripts/local_dry_run.py` exercises the real transform and feature
  functions in the official Glue 4.0 image before any paid job run.

## Running it

### 0. Prerequisites

Terraform >= 1.5, AWS CLI authenticated against the lab account, Docker (for
LocalStack and the local dry run), Python 3 with `pandas` and `pyarrow` for
the verify script's data-quality block.

### 1. Validate without spending anything

```bash
cd infrastructure && terraform fmt -check -recursive && cd ..
terraform -chdir=infrastructure/environments/dev validate
terraform -chdir=infrastructure/environments/local validate

# LocalStack: vpc + storage + iam (3 roles, no NAT)
make local-validate LOCAL_OUT=docs/lab2-localstack-output.txt
make local-destroy

# Glue scripts against the real sample, in the Glue 4.0 image
docker run --rm -v "$PWD:/work" -w /work amazon/aws-glue-libs:glue_libs_4.0.0_image_01 \
  spark-submit glue-scripts/local_dry_run.py --csv northstar-raw-sample.csv --out /work/.dryrun
```

### 2. Deploy (bills: NAT Gateway ~$0.045/h, Studio Domain, Glue DPU-minutes)

```bash
cd infrastructure/environments/dev
terraform init
terraform plan
terraform apply 2>&1 | tee ../../../docs/lab2-extend-output.txt   # ~15 min, the Domain is the slow part
cd ../../..
```

The apply also uploads `northstar-raw-sample.csv` to `raw/customers/` and both
job scripts to `artifacts/glue/`.

### 3. Run the pipeline end to end

```bash
bash scripts/run-lab2-pipeline.sh            # workflow: crawler -> transform -> feature-engineer
bash scripts/run-lab2-pipeline.sh --steps    # or one stage at a time
```

Manually, the same thing is:

```bash
W=$(terraform -chdir=infrastructure/environments/dev output -raw glue_workflow_name)
aws glue start-workflow-run --name "$W"
# or per stage:
aws glue start-crawler --name northstar-dev-raw-crawler
aws glue start-job-run --job-name northstar-dev-transform
aws glue start-job-run --job-name northstar-dev-feature-engineer
```

Driver output (row counts at each step) streams to the CloudWatch log group
`/aws-glue/jobs/logs-v2`. Expected on the sample: 163,255 raw rows, 3,265
dropped for null `customer_id`, 157,627 processed rows, 9,999 feature rows,
churn rate 22.0%.

### 4. Verify, then tear down

```bash
bash scripts/verify-lab2.sh | tee docs/lab2-verify-output.txt   # expects 0 failed
bash scripts/teardown-lab2.sh                                    # destroy + orphan cleanup, writes docs/lab2-destroy-output.txt
bash scripts/check-secrets.sh
```

`terraform destroy` alone is not enough here: Glue ENIs, the Studio EFS, the
SageMaker NFS security groups, S3 object versions, the `sagemaker_featurestore`
catalog database, and Feature Store lineage entities all outlive it. The
teardown script removes each in the right order and then checks the live API
for anything still billing.

## Lab 3: model development

Two systems on top of the Lab 2 data: the churn model (Track A) and a RAG
retention-offer generator (Track B). Design reasoning is in
`docs/lab3-model-design.md`; all evaluation numbers are in
`docs/lab3-evaluation-report.md`.

### Train the churn model

Training data comes from the Feature Store offline store through Athena (the
script prints the `Athena QueryExecutionId`); the only local path is the
`--local-data-path` switch for free development runs.

```bash
source .venv/Scripts/activate            # Windows Git Bash; .venv/bin/activate elsewhere
BUCKET=$(terraform -chdir=infrastructure/environments/dev output -raw s3_bucket_name)
export MLFLOW_APP_ARN=...                 # from `aws sagemaker create-mlflow-app` (App, never a Tracking Server)

# free: local CSV, no tracking, no registration
python churn_training_skeleton.py --artifacts-bucket $BUCKET --local-data-path .dryrun/features.csv

# tracked development runs (Athena + MLflow), vary a non-seed param between them
python churn_training_skeleton.py --artifacts-bucket $BUCKET --run-name xgb-baseline
python churn_training_skeleton.py --artifacts-bucket $BUCKET --run-name xgb-shallow --max-depth 3 --eta 0.05 --num-round 400
python churn_training_skeleton.py --artifacts-bucket $BUCKET --run-name xgb-plus-risk --include-risk-score

# the graded run: same config as the best dev run, registers, writes the evidence folder
python churn_training_skeleton.py --artifacts-bucket $BUCKET --run-name xgb-final \
    --max-depth 3 --eta 0.05 --num-round 400 --register \
    --output-data-dir docs/lab3-evidence 2>&1 | tee docs/lab3-evidence/train-final.log
```

Every hyperparameter and path is an argument (`python churn_training_skeleton.py -h`);
`scale_pos_weight` defaults to negatives/positives of the training split. A
SageMaker training job is optional and not used here; the script runs locally
in about ten seconds.

### Evaluate

`evaluate_model` writes `evaluation_metrics.json` (AUC, precision and recall at
the top-10% cutoff, recency-only baseline AUC, bootstrap lift CI, confusion
matrix, best iteration), `slice-evaluation.csv` (per loyalty tier at the global
cutoff, with a `too_small` flag), `confusion-matrix.png` and
`feature-importance.png` (gain) into `--output-data-dir`.

### Where artifacts land

| Artifact | Location |
|---|---|
| Athena query results | `s3://<bucket>/artifacts/athena-results/<QueryExecutionId>.csv` |
| MLflow runs and logged artifacts | MLflow App `northstar-mlflow`, experiment `northstar-churn`, artifact store `s3://<bucket>/artifacts/mlflow/` |
| Model package for registration | `s3://<bucket>/artifacts/models/churn/<run-name>/model.tar.gz` |
| Model Registry | package group `northstar-churn-models`, one `PendingManualApproval` version from the `--register` run, metrics in `CustomerMetadataProperties` |
| Local outputs | `./model/model.json`, `./output/` (both ignored by git) |

The bucket and the MLEngineer role come from Lab 1's Terraform outputs; Lab 3
creates no bucket or role of its own.

### Track B: offer generation and its evaluation

```bash
python -m rag.bedrock --selftest                      # two tiny Bedrock calls
python -m rag.pipeline --case 0 [--strategy AB] [--no-profile]   # one offer, about a cent
python -m rag.run_eval --label before --runs 2 --no-profile      # RAGAS harness, profile out of contexts
python -m rag.run_eval --label after  --runs 2                   # profile in contexts (final config)
```

`run_eval` runs the kit's `RAGEvaluator` N times, re-judges NaN rows, and writes
per-run and combined CSVs plus a summary to `evaluation_results/` (ignored); the
combined CSV is copied to `docs/lab3-evidence/rag_eval.csv`. The FAISS index is
cached under `rag/index/` (ignored) and built once. Set
`PYTHONIOENCODING=utf-8` when piping on Windows.

### Evidence collector and teardown

```bash
python scripts/collect_lab3_evidence.py --track B 2>&1 | tee docs/lab3-evidence/collect-output.txt
bash scripts/teardown-lab3.sh | tee docs/lab3-teardown-output.txt
bash scripts/teardown-lab2.sh
```

Run the collector from the venv with `python` (the `.sh` wrapper calls
`python3`, which is not the venv on Windows), after the graded training run and
before either teardown: it reads MLflow, the Registry and Athena, all of which
the Lab 2 teardown destroys. `docs/lab3-evidence/` then holds the files the
rubric names: `train-final.log`, `evaluation_metrics.json`,
`slice-evaluation.csv`, `confusion-matrix.png`, `feature-importance.png`,
`rag_eval.csv`, `rag_eval_strategies.csv`, `track-b-examples.md`, plus the
collector's exports (`account.json`, `athena-query.json`, `mlflow-app.json`,
`mlflow-runs.csv`, `model-registry.json`, `collect-output.txt`).

## Lab 4: CI/CD and testing

A push to `main` runs CodePipeline `northstar-pipeline`: Source (GitHub via
CodeConnections) -> Build (one CodeBuild project, `buildspec.yml`) -> ManualApproval.
The build's `pre_build` runs the data and feature tests against the Lab 2 bucket,
`build` upserts and runs the SageMaker Pipeline `northstar-churn-pipeline`
(spot `ml.m5.large`, our `models/churn/churn_model.py`), registers the model as
`PendingManualApproval`, then runs the model gate and fairness tests against the
real artifact. A red build registers nothing approvable; the alarm
`northstar-ci-build-failure` emails the `northstar-model-approvals` topic.
The stage mapping, promotion rule, retraining triggers and maturity assessment
are in `docs/lab4-xops-assessment.md`.

### Run the test suite locally (free)

The tests read the same three datasets CodeBuild stages into `data/`; locally
point them at the Docker dry run (`glue-scripts/local_dry_run.py`):

```bash
source .venv/Scripts/activate
export NORTHSTAR_RAW=./northstar-raw-sample.csv
export NORTHSTAR_PROCESSED=./.dryrun/processed
export NORTHSTAR_FEATURES=./.dryrun/features
pytest tests/test_data.py tests/test_features.py -v
```

Everything passes except `test_features_are_fresh` when `.dryrun/` is older than
48 hours; that is the test doing its job (re-run the dry run to clear it).
`data/feature_engineering.py` is the pandas port of the Glue feature job; the
parity tests in `tests/test_data.py` recompute every feature from `processed/`
rows on or before the cutoff and compare with what the job wrote, so the two
cannot drift apart silently. Never set `ALLOW_MISSING_DATA` or
`ALLOW_MISSING_FEATURES_MODULE` where CI can see them.

### Local training check (what the pipeline runs, free)

```bash
python models/churn/train_sagemaker.py --train-channel .dryrun/features \
    --model-dir /tmp/model --output-data-dir /tmp/out
cp /tmp/out/model_metadata.json /tmp/model/
pytest tests/test_model.py tests/test_fairness.py -v -rw \
    --model-path /tmp/model/xgboost-model --eval-metrics-path /tmp/out/evaluation_metrics.json
```

Expect AUC 0.7835, precision@10 0.7167, recall@10 0.3258, lift CI [0.0425, 0.0797]
(the Lab 3 numbers; the XGBoost 1.7 container differs in the last digits). The
`-rw` summary shows the `FAIRNESS FLAG` (Bronze vs Gold recall) and the champion
line of the regression test. To see exactly what the training container sees,
run the same command inside `python:3.8-slim` with
`pip install xgboost==1.7.6 pandas==1.5.3 'scikit-learn<1.4' pyarrow`.

### Prerequisites for the pipeline (AWS, bills while up)

1. Lab 2 stack applied (`terraform apply` in `infrastructure/environments/dev`;
   includes the Lab 4 IAM additions to `northstar-dev-MLEngineer`) and
   `scripts/run-lab2-pipeline.sh` run so `features/customers/` is < 48 h old.
2. Versioned artifacts bucket `northstar-dev-cicd-artifacts-<account>`.
3. A CodeConnections connection `northstar-github` authorised in the console.
4. `aws cloudformation deploy --template-file pipeline.yaml --stack-name northstar-cicd ...`
   with the parameters listed at the top of `pipeline.yaml`; subscribe an email
   to the `ModelApprovalTopicArn` output and confirm it.

Each push costs about $0.10-0.15 (CodeBuild SMALL minutes + a few spot
training minutes). Delete the stack before docs-only pushes.

### Lab 4 evidence (`docs/lab4-*`)

| File | What it shows |
|---|---|
| `lab4-xops-assessment.md` | stage mapping, champion-challenger rule, retraining triggers, DataOps/MLOps maturity |
| `lab4-pipeline-runs.txt` | every CodePipeline execution, CodeBuild build (phases + pytest summaries) and SageMaker Pipeline execution |
| `lab4-build-green.log` | the final green build: all four test files PASSED, champion warning, fairness flag, `Pipeline succeeded`, `Registered: arn:...` |
| `lab4-failure-demo.txt`, `lab4-build-failed.log`, `lab4-alarm-email.png` | BEFORE / AFTER FAILED RUN / AFTER REVERT snapshots, the `PRE_BUILD` failure, the alarm email |
| `lab4-model-registry.json`, `lab4-model-package.json` | Approved champion + PendingManualApproval challenger; lineage metadata on the final package |
| `lab4-mlflow-runs.txt` | the Lab 3 MLflow App runs (tracking URI = App ARN) |

## Lab 5: deployment and security

The churn model is released as a **9:1 canary on one real-time endpoint**,
`northstar-churn-prod`: variant `champion` (the Approved package now serving)
and variant `canary` (the newer Approved package), both `ml.m5.large`, with
data capture to `datacapture/` for Lab 6. Nothing is created in the console;
every resource is a file in `deployment/configs/` passed to the CLI with
`--cli-input-json`.

| File | What it is |
|---|---|
| `deployment/deploy-canary.sh` | Sequences the deployment: checks both packages are Approved and their artifacts exist, creates the two models, the endpoint config and the endpoint, then attaches scaling and the alarm |
| `deployment/configs/endpoint-config-canary.json` | Two production variants, weights 9 and 1, `DataCaptureConfig` on |
| `deployment/configs/scalable-target.json`, `scaling-policy.json` | Target tracking on `SageMakerVariantInvocationsPerInstance` = 1000, cooldowns 60 s out / 600 s in |
| `deployment/configs/rollback-alarm.json` | Rollback trigger: canary `ModelLatency` p95 > 200000 microseconds (200 ms), 3 x 60 s |
| `deployment/configs/rollback-action.sh` | Rollback action: canary weight 0, champion weight 1 |
| `deployment/configs/sample.csv` | One header-less row of the 11 `FEATURE_COLUMNS`, the payload used to invoke |

### Deploy, roll back, tear down (AWS, bills while up)

The endpoint costs **$0.23/hour from InService until it is deleted**. Rolling
back does not stop the charge. The full procedure, with the approval step and
the rollback criteria, is `docs/lab5-deployment-plan.md`.

```bash
# prerequisites: Lab 2 stack applied, features fresh, two Approved packages
bash deployment/deploy-canary.sh <champion-package-arn> <canary-package-arn>

# smoke-test one variant directly
aws sagemaker-runtime invoke-endpoint --endpoint-name northstar-churn-prod   --content-type text/csv --target-variant canary   --body fileb://deployment/configs/sample.csv out.txt && cat out.txt

bash deployment/configs/rollback-action.sh   # canary to weight 0, ~90 s
bash scripts/teardown-lab5.sh                # deletes everything; writes the gate file
```

The CI build (`buildspec.yml`, `pre_build`) now also runs a security scan,
`bandit -r models data -lll`, and stops before training on any HIGH finding.

### Lab 5 documents and evidence (`docs/lab5-*`)

| File | What it shows |
|---|---|
| `lab5-deployment-plan.md` | the seven-section runbook: strategy, checklist and approval, rollback criteria, monitoring window (48 h in production, 60 min in the lab), notifications, review, cleanup |
| `lab5-security-assessment.md` | STRIDE threat model against the three IAM roles, seven-asset data classification, privacy impact assessment with the erasure workflow |
| `lab5-deployment-output.txt` | captured while live: registry approvals, both variants and weights, scaling, alarm state, observed split, split after rollback, post-teardown counts (written during the AWS session) |
| `lab5-teardown-output.txt` | written by `scripts/teardown-lab5.sh`; six lines ending `OK` (written during the AWS session) |
| `lab5-build-security.log` | CodeBuild log of the run that registered v5: `Running security scan`, bandit summary with 0 HIGH, regression test against champion v4 |

Deployed and torn down on 2026-11-13: champion v4, canary v5, observed split
180 / 20 over 200 calls, 100 / 0 after rollback. After the Lab 2 teardown both
packages were set back to `Rejected`, because their artifacts no longer exist.

## Lab 6: monitoring and reliability

The Lab 5 endpoint is redeployed and watched at five layers on one CloudWatch
dashboard, `NorthStar-AI-Platform`. Drift is measured by **Evidently in a
SageMaker Processing Job** (`ml.t3.medium`, role `ModelMonitorExecution`) that
compares the champion's captured requests with the training set, and a
laptop-side publisher turns its result into CloudWatch metrics.

| File | What it is |
|---|---|
| `monitoring/evidently_drift.py` | Runs in the container. `DRIFT_PLAN` (3 features on PSI > 0.2, 2 on KS p-value < 0.05) and `drift_direction()`, which applies the opposite comparison to each |
| `monitoring/run_evidently_job.py` | Launches the processing job and waits for it |
| `monitoring/features.py`, `export_baseline.py` | Reproduce the training split; write the 6,999-customer, 11-feature `monitoring/baseline/baseline.csv` and upload it |
| `monitoring/invoke_traffic.py` | Sends distinct validation customers, one row per request, and counts scores >= 0.5 |
| `monitoring/publish_metrics.py` | Publishes `DriftDetected`, per-feature `FeaturePSI` / `FeatureKSPValue`, and the business metric `ChurnAlertVolume` to `NorthStar/ChurnModel` |
| `monitoring/dashboards/build_dashboard.py` | Builds the dashboard; `northstar-dashboard.json` is the export of the live one |
| `monitoring/alerts/main.tf`, `README.md` | Eight tiered alarms (2 P1, 2 P2, 3 P3, 1 P4), one SNS topic per tier, the Glue-failure EventBridge rule, and the alert specification with escalation and suppression rules |
| `monitoring/tests/` | Laptop tests for the drift direction and the publisher: `python -m pytest monitoring/tests -q` |
| `scripts/preflight-lab6.sh`, `capture-lab6.sh`, `teardown-lab6.sh` | Pre-flight checks, the two-window evidence capture, teardown |

### Run it (AWS, bills while up: endpoint $0.23/hour)

```bash
# prerequisites: Lab 2 stack applied and pipeline run, v4/v5 artifacts in S3 and Approved
bash deployment/deploy-canary.sh <champion-package-arn> <canary-package-arn>
python monitoring/export_baseline.py
python monitoring/invoke_traffic.py --n 800          # wait ~5 min for capture
bash scripts/preflight-lab6.sh
python monitoring/run_evidently_job.py --bucket <bucket> --role-arn <ModelMonitorExecution arn> \
  --endpoint northstar-churn-prod --variant champion
aws s3 cp s3://<bucket>/monitoring/reports/<job>/ monitoring/reports/ --recursive
python monitoring/publish_metrics.py
terraform -chdir=monitoring/alerts apply
python monitoring/dashboards/build_dashboard.py --put --export
bash scripts/capture-lab6.sh 1                       # read the file before going on
terraform -chdir=monitoring/alerts destroy           # before the teardown script
bash scripts/teardown-lab6.sh
bash scripts/capture-lab6.sh 2
```

### Lab 6 documents and evidence

| File | What it shows |
|---|---|
| `docs/lab6-runbook.md` | drift detection plan, four SLOs with error budgets and freeze triggers, runbooks for data drift and a latency spike, and the numbers measured in the sitting |
| `monitoring/alerts/README.md` | alert specification: tiers, escalation, thresholds, suppression rules, observer and executor roles |
| `docs/lab6-monitoring-output.txt` | twelve sections: endpoint and capture, baseline, drift job, one datapoint per layer, alarm states, dashboard, post-teardown counts |
| `monitoring/reports/drift_report.json`, `drift_violations.json` | output of the completed drift job |
| `docs/lab6-teardown-output.txt` | written by `scripts/teardown-lab6.sh`; ends `TEARDOWN COMPLETE` |
| `docs/lab6-mlflow-runs.txt` | the drift run in the `northstar-drift` MLflow experiment |

Run and torn down on 2026-11-22: 718 champion records against the 6,999-row
baseline, no drift (PSI 0.008 to 0.032, KS p-values 0.61 and 0.89), champion
p95 5,030 microseconds, all alarms `OK`. The traffic was the validation split
of the same snapshot, so a clean result is the expected one.

## Lab 7: metrics and business value

No infrastructure. Lab 7 measures what Labs 1 to 6 built: a metric pyramid for
the churn model and the offer generator, unit economics from our own measured
usage times the published rate card, an executive scorecard, a value
methodology note and a reflection. The deliverable is
`docs/lab7-value-scorecard.md`; its cost arithmetic is
`docs/lab7-cost-model.csv`.

| File | What it is |
|---|---|
| `scripts/lab7-pull-rates.py` | Pulls 31 usage types from the AWS Price List API (free) with every price dimension and its `description` |
| `scripts/lab7-pull-usage.py` | Reads our usage quantities from Cost Explorer, monthly and daily (2 requests, $0.02) |
| `scripts/lab7-cost-model.py` | Builds the cost CSV from named inputs: measured usage, pulled rates, case figures and stated assumptions |
| `scripts/lab7-check-cost-model.py` | Checks the CSV header, usage x rate on every row, the column sum against the stated total, and every dollar figure in Section 2 |
| `scripts/lab7-final-sweep.py` | Read-only sweep of every enabled region for anything still billing |

### Run it (AWS, read-only: about $0.02)

```bash
source .venv/Scripts/activate
python scripts/lab7-pull-rates.py          # free
python scripts/lab7-pull-usage.py          # 2 Cost Explorer requests
python scripts/lab7-cost-model.py          # no AWS; writes docs/lab7-cost-model.csv
python scripts/lab7-check-cost-model.py    # prints CONSISTENT
bash scripts/teardown-lab6.sh              # idempotent; overwrites docs/lab6-teardown-output.txt
python scripts/lab7-final-sweep.py         # appends to docs/lab7-teardown-output.txt
```

### Lab 7 documents and evidence

| File | What it shows |
|---|---|
| `docs/lab7-value-scorecard.md` | the five sections: metric pyramid, unit economics, executive value scorecard, value methodology note, measurement reflection |
| `docs/lab7-cost-model.csv` | 35 rows, one per cost line; the `monthly_cost_usd` column sums to the total stated in Section 2c. Rows marked `NOT ADOPTED` are priced alternatives carried at 0.00 |
| `docs/lab7-rate-card-output.txt` | the rate card as returned by the Price List API on 2026-12-01 (UTC) |
| `docs/lab7-usage-output.txt` | Cost Explorer usage quantities, September to November 2026; every line billed $0.00 |
| `docs/lab7-teardown-output.txt` | the final teardown run and the all-region sweep; ends `SWEEP CLEAN` |

Measured from our own usage: the churn model costs about $0.008 per 1,000
predictions at 2.1M customers scored daily, two thirds of it data preparation;
the whole platform is estimated at $49,565.61 a month against an $85,000
budget, 78% of it labor and most of the rest Bedrock tokens. The CDO's
18% to 14% target would need the retention offer to keep 67% of the departing
customers it reaches; about 17.3% is the supportable figure.

## Evidence

| File | What it shows |
|---|---|
| `docs/lab2-localstack-output.txt` | three roles, VPC, both subnets, no NAT on LocalStack |
| `docs/lab2-extend-output.txt` | `terraform apply` against AWS, ends `Apply complete!` |
| `docs/lab2-verify-output.txt` | `verify-lab2.sh`, 0 failed |
| `docs/lab2-destroy-output.txt` | `terraform destroy`, ends `Destroy complete!` |
| `docs/lab2-teardown-verification.txt` | live API check after teardown: nothing billable remains |
| `docs/lab2-data-contract.md` | contract for `processed/customers/` |
| `docs/lab2-data-lineage.png` (+ `.drawio`) | lineage with formats and roles on every edge |

Lab 1 evidence and the ADR live alongside them under `docs/lab1*`. Lab 3
evidence is the `docs/lab3-evidence/` folder listed above, with
`docs/lab3-evaluation-report.md`, `docs/lab3-model-design.md`,
`docs/bedrock-access-verification.txt`, `docs/lab3-teardown-output.txt` and
`notebooks/lab3-demo.ipynb`.
