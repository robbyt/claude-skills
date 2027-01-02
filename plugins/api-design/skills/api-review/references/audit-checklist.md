# API Design Audit Checklist

Sources: the AIPs cited per item (current main of aip-dev/google.aip.dev at `b78e92a`).
Use this for a full audit of an API surface. For a focused question, go straight to the
topic reference instead.

Severity here means *consequence if shipped*, not how far the design is from Google style.
An item moves up when the API is public or has many clients, and down when every client
is first-party and deployed together. Check the input for each item before reporting it.
"No etag" is a finding only if the resource really has none.

## How to run an audit

1. Identify the stack (proto/gRPC, OpenAPI/REST, handler code), the audience (public,
   partner, internal), and the lifecycle stage (pre-freeze, live GA, pre-release).
2. Walk the sections below. For each hit, record the location, a concrete failure
   scenario, the fix, and the AIP.
3. Sort the findings into: **Fix before clients depend on it**, **Should fix**, and
   **Can add later**. Lead with a one-line verdict.
4. Note briefly what is already right, so the team knows what not to change.

## 1. Data safety and concurrency (usually fix now)

- **Lost updates on mutable resources.** The resource has no `etag` (AIP-154), or Update
  and Delete don't check it. A mismatch returns `ABORTED`/409 (AIP-154). In REST, use
  `ETag` plus `If-Match`, which conventionally fails with 412 (general practice).
- **Client-side read-modify-write of counters or balances.** Clients compute a value and
  write it back as an absolute number. Fix with a custom method (AIP-136) such as
  `:reserve` or `:adjust` that applies a delta atomically on the server. Relying on etags
  alone causes retry storms on hot records (both are general practice).
- **Non-idempotent retried mutations.** Creates, charges or state transitions that clients
  retry without a `request_id` (AIP-155). A request ID must guarantee idempotency. A
  duplicate should return the original response, or may return the current state.
  `Idempotency-Key` is the REST equivalent (general practice).
- **State changed through Update.** `state`/`status` is writable through Update or PUT.
  Make it `OUTPUT_ONLY` and move transitions into custom methods (AIP-216, AIP-136).
- **Full replacement from clients that may lag.** PUT, or `update_mask: "*"`, lets older
  clients wipe fields they don't know about (AIP-134). This is low risk when all clients
  ship together and always send the whole form.
- **Money or exact quantities as floats.** Use `google.type.Money` (AIP-213, AIP-141).
  Integer minor units or a decimal string with a currency are acceptable alternatives
  (general practice).
- **Server-owned values accepted from the client.** Prices, amounts, totals, approver IDs
  or ownership fields are taken from the request body (AIP-129, AIP-203 `OUTPUT_ONLY`).

## 2. Security and information leaks (usually fix now)

- **Existence disclosure.** The response differs between "doesn't exist" and "exists but
  forbidden". Return `PERMISSION_DENIED`/403 regardless of existence. Check authorization
  before validation (AIP-211) and before the existence check (AIP-193). If the resource
  doesn't exist, check read permission on the parent and return `NOT_FOUND` only if that
  passes (AIP-211). A uniform 404 is RFC-permitted and leak-free, but AIP-211 argues
  against it. Whichever you choose, match the body, error code and headers, not just the
  status.
- **Validation before authorization.** Validating the request first tells unauthorized
  callers what is valid (AIP-211).
- **Secrets returned in responses.** Secrets should be `INPUT_ONLY`, paired with
  `REQUIRED` or `OPTIONAL` (AIP-203). A required secret needs no output field. An optional
  one gets an `OUTPUT_ONLY` `<field>_set` boolean, or may use an `OUTPUT_ONLY`
  `obfuscated_<field>` instead (AIP-147).
- **Aggregate counts that leak data.** For example, a `total` computed over all tenants.
- **State-changing GET.** Link scanners, prefetchers and crawlers will trigger it. Custom
  methods with side effects must use POST, and GET is for retrieving data (AIP-136).
- **Authorization decided in a BFF or client** rather than by the backend or authz
  service (see `bff-architecture.md`).

## 3. Decisions that are breaking to change later (fix before v1 / freeze)

- **Resource names.** Use a `name` field in a `collection/{id}` pattern (AIP-122), with
  resource types annotated (AIP-123). Changing the pattern later is breaking (AIP-180).
- **Enums.** The zero value should be `<ENUM>_UNSPECIFIED` (AIP-126). Package-level
  values should be prefixed with the enum name, or nest a single-use enum in its message.
  (Documenting whether an enum is frozen is should-fix, not a freeze blocker.)
- **Field names and types.** Use `snake_case` and standard names (AIP-140, AIP-148).
  Name `Timestamp` fields `*_time` and use `Duration` for spans (AIP-142). Use proto3 `optional`
  where unset must differ from zero (AIP-149).
- **List without pagination.** Adding pagination later is breaking (AIP-158). Use
  `page_size` (coerced to a documented maximum), an opaque `page_token`, and
  `next_page_token`.
- **Field behavior.** Every request-message field must carry a `field_behavior`, at
  minimum `REQUIRED`, `OPTIONAL` or `OUTPUT_ONLY` (AIP-203). Adding `REQUIRED`,
  `OUTPUT_ONLY`, `INPUT_ONLY` or `IMMUTABLE` later is breaking (AIP-203). The resource's
  `etag` should not have one (AIP-154, AIP-203).
- **Long-running methods.** Work that might take a significant time (rule of thumb: 10
  seconds) should return a `google.longrunning.Operation` (AIP-151). Switching an
  existing method to return an Operation is breaking, so decide before the freeze or add
  a separate `...LongRunning` method (AIP-136). In plain REST, use a 202 plus a status
  resource (general practice).
- **Hard vs soft delete.** Switching an existing hard Delete to soft delete changes the
  behavior of Delete and Get and whether an ID can be reused (AIP-164, AIP-180).
- **Versioning plan.** The major version is in the package and path (AIP-185), the
  stability level is clear (AIP-181), and beta-blocking changes are done (AIP-205).

## 4. Client recovery and operability (should fix)

- **Error model.** Errors use `google.rpc.Status` with canonical codes, and every error
  carries an `ErrorInfo` with a stable `reason` and `domain` (AIP-193). Never return 200
  with an error body (general practice that follows from AIP-193). Avoid partial errors
  (AIP-193).
- **Retry behavior.** Use codes consistently so clients can apply AIP-194: retry
  `UNAVAILABLE`, don't auto-retry `INVALID_ARGUMENT` or `FAILED_PRECONDITION`, and retry
  `ABORTED` only at a higher level (re-read, then retry). Documenting which calls are
  retryable is general practice.
- **Recurring work** is a Job (AIP-152).
- **Partial responses.** Use a view enum (AIP-157) or a side-channel field-mask parameter.
  A `read_mask` request field is deprecated for Google APIs (AIP-157).

## 5. Can add later (additive, non-breaking)

- Filtering (AIP-160) and `order_by` (AIP-132).
- Batch methods: AIP-231 Get, 233 Create, 234 Update, 235 Delete.
- Validate-only (AIP-163).
- `allow_missing` on Update and Delete (AIP-134, AIP-135).
- Undelete and Expunge, on an API that already soft-deletes (AIP-164).
- Cross-collection reads (AIP-159).
- Revisions (AIP-162, draft).

## Don't flag these as violations

- POST with a body for a complex read whose request could exceed URL limits (AIP-136).
- An `Expunge` custom method next to soft delete (AIP-164).
- No `field_behavior` on the resource's `etag` (AIP-203).
- No `total_size` on List (it's optional, AIP-158).
- No `request_id` on methods that clients don't retry blindly (it's a "may", AIP-155).
- PUT on a first-party API where every client always sends the full resource. Mention the
  trade-off; don't block on it.

## Report shape

```markdown
**Verdict:** <one line: ship / ship after N fixes / redesign X>

### Fix before clients depend on it
1. <location> — <what goes wrong, concretely>. Fix: <snippet or shape>. (AIP-NNN)

### Should fix
...

### Can add later
...

### Already right
<one or two lines>
```
