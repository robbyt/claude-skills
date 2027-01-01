# Standard Methods: Create

Sources: [AIP-133: Create](https://google.aip.dev/133), [AIP-155: Request identification](https://google.aip.dev/155). Related: [AIP-121: Strong consistency](https://google.aip.dev/121), [AIP-122: Resource names](https://google.aip.dev/122), [AIP-151: LROs](https://google.aip.dev/151), [AIP-193: Errors](https://google.aip.dev/193)

## Pattern

```proto
rpc CreateBook(CreateBookRequest) returns (Book) {
  option (google.api.http) = {
    post: "/v1/{parent=publishers/*}/books"
    body: "book"
  };
  option (google.api.method_signature) = "parent,book,book_id";
}
message CreateBookRequest {
  string parent = 1 [(google.api.field_behavior) = REQUIRED,
    (google.api.resource_reference).child_type = "library.googleapis.com/Book"];
  string book_id = 2 [(google.api.field_behavior) = REQUIRED];  // or OPTIONAL
  Book book = 3 [(google.api.field_behavior) = REQUIRED];
}
```

## Rules (AIP-133)

- APIs **should** provide Create unless it is not valuable to users.
- RPC name **must** begin with `Create`; the rest **should** be the singular resource name. Request **must** be `{Rpc}Request`.
- Response **must** be the resource itself (no `CreateBookResponse`).
  - It **should** be fully populated, and **must** include every field the caller provided unless the field is input-only (AIP-203) or there is a reason for a partial response (AIP-157).
  - If long-running, it **must** be a `google.longrunning.Operation` resolving to the resource.
- HTTP verb **must** be `POST`. The collection **should** map to the URI; `parent` **should** be the only path variable; the collection identifier **must** be a literal.
- There **must** be a `body`, and it **must** map to the resource field. All other fields **should** be query params. So in REST, `book_id` is `?bookId=...`, not a body field.
- `method_signature` **should** be `"parent,{resource},{resource}_id"`, or `"parent,{resource}"` if no ID is required; top-level resources drop `parent`.
- Request: `parent` **must** be present unless top-level (**should** be named `parent`, **should** be `REQUIRED`, **must** reference the child type). The resource field **must** be present and map to the body. **Must not** contain other required fields; **should not** contain other optional fields unless defined by an AIP.
- Management plane: completion of Create **must** mean the resource's existence and all user-settable values have reached steady state and reads are consistent (AIP-121; AIP-133 restates it with "should have strong consistency").

## User-specified IDs (AIP-133, AIP-122)

- Management plane: the API **must** let the user specify the ID (last name segment), and the `{resource}_id` field **must** be on the request.
- Data plane: the API **should** allow it and **should** include the field. Accepted exceptions: identical records with no need to tell them apart (e.g. rows without a primary key), or resources not exposed to declarative clients.
- `{resource}_id` **may** be `OPTIONAL` with a server-generated fallback; if required it **should** be annotated `REQUIRED`.
- The field **must** be on the request message, not the resource. The resource's `name` field in the body **must** be ignored.
- Docs **should** state the accepted format, following AIP-122: **must** document allowed formats; **should** follow RFC-1034 and be lower-case (`^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$`). The "4-63 characters" text in AIP-133 is an example comment, not a rule.
- Duplicate name: **must** return `ALREADY_EXISTS` (409). If the caller can't see the existing resource, **must** return `PERMISSION_DENIED` (403) instead.

Why (AIP-133 rationale): declarative clients need a stable, client-known ID. Without one, a retry or re-apply can create a second resource, and referencing resources must be updated.

## Long-running create (AIP-133, AIP-151)

- If creation takes longer than a normal request, the API **should** return an LRO.
- `operation_info.response_type` **must** be the resource; both `response_type` and `metadata_type` **must** be set.
- Declarative-friendly resources (AIP-128) **should** use LROs. The service **may** return an already-done LRO when the work is immediate.

## Idempotent retries: `request_id` (AIP-155)

Full treatment in `idempotency.md`.

- APIs **may** add `string request_id` to request messages, including Create. It is optional guidance, not required by AIP-133.
- If present: providing it **must** guarantee idempotency; a detected duplicate **should** get the original success response. The API **may** pick any reasonable retention window.
- It **must** be on the request message and **must not** be a resource field. It **should** be optional.
- It **should** accept UUIDs and **may** accept only UUIDs. The format **must** be documented. UUID request IDs **must** be annotated `(google.api.field_info).format = UUID4`.
- If the original response can't be reproduced (e.g. the resource was updated since), the API **may** return the current resource instead.

## REST / plain-JSON translation

- `POST /v1/publishers/p1/books?bookId=moby-dick` with the Book as the JSON body.
- gRPC transcoding returns `200 OK` with the resource. HTTP convention is `201 Created` plus `Location` (general practice, not an AIP rule). Either is defensible in a plain JSON API; be consistent.
- `request_id` ↔ `Idempotency-Key` request header (IETF httpapi draft; general practice, not an AIP rule). AIP-155 puts it in the request message, which transcodes to a query param or body field.
- `ALREADY_EXISTS` → 409, `PERMISSION_DENIED` → 403, `INVALID_ARGUMENT` → 400.
- With a client-chosen ID but no `request_id`, a retried Create whose first attempt succeeded gets 409, not the resource. Clients then need "409 → GET" logic (general practice observation).

## Recent changes

- **2025-10-03 (AIP-133):** the response may be partial via AIP-157; previously it had to include all provided fields.
- **2024-01-08 (AIP-155):** example updated to show `book_id` alongside `request_id`. No rule change.
- Older but often misquoted: **2023-10-20** limited the `{resource}_id` **must** to management-plane resources (data plane: **should**).

## Review checklist

High impact:
- No client-settable ID on a management-plane resource, and no `request_id`: retries after a timeout create duplicates.
- Duplicate create returns success with a second resource, or 409 leaks existence to callers who can't read it.
- Create that returns before the resource is readable on the management plane (eventual consistency breaks create-then-get and declarative tools).
- Server honors `name` from the body (lets clients pick arbitrary parents/paths).
- `request_id` accepted but not actually deduplicated (it **must** guarantee idempotency).

Medium:
- ID format undocumented or not RFC-1034-like (hard to change later without breaking clients).
- Slow create that is synchronous (timeouts, retries) instead of an LRO.
- Extra required fields on the request beyond parent/resource/ID.

Convention / polish:
- `CreateBookResponse` wrapper, `{resource}_id` in the body instead of a query param, `method_signature` missing the ID.
- 200 vs 201 in a plain JSON API.

## Common mistakes

- Saying AIP-133 requires (or "should" have) `request_id`. It is AIP-155, and it is **may**.
- Saying user-specified IDs are always **must**. Only on the management plane.
- Presenting "4-63 chars, `[a-z0-9-]`" as the AIP-133 rule. The rule is AIP-122 (RFC-1034, lower-case, must document).
- Putting `book_id` or `request_id` on the resource message.
- Requiring `201 Created` as an AIP rule.
