# DeployOps

**Archived December 29, 2026 · last release 0.15.1, a local developer preview · by neon1 LLC**

> **This repository is archived and gets no more changes, including security fixes.** The code stays public under [Apache-2.0](LICENSE).
>
> **Why:** neon1 deploys its own systems with GitHub Actions, Terraform, and a short script. DeployOps never took over that job, and keeping a second deploy tool current wasn't worth the work.
>
> **What still holds up**, checked before archiving against local containers and a local stand-in for AWS, not a live account:
>
> - An approval covers one exact artifact. A source changed after approval was refused, and so was a used approval.
> - The demo and Docker Compose releases ran end to end.
> - Two ideas are worth copying: refusing Terraform plans that run provisioner commands, and keeping one record per release.
>
> **Known faults, not fixed:**
>
> - A Terraform release fails when the provider files pass 100 MB, as the AWS provider's do, because they're counted as source.
> - Terraform and Docker Compose releases have no rollback command.
> - On a machine with no readable MAC address, recovery of interrupted work is blocked, and 10 of the 1,027 tests fail.
>
> The rest of this page describes 0.15.1 as it was released.

DeployOps deploys infrastructure and applications from separate repositories. You pick an environment, review the exact changes, and track the result through one CLI, a local browser console, and an audit history. Each approval covers one exact artifact, so a changed artifact or workspace can't reuse it.

It's for developers who want reviewed, approved releases on their own machine. [Where it fits](docs/adoption-fit.md) compares it with GitHub Actions, Argo CD, and Atlantis.

Needs Python 3.11 or later on Linux or macOS.

Install with [pipx](https://pipx.pypa.io), then run the demo:

```bash
pipx install git+https://github.com/neon1llc/deploy-ops.git@v0.15.1
deploy-ops demo ./deploy-ops-demo
```

To work on the source, see [Development](docs/development.md).

The demo builds, deploys, promotes, and HTTP-checks a real local application, with no cloud account.

## Docs

- **Start:** [Where it fits](docs/adoption-fit.md), [Setup](docs/setup.md), [Workflows](docs/workflows.md)
- **Deliver:** [Native infrastructure](docs/native-infrastructure.md), [Cloud Run](docs/cloud-run.md), [Kubernetes](docs/kubernetes.md), [Local Docker](docs/local-docker.md), [Local serving](docs/local-serving.md), [Local blue-green](docs/local-rollouts.md), [Static previews](docs/previews.md), [Infrastructure receipts](docs/infrastructure-receipts.md), [Isolated GCP](docs/isolated-gcp.md)
- **Inspect and recover:** [Source captures](docs/source-captures.md), [Portable inspection](docs/inspection.md), [Artifact observations](docs/artifact-observations.md), [File signatures](docs/file-signatures.md), [Private backups](docs/backups.md), [Save recovery](docs/save-recovery.md), [Local incidents](docs/incidents.md), [Paging](docs/paging.md)
- **Reference:** [Configuration](docs/configuration.md), [Architecture](docs/architecture.md), [Capabilities](docs/capabilities.md), [Support matrix](docs/support-matrix.md), [v1.0.0 exit criteria](docs/v1-readiness.md), [Verification](docs/verification.md), [Security](SECURITY.md), [Research](docs/research/prior-art.md), [Roadmap](docs/roadmap.md), [Development](docs/development.md)

## Status

The local path runs end to end. Cloud support is partial.

| Target | What has run |
|---|---|
| Local | Build, deploy, app-only release, promotion, and HTTP check, plus Docker Compose and a kind Kubernetes cluster |
| AWS | CloudFormation create, update, and owned deletion of a private S3 bucket, and delivery to an existing ECS Fargate service |
| Azure | Bicep and ARM provisioning, and a Container Apps image update with revision health and logs |
| GCP | Command fixtures and offline validation |

The [support matrix](docs/support-matrix.md) lists exact versions, regions, and limits.

Licensed under [Apache-2.0](LICENSE), with [attribution notices](NOTICE). See [licensing](docs/licensing.md).
