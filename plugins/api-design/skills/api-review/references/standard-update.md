# Standard Methods: Update

Sources: [AIP-134: Update](https://google.aip.dev/134). Related: [AIP-154: Resource freshness validation](https://google.aip.dev/154), [AIP-161: Field masks](https://google.aip.dev/161), [AIP-203: Field behavior](https://google.aip.dev/203), [AIP-121: Strong consistency](https://google.aip.dev/121)

Field-mask path syntax and edge cases are in `field-masks.md`; etag details in `etags-and-freshness.md`.

## Pattern

```proto
rpc UpdateBook(UpdateBookRequest) returns (Book) {
  option (google.api.http) = {
    patch: "/v1/{book.name=publishers/*/books/*}"
    body: "book"
  };
  option (google.api.method_signature) = "book,update_mask";
}
message UpdateBookRequest {
  Book book = 1 [(google.api.field_behavior) = REQUIRED];
  google.protobuf.FieldMask update_mask = 2 [(google.api.field_behavior) = OPTIONAL];
}
```

## Rules (AIP-134)

- APIs **should** provide Update unless it is not valuable. Its purpose is to change resource data *without side effects*.
- RPC name **must** begin with `Update`; the rest **should** be the singular resource name. Request **must** be `{Rpc}Request`.
- Response **must** be the resource itself. It **should** be fully populated and **must** include every field that was sent *and* in the mask, unless input-only or a partial response is justified (AIP-157). If long-running, **must** be an `Operation` resolving to the resource.
- The method **should** support partial update, and the verb **should** be `PATCH`.
  - If it will only ever support full replacement, the verb **may** be `PUT`, but this is strongly discouraged: adding a field to the resource then becomes a breaking change.
- `{resource}.name` **should** map to the URI path and **should** be the only path variable. This is the one standard method whose path variable is a nested field.
- There **must** be a `body` mapping to the resource field. Other fields **should** be query params. `method_signature` **should** be `"{resource},update_mask"`.
- Request: the resource field **must** exist, **must** map to the body, **should** be `REQUIRED`. The resource **must** have a `name` field.
- **Must not** contain other required fields; **should not** contain other optional fields unless defined by an AIP.
- Management plane: completion **must** mean all user-settable values have reached steady state and reads are consistent (AIP-121).

## update_mask (AIP-134)

If partial update is supported:
- A mask **must** be included, **must** be `google.protobuf.FieldMask`, and **must** be named `update_mask`.
- Paths are relative to the resource (`title`, not `book.title`).
- It **must** be optional. An omitted mask **must** be treated as an implied mask of all populated (non-empty) fields.
  - Consequence: with no mask, a client cannot clear a field. Clearing needs an explicit mask that names the field.
- A provided but empty mask (`paths: []`) **should** be a no-op that returns the existing resource unchanged.
- Masks **must** support `*`, meaning full replacement:
  - `*` is an API-level convention. Standard protobuf runtime libraries reject it as a path. A service that supports `*` is responsible for implementing full replacement itself rather than relying on stock FieldMask helpers (2026-10-08).
  - It carries the PUT risk: a client that sends `*` without knowing about a newly added mutable field clears it. Producers need to plan for this. Consumers need to use `*` only when that risk is acceptable. AIP-134: explicit paths are safest.

## Side effects (AIP-134)

- Update **should not** trigger side effects; those **should** be custom methods (AIP-136).
- State fields (AIP-216) **must not** be directly writable through Update.

## Create or update: `allow_missing` (AIP-134)

With client-assigned names, Update **may** expose `bool allow_missing`:
- Missing resource: it is created with all provided fields, ignoring the mask. Missing required fields or invalid values → `INVALID_ARGUMENT`.
- Exists and all fields match: returned unchanged. Exists: only masked fields are updated.
- The caller **must** have update permission even when `allow_missing` is true. To stop create-via-update, IAM conditions **should** be used.

## Etags (AIP-134, AIP-154)

- A resource that needs optimistic concurrency **should** have a `string etag` field (AIP-154: **may** add one where freshness matters; declarative-friendly resources **must**).
- On the resource, `etag` **should not** have any `field_behavior` annotation (AIP-154; AIP-203 exempts it from the "annotate every request field" rule).
- On Update the etag **may** be required or optional. If set, the request **must** succeed only if it matches the server value and **must** fail with `ABORTED` otherwise. Other errors, such as `PERMISSION_DENIED`, take precedence (AIP-154).
- `update_mask` does not affect etag checking. The etag is not a field being updated.
- No etag sent: the service **should** permit the request. It **may** require etags and reject with `INVALID_ARGUMENT` (AIP-154).
- Values **should** follow RFC 7232 including quotes (`"foo"`). Weak etags **must** use the `W/` prefix, and strong/weak behavior **should** be documented.

## Other (AIP-134)

- Expensive or eventually consistent fields: the API **may** return only the updated fields and **should** document this.
- Long-running update: **should** use an LRO when slow; `response_type` **must** be the resource; both `response_type` and `metadata_type` **must** be set. Declarative-friendly resources **should** use LROs.
- Errors: `PERMISSION_DENIED` (403) is checked before existence (AIP-193). With permission but no resource: **must** return `NOT_FOUND` (404) unless `allow_missing` is true.

## REST / plain-JSON translation

- `PATCH /v1/publishers/p1/books/b1?updateMask=title,author` with the Book as the body. In proto3 JSON a FieldMask is one comma-separated string of lowerCamelCase paths (protobuf JSON mapping, not an AIP rule).
- Body `etag` ↔ `ETag` response header / `If-Match` request header (general practice). **They differ on status:** AIP mismatch is `ABORTED` → **409**; RFC 9110 `If-Match` failure is **412 Precondition Failed**. A missing required precondition is `INVALID_ARGUMENT` (400) in AIP-154 vs `428 Precondition Required` (RFC 6585). Pick one convention per API and document it.
- JSON Merge Patch (RFC 7396) is the common plain-JSON alternative to field masks: `null` deletes a field, and there is no way to replace a single array element (general practice). AIP masks clear a field by naming it in the mask and sending it empty. Don't mix the two in one API.
- `allow_missing=true` is an upsert: it updates the resource if it exists and creates it if not. HTTP preconditions do **not** express that (RFC 9110 semantics, not an AIP rule):
  - `If-None-Match: *` restricts a PUT to create-only. It fails with 412 if the resource exists.
  - `If-Match: <etag>` restricts a write to update-only (of that version). It fails with 412 if the resource is missing or changed.
  - An unconditional `PUT` to the resource URL is *create-or-replace*. That is not the same as `allow_missing`: on an existing resource, `allow_missing` updates only the fields in `update_mask`, while PUT replaces the whole resource (and AIP-134 steers away from PUT).
  - The closest plain-HTTP equivalent of a masked upsert is a `PATCH` that the server documents as creating the resource when it is missing. RFC 5789 permits a PATCH to create.
  - Use the headers only when a client needs create-only or update-only semantics.

## Recent changes

- **2026-10-08:** `*` is declared an API-level convention that stock protobuf field-mask libraries don't support; services must handle it themselves.
- **2026-06-08 (AIP-203, upstream commit):** resource `etag` is exempt from the "every request field must have field_behavior" rule and **should not** be annotated.
- **2025-10-03:** responses may be partial via AIP-157.
- **2024-12-03:** caveats added on `*`. It is not risk-free full replacement.
- **2024-03-14:** `update_mask` being optional became a **must**.
- Older: etag mismatch changed from `FAILED_PRECONDITION` (400) to `ABORTED` (409) on 2021-03-05.

## Review checklist

High impact (data loss or broken clients):
- PUT or full-replacement semantics on an evolving resource: old clients wipe fields added later.
- `*` mask used by clients or SDK defaults: same wipe-out risk.
- Omitted mask treated as "replace everything" instead of "populated fields": clears data.
- No etag/precondition on resources edited concurrently (lost updates).
- Update can change `state` or trigger workflows (must not / should not).
- `allow_missing` upsert that skips the update-permission check.

Medium:
- `update_mask` marked `REQUIRED` (violates AIP-134's must-be-optional; clients that omit it get errors), named differently, or paths prefixed with the resource field name.
- Empty mask applied as a full update instead of a no-op.
- Etag mismatch returns 400/412 in a gRPC-style API (AIP says `ABORTED`/409). In a plain HTTP API, 412 is defensible if documented.

Convention / polish:
- Resource `etag` annotated `OPTIONAL` (should have none). `OUTPUT_ONLY` is worse, see `etags-and-freshness.md`: servers that honor AIP-203 clear output-only input, which disables the etag check.
- `method_signature`, naming, response wrappers.

## Common mistakes

- "Never use PUT." AIP-134 says PUT **may** be used for full-replacement-only methods, though it is strongly discouraged.
- Calling `*` a safe PUT equivalent, or assuming protobuf FieldMask utilities handle it.
- Citing `FAILED_PRECONDITION` or 412 as the AIP etag error. It is `ABORTED`.
- Saying the etag must be `OUTPUT_ONLY` on the resource. It should carry no annotation. A *request-message* etag (e.g. on Delete) **should** be `REQUIRED` or `OPTIONAL`.
- Claiming the mask limits what the etag protects. The etag covers the whole resource regardless of mask.
