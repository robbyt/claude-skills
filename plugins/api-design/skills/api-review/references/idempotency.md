# Request Identification and Idempotency

Sources: [AIP-155: Request identification](https://google.aip.dev/155), [AIP-194: Automatic retry configuration](https://google.aip.dev/194), [AIP-202: Fields](https://google.aip.dev/202), [AIP-133: Standard methods: Create](https://google.aip.dev/133), [AIP-135: Standard methods: Delete](https://google.aip.dev/135), [AIP-127: HTTP and gRPC Transcoding](https://google.aip.dev/127), [AIP-203: Field behavior documentation](https://google.aip.dev/203)

A request ID is a client-supplied identifier. It lets the server detect a retried request and
process it only once. AIP-155 names idempotency as its main purpose, alongside
de-duplicating requests from parallel processes and auditing.

## Rules (AIP-155)

- APIs **may** add a `string request_id` field to request messages, including those of
  standard methods. It is optional for the API to offer one. A method without `request_id` is
  not an AIP violation.
- If a request ID is provided, it **must** guarantee idempotency.
  - On a detected duplicate, the server **should** return the response of the previous
    successful request.
  - APIs **may** choose any reasonable timeframe for honoring request IDs.
- `request_id` **must** be on the request message it applies to, and **must not** be a field
  on resources.
- Request IDs **should** be optional for the client.
- Request IDs **should** be able to be UUIDs, and the API **may** allow only UUIDs. The format
  restrictions **must** be documented.
- Request IDs that are UUIDs **must** be annotated `(google.api.field_info).format = UUID4`
  (AIP-155, AIP-202). The service **may** normalize UUID4 values to lowercase (AIP-202).
- **Stale success:** if the original success response can no longer be reproduced (e.g. the
  resource has since been updated), the method **may** return the current state instead.
  The operation is still not re-executed.

```proto
message CreateBookRequest {
  string parent = 1 [(google.api.field_behavior) = REQUIRED, ...];
  string book_id = 2 [(google.api.field_behavior) = REQUIRED];
  Book book = 3 [(google.api.field_behavior) = REQUIRED];
  // Restricted to 36 ASCII characters. A random UUID is recommended.
  // This request is only idempotent if a `request_id` is provided.
  string request_id = 4 [(google.api.field_info).format = UUID4];
}
```

AIP-203 requires a `field_behavior` on every request field. Since request IDs **should** be
optional, annotate `request_id` as `OPTIONAL`. The AIP-155 example leaves it out.

## What AIP-155 does not specify

The AIP says nothing about the following. A design should document its choice for each
(general practice, not an AIP rule):

- **Same ID, different payload.** Rejecting it is safer than replaying the stored response
  for a request the client did not send. Compare a fingerprint of the request body and fail
  with `INVALID_ARGUMENT` (or 422 in plain HTTP).
- **Duplicate arrives while the original is still running.** Return the original's
  in-progress result (for an async design, the same Operation or 202 status resource), or
  block until it finishes. Do not run it twice. If you return a conflict (409) instead,
  document that it means "retry later with the **same** request ID". It must not mean
  ABORTED's re-read-and-re-apply, because a client that then sends a new request ID
  defeats the de-duplication.
- **Original failed.** AIP-155 only addresses replaying *successful* responses.
  - **The mutation definitely did not run** (rejected before execution, or rolled back):
    don't store the failure, so the retry can run normally.
  - **The outcome is uncertain.** A 5xx or timeout can arrive *after* the side effect took
    place, for example a charge that succeeded before a later step failed. Keep the
    request ID's operation state, and reconcile it (check downstream, or finish or roll
    back the operation) before allowing re-execution. If reconciliation shows the
    mutation took effect, the retry returns that result. If it shows the mutation did
    not take effect, the retry may run it.
- **Retention window.** "Any reasonable timeframe" should be at least as long as the client
  retry horizon, and it should be documented.

## Where idempotency actually matters

| Method | Risk without a request ID |
|---|---|
| Create with a server-assigned ID | **Duplicates.** A retried create makes a second resource. This is the main case for `request_id` |
| Create with a user-specified ID (AIP-133) | Low. A retry gets `ALREADY_EXISTS`, not a duplicate. The client has to treat that as "probably mine" |
| Custom methods with external side effects (charge, send, provision) | **Repeated side effects.** Strong case for `request_id` |
| Update (PATCH with absolute values) | Effect is repeatable. A retry can overwrite an intervening write, which etags (AIP-154) prevent |
| Delete | Effect is repeatable, but a retry after success gets `NOT_FOUND`. `allow_missing` (AIP-135, **may**, client-assigned names only) makes the retry succeed |
| Get / List | None |

These are recommendations, not AIP requirements: AIP-155 makes `request_id` a **may**
everywhere.

## Retries (AIP-194)

- Clients **should** automatically retry only requests whose repeated runs would not cause
  unintended state changes, which are non-transactional and unary. A side-effecting method
  without a request ID is not in that set.
- Clients **should** retry `UNAVAILABLE`. `DEADLINE_EXCEEDED` and `CANCELLED` **should not**
  be auto-retried, because the deadline or cancellation **must** be honored. `ABORTED`
  **should** be retried at a higher level, not as the same request.
- The client reuses the same request ID for every retry of one logical operation and
  generates a new one for each new operation (general practice).

## REST / HTTP translation

- Transcoded Google-style REST (AIP-127): fields not bound to the path or body become query
  parameters. For Create (`body: "book"`) this gives `POST /v1/publishers/1/books?bookId=x&requestId=<uuid>`.
  With `body: "*"` (typical for custom methods), `requestId` is a JSON body field.
- Plain HTTP APIs (general practice, not an AIP rule): the common equivalent is an
  `Idempotency-Key` request header (IETF httpapi working-group draft
  `draft-ietf-httpapi-idempotency-key-header`; check its current status). The draft's
  conventions go beyond AIP-155: 400 if a required key is missing, 409 if the original is
  still in flight, 422 if a key is reused with a different payload. If an API follows that
  draft, do not flag those codes as non-AIP.
- POST is not idempotent by HTTP semantics, and PUT and DELETE are (RFC 9110). The HTTP
  method alone doesn't decide retry safety; the operation's effect does. Operations whose
  effect is repeatable are safe to retry without request IDs: an absolute-value PUT or
  PATCH, a DELETE of an already-removed resource, or a transition guarded by an atomic
  state check. Non-idempotent side effects (creates with server-assigned IDs, charges,
  sends) need server-side de-duplication via a request ID.

## Review checklist

- **Duplicate data or money moved (high):** a Create with server-assigned IDs, or a custom
  method with external side effects, that clients or gateways auto-retry, with no
  `request_id` or `Idempotency-Key`.
- **Broken guarantee (high):** `request_id` accepted but de-duplication is best-effort, e.g.
  per instance, lost on restart, or in a cache that evicts before the documented window
  ends. Or failures are simply not recorded, so a retry after an uncertain 5xx or timeout
  re-runs a mutation that already took effect. AIP-155 says providing one **must**
  guarantee idempotency.
- **Silent wrong replay (medium):** the same ID with a different payload returns the old
  response without an error.
- **Must violations:** `request_id` on the resource message, format undocumented, or a UUID
  request ID without the `UUID4` annotation.
- **Polish:** `request_id` not optional, missing `OPTIONAL` behavior, no documented retention
  window.

## Common mistakes

- Calling `request_id` mandatory on Create, or treating its absence as an AIP violation. It
  is **may** (AIP-155). Flag it as a risk only where duplicates are realistic.
- Saying Delete is "naturally idempotent" so retries are fine. The second call returns
  `NOT_FOUND` unless `allow_missing` is set.
- Conflating request IDs with etags. Request IDs de-duplicate retries (AIP-155). Etags reject
  stale writes (AIP-154). Neither replaces the other.
- Inventing AIP rules for key reuse with a different payload or for retention length. AIP-155
  is silent on payload mismatch and allows "any reasonable timeframe."

## Recent changes

None since 2024 that change the rules. The 2024-01-08 edit only added `book_id` to the
example. The `UUID4` annotation requirement dates from 2023-10-02, and older material leaves
it out.
