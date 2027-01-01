# Change Validation and Policy Preview

Sources: [AIP-163: Change validation](https://google.aip.dev/163), [AIP-236: Policy preview](https://google.aip.dev/236), [AIP-151: Long-running operations](https://google.aip.dev/151), [AIP-128: Declarative-friendly interfaces](https://google.aip.dev/128), [AIP-127: HTTP and gRPC Transcoding](https://google.aip.dev/127), [AIP-203: Field behavior documentation](https://google.aip.dev/203)

Two patterns. **Validate-only** (AIP-163) dry-runs a single request. **Policy preview**
(AIP-236) evaluates a candidate policy against live traffic before promoting it.

## Validate-only (AIP-163)

- APIs **may** offer an option to validate a request without executing it. The option is
  defined as returning the same response (status code, headers, body) that the live request
  would have returned.
- To provide it, the method **should** include a `bool validate_only` field in the request.
- The API **must** perform permission checks and every other validation a live request would
  get. A `validate_only` request **must** fail if the server determines the live request
  would fail.
- If part of the output is infeasible to produce (e.g. an auto-generated ID), APIs **should**
  omit those fields from the validation response.
- Declarative-friendly resources (AIP-128) **must** include `validate_only` on methods that
  mutate the resource (AIP-163). AIP-128's summary list says only **should** provide change
  validation. Cite both.

```proto
message ReviewBookRequest {
  string name = 1 [...];
  int32 rating = 2;
  // If set, validate the request and preview the review, but do not post it.
  bool validate_only = 4;
}
```

AIP-203 requires a `field_behavior` on every request field. Annotate `validate_only` as
`OPTIONAL`. The AIP-163 example leaves it out.

### Validate-only on long-running methods (AIP-151)

The response to a validation request **must** be one of the following:
1. A completed `Operation` (`done=true`) with a valid, possibly empty, `response`. Its `name`
   **may** be empty, so the server keeps no state.
2. An immediate error (typically "bad request").
3. An `Operation` with `done=false` for long-running validation. Its `name` **must** be set.
   It **must** eventually finish with `done=true` and either a response or an `error`.

### REST / HTTP translation

- Transcoded REST (AIP-127): when the body is a sub-field (Create's `body: "book"`),
  `validate_only` becomes a `?validateOnly=true` query parameter. With `body: "*"` it is a
  JSON body field.
- Plain HTTP (general practice, not an AIP rule): the common equivalent is a `dryRun` query
  parameter (Kubernetes uses `?dryRun=All`). No standard HTTP header exists for this.

### What AIP-163 does not say (general practice, not AIP rules)

- **No side effects of any kind:** no quota or reservation consumed, no webhooks or events,
  no audit entry that looks like a real change.
- **Interaction with `request_id` (AIP-155):** a validation call should not consume the ID.
  Otherwise the real request with the same ID replays the validation response and never
  executes.
- **Success is not a guarantee.** State can change between the validation call and the live
  call. Document this.

## Policy preview (AIP-236)

Scope: only policy resources, meaning rules that admit or deny access (e.g. firewall
policies). Safe rollout of non-policy resources is an explicit non-goal.

**Experiment resource**
- A nested collection: `.../policies/{policy}/experiments/{experiment}`. The type **must** be
  named `<ResourceType>Experiment`.
- It **must** contain the standard top-level resource fields (such as `name` and `etag`), a
  field of the live policy's type named after that type (`firewall_policy`), and
  `preview_metadata`. The embedded policy's `name` **must** be the live policy's name.
- `map<string,string> annotations` **must** allow small amounts of arbitrary client data.
- Multiple concurrent experiments **may** be supported. A cap **may** be set and **must** be
  documented.
- Deleting the live policy **must** cascade to all experiments. To keep the experiments while
  disabling the live policy, change the live policy to a no-op instead of deleting it.

**`<ResourceType>PreviewMetadata`** **must** contain `state` (`ACTIVE`/`SUSPENDED`),
`log_prefix`, `start_time` and `stop_time`. It **may** have more fields. All of its fields
**must** be output only. It is absent until the first `startPreview`.

**Methods**
- Create, Update and Delete **must** be long-running, with `response_type` set to the
  experiment type. Get and List **must** exist.
- Create **must** support previewing a new policy, an update, and a deletion. For update and
  delete, the experiment's `policy` **must** carry the full live payload, including the name.
  A delete preview uses no-op rules.
- Update **must not** change the name inside `policy`. It **must** set `state` to `SUSPENDED`
  if it was `ACTIVE`.
- `startPreview` / `stopPreview` (`:startPreview`, `:stopPreview`; LROs) are required.
  startPreview sets `state=ACTIVE`, `start_time` and `log_prefix`. stopPreview sets
  `state=SUSPENDED` and `stop_time`.
- `commit` (**may**): it **must** copy `policy` into the live policy and delete the experiment
  atomically. On failure, the preview **must not** stop and the live policy **must not**
  change. The experiment `etag` **must** match, and a commit with no `etag` **must not**
  succeed. `parent_etag` **may** pin the live policy version. A second commit **must** return
  `NOT_FOUND` (404). Declarative clients **may** copy the policy and delete the experiment
  themselves instead of calling commit.
- Logs **must** include the evaluation results, the etags of both the experiment and the live
  policy, and **must** be preceded by the `log_prefix`.

## Review checklist

- **False confidence or security (high):** validate-only skips auth or validation steps, so
  it returns success for requests that would fail, or reveals what exists to callers without
  permission.
- **Unintended mutation (high):** validate-only has any side effect, or consumes a `request_id`.
- **Policy preview (high):** a commit without an etag is accepted, commit is not atomic, or
  live-policy delete leaves orphaned experiments.
- **Should-level gaps:** high-impact mutations (provisioning, billing, access control) have no
  validate-only option, or the validation response is not shaped like the live response.
- **Must violations:** a validate-only LRO returns `done=false` without a `name`. A
  declarative-friendly resource has no `validate_only` on mutating methods (AIP-163).

## Common mistakes

- Calling validate-only mandatory for all APIs. It is **may** (AIP-163), and a **must** only for
  declarative-friendly resources.
- Saying auto-generated fields "may" be omitted. AIP-163 says they **should** be omitted when
  infeasible.
- Attributing the three-option LRO response rule to AIP-163. It is in AIP-151.
- Applying AIP-236 experiments to non-policy resources. AIP-236 excludes them.

## Recent changes

- **2024-04-23** (AIP-151): added the three permitted response shapes for validate-only on
  LRO methods. Older guidance is silent on this.
- AIP-163 (last change 2020-10-06) and AIP-236 (2023-04-27) have not changed since.
