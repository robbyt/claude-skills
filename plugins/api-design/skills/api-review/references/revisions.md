# Resource Revisions

Sources: [AIP-162: Resource Revisions](https://google.aip.dev/162). Cross-references: AIP-122 (aliases), AIP-135 (cascading delete), AIP-142 (timestamps).

**Status: AIP-162 is in `draft` state** (approved AIPs are the norm elsewhere in this skill). Cite it as draft guidance. Don't present it with the weight of an approved AIP.

Terminology: *revision* is a historical snapshot of one resource. *Version* means the API version. Don't mix them in field or collection names.

## When to use (AIP-162)

APIs **may** keep a revision history, for example when:
- users need to see older states of a resource, roll back, or diff;
- other resources depend on a specific revision;
- the change of a resource over time must be represented.

General practice, not an AIP-162 rule: a revision history is not a concurrency mechanism. For optimistic concurrency use `etag` (AIP-154), and don't make clients send a revision ID as a write precondition when an etag/`If-Match` would do.

## Shape (AIP-162)

```proto
message BookRevision {
  option (google.api.resource) = { type: "library.googleapis.com/BookRevision"
    pattern: "publishers/{publisher}/books/{book}/revisions/{revision}" };
  string name = 1;
  Book snapshot = 2 [(google.api.field_behavior) = OUTPUT_ONLY];
  google.protobuf.Timestamp create_time = 3 [(google.api.field_behavior) = OUTPUT_ONLY];
  repeated string alternate_ids = 4 [(google.api.field_behavior) = OUTPUT_ONLY];
}
```

- Revisions **should** be a nested collection under the resource. A top-level collection is acceptable when revisions must outlive the parent (they exist after the resource is deleted).
- The message **must** be annotated as a resource (AIP-123) and **must** be named `{ResourceType}Revision`.
- It **must** have a field `snapshot` whose type is the parent resource message. The value **must** be the parent's configuration at the moment the revision was created. The upstream example marks it OUTPUT_ONLY. The rationale: users must not be able to submit a configuration the resource was never in.
- It **must** have `create_time` (AIP-142).
- It **may** have `repeated string alternate_ids`: other IDs the revision is known by (e.g. `latest`).
- Collection name **must** be `revisions`: `publishers/123/books/les-miserables/revisions/c7cfa2a8`.

## Creating revisions

Strategies: on every change, on important system-state changes, or on explicit request. APIs **may** use any of them, and **must** document which one they use.

## Aliases

- **Server-specified:** services **may** reserve IDs such as `latest`. They are read-only and service-managed. If `latest` exists it **must** be the most recently *created* revision. It can differ from the live resource (e.g. the resource changed after the last revision under an on-request strategy).
- **User-specified:** APIs **may** offer `POST /v1/{name=publishers/*/books/*/revisions/*}:alias` with `AliasBookRevisionRequest { name, alias_id }`.
  - `name` **must** be annotated REQUIRED and **must** carry a resource reference. `alias_id` **must** be REQUIRED.
  - Calling it with an `alias_id` that already exists **must** succeed and move the alias to the given revision. This lets clients code against e.g. `published`.
  - The upstream example returns `Book`, not `BookRevision`. This looks unintentional. Don't cite the return type as a rule.
- AIP-122: all data the API returns **must** use the canonical resource name. So a Get on `revisions/latest` should return the real revision ID in `name` (an inference from AIP-122, not stated in AIP-162).

## Rollback

- APIs **should** implement rollback as a `Rollback` custom method: `rpc RollbackBook` mapped to `POST /v1/{name=publishers/*/books/*/revisions/*}:rollback`.
- **Must** use POST. **Should** return a resource revision (`BookRevision`).
- The request **must** have `name` naming the *revision* to roll back to. It **must** be REQUIRED and carry a resource reference.

## Standard methods and children

- Standard methods on revisions **must** follow AIP-131 to AIP-135. On top of that:
  - List **must** default to reverse chronological order. Users can override with `order_by`.
  - If aliases are supported, Delete on an alias name (e.g. `revisions/1.0.2`) **must** remove the alias, not the revision.
- Because revisions are nested, cascading-delete rules apply (AIP-135: **should** offer `force`; without it, Delete of a parent with children fails `FAILED_PRECONDITION`).
- Child resources **may** hang off the resource as a whole, or off a single revision. APIs **should not** nest multiple levels of revisioned resources.

REST mapping (general practice, not an AIP rule): `GET .../books/x/revisions` (newest first), `GET .../revisions/{id|latest}`, `DELETE .../revisions/{alias}` (drops the alias only), `POST .../revisions/{id}:rollback`. In OpenAPI, `:rollback` is a literal path suffix. Some tools need it escaped or modeled as `/revisions/{id}:rollback`.

## Recent changes

- **2023-09-01** (the main redesign): revisions became a subcollection. Older guidance, still common in model output and existing Google APIs, is obsolete for new designs:
  - `@` revision syntax in names (`books/x@c7cfa2a8`), with one Get serving either the resource or a revision;
  - list and delete of revisions as custom methods on the resource (`:listRevisions`, a delete-revision custom method);
  - a separate `tag` identifier inside the revision (now merged into the revision ID and aliases).
- **2024-12**: editorial fixes only (example naming aligned with the Alias method).
- The changelog still lists "2021-04-27: returning the resource from Delete Revision". The current text has no such rule. Follow the current text (AIP-135 defaults apply).

## Review checklist

- **Data loss / client break**: `snapshot` writable by clients, which lets history be fabricated. Delete on an alias deleting the underlying revision. Revisions stored under the parent while the design needs them to survive parent deletion. No documented creation strategy, so clients can't tell whether a change produced a revision.
- **Correctness**: `latest` pointing at something other than the most recently created revision. List not newest-first by default. Alias reassignment failing with `ALREADY_EXISTS` instead of moving the alias.
- **Convention/polish**: collection named `versions`/`history`; message not named `{Resource}Revision`; rollback as PATCH/PUT instead of POST `:rollback`; multi-level revisioned hierarchies.

## Common mistakes

- Recommending `name@revision`, `:listRevisions`, or revision tags. That is the pre-2023-09 design.
- Treating `latest` as identical to the live resource. AIP-162 explicitly allows them to differ.
- Calling AIP-162 "approved" or framing its rules as settled Google-wide policy. It is a draft.
- Using "version" for revisions. That collides with API versioning terminology (AIP-162 note).
