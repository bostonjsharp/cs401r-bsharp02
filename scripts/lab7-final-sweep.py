"""Lab 7 teardown gate: independent, read-only sweep of every enabled region.

Counts what the handout lists: SageMaker endpoints, endpoint configs and models,
monitoring schedules, in-flight processing jobs, Application Auto Scaling targets,
CloudWatch anomaly detectors, NAT gateways and unattached Elastic IPs, plus MLflow
tracking servers. Appends the result to docs/lab7-teardown-output.txt.

    python scripts/lab7-final-sweep.py        # exit 0 = every region clean
"""
import datetime
import pathlib
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

OUT = pathlib.Path(__file__).resolve().parents[1] / "docs" / "lab7-teardown-output.txt"


def count(client, op, key, **kwargs):
    total = 0
    for page in client.get_paginator(op).paginate(**kwargs):
        total += len(page[key])
    return total


def sweep(region):
    s = boto3.session.Session(region_name=region)
    sm, cw, ec2 = s.client("sagemaker"), s.client("cloudwatch"), s.client("ec2")
    aas = s.client("application-autoscaling")
    nat = [g for page in ec2.get_paginator("describe_nat_gateways").paginate()
           for g in page["NatGateways"] if g["State"] not in ("deleted", "deleting")]
    eips = [a for a in ec2.describe_addresses()["Addresses"] if "AssociationId" not in a]
    return {
        "endpoints": count(sm, "list_endpoints", "Endpoints"),
        "endpoint_configs": count(sm, "list_endpoint_configs", "EndpointConfigs"),
        "models": count(sm, "list_models", "Models"),
        "monitoring_schedules": count(sm, "list_monitoring_schedules", "MonitoringScheduleSummaries"),
        "processing_in_progress": count(sm, "list_processing_jobs", "ProcessingJobSummaries",
                                        StatusEquals="InProgress"),
        "training_in_progress": count(sm, "list_training_jobs", "TrainingJobSummaries",
                                      StatusEquals="InProgress"),
        "mlflow_tracking_servers": count(sm, "list_mlflow_tracking_servers", "TrackingServerSummaries"),
        "scalable_targets": count(aas, "describe_scalable_targets", "ScalableTargets",
                                  ServiceNamespace="sagemaker"),
        "anomaly_detectors": count(cw, "describe_anomaly_detectors", "AnomalyDetectors"),
        "nat_gateways": len(nat),
        "unattached_eips": len(eips),
    }


def main():
    regions = sorted(r["RegionName"] for r in boto3.client("ec2", region_name="us-east-1")
                     .describe_regions()["Regions"])
    now = datetime.datetime.now(datetime.timezone.utc)
    lines = ["", f"===== Independent all-region sweep (scripts/lab7-final-sweep.py)  {now:%Y-%m-%dT%H:%M:%SZ} =====",
             f"{len(regions)} enabled regions checked; a region is listed in full only if something is left."]
    dirty = errors = 0
    for region in regions:
        try:
            found = {k: v for k, v in sweep(region).items() if v}
        except (ClientError, BotoCoreError) as exc:
            errors += 1
            lines.append(f"  ERROR {region}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        if found:
            dirty += 1
            lines.append(f"  LEFT  {region}: {found}")
        else:
            lines.append(f"  OK    {region}: 0 of everything")
    verdict = ("SWEEP CLEAN - no endpoints, configs, models, schedules, jobs, scalable targets, "
               "anomaly detectors, NAT gateways or unattached Elastic IPs in any region."
               if not dirty and not errors else
               f"SWEEP NOT CLEAN - {dirty} region(s) with resources, {errors} region(s) not checked.")
    lines += ["", verdict, ""]
    with OUT.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))
    sys.exit(1 if dirty or errors else 0)


if __name__ == "__main__":
    main()
