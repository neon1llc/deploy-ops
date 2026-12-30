# src/deploy_ops/config.py - Keep deployment authority outside contributor-controlled repositories.

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tomllib
from typing import Literal, Self

from pydantic import Field, model_validator

from .models import Cloud, Engine, Model, Slug

# Deny authority changes even when a human approves the request
BLOCKED_TYPES = [
    "aws_iam_*", "aws_organizations_*", "aws_cloudtrail*", "aws_kms_*",
    "aws_account_*", "aws_budgets_*", "aws_s3_bucket_policy", "aws_s3_account_*",
    "aws_security_group*", "aws_vpc_security_group*", "aws_network_acl*",
    "aws_guardduty*", "aws_config_*", "aws_cloudwatch_log_group",
    "aws_secretsmanager*", "aws_ssm_parameter", "aws_s3_bucket_public_access_block",
    "azuread_*", "azurerm_role_*", "azurerm_policy_*", "azurerm_*identity*",
    "azurerm_key_vault*", "azurerm_monitor_*", "azurerm_network_security*",
    "azurerm_management_*", "azurerm_subscription*", "azurerm_consumption*",
    "google_*iam*", "google_*organization*", "google_*billing*",
    "google_*service_account*", "google_*firewall*", "google_kms_*",
    "google_logging_*", "google_secret_manager*", "google_project_service*",
    "AWS::IAM::*", "AWS::Organizations::*", "AWS::CloudTrail::*", "AWS::KMS::*",
    "AWS::Account::*", "AWS::Budgets::*", "AWS::S3::BucketPolicy", "AWS::EC2::SecurityGroup*",
    "AWS::EC2::NetworkAcl*", "AWS::GuardDuty::*", "AWS::Config::*", "AWS::Logs::*",
    "AWS::SecretsManager::*", "AWS::SSM::Parameter",
    "Microsoft.Authorization/*", "Microsoft.ManagedIdentity/*", "Microsoft.KeyVault/*",
    "Microsoft.Insights/*", "Microsoft.Network/networkSecurityGroups*", "Microsoft.Billing/*",
]
PINNED_WORKFLOW = re.compile(
    r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/\.github/workflows/"
    r"[A-Za-z0-9_.-]+\.ya?ml@[0-9a-f]{40}$"
)


# Reject non-finite numbers before hashing or storing evidence
def canonical(value: object) -> str:
    """Use one JSON representation for fingerprints and audit links."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


# Bind authority to the canonical content rather than field ordering
def fingerprint(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


# Keep human approval limits and delegated limits independently bounded
class Policy(Model):
    blocked_types: list[str] = Field(default_factory=lambda: BLOCKED_TYPES.copy())
    allowed_actions: list[str] = Field(default_factory=lambda: ["create", "update", "read", "no-op"])
    auto_types: list[str] = Field(default_factory=list)
    auto_actions: list[Literal["create", "update"]] = Field(default_factory=lambda: ["create", "update"])
    max_changes: int = Field(default=5, ge=1, le=100)
    max_uses: int = Field(default=4, ge=1, le=100)
    max_total_changes: int = Field(default=12, ge=1, le=1000)
    max_monthly_delta_cents: int = Field(default=1000, ge=0, le=1000000)
    max_total_monthly_delta_cents: int = Field(default=2000, ge=0, le=1000000)
    require_cost_estimate: bool = True
    allow_delegation: bool = False

    # Prevent a delegated allowlist from expanding through wildcards
    @model_validator(mode="after")
    def exact_auto_types(self) -> Self:
        if any(re.search(r"[*?\[\]]", name) for name in self.auto_types):
            raise ValueError("Automatic resource types must be exact names, not patterns")
        if not set(self.auto_actions) <= set(self.allowed_actions):
            raise ValueError("Automatic actions must be allowed by the target policy")
        return self


# Identify the remote state object without embedding backend credentials
class StateBackend(Model):
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    key: str = Field(min_length=1, max_length=512, pattern=r"^[a-zA-Z0-9/_.-]+$")
    region: str = Field(pattern=r"^[a-z]{2}-[a-z]+-[0-9]$")


# Bind GCS state to one canonical prefix in the default workspace
class GcsBackend(Model):
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    prefix: str = Field(min_length=1, max_length=512, pattern=r"^[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_.-]+)*$")

    # Reject dot segments and aliases that can hide a different state object
    @model_validator(mode="after")
    def canonical_prefix(self) -> Self:
        if any(part in {".", ".."} for part in self.prefix.split("/")):
            raise ValueError("GCS state prefix must use canonical path segments")
        return self


# Bound the supported receipt format and freshness window
class ReceiptPolicy(Model):
    format: Literal["aws-ecs-v1", "gcp-cloud-run-v1"] = "aws-ecs-v1"
    backend: StateBackend | GcsBackend
    valid_seconds: int = Field(default=3600, ge=60, le=86400)

    # Match the native state backend to the selected public-output contract
    @model_validator(mode="after")
    def backend_matches_format(self) -> Self:
        expected = StateBackend if self.format == "aws-ecs-v1" else GcsBackend
        if not isinstance(self.backend, expected):
            raise ValueError("Receipt format requires its matching S3 or GCS backend")
        return self


# Bind a deployment target to source, execution identities and policy
class Target(Model):
    repository: str = Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    repository_id: str | None = Field(default=None, pattern=r"^[1-9][0-9]*$")
    repository_owner_id: str | None = Field(default=None, pattern=r"^[1-9][0-9]*$")
    ref: str = "refs/heads/main"
    workflow_ref: str | None = None
    environment: str = Field(min_length=1, max_length=100)
    planner_environment: str = Field(min_length=1, max_length=100)
    cloud: Cloud
    engines: list[Engine] = Field(default_factory=lambda: ["opentofu", "terraform"])
    workdir: str = "."
    delivery_digest: str | None = None
    allow_local_operator: bool = False
    local_cloud: bool = False
    local_isolated_iac: bool = False
    production: bool = False
    events: list[str] = Field(default_factory=lambda: ["workflow_dispatch", "push"])
    identity: dict[str, str]
    planner_identity: dict[str, str]
    policy: Policy = Field(default_factory=Policy)
    receipt_outputs: ReceiptPolicy | None = None
    receipt_dependencies: dict[str, Slug] = Field(default_factory=dict)
    receipt_region: str | None = Field(default=None, pattern=r"^[a-z]+-[a-z]+[0-9]+$")

    # Reject incompatible authority settings before accepting a request
    @model_validator(mode="after")
    def check_boundary(self) -> Self:
        if self.receipt_outputs or self.receipt_dependencies:
            if self.cloud not in {"aws", "gcp"}:
                raise ValueError("Infrastructure receipts require a registered AWS or GCP identity")
            if self.cloud == "aws" and not re.fullmatch(r"arn:aws:iam::[0-9]{12}:role/.+", self.identity.get("role_arn", "")):
                raise ValueError("AWS infrastructure receipts require a registered role")
            if self.cloud == "gcp" and (not self.receipt_region or not re.fullmatch(
                    r"[a-z][a-z0-9-]{4,28}[a-z0-9]", self.identity.get("project_id", ""))):
                raise ValueError("GCP receipts require an explicit region and project")
            if self.cloud == "gcp" and self.identity.get("project_id") != self.planner_identity.get("project_id"):
                raise ValueError("GCP receipt planning and execution must use the same project")
            if self.receipt_outputs:
                expected = "aws-ecs-v1" if self.cloud == "aws" else "gcp-cloud-run-v1"
                if self.receipt_outputs.format != expected:
                    raise ValueError("Receipt format differs from the registered cloud")
                allowed = {"opentofu"} if self.cloud == "aws" else {"opentofu", "terraform"}
                if not self.engines or len(set(self.engines)) != len(self.engines) or not set(self.engines) <= allowed:
                    raise ValueError("Receipt producers require supported saved-plan engines")
            if self.receipt_dependencies and self.engines != ["delivery"]:
                raise ValueError("Receipt consumers must use the delivery engine")
            if any(not re.fullmatch(r"[a-z][a-z0-9-]{0,47}", key) for key in self.receipt_dependencies):
                raise ValueError("Receipt dependencies must name workspace components")
        if self.receipt_region is not None and (self.cloud != "gcp" or not (self.receipt_outputs or self.receipt_dependencies)):
            raise ValueError("Receipt region is only valid for GCP receipt producers or consumers")
        if self.local_isolated_iac:
            if self.workflow_ref is not None or self.repository_id is not None or self.repository_owner_id is not None:
                raise ValueError("Isolated local targets must not claim GitHub repository or workflow identity")
        elif not (self.repository_id and self.repository_owner_id and self.workflow_ref
                  and PINNED_WORKFLOW.fullmatch(self.workflow_ref)):
            raise ValueError("Pin the reusable workflow and register verified GitHub repository IDs")
        path = PurePosixPath(self.workdir)
        if path.is_absolute() or ".." in path.parts or "\\" in self.workdir:
            raise ValueError("workdir must stay inside the checked-out repository")
        if self.planner_environment == self.environment:
            raise ValueError("Use separate planning and execution environments")
        # Isolated operator targets never inherit federated identity or unattended authority
        if self.local_isolated_iac:
            if (self.local_cloud or self.cloud != "gcp" or not self.allow_local_operator or self.production
                    or self.policy.allow_delegation or self.engines not in (["manifest"], ["terraform"], ["opentofu"], ["delivery"])):
                raise ValueError("Isolated IaC requires an explicit nonproduction manual GCP target")
            required = {"grant_digest", "packet_digest", "project_id", "service_account"}
            for identity in (self.identity, self.planner_identity):
                if (set(identity) != required or not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", identity["project_id"])
                        or not all(re.fullmatch(r"[0-9a-f]{64}", identity[key]) for key in ("grant_digest", "packet_digest"))
                        or not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]@" + re.escape(identity["project_id"])
                                           + r"\.iam\.gserviceaccount\.com", identity["service_account"])):
                    raise ValueError("Isolated identities require exact grant, packet, project and service account bindings")
            if any(self.identity[key] != self.planner_identity[key] for key in required - {"service_account"}):
                raise ValueError("Isolated stages must share one registered packet and project")
            if self.engines != ["manifest"] and self.identity["service_account"] == self.planner_identity["service_account"]:
                raise ValueError("Isolated planning and execution identities must differ")
            if self.engines[0] in {"terraform", "opentofu"} and not self.receipt_outputs:
                raise ValueError("Isolated native apply requires typed output receipts")
            if self.engines == ["delivery"] and (not self.receipt_dependencies or not self.delivery_digest):
                raise ValueError("Isolated application targets require registered receipt dependencies")
            return self
        # Explicit local grants never inherit federated or production authority
        if self.local_cloud:
            if (self.cloud not in {"aws", "gcp", "azure"} or not self.allow_local_operator or self.production
                    or self.policy.allow_delegation or self.engines != ["delivery"]
                    or self.receipt_outputs or self.receipt_dependencies
                    or not re.fullmatch(r"[0-9a-f]{64}", self.delivery_digest or "")
                    or set(self.identity) != {"grant_digest", "provider"}
                    or self.identity != self.planner_identity
                    or self.identity["provider"] != self.cloud
                    or not re.fullmatch(r"[0-9a-f]{64}", self.identity["grant_digest"])):
                raise ValueError("Local cloud targets need an explicit nonproduction manual delivery grant")
            return self
        required = {
            "local": set(),
            "aws": {"role_arn", "region"},
            "azure": {"client_id", "tenant_id", "subscription_id"},
            "gcp": {"workload_identity_provider", "service_account", "project_id"},
        }[self.cloud]
        for identity in (self.identity, self.planner_identity):
            if set(identity) != required or any(not value for value in identity.values()):
                raise ValueError(f"{self.cloud} identities need exactly {sorted(required)}")
            if any("\n" in value or "\r" in value for value in identity.values()):
                raise ValueError("Cloud identity values cannot contain line breaks")
        if "delivery" in self.engines and (not self.delivery_digest or not re.fullmatch(r"[0-9a-f]{64}", self.delivery_digest)):
            raise ValueError("Delivery targets need an administrator-approved workspace digest")
        if self.allow_local_operator and self.cloud != "local":
            raise ValueError("Local operator mode cannot authorize cloud access")
        if self.cloud == "local":
            if self.production and self.policy.allow_delegation:
                raise ValueError("Production cannot enable delegation")
            return self
        principal = {"aws": "role_arn", "azure": "client_id", "gcp": "service_account"}[self.cloud]
        if self.identity[principal] == self.planner_identity[principal]:
            raise ValueError("Planning and execution must use different cloud identities")
        if self.production and self.policy.allow_delegation:
            raise ValueError("Production targets cannot enable unattended delegation in this release")
        return self

    # Preserve approval identity when optional receipt support is unused
    @property
    def digest(self) -> str:
        value = self.model_dump()
        # Preserve existing AWS and nonreceipt policy identities when GCP scope is absent
        if self.receipt_region is None:
            value.pop("receipt_region")
        if not self.local_cloud:
            value.pop("local_cloud")
        if not self.local_isolated_iac:
            value.pop("local_isolated_iac")
        # Optional receipts must not invalidate existing nonreceipt approvals and grants
        if not self.receipt_outputs and not self.receipt_dependencies:
            value.pop("receipt_outputs")
            value.pop("receipt_dependencies")
        return fingerprint(value)


# Keep approver mapping in operator-owned configuration
class SlackConfig(Model):
    team_id: str = ""
    app_id: str = ""
    channel_id: str = ""
    # Map Slack members to GitHub numeric IDs to prevent self-approval
    approvers: dict[str, str] = Field(default_factory=dict)


# Bound service behavior independently of repository input
class Settings(Model):
    audience: str = "deploy-ops"
    database: str = ".state/deploy_ops.db"
    allowed_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost", "testserver"])
    request_seconds: int = Field(default=3600, ge=60, le=86400)
    approval_seconds: int = Field(default=1800, ge=60, le=7200)
    execution_seconds: int = Field(default=900, ge=30, le=900)
    delegation_hours: int = Field(default=8, ge=1, le=12)
    max_body_bytes: int = Field(default=2000000, ge=1024, le=10000000)
    targets: dict[str, Target]
    slack: SlackConfig = Field(default_factory=SlackConfig)

    # Require each receipt dependency to name an actual producer
    @model_validator(mode="after")
    def validate_targets(self) -> Self:
        if not self.targets or any(not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", key) for key in self.targets):
            raise ValueError("Configure at least one target with a lowercase slug")
        for name, target in self.targets.items():
            for producer in target.receipt_dependencies.values():
                if producer == name or producer not in self.targets or not self.targets[producer].receipt_outputs:
                    raise ValueError("Receipt dependencies must name a registered infrastructure producer")
        return self


# Resolve relative state paths against the configuration's own directory
def load(path: Path) -> Settings:
    """Resolve state storage relative to the controller configuration, not its caller."""
    settings = Settings.model_validate(tomllib.loads(path.read_text()))
    database = Path(settings.database)
    if not database.is_absolute():
        settings.database = str((path.resolve().parent / database).resolve())
    return settings
