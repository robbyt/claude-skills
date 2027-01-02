# Standard Methods: Delete

Sources: [AIP-135: Delete](https://google.aip.dev/135), [AIP-164: Soft delete](https://google.aip.dev/164). Related: [AIP-154: Resource freshness validation](https://google.aip.dev/154), [AIP-128: Declarative-friendly interfaces](https://google.aip.dev/128), [AIP-193: Errors](https://google.aip.dev/193), [AIP-165: Criteria-based delete](https://google.aip.dev/165)

Soft-delete resource fields and state enums are covered in more depth in `resource-lifecycle.md`.

## Pattern

```proto
rpc DeleteBook(DeleteBookRequest) returns (google.protobuf.Empty) {
  option (google.api.http) = { delete: "/v1/{name=publishers/*/books/*}" };
  option (google.api.method_signature) = "name";
}
message DeleteBookRequest {
  string name = 1 [(google.api.field_behavior) = REQUIRED,
    (google.api.resource_reference).type = "library.googleapis.com/Book"];
  string etag = 2 [(google.api.field_behavior) = OPTIONAL];  // protected delete
  bool force = 3 [(google.api.field_behavior) = OPTIONAL];   // cascading delete
  bool allow_missing = 4 [(google.api.field_behavior) = OPTIONAL];
}
```

## Rules (AIP-135)

- APIs **should** provide Delete unless it is not valuable.
- RPC name **must** begin with `Delete`; the rest **should** be the singular resource name. Request **must** be `{Rpc}Request`.
- Response **should** be `google.protobuf.Empty`. For soft delete it **should** be the resource. If long-running it **must** be an `Operation` resolving to that response.
- HTTP verb **must** be `DELETE`. There **must not** be a `body`. The name field **should** map to the path, **should** be called `name`, and **should** be the only path variable. Other fields **should** be query params.
- `method_signature` **should** be exactly one, `"name"`. `etag` and `force` **may** be added to it.
- Request: `name` **must** be present (**should** be `REQUIRED`, **must** reference the type). **Must not** contain other required fields; **should not** contain other optional fields unless defined by an AIP.
- Management plane: completion **must** mean the resource's non-existence has reached steady state and reads are consistent (AIP-121).
- Delete **should** succeed only if the resource existed and was deleted. A missing resource **should** get `NOT_FOUND`. The Errors section makes this **must** unless `allow_missing` is true.

## Child resources and cascading delete (AIP-135)

- The API **must** fail with `FAILED_PRECONDITION` if child resources exist. This applies even when the method has no `force` field (clarified 2024-06-11).
  - Exception: if the only children are singletons (AIP-156), deletion **must** be allowed, even for several singleton types.
- If a resource may have children, the API **should** offer `bool force` to opt in to cascading delete. `force` false/unset with children present → **must** be `FAILED_PRECONDITION`.

## Protected delete: etag (AIP-135, AIP-154)

- If the resource has an etag, Delete **may** accept it, as required or optional.
- Provided and not matching → **must** fail with `ABORTED`.
- Declarative-friendly resources (AIP-128) **must** provide the `etag` field on Delete.
- Delete can't "piggyback" on the resource's etag as Update does, so the etag lives on the request. A request-message etag **should** be annotated `REQUIRED` or `OPTIONAL` (AIP-154). This is the opposite of the resource's own `etag` field, which should carry no annotation.

## Delete if existing: `allow_missing` (AIP-135)

- With client-assigned names, Delete **may** expose `bool allow_missing`. Missing resource → no-op success, and `etag` is ignored. Existing resource → deleted, subject to the other checks.
- Declarative-friendly resources **should** expose it.

## Long-running delete (AIP-135)

- Slow deletes **should** use an LRO. `response_type` **must** be `google.protobuf.Empty` (or the resource for soft delete). Both `response_type` and `metadata_type` **must** be set, even if they are `Empty`.

## Errors (AIP-135, AIP-193)

- No permission, whether or not the resource exists: **must** return `PERMISSION_DENIED` (403). Permission **must** be checked before existence.
- Permission OK, resource missing: **must** return `NOT_FOUND` (404) unless `allow_missing` is true.
- Children present without `force`: `FAILED_PRECONDITION` (400). Etag mismatch: `ABORTED` (409).

## Soft delete summary (AIP-164)

- Undelete support is **may**. If offered, Delete **must** only mark the resource deleted, and **should** return the updated resource rather than `Empty`.
- The resource **should** have `delete_time` and `purge_time` (AIP-148). `purge_time` replaced the old `expire_time` (2023-07-13). If it has a `state` field, it **should** include `DELETED` (AIP-216).
- **Should** provide `Undelete`: `POST .../books/*:undelete`, body **must** be `"*"`, response **must** be the resource (or an LRO resolving to it).
- List **should not** return soft-deleted resources unless `show_deleted` is true. Get **should** return a soft-deleted resource, not `NOT_FOUND`.
- Purge policy is the API's choice (auto-purge after e.g. 30 days, user-set expiry, or keep forever), but **should** be documented.
- Errors: soft Delete on an already-deleted resource **must** succeed if `allow_missing`, otherwise **should** be `NOT_FOUND`. Undelete on a resource that isn't deleted **must** be `ALREADY_EXISTS` (409). Never created, or already expunged → **must** be `NOT_FOUND`.
- **Expunge** (added 2026-04-28) **may** be offered for immediate permanent deletion: `POST .../books/*:expunge`, body `"*"`, returns `Empty` or an LRO.
  - It works on `CREATING`, `READY`, or soft-deleted resources.
  - A resource that never existed or was already expunged → **must** be `NOT_FOUND`. Other states → **must** be `FAILED_PRECONDITION` (400). The error text still says "not in a ready or soft-deleted state"; the 2026-05-08 `CREATING` addition only updated the intro.
  - It **must** require a separate expunge permission (e.g. `library.books.expunge`), not the delete permission.
- Declarative-friendly resources **should not** use soft delete. If IDs can't be reused after delete, they **must** implement soft delete plus Undelete (AIP-128).

## REST / plain-JSON translation

- `DELETE /v1/publishers/p1/books/b1?etag=%22abc%22&force=true&allowMissing=true`. There is no body, so AIP puts the etag in a query param.
- gRPC transcoding of `Empty` returns `200 OK` with `{}`. Plain HTTP APIs commonly use `204 No Content` (general practice, not an AIP rule). Soft delete returns 200 with the resource.
- etag ↔ `If-Match` header (general practice). RFC 9110 answers a failed precondition with **412**. AIP uses `ABORTED` → **409**.
- RFC 9110 calls DELETE idempotent in *effect*, not in *response*. A repeated delete getting 404 is consistent with both HTTP and AIP-135. `allow_missing` is how a client asks for "success either way".

## Recent changes

- **2026-04-28 / 2026-05-08 (AIP-164):** Expunge method added. It was later extended to `CREATING` resources.
- **2024-09-24 (AIP-164):** `delete_time` requirement added alongside `purge_time`.
- **2024-06-11 (AIP-135):** `FAILED_PRECONDITION` on child resources applies even when the method has no `force` field.
- Older: `expire_time` → `purge_time` (2023-07-13). Etag error `FAILED_PRECONDITION` → `ABORTED` (AIP-135 on 2022-02-02, following AIP-154 on 2021-03-05).

## Review checklist

High impact (data loss or unrecoverable state):
- Parent delete silently cascades to children without `force` (must fail `FAILED_PRECONDITION`).
- No etag on delete for resources edited concurrently or managed declaratively (deletes the wrong version; declarative-friendly **must** have it).
- Soft-delete resource whose ID can't be reused, but with no Undelete (name permanently burned).
- Expunge guarded only by the delete permission.
- 404 to unauthorized callers in an AIP-style API (AIP-193/211 say 403; it leaks existence only if other paths return 403), or existence checked before permission.

Medium:
- Missing resource returns success without `allow_missing` (masks client bugs), or no `allow_missing` for declarative tooling.
- Soft-deleted resources appear in List by default, or Get on them returns 404.
- Purge timing undocumented; `expire_time` used instead of `purge_time`.
- Slow synchronous delete instead of an LRO.

Convention / polish:
- Body on DELETE, extra path variables, `method_signature`.
- 200 `{}` vs 204 in a plain JSON API.

## Common mistakes

- Using `expire_time` for the purge time. Current AIP-164 uses `purge_time`, plus `delete_time`.
- Saying soft delete is recommended for declarative resources. AIP-128 says **should not**, unless IDs can't be reused.
- Giving `FAILED_PRECONDITION` for an etag mismatch, or 412 in an API that claims AIP conformance. AIP says `ABORTED`/409. In a plain-HTTP API, a failed `If-Match` returning 412 is legitimate (RFC 9110).
- Saying a second delete must succeed "because DELETE is idempotent". AIP-135 says `NOT_FOUND` unless `allow_missing`.
- Saying cascading is fine when there is no `force` field. It **must** still fail if children exist.
