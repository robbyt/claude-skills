# Errors

Sources: [AIP-193: Errors](https://google.aip.dev/193). Code semantics and HTTP mappings come from the `google.rpc.Code` definitions that AIP-193 requires. Retry rules are in `retry-strategy.md` (AIP-194). Authorization ordering is in `authorization.md` (AIP-211).

## Core rules (AIP-193)

- Services **must** return a `google.rpc.Status` when an error occurs, and **must** use the canonical codes in `google.rpc.Code`.
- Messages **should** help a reasonably technical user understand and resolve the issue. They **should not** assume the user is an expert in the API, and **must not** assume the user knows anything about the implementation.
- Messages **should** be brief but actionable. Extra information **should** go in `details`. Further help **should** be a link.
- `Status.message` is a developer-facing debug message and **should** be in English. Localized text goes in `LocalizedMessage`.
- **Every error response must include an `ErrorInfo`** in `details`.
- Each detail type **must** appear at most once: one `BadRequest` and one `PreconditionFailure` together is fine, two `BadRequest`s is not.
- Services **should** use the standard detail payloads (`google/rpc/error_details.proto`) when feasible.

### ErrorInfo (AIP-193)

| Field | Rule |
|---|---|
| `reason` | **must** be at most 63 chars and match `[A-Z][A-Z0-9_]+[A-Z0-9]` (UPPER_SNAKE_CASE). **Should** be terse but meaningful: `NO_STOCK` is good, `ERROR` and `THE_BOOK_YOU_WANT_IS_NOT_AVAILABLE` are bad. |
| `domain` | **must** be globally unique, typically the service name (`pubsub.googleapis.com`). |
| (reason, domain) | The same error **must** always use the same pair. The same pair **must not** be used for logically different errors. "Same" **should** be judged by the action the client would take. |
| `metadata` keys | **must** be at most 64 chars and match `[a-z][a-zA-Z0-9-_]+` (AIP examples use lowerCamel). Key naming **should** be consistent across reasons in a domain. |
| `metadata` content | Any request-specific value that appears in `Status.message` or `LocalizedMessage.message` **must** also be in metadata, so clients never parse messages. Other context **may** be added. |
| `metadata` evolution | New keys **may** be added. A key that has been returned for a (reason, domain) **must** keep being returned, though its value may be empty. |

### LocalizedMessage and Help (AIP-193)

- `LocalizedMessage` **should** be localized to the user's locale where possible. It **may** be used without a requested locale to give a better message when `Status.message` cannot change. It should then use `en-US`. Both `locale` (BCP 47) and `message` **must** be set.
- If the messages don't give enough context or next steps, a `Help` link **must** be provided. The linked page **must** clearly relate to the error. Link `description` **must** be plain text, and `url` **must** be absolute. For publicly documented services, the linked page **must** be readable without authentication.

### Changing messages (AIP-193)

- If an RPC has **always** returned `ErrorInfo`, `Status.message` **may** change over time.
- Otherwise `Status.message` **must** stay stable, because clients may have parsed it. Add a `LocalizedMessage` instead (**should**).
- For reviewers: adding `ErrorInfo` now does not make an old message safe to edit. Only "has always returned ErrorInfo" does.

### Partial errors (AIP-193)

APIs **should not** support partial errors. Where they are unavoidable, as in bulk operations, the method **should** be an LRO with per-item failures in the operation metadata. Each failure **must** still be a `google.rpc.Status`. Returning 200 with an embedded error list goes against this.

### PERMISSION_DENIED vs NOT_FOUND (AIP-193, AIP-211)

If the caller lacks permission on the resource or its parent, the service **must** return `PERMISSION_DENIED` (403), **whether or not the resource exists**. Permission **must** be checked before existence. `NOT_FOUND` (404) is only for callers who have permission. See `authorization.md`.

## Codes and HTTP mapping

HTTP statuses are from `google.rpc.Code`. The guidance on choosing between codes paraphrases the code definitions.

| Code | HTTP | Use when |
|---|---|---|
| `INVALID_ARGUMENT` | 400 | The request is bad regardless of system state (malformed, invalid field value). |
| `FAILED_PRECONDITION` | 400 | The system is not in the required state: children exist on delete (AIP-135), or a state transition is not allowed (AIP-216). The client should not retry until the state changes. |
| `OUT_OF_RANGE` | 400 | A value is past a valid range that may move, such as reading past the end. |
| `UNAUTHENTICATED` | 401 | Credentials are missing or invalid. |
| `PERMISSION_DENIED` | 403 | The caller is authenticated but not authorized. Also used for unauthorized callers when the resource may not exist. |
| `NOT_FOUND` | 404 | The resource is missing and the caller is authorized to know that. |
| `ALREADY_EXISTS` | 409 | Create with a duplicate ID (AIP-133). |
| `ABORTED` | 409 | Concurrency conflict: etag mismatch (AIP-154), or a transaction abort. The client should retry at a higher level (re-read, then re-apply). |
| `RESOURCE_EXHAUSTED` | 429 | Quota, rate limit, or capacity. |
| `CANCELLED` | 499 | The client cancelled the request. |
| `UNIMPLEMENTED` | 501 | The method is not implemented or not supported. |
| `UNAVAILABLE` | 503 | Transient unavailability. |
| `DEADLINE_EXCEEDED` | 504 | The deadline expired before the operation completed. |
| `INTERNAL`, `UNKNOWN`, `DATA_LOSS` | 500 | A server bug or invariant failure, an unknown error, or unrecoverable data loss. |

Choosing between `FAILED_PRECONDITION`, `ABORTED` and `UNAVAILABLE`:
- `UNAVAILABLE`: retrying the same call may work.
- `ABORTED`: retry the whole read-modify-write or transaction.
- `FAILED_PRECONDITION`: do not retry until state is fixed.

Per AIP-194, `UNAVAILABLE` is the only code listed as retryable, and only for safe, non-transactional, unary calls (`RESOURCE_EXHAUSTED` used for something other than quota, that clears quickly, may be retryable). `DEADLINE_EXCEEDED` and `CANCELLED` **should not** be retried: the deadline or cancellation **must** be honored. See `retry-strategy.md`.

## HTTP/JSON representation (AIP-193)

```json
{ "error": {
    "code": 429,
    "message": "Zone 'us-east1-a' lacks capacity. Try a different zone or retry later.",
    "status": "RESOURCE_EXHAUSTED",
    "details": [
      { "@type": "type.googleapis.com/google.rpc.ErrorInfo",
        "reason": "RESOURCE_AVAILABILITY", "domain": "compute.googleapis.com",
        "metadata": { "zone": "us-east1-a" } } ] } }
```

In the JSON form, `error.code` is the **HTTP status**, not the `google.rpc.Code` number. `status` carries the enum name. Over gRPC, `Status.code` is the enum number (e.g. 5 for NOT_FOUND).

Differences from plain HTTP conventions (general practice, not AIP rules):
- RFC 9110 uses **412 Precondition Failed** when an `If-Match` precondition fails. AIP-154 uses `ABORTED` (409) for an etag mismatch. Either is defensible in a plain REST API. Flag it only if the API is inconsistent or claims AIP conformance.
- RFC 9457 `application/problem+json` is a common alternative envelope. Its `type` URI plays the role of (reason, domain), and extension members play the role of `metadata`. The AIP-193 intent carries over to an API on RFC 9457: give each error a stable machine-readable identifier, and never make clients parse `detail` text.
- A 401 response should carry `WWW-Authenticate` (RFC 9110).

## Recent changes

- **2023-05-10**: `ErrorInfo` became required on all errors. **2023-05-04**: each detail type at most once. Older guides that treat `ErrorInfo` as optional are out of date.
- **2023-05-17**: Rules on changing `Status.message` were added.
- **2024-10-18**: AIP-193 was rewritten for clarity. The current text has reason and metadata-key formats, the (reason, domain) uniqueness rules, the metadata evolution rule, and the `LocalizedMessage` and `Help` requirements. A 2023 changelog entry says "native language", but the current text says `Status.message` **should** be English.

## Review checklist

High impact: clients cannot handle the error programmatically, or break when it changes.
- Errors carry no machine-readable identifier (no `ErrorInfo`, no stable `type`/code string), so clients must parse message text.
- The same reason is used for different errors, or a reason changes for the same error.
- Dynamic values (zone, resource name, limit) appear only in the message and not in metadata.
- A message edit on an RPC that never returned `ErrorInfo`: breaking.
- Partial failure returned as 200 with an embedded error list. Should be an LRO, or the whole request fails.
- `NOT_FOUND` returned to unauthorized callers, or existence checked before permission.
- Etag mismatch returned as 400 or `FAILED_PRECONDITION`. Should be `ABORTED`/409 (AIP-154), or 412 if the API follows HTTP precondition semantics.
- Everything returns 500, or errors come back with 200.

Lower impact (convention/polish):
- Reason naming is too verbose or too generic, or metadata keys fail the key regex or are named inconsistently across reasons.
- Duplicate detail types in one response.
- No `Help` link where the message alone cannot resolve the issue.
- Messages leak stack traces or SQL, or assume implementation knowledge (**must not**).

## Common mistakes

- Pairing an HTTP `code` with a mismatched `status` in the HTTP/1.1+JSON envelope. There
  `code` is the HTTP status that corresponds to `google.rpc.Status.code` (AIP-193). So
  `"status": "FAILED_PRECONDITION"` goes with `"code": 400`, and `ABORTED` goes with 409.
  A disallowed state transition ("not pending", "already paid") is
  `FAILED_PRECONDITION`/400 in an AIP-style API (AIP-216 **must**). Don't relabel it
  `ABORTED` or `ALREADY_EXISTS` just to get a 409. `ABORTED` tells clients to re-read and
  retry, and that can never succeed here. `ALREADY_EXISTS` fits only a create of a
  duplicate. A plain REST API that doesn't use google.rpc codes may return `409 Conflict`
  for it (see `resource-lifecycle.md`).

- Treating `ErrorInfo` as optional. It has been **must** since 2023-05.
- Calling ABORTED, RESOURCE_EXHAUSTED, INTERNAL or DEADLINE_EXCEEDED "retryable". AIP-194 lists them as non-retryable or generally non-retryable.
- Calling AIP-193 "HTTP-status-first". It mandates `google.rpc.Code` and maps that to HTTP.
- Calling `reason` snake_case. The prose says "snake_case", but the regex requires UPPER_SNAKE_CASE.
- Putting the gRPC code number in JSON `error.code`. That field holds the HTTP status.
