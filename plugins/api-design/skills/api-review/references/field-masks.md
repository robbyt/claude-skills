# Field Masks

Sources: [AIP-161: Field masks](https://google.aip.dev/161), [AIP-134: Standard methods: Update](https://google.aip.dev/134)

Related: partial responses and read masks (AIP-157, see `partial-responses.md`), repeated-field update strategies (AIP-144, see `repeated-fields.md`), output-only and immutable fields (AIP-203, see `field-behavior.md`), full Update method rules (see `standard-update.md`).

## Core rules (AIP-161)

- A field that represents a field mask **must** use `google.protobuf.FieldMask`. Masks are most common on Update (AIP-134).
- Paths **must** be relative to the resource: `title`, `author.given_name`, not `book.title`.
- Use `.` for traversal. A user **must** be able to name a whole field or one of its subfields: `author` and `author.given_name` are both valid.
- Read-write consistency **must** hold when a mask is present:
  - Update with mask M, then read with M: the exact same data **must** come back. Output-only fields are the exception.
  - Read with M, then update with the returned data and M: this **must** be a no-op.
  - So any mask that is valid for reads **must** be valid for writes, and the other way round.
- Read masks as a field on the request (`FieldMask read_mask`) are **DEPRECATED** (AIP-161). See AIP-157: use a view enum or a side-channel mask.

## Repeated, map, and wildcard paths (AIP-161)

- A repeated field **must** be addressable as a whole (`authors`).
- Indexing into a repeated field (`authors.0`) **must not** be permitted, and it **must** return `INVALID_ARGUMENT`. So an update can only replace the entire list (AIP-144).
- Non-standard extensions, which standard protobuf libraries do not support. A service that chooses to support them must write its own parsing:
  - Map entry paths: `reviews.smith`, or backtick-escaped `` reviews.`John Smith` `` (**may**).
  - Collection wildcards: `authors.*.given_name` (**may**).
- Without the map extension, an update mask can only replace a map field as a whole.

## Output-only and invalid entries (AIP-161)

- Output-only fields named in an update mask, directly or through a parent message, **must** be ignored, even if the input clears or changes them. This lets the same mask work for input and output.
- On reads, the service **may** ignore entries that cannot exist, such as an unknown field name.
- On writes, the service **should** return `INVALID_ARGUMENT` for entries that cannot exist. It **may** permit deletions.
- Immutable fields in an update mask: ignore them if the value is unchanged, and return `INVALID_ARGUMENT` if a change is requested (both **should**, AIP-203).

## `update_mask` on Update (AIP-134)

| Case | Rule |
|---|---|
| Field named anything other than `update_mask`, or not a `FieldMask` | Violates a **must** (if partial update is supported) |
| `update_mask` omitted | **must** be treated as an implied mask of all populated fields (fields with a non-empty value) |
| `update_mask` present with `paths: []` | **should** be a no-op that returns the existing resource unmodified |
| `update_mask: "*"` | **must** be supported; means full replacement (like `PUT`) |
| `update_mask: "title,rating"` | Update only those fields. Listed fields sent empty are cleared |

- `update_mask` **must** be optional (this became a **must** on 2024-03-14).
- The method **should** support partial update, and the HTTP verb **should** be `PATCH`. If the method only ever does full replacement, `PUT` **may** be used, but AIP-134 strongly discourages it.
- `*` is an API-level convention. Standard protobuf FieldMask utilities reject it, so the service must implement full replacement itself.
- `*` is not risk-free. A client that sends `*` without knowing about fields added later will wipe them. This is the same data-loss case that AIP-134 uses to argue against `PUT`. AIP-134: "it is safest to explicitly specify the fields to update rather than use `*`". Producers need to think about new mutable fields. Consumers should use `*` only when they accept the risk.
- To clear a field, the client must name it in the mask. With the implied mask, an empty value means "not populated", so nothing changes.

## REST / JSON translation

- In proto3 JSON, a `FieldMask` is one comma-separated string of lowerCamelCase paths: `"title,author.givenName"` (protobuf JSON mapping, not an AIP rule).
- With HTTP transcoding, `update_mask` is usually a query parameter, because the body is the resource: `PATCH /v1/publishers/1/books/2?updateMask=title,author.givenName` (general practice).
- JSON Merge Patch (RFC 7396) has no mask. Keys that are present get updated, `null` deletes, and arrays are replaced whole. The AIP model differs: the mask, not key presence, decides what is written, and `null` has no special meaning. If a plain JSON API uses Merge Patch, review it against RFC 7396, not AIP-134 (general practice, not an AIP rule).
- For response field selection (`fields=` system parameter, `X-Goog-FieldMask` header), see `partial-responses.md`.

## Review checklist

- Update has no `update_mask`. Breaking-risk: the contract becomes full replacement, so old clients wipe newly added fields (data loss). Violates AIP-134 if partial update is claimed.
- `update_mask` marked `REQUIRED`. It violates AIP-134's must-be-optional, and clients that omit it get errors (medium). It doesn't cause full replacement.
- Omitted mask treated as `*`, or empty `paths: []` treated as "update everything". Data loss: fields the client never sent get cleared.
- Clients or SDK helpers that default to `*`. Data loss when fields are added later. Recommend explicit paths.
- Output-only fields in a mask cause errors or get written. Must be ignored (AIP-161). If they are rejected, round-tripping a GET result breaks.
- Index paths (`tags.0`) accepted, or map/wildcard paths accepted without documentation. Non-standard behavior. Check that the service has its own parser and that reads and writes stay consistent.
- Mask valid on write but rejected on read (or the other way round). Violates the read-write consistency **must**.
- Paths prefixed with the request field (`book.title`). Violates the "relative to the resource" **must**. Clients written against the standard libraries will break.
- A new `read_mask` request field. Deprecated, see `partial-responses.md`.

## Common mistakes

- Treating "omitted" and "empty" masks as the same thing. They behave differently (AIP-134).
- Saying that output-only fields in a mask "should" be ignored. It is a **must** (AIP-161, updated 2023-10-18).
- Recommending `read_mask` on Get/List requests as current practice. AIP-161 and AIP-157 mark it **DEPRECATED** for Google APIs, and view enums became the primary pattern on 2026-10-08 (AIP-157).
- Saying that invalid paths must always return `INVALID_ARGUMENT`. That is a **should**, and only for writes. Reads **may** ignore them. Repeated-field indexing is the case with a **must** `INVALID_ARGUMENT`.
- Saying that map-key paths or `authors.*.x` wildcards are standard AIP-161 features. Since 2026-10-08 they are non-standard extensions.
- Saying that `*` is a "safe full update". AIP-134 warns against it.
- Saying that the server always returns `name` with a mask. Neither AIP-161 nor AIP-157 says so.

## Recent changes

- 2024-03-14 (AIP-134): `update_mask` optionality became a **must**.
- 2024-12-03 (AIP-134): caveats added on `*` full replacement: it is risky, and explicit paths are safest.
- 2026-10-08 (AIP-161, AIP-134): aligned with standard protobuf libraries. Repeated fields are leaf-only. Map-key traversal and mid-path wildcards moved to non-standard extensions. `*` was clarified as an API convention that standard libraries do not recognize.
