# Standard Methods: Get and List

Sources: [AIP-131: Get](https://google.aip.dev/131), [AIP-132: List](https://google.aip.dev/132). Related: [AIP-158: Pagination](https://google.aip.dev/158), [AIP-160: Filtering](https://google.aip.dev/160), [AIP-157: Partial responses](https://google.aip.dev/157), [AIP-193: Errors](https://google.aip.dev/193), [AIP-211: Authorization checks](https://google.aip.dev/211)

Pagination and filter syntax are covered in `pagination-and-filtering.md`.

## Get (AIP-131)

```proto
rpc GetBook(GetBookRequest) returns (Book) {
  option (google.api.http) = { get: "/v1/{name=publishers/*/books/*}" };
  option (google.api.method_signature) = "name";
}
```

- APIs **must** provide a Get method for resources (made a must 2023-03-17).
- RPC name **must** begin with `Get`; the rest **should** be the singular resource message name.
- Request message **must** be named `{Rpc}Request`. Response **must** be the resource itself (no `GetBookResponse`).
  - Response **should** usually be the fully-populated resource unless there is a reason for a partial response (AIP-157).
- HTTP verb **must** be `GET`. There **must not** be a `body`.
- URI **should** contain one variable, the resource name, and that field **should** be called `name`. It **should** be the only path variable; other params **should** be query params.
- There **should** be exactly one `method_signature`, `"name"`.
- Request: a resource name field **must** be included (**should** be called `name`, **should** be annotated `REQUIRED`, **must** carry a `resource_reference` to the type). Its comment **should** document the pattern.
- Request **must not** contain other required fields and **should not** contain other optional fields except those defined by another AIP (e.g. a `view` enum from AIP-157).

## List (AIP-132)

```proto
rpc ListBooks(ListBooksRequest) returns (ListBooksResponse) {
  option (google.api.http) = { get: "/v1/{parent=publishers/*}/books" };
  option (google.api.method_signature) = "parent";
}
message ListBooksRequest {
  string parent = 1 [(google.api.field_behavior) = REQUIRED,
    (google.api.resource_reference).child_type = "library.googleapis.com/Book"];
  int32 page_size = 2;
  string page_token = 3;
}
message ListBooksResponse {
  repeated Book books = 1;
  string next_page_token = 2;
}
```

Method shape:
- APIs **must** provide List unless the resource is a singleton (AIP-156).
- RPC name **must** begin with `List`; the rest **should** be the plural resource name. Request and response **must** be `{Rpc}Request` / `{Rpc}Response`.
- HTTP verb **must** be `GET`; `body` **must** be omitted.
- The collection **should** map to the URI path; the parent **should** be called `parent` and **should** be the only path variable. The collection identifier (`books`) **must** be a literal.
- `method_signature`: for non-top-level resources, exactly one, `"parent"` (**should**). For top-level resources, **should** be none or exactly one with value `""`.

Request:
- `parent` **must** be included unless the resource is top-level; **should** be called `parent`, **should** be `REQUIRED`, **must** identify the child resource type.
- `page_size` and `page_token` **must** be on all List requests (AIP-132; AIP-158 states the general collection rule as **should**).
  - `page_size` comment **should** document the max and the default (when omitted or `0`). The API **may** say only "a sensible default", and that default **may** change.
  - Above max: **should** coerce to max. Negative or otherwise invalid: **must** return `INVALID_ARGUMENT`.
- **May** add `string filter` and `string order_by`. **Must not** add other required fields; **should not** add optional fields not defined by an AIP.
- The AIP-132/158 samples leave `page_size`/`page_token` unannotated, but AIP-203 says every request field **must** carry a `field_behavior` (here `OPTIONAL`). Flag a missing annotation as convention, not a functional bug.

Response:
- **Must** have exactly one repeated field of the resources; **should not** have other repeated fields unless another AIP defines them (e.g. `unreachable`, AIP-217).
- Resources **should** usually be fully populated unless a partial response is justified (AIP-157).
- `next_page_token` **must** be present; **must** be set if more pages exist and **must not** be set on the final page.
- **May** include `int32`/`int64 total_size`. It **may** be an estimate (the field **should** say so) and **should** reflect the count after filtering.

Semantics:
- List **should** return the same results for any user allowed to call List on the collection. Search methods are more relaxed on this.
- APIs with soft delete **should not** include deleted resources by default and **should** offer `bool show_deleted`.

### Ordering (AIP-132)

- **May** support ordering; if so, **should** use `string order_by`.
- Value **should** be a comma-separated list of fields; default ascending; append `" desc"` per field (`"foo desc, bar"`). Extra spaces are insignificant. Subfields use `.` (`address.street`).
- Order **should** follow the field type's natural comparator. A different ordering **may** be used but **must** be documented in the `order_by` definition. `Timestamp` compares as time, `Duration` as quantity.
- Only add ordering or filtering when there is an established need: adding later is safe, removing is breaking.

## Errors (AIP-193, AIP-211)

- No permission, whether or not the resource exists: **must** return `PERMISSION_DENIED` (403). Permission **must** be checked before existence.
- Permission OK but resource (or parent, for List) missing: **must** return `NOT_FOUND` (404).
- AIP-211: if authorization can't be determined because the resource doesn't exist, the service **should** check the permission to read children on the parent and return `NOT_FOUND` if that passes.

## REST / plain-JSON translation

- Get: `GET /v1/publishers/p1/books/b1`. List: `GET /v1/publishers/p1/books?pageSize=50&pageToken=...&filter=...&orderBy=...`. Query params use lowerCamelCase JSON names (AIP-127). Response JSON uses `nextPageToken`, `totalSize`.
- gRPC → HTTP: `PERMISSION_DENIED` 403, `NOT_FOUND` 404, `INVALID_ARGUMENT` 400.
- RFC 9110 permits answering 404 instead of 403 to hide existence (GitHub does this). AIP-211 explicitly rejects that practice and requires 403. Say which convention you are applying (general practice vs AIP).
- Conditional GET (`ETag` / `If-None-Match` → 304) is HTTP caching practice. No AIP requires it (general practice, not an AIP rule).

## Recent changes

- **2025-02-25 (AIP-132):** non-natural ordering **must** be documented; well-known types compare as their represented type.
- **2026-10-08 (AIP-157):** view enums (`BASIC`/`FULL`) are now the primary partial-response pattern; field masks are the alternative and **should** travel in a side channel (query param, header, gRPC metadata). A `read_mask` field on the request message is **deprecated** for Google APIs and kept only as historical/external guidance (reinstated as such 2025-06-16). Do not recommend adding `read_mask` to Get/List requests as the AIP default.
- **2026-06-09 (AIP-136):** a data-retrieval *custom* method **may** use `POST` if the request could exceed URL limits. Standard List still **must** be `GET` with no body.

## Review checklist

High impact (breaks clients or loses data):
- List with no pagination, or pagination fields present but not enforced (unbounded default). Adding pagination later is a breaking change (AIP-158).
- `next_page_token` empty while more results exist: clients stop early and silently miss data.
- `page_size` required, or `0`/omitted rejected: breaks callers that omit it.
- 404 returned to callers without permission in an AIP-style API (AIP-193/211 say 403; it leaks existence only if other paths return 403), or 403/404 order reversed.
- Get/List request with extra required fields (breaks generated clients and method signatures).

Medium:
- `total_size` is an estimate but not documented as one.
- Custom `order_by` semantics not documented.
- Soft-deleted resources shown in List by default; no `show_deleted`.
- List results vary by caller identity beyond permission to the collection (should be same results).

Convention / polish:
- Wrapper response for Get (`GetBookResponse`), non-`name`/`parent` field names, missing `method_signature`, `Get`/`List` naming.
- `filter`/`order_by` added without a demonstrated need (removal later is breaking, so it's a lock-in cost).

## Common mistakes

- Claiming AIP-211 (or AIP-193) endorses 404 to hide existence. It says the opposite; only RFC 9110 allows that.
- Calling `total_size` required. It is **may**.
- Saying every parameter except `page_token` **must** match across pages. `page_size` may change and **must** be honored; other changes **should** get `INVALID_ARGUMENT` (AIP-158).
- Treating oversize `page_size` as an error. It **should** be coerced.
- Citing AIP-158 for `order_by`. Ordering is AIP-132; filtering is AIP-160.
- Saying List "must" return identical results for all users. It is **should**, and Search is relaxed.
- Recommending a `read_mask` request field for partial Get. Current AIP-157 prefers a `view` enum.
