# Declarative-Friendly Interfaces

Sources: [AIP-128: Declarative-friendly interfaces](https://google.aip.dev/128), [AIP-9: Glossary](https://google.aip.dev/9), [AIP-121: Resource-oriented design](https://google.aip.dev/121), [AIP-129: Server-Modified Values and Defaults](https://google.aip.dev/129), [AIP-133: Standard methods: Create](https://google.aip.dev/133), [AIP-134: Standard methods: Update](https://google.aip.dev/134), [AIP-135: Standard methods: Delete](https://google.aip.dev/135), [AIP-136: Custom methods](https://google.aip.dev/136), [AIP-144: Repeated fields](https://google.aip.dev/144), [AIP-148: Standard fields](https://google.aip.dev/148), [AIP-151: Long-running operations](https://google.aip.dev/151), [AIP-154: Resource freshness validation](https://google.aip.dev/154), [AIP-163: Change validation](https://google.aip.dev/163), [AIP-164: Soft delete](https://google.aip.dev/164)

Declarative clients (Infrastructure as Code, e.g. Terraform) take a desired state from
configuration and work out the imperative create/update/delete calls, and their order,
needed to reach it. They check success by comparing server-side attributes with the values
the client set. That only works if the service treats client-set fields as read-only and
preserves their values (AIP-9). AIP-128 makes the related guidance stricter for resources
that opt in to being declarative-friendly.

## Core rules (AIP-128)

- Declarative-friendly resources **must** use only strongly consistent standard methods to
  manage the resource lifecycle. Strong consistency (AIP-121): once an operation completes,
  the resource's existence and all user-settable values have reached steady state, so a Get
  after the latest mutation reflects it.
- They **should** declare the style:

```proto
option (google.api.resource) = {
  type: "library.googleapis.com/Book"
  pattern: "publishers/{publisher}/books/{book}"
  style: DECLARATIVE_FRIENDLY
};
```

- **Reconciliation:** if updates take more than a few seconds to be realized, the resource
  **should** include `bool reconciling`, and that field **must** be output only. The
  resource **must** set it to `true` whenever the current state does not match the user's
  intended state and the system is working to reconcile them, whether the cause was a user
  action or a system action.
- A `GET` **must** return the resource's current state, not the intended state.

## Cross-AIP requirements

AIP-128's "further reading" list, with the strength each source AIP actually uses:

| Requirement | Strength | Where |
|---|---|---|
| No custom methods, except declarative-friendly ones defined in other AIPs and rare imperative ops like Move/Rename | **should not** ("usually") | AIP-128, AIP-136 |
| Repeated fields changed through standard Update, with no `Add`/`Remove` methods | **must** | AIP-144 |
| Standard fields `display_name`, `create_time`, `update_time`, `uid` | AIP-128 says **must** "include certain standard fields", but AIP-148 says **should** for each field | AIP-128, AIP-148 |
| `etag` on the resource | **must** | AIP-154 |
| `etag` field on the Delete request | **must** | AIP-135 |
| `allow_missing` on Delete | **should** | AIP-135 |
| Change validation (`validate_only`) | AIP-128 says **should**. AIP-163 says **must** on methods that mutate the resource | AIP-128, AIP-163 |
| No soft delete. If the ID cannot be reused, soft delete and the Undelete RPC are **required** | **should not** / **must** | AIP-128, AIP-164 |
| Long-running Create. The service **may** return an already-done LRO if the request is effectively immediate | **should** | AIP-133 |
| Long-running Update | **should** | AIP-134 |
| Later updates preempt running operations (earlier ones marked `ABORTED`) | **may** | AIP-151 |

Related, not declarative-specific: on the management plane, Create **must** let the user
specify the resource ID (AIP-133; the rationale cites declarative clients).
`allow_missing` on Update is a general **may** for services with client-assigned names
(AIP-134). No declarative rule requires it. Server-modified values and defaults harm
declarative clients (AIP-129; see `server-modified-values.md`).

Where AIP-128's summary and the source AIP differ in strength (standard fields, change
validation), cite both. Treat the source AIP's wording as the operative rule for that field
or method, and do not present the stronger word as undisputed.

## Review checklist

- **Breaks declarative clients (high):**
  - Eventual consistency: Get after a completed Create/Update returns stale or missing data.
    Tools then see drift and loop or re-create.
  - The server rewrites client-set values (normalization, defaults written back), so the tool
    detects a perpetual diff (AIP-9, AIP-129).
  - Server-assigned IDs on management-plane resources. The tool cannot find the resource again
    and re-creates it (AIP-133).
  - GET returns the intended state instead of the current state while reconciling.
- **Must violations:** no resource `etag`, Delete without `etag`, `Add`/`Remove` methods for
  repeated fields, `reconciling` not output only, soft-delete missing when IDs cannot be reused.
- **Should-level gaps:** no `style: DECLARATIVE_FRIENDLY`, synchronous Create/Update for slow
  operations, no `reconciling` when updates take more than a few seconds, custom methods
  beyond Move/Rename-style operations, no `validate_only`, no `allow_missing` on Delete.
- **Scope check:** these rules apply only to resources meant to be declarative-friendly. Do
  not hold a data-plane or internal resource to them unless the design claims that style.

## Common mistakes

- Reading AIP-128 as a payload model in which "the client sends the full desired state and
  the server diffs it." AIP-128 defines no such request shape. Declarative *clients* compute
  the diff and call standard methods (AIP-9). Update stays a PATCH with an update mask
  (AIP-134). A "desired-state payload" principle in a project's architecture doc (see
  `bff-architecture.md`) is a project design principle. Do not cite it as AIP-128.
- Citing AIP-151 for "declarative resources should use LRO." That rule is in AIP-133 (Create)
  and AIP-134 (Update). AIP-151 only allows preemption. No AIP requires an LRO for Delete on
  declarative-friendly resources.
- Saying Update **must** support `allow_missing`. It is **may**, only for client-assigned names
  (AIP-134).
- Listing `delete_time` as a declarative standard field. It belongs to soft-deletable
  resources (AIP-148, AIP-164), and declarative-friendly resources normally should not soft
  delete. `etag` comes from AIP-154, not AIP-148.
- Reading "should not soft-delete" as a blanket ban. If IDs cannot be reused, soft delete and
  Undelete are a **must**.
- Treating `reconciling` as mandatory on every declarative resource. It is **should**, and only
  when updates take more than a few seconds. Once present, it **must** be output only and
  accurate.

## Recent changes

No rule changes to AIP-128 or its cross-referenced declarative notes in 2024–2026. The last
AIP-128 changes were in 2023: `annotations` moved to AIP-148, the plane definition moved to
AIP-111, and the `resource_id` requirement was generalized. Adjacent change: AIP-164 added an
optional `Expunge` custom method for soft-deleted resources on 2026-04-28. It is not a
declarative-specific rule.
