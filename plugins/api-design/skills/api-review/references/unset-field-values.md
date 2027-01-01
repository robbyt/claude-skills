# Unset Field Values

Sources: [AIP-149: Unset field values](https://google.aip.dev/149)

Related: field behavior annotations (AIP-203, see `field-behavior.md`), serializing defaults (AIP-180, see `compatibility.md`), implied update mask (AIP-134, see `field-masks.md`).

## Rules (AIP-149)

- Services defined in protobuf **should** use the proto3 `optional` keyword on primitives **if and only if** it is necessary to distinguish "set to the default value" (`0`, `false`, `""`) from "not set".
- Services **should not** need this distinction most of the time. If an alternative design avoids it, that design is usually preferred.
- In practice, `optional` **should** only ever be used for integers and floats. `optional bool` and `optional string` go against this should. They are not forbidden, but expect a design reason.
- Presence tracking is not field behavior. A field labeled `optional` **may** also be annotated `google.api.field_behavior = REQUIRED`. The two are independent: `optional` is a wire-format and codegen switch for presence. `field_behavior` documents how the server treats the field (AIP-203).
- Adding or removing `optional` on an existing field is backwards incompatible (AIP-149). The reason given is a generated source change: in Go, `int32` becomes `*int32`. Clients and servers must then update together.

```proto
message Book {
  string name = 1 [(google.api.field_behavior) = IDENTIFIER];

  // The rating, from 0 to 5. 0 is distinct from no rating.
  optional int32 rating = 2 [(google.api.field_behavior) = OPTIONAL];
}
```

AIP-203 cross-reference (2026-06-25): the `OPTIONAL` field behavior and the `optional` presence label are not mutually exclusive. Fields with no behavior annotation are read as `OPTIONAL`, but AIP-203 says the annotation **must not** be omitted.

## Notes for reviewers

- Message-typed fields already track presence. AIP-149 is about primitives.
- Adding or removing `optional` does not change the binary wire format. It breaks generated code, and it can change serialized output (binary and JSON): a set `0` is now emitted where it used to be omitted. AIP-180 says serialization of default values **must not** change in a minor version. So the change is breaking both ways (general practice plus AIP-180, not an AIP-149 statement).
- Alternatives that avoid presence tracking: make the zero value meaningless (ratings run 1-5 and 0 means unrated), or use an enum with an `UNSPECIFIED` zero value. These fit AIP-149's "alternative design ... usually preferred", but AIP-149 does not name them.
- `google.protobuf.Int32Value` and the other wrapper types are the older way to get presence. AIP-149 recommends `optional`. It does not discuss wrappers (general practice, not an AIP rule).

## REST / JSON / OpenAPI translation (general practice, not an AIP rule)

- Proto3 JSON omits scalar fields that hold the default value unless they are `optional` and set. Without `optional`, a JSON client cannot tell `0` from unset in a response either.
- In a plain JSON API, the same question is "absent vs `null` vs `0`". OpenAPI models it with a property that is not `required`, plus `nullable` (3.0) or `type: [integer, "null"]` (3.1). Document which of the three states the server distinguishes.
- In JSON Merge Patch (RFC 7396), `null` means delete. An AIP-style update instead uses `update_mask` to clear a field: name the field in the mask and send it empty.

## Review checklist

- `optional` on a primitive with no documented reason why the default value differs from unset. Convention issue, low impact: it adds nullable or pointer types to client code.
- `optional bool` / `optional string`. This goes against AIP-149's "should only ever be used for integers and floats". Ask whether an enum or a non-zero valid range would work instead.
- A numeric field where `0` is a valid, meaningful value (price, offset, temperature, count that may be zero) but with no presence tracking. Real bug when "not provided" must be handled differently from `0`: the server cannot tell "set to 0" from "not provided", so defaults or updates silently go wrong.
- `optional` added to or removed from a shipped field. Breaking for generated clients, and it changes JSON output. Treat it as a major-version change or add a new field.
- Confusing `optional` with "not required". Check `field_behavior` separately (AIP-203).

## Common mistakes

- Saying that `optional` means the field is not required, or that `REQUIRED` and `optional` conflict. AIP-149 says they can be used together.
- Calling the `optional` rule a **must**. It is a **should** (AIP-149).
- Citing AIP-203 for presence tracking, or AIP-149 for REQUIRED/OUTPUT_ONLY semantics.
- Saying that adding `optional` is "wire-incompatible". AIP-149 bases the break on generated source changes. The serialization change falls under AIP-180.

## Recent changes

- 2024-06-05 (AIP-149): added the backwards-compatibility section. Adding or removing `optional` is breaking. Older advice that treats it as a safe, additive change is wrong.
- 2026-06-25 (AIP-203): the `OPTIONAL` field behavior now cross-references AIP-149.
