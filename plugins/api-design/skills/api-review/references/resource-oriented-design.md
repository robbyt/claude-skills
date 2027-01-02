# Resource-Oriented Design, Names, Types, Method Choice

Sources: [AIP-121: Resource-oriented design](https://google.aip.dev/121), [AIP-122: Resource names](https://google.aip.dev/122), [AIP-123: Resource types](https://google.aip.dev/123), [AIP-130: Methods](https://google.aip.dev/130)

## Resources and methods (AIP-121)

- An API **should** be modeled as a resource hierarchy: each node is a resource or a collection of same-typed resources.
- Designers **should not** expect the API to mirror the database schema; an API identical to the DB schema is called an anti-pattern.
- A resource **must** support Get (clients need it to verify state after Create/Update/Delete).
- A resource **must** support List, except singletons (AIP-156).
- When a standard method (or a custom method in the same service) takes or returns the resource, the resource schema **must** be the same across all of them. No "CreateBookInput" vs "Book" shapes.
- APIs **should** prefer standard methods over custom methods. Custom methods use normal HTTP verbs (usually `POST`) with the verb in the URI (`:archive`), not a new HTTP verb.
- The protocol **must** be stateless: each request is independent, and every resource is directly addressable without a sequence of prior calls to "reach" it.
- Relationships via resource references **must** form a directed acyclic graph, and the parent-child relationship **must** be acyclic. Each resource instance has one canonical parent (AIP-124). Relationships carried only in output-only fields are exempt.

### Strong consistency (management plane only, AIP-121)

Completion of a management-plane mutation (success or error, sync or LRO) **must** mean the resource's existence and all user-settable values have reached steady state. Output-only values unrelated to resource state **should** also be steady. Output-only fields that reflect live state (e.g. `state`) may keep changing afterwards.

After the latest mutation, a Get **must** return: the created resource; the final values from the update; or `NOT_FOUND` (or the resource in `DELETED` state under soft delete, AIP-164). AIP-121 states this for Get; it does not state a List rule.

HTTP equivalent: read-your-writes. A `201`/`200` response or a `done` LRO means a following `GET` sees the new state (general practice, not an AIP rule).

### Choosing a method category (AIP-130)

Authors should choose in this order: (1) standard methods, (2) batch or aggregated methods, (3) custom methods on a resource, collection, or stateless, (4) streaming. Standard methods are automatable in declarative clients, CLIs, UIs and SDKs. Mutating custom methods are "unused or handwritten" in declarative clients. Streaming methods are handwritten everywhere except SDKs. The "should" in AIP-130 is lowercase prose, not a normative keyword.

## Resource names (AIP-122)

- Names **must** be unique within the API. Format is a URI path without the leading slash: `publishers/123/books/les-miserables`.
- Segments **should** alternate collection ID / resource ID. Segments **must** be separated by `/`. Non-terminal segments **must not** contain `/`. The terminal segment **should not** contain `/`.
- Names **should** use only DNS characters (RFC-1123). Resource IDs **should not** use upper case. Avoid characters that need URL escaping or are non-ASCII. If Unicode cannot be avoided, names **must** be stored in NFC (AIP-210).
- A resource **must** expose a `name` field with its resource name. The field **must** be a `string` called `name`, **should** be the first field, and takes `field_behavior = IDENTIFIER` (AIP-203: it is not accepted as input on Create, and is immutable but accepted as input on Update).
- A separate ID field (`book_id`) **may** be present and **must** be `OUTPUT_ONLY`. A system-generated `uid` **may** be present and **must** be `OUTPUT_ONLY`.
- Resources **must not** expose tuples, self-links, or other forms of identification. All ID fields **should** be strings.
- Fields **must not** be called `name` except for the resource name. Use `display_name` or similar for other uses.

### Collection identifiers
- **Must** be the plural form, concise American English, `camelCase`, matching `/[a-z][a-zA-Z0-9]*/`. Do not coin plurals ("infos"); use the singular when there is no plural form.
- **Must** be unique within a single name (`people/x/people/y` is invalid).
- Nested collections **may** drop a redundant parent prefix, and an API **should** use the short form: `users/u1/events/e1` for `UserEvent`. The message, type, `singular` and `plural` stay `UserEvent` / `userEvent` / `userEvents`. If the API shortens, it **must** do so consistently in every pattern and reference.

### Resource IDs
- If IDs are user-specified, the API **must** document the allowed format. IDs **should** follow RFC-1034 (letters, digits, hyphen; start with a letter; end with a letter or digit; max 63 characters) and **should** be lower case: `^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$`. Non-ASCII **should not** be allowed; if it is, follow AIP-210.
- If IDs are server-assigned, the API **should** document the basic format and upper bounds.
- Whether IDs must be user-settable is in AIP-133, not AIP-122: **must** on the management plane, **should** on the data plane (see `planes.md`).
- Aliases such as `users/me` **may** be offered, but all data the API returns **must** use the canonical name.

### Full resource names and URIs
- For references into an arbitrary API, a service **should** use the full resource name: `//library.googleapis.com/publishers/123/books/les-miserables` (the service name, not the endpoint). It **should not** be used where the owning API is clear.
- The resource URI (`https://library.googleapis.com/v1/publishers/123/books/...`) adds scheme, endpoint and version. The version is never part of the resource name, because names persist across major versions.

### Request fields
- Requests that retrieve or act on an existing resource (Get, Delete, custom methods such as `ArchiveBook`): the first field **should** be the resource name, which **must** be a `string` called `name`, and it **should** carry `google.api.resource_reference { type: ... }` (AIP-122).
- **Update is the exception (AIP-134).** The request carries the resource message itself (`Book book = 1`, mapped to the PATCH body), and the name comes from `book.name`, bound in the path as `{book.name=publishers/*/books/*}`. Don't flag an Update request for lacking a top-level `name` field, and don't recommend adding one.
- List/Create requests: the first field **should** be `string parent`, annotated with the parent's `type`. If there is more than one possible parent type, annotate with `child_type` instead. Fields **should not** be called `parent` for any other purpose.

### Fields referencing other resources
- **Should** be `string` holding the other resource's name, named after the target message in snake_case (`shelf`, optionally `dusty_shelf`). **Should not** use a `_name` suffix unless ambiguous. If only the ID is possible, **should** use an `_id` suffix.
- **Should** carry `google.api.resource_reference` with the target `type`.
- **Should not** embed the other resource's message, except (a) internal-only APIs with tight lifecycle coupling and inherited permissions, or (b) AIP-162 revisions. Embedding complicates lifecycle, bypasses the referenced resource's permissions, and couples schemas.

## Resource types (AIP-123)

- APIs **must** define a type per resource: `{Service Name}/{Type}`, e.g. `pubsub.googleapis.com/Topic`. The type name **must** match the message name, start upper case, be alphanumeric, singular, PascalCase.
- APIs **should** annotate with `google.api.resource`. In that annotation:
  - `pattern` **must** correspond to the resource name. Variables **must** be `snake_case` matching `[a-z][_a-z0-9]*[a-z0-9]`, **must not** end in `_id`, **must** be unique within the pattern, and **must** be the singular of the type (`{topic}`).
  - `singular` **must** be the lowerCamelCase type. `plural` **must** be its lowerCamelCase plural. Collection segments **must** match the plural, except for shortened nested collections.
  - With multiple patterns, new ones **must** be appended. Existing ones **must not** be removed or reordered, because that breaks generated clients. Patterns **must** be unique after stripping ID segments (`user/{user}` and `user/{a}~{b}` collide).

```proto
message Book {
  option (google.api.resource) = {
    type: "library.googleapis.com/Book"
    pattern: "publishers/{publisher}/books/{book}"
    singular: "book"
    plural: "books"
  };
  string name = 1 [(google.api.field_behavior) = IDENTIFIER];
}
```

## REST / OpenAPI translation

- URL = `/{version}/{resource name}`. The major version **must** be the first path segment (AIP-185), but it is not part of `name` (AIP-122). The bullets below are general practice, not AIP rules.
- OpenAPI path parameters cannot contain `/`, so specs split the name into `{publisherId}`/`{bookId}`. That is fine, as long as the JSON body's `name` carries the full relative name and clients store that string, not the ID pair.
- `links.self`, HAL `_links` and JSON:API `id`+`type` tuples are what AIP-122 forbids as identification. Return `name` instead.

## Recent changes

- 2025-03-10 (AIP-122): dropped the rule that discouraged UUID-like user-specified IDs. A UUID is now an acceptable user-specified ID.
- 2025-01-09 (AIP-123): the type name **must** match the message name.
- 2024-08-07 (AIP-123): multi-pattern ordering is a compatibility requirement.
- 2024-07-08 (AIP-121): parent-child relationships explicitly **must** be acyclic.
- 2024-06-14 (AIP-122): for nested collections, shorten only pattern segments. `singular`/`plural` stay unshortened.

## Review checklist

- **Breaks clients / data integrity:** a resource with no Get, or a non-singleton with no List. Different resource shapes across Create/Get/Update. Cyclic user-set references (create/delete ordering deadlocks). Management-plane mutations that return before state is readable (declarative tools and scripted orchestration fail). Non-unique names. Reordered or removed resource patterns. Reference fields holding bare IDs where names are expected.
- **Correctness of contract:** `name` missing or not a string; `name` used for a display label; self-links or tuple IDs; undocumented user-ID format; aliases (`me`) leaking into responses.
- **Convention / polish:** collection casing and pluralization, `_id` in pattern variables, `name` not first, missing `resource_reference` annotations, non-shortened nested collections, version in the resource name.

## Common mistakes

- Saying `name` is `OUTPUT_ONLY`. It is `IDENTIFIER` (AIP-203). Only `book_id` and `uid` are `OUTPUT_ONLY`.
- Citing "4-63 characters" as the ID rule. AIP-122 says RFC-1034, 1-63 characters, and no trailing hyphen. The 4-63 appears only in an AIP-133 sample comment.
- Calling `google.api.resource` / `resource_reference` annotations a **must** in general. They are **should** (AIP-122/123). Defining a resource type is the **must**. Exception: the `name` field of a standard Get, Update or Delete request **must** identify the resource type (AIP-131/134/135).
- Treating "user-settable IDs" as an AIP-122 rule. It comes from AIP-133 and depends on the plane.
- Saying strong consistency applies to every API. AIP-121 scopes it to the management plane.
- Flagging UUID user IDs as a violation. That rule was removed in 2025.
