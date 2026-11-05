# Workflows

## Separate infrastructure and application delivery

```mermaid
sequenceDiagram
  actor Operator
  participant Infra as Infrastructure repository
  participant App as Application repository
  participant Ops as DeployOps
  participant Gate as Authority
  participant Target as Environment
  Operator->>Ops: Run selected environment
  Ops->>Infra: Freeze source and prepare infrastructure
  Ops->>Gate: Request exact artifact authority
  Gate-->>Operator: Review required change
  Operator->>Gate: Approve current digest
  Ops->>Target: Deploy infrastructure
  Target-->>Ops: Public output receipt
  Ops->>App: Freeze source, check, build
  Ops->>Gate: Request app change authority
  Gate-->>Ops: Approve or match bounded grant
  Ops->>Target: Deploy immutable app artifact
  Ops->>Target: Verify requested result
  Ops-->>Operator: Record release and notification event
```

This complete sequence is exercised locally. The cloud IaC path currently uses the separate gate workflow.
Do not collapse cloud planning, arbitrary source builds, and writer credentials into one job.

## Review and delegation

`deploy-ops run development` pauses at an exact request. Approve its displayed digest, then resume.
A changed artifact, source snapshot, target policy, or workspace cannot reuse that approval.

```bash
deploy-ops delegate development --hours 2 --uses 2
deploy-ops run development
```

The local command grants each component a separate allowance. Only known non-production local directory
and static changes qualify by default. Unknown operations still wait. Use the gate's operator command to
manage remote grants for specific targets. There is no global "approve everything" mode.

A grant can stop new claims and supervised local processes. It cannot unissue a bearer cloud token,
undo an accepted provider request, or guarantee a hard spending ceiling. See [security](../SECURITY.md).

## Promote without rebuilding

```bash
deploy-ops run staging --component foundation
# Approve and resume that infrastructure release first.
deploy-ops promote SOURCE_RELEASE_ID staging --component web
# Review the staging request, then approve and resume it.
```

`promote_from` defines allowed environment transitions. Promotion uses the source release's successful
artifact and records its origin. The workspace contract must still match. The destination's dependency
receipt must exist. Infrastructure is not silently cloned across clouds.

To restore a previously successful artifact within the same environment:

```bash
deploy-ops rollback PREVIOUS_RELEASE_ID development --component web
```

Rollback creates a new reviewed release. It is not an inverse infrastructure plan or a database restore.
Schema migrations and external side effects require a separate recovery plan.

## Interrupted work

Cancel a waiting release with `deploy-ops cancel RELEASE_ID`. Cancellation during a running command
requests termination, but provider-side activity may continue. The target stays uncertain and blocked.
Stop the worker, inspect the actual target, and reconcile it explicitly:

```bash
deploy-ops recover RELEASE_ID --note "Inspected the target. Recorded the provider revision and confirmed its state."
```

Do not reuse that sentence as evidence without actually inspecting the target. Start a fresh release after
reconciliation. The tool never guesses that a failed command had no effects.
If controller inspection already resolved the request as failed while delivery still shows waiting,
cancel the release to close that tracking record. Cancellation preserves the controller's final decision.

The console's release inspector shows command outcomes in execution order. The same records are
available through `deploy-ops events RELEASE_ID`: tool, component, local exit code when known, and
elapsed milliseconds. An interrupted command has no confirmed exit code at the interruption point;
inspect its target before retrying. A `not-started` result means the local process could not launch.
Older records show duration unavailable. These process results do not establish provider health or rollback.

For Container Apps, `deploy-ops provider inspect RELEASE_ID COMPONENT` reads the exact app and
revision recorded before its update. It checks the immutable image, container, template hash, health
and Single-mode activation without replaying the update. A missing or unreadable revision remains
unknown; provider readback does not itself clear release uncertainty. Configuration and environment
values are represented by hashes in the operation record. Same-image delivery makes no update call
and verifies the existing revision as a no-op.

Template comparison accounts for the revision API omitting the suffix, default scaling intervals and
CPU-derived default ephemeral storage. The exact revision resource name binds the suffix separately.
Nondefault scaling, resource limits, environment values, commands, probes and unknown fields remain
part of the comparison; missing evidence for a nondefault setting is refused. Azure documents the
[scaling defaults](https://learn.microsoft.com/en-us/azure/container-apps/scale-app) and
[ephemeral storage allowances](https://learn.microsoft.com/en-us/azure/container-apps/storage-mounts).

The adapter uses a release-specific revision suffix. Azure [rejects conflicting suffixes](https://learn.microsoft.com/en-us/azure/container-apps/azure-resource-manager-api-spec#propertiestemplate);
this is not an idempotency guarantee. DeployOps never repeats the update command after recording an
attempt. The native last-read/write interval is not atomic, and an external concurrent change can still
race the update. Recovery and no-op behavior have local command-fixture coverage; they are not yet
qualified by a live recovery exercise.

## Inspect command output failures

Local delivery commands share a 10 MB raw-byte budget across stdout and private diagnostics. The runner
checks actual private-file extents while a child runs and again after it exits. An exit code of zero
can still have an unusable result when that combined output exceeds the policy. Inspect the recorded
command outcome and target before retrying: the command may already have changed files or a provider.
No automatic replay or rollback follows an output-policy failure.

CLI status/events and console release details retain the failure and observed exit code separately.
Private diagnostics stay out of ordinary events. Successful captured machine output keeps its existing
replacement decoding, while raw bytes determine the budget. Displayed stdout is redacted before its
bounded tail is selected. This observation limit does not reserve disk capacity or prevent every
between-check output burst.

## Notify and page

Entering approval wait records one event with the exact component/request ID and digest. Repeated
bounded waits or resume observations of that same pending request still recheck authority, but do
not create another decision-needed event or notification obligation. A new pending component/request
gets its own event. Worker start/stop evidence remains separate. If cancellation settles while an
already-waiting CLI sleeps, the waiter reports the cancelled record without execution. A direct
resume of a terminal release still refuses.

Events are saved before notification delivery. Send the outbox from a trusted scheduled worker or after a run:

```bash
export DEPLOY_OPS_NOTIFY_URL='https://your-approved-receiver.example/events'
deploy-ops notify
```

Use `--kind slack` for an incoming Slack webhook or `--kind ntfy` for a topic endpoint. JSON webhooks can
be signed with `DEPLOY_OPS_NOTIFY_SECRET`. Optional receiver authentication uses `DEPLOY_OPS_NOTIFY_TOKEN`.
Receivers should deduplicate the `Idempotency-Key`. Delivery is at least once with at most ten attempts.
Retries are triggered by another flush, not an undisclosed daemon.

Keep event payloads small. They contain release IDs and event names, not source code, cloud tokens, or
raw plans. Slack interactive approvals remain in the separate authority service. Paging escalation and
on-call schedules belong to an external incident system until a tested adapter is added.

## Observe local drift

After a successful local deployment, compare the deployed files with reviewed evidence:

```bash
deploy-ops observe RELEASE_ID
```

The console offers **Inspect deployed files** in release detail and retains observations in event history.
The result includes observation time, component findings and expected/observed digests. It records an audit
event without changing deployed files, approvals or the original release outcome.

Static observations compare the selected release's retained files and the current activation pointer.
A later successful activation is shown as `superseded`, while corruption of the older artifact still reports
`drifted`. Activation order comes from successful execution events, not release creation order. Directory
observations compare only `resource.json`; nested app deployments are separate components.

`matching` means the inspected file scope matched at that time. `drifted` identifies missing or different
recorded data. `unknown` means evidence is unreadable, unsafe, changing or blocked by unresolved local
execution. Other adapters report `unsupported`. File permissions, empty-directory changes, application
health, cloud state and container runtimes are outside this observation contract.

No repair runs automatically. Inspect a drifted or unknown target and prepare a new exact change only after
understanding what happened. A matching observation is not a filesystem snapshot or protection against a
malicious process running as the same OS user.

## Temporary private cache outcomes

Each component can retain a separate `private_cache_cleanup` observation for its runtime `home` and
`build-home`. Read it with `deploy-ops status RELEASE_ID`, the release API, or the console's native
**Temporary private cache cleanup** disclosure. A warning appears only for unverified or failed
cleanup/recording; confirmed removal stays quiet. The primary deployment or provider-readback result
is separate. Cache recording merges only its metadata into the current record; it cannot replace
newer primary state or outputs. Readback/discard eligibility is checked after native lock ownership. A cache warning does not turn a confirmed success into a reason to replay deployment.

`removed` means the selected private directory was removed and its location checked absent;
`absent` means it was absent at inspection. `failed` means native removal failed, and `unverified`
means supported ownership/path/removal evidence was unavailable. Categories are fixed to the two
operation-owned homes, not source, artifacts, application data, external grants or user credentials.
No cache contents, sensitive paths or raw exceptions enter the observation. Metadata is published as
pending before cache use, so unavailable final recording cannot leave an older clean observation
looking current. Immediate command/readback results disclose an unverified recording separately.

Inspect a warning through the original local operator after checking that the operation's worker
has stopped. This feature adds no cleanup retry, automatic janitor, permission override, deployment
replay, credential rotation or provider rollback. Existing worker exclusion remains mandatory. Unknown cache-shaped folders on unvisited components
are not adopted or deleted. Existing unrecorded or replaced runtime-home entries refuse use without
permission repair; preserve them for the original operator.
Removal uses no-follow directory descriptors and the platform's symlink-resistant native removal;
unsupported platforms retain an unverified result rather than taking a weaker fallback. The two
fixed categories bound scope, not recursive removal time or filesystem capacity. Absence/removal
does not prove secure erasure, memory clearing or token revocation; interrupted/power-loss cleanup
is not guaranteed.
