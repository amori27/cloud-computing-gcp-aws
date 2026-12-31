import json
import subprocess
from unittest.mock import patch

import pytest

from src.deployer import CloudDeployer, deploy_gcp_function, deploy_lambda_function
from src.utils import (
    calculate_cloud_cost,
    format_cloudwatch_log,
    generate_vm_config,
    get_gcp_storage_url,
    get_s3_url,
    parse_gcp_service_account,
)


def completed(returncode=0, stdout="ok", stderr=""):
    return subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=stdout, stderr=stderr
    )


def test_provider_validation():
    assert CloudDeployer("GCP").provider == "gcp"
    with pytest.raises(ValueError):
        CloudDeployer("azure")


@patch("src.deployer.subprocess.run", return_value=completed())
def test_run_terraform_builds_command(run):
    CloudDeployer().plan("infra", var_file="vars/dev.tfvars")
    cmd = run.call_args.args[0]
    assert cmd == [
        "terraform",
        "-chdir=infra",
        "plan",
        "-out=tfplan",
        "-var-file=vars/dev.tfvars",
    ]


@patch("src.deployer.subprocess.run", return_value=completed())
def test_deploy_infrastructure_runs_init_plan_apply(run):
    result = CloudDeployer("aws").deploy_infrastructure("dev")

    commands = [call.args[0] for call in run.call_args_list]
    assert [c[2] for c in commands] == ["init", "plan", "apply"]
    assert all(c[1] == "-chdir=terraform/aws" for c in commands)
    assert commands[1][-2:] == ["-var", "environment=dev"]
    assert commands[2][-2:] == ["-auto-approve", "tfplan"]
    assert result["success"]


@patch("src.deployer.subprocess.run", return_value=completed())
def test_deploy_infrastructure_prefers_existing_var_file(run, tmp_path):
    (tmp_path / "vars").mkdir()
    (tmp_path / "vars" / "prod.tfvars").write_text('environment = "prod"\n')

    CloudDeployer("gcp").deploy_infrastructure("prod", tf_dir=str(tmp_path))

    plan_cmd = run.call_args_list[1].args[0]
    assert plan_cmd[-1] == "-var-file=vars/prod.tfvars"


@patch(
    "src.deployer.subprocess.run", return_value=completed(returncode=1, stderr="boom")
)
def test_deploy_infrastructure_stops_on_failed_init(run):
    result = CloudDeployer().deploy_infrastructure("dev")
    assert run.call_count == 1
    assert result == {"success": False, "output": "ok", "error": "boom"}


@patch("src.deployer.subprocess.run", return_value=completed())
def test_destroy_auto_approve(run):
    CloudDeployer().destroy("infra")
    assert run.call_args.args[0][-2:] == ["destroy", "-auto-approve"]


@patch("src.deployer.subprocess.run", return_value=completed())
def test_function_deployments(run):
    deploy_gcp_function("proj", "handler")
    gcp_cmd = run.call_args.args[0]
    assert gcp_cmd[:4] == ["gcloud", "functions", "deploy", "handler"]
    assert "--project=proj" in gcp_cmd

    deploy_lambda_function("fn", "build/fn.zip", "arn:aws:iam::123:role/x")
    assert run.call_args.args[0][-1] == "fileb://build/fn.zip"


def test_storage_urls():
    assert get_gcp_storage_url("bucket", "a/b.txt") == "gs://bucket/a/b.txt"
    assert (
        get_s3_url("bucket", "k", "eu-west-1")
        == "https://bucket.s3.eu-west-1.amazonaws.com/k"
    )


def test_cloudwatch_and_vm_config():
    assert format_cloudwatch_log("s", "msg")["logStreamName"] == "s"
    vm = generate_vm_config("vm-1", "e2-medium", "us-central1-a", disk_size=50)
    assert vm["disk"]["size_gb"] == 50
    assert vm["zone"] == "us-central1-a"


def test_parse_gcp_service_account_omits_private_key(tmp_path):
    path = tmp_path / "sa.json"
    path.write_text(
        json.dumps(
            {
                "type": "service_account",
                "project_id": "proj",
                "private_key_id": "kid",
                "private_key": "secret",
                "client_email": "sa@proj.iam.gserviceaccount.com",
            }
        )
    )
    parsed = parse_gcp_service_account(str(path))
    assert parsed["project_id"] == "proj"
    assert "private_key" not in parsed


@pytest.mark.parametrize(
    ("machine_type", "hourly"),
    [("t3.micro", 0.05), ("t3.large", 0.1), ("m5.xlarge", 0.2), ("m5.2xlarge", 0.2)],
)
def test_calculate_cloud_cost(machine_type, hourly):
    cost = calculate_cloud_cost(2, machine_type, hours_per_month=100)
    assert cost["compute_cost"] == pytest.approx(2 * hourly * 100)
    assert cost["total_cost"] == pytest.approx(
        cost["compute_cost"] + cost["storage_cost"] + cost["network_cost"]
    )
