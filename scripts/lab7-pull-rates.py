"""Lab 7, Task 2a: pull the published rate card from the AWS Price List API.

Free and read-only. Writes docs/lab7-rate-card-output.txt: for every resource the
platform uses, the equivalent CLI command and every returned price dimension with
its `description`, unit, tier range and USD rate.

    python scripts/lab7-pull-rates.py

The pricing endpoint lives only in us-east-1 and ap-south-1. `region_name` below
selects that endpoint; the `regionCode` filter selects what is being priced.
"""
import datetime
import json
import pathlib

import boto3

PRICED_REGION = "us-east-1"
OUT = pathlib.Path(__file__).resolve().parents[1] / "docs" / "lab7-rate-card-output.txt"

# (label, service code, usagetype, why it is in the model)
ITEMS = [
    ("SageMaker Hosting ml.m5.large", "AmazonSageMaker", "USE1-Host:ml.m5.large",
     "the Lab 5/6 endpoint, 2 instances"),
    ("SageMaker Batch Transform ml.m5.large", "AmazonSageMaker", "USE1-Tsform:ml.m5.large",
     "Task 2d alternative to the 24x7 endpoint"),
    ("SageMaker Serverless Inference 2 GB", "AmazonSageMaker", "USE1-ServerlessInf:Mem-2GB",
     "Task 2d alternative considered"),
    ("SageMaker Training ml.m5.large", "AmazonSageMaker", "USE1-Train:ml.m5.large",
     "Lab 4 CI training step (on-demand rate; CI used spot)"),
    ("SageMaker Processing ml.t3.medium", "AmazonSageMaker", "USE1-Processing:ml.t3.medium",
     "Lab 6 Evidently drift job"),
    ("Feature Store read request units", "AmazonSageMaker", "USE1-FeatureStore:ReadRequestUnits",
     "one online read per prediction"),
    ("Feature Store write request units", "AmazonSageMaker", "USE1-FeatureStore:WriteRequestUnits",
     "Lab 2 ingestion"),
    ("Feature Store online storage", "AmazonSageMaker", "USE1-FeatureStore:TimedAndPITRStorage",
     "online store"),
    ("MLflow Tracking Server, Small", "AmazonSageMaker", "USE1-MLflow:TrackingServerCompute-Small",
     "the alternative we did NOT pick; Lab 3 uses the serverless MLflow App"),
    ("Glue ETL", "AWSGlue", "USE1-ETL-DPU-Hour", "Lab 2 transform + feature jobs"),
    ("Glue ETL Flex", "AWSGlue", "USE1-ETL-Flex-DPU-Hour", "cheaper execution class"),
    ("Glue Crawler", "AWSGlue", "USE1-Crawler-DPU-Hour", "Lab 2 raw crawler"),
    ("S3 Standard storage", "AmazonS3", "TimedStorage-ByteHrs", "data lake bucket"),
    ("S3 PUT/COPY/POST/LIST requests", "AmazonS3", "Requests-Tier1", "data lake bucket"),
    ("S3 GET requests", "AmazonS3", "Requests-Tier2", "data lake bucket"),
    ("CloudWatch alarm", "AmazonCloudWatch", "CW:AlarmMonitorUsage", "Lab 6: 8 alarms + rollback alarm"),
    ("CloudWatch custom metric", "AmazonCloudWatch", "CW:MetricMonitorUsage",
     "Lab 6 NorthStar/ChurnModel metrics. TIERED: read every description"),
    ("CloudWatch API requests", "AmazonCloudWatch", "CW:Requests", "GetMetricStatistics etc."),
    ("NAT Gateway hours", "AmazonEC2", "NatGateway-Hours", "Lab 1/2 VPC"),
    ("NAT Gateway data", "AmazonEC2", "NatGateway-Bytes", "Lab 1/2 VPC"),
    ("CodeBuild Linux small", "CodeBuild", "USE1-Build-Min:Linux:g1.small", "Lab 4 CI builds"),
    ("CloudWatch composite alarm", "AmazonCloudWatch", "CW:CompositeAlarmMonitorUsage",
     "Lab 6 drift-notify composite alarm"),
    ("CodePipeline action minutes", "AWSCodePipeline", "USE1-actionExecutionMinute", "Lab 4 pipeline"),
    ("KMS customer managed key", "awskms", "us-east-1-KMS-Keys", "Lab 1 bucket encryption key"),
    ("Lambda compute", "AWSLambda", "Lambda-GB-Second",
     "not built: orchestration for offer generation and the agent in the 2c estimate"),
    ("Lambda requests", "AWSLambda", "Request",
     "not built: orchestration for offer generation and the agent in the 2c estimate"),
    # Bedrock. Claude models are sold as Marketplace products under their own service code,
    # and one usagetype is shared by every model, so the `model` filter is required.
    # These are the usage types our own Cost Explorer lines show (regional, on-demand).
    ("Bedrock Claude Haiku 4.5 input tokens", "AmazonBedrockFoundationModels",
     "USE1-MP:USE1_InputTokenCount-Units", "Lab 3 Track B offer generation and RAGAS judge",
     {"model": "Claude Haiku 4.5"}),
    ("Bedrock Claude Haiku 4.5 output tokens", "AmazonBedrockFoundationModels",
     "USE1-MP:USE1_OutputTokenCount-Units", "Lab 3 Track B offer generation and RAGAS judge",
     {"model": "Claude Haiku 4.5"}),
    ("Bedrock Claude Haiku 4.5 batch input tokens", "AmazonBedrockFoundationModels",
     "USE1-MP:USE1_InputTokenCount_Batch-Units", "batch alternative for offers",
     {"model": "Claude Haiku 4.5"}),
    ("Bedrock Claude Haiku 4.5 batch output tokens", "AmazonBedrockFoundationModels",
     "USE1-MP:USE1_OutputTokenCount_Batch-Units", "batch alternative for offers",
     {"model": "Claude Haiku 4.5"}),
    ("Bedrock Titan Text Embeddings V2", "AmazonBedrock",
     "USE1-TitanEmbeddingV2-Text-input-tokens", "Lab 3 Track B retrieval index and queries"),
]


def pull(client, service, usagetype, extra=None):
    filters = [
        {"Type": "TERM_MATCH", "Field": "regionCode", "Value": PRICED_REGION},
        {"Type": "TERM_MATCH", "Field": "usagetype", "Value": usagetype},
    ]
    filters += [{"Type": "TERM_MATCH", "Field": k, "Value": v} for k, v in (extra or {}).items()]
    rows = []
    for page in client.get_paginator("get_products").paginate(ServiceCode=service, Filters=filters):
        for raw in page["PriceList"]:
            product = json.loads(raw)
            attrs = product["product"]["attributes"]
            for term in product["terms"].get("OnDemand", {}).values():
                for dim in term["priceDimensions"].values():
                    rows.append({
                        "operation": attrs.get("operation", ""),
                        "effectiveDate": term.get("effectiveDate", ""),
                        "description": dim["description"],
                        "unit": dim["unit"],
                        "beginRange": dim.get("beginRange", ""),
                        "endRange": dim.get("endRange", ""),
                        "usd": dim["pricePerUnit"].get("USD", ""),
                    })
    rows.sort(key=lambda r: (r["operation"], float(r["beginRange"] or 0)))
    return rows


def main():
    client = boto3.client("pricing", region_name="us-east-1")
    now = datetime.datetime.now(datetime.timezone.utc)
    lines = [
        "Lab 7 rate card: AWS Price List API (aws pricing get-products)",
        f"Pulled: {now:%Y-%m-%dT%H:%M:%SZ}   endpoint: us-east-1   priced region: {PRICED_REGION}",
        "Every price dimension returned is listed, including tiers we are not in.",
        "",
    ]
    missing = []
    for label, service, usagetype, why, *rest in ITEMS:
        extra = rest[0] if rest else {}
        rows = pull(client, service, usagetype, extra)
        lines.append(f"===== {label}  ({why}) =====")
        lines.append(
            f"$ aws pricing get-products --service-code {service} --region us-east-1 "
            f"--filters 'Type=TERM_MATCH,Field=regionCode,Value={PRICED_REGION}' "
            f"'Type=TERM_MATCH,Field=usagetype,Value={usagetype}'"
            + "".join(f" 'Type=TERM_MATCH,Field={k},Value={v}'" for k, v in extra.items())
        )
        if not rows:
            missing.append(label)
            lines.append("  (no product returned for this usagetype)")
        for r in rows:
            lines.append(f"  description : {r['description']}")
            lines.append(
                f"  pricePerUnit: USD {r['usd']} per {r['unit']}   "
                f"range {r['beginRange']}..{r['endRange']}   operation {r['operation'] or '-'}   "
                f"effective {r['effectiveDate'][:10]}"
            )
        lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({len(ITEMS) - len(missing)} of {len(ITEMS)} items priced)")
    for label in missing:
        print(f"  NO MATCH: {label}")


if __name__ == "__main__":
    main()
