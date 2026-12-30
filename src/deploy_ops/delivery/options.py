# delivery/options.py - Describe reviewed adapter settings once for files, CLI and forms.


from pathlib import Path
import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


# Preserve only public deployment inputs in workspace documents
class PublicOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Bind raw templates to their native account and stack lifecycle
class CloudFormationOptions(PublicOptions):
    # Stack identity and template selection are required before preview
    account_id: str = Field(min_length=1, description="Expected AWS account ID")
    region: str = Field(min_length=1)
    stack_name: str = Field(min_length=1)
    template: str = Field(min_length=1, description="Repository-relative JSON or YAML template")
    operation: Literal["deploy", "destroy"] = "deploy"

    # Access-sensitive provider choices are explicit public references
    profile: str = ""
    principal_arn: str = ""
    role_arn: str = ""
    parameters: dict[str, str | int | bool] = Field(default_factory=dict)
    tags: dict[str, str] = Field(default_factory=dict)
    capabilities: list[Literal["CAPABILITY_IAM", "CAPABILITY_NAMED_IAM"]] = Field(default_factory=list)


# Consume a frozen assembly without running CDK application source
class CdkOptions(PublicOptions):
    # A selected assembly stack must match the configured deployment target
    account_id: str = Field(min_length=1)
    region: str = Field(min_length=1)
    stack_name: str = Field(min_length=1)
    assembly: str = Field(min_length=1, description="Repository-relative frozen cloud assembly directory")
    stack_artifact: str = Field(min_length=1, description="Stack artifact ID from manifest.json")

    # Publication destinations do not grant bootstrap or role creation
    asset_bucket: str = ""
    asset_prefix: str = ""
    operation: Literal["deploy", "destroy"] = "deploy"
    profile: str = ""
    principal_arn: str = ""
    role_arn: str = ""
    parameters: dict[str, str | int | bool] = Field(default_factory=dict)
    tags: dict[str, str] = Field(default_factory=dict)
    capabilities: list[Literal["CAPABILITY_IAM", "CAPABILITY_NAMED_IAM"]] = Field(default_factory=list)


# ARM what-if is a prediction and only incremental resource-group deployment is supported
class ArmOptions(PublicOptions):
    # An existing resource group is the only supported deployment scope
    subscription_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    resource_group: str = Field(min_length=1)
    template: str = Field(min_length=1, description="Repository-relative frozen JSON template")

    # Public parameters and deliberate incremental mode remain reviewable
    parameters: dict[str, str | int | bool] = Field(default_factory=dict)
    deployment_name: str = "deploy-ops"
    mode: Literal["Incremental"] = "Incremental"
    operation: Literal["deploy"] = "deploy"


# Adapters share a form only when their native inputs have the same meaning
MODELS = {"cloudformation": CloudFormationOptions, "cdk": CdkOptions, "arm": ArmOptions, "bicep": ArmOptions}


# Share literal target grammar with the native adapter while allowing whole authored references
CLOUD_RUN_PROJECT = r"[a-z][a-z0-9-]{4,61}[a-z0-9]|[0-9]{6,20}"
CLOUD_RUN_REGION = r"[a-z]+-[a-z]+[0-9]"
CLOUD_RUN_SERVICE = r"[a-z][a-z0-9-]{0,47}[a-z0-9]|[a-z]"
IMMUTABLE_IMAGE = r"[^\s]+@sha256:[0-9a-f]{64}"
PUBLIC_REFERENCE = r"\$\{(?:env\.[^{}]+|outputs\.[^{}.]+\.[^{}.]+)\}"


# Describe existing application inputs without admitting infrastructure creation or credential fields
class CloudRunOptions(PublicOptions):
    project_id: str = Field(pattern=rf"^(?:{CLOUD_RUN_PROJECT}|{PUBLIC_REFERENCE})$", title="GCP project",
        description="Existing project ID/number or a whole environment/dependency output reference")
    region: str = Field(pattern=rf"^(?:{CLOUD_RUN_REGION}|{PUBLIC_REFERENCE})$", title="Cloud Run region")
    name: str = Field(pattern=rf"^(?:{CLOUD_RUN_SERVICE}|{PUBLIC_REFERENCE})$", title="Cloud Run service",
        description="Existing service name; native preparation also checks revision suffix space")
    image: str = Field(default="", pattern=rf"^(?:|{IMMUTABLE_IMAGE}|{PUBLIC_REFERENCE})$", title="Immutable image",
        description="Image@sha256 digest or whole reference. Omit when selecting an image at release preparation; Image repository constrains that selection.")
    image_repository: str = Field(default="", title="Image repository",
        description="Public registry repository or whole dependency output reference used to constrain a separately supplied release image")


# Form ownership includes application settings without changing infrastructure validation or old workspace contracts
APPLICATION_MODELS = {"cloud-run": CloudRunOptions}
FORM_MODELS = {**MODELS, **APPLICATION_MODELS}


# Describe guided local inputs separately from native cloud provider assumptions
class DirectoryOptions(PublicOptions):
    name: str = Field(pattern=r"^(?:[a-z][a-z0-9-]{0,47}|\$\{(?:env\.[^{}]+|outputs\.[^{}.]+\.[^{}.]+)\})$", title="Resource name")


# Check local paths once without resolving deployment outputs
def relative_path(value: str) -> None:
    if re.fullmatch(r"\$\{(?:env\.[^{}]+|outputs\.[^{}.]+\.[^{}.]+)\}", value):
        return
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value or "\x00" in value or "${" in value:
        raise ValueError("Local paths must stay inside their source or deployment root")


# Keep artifact and target paths reviewable without resolving deployment outputs
class StaticOptions(PublicOptions):
    directory: str = Field(default=".", title="Artifact directory", description="Path inside the component source")
    destination: str = Field(default="", title="Destination", description="Deployment-relative path or whole dependency output reference; omit for the component default")
    activation: Literal['direct', 'separate'] = Field(default='direct', title='Activation',
        description='Direct activates during deployment. Separate stages a candidate for readiness and a fresh manual route-switch approval.')


    # References remain complete values and are checked against the workspace by the caller
    @model_validator(mode="after")
    def paths(self) -> Self:
        for value in (self.directory, self.destination):
            relative_path(value)
        return self


# Describe only the existing native Compose adapter inputs; rendering remains Docker's job
class ComposeOptions(PublicOptions):
    file: str = Field(min_length=1, title="Compose file", description="Compose file inside the component source; native rendering and image/security checks happen during preparation")
    project: str = Field(default="", pattern=r"^[a-z0-9][a-z0-9_-]*$", title="Compose project",
        description="Lowercase letters, digits, dashes and underscores; omit to use environment-component",
        json_schema_extra={"default_description": "environment-component"})


    # An omitted project uses the adapter's derived name; an authored empty name is invalid
    @model_validator(mode="after")
    def paths(self) -> Self:
        relative_path(self.file)
        return self


# These forms do not join MODELS, whose consumers enforce native cloud constraints
LOCAL_MODELS = {"directory": DirectoryOptions, "static": StaticOptions, "compose": ComposeOptions}


# Supply defaults to forms while keeping omitted values out of saved TOML
def form(adapter: str, values: dict) -> dict:
    model = FORM_MODELS.get(adapter)
    if model is None:
        return {}
    schema = model.model_json_schema()
    # Preserve unexposed historical application options in TOML rather than copying them into public forms
    selected = {key: value for key, value in values.items() if key in model.model_fields} if adapter in APPLICATION_MODELS else values
    return {"fields": schema["properties"], "required": schema.get("required", []),
            "values": model.model_validate(selected).model_dump()}
