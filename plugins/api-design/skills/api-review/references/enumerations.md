# Enumerations

Sources: [AIP-126: Enumerations](https://google.aip.dev/126)

Related: state enums are AIP-216 (see `resource-lifecycle.md`), compatibility of adding values is AIP-180 (see `compatibility.md`), standardized codes are AIP-143 (see `naming-and-fields.md`), and `optional`/presence is AIP-149 (see `unset-field-values.md`).

## When to use an enum (AIP-126)

- APIs **may** use enums for value sets expected to change infrequently. Enums **should** get new values rarely; the rule of thumb is no more than once a year.
- If the set changes often, the API **should** use a `string`. It **must** document the allowed values, and the values **should** be `kebab-case`.
- Enums **should not** be used when a widely adopted standard exists (BCP-47 language codes, media types, and so on). Use the standard representation, even if only a few values are allowed (see AIP-143).
- A `bool` **may** be used when it is clear no more values will ever be needed. Its default **must** be `false`. Naming the field so `false` is the safe or common case follows from this (general practice, not an AIP rule).
- Proto3 cannot tell `false` from unset. If that distinction matters, an enum **may** be the better design (`google.protobuf.BoolValue` is also available; see AIP-149 for `optional`).
- An enum shared across APIs **may** be used, but the value-to-integer mapping **must** match in every API.

## Definition rules (AIP-126)

```proto
message Book {
  enum Format {
    // Default value. This value is unused.
    FORMAT_UNSPECIFIED = 0;
    HARDBACK = 1;      // nested: no FORMAT_ prefix
    PAPERBACK = 2;
  }
  Format format = 2;   // enum declared immediately before use
}
```

- All values **must** be `UPPER_SNAKE_CASE`.
- The first (zero) value **should** be `{ENUM_NAME}_UNSPECIFIED`.
  - Exception: when there is a clearly useful zero value. In particular, an enum that needs `UNKNOWN` should usually make `UNKNOWN` the zero value rather than having both. `UNKNOWN` **may** be prefixed with the enum name (`FORMAT_UNKNOWN`) to avoid collisions.
- An enum used by only one message **should** be nested in that message and **should** be declared right before the field that uses it.
  - Non-zero values of a nested enum **should not** repeat the enum name. Use `ACTIVE`, not `STATE_ACTIVE`, because callers already write `State.ACTIVE`.
- An enum used by several messages **should** be at package level and **should** be at the bottom of the file (AIP-191).
  - Package-level values **should** be prefixed with the enum name (`FORMAT_HARDBACK`). C++ and some other languages hoist values into the package namespace, so two enums with a shared value name would collide.
- Enums **should** document whether they are frozen or may gain values.

## Behavior notes from related AIPs

- `REQUIRED` on an enum field means the zero value is rejected, because it cannot be told apart from unset (AIP-203).
- Adding enum values **may** be done within a major version. Values **may** be added freely to request-only enums. Enums in responses or resources that may grow **should** say so; new values **may** still be added, but with caution, since client code may not handle unknown values (AIP-180).
- Removing or renaming an enum value **must not** happen within a major version (AIP-180).
- State enums **should** be named `State`, **should** be output only, and **should not** be set by Create or Update. Use state-transition custom methods instead (AIP-216).

## REST / JSON translation (general practice, not AIP rules)

- The proto3 JSON mapping serializes enums as the value *name* (`"HARDBACK"`). For JSON clients, the name is the contract, so renaming a value breaks them even if the number stays the same.
- An OpenAPI `enum:` list is closed. Many generators produce code that fails to deserialize an unknown value. If the set may grow, document it as open-ended and tell clients to treat unknown values as unspecified, or model it as a documented string.
- Zero/unspecified in JSON usually means the field is absent. Don't give `*_UNSPECIFIED` business meaning (e.g. "default tier"). Define an explicit value and document what the server does when the field is unset.

## Recent changes

- **2025-10-03** (AIP-126): Added that the `UNKNOWN` zero-value exception **may** use the enum-name prefix (`STATE_UNKNOWN`).

## Review checklist

- **Breaks clients:** renaming or removing values after GA. An output enum gaining values with no "may grow" documentation, where clients use closed OpenAPI enums or exhaustive switches. Reusing an integer for a different meaning. Integer mapping mismatches between APIs sharing an enum.
- **Data ambiguity:** a meaningful zero value, but only where the API must tell "unset" apart from that value (they become indistinguishable). A clearly useful zero value such as `UNKNOWN` is allowed (AIP-126), so don't recommend renumbering when unset and zero really mean the same thing. A `bool` whose `false` default is the unsafe case. A `bool` where three states are actually needed.
- **Design fit:** an enum for codes that have a standard (AIP-143), which should be `string`. An enum that changes monthly (should be a documented `string` in `kebab-case`). A user-settable `State` field (AIP-216).
- **Breaking to fix after GA (fix before v1 / freeze):** a real value at 0 (e.g. `FICTION = 0`) where the API must tell unset apart from it, and package-level values without a prefix (or nest a single-use enum instead). These are **should** rules (AIP-126). The urgency comes from the fix becoming a renumber or rename later (AIP-180).
- **Polish:** nested values with a redundant prefix, and frozen-or-growing not documented (say so before new values ship).

## Common mistakes

- Saying nested enum values should be prefixed. Only package-level values should be. Nested values **should not** be.
- Calling `_UNSPECIFIED` a must. It is a **should**, with an `UNKNOWN`/useful-zero exception.
- Claiming adding enum values is always breaking, or always safe. AIP-180 allows it, with documentation and caution for output enums.
- Recommending `SCREAMING_CASE` for string-typed enumerations. AIP-126 says string values **should** be `kebab-case`.
