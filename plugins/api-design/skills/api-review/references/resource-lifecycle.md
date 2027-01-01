# Resource Lifecycle: States, Soft Delete, Expiration

Sources: [AIP-216: States](https://google.aip.dev/216), [AIP-164: Soft delete](https://google.aip.dev/164), [AIP-214: Resource expiration](https://google.aip.dev/214). Cross-references: AIP-126 (enums), AIP-128 (declarative-friendly), AIP-134 (update), AIP-135 (delete), AIP-148 (standard fields), AIP-203 (field behavior).

## States (AIP-216)

- A resource that communicates state **should** use an enum named `State` (or ending in `State`), nested in the message when only used there. Use `State`, not `Status` (reserved for HTTP/gRPC statuses).
- Value naming: available-for-use is `ACTIVE` (preferred over "ready"/"available"); completed actions use past participles (`SUCCEEDED`, `FAILED`, `DELETED`, `SUSPENDED`); in-progress changes that resolve on their own use present participles (`CREATING`, `RUNNING`, `DELETING`).
- Only expose states useful to customers; each needs a use case. Active (`-ING`) states are only worth exposing if the resource stays in them long enough to observe.
- The state field **should** be output only (AIP-216). APIs **should not** let Update change it or Create set it; they **should** use state transition methods instead (AIP-216). AIP-134 is stricter: state fields **must not** be directly writable in update methods.
- Zero value **should** be `STATE_UNSPECIFIED`; resources **should not** return it to users (AIP-216). AIP-126 allows a clearly useful zero value such as `UNKNOWN` instead of having both.
- Values **should not** carry the enum-name prefix, except `STATE_UNSPECIFIED`. Top-level enums in one package **must not** share value names (C++ flattens them), which is another reason state enums **should** live inside the resource.
- Adding a state value is *not* a breaking change and APIs **may** do it. Docs **should** tell users to expect new values. It can still break a client that wrote `if state == ACTIVE ... else assume DELETED`.
- When to skip the enum: with only two values (e.g. `ACTIVE`/`DELETED`) or non-exclusive conditions, a timestamp such as `delete_time` may be better.
- Prefer prior art and value local consistency over global consistency. Common resting states: `ACCEPTED ACTIVE CANCELLED DELETED FAILED SUCCEEDED SUSPENDED VERIFIED`. Common active states: `CREATING DELETING PENDING REPAIRING RUNNING SUSPENDING`.

### State transition methods (AIP-216)

```proto
rpc PublishBook(PublishBookRequest) returns (Book) {
  option (google.api.http) = { post: "/v1/{name=publishers/*/books/*}:publish" body: "*" };
}
```

- Name: verb + singular resource name (**should**). Request message **must** be `{Rpc}Request`, and it **must** include a resource name field, which **should** be called `name`.
- HTTP verb **must** be `POST`. The URI **must** use `:verb`, and that verb **must** match the RPC verb (camelCase if multi-word). `body` **must** be `"*"`.
- `name` **should** be the only path variable. Other parameters **should** be query parameters.
- Response **should** be the resource (downgraded from must in 2019), or an LRO resolving to it.
- A disallowed transition **must** return `FAILED_PRECONDITION` (HTTP 400).
- REST note (general practice, not an AIP rule): many plain JSON APIs return `409 Conflict` for an invalid transition. The AIP/gRPC mapping is 400. Either way, document which source states each transition accepts.

## Soft delete (AIP-164)

- APIs **may** support undelete. If they do, Delete **must** only mark the resource deleted, and it **should** return the updated resource rather than `Empty` (also AIP-135). In HTTP that means `DELETE` returns 200 with a body, not 204.
- Soft-deletable resources **should** have `delete_time` and `purge_time` (AIP-148), and **should** include a `DELETED` state value if they have a `state` field.
  - `delete_time` is output only and **must** be empty when the resource is not deleted (AIP-148).
  - `purge_time` **may** be inexact, but the resource **must not** be purged before it (AIP-148).
- List **should not** return soft-deleted resources by default, unless `bool show_deleted` is true. Get **should** return the soft-deleted resource, not `NOT_FOUND`. In HTTP that is 200, not 404 or 410.
- Purge strategy is the API's choice (**may**): auto-purge after a reasonable time (e.g. 30 days), user-set expiry (AIP-214), or retain indefinitely. The API **should** document when soft-deleted resources are removed.
- Declarative clients: AIP-128 says declarative-friendly resources **should not** implement soft delete. But if an ID cannot be reused after deletion, the resource **must** implement soft delete and Undelete. AIP-164 notes soft delete gives declarative tools a worse experience, because the ID stays taken until someone calls Undelete.

### Undelete (**should** be provided)

- `POST {name}:undelete` (verb **must** be POST), `body` **must** be `"*"`.
- Response **must** be the resource itself, with no `UndeleteBookResponse`. It **should** be fully populated. If long-running, it **must** be an LRO resolving to the resource, with both `response_type` and `metadata_type` specified (**must**).
- Request: a `name` field **must** be included (it **should** be called `name`, be annotated REQUIRED, and carry a resource reference). There **must not** be other required fields, and **should not** be other optional fields beyond those defined by AIPs (e.g. AIP-154 `etag`, AIP-163 `validate_only`).

### Expunge (**may** be provided; added 2026-04)

- Lets a user trigger permanent deletion immediately. Applies to resources in `CREATING`, `READY`, or soft-deleted state.
- `POST {name}:expunge`, `body: "*"`. Response **must** be `google.protobuf.Empty`, or an LRO (**may**) with `response_type: "google.protobuf.Empty"`.
- Request **must** identify the resource by name, and **should not** have other fields.
- Services **must** require a separate expunge permission (e.g. `<service>.<resource>.expunge`), distinct from delete.

### Error behavior (AIP-164)

| Situation | Required response |
|---|---|
| Caller lacks permission, whether or not the resource exists | **must** `PERMISSION_DENIED` (403). Permission **must** be checked before existence |
| Resource never existed or was already expunged | **must** `NOT_FOUND` (404) |
| Soft Delete on an already-deleted resource, `allow_missing=true` | **must** succeed |
| Same, `allow_missing=false` | **should** `NOT_FOUND` (404) |
| Undelete on a resource that is not deleted | **must** `ALREADY_EXISTS` (409) |
| Expunge on a nonexistent resource | **must** `NOT_FOUND` (404) |
| Expunge on a resource that exists but is not in a ready or soft-deleted state | **must** `FAILED_PRECONDITION` (400) |

The 403-before-404 rule is deliberate: AIP-211 rejects the RFC-permitted practice of returning 404 to hide existence. A plain REST API may choose 404 masking (general practice), but do not attribute that choice to any AIP.

## Expiration (AIP-214)

```proto
oneof expiration {
  google.protobuf.Timestamp expire_time = 2;  // always populated on output
  google.protobuf.Duration ttl = 3 [(google.api.field_behavior) = INPUT_ONLY];
}
```

1. An API that conveys expiration **must** use a `google.protobuf.Timestamp expire_time`.
2. To accept a relative expiration, it **must** define a `oneof` named `expiration` (or `{something}_expiration`) containing `expire_time` and a `google.protobuf.Duration ttl` marked input only.
3. On read, the API **must** return `expire_time` and leave `ttl` blank.
4. APIs that need real TTL semantics (e.g. DNS integer TTL) **may** use `int64 ttl`, and **should** add an `aip.dev/not-precedent` comment.

- `expire_time` is usually client-settable, not output only. It **may** be inexact, but the resource **must not** expire before it (AIP-148). Since 2026-06, `oneof` members **may** omit `field_behavior` but **should** document behavior in comments (AIP-203).
- Rejected alternative: a stored `ttl` that counts down. It breaks read-modify-write, because writing back a read value extends the resource's life.
- JSON/REST (general practice, not an AIP rule): proto3 JSON renders these as `"expireTime": "2027-01-01T00:00:00Z"` and `"ttl": "86400s"`. In a hand-written OpenAPI schema, make the two mutually exclusive and return only `expireTime`. HTTP `Expires` and `Cache-Control: max-age` are about caching, not resource lifetime.
- AIP-214 says nothing about whether expired resources appear in List, or when they are purged. Treat any such rule as the API's own design.

## Recent changes

- **2026-04-28**: AIP-164 added the `Expunge` method with its own permission and errors. **2026-05-08**: expunge also allowed in `CREATING`. The Errors section still says "ready or soft-deleted", so the source is internally inconsistent about `CREATING`.
- **2026-06-24**: AIP-203 allows `oneof` fields (such as the `expiration` oneof) to omit `field_behavior`.
- **2024-09-24**: AIP-164 made `delete_time` an explicit should.
- **2023-07-13** (still commonly missed): the soft-delete purge timestamp was renamed from `expire_time` to `purge_time`. `expire_time` now means AIP-214 expiration only.

## Review checklist

- **Data loss / client break**: hard delete on a resource whose ID cannot be reused (users can neither recover it nor recreate it). Expunge that uses the plain delete permission. A soft Delete that returns `Empty` with no way to see `purge_time`. Undelete missing while docs promise recovery.
- **Client break**: state writable via Update/PATCH, so clients depend on it and later migration hurts. `ttl` returned on read. `ttl` and `expire_time` accepted together in one request instead of being mutually exclusive. Undocumented purge timing.
- **Correctness**: Get returning 404 for soft-deleted resources. List including deleted items by default. Wrong error codes on Undelete (needs 409) or on invalid transitions (needs `FAILED_PRECONDITION`). Permission checked after existence.
- **Convention/polish**: `Status` instead of `State`. Prefixed values. `READY` instead of `ACTIVE`. Returning `STATE_UNSPECIFIED`. Internal-only states exposed. Transition verb not matching the RPC name.

## Common mistakes

- Using `expire_time` for the soft-delete purge time. It is `purge_time` (since 2023-07).
- Claiming "if both `ttl` and `expire_time` are sent, `expire_time` wins". They are a oneof, so both cannot be set.
- Marking `expire_time` OUTPUT_ONLY, or telling every resource to carry `delete_time`/`purge_time`/`expire_time`. `create_time` and `update_time` are for declarative-friendly resources (**should**). The others apply only to soft-deletable or expiring resources.
- Calling `STATE_UNSPECIFIED` or an output-only state a **must** under AIP-216. Both are **should** there. The **must** for state fields comes from AIP-134 (not writable via Update).
- Saying adding an enum value is breaking. Per AIP-216 it is not, though clients should be warned.
- Returning 404 for unauthorized access "per AIP". AIP-164 and AIP-211 require 403 `PERMISSION_DENIED`.
