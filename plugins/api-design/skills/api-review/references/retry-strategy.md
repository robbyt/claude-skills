# Retry Strategy

Sources: [AIP-194: Automatic retry configuration](https://google.aip.dev/194). Related: [AIP-4221: Client-side retry](https://google.aip.dev/client-libraries/4221), [AIP-155: Request identification](https://google.aip.dev/155), [AIP-154: Resource freshness validation](https://google.aip.dev/154)

AIP-194 covers which requests and codes a client should retry **automatically**. It does not cover client streaming or bidi streaming, and it says nothing about backoff. Backoff and client-library mechanics are in AIP-4221.

## Which requests (AIP-194)

- Clients **should** automatically retry requests that are **all three** of: safe to repeat (no unintended state change), non-transactional, and unary.
- Clients **should not** automatically retry transactional requests. They **should** retry the **whole transaction** from the start in application logic.
- Clients **should not** automatically retry requests whose repetition would cause unintended state changes, such as a Create without a request ID.

## Which codes (AIP-194)

| Class | Codes | Rule |
|---|---|---|
| Retryable | `UNAVAILABLE` (503) | For requests that qualify above, clients **should** retry. This is the **only** code AIP-194 lists as retryable. |
| Non-retryable | `OK`, `CANCELLED` (499), `DEADLINE_EXCEEDED` (504), `INVALID_ARGUMENT` (400), `DATA_LOSS` (500) | **should not** be retried. A cancel or deadline set by the application **must** be honored. `DATA_LOSS` **must** be surfaced immediately. |
| Generally non-retryable | `RESOURCE_EXHAUSTED` (429) | Often means quota, which may not recover for hours, and retries may cost money. It **may** be retryable when it is not quota and clears quickly. |
| | `INTERNAL`, `UNKNOWN` (500) | **should** be surfaced to the application immediately. `INTERNAL` usually means a bug. |
| | `ABORTED` (409) | **should not** be retried as a single request. **should** be retried at a higher level, such as the whole transaction or read-modify-write. |
| Wait for a state change | `NOT_FOUND`, `ALREADY_EXISTS`, `PERMISSION_DENIED`, `UNAUTHENTICATED`, `FAILED_PRECONDITION`, `OUT_OF_RANGE`, `UNIMPLEMENTED` | **should not** be retried until the condition changes. Retrying `NOT_FOUND` **may** be done in systems built without signaling, where a read blocks until the resource exists, but such designs are "generally discouraged". |

The AIP-194 text also lists `UNAUTHORIZED`. That is not a `google.rpc.Code`, so read it as the HTTP 401/403 cases already covered.

## Making mutations safe to retry (AIP-155, AIP-154)

- A `request_id` **may** be added to request messages (AIP-155). When one is provided it **must** guarantee idempotency: the server **should** return the earlier successful response, and **may** return the current state if that response is stale. Request IDs **should** be optional and **should** accept UUIDs. With one present, a retried Create/Update on `UNAVAILABLE` no longer causes an unintended state change, so it meets the AIP-194 condition. This holds only if the server keeps the request ID's operation state when the outcome is uncertain, and does not simply skip recording the failure (see `idempotency.md`, "Original failed").
- Reuse the **same** `request_id` for retries of one logical operation. Use a **new** one after re-reading and re-applying on `ABORTED`, because that is a new operation (general practice, follows from AIP-155 semantics). The exception is a conflict returned for a duplicate whose original is still in flight: retry that with the **same** ID (see `idempotency.md`).
- An etag mismatch returns `ABORTED` (AIP-154). The recovery is re-read, re-apply, resend with the new etag. It is never a blind resend, which would fail again or overwrite concurrent work if the etag were dropped.
- LROs: retry polling `GetOperation` on `UNAVAILABLE` as with any read. Re-issuing the initiating call is a mutation and follows the rules above (general practice).

## REST/HTTP translation (general practice, not AIP rules)

- `request_id` corresponds to the `Idempotency-Key` header (IETF httpapi draft). AIP puts the ID in the request body/message, and AIP-155 says it **must not** be a field on the resource itself.
- RFC 9110 defines GET, PUT and DELETE as idempotent and POST as not. PATCH (RFC 5789) is not idempotent by default. AIP-194's test is semantic ("would repeat cause unintended change"), not method-based. A PATCH with an etag or a POST with a request ID can qualify.
- A `Retry-After` header on 429/503, or `google.rpc.RetryInfo.retry_delay` in details, tells the client when to retry. Honor it. It does not make `RESOURCE_EXHAUSTED` auto-retryable under AIP-194 when the cause is quota.
- A 502 or 504 from a proxy or load balancer is not the same as the server's `DEADLINE_EXCEEDED`. Many HTTP clients retry 502/503/504 for idempotent methods. Judge that by idempotency, not by AIP-194's deadline rule.
- Backoff: use exponential backoff with full jitter, a delay cap and a maximum attempt count. AIP-4221's example gRPC service config uses `maxAttempts: 3`, `initialBackoff: 1s`, `maxBackoff: 10s`, `backoffMultiplier: 2`, `retryableStatusCodes: ["UNAVAILABLE"]`. The same example also sets **no** retry policy for the Create, Update, Delete and Move methods. That is an illustration, not a rule.
- Cap retries across layers (client, BFF, service mesh). Nested retries multiply load.

## Review checklist

High impact (duplicate writes, data loss, outages):
- Non-idempotent mutations are auto-retried on `UNAVAILABLE` or timeouts with no request ID or idempotency key. This creates duplicate resources or charges.
- `ABORTED` is blindly resent with the same stale etag, or the etag is dropped so the write succeeds. This loses concurrent updates.
- `DEADLINE_EXCEEDED` is retried in a loop that ignores the caller's deadline, or `CANCELLED` is retried.
- `RESOURCE_EXHAUSTED` (quota) is retried aggressively: retry storms, billing impact.
- Retries without backoff or an attempt cap, or retries stacked at several layers.

Medium:
- `INTERNAL`/`UNKNOWN` are silently retried instead of surfaced.
- The request-ID format restrictions are undocumented (**must**, AIP-155).
- The dedup window is undocumented. AIP-155 allows any reasonable window; documenting it is general practice.

Polish:
- `Retry-After`/`RetryInfo` is not returned on 429/503 where the server knows a good delay.

## Common mistakes

- Citing AIP-194 for exponential backoff or jitter. It has neither. Cite AIP-4221 for client-library retry config, or call it general practice.
- Headings like "UNAVAILABLE: always safe to retry". It is retryable only for safe, non-transactional, unary requests.
- Calling request IDs or etags required by AIP. AIP-155 and AIP-154 make them **may** (etag is **must** only on declarative-friendly resources, AIP-128). Requiring them on every mutation is a reasonable org baseline. Label it as one.
- Treating `ABORTED` and `FAILED_PRECONDITION` the same. `ABORTED` means retry at a higher level now. `FAILED_PRECONDITION` means don't retry until the state changes.
