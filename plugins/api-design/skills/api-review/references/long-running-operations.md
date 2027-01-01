# Long-Running Operations

Sources: [AIP-151: Long-running operations](https://google.aip.dev/151)

Related: standard methods returning LROs (AIP-133/134/135), validate-only field (AIP-163), errors (AIP-193), state enums (AIP-216), Jobs for repeatable tasks (AIP-152, see `jobs.md`).

## When to use

- Methods that might take a significant amount of time **should** return `google.longrunning.Operation` instead of the final response (AIP-151).
- "Significant" has no hard threshold. AIP-151 gives 10 seconds as a *rule of thumb* in a note. It is not a must.

## Method shape (AIP-151)

```proto
rpc CreateBook(CreateBookRequest) returns (google.longrunning.Operation) {
  option (google.api.http) = { post: "/v1/{parent=publishers/*}/books" body: "book" };
  option (google.longrunning.operation_info) = {
    response_type: "Book"
    metadata_type: "OperationMetadata"
  };
}
```

- The response type **must** be `google.longrunning.Operation`. The `Operation` proto **must not** be copied into the API.
- The response **must not** be streaming.
- The method **must** have a `google.longrunning.operation_info` annotation that **must** define both `response_type` and `metadata_type`.
  - Both types **must** be defined in the RPC's file or in a file it imports. If they are in another package, the fully-qualified name **must** be used.
- `response_type` **should not** be `google.protobuf.Empty` (Delete methods are the exception) unless response data will *never* be needed. If it might be needed later, define an empty message now.
- `metadata_type` **should not** be `google.protobuf.Empty` unless metadata will never be needed. Same advice: define an empty message. Metadata carries progress, partial failures and similar information on each `GetOperation` call.
- APIs that return `Operation` **must** implement the `google.longrunning.Operations` service. APIs **must not** define their own LRO interfaces.

AIP-151 does not define the fields of the metadata message. Fields such as `create_time`, `end_time`, `target`, `verb`, `progress_percentage` are a common Google Cloud convention, not an AIP-151 rule.

## Standard methods as LROs (AIP-151)

- Create, Update and Delete **may** return an `Operation`. The `response_type` **must** then be the normal response type of that standard method: the resource for Create/Update; `google.protobuf.Empty` for Delete, or the resource for soft delete (AIP-135, AIP-164).
- While a create or delete LRO runs, the resource **should** appear in Get and List, and **should** indicate that it is not usable, generally with a state enum (AIP-216).

## Validate-only on LRO methods (AIP-151, added 2024-04-23)

The `validate_only` field itself is defined in AIP-163. The LRO rules are in AIP-151. If the RPC supports validate-only, the response to a validation request **must** be one of:

1. An `Operation` with `done = true` and a valid (possibly empty) response in `response` (wrapped in `Any`). `name` **may** be empty, so the server does not keep state.
2. An immediate error response (typically "bad request").
3. An `Operation` with `done = false` (long-running validation). `name` **must** be set so clients can poll. It **must** eventually end with `done = true` and either a response (success) or `error` (failure).

## Parallel operations (AIP-151)

- A resource **may** accept parallel operations, and **may** queue them instead of running them simultaneously.
- A resource that denies parallel operations **must** return `ABORTED` with an explanatory message.
- Declarative-friendly resources (AIP-128) **may** let a later update preempt a running one. The preempted operations are marked `ABORTED` with a message.

## Errors (AIP-151, clarified 2025-02-04)

- Errors that prevent the operation from *starting* **must** be returned as a normal error response (AIP-193), not as an `Operation`.
- Failures during execution **must** be returned as an AIP-193 error in `Operation.error` (`google.rpc.Status`).
- Non-terminal errors during execution **may** go in the metadata message. Those fields **must** be AIP-193-compliant `google.rpc.Status`.

## Expiration and compatibility (AIP-151)

- Operations **may** expire some time after completion. 30 days is a rule of thumb, not a requirement.
- Changing `response_type` or `metadata_type` is a breaking change.

## HTTP/REST translation

- Under Google HTTP transcoding, the initiating call returns HTTP 200 with the `Operation` JSON as the body (`name`, `metadata`, `done`, and `error` or `response`). Plain REST APIs often use `202 Accepted` with a `Location` header pointing to a status resource instead. Both are workable. AIP-151 does not mention 202. (general practice, not an AIP rule)
- Polling: `GET /v1/{name=operations/**}` (or a nested `.../operations/*` path) via `GetOperation`. The Operations service also defines List, Cancel (`POST ...:cancel`), Delete and Wait. (from `google/longrunning/operations.proto`, not AIP-151 text)
- A failed operation is still fetched with HTTP 200. The failure is in `error.code`, which is a numeric gRPC code (e.g. `10` = ABORTED, which maps to HTTP 409 on a direct call), not an HTTP status. Clients must check `done` and then `error` vs `response`. (general practice, not an AIP rule)
- A pre-start rejection is a normal error status on the initiating call (e.g. 400 for INVALID_ARGUMENT).

## Recent changes

- **2025-02-04**: Clarified error propagation. Execution failures **must** be AIP-193 errors in `Operation.error`. Non-terminal errors in metadata **must** be `google.rpc.Status`.
- **2024-04-23**: Added the three allowed validate-only responses for LRO methods.

## Review checklist

- **Breaks clients**
  - Method that can take long is synchronous (client timeouts, duplicate retries).
  - `operation_info` missing, or it lacks `response_type`/`metadata_type`. Generated clients cannot unpack the result.
  - Custom polling/status API instead of `google.longrunning.Operations` (must not).
  - `response_type`/`metadata_type` changed on an existing method (breaking).
  - Create/Update LRO resolves to something other than the resource.
  - Request validation errors delivered as a failed `Operation` instead of an immediate error (must).
  - Validate-only returns `done=false` with no `name` (clients cannot poll).
  - Rejecting parallel operations with something other than `ABORTED`.
- **Convention / polish**
  - `google.protobuf.Empty` used as response or metadata where data may come later (should not).
  - Resource not visible in Get/List, or no state enum showing it is not yet usable, while create/delete runs (should).
  - No documented operation retention period (may expire; 30 days is a rule of thumb).

## Common mistakes

- Citing AIP-163 for the LRO validate-only rules. AIP-163 defines `validate_only`; AIP-151 holds the three allowed responses.
- Presenting "10 seconds" or "30 days" as requirements. Both are rules of thumb in notes.
- Saying Delete LROs must resolve to `Empty`. The rule is "the standard response type": `Empty` normally, the resource for soft delete.
- Treating a `200` from `GetOperation` as success. Check `done` and `error`.
- Presenting a metadata field list as AIP-mandated. AIP-151 only requires that a metadata type exists.
