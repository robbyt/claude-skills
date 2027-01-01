# Partial Responses

Sources: [AIP-157: Partial responses](https://google.aip.dev/157)

Related: field mask syntax and non-standard extensions (AIP-161, see `field-masks.md`), top-level enums (AIP-126), default-value changes as breaking (AIP-180, see `compatibility.md`), Get and Update responses (AIP-131, AIP-134).

## Which pattern (AIP-157)

- Partial responses are optional: APIs **may** support them.
- When they are needed, APIs **should** use **view enums** as the primary pattern. This has been the case since 2026-10-08. Older guidance that preferred field masks is out of date.
- As an alternative, an API **may** support a field mask parameter in a side channel (infrastructure level).
- A `read_mask` field on the request message is **DEPRECATED** for Google APIs, which **must** use the system parameter instead. AIP-157 keeps the guidance only for legacy and non-Google APIs.
- AIP-131 (Get) and AIP-134 (Update) allow a partial response in place of the fully populated resource when there is a reason for one, citing AIP-157. This comes from AIP-131 and AIP-134; AIP-157 itself does not say it.

## View enum (AIP-157)

```proto
enum BookView {
  BOOK_VIEW_UNSPECIFIED = 0;  // Documented: behaves as BASIC.
  BOOK_VIEW_BASIC = 1;
  BOOK_VIEW_FULL = 2;
}
message ListBooksRequest { /* parent, page_size, page_token ... */ BookView view = 4; }
```

- It **should** be a field named `view` on the request message.
- The enum name **should** end in `View`.
- It **should** have at least `BASIC` and `FULL`. Other values **may** be added.
- `UNSPECIFIED` **must** be valid, not an error. The API **must** document what it does.
  - For List, the effective default **should** be `BASIC`.
  - For Get, Create, Update, Soft Delete, and custom methods, the default **should** be `BASIC` or `FULL`.
- The enum **should** be top-level in the proto file so Get and List can share it (AIP-126). If several views overlap but differ, nest each view enum inside its resource (**should**) to avoid name collisions.
- Fields **may** be added to a view over time. Removing a field from a view **must not** happen, because it is breaking.
- If a partial response is the default for standard methods, declarative clients work less well. If partial responses are needed, give clients a way to ask for the full resource, such as a `FULL` view.

## Field mask parameter (AIP-157)

- It **should** travel in a side channel: an HTTP query parameter, an HTTP header, or gRPC metadata. It **should not** be a request-message field. Google Cloud uses the `fields` system parameter (query) or the `X-Goog-FieldMask` header. These are Google infrastructure names, not AIP requirements.
- The value **must** be a `google.protobuf.FieldMask`. The parameter **must** be optional.
- If the parameter is omitted, the response **must** contain all fields, or the method's documented default view.
- The following are advisory. The source states them without bold RFC-2119 keywords:
  - Infrastructure or proxies may support `*` to mean all fields. Standard protobuf libraries do not recognize `*`.
  - Intermediaries may normalize, transform, or drop mask paths. An empty mask should generally be treated as all fields (or the default view).
  - APIs are discouraged from supporting non-terminal repeated paths such as `authors.*.given_name`. Those are non-standard extensions under AIP-161.
- Changing the default of the mask parameter is a breaking change (AIP-157, AIP-180).

## Legacy `read_mask` request field (AIP-157)

For existing or non-Google APIs only. It **may** be supported. It **must** be a `FieldMask` and **should** be named `read_mask`. It **should** be optional, and if it is omitted, all fields **must** be returned. Standard libraries do not support `*` or non-terminal repeated paths. AIP-157 gives the reason for the deprecation: the infrastructure already filters responses, so a per-method field is redundant and can conflict with that filter.

## REST / JSON translation

- A view is a query parameter: `GET /v1/publishers/1/books?view=BOOK_VIEW_BASIC`. Transcoded enum query parameters take the full enum value name (protobuf/transcoding behavior, not an AIP rule). A plain JSON API can use shorter values. If it does, document them.
- In plain REST APIs, `?fields=a,b.c` is the common way to do a side-channel mask (general practice, not an AIP rule). Keep paths relative to the resource. In List responses, make clear whether a path applies to each item or to the response wrapper. AIP-157 does not address this, and Google's `fields` parameter applies to the response message.

## Review checklist

- A field is removed from an existing view, or a documented default view or default mask changes. Breaking: clients silently lose data.
- `UNSPECIFIED` is rejected, or its behavior is undocumented. This violates a **must**, and clients that omit `view` get errors or unpredictable payloads.
- List returns large or expensive fields by default when there is no `BASIC` default. Performance issue (a **should**), not a correctness one.
- A new API adds `read_mask` to request messages. Deprecated pattern. Recommend a view enum, or a side-channel mask if fine-grained selection is really needed.
- An omitted field mask returns anything other than the full resource or the documented default view. Violates a **must**.
- A partial response by default with no way to get the full resource. This hurts declarative clients and Update round-trips.
- View enum names like `SUMMARY`/`DETAILED` with no `BASIC`/`FULL`. Convention issue only (a **should**).
- Resources that are small and cheap to compute do not need partial responses at all. Partial responses are optional (**may**).

## Common mistakes

- Calling field masks the preferred pattern. Since 2026-10-08, view enums are the primary pattern (**should**).
- Saying that `*` **must** return all fields. No such rule exists. `*` is an optional infrastructure feature that standard libraries do not recognize.
- Saying that read masks **may** use non-terminal repeated fields. They are discouraged.
- Saying that `name` is always returned regardless of the mask. AIP-157 says no such thing.
- Calling `read_mask` the current Google pattern, or calling it forbidden for everyone. It is deprecated for Google APIs and still described for legacy and external use.

## Recent changes

- 2025-06-16: the `read_mask` guidance was reinstated, marked historical/external only.
- 2025-10-03: default-view guidance added for Create, Update, Soft Delete, and custom methods, plus the declarative-client warning.
- 2026-10-08: view enum became the primary recommendation. `*` and non-terminal repeated paths were clarified as unsupported by standard protobuf libraries.
