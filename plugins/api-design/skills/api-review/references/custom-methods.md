# Custom Methods

Sources: [AIP-136: Custom methods](https://google.aip.dev/136), [AIP-127: HTTP and gRPC Transcoding](https://google.aip.dev/127), [AIP-216: States](https://google.aip.dev/216), [AIP-151: Long-running operations](https://google.aip.dev/151), [AIP-153: Import and export](https://google.aip.dev/153)

Custom methods express actions that the standard methods (Get, List, Create, Update, Delete)
cannot express well. Custom methods **should** only be used when the standard methods cannot
easily express the functionality. Prefer standard methods when the operation really fits their
semantics, but do not contort an operation to make a standard method "sort of work" (AIP-136).

```proto
rpc ArchiveBook(ArchiveBookRequest) returns (ArchiveBookResponse) {
  option (google.api.http) = {
    post: "/v1/{name=publishers/*/books/*}:archive"
    body: "*"
  };
}
```

## Rules for all custom methods (AIP-136)

**Naming**
- The name **should** be a verb followed by a noun (`ArchiveBook`).
- The name **must not** contain prepositions ("for", "with", "from", "by"...). Use
  `TranscribeBook`, not `CreateBookFromDictation`. Use `SearchBooks` with an `author` field,
  not `GetBookByAuthor`.
- The verb **should not** be a standard method verb (Get, List, Create, Update, Delete).
- The name **must not** include `Async`. To tell a long-running variant apart, the suffix
  `LongRunning` **may** be used (`CreateBookLongRunning`).

**HTTP**
- The HTTP method **must** be `GET` or `POST`:
  - `GET` **must** be used for methods that retrieve data or resource state.
  - `POST` **may** be used for a data-retrieval method if the request payload could exceed
    URL size limits and so needs a body (added 2026-06-09).
  - `POST` **must** be used if the method has side effects or mutates resources or data.
- The URI **must** use `:` followed by the custom verb, and that verb **must** match the
  verb in the RPC name. If word separation is needed, `camelCase` **must** be used (`:moveBook`).
- `body` **should** be `"*"` (AIP-136, AIP-127). For GET custom methods, `body` **must not**
  be defined at all (AIP-127).

**Messages**
- The request message **should** be `<RpcName>Request`, and the response message
  **should** be `<RpcName>Response`.
- A method that operates on a specific resource **may** return the resource itself.

## Three scopes (AIP-136)

| Scope | Example URI | Rules |
|---|---|---|
| Resource | `/v1/{name=publishers/*/books/*}:archive` | **Must** operate on a resource if the API can be modeled that way. The resource field **must** be `name` and be the only path variable |
| Collection (**may**) | `/v1/{parent=publishers/*}/books:sort` | If the collection's resource has a parent, the field **must** be `parent` and be the only path variable. The collection key (`books`) **must** be literal. A top-level collection has no `parent` (2025-11-14 fix) |
| Stateless | `/v1/{project=projects/*}:translateText` | The scope field **should** be named after the scope resource (`project`), in `snake_case` (**must**). Verb and noun **should** both go after `:` (`:translateText`, not the faux collection `text:translate`). **Must** use `POST` if the method involves billing |

## State transitions (AIP-216)

- APIs **should not** let a `State` enum be set directly through Update or Create. They
  **should** use custom state transition methods (`:publish`, `:archive`).
- For a state transition method, the HTTP verb **must** be `POST` and the `body` **must** be
  `"*"`. The request message **must** be `<RpcName>Request`, and the response **should** be
  the resource (or an LRO that resolves to it).
- A disallowed transition **must** fail with `FAILED_PRECONDITION` (HTTP 400). This rule is in
  AIP-216, not AIP-136.

## Declarative-friendly resources (AIP-136, AIP-128)

Declarative-friendly resources usually **should not** use custom methods, because
declarative tools cannot work out when to call them. There are two exceptions: the
declarative-friendly custom methods defined in other AIPs, and rarely used, fundamentally
imperative operations such as `Move` or `Rename`.

## Typical business operations

| Operation | Shape | Notes |
|---|---|---|
| Archive, publish, approve | `POST ...:archive` | State transition (AIP-216) |
| Cancel an LRO | `google.longrunning.Operations.CancelOperation` | AIP-151: APIs **must** implement the `Operations` service and **must not** define their own LRO interfaces |
| Export / import | `POST ...:export` | AIP-153: verb **must** be POST, body **must** be `"*"`, **must** return an LRO unless the service can guarantee it will never need more than a few seconds |
| Search with a complex query | `GET ...:search`, or `POST` if the query may exceed URL limits | POST for reads is allowed since 2026-06-09 |
| Batch ops | `POST ...:batchCreate`/`:batchUpdate`/`:batchDelete`; `GET ...:batchGet` | See AIP-231, AIP-233–235 |

## REST / OpenAPI translation (general practice, not an AIP rule)

- In OpenAPI the colon form is a literal path such as `/v1/publishers/{publisher}/books/{book}:archive`.
  Some routers and gateways treat `:` specially or reject it. Check that the toolchain
  supports it before you recommend the AIP form to a non-Google stack.
- A plain REST API that uses `POST /books/{id}/archive` (sub-path verb) is deviating from a
  Google convention. It is not a correctness bug. Flag it as polish, unless the same API
  mixes both styles.

## Review checklist

- **Breaks clients or caches (high):** a side-effecting method exposed as `GET`. Crawlers,
  prefetchers, caches and retrying proxies may call it. A custom method that uses
  `PUT`/`PATCH`/`DELETE`.
- **Lost integrity (medium):** state changed by writing a `state` field through Update, so
  there is no transition validation and no `FAILED_PRECONDITION` path (AIP-216).
- **Must violations:** no `:verb` in the URI, a URI verb that does not match the RPC name,
  prepositions or `Async` in the name, extra path variables besides `name`/`parent`, a body
  on GET, billing stateless methods on GET.
- **Judgment calls:** a custom method that duplicates a standard method (e.g. `:rename`
  instead of Update on a mutable field), or custom methods on a declarative-friendly resource.
- **Polish:** request/response naming, `body` not `"*"`, a faux collection key on stateless
  methods.

## Common mistakes

- Saying POST is forbidden for read-only custom methods. Since **2026-06-09**, POST **may**
  be used for data retrieval when the payload could exceed URL limits. GET is still
  **must** for ordinary retrieval.
- Treating "no prepositions" as a **should**. It is a **must**.
- Stating that declarative-friendly resources **must not** use custom methods. The rule is
  "usually **should not**," with exceptions.
- Applying `body: "*"` to GET custom methods. AIP-127 forbids a body on GET.
- Citing AIP-136 for the 400 on invalid state transitions. That rule is AIP-216.

## Recent changes

- **2026-06-09 / 2026-06-18:** POST allowed for data-retrieval custom methods that need a
  body, with added rationale (URL limits, one serialization path, data that query parameters
  cannot represent). The normative condition remains "payload could exceed URL size limits."
- **2025-11-14:** the collection-based rule now requires `parent` only if the collection's
  resource has a parent, so top-level collections are covered.
- **2025-01-09 / 2025-05-12:** rationale added for the preposition ban. The rule did not change.
