# Common Types, API Isolation, and Generic Fields

Sources: [AIP-213: Common components](https://google.aip.dev/213), [AIP-215: API-specific protos](https://google.aip.dev/215), [AIP-146: Generic fields](https://google.aip.dev/146).

AIP-213 is mostly Google process (which packages exist, who approves additions). For a non-Google API, the transferable points are: reuse a small, frozen set of shared types, keep each API's own types inside its versioned package, and reference other APIs by resource name.

## Global common components (AIP-213)

Public protos **may** import:
- `google.api.*`, but *not* its subpackages;
- `google.longrunning.Operation`;
- `google.protobuf.*` (`Timestamp`, `Duration`, `Struct`, `FieldMask`, wrappers, ...);
- `google.rpc.*`;
- `google.type.*`.

Google APIs **may** also import `google.iam.v1.*`. APIs **should** rely only on fields released in the open-source googleapis repo. Internal-only imports (e.g. visibility labels) are fine if the *public* surface doesn't reference them.

`google.type` types the AIP calls out: `Color`, `Date` (no time or zone), `DayOfWeek`, `LatLng`, `Money`, `PostalAddress`, `TimeOfDay` (no date or zone). The code is the definitive list. It also has, for example, `Interval` (used by AIP-145), `DateTime`, and `Decimal`.

JSON shapes under the proto3 JSON mapping (general practice, not an AIP rule). These help when reviewing a transcoded or hand-written JSON API:

| Type | JSON | Plain-REST analogue |
|---|---|---|
| `Timestamp` | `"2027-01-01T00:00:00Z"` | RFC 3339 string |
| `Duration` | `"3.5s"` | string with `s` suffix (not ISO 8601 `PT3.5S`) |
| `Date` | `{"year":2027,"month":1,"day":1}` | ISO 8601 `"2027-01-01"` |
| `Money` | `{"currencyCode":"USD","units":"12","nanos":500000000}` | ISO 4217 code plus a decimal string or integer minor units. Never a float |
| `LatLng` | `{"latitude":..,"longitude":..}` | same |

## Organization-wide common packages (AIP-213, Google process)

- Package names **must** end in `.type` (e.g. `google.geo.type`). Creating one **must** involve the API design team, the package **must** be published in googleapis, and it **must** be listed in AIP-213.
- Generic components **must not** go in org-specific packages. Use global ones.
- Components **must not** be *moved* between org-specific and global packages. They **may** be *copied* from org to global.
- Registered packages: `google.apps.script.type`, `google.geo.type`, `google.actions.type`, `google.shopping.type`. AIP-213 lists non-conformant packages (e.g. `google.cloud.common`, `google.logging.type`) that set no precedent.

### Evolution rules for any common component (AIP-213)

Common components are effectively unversioned. A change reaches every API at once, including implementations that don't handle it. So:
- Fields **should not** be added to existing messages. Values **should not** be added to existing enums.
- Fields **must not** be removed. Enum values **must not** be removed.
- Documentation **may** be clarified, but **should not** change meaning, including which messages are valid.
- New messages and enums **may** be added. Teams **should** allow time for propagation to client libraries before using them, and **should** consult widely first.

## API isolation (AIP-215)

- All API-specific protos **must** live in a package with a major version (`google.library.v1`).
- References to resources in *other* APIs **must** be resource names (AIP-122), not embedded resource messages.
- If two versions of an API use the same API-specific proto, it **must** be duplicated in each version. APIs **must not** create their own "API-specific common component" packages.
- Org-specific common components **may** be placed in a shared package, but **must not** be used by APIs outside that organization. Global common components **may** be used by anyone.
- REST translation (general practice, not an AIP rule): don't `$ref` another service's OpenAPI schema for its resources. Store its resource name or URL. Don't share one `components/schemas` file across `v1` and `v2` of your own API. Copy, and let the copies diverge.

## Generic fields (AIP-146)

Services **may** add generic fields where necessary. They **should** pick the *least generic* option that works. In order of preference:

1. **`oneof`** (**may**; **should** generally be preferred). It is a typed union, or same-typed options with different meaning. It keeps type safety, and which field is set tells you which option was chosen. It is a poor fit for many or unbounded options, or for deep "cascading oneofs".
   - Adding a field to an existing `oneof` is non-breaking. **Moving an existing field into or out of a `oneof` is breaking** (it changes Go stubs).
   - JSON (general practice, not an AIP rule): members are sibling keys, and setting two is an error. In OpenAPI, model this as mutually exclusive properties (or `oneOf` of required-property subschemas), not as polymorphic `oneOf` of unrelated objects.
2. **`map`** (**may**). Many values *of one type* with unknown or user-chosen keys (e.g. per-environment config). Rarely right for polymorphism, because all values share a type. OpenAPI: `additionalProperties: {schema}`.
3. **`google.protobuf.Struct`** (**may**). Arbitrary nested JSON, for schema-unknown or user-supplied structured data. If the service must reason about the schema, it **should** use JSON Schema, which can itself be stored in a `Struct`. OpenAPI: `type: object, additionalProperties: true`.
4. **`google.protobuf.Any`** (**should not** be used unless the other options are infeasible). It is opaque to consumers without the proto, and needs type registration and manual unpacking. JSON form: an object with `"@type": "type.googleapis.com/pkg.Msg"` plus fields. (General practice: `google.rpc.Status.details` is the established exception.)

## Recent changes

- **2026-07-06**: `google.shopping.type` registered as an org-wide common package (AIP-213).
- **2023-06-27**: AIP-213/215 restructured to formalize org-wide common packages. Older text without the `.type` suffix rule is obsolete. (Earlier, on **2023-05-11**, AIP-215 replaced "PA" (product area) with "organization", so text about "PA" packages is also obsolete.)
- AIP-146 has no changelog. There are no recent normative changes.

## Review checklist

- **Client break**: moving existing fields into or out of a `oneof`. Removing fields or values from a shared type. A shared cross-version package, so a v2 change silently alters v1. Embedding another API's resource message, which couples your release cadence and deprecation to theirs.
- **Evolvability / client pain**: `Any` or `Struct` where a `oneof` or typed message would do (clients lose codegen and validation). Adding fields to a shared type "because it's backward compatible". Money as `double`, or dates as ad-hoc strings, when a common type exists.
- **Convention/polish**: a home-grown `Color`/`LatLng`/`PostalAddress` instead of `google.type`. A `map` used for a fixed, known key set (use a message).

## Common mistakes

- "Adding a field to a common type is safe because additive changes are compatible." AIP-213 says **should not**, because common types are unversioned.
- Calling `Struct` discouraged or banned. It is a **may**. `Any` is the one that is **should not**.
- Treating all of `google.api.**` as importable. Subpackages of `google.api` are excluded.
- Presenting AIP-213's package-governance rules (`.type` suffix, design-team consultation) as requirements for non-Google APIs. They are Google process. The evolution rules and AIP-215 isolation are the portable parts.
