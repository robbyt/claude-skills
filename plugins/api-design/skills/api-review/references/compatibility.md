# Backward Compatibility

Sources: [AIP-180: Backwards compatibility](https://google.aip.dev/180), [AIP-200: Precedent](https://google.aip.dev/200). Related rules cited inline: AIP-203 (field behavior), AIP-149 (presence), AIP-158 (pagination), AIP-151 (LRO), AIP-123 (resource types), AIP-134 (update). Stability levels and version naming are in `versioning-and-stability.md` (AIP-181, AIP-185).

## Baseline (AIP-180)

- Existing client code **must not** be broken by a minor or patch update. Old clients **must** work against newer servers with the same major version.
- Three kinds of compatibility, each **must**:
  - **Source**: old code compiles and runs against the new client library.
  - **Wire**: serialization still matches.
  - **Semantic**: old code still gets what reasonable developers expect.
- AIP-180's list is **indicative, not exhaustive** (**should** be treated that way). It assumes protobuf and JSON, and many consumers in many languages whom the producer does not control.
- APIs with a limited scope (same-team clients, or enforced client updates) **should** work out their own requirements. Don't apply public-API strictness to an internal API with lock-step deploys without asking.
- Compatibility obligations depend on stability level. Alpha may break. Beta may break after a deprecation period. See `versioning-and-stability.md`.

## Breaking: must not, within a major version (AIP-180 unless noted)

| Change | Notes |
|---|---|
| Remove a component (interface, method, message, field, enum, enum value) | Removing is incompatible. |
| Rename a component | A rename is remove + add. You **may** add the new name, but **must not** remove the old. If both can carry conflicting values, the behavior **must** be specified. |
| Change a field's or message's type | Breaking **even if wire-compatible** (e.g. int32 to int64), because generated code changes. |
| Move a component to another proto file | Wire-compatible, but breaks C++/Python imports. |
| Move an existing field into or out of a `oneof` | Breaks Go stubs. |
| Add a **required** field to an existing request message or resource | Also: make an optional field `REQUIRED`, or add `OUTPUT_ONLY`, `INPUT_ONLY` or `IMMUTABLE` to an existing field (AIP-203). |
| Add or remove the proto3 `optional` qualifier | Changes generated types, e.g. `string` to `*string` in Go (AIP-149). |
| New client-populated field whose default behavior differs from before | Default **must** equal the pre-field behavior. |
| Stop populating a field the server used to populate | **must** keep populating it, even if redundant. |
| Change a resource's name | **must not**, **even across major versions**. The same resource **must** have the same name in v1 and v2. |
| Change the set of valid resource names, in **either** direction | **should not**. Tighter formats reject old requests. Looser ones break clients that store or validate names per the docs. |
| Reorder or remove patterns of a multi-pattern resource | Add new patterns only at the end (AIP-123). |
| Raise the upper bound of a string's size | **should** be treated as incompatible: DB columns, URL limits. Padding to a fixed size is allowed but **must** be documented. |
| Change the format or algorithm of an existing field's value | Applies even to `OUTPUT_ONLY` fields (IPv4 to IPv6, ID format, hash). Needs a new version. |
| Change a static default value of a field on a **resource** | **must not**. Dynamic defaults (e.g. an assigned IP) are exempt. This rule covers resource fields only. Request-parameter defaults such as `page_size` are different: see the semantic-change notes below. |
| Change whether a default-valued field is serialized (omitted vs present) | **must not**. Clients may treat presence as meaningful. |
| Add pagination to a List that returned everything | Behaviorally breaking: old clients assume a complete result (AIP-158). |
| Change an LRO's `response_type` or `metadata_type` | AIP-151. Changing a method to or from an LRO changes its signature, so treat that as breaking too (general practice). |
| Other visible behavior changes likely to break reasonable code | **must not**, even if undocumented. This is a judgment call, and the AIP says it is not meant to freeze everything. |

## Usually safe (AIP-180)

- New interfaces, methods, messages, optional fields and enums **may** be added, as long as old-client behavior is unchanged (above).
- **Enum values**: **may** be freely added to enums used **only in requests**. For enums in **responses or resources**, clients will see the new value and may not handle it. If growth is expected, it **should** be documented, and values **may** still be added "with appropriate caution".
- `REQUIRED` to `OPTIONAL`, adding `OPTIONAL`, or adding `IDENTIFIER` to an existing `name` field (AIP-203).
- Relaxing validation of ordinary input values (general practice, not stated in AIP-180). But **not** resource-name formats (**should not**) and **not** string length bounds (**should** treat as incompatible). See above.
- New fields can clash in generated code, e.g. adding `foo_value` when `foo` exists. Producers **should** know their users' tooling.

## Update semantics and compatibility (AIP-134)

- `PUT` (full replacement) is "strongly discouraged". Adding any field then breaks old clients, because their PUT wipes the new field. PATCH with an `update_mask` is the compatible path.
- An **omitted** `update_mask` **must** be treated as "all populated fields". An old client's PATCH therefore doesn't clear fields it doesn't know.
- `update_mask: "*"` (full replacement, **must** be supported) has the **same hazard as PUT**. A client that sends `*` without knowing about newly added mutable fields resets them. AIP-134 says the safest choice is explicit paths. Consumers **should** use `*` only when that risk is acceptable. Don't call `*` risk-free.

## REST/JSON/OpenAPI translation (general practice, not AIP rules)

- **JSON is name-based.** Renaming a proto field while keeping its number is binary-wire compatible but breaks JSON/REST clients. Under AIP-180 it is a rename either way.
- Adding a response field breaks clients that deserialize strictly (`additionalProperties: false`, `@JsonIgnoreProperties(ignoreUnknown=false)`, strict codegen). Tell consumers to be tolerant readers. This is not a reason to freeze the schema.
- OpenAPI `enum` in responses: many generators throw on unknown values. Document extensibility, e.g. `x-extensible-enum`, or model it as a string with known values.
- Changing `nullable`, or adding a property to `required`, changes generated types. It is the analog of AIP-149/203.
- Changing the HTTP status or error `reason` for an existing condition is a semantic break. The error contract is covered by AIP-193: (reason, domain) stability, and message stability when there is no ErrorInfo.
- Also semantic breaks, under AIP-180's rule that APIs **must not** "change visible behavior or semantics in ways that are likely to break reasonable user code":
  - Changing the default `order_by` or list ordering that clients observably rely on.
  - Lowering a default `page_size` is usually *not* a violation. AIP-132 lets an API promise only "a sensible default", which **may** change over time. AIP-158 lets a server return fewer results than requested at any time, so clients must follow `next_page_token`. Flag it as a risk only when the API documented a fixed default value, and clients that read only the first page will then see fewer results. Those clients were already wrong under AIP-158, so frame it as a behavior change to announce, not an AIP-180 break.
  - Turning a sync method into an async (202 + operation) one.
  - Changing the default of a field-mask parameter (AIP-157).

## Exceptions and precedent (AIP-200)

- An API that violates AIP standards **must** carry an internal comment linking `aip.dev/not-precedent`. The comment should also explain what is violated and why. Example: `(-- aip.dev/not-precedent: ... --)`.
- Only beta or GA APIs count as precedent (**should** only be considered). "Service X does it" is not justification if X is alpha or has a not-precedent note.
- **Local consistency**: if an API violates a standard everywhere (e.g. `creation_time` instead of `create_time`), new elements in that API **should** follow the local pattern and be marked not-precedent. Don't demand a one-off fix that makes the API inconsistent, and don't demand a breaking fix of a stable violation.
- Legitimate reasons for exceptions: an external spec (OAuth), existing or partner systems, hard deadlines (review councils **may** grant exceptions), technical constraints.

## Recent changes

- **2025-10-21** (AIP-180): added string length bound increases (treat as incompatible), the rule against changing value format or construction, and the pagination example. Older lists that say "relaxing limits is always safe" are out of date.
- **2024-12-03 / 2026-10-08** (AIP-134): caveats on `*` full-replacement masks, and the note that `*` is an API convention that standard protobuf FieldMask utilities don't accept.
- **2024-08-07** (AIP-123, linked from AIP-180): multi-pattern ordering compatibility. **2024-06-05** (AIP-149): adding or removing `optional` is breaking.

## Review checklist

Breaks clients or loses data (flag as blocking on beta/GA):
- Field or method removed or renamed, type changed, field moved into or out of a oneof.
- New required request field, or an optional field made required.
- Static default value of a resource field, default serialization, or value format changed. (A lowered default `page_size` is not in this list; see the semantic-change notes: announce it, don't block on it.)
- Resource name pattern changed, or name validation tightened **or** loosened.
- String max length raised on an ID or name-like field.
- Pagination added to an unpaginated List with a default page size smaller than "all".
- PUT-only update, or clients told to use `update_mask=*`, on a resource that will gain fields.
- A server-populated field no longer returned.

Needs care, not automatically blocking:
- New enum values in response enums. Check whether the enum is documented as extensible.
- Limited-audience APIs. Confirm what compatibility the producer has actually promised.

## Common mistakes

- Citing **AIP-192** for compatibility. AIP-192 is Documentation. Compatibility is **AIP-180**.
- "Adding an enum value is safe; clients won't see it." That is true only for request-only enums.
- "Relaxing validation is always safe." It is not, for resource names or string length bounds.
- "A type change that is wire-compatible is fine." AIP-180 forbids it because of generated code.
- Treating resource names as changeable across major versions. They must stay the same.
