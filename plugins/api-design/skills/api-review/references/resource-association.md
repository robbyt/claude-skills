# Resource Association (multi-parent, many-to-many)

Sources: [AIP-124: Resource association](https://google.aip.dev/124)

Related: AIP-121 (acyclic relationships), AIP-122 (reference fields), AIP-144 (repeated fields), AIP-159 (reading across collections), AIP-160 (filtering).

## Core rule (AIP-124)

A resource **must** have at most one canonical parent, and `List` requests **must not** require two distinct "parents" to work. Top-level resources have no parent.

"At most one canonical parent" applies to each resource *instance* (AIP-121). A resource *type* may still declare several patterns (AIP-123 multi-pattern, e.g. `projects/{p}/books/{b}` and `organizations/{o}/books/{b}`). In that case the `parent` field uses `child_type` (AIP-122). That is not a violation.

## Multiple many-to-one associations (AIP-124)

- The resource **must** choose at most one of the related types as canonical parent. It **may** point to the others through reference fields.
- List **must** treat `string parent` as required (AIP-132) and **must not** add more required arguments.
- List **should** include a `string filter` field so users can filter by the other associations (AIP-160).
- Reference fields **must** accept the same resource name format as the referenced resource's `name` field. So `author: "authors/twain"`, not `author: "twain"`.

```proto
message Book {
  option (google.api.resource) = {
    type: "library.googleapis.com/Book"
    pattern: "publishers/{publisher}/books/{book}"   // Publisher is canonical parent
  };
  string name = 1 [(google.api.field_behavior) = IDENTIFIER];
  string author = 2 [(google.api.resource_reference) = {
    type: "library.googleapis.com/Author"
  }];
}
```

HTTP: `GET /v1/publishers/-/books?filter=author="authors/twain"`. The `-` wildcard is an AIP-159 feature. The method **must** document that it supports it, and the URI pattern **must** use `*` and not hard-code `-` (AIP-159).

## Many-to-many (AIP-124)

- An API **may** contain many-to-many relationships. It **should** use a repeated field of resource names, following AIP-144.

```proto
repeated string authors = 2 [(google.api.resource_reference) = {
  type: "library.googleapis.com/Author"
}];
```

- If a repeated field is too restrictive, or the association needs its own metadata, the API **may** model it as a sub-resource with two one-to-many associations (e.g. `publishers/{p}/books/{b}/authors/{book_author}` with an `author` reference field and a `role`).
- The sub-resource pattern is only recommended in those two cases. Otherwise prefer the repeated field.

What AIP-144 adds that matters for association lists:
- A repeated field **must not** inline the body of another resource. It **should** hold resource names.
- It **should** have an enforced upper bound (rule of thumb: 100 elements). If the data can grow too large, the API **should** use a sub-resource instead.
- Standard Update can only replace the entire list, because field masks cannot address individual entries. That is fine for small lists where races are not an issue or are guarded by etags (AIP-154). If atomic add or remove is needed, the API **should** define `Add*`/`Remove*` custom methods (`POST ...:addAuthor`). Declarative-friendly resources **must** use standard Update and not introduce Add/Remove.
- The field name **must** be plural.

## REST translation (general practice, not AIP rules)

- A nested route such as `/authors/{a}/books` that lists books whose canonical parent is a publisher creates a second parent for the same instance. Use a filter on the canonical collection instead, or a custom method on Author if a curated view is needed.
- A join-table resource with its own URL (`/bookAuthors/{id}` at top level) is the sub-resource pattern. Put it under one side, and only when it carries metadata.
- PATCHing a repeated `authors` array replaces the whole list. Concurrent editors lose each other's changes unless the resource uses etags (AIP-154) or the API offers add/remove methods.

## Review checklist

- **Breaks clients / loses data:** List requires two parent-like arguments. A resource instance is reachable under two different canonical names (clients store a name that may later be "wrong"). Reference fields accept bare IDs or a format different from the target's `name`. A whole-list replacement on a large or concurrently edited association without etags or add/remove methods (lost updates). Cyclic user-set references between the associated resources (AIP-121).
- **Contract quality:** no `filter` on List to query by the secondary association. An unbounded repeated association field. An association sub-resource with no metadata, where a repeated field would do.
- **Polish:** missing `resource_reference` annotations, a singular name on a repeated field.

## Common mistakes

- Saying "exactly one canonical parent". The rule is "at most one": top-level resources have none.
- Calling multi-pattern resource types a violation of AIP-124. The rule is per instance.
- Calling the association sub-resource the default for many-to-many. AIP-124 says **should** use a repeated field, and only **may** use a sub-resource, when there is metadata or the repeated field is too restrictive.
- Claiming AIP-124 mandates the `-` wildcard for cross-parent queries. AIP-124 only requires the single `parent` and recommends `filter`. Wildcards are optional (AIP-159 **may**).

No changelog entries for AIP-124 since 2021-04-07 (reference fields accept the target's `name` format).
