"""Regression guard for the DGAF live-runtime production endpoint binding."""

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
    workflow = (REPO_ROOT / ".github/workflows/regression.yml").read_text(encoding="utf-8")
    audit_block = workflow.split("- name: Audit log check", 1)[1].split("- name: Notify on live-regression failure", 1)[
        0
    ]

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


def test_live_regression_skips_protected_checks_without_bypass_secret() -> None:
    workflow_text = (REPO_ROOT / ".github/workflows/regression.yml").read_text(encoding="utf-8")
    workflow = yaml.safe_load(workflow_text)

    assert "Require runtime bypass credential" not in workflow_text
    assert "Skipping protected live checks and running non-authenticated path only." in workflow_text

    steps = workflow["jobs"]["live-regression"]["steps"]
    steps_by_name = {step.get("name"): step for step in steps if "name" in step}

    assert steps_by_name["Determine runtime bypass credential availability"]["id"] == "bypass_gate"
    assert (
        steps_by_name["Skip protected live checks when bypass secret is missing"]["if"]
        == "steps.bypass_gate.outputs.has_bypass != 'true'"
    )
    for protected_step in ("Health preflight", "30-turn live regression", "Audit log check"):
        assert steps_by_name[protected_step]["if"] == "steps.bypass_gate.outputs.has_bypass == 'true'"
