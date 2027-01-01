# HTTP and gRPC Transcoding

Sources: [AIP-127: HTTP and gRPC Transcoding](https://google.aip.dev/127)

Related: AIP-131-135 (standard method HTTP shapes), AIP-136 (custom methods), AIP-185 (version in path).

## General rules (AIP-127)

- APIs **must** provide an HTTP definition for every RPC, except bidirectional streaming RPCs, which HTTP/1.1 cannot carry. A bidi-streaming RPC should not have a `google.api.http` annotation at all, and the API **should** also offer a non-bidi alternative.
- In proto, each RPC **must** declare its method and path with `google.api.http`.

### Verb
- RPCs **may** use `get`, `post`, `patch`, `delete`.
- RPCs **must** use the prescribed verb for standard methods (AIP-131-135) and **should** use the prescribed verb for custom methods (AIP-136).
- RPCs **should not** use `put` or `custom`.

### Path
- Variables **must** use `{field=pattern}` syntax. When a variable carries a resource name, it **must** capture the entire name (`{name=publishers/*/books/*}`), not just the ID.
- Variables **may** be nested fields (`{book.name=...}`). AIP-127 says AIP-134 "mandates" this for Update, but AIP-134's own text says the `{resource}.name` field **should** map to the path.
- `*` **must** be used for ID segments and matches any URI-safe characters except `/`. `**` **may** be used as the final segment when `/` must match.

### Body
- `body` names one top-level request field, or `*` for the whole request message. It is encoded with proto3 canonical JSON.
- `GET` and `DELETE` **must not** have a `body`.
- Create and Update **must** use the prescribed body: the resource field, e.g. `body: "book"` (AIP-133/134). Custom methods **should** use the prescribed body, `"*"` (AIP-136).
- `body` **must not** be a nested field (no `.`), **must not** be a URI parameter, and **must not** be `repeated`.
- Fields **should not** use `json_name`, except for backwards compatibility.
- Fields that are not bound to the path or body become query parameters, named in camelCase (`?bookId=foo`).

### Additional bindings
- An RPC **may** define any number of `additional_bindings`, but **must not** nest them. The `body` **must** be identical in the top-level binding and in every additional binding.

## Standard and custom method shapes

| Method | Verb | Path | Body | Source |
|---|---|---|---|---|
| Get | `GET` (**must**) | `/v1/{name=publishers/*/books/*}` | none (**must not**) | AIP-131 |
| List | `GET` (**must**) | `/v1/{parent=publishers/*}/books` | none (**must** be omitted) | AIP-132 |
| Create | `POST` (**must**) | `/v1/{parent=publishers/*}/books`, ID as `?bookId=` | `book` (**must**) | AIP-133 |
| Update | `PATCH` (**should**) | `/v1/{book.name=publishers/*/books/*}` | `book` (**must**) | AIP-134 |
| Delete | `DELETE` (**must**) | `/v1/{name=publishers/*/books/*}` | none (**must not**) | AIP-135 |
| Custom | `GET` or `POST` (**must**) | `/v1/{name=publishers/*/books/*}:archive` | `*` (**should**) | AIP-136 |

- Update: `PUT` **may** be used only if the method will only ever do full replacement, and AIP-134 strongly discourages it (adding a field later becomes a breaking change).
- Custom methods: `GET` **must** be used to retrieve data or state. `POST` **may** be used for retrieval when the request could exceed URL size limits. `POST` **must** be used for side effects or mutation. Stateless methods **must** use `POST` if they involve billing. The URI **must** be `:` plus the RPC's verb (`ArchiveBook` → `:archive`), in camelCase if it has several words (`:batchGet`) (AIP-136).
- Version: the major version **must** be the first path segment for REST APIs and the end of the proto package (`google.example.library.v1`). Versions **must not** expose minor or patch numbers (`v1.1`) (AIP-185).

## JSON and query encoding (proto3 JSON mapping and `google.api.http`; not AIP rules)

- Field names are lowerCamelCase in JSON. Parsers also accept the original snake_case.
- `int64`/`uint64`/`fixed64` are JSON **strings** (`"12345678901234"`). A reviewer should flag OpenAPI schemas that declare them as `integer`, because JavaScript loses precision above 2^53.
- Enums are strings by name. Parsers accept numbers. Unknown enum strings fail to parse unless the parser is told to ignore unknown values.
- `Timestamp`: RFC 3339 with `Z`, e.g. `"2024-01-15T09:30:00Z"`. `Duration`: seconds with an `s` suffix, e.g. `"1.5s"`. `FieldMask`: comma-separated lowerCamelCase paths, e.g. `"displayName,author"`. `bytes`: base64. Wrapper types: the bare value or `null`. `Any`: an object with `@type`.
- proto3 serializers omit default values (`0`, `""`, `false`, empty lists) by default, so clients must treat a missing key as the default. Presence needs `optional` or a wrapper type.
- Query parameters may only be primitives, repeated primitives (`?tag=a&tag=b`), or non-repeated messages flattened with dots (`?book.title=x`). Maps and repeated messages cannot go in the query.

## Plain REST / OpenAPI translation (general practice, not AIP rules)

- OpenAPI path parameters cannot contain `/`, so a spec for `{name=publishers/*/books/*}` splits it into `/v1/publishers/{publisherId}/books/{bookId}`. This is equivalent on the wire. Keep the full `name` in the response body.
- Custom verbs: `POST /v1/publishers/p1/books/b1:archive`. RFC 3986 allows `:` in a path segment, but some routers (Express, some gateways) treat `:` specially. Check that the framework routes it, and do not replace it with `/archive` without noting the deviation.
- Etags: the AIP carries `etag` as a body field (Update) or request field (Delete, as `?etag=`). HTTP-native clients expect `ETag` / `If-Match` headers and `412 Precondition Failed`. AIP-154 maps an etag mismatch to `ABORTED` (409 under the standard gRPC↔HTTP mapping). See `etags-and-freshness.md`.
- Upsert: plain REST often uses `PUT /books/{id}` to create-or-replace. AIP style is Create with `?bookId=`, or Update with `allow_missing=true` (AIP-134 **may**). AIP-127 says **should not** use `put`.
- Transcoding proxies: Envoy's gRPC-JSON transcoder, grpc-gateway and ESPv2 implement `google.api.http`. Their handling of unknown query parameters and path-variable escaping differs, so test the gateway you use.

## Recent changes

- 2026-10-14 (AIP-127): added a note pointing to `google.api.http` docs and proto3 JSON encoding for field binding and well-known types. This is editorial; no rule changed.
- 2026-06-09 (AIP-136): `POST` is now allowed for read-only custom methods whose request could exceed URL limits. Older guidance ("read-only custom methods must be GET") is outdated.

## Review checklist

- **Breaks clients:** `GET`/`DELETE` with a body (dropped by proxies and many clients). `int64` typed as a JSON number. A path variable capturing only the ID while the request field expects a full name. Multiple bindings with different bodies. Mutating custom methods on `GET` (caches, prefetchers and crawlers will trigger them). A Create or Update body that is not the resource field, so the JSON shape differs from Get (AIP-121 schema parity).
- **Contract:** an RPC with no HTTP binding (non-bidi). A bidi stream with no unary alternative. `PUT` used for Update. `custom` verbs. `json_name` renames. A `:verb` that does not match the RPC verb. Minor versions in the path.
- **Polish:** a custom method body other than `*`, snake_case query parameters in docs.

## Common mistakes

- "Custom methods must be POST, or GET if read-only." Since 2026-06-09, read-only methods **may** use POST when the payload is too large for a URL.
- "The `:verb` must match the method name." It matches the verb in the RPC name (`ArchiveBook` → `:archive`), not the whole name.
- "Update must be PATCH." AIP-134 says **should** PATCH. PUT is **may**, only for full-replacement-only methods, and strongly discouraged. AIP-127 says **should not** use `put`.
- Presenting the proto3 JSON mapping (camelCase, string int64) as an AIP rule. It comes from the protobuf JSON spec. AIP-127 only requires canonical JSON encoding for the body.
