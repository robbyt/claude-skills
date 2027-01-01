# Pagination and Filtering

Sources: [AIP-158: Pagination](https://google.aip.dev/158), [AIP-160: Filtering](https://google.aip.dev/160). Related: [AIP-132: List](https://google.aip.dev/132) (ordering, List field rules), [AIP-136: Custom methods](https://google.aip.dev/136), [AIP-127: HTTP transcoding](https://google.aip.dev/127)

## Pagination (AIP-158)

- RPCs returning collections **must** be paginated *from the start*. Adding pagination later is a breaking change: callers that got everything now get only page 1, and client libraries change method signatures.
- Pagination **must** actually be enforced with a finite default. An in-memory implementation (fetch all, then page) is acceptable for small collections.
- The response **must not** be streaming.

Request:
- Collection requests **should** define `int32 page_size` and `string page_token`. For standard List, AIP-132 makes both **must**.
- `page_size` **must not** be required. Omitted or `0` → the API picks a default, which it **should** document, and it **must not** error. The docs **may** promise only "a sensible default", and that default **may** change over time (AIP-132).
- Above max → **should** coerce down to the max. Negative → **must** return `INVALID_ARGUMENT` (AIP-132 extends this to any invalid value).
- `page_token` **must not** be required.
- If `page_size` changes between pages, the service **must** honor the new size. Callers are expected to keep all other arguments the same. If any differ, the API **should** return `INVALID_ARGUMENT`.

Response:
- The results field **should** be first, field number 1, repeated. `next_page_token` **should** be defined (AIP-132: **must** for List).
- The API **may** return fewer results than requested, **including zero**, before the end of the collection.
- At the end of the collection `next_page_token` **must** be empty. This is the *only* end-of-collection signal; a short or empty page is not one.
- If not at the end, or the API can't tell in time, it **must** return a `next_page_token`.
- `total_size` (`int32`/`int64`) **may** be included. It **may** be an estimate, which **should** be documented. AIP-132: it **should** reflect the count after filtering.

Skipping:
- The request **may** define `int32 skip`. It **must** count individual resources, not pages. With a page token, the skip applies from the token's position.
- If a skip can't be fulfilled (e.g. a slow query over a huge dataset), the response **must** be `200 OK` with an empty page. The rationale: return a `next_page_token` so the client keeps going while the service catches up. If the skip is *known* to pass the end, the response **must not** include `next_page_token`.

Token opacity and security:
- Page tokens **must** be opaque, URL-safe, and not user-parseable. Base-64 of a transparent token (e.g. an offset or JSON) is **not** enough.
- For tokens that need no DB storage and hold no sensitive data, the API **may** send a base-64 serialized internal proto.
- Tokens **must** only say where to continue. They **must not** grant authorization, and authorization **must** be checked on every request whether or not a token is present.
- APIs that store tokens server-side **may** expire them after a reasonable time (rule of thumb: three days) and need not document this. AIP-158 names no error code for an expired token. `INVALID_ARGUMENT` is a reasonable choice (general practice, not an AIP rule).
- Signing or encrypting self-contained tokens to prevent tampering is general practice, not an AIP rule.

## Ordering (AIP-132)

- **May** be supported via `string order_by`: comma-separated fields, ascending by default, `" desc"` per field, spaces insignificant, `.` for subfields.
- Order **should** use the type's natural comparator. A different ordering **may** be used but **must** be documented (2025-02-25). `Timestamp` compares as time, `Duration` as quantity.
- Stable pagination needs a deterministic tiebreaker (e.g. append `name`) so pages don't skip or repeat rows (general practice, not an AIP rule).

## Filtering (AIP-160)

- APIs **may** offer filtering on List **or similar collection queries such as Search**. If they do, they **should** follow AIP-160's syntax (formal EBNF grammar) and **should** use exactly one `string filter` field.
- AIP-160 filters are *not* defined as deterministic: "List Filters have fuzzy matching characteristics with support for result ranking and scoring". For deterministic evaluation, AIP-160 points to CEL.
- The "same results for every authorized user" rule is AIP-132 (**should**, List only; Search is relaxed). It is not AIP-160.

| Operator | Meaning / rule |
|---|---|
| bare literal `Hugo` | **Should** match anywhere in field values; the API **may** limit the fields but **must** document which. `Victor Hugo` ≈ fuzzy `Victor AND Hugo`. |
| `AND`, `OR` | **Should** be provided. **`OR` binds tighter than `AND`**: `a AND b OR c` = `a AND (b OR c)`. Docs **should** encourage parentheses but **should not** require them. |
| `NOT`, `-` | **Should** be provided. If negation is supported, both forms **must** work (`NOT a`, `-a`). |
| `= != < > <= >=` | **Should** be provided for strings, numbers, timestamps, durations; **should not** be provided for booleans or enums. (The AIP's own table uses `a = true`, so in practice flag *ordering* operators on bools/enums; reviewer judgment, not an AIP rule.) Field name **must** be on the left; the right side takes only literals and logical operators. |
| `*` in string equality | **Should** be supported as a wildcard: `name = "*.foo"` means ends with `.foo`. This is how to do partial string match. |
| `.` traversal | **Should** be provided. **Must** use resource field names. **Must not** traverse repeated fields except with `:`. Unknown field → **should** be `INVALID_ARGUMENT`. Unset non-primitive in the chain → the entry **should not** match, even for `!=`. |
| `:` has | **Must** be provided. `r:42` means repeated field `r` contains 42. `r.foo:42` means some element has `foo = 42`. `m:foo` or `m.foo:*` means map key present. `m.foo:42` is a value match. `x:*` means a top-level field is present. No indexing (`r[0]`, `r.0` are invalid). |
| `fn(args)` | Functions **may** be defined and **must** be documented. |

Literal typing: enums use their case-sensitive string names; booleans are `true`/`false`; durations are `20s` / `1.2s`; timestamps are RFC-3339 (`"2024-01-01T00:00:00Z"`). `true`/`false`/`null` mean something only next to a typed field.

Limits and validation:
- Extra restrictions (e.g. a cap on clause count) **may** be added, **must** be documented, and **must not** contradict AIP-160.
- Non-compliant or schematically invalid filters **should** return `INVALID_ARGUMENT`. Wherever validation is relaxed, the API **must** document it.
- Schematic validity means referenced fields **must** exist, values **must** match the field type (`age=hello` is invalid for `int32 age`), enum values **must** be valid, and standard types **must** be in the documented format.

## REST / plain-JSON translation

- `GET /v1/publishers/p1/books?pageSize=20&pageToken=abc&filter=rating%3E3&orderBy=title` returns `{"books":[...],"nextPageToken":"...","totalSize":"123"}`. Query params use lowerCamelCase (AIP-127). An `int64` total is a JSON string under the proto3 JSON mapping.
- Standard List **must** be `GET` with no body. If a filter could exceed URL limits, a *custom* retrieval method (e.g. `:search`) **may** use `POST` with a body (AIP-136, 2026-06-09).
- `Link: rel="next"` headers (RFC 8288), `limit`/`offset`, and `cursor` params are common plain-HTTP styles (general practice). Map them as `page_size` ↔ `limit`, `page_token` ↔ `cursor`, and `skip` ↔ `offset` (in resources).

## Recent changes

- **2026-06-09 (AIP-136):** POST allowed for retrieval custom methods whose request may exceed URL limits.
- **2025-10-03 (AIP-160):** clarified `:*` top-level presence checks.
- **2025-07-08 (AIP-158):** clarified the degraded-`skip` response (200 with an empty page; omit token only when known past the end).
- **2025-02-25 (AIP-132):** non-natural `order_by` ordering **must** be documented.
- **2025-01-07 (AIP-160):** unset field in a traversal chain → no match, including `!=`.
- **2024-12-11 (AIP-160):** invalid-filter guidance moved to Validation (**should** `INVALID_ARGUMENT`; relaxed validation **must** be documented).

## Review checklist

High impact:
- Unpaginated collection endpoint, or a default page size of "all" (retrofitting breaks callers).
- Clients (or SDK code) treat a short or empty page as the end instead of checking `next_page_token` (silent data loss). The server is allowed to return short pages.
- Transparent or guessable tokens (offsets, base-64 JSON): clients will depend on the format. Worse: tokens that carry authorization or skip per-request authz checks.
- `page_size` required or `0` rejected.
- Filter on fields the caller can't otherwise see, or filter that bypasses per-resource authorization (data leak; general practice).

Medium:
- No deterministic order under pagination (duplicates/skips across pages; general practice).
- Changed filter/order between pages silently accepted (should be `INVALID_ARGUMENT`).
- Bespoke structured filter fields (`author_eq`, `min_rating`) instead of one `filter` string: each new criterion is an API change.
- Relaxed filter validation or supported-field subset undocumented.
- `total_size` estimated without saying so.

Convention / polish:
- Oversize `page_size` rejected instead of coerced.
- Filtering/ordering added with no demonstrated need (removal later is breaking).
- Missing `OPTIONAL` field_behavior on `page_size`/`page_token`/`filter` (AIP-203 requires annotating request fields; the AIP samples omit it).

## Common mistakes

- "All parameters except `page_token` must match." Wrong: `page_size` may change and **must** be honored; other mismatches **should** be `INVALID_ARGUMENT`.
- "Tokens should expire; expired tokens must return `INVALID_ARGUMENT`." AIP-158 says tokens **may** expire, documentation is not required, and no error code is specified.
- "Invalid filters **must** return `INVALID_ARGUMENT`." It is **should**. The **must** is documenting relaxed validation.
- Using `title : "Poppins"` for substring match. `:` is "has" for repeated fields, maps, and messages. Use `title = "*Poppins*"`.
- Assuming `AND` binds tighter than `OR`. In AIP-160 it is the reverse.
- Calling AIP-160 filters deterministic or List-only.
- "Cursor pagination can't skip." AIP-158 allows an optional `skip` (in resources, not pages).
