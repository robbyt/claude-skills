# Field Behavior and Field Documentation

Sources: [AIP-203: Field behavior documentation](https://google.aip.dev/203), [AIP-192: Documentation](https://google.aip.dev/192)

Related: `server-modified-values.md` (AIP-129 single owner, `effective_*`), `unset-field-values.md` (AIP-149 `optional` keyword), `field-masks.md` (AIP-161), `etags-and-freshness.md` (AIP-154).

## Annotation requirement (AIP-203)

- APIs **must** put `google.api.field_behavior` on every field of any message or sub-message used in a request.
  - Exception: the AIP-154 `etag` field *on the resource* **should not** have any field_behavior. An `etag` on a request message (e.g. `DeleteBookRequest.etag`) **should** be `REQUIRED` or `OPTIONAL` (AIP-154).
  - Exception: `oneof` fields **may** omit it, but **should** document their behavior in comments.
- The annotation **must** list every FieldBehavior value that accurately applies. It **must** include at least one of `REQUIRED`, `OPTIONAL`, or `OUTPUT_ONLY`. `FIELD_BEHAVIOR_UNSPECIFIED` **must not** be used.
- Unannotated fields are read as `OPTIONAL` for backward compatibility, but the annotation still **must not** be left off.
- The annotation is descriptive only. It adds no validation; the server still has to enforce it. Clients, CLIs, SDKs, and declarative tools generate code from it.
- Nested message annotations are independent of the parent. A `REQUIRED` field inside an `OPTIONAL` sub-message is required only when the sub-message is present.

```proto
message Book {
  string name = 1 [(google.api.field_behavior) = IDENTIFIER];
  string title = 2 [(google.api.field_behavior) = REQUIRED];
  string region = 3 [(google.api.field_behavior) = REQUIRED,
                     (google.api.field_behavior) = IMMUTABLE];
  string description = 4 [(google.api.field_behavior) = OPTIONAL];
  google.protobuf.Timestamp create_time = 5 [(google.api.field_behavior) = OUTPUT_ONLY];
  string etag = 6;  // resource etag: no field_behavior (AIP-203, AIP-154)
}
```

## Vocabulary (AIP-203)

| Value | Rule |
|---|---|
| `IDENTIFIER` | **Must** be on the resource `name` field and **must not** be on any other field, including references to other resources. Acts as output only on Create and as immutable, accepted input on Update and similar methods. |
| `REQUIRED` | **Must** be present and non-empty ("truthy") on the request or resource. **Should** be used only for (a) resource fields the user supplies (Create **must** provide a value; Update **may** omit it if it is also absent from the field mask), or (b) request-message fields, where omission **must** error (usually `INVALID_ARGUMENT`). |
| `OPTIONAL` | Not required. **May** be used on request-message fields and sub-message fields. Works alongside the proto3 `optional` presence keyword (AIP-149). |
| `OUTPUT_ONLY` | Set by the server. If a request includes it, the server **must** clear it and **must not** error. Services **must** ignore output-only paths in update masks (AIP-161). **Should** be used only on resource fields (and deeper), not on `*Response` message fields (already implied). **May** be empty. |
| `INPUT_ONLY` | Accepted but never returned. Rare; consider carefully. **Should** be used only on resource fields or their sub-messages (e.g. `ttl`, AIP-214). **Should not** be used on `*Request` message fields (already implied). Alone it does not satisfy the "at least one of REQUIRED/OPTIONAL/OUTPUT_ONLY" **must**, so pair it with `REQUIRED` or `OPTIONAL`. |
| `IMMUTABLE` | Cannot change after creation. Applies to input or output fields, required or optional; it does not imply either, so pair it. On Update, if an immutable field is sent (even in the mask), the service **should** ignore it when the value matches and **should** return `INVALID_ARGUMENT` when it differs. "Conditionally immutable" fields **must not** use it. |
| `UNORDERED_LIST` | On a repeated resource field: **should** be used if the service does not guarantee the order the user sent, including when it sorts. The order returned **may** be stable or random. |

"Truthy": a non-zero, non-empty, non-`false` primitive; a repeated field or map with at least one entry; a message with at least one truthy field. Consequences: a `REQUIRED` bool must be `true`, and a `REQUIRED` enum rejects its zero value.

`REQUIRED` **should not** be used to mean "always present in responses", "required in some situations", or on fields that are never user input.

## Backward compatibility (AIP-203)

Breaking: adding `REQUIRED` to an existing field; adding a new `REQUIRED` field to an existing request; adding `OUTPUT_ONLY` to a field that was accepted as input; adding `INPUT_ONLY` to a field that was returned; adding `IMMUTABLE` to a mutable field; removing `OUTPUT_ONLY`; removing `IDENTIFIER`.

Compatible: adding `OPTIONAL`; adding `IDENTIFIER` to an existing `name`; `REQUIRED` → `OPTIONAL`; `OUTPUT_ONLY` and/or `IMMUTABLE` → `IDENTIFIER`; removing `REQUIRED`, `INPUT_ONLY`, or `IMMUTABLE`.

## Documentation rules (AIP-192)

- Public comments **must** be on every service, method, message, field, enum, and enum value, even when the comment is trivial. Services **should** say what the service is and what users can do with it.
- Style: American English. The first sentence **should** omit the subject and use third-person present tense ("Creates a book…"). **Should** avoid jargon, slang, and idioms.
- Field descriptions **should** be brief but complete. Check for: units, accepted ranges and whether bounds are inclusive, string length and allowed characters, whether over-length input is truncated or rejected, whether the field is always present, the default when omitted, idempotency, and side effects.
- Formatting **must** be CommonMark. Headings, tables, raw HTML, and ASCII art **must not** be used. External links **must** be absolute URLs.
- Cross-references **must** use a fully qualified name, a scope-relative name, or an implied reference (`[Book][]`). They **must not** go through a containing field name (`[x][Book.author.family_name]` will not resolve).
- Deprecation: set `deprecated = true` **and** start the comment with `Deprecated: `, followed by the alternative, or a reason if there is none (both **must**).
- Internal notes (TODOs, non-public links) **must** be wrapped in `(-- --)`. Comments **should** be leading only, and **must not** use both a leading and a trailing comment on one element.

## REST / OpenAPI translation (general practice, not AIP rules)

| AIP | OpenAPI | Caveat |
|---|---|---|
| `OUTPUT_ONLY`, `IDENTIFIER` on create | `readOnly: true` | OpenAPI says readOnly properties SHOULD NOT be sent. AIP-203 requires the server to *ignore* them, not reject them. Strict validators that return 400 on readOnly input violate the AIP rule. A readOnly field in `required` is required only in responses (OAS 3.0). |
| `INPUT_ONLY` | `writeOnly: true` | Same shared-schema caveat, in the other direction. |
| `REQUIRED` | `required: [...]` | On a schema shared by request and response, this also claims the field is always in responses. Use separate request/response schemas or readOnly/writeOnly. |
| `IMMUTABLE` | no keyword | State it in the description ("Immutable.") or an `x-` extension. Google's generated REST docs prefix descriptions with "Required.", "Output only.", "Immutable." |
| AIP-192 deprecation | `deprecated: true` plus a description | |

## Recent changes

- **2026-06-25** (AIP-203): `OPTIONAL` note added: the field_behavior `OPTIONAL` and the proto3 `optional` keyword are not mutually exclusive (AIP-149).
- **2026-06-24** (AIP-203): `oneof` fields **may** omit field_behavior if documented.
- **2026-06-08** (AIP-203): AIP-154's resource-etag exemption copied into AIP-203. The resource `etag` **should not** carry any field_behavior. Before this, AIP-203's blanket "every field" rule conflicted with AIP-154, and reviewers often asked for `OUTPUT_ONLY`/`OPTIONAL` on the resource etag. That advice is now wrong.
- **2024-10-29** (AIP-192): cross-reference resolution rules added.
- **2024-03-07** (AIP-203): Clarified that `INPUT_ONLY` alone is insufficient; it still needs `REQUIRED` or `OPTIONAL`.

## Review checklist

- **Breaks clients or loses data:** a field that the server both accepts and overwrites (no single owner, AIP-129). `OUTPUT_ONLY` input rejected with 400 instead of ignored, which breaks read-modify-write clients. An immutable field silently changed, or silently ignored when the value differs. Behavior changes from the breaking list above.
- **Contract clarity (high for SDK/Terraform consumers):** missing annotations on request or resource fields. `IDENTIFIER` missing from `name`, or used on a reference. `REQUIRED` used for "conditionally required". `IMMUTABLE` used for conditionally immutable. An OpenAPI `required` list that lies about responses.
- **Correctness of semantics:** `request_id`, `page_token`, or other `*Request` fields marked `INPUT_ONLY` (should be `OPTIONAL`/`REQUIRED`). `*Response` fields marked `OUTPUT_ONLY`. A user-settable `State` (AIP-216).
- **Docs (polish unless units/limits are missing):** no units or ranges, no default, no truncate-vs-error behavior, deprecation without `Deprecated:` and an alternative.

## Common mistakes

- Saying annotation is a "should". It is a **must** for fields of request messages and sub-messages, with only the resource-etag and oneof exceptions.
- Annotating the resource `etag` as `OUTPUT_ONLY` or `OPTIONAL`. It should have none.
- Calling `request_id` or `password` in a request message `INPUT_ONLY`. Those are request fields; use `OPTIONAL`/`REQUIRED`.
- Treating `IMMUTABLE` as meaning "required on create". It says nothing about required or optional.
- Thinking the annotation enforces anything at runtime. It doesn't.
