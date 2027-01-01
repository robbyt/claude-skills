# Batch Methods and Criteria-Based Delete

Sources: [AIP-231: Batch methods: Get](https://google.aip.dev/231), [AIP-233: Batch methods: Create](https://google.aip.dev/233), [AIP-234: Batch methods: Update](https://google.aip.dev/234), [AIP-235: Batch methods: Delete](https://google.aip.dev/235), [AIP-165: Criteria-based delete](https://google.aip.dev/165)

Cite the matching AIP: 231 = BatchGet, 233 = BatchCreate, 234 = BatchUpdate, 235 = BatchDelete, 165 = Purge. There is no AIP-232. AIP-235 is *not* a general batch AIP.

## Shared shape (AIP-231/233/234/235)

| | HTTP (must) | URI suffix (must) | Items field | Response |
|---|---|---|---|---|
| BatchGet (231) | `GET`, **must not** have a body | `:batchGet` | `repeated string names` | `BatchGetBooksResponse { repeated Book books }` |
| BatchCreate (233) | `POST` | `:batchCreate` | `repeated CreateBookRequest requests` | `BatchCreateBooksResponse { repeated Book books }` |
| BatchUpdate (234) | `POST` | `:batchUpdate` | `repeated UpdateBookRequest requests` | `BatchUpdateBooksResponse { repeated Book books }` |
| BatchDelete (235) | `POST` (not `DELETE`) | `:batchDelete` | `repeated string names` | `google.protobuf.Empty` (should); soft delete: response with the resources (should) |

- RPC name **must** begin with `BatchGet`/`BatchCreate`/`BatchUpdate`/`BatchDelete`. The rest **should** be the plural resource name.
- Request (and, except Delete, response) messages **must** be `<RpcName>Request`/`<RpcName>Response`.
- The response **must** have one repeated field of the resources (Get/Create/Update; soft-delete response too).
- URI path **should** be the resource's collection, as in the standard methods. If a batch spans parents, `-` **may** be accepted as a wildcard (e.g. `publishers/-/books:batchGet`).
- POST methods: body **should** be `"*"`.
- The items field is a **must** (repeated). Its name **should** be `names`/`requests`. It **should** be `REQUIRED`. `names` fields **should** carry a `resource_reference`.
- The comment on `names`/`requests` **should** document the maximum batch size. The AIP examples use 1000. No AIP mandates an error code for an oversized batch.
- The request **must not** contain other required fields, and **should not** contain optional fields other than those described in an AIP.
- BatchGet/BatchDelete **may** use the nested `repeated Get/DeleteBookRequest requests` form when a per-item field must differ. AIP-231/235 call this "generally discouraged".

### `parent` and hoisted fields

- A `parent` field **should** be included unless the resource is top-level. It **should** be `REQUIRED` only if the API allows one parent per request.
- If the caller sets `parent` and any item's parent (in its name, or a child request's `parent`) does not match, the request **must** fail. Child `parent` can be omitted when the batch `parent` is set.
- Other fields **may** be hoisted from the standard request. If set at both levels, the values **must** match. Fields that must be unique cannot be hoisted: the customer-provided ID on create (233), `etag` on delete (235). `update_mask` is a good candidate for hoisting (234).

### BatchGet specifics (AIP-231)

- **Must** be atomic: all succeed or all fail, no partial success. Use List (AIP-132) when partial results are needed.
- If the batch spans locations and any location is down, the request **must** fail. Contrast: List across collections returns `unreachable` (AIP-217).
- Empty `names` **should** return `INVALID_ARGUMENT`.
- Response order **must** match the order of `names` in the request.
- **Should not** paginate.

### BatchDelete specifics (AIP-235)

- Filter-based matching **must not** be supported. (The nested-`requests` form words it as "must not ... unless it is infeasible to support critical use cases without it", and then points to AIP-165 Purge.)

## Atomic vs. partial success (AIP-233/234/235, rewritten 2025-03-06)

- Create/Update/Delete **may** be atomic or partial-success. AIP guidance: simple pass-through DB transactions **should** be atomic. Methods that manage complex resources **should** use partial success. Also weigh whether a user would rather have one bad item fail the whole batch.
- **Synchronous batch Create/Update/Delete must be atomic.** An OK status cannot express partial failure. Adding a failure field later is breaking, because existing clients read OK as "all done".
- **Asynchronous (LRO)** batch **may** be atomic or partial-success.
- LRO batch: both `response_type` and `metadata_type` **must** be set. `metadata_type` **must** be `<RpcName>OperationMetadata` (e.g. `BatchCreateBooksOperationMetadata`), or `Batch…OperationMetadata` if shared by several batch methods. A generic `OperationMetadata` does not satisfy this.
- If partial success is supported, the metadata **must** have `map<int32, google.rpc.Status> failed_requests`:
  - The key is the index in the request's `requests` field.
  - The value **must** mirror the error the singular standard method would return.
  - Transient errors the server will retry **must not** appear in `failed_requests`.
  - If every item fails, `Operation.error` **must** be `ABORTED` with message `"None of the requests succeeded, refer to the Batch…OperationMetadata.failed_requests for individual error details"`.
  - The metadata **may** carry progress fields.
- The AIP rejected `repeated google.rpc.Status` (no item mapping), request-ID keys (conflicts with AIP-155 idempotency), and echoing requests back (data sensitivity).

### Adopting partial success on an existing method

- Default behavior **must** stay atomic.
- LRO method: add `bool return_partial_success` (**must**) and `failed_requests` (**must**). When it is true the API should allow partial success; otherwise it stays atomic.
- Synchronous method: the existing version **must not** adopt partial success. A new API version **must** be created that returns an `Operation`.

## Purge: criteria-based delete (AIP-165)

- Most APIs **should** use only Delete/BatchDelete and **should not** delete by criteria. Accidental mass, irreversible deletion is the risk. Purge **may** be offered, and **should** be used only when BatchDelete is insufficient (thousands+ of resources).
- RPC **must** begin with `Purge` (rest **should** be plural). Request **must** be `<RpcName>Request`. It **must** return an LRO resolving to `<RpcName>Response`. It **must** be `POST` with `body: "*"`, path **should** be the collection (`.../books:purge`). `parent` **should** be in the URI, with `-` for cross-parent (should, AIP-159).
- `string filter` **must** be present, **must** use AIP-160 List filter semantics, and **should** be `REQUIRED`. `"*"` **may** mean "everything" (added 2025-07-23).
- `bool force` **must** be present, even if count/sample fields are omitted. If `force` is not set, the API **must not** delete and **must** return a count and a sample of what would be deleted.
- `int32 purge_count` **should** be in the response. It **may** be an estimate; document it if so. `repeated string purge_sample` **should** be filled only when `force` is false. About 100 is a rule of thumb. Document the size (as a maximum) and whether the sample is random or deterministic.

## HTTP/REST translation

- BatchGet: `GET /v1/publishers/p1/books:batchGet?names=publishers/p1/books/a&names=publishers/p1/books/b` (repeated query params). Long `names` lists can exceed URL limits. AIP-231 still says `GET` **must** be used. AIP-136 (2026-06-09) now lets retrieval *custom* methods use `POST` when the payload could exceed URL limits, but AIP-231 was not amended. Flag a `POST :batchGet` as a deviation from AIP-231 with a documented justification, not as compliant and not as a hard error.
- BatchDelete uses `POST` because the request needs a body. `DELETE` with a body has no defined semantics in HTTP (RFC 9110) and is dropped by some intermediaries. (general practice, not an AIP rule)
- A synchronous atomic batch returns one error for the whole call, typically the failing item's error (e.g. 400/404/409). The AIPs do not specify which code. HTTP `207 Multi-Status` or per-item status arrays in a synchronous response are partial success, which AIP-233/234/235 forbid for sync methods.
- In an LRO, the all-failed case is `error.code: 10` (ABORTED) inside a `200` `GetOperation` response. It is not an HTTP 409 on the poll.
- Idempotency: AIP-155 `request_id` is roughly the `Idempotency-Key` header (general practice; see `idempotency.md`). AIP-233/234/235 rejected keying failures by per-item request ID, partly because it could conflict with AIP-155 when per-item idempotency across batches cannot be guaranteed.

## Recent changes

- **2026-06-09 (AIP-136)**: POST allowed for data-retrieval custom methods with large payloads (see BatchGet note above).
- **2025-07-23 (AIP-165)**: Filter wildcard `"*"` explicitly permitted.
- **2025-03-06 (AIP-233/234/235)**: Partial success allowed for async batch, sync stays atomic. Adds the `failed_requests` map, the all-fail `ABORTED` rule, and the `return_partial_success` adoption path. Older advice ("batch must always be atomic" or "should be atomic, else document partial failure") is wrong now. AIP-233 first allowed partial success on 2023-04-18.

## Review checklist

- **Breaks clients or loses data**
  - Sync batch with partial success or a per-item status array (must be atomic). Clients treat OK as "all applied".
  - An existing sync batch gains partial success in place (must not; new version with LRO).
  - LRO partial success without `failed_requests` keyed by index, or an all-failed batch reported as success.
  - BatchGet returns results out of order, drops missing items, or partially succeeds (must be atomic and ordered).
  - Batch `parent` mismatch silently accepted (must fail). AIP-231 says `parent` exists partly to allow a single permission check, so accepting a mismatch can become an authorization hole.
  - BatchDelete or Purge with no dry run: filter-based BatchDelete (must not), or Purge without `force` (must).
  - Existing LRO batch switched to partial success by default instead of via `return_partial_success`.
- **Convention / polish**
  - Wrong suffix/verb (`DELETE` for batchDelete, `POST` for batchGet without justification).
  - Generic `OperationMetadata` as `metadata_type` (must be `<RpcName>OperationMetadata`).
  - Maximum batch size not documented on the field (should).
  - Extra required fields on the batch request (must not).
  - Hoisted unique fields (create IDs, etag).

## Common mistakes

- Attributing per-item authorization to AIP-231. AIP-231 says only that the `parent`
  field can permit a single permission check. Checking authorization for each requested
  name is general practice, not an AIP-231 rule.

- Citing AIP-235 for all batch methods.
- "Batch methods should be atomic; document partial failure otherwise." Outdated. Sync: **must** be atomic. Async: **may** be partial, with a fixed reporting shape.
- "Oversized batch must return INVALID_ARGUMENT." No AIP says this. The only INVALID_ARGUMENT rule is for empty `names` on BatchGet (should).
- "Batches should be scoped to one parent." Not an AIP rule. `-` **may** span parents.
- "Child parent should match." It **must**, if the batch parent is set.
- "Response order should match." For BatchGet it **must**. The other batch AIPs state no ordering rule.
