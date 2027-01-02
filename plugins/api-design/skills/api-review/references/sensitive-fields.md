# Sensitive Fields

Sources: [AIP-147: Sensitive fields](https://google.aip.dev/147), [AIP-203: Field behavior documentation](https://google.aip.dev/203)

Related: `INPUT_ONLY`/`OUTPUT_ONLY` semantics (AIP-203, see `field-behavior.md`), field masks and round-trips (AIP-161, see `field-masks.md`), errors (AIP-193, see `errors.md`).

## Scope

AIP-147 covers one thing: data the service must **store** but that clients should not be able to **read back** after writing it (private keys, shared secrets, similar credentials). It does not cover PII handling in general, logging, encryption at rest, or access control. Do not cite AIP-147 for those.

## Rules (AIP-147)

| Situation | Pattern | Strength |
|---|---|---|
| The secret is required for the resource to exist | `INPUT_ONLY` field with no corresponding output field. The resource's existence implies the secret was stored. | **should** |
| The secret is optional | `INPUT_ONLY` field plus an `OUTPUT_ONLY` boolean named `<field>_set` | **should** |
| Users need to recognize the value without reading it | `OUTPUT_ONLY` field of the same type named `obfuscated_<field>`, used *instead of* the `_set` boolean. The obfuscation method is out of scope. | **may** |

```proto
message Integration {
  string name = 1 [(google.api.field_behavior) = IDENTIFIER];
  string shared_secret = 3 [
    (google.api.field_behavior) = INPUT_ONLY,
    (google.api.field_behavior) = OPTIONAL
  ];
  bool shared_secret_set = 4 [(google.api.field_behavior) = OUTPUT_ONLY];
}
message AccountRecoverySettings {
  string email = 1 [
    (google.api.field_behavior) = INPUT_ONLY,
    (google.api.field_behavior) = OPTIONAL
  ];
  // e.g. ada@example.com -> a**@e*****e.com
  string obfuscated_email = 2 [(google.api.field_behavior) = OUTPUT_ONLY];
}
```

AIP-203 says every field **must** carry at least one of `REQUIRED`, `OPTIONAL` or
`OUTPUT_ONLY`. So `INPUT_ONLY` needs a companion: `OPTIONAL` for a secret that can be
omitted, or `REQUIRED` when the resource can't exist without it. AIP-147's own examples
annotate only `INPUT_ONLY`. Follow AIP-203, and don't copy that omission.

From AIP-203 on `INPUT_ONLY`:
- The field is accepted in requests and left out of output.
- It **should** only be used on resource fields, or on fields of messages nested in a resource. Fields of `*Request` messages **should not** be marked `INPUT_ONLY`, because they are input-only by nature.
- Input-only fields are rare and should be considered carefully.

## REST / OpenAPI translation (general practice, not an AIP rule)

- `INPUT_ONLY` corresponds to OpenAPI `writeOnly: true`, and `OUTPUT_ONLY` to `readOnly: true`. `format: password` only hints to UIs that the value should be masked. It does not stop the server from returning the value.
- Returning the secret in Create/Update responses is the same leak as returning it in GET. `INPUT_ONLY` covers all output.

## Interaction with updates (reviewer inference, not stated in AIP-147)

- The secret never appears in GET. So a client that does a read-modify-write with `update_mask: "*"` (or with PUT) sends the secret back empty, and a full replacement clears it. An explicit mask, or the implied mask of populated fields (AIP-134), avoids this. Ask how the service handles an empty secret under `*`.
- A mask that names the secret cannot meet AIP-161's read-write consistency rule: a read with that mask returns nothing for the secret. Document that the secret is write-only, and expect clients to leave it out of masks except when they rotate it.
- Rotation: decide whether an update with a new value replaces the old one, and whether a way to clear it exists (for an optional secret, `_set` flips to false).

## Review checklist

- A secret is returned in any response (Get, List, Create, Update, LRO result, error details). Real leak. It should be `INPUT_ONLY` (AIP-147).
- The secret field is masked as `"****"` in the same field. This is not an AIP-147 pattern. Clients that round-trip the resource can overwrite the real secret with the mask string. Use `obfuscated_<field>` or `<field>_set` instead (the round-trip risk is general practice).
- An optional secret with no `_set` indicator. Usability gap (a **should**): clients cannot tell whether the secret is configured.
- The indicator is named `has_secret`, `is_secret_set`, or `secret_configured`. Naming convention issue only. AIP-147 uses a `_set` suffix, and AIP-140 says booleans **should** omit `is_`.
- The `obfuscated_` field has a different type from the original, or the design exposes both `_set` and `obfuscated_`. Minor. AIP-147 describes `obfuscated_` as same-typed and used instead of `_set`.
- `INPUT_ONLY` on request-message fields. Redundant (AIP-203 **should not**).
- Sensitive values echoed in error messages or logs. Worth flagging (general practice). AIP-147 and AIP-193 have no rule about this.

## Common mistakes

- Calling AIP-147 patterns a **must**. Required and optional secrets are **should**, and `obfuscated_` is **may**.
- Citing AIP-193 or AIP-147 for "errors must not leak secrets". Neither contains that rule. Label it general practice.
- Treating `INPUT_ONLY` as access control. It is a descriptive annotation that adds no validation (AIP-203). The server must actually leave the value out of output.
- Recommending `_set` and `obfuscated_` together as the standard pattern. AIP-147 presents `obfuscated_` as an alternative.

## Recent changes

AIP-147 has no changelog entries, and the upstream log shows no 2024-2026 changes to it. AIP-203 has had 2026 fixes elsewhere in the document, but none to `INPUT_ONLY`.
