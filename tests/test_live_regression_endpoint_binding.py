"""Regression guard for the DGAF live-runtime production endpoint binding."""

import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
LEGACY_PRODUCTION_URL = "https://dgaf-framework.vercel.app"
CANONICAL_PRODUCTION_URL = "https://dynamicgovernanceagenticformation-ndrorchestration.vercel.app"
LEGACY_COLD_START_WARNING = (
    "Audit counters are in-memory and reset on each serverless cold start. " "Wire to Vercel KV for persistence."
)
CURRENT_COLD_START_WARNING = (
    "Audit counters are in-memory and reset on each serverless cold start. "
    "Configure an admitted durable store before relying on persistent audit state."
)


def _live_steps() -> dict:
    workflow = yaml.safe_load((REPO_ROOT / ".github/workflows/regression.yml").read_text(encoding="utf-8"))
    return {step["name"]: step for step in workflow["jobs"]["live-regression"]["steps"] if "name" in step}


@pytest.mark.parametrize(
    "relative_path",
    [
        ".github/workflows/regression.yml",
        "scripts/live_regression_v17.py",
    ],
)
def test_live_regression_defaults_bind_to_canonical_production_url(relative_path: str) -> None:
    text = (REPO_ROOT / relative_path).read_text(encoding="utf-8")

    assert LEGACY_PRODUCTION_URL not in text
    assert CANONICAL_PRODUCTION_URL in text


def test_scheduled_live_regression_cannot_be_redirected_by_repository_variable() -> None:
    workflow = (REPO_ROOT / ".github/workflows/regression.yml").read_text(encoding="utf-8")

    assert "vars.DGAF_URL" not in workflow
    assert "inputs.dgaf_url" in workflow


def test_live_audit_check_does_not_require_cross_request_serverless_counter_persistence() -> None:
    audit_block = _live_steps()["Audit log check"]["run"]

    assert "turn_count" not in audit_block
    assert "d.get('status') == 'ok'" in audit_block
    assert "d.get('version') == '1.8.0'" in audit_block
    assert "accepted_warnings = {" in audit_block
    assert "d.get('_warning') in accepted_warnings" in audit_block
    assert LEGACY_COLD_START_WARNING in audit_block
    assert CURRENT_COLD_START_WARNING in audit_block
    assert "audit response contract FAIL" in audit_block


def test_live_regression_job_is_blocking() -> None:
    workflow = yaml.safe_load((REPO_ROOT / ".github/workflows/regression.yml").read_text(encoding="utf-8"))

    live_job = workflow["jobs"]["live-regression"]
    assert live_job.get("continue-on-error", False) is False


@pytest.mark.parametrize(
    ("job_status", "has_secret", "verdict"),
    [
        ("success", "false", "SKIPPED / NOT VERIFIED"),
        ("success", "true", "PASS"),
        ("failure", "true", "FAIL"),
        ("failure", "", "FAIL"),
    ],
)
def test_live_regression_summary_reports_verification_outcome(
    tmp_path: Path, job_status: str, has_secret: str, verdict: str
) -> None:
    summary = tmp_path / "summary"
    subprocess.run(
        ["bash", "-c", _live_steps()["Summarize live regression"]["run"]],
        env={"JOB_STATUS": job_status, "HAS_SECRET": has_secret, "GITHUB_STEP_SUMMARY": str(summary)},
        check=True,
    )
    assert summary.read_text(encoding="utf-8").splitlines()[-1].startswith(f"{verdict}: ")
