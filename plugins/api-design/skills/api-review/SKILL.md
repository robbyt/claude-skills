---
name: api-review
description: >-
  Review and design REST, gRPC and BFF/backend APIs against Google's API Improvement
  Proposals (AIPs), with correct AIP citations. Use for design reviews of .proto files,
  OpenAPI specs, handlers or diffs, and for questions about PATCH vs PUT, field masks,
  etags and lost updates, idempotency and retries, pagination, partial responses,
  long-running operations, batch methods, soft delete, enums, 403 vs 404, error models,
  breaking changes, versioning, and BFF vs backend boundaries. Use it even when the user
  doesn't say "AIP" or "API review", e.g. "is this endpoint safe to retry?" or "can we
  ship this proto change?".
---

# API Design Review

This skill carries the current text of Google's AIPs (imported from
[aip-dev/google.aip.dev](https://github.com/aip-dev/google.aip.dev) at `b78e92a`,
2026-11-20) in `references/`. You already know general API practice. The skill exists
for two things that general knowledge gets wrong:

1. **Accuracy.** Exact rules, their strength (must/should/may), the right AIP number,
   and guidance that changed recently. A wrong citation is worse than none: the user
   will repeat it to their team.
2. **Calibration.** Telling apart what will lose data, leak information, or break clients
   from what is a Google convention, and what must be fixed now from what can be added
   later.

## How to work

**Check before you claim.** Read the input fully before flagging anything missing; note
what is already right. Before citing a specific rule, open the matching reference below
(most questions need one or two files). Cite an AIP only for what it actually says. If you
are unsure of the number, describe the rule without one.

**Fit the user's stack.** AIPs are written for protobuf/gRPC APIs with HTTP transcoding.
For a plain REST/OpenAPI API, give the fix in HTTP terms (methods, status codes,
`ETag`/`If-Match`, `Idempotency-Key`, JSON shapes) and use the AIP as the rationale.
Google-specific conventions (`field_behavior` annotations, `X-Goog-*` headers, resource
name formats) are strong defaults for Google-style public APIs and matters of judgment
elsewhere. Say which is which. For a small internal API, weigh the rule's purpose
against the user's constraints rather than applying it mechanically.

**Rank by consequence.** Order findings by what actually happens if they ship:

- *Fix now*: data loss or corruption (lost updates, double-applied mutations), security
  or information leaks, and anything that becomes a breaking change once clients depend
  on it (names, types, field numbers, enum zero values, resource name patterns,
  pagination on a List).
- *Should fix*: clients can't recover or retry well (error model, idempotency on retried
  calls, long-running work held in one request).
- *Can add later*: additive features such as filtering, ordering, views, batch methods
  and `allow_missing`.

Don't inflate conventions into blockers. If a design is sound, say so plainly and keep
the list short. Make the headline verdict match the findings. If one fix stands between
the design and release, say "ready once X is fixed", not "don't ship". Missing
documentation (formats, limits, units) can usually be added after a freeze, so list it
under "should fix". Promote it only when the server already enforces a rule clients
can't see.

**Be concrete.** For each finding give: where (file:line or endpoint), what goes wrong
(a concrete failure scenario), the fix (a corrected snippet or request/response shape),
and the AIP. For a design question, give the design itself, with example messages or
JSON, before discussing alternatives.

## Current rules that are easy to get wrong

These are rules commonly misstated from memory, or changed upstream recently.

- **Backward compatibility is AIP-180.** AIP-192 is Documentation. Stability levels are
  AIP-181, versioning AIP-185, version identifiers AIP-184. AIP-180's "default values
  must not change" rule covers static defaults of *resource* fields, not request
  parameters. Lowering a default `page_size`, even one documented as a fixed number,
  is a behavior change to announce, not an AIP-180 break: AIP-158 lets a server return
  fewer results at any time, so clients reading only the first page were already
  wrong. (AIP-132 also lets an API promise only "a sensible default" that may change.)
- **AIP-211 says 403, not 404.** A caller without permission gets `PERMISSION_DENIED`
  (403) whether or not the resource exists. Authorization is checked before request
  validation (AIP-211) and before the existence check (AIP-193). If the resource doesn't
  exist, the service should check the caller's permission to read children on the
  *parent*, and return `NOT_FOUND` only if that passes. A uniform 404 is RFC-permitted and
  also leak-free, but AIP-211's rationale explicitly argues against it. Never attribute
  404 to AIP-211.
- **Etags (AIP-154).** A mismatch returns `ABORTED` (409, changed from
  `FAILED_PRECONDITION` in 2021). A missing etag is usually allowed, but services with
  strong consistency needs may reject it with `INVALID_ARGUMENT`. The etag field on the
  *resource* should carry no `field_behavior` annotation (AIP-203 exception). On request
  messages it should. For a plain-HTTP API using `If-Match`, `412 Precondition Failed`
  is the RFC 9110 convention. Cite RFC 9110 for it, not AIP-154.
- **`update_mask: "*"` carries PUT's risk (AIP-134).** It means full replacement, so a
  client unaware of new fields wipes them. Explicit paths are safest.
- **Partial responses use views, not a `read_mask` field (AIP-157).** Since 2026-10 a
  view enum (`BASIC`/`FULL` on a `view` field) is the primary pattern. The alternative is
  a field mask in a side channel (query parameter, header, or metadata). A `read_mask`
  request field is deprecated for Google APIs, and for other APIs it should not be used
  in new designs.
- **Field mask paths (AIP-161, 2026-10).** Standard protobuf libraries treat repeated
  fields only as leaf paths. Map-key paths (`labels.env`) and mid-path wildcards
  (`authors.*.name`) are non-standard extensions that need custom handling. Indexing
  (`authors.0`) must be rejected with `INVALID_ARGUMENT`.
- **Custom methods may use POST for complex reads (AIP-136, 2026-06)** when the request
  could exceed URL size limits. Custom methods with side effects must use POST. Standard
  Get and List must still use GET (AIP-131/132).
- **Soft delete (AIP-164).** Use `delete_time` and `purge_time` (not `expire_time`).
  A soft Delete should return the resource. Undelete on a resource that isn't deleted returns
  `ALREADY_EXISTS`. `Expunge` (`POST …:expunge`) permanently deletes and needs its own
  permission.
- **Enums (AIP-126).** The zero value should be `<ENUM>_UNSPECIFIED`, unless there is a
  clearly useful zero value such as `UNKNOWN`. Package-level enum values should be
  prefixed with the enum name. Non-zero values of enums nested in a message should not
  be.
- **Request IDs (AIP-155)** are optional `request_id` fields on the request, never on the
  resource. They should accept UUIDs. A request ID must guarantee idempotency. A
  duplicate should return the original response, or may return the current state.
  `Idempotency-Key` is the plain-HTTP equivalent (general practice).
- **Pagination (AIP-158).** A `page_size` above the maximum should be coerced down, not
  rejected. Page tokens must be opaque. A changed `page_size` on a later page must be
  honored. Changing any other parameter should return `INVALID_ARGUMENT`. `total_size`
  is optional.
- **Errors (AIP-193).** Return `google.rpc.Status` with a canonical code. *Every* error
  must include an `ErrorInfo`, with a `reason` in UPPER_SNAKE_CASE of at most 63
  characters and a globally unique `domain`. Contextual details should go in `metadata`,
  and must if they appear in the message. Each detail type appears at most once. A
  JSON body's `code` is the HTTP mapping of `status`: `FAILED_PRECONDITION` is 400,
  `ABORTED` and `ALREADY_EXISTS` are 409.
- **Batch methods** are AIP-231 (Get), 233 (Create), 234 (Update) and 235 (Delete), and
  criteria-based delete is AIP-165.

## References

Read the file for the topic at hand. Each file states its rules with the AIP number and
strength, a REST translation, a review checklist, and recent upstream changes.

| Topic | File | AIPs |
|---|---|---|
| Resource hierarchy, names, resource types, methods overview | `references/resource-oriented-design.md` | 121, 122, 123, 130 |
| Many-to-many and multi-parent resources | `references/resource-association.md` | 124 |
| Management vs data plane | `references/planes.md` | 111 |
| Singleton / config resources | `references/singletons.md` | 156 |
| HTTP/JSON ↔ gRPC mapping, URI rules | `references/http-transcoding.md` | 127 |
| Get and List | `references/standard-get-list.md` | 131, 132 |
| Create, client-assigned IDs | `references/standard-create.md` | 133, 155 |
| Update, PATCH vs PUT, update_mask | `references/standard-update.md` | 134 |
| Delete, cascading, `force`, `allow_missing` | `references/standard-delete.md` | 135, 164 |
| Pagination, filtering, ordering | `references/pagination-and-filtering.md` | 158, 160 |
| Etags, optimistic concurrency, TOCTOU | `references/etags-and-freshness.md` | 154 |
| Request IDs, retries, duplicate requests | `references/idempotency.md` | 155 |
| Custom methods (`:verb`), business operations | `references/custom-methods.md` | 136 |
| Declarative-friendly / desired-state resources | `references/declarative-interfaces.md` | 128 |
| Validate-only / dry run, policy preview | `references/change-validation.md` | 163, 236 |
| Long-running operations | `references/long-running-operations.md` | 151 |
| Jobs, recurring or scheduled work | `references/jobs.md` | 152 |
| Bulk import and export | `references/import-and-export.md` | 153 |
| Batch methods, criteria-based delete | `references/batch-methods.md` | 231, 233, 234, 235, 165 |
| Wildcard-parent reads, unreachable resources | `references/cross-collection-reads.md` | 159, 217 |
| Field names, standard fields, standardized codes, Unicode | `references/naming-and-fields.md` | 140, 143, 148, 190, 202, 210 |
| Enumerations | `references/enumerations.md` | 126 |
| Field behavior annotations, documentation | `references/field-behavior.md` | 203, 192 |
| Server-modified values and defaults | `references/server-modified-values.md` | 129 |
| Timestamps, durations, dates | `references/time-and-duration.md` | 142 |
| Quantities and ranges | `references/quantities-and-ranges.md` | 141, 145 |
| Common types (Money, LatLng, …), generic fields | `references/common-types.md` | 213, 215, 146 |
| Unset vs default, optional primitives | `references/unset-field-values.md` | 149 |
| Field masks | `references/field-masks.md` | 161, 134 |
| Secrets, write-only and obfuscated fields | `references/sensitive-fields.md` | 147, 203 |
| Repeated fields, list updates | `references/repeated-fields.md` | 144 |
| Partial responses, view enums | `references/partial-responses.md` | 157 |
| States, soft delete/undelete/expunge, expiration | `references/resource-lifecycle.md` | 216, 164, 214 |
| Resource revisions (draft AIP) | `references/revisions.md` | 162 |
| Errors, ErrorInfo, error codes | `references/errors.md` | 193 |
| Authorization checks, 403 vs 404 | `references/authorization.md` | 211, 193 |
| Retryable codes, backoff | `references/retry-strategy.md` | 194 |
| Breaking vs non-breaking changes | `references/compatibility.md` | 180, 200 |
| Stability levels, versioning, version identifiers | `references/versioning-and-stability.md` | 181, 184, 185, 205, 191 |
| BFF vs backend boundaries (general practice, no AIP) | `references/bff-architecture.md` | — |
| Full review checklist with severities | `references/audit-checklist.md` | all |

For a full audit of an API surface, walk `references/audit-checklist.md`.
