# Repeated Fields

Sources: [AIP-144: Repeated fields](https://google.aip.dev/144), [AIP-161: Field masks](https://google.aip.dev/161)

Related: field masks (see `field-masks.md`), ETags (AIP-154, see `etags-and-freshness.md`), custom methods (AIP-136, see `custom-methods.md`), declarative-friendly resources (AIP-128, see `declarative-interfaces.md`), resource association (AIP-124, see `resource-association.md`).

## Field rules (AIP-144)

- Resources **may** use repeated fields.
- Repeated fields **must** have a plural name. If the singular and plural are the same word ("info", "moose"), use that dictionary word. Do not coin a plural.
- Repeated fields **should** have an enforced upper bound that keeps the resource payload reasonable. The rule of thumb is 100 elements. If the data might grow too large, use a sub-resource instead (**should**).
- Repeated fields **must not** inline the body of another resource. Use the resource names of the associated resources (**should**).
- Use a scalar type (for example `string`) if no more data will ever be needed (**should**). If more data is likely later, use a message type from the start (**should**). Otherwise the fix later is parallel repeated fields (`author_names` plus `author_emails`), which cannot be evolved cleanly.

## Update strategies (AIP-144)

A resource **may** support either strategy.

**1. Standard Update (read-modify-write).** The client sends the whole list with `update_mask: "authors"`. Field masks cannot address individual entries: `authors.0` **must** return `INVALID_ARGUMENT` (AIP-161). This works for small lists (fewer than about 10) where races are not a concern or are guarded with an etag (AIP-154).
- Declarative-friendly resources **must** use standard Update and **must not** add `Add`/`Remove` methods. If declarative tools need per-relationship control, consider a sub-resource.

**2. `Add` / `Remove` custom methods.** If atomic modifications are required, the API **should** define them.
- The data added or removed **should** be a primitive, usually a `string`. For complex elements with a primary key, use a map with standard Update instead (**should**). AIP-161 treats map-key mask paths as a non-standard extension, so a standard Update replaces the whole map.
- The RPC name **must** begin with `Add` or `Remove`. The rest **should** be the singular field name (`AddAuthor`).
- The request message **must** be `<RpcName>Request`. The response **should** be the resource itself, fully populated (**should**). If a separate response is needed, it must be `<RpcName>Response`.
- The HTTP verb **must** be `POST`. The URI **must** end with `:add*` / `:remove*`. The body **should** be `"*"`.
- The resource-name field **should** be named after the resource (`book`, not `name`/`parent`), **should** map to the URI path, and **should** be the only path variable.
- The request **must** have a resource field and a value field. The value field **should** be the singular field name (`author`). Both **should** be `REQUIRED`. No other required fields (**must not**), and no other optional fields beyond those that AIPs define (**should not**).
- Adding a value that is already present **must** fail with `ALREADY_EXISTS` (HTTP 409). Removing a value that is absent **must** fail with `NOT_FOUND` (HTTP 404).

```proto
rpc AddAuthor(AddAuthorRequest) returns (Book) {
  option (google.api.http) = { post: "/v1/{book=publishers/*/books/*}:addAuthor" body: "*" };
}
message AddAuthorRequest {
  string book = 1 [(google.api.field_behavior) = REQUIRED,
                   (google.api.resource_reference).type = "library.googleapis.com/Book"];
  string author = 2 [(google.api.field_behavior) = REQUIRED];
}
```

AIP-144 is internally inconsistent about URI casing. The text says the suffix is the "snake-case singular name", but its own example uses `:addAuthor`. AIP-136 says custom verbs use `camelCase` when they need word separation. Follow the example and AIP-136 (`:addAuthor`). Do not flag `:addAuthor` as wrong.

**3. Sub-resource.** If both strategies are too restrictive, or the list can grow large, make the elements a sub-resource with its own standard methods and pagination (AIP-144).

## Choosing (summarizes AIP-144)

| Situation | Use |
|---|---|
| Small list, rare concurrent edits, or declarative-friendly resource | Standard Update plus an etag |
| Atomic add/remove of primitive values, not declarative-friendly | `Add`/`Remove` methods |
| Complex elements with a primary key | Map field with standard Update |
| Large, unbounded, or individually managed elements | Sub-resource |

## REST / JSON translation (general practice, not an AIP rule)

- JSON Merge Patch (RFC 7396) also replaces arrays whole, as the AIP model does. JSON Patch (RFC 6902) allows index operations such as `/authors/0`. Those are fragile under concurrency, and they have no AIP equivalent.
- The HTTP version of the etag guard is `If-Match` on the PATCH. The AIP version is the `etag` field in the body, which returns `ABORTED` (HTTP 409) on a mismatch (AIP-154). Plain HTTP uses 412 Precondition Failed instead.

## Review checklist

- A list edited by several clients through Update, with no etag. Lost updates: the last writer silently drops the other writers' elements. Recommend an etag, `Add`/`Remove`, or a sub-resource.
- An unbounded repeated field (audit entries, members, line items). The payload grows without limit and the list cannot be paginated. Recommend a documented bound or a sub-resource.
- Inlined resource bodies in a list. Violates a **must**, and data gets duplicated or goes stale. Use resource names.
- Parallel repeated fields, or a scalar list that clearly needs metadata soon. Costly to evolve, because switching from scalar to message is a breaking type change (AIP-180).
- `Add`/`Remove` on a declarative-friendly resource. Violates a **must**.
- `Add` of a duplicate silently succeeds, or `Remove` of a missing value returns 200. Violates a **must**, and clients lose the signal.
- Singular names for repeated fields (`author` for a list). Violates a **must** and confuses generated code, but it is a naming fix.
- Index paths accepted in `update_mask`. Violates AIP-161's **must**.

## Common mistakes

- Recommending `Add`/`Remove` for large lists. AIP-144 sends large data to sub-resources. `Add`/`Remove` is for atomicity with primitive values.
- Stating the 100-element bound as a **must**. It is a **should** with a rule of thumb.
- Saying that field masks can update a single list element or map entry in standard AIP usage. They cannot. Map-key paths are a non-standard extension since 2026-10-08 (AIP-161).
- Recommending `Add`/`Remove` for structured elements. AIP-144 says to use a map with Update.

## Recent changes

AIP-144 itself has not changed since 2022-06-02. AIP-161 changed on 2026-10-08: repeated fields are leaf-only in mask paths, and map-key paths and `*` collection wildcards are now non-standard extensions. Older advice that said to use `reviews.smith` or `authors.*.name` in update masks is no longer standard.
