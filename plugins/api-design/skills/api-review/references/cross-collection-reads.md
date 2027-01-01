# Reading Across Collections and Unreachable Resources

Sources: [AIP-159: Reading across collections](https://google.aip.dev/159), [AIP-217: Unreachable resources](https://google.aip.dev/217)

Related: List (AIP-132), filtering (AIP-160), field behavior `UNORDERED_LIST` (AIP-203), resource names (AIP-122), BatchGet atomicity (AIP-231, see `batch-methods.md`).

## Reading across collections (AIP-159)

APIs **may** let users pass `-` as a wildcard collection ID in a List: `GET /v1/publishers/-/books?filter=...`.

- The URI pattern **must** still use `*` and accept a real collection ID. It **must not** hard-code `-`.
- The method **must** explicitly document that `-` is supported.
- Returned resources **must** use canonical names with the real parent IDs, never `-`.
- List across collections **may** be supported even if child IDs are not unique across parents. Get across collections **must not** be supported if child IDs could collide.
- Cross-parent requests **should not** support `order_by`. If they do, the field **must** document that ordering is best effort.
- If listing across collections can partially fail because a parent is unreachable (e.g. listing across locations), the method **must** follow AIP-217.

### Unique resource lookup (AIP-159)

- APIs **may** allow `GET /v1/publishers/-/books/{book}` when the book ID is unique across parents.
- Same rules: the pattern uses `*`, not a hard-coded `-` (must). The behavior is documented (must). The response name is canonical (must), e.g. `publishers/123/books/456`, not `publishers/-/books/456`.
- The resource ID **must** be unique "within parent collections" (AIP-159's wording). In practice that means no two parents may hold the same child ID.

## Unreachable resources (AIP-217)

If a read method can partially fail because some resources are temporarily unreachable, the response **must** include a field to say so:

```proto
message ListBooksResponse {
  repeated Book books = 1;
  string next_page_token = 2;
  repeated string unreachable = 3 [(google.api.field_behavior) = UNORDERED_LIST];
}
```

- The field **must** be `repeated string` and **should** be named `unreachable`.
- Entries **must** be the names of the unreachable resources, or of what blocked access (e.g. the location, if a whole location is down).
- Entries **must** be *service-relative* names (`shelves/scifi1/books/starwars4`). They **must not** be full resource names (`//library.googleapis.com/...`), URIs, parent-relative names or bare IDs.
- The response **must not** give any other information about why something was unreachable. No per-entry error reasons.
- The service **must** let the user make a more specific request that returns a detailed error (e.g. Get or List aimed at the unreachable parent). It **must** also let the user repeat the original call with more restrictive parameters.
- Entries **may** be heterogeneous (locations mixed with individual resources). The field comment **should** list what kinds of names can appear and say the list might grow.
- The list **must** be unordered and **must** be annotated `UNORDERED_LIST` (AIP-203).
- If one unreachable parent means no data can be returned at all (e.g. a List of a single publisher that is down), the service **must** fail the whole request with an error.

### Pagination (AIP-217, changed 2024-07-26)

For each page, if the service finds unreachable resources, it **must**:

- Put them in that page's `unreachable`, scoped as appropriately as possible (zone vs. whole region). They **must** be included regardless of restrictive paging parameters such as `order_by`.
- On a later page, include previously unreachable results that have recovered, if the paging parameters (including documented default ordering) allow it. If an identical request is repeated after recovery, those results **must** be returned within the paging constraints.
- Cap the number of entries per response at a documented maximum (**must** be documented on the `unreachable` field), independent of `page_size`, after up-scoping names.
- Existing APIs **may** keep their older pagination behavior if changing it would be incompatible (AIP-180). They **must** document that behavior on the field.

### Adopting partial success in an existing API (AIP-217, added 2024-07-19)

This applies when an existing method currently fails if anything is unreachable. To move to the `unreachable` pattern it **must**:

- Keep the failing behavior as the default.
- Add `bool return_partial_success` to the request and the standard `repeated string unreachable` to the response, **both in the same change**.
- When `return_partial_success = true`, populate `unreachable` as described above (must).
- If `return_partial_success = true` is sent on a request scoped beyond what the API can report (e.g. a single-parent request when partial success is only supported across collections), the API **should** return `INVALID_ARGUMENT` with details. The supported granularity **must** be documented on the `return_partial_success` field.

For a new method, AIP-217 only requires the `unreachable` field. The opt-in flag is mandated for the brownfield case.

## HTTP/REST translation

```
GET /v1/projects/p1/locations/-/instances?pageSize=50&returnPartialSuccess=true
200 { "instances": [...], "nextPageToken": "…",
      "unreachable": ["projects/p1/locations/us-east1"] }
```

- `-` is a literal path segment. The server must route it through the same `{parent=projects/*/locations/*}` template, not a separate endpoint. (follows from AIP-159's "must not hard-code `-`")
- A partial page is `200 OK`. Clients must check `unreachable` before treating the page as complete. (general practice, not an AIP rule)
- For an all-unreachable single-parent request, AIP-217 requires an error but does not name the code. `UNAVAILABLE` (HTTP 503) is the usual choice for a temporarily unreachable backend. (general practice, not an AIP rule)
- Contrast: BatchGet across locations **must** fail if any location is down (AIP-231). Only List-style reads use `unreachable`.

## Recent changes

- **2024-07-29**: AIP-217 reformatted. Made the entry format explicit: service-relative names only.
- **2024-07-26**: AIP-217 pagination rewritten. Earlier guidance treated `unreachable` entries like paged results, so users had to page to the end to see them. Now they are reported on every page where they occur, alongside results.
- **2024-07-19**: AIP-217 added brownfield adoption (`return_partial_success`, added together with `unreachable`; default unchanged).
- (2026-06-10, AIP-217: typo fix only, no rule change.)

## Review checklist

- **Breaks clients or hides data loss**
  - Cross-collection List can silently omit a down location (no `unreachable`). Clients believe the list is complete (must include the field).
  - An existing method switches to partial results by default (must keep failing by default; opt in via `return_partial_success`).
  - `unreachable` added without `return_partial_success`, or the reverse (must be added together).
  - Responses echo `-` in resource names instead of canonical parents (must be canonical). Clients cannot act on the returned names.
  - Get with `-` on IDs that are not globally unique (must not). The result is ambiguous.
  - Single-parent request where the parent is down returns an empty `200` (must be an error).
- **Convention / polish**
  - `unreachable` entries are full names, URIs or bare IDs (must be service-relative).
  - Per-entry error details (must not). Point users to a targeted Get/List instead.
  - `unreachable` lacks `UNORDERED_LIST`, or has no documented maximum or entry kinds.
  - `order_by` on cross-parent List without a "best effort" note (should not support; must document if supported).
  - `-` support not documented on the method (must).

## Common mistakes

- Saying `unreachable` is reported only at the end of pagination. That was the pre-2024-07-26 model. It is now per page.
- Adding reason codes to `unreachable` ("helpful"). AIP-217 forbids any extra information in the response.
- Applying the `unreachable` pattern to BatchGet. AIP-231 requires atomic failure.
- Claiming `return_partial_success` is required on every method with `unreachable`. It is required for brownfield adoption.
- Treating `-` in the URI template (`publishers/-/books`) as correct. The template keeps `*`. `-` is a runtime value.
