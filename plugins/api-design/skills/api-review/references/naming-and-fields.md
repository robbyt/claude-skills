# Naming, Standard Fields, Codes, and Strings

Sources: [AIP-140: Field names](https://google.aip.dev/140), [AIP-148: Standard fields](https://google.aip.dev/148), [AIP-143: Standardized codes](https://google.aip.dev/143), [AIP-190: Naming conventions](https://google.aip.dev/190), [AIP-202: Fields (field_info format)](https://google.aip.dev/202), [AIP-210: Unicode](https://google.aip.dev/210)

Related files: enums in `enumerations.md` (AIP-126); time fields in `time-and-duration.md` (AIP-142); `effective_*` fields and normalization in `server-modified-values.md` (AIP-129). Quantities and unit suffixes are AIP-141.

## General naming (AIP-190)

- All names (interfaces, resources, collections, methods, messages) **should** be straightforward, intuitive, consistent, and in correct American English (`license`, `color`).
- Definitions **must** use UpperCamelCase unless another AIP says otherwise.
- Method names **should** be `VerbNoun` in UpperCamelCase. Standard method names come from AIP-131..135; everything else is a custom method (AIP-136).
- Interface (proto `service`) names **should** be nouns and **should not** collide with well-known language/runtime concepts (e.g. `File`). Add an `Api`/`Service` suffix only if the name collides within the API.
- Message names **should** be short and **should not** contain prepositions ("With", "For"). Use optional fields instead.
- Avoid overly general names (`instance`, `info`, `service` are cited as past problems). Names that are language keywords **may** be used, but they draw review scrutiny.

## Field names (AIP-140)

| Rule | Strength | Good / bad |
|---|---|---|
| `lower_snake_case` in proto | **must** | `book_id` |
| No word starts with a digit; no leading, trailing, or double underscores | **must not** | `_id`, `a__b`, `sha_256_hash` is bad |
| Correct American English | should | `color`, not `colour` |
| Repeated fields are plural | **must** | `repeated Book books` |
| Non-repeated fields are singular | should | `book` |
| Names are nouns (desired/current state), not verbs | **must not** be verbs | `disabled`, not `disable`; `collected_items`, not `collect_items` |
| No prepositions (`per` in units is exempt, see AIP-141) | should not | `error_reason`, not `reason_for_error`; `author`, not `written_by` |
| Adjective before noun | should | `collected_items`, not `items_collected` |
| Well-known abbreviations | should | `config`, `id`, `info`, `spec`, `stats` |
| Unit abbreviations | should | `distance_km`, `width_px` |
| Booleans omit `is_` | should | `disabled`; exception: `is_new` when `new` is a keyword |
| Avoid language keywords | should | not `new`, `class`, `import` |
| Field not named the same as its enclosing message | should not | `Book.book` is bad |
| Same name for same concept, different names for different concepts | should | across APIs used together too |
| Arbitrary URIs use `uri` (prefixes allowed: `source_uri`) | should | |
| Fields that can only be URLs use `url` | should | `image_url` |
| Human-readable name is `display_name`, no uniqueness requirement | should | not `label`, `friendly_name` |
| Formal/official name **may** be `title`, no uniqueness requirement | may / should not be unique | |

- Binary data **should** be `bytes` (base64 in JSON automatically). Services **should not** make users base64-encode into a `string`. Exception: data meant to be stored base64-encoded **may** be a `string` to avoid double encoding.
- The JSON wire name comes from the proto name (`book_id` → `bookId` under the standard proto3 JSON mapping). The digit rule exists because `sha_256` ↔ `sha256` round-trips ambiguously. (JSON mapping: general practice, not an AIP rule.)

## Standard fields (AIP-148)

Standard fields **should** be used for their concept and **should not** be used for anything else.

| Field | Rule |
|---|---|
| `string name` | Every resource **must** have it (resource name, AIP-122); **should** be the first field. `IDENTIFIER` behavior (AIP-203). The `_name` suffix **should not** be used for other kinds of names. |
| `string parent` | **should** be used in most List (AIP-132) and Create (AIP-133) requests. |
| `string display_name` | **must** be mutable and user-settable; **should not** be unique; **should** be ≤ 63 characters. Declarative-friendly resources **should** have it. |
| `string title` | **should** be the official/formal name. |
| `given_name` / `family_name` | **must** be used for these concepts. `first_name` / `last_name` **must not** be used. |
| `Timestamp create_time` | Output only. Creation start or completion time (either **may** be used). |
| `Timestamp update_time` | Output only. **Must** be refreshed by any user change; internal service changes **may** refresh it. |
| `Timestamp delete_time` | Output only. Soft-delete time (request or completion). **Must** be empty if not soft-deleted. Soft-delete resources (AIP-164) **should** have it. |
| `Timestamp expire_time` | **should** mean when the resource/attribute stops being valid. **May** be inexact, but the resource **must not** expire before it. |
| `Timestamp purge_time` | **should** mean when a soft-deleted resource is purged. **May** be inexact, but **must not** purge earlier. Soft-delete resources **should** have it. |
| `string uid` | Output only, system-assigned. **Must** be UUID4 with the `UUID4` format annotation (AIP-202). Declarative-friendly resources **should** have it. |
| `map<string,string> annotations` | **May** be added for small client-tool state. **Must** follow Kubernetes annotation limits; **should** require dot-namespaced keys. These are not labels: labels feed server policy, annotations don't. |
| IP address | **Must** be `string`, named `ip_address` or `*_ip_address`, with format `IPV4`, `IPV6`, or `IPV4_OR_IPV6`. |

AIP-148 defines only the fields above. Other common names are defined elsewhere: `etag` (AIP-154), `request_id` (AIP-155), `filter` (AIP-160), `order_by` (AIP-132), `validate_only` (AIP-163), revision fields (AIP-162), soft delete/undelete (AIP-164). Cite those AIPs, not AIP-148, for their semantics.

## Field format annotation (AIP-202)

`(google.api.field_info).format` is needed only where an AIP calls for it (e.g. `uid`, IP addresses, normalized fields per AIP-129).

- `UUID4`, `IPV4`, `IPV6`, and `IPV4_OR_IPV6` **must** only be used on `string` fields.
- Services **may** normalize these values (see `server-modified-values.md`). So consumers **must not** compare them as plain text. They **must** use an RFC-compliant comparison (RFC 4122, 791, 4291).
- Adding a format to an existing field is **not** backward compatible, unless the field has always conformed. Changing a format is never compatible.
- New format values **must** be backed by an IETF RFC or an approved AIP.
- OpenAPI equivalent: `format: uuid`, `ipv4`, `ipv6` (general practice, not an AIP rule). JSON Schema `uuid` does not pin the version, so document UUID4 explicitly.

## Standardized codes (AIP-143)

Where a standard code is in common use, fields **should** use it for input and output. They **must** use the standard's data type (usually `string`), **should not** use an enum even for a small subset, and **must** name the standard (link preferred). Names **should** end in `_code` or `_type` unless a clearer suffix exists. Input **should** be validated case-insensitively unless that is ambiguous. Output **should** use the canonical case (`en-GB`).

| Concept | Standard | Field name |
|---|---|---|
| Media type | IANA media types (**must**) | **should** be `mime_type` |
| Country/region | Unicode CLDR region codes (**must**) | **must** be `region_code` (not `country_code`) |
| Currency | ISO 4217 (**must**) | **must** be `currency_code`. Use `google.type.Money` for amounts. |
| Language | IETF BCP-47 (**must**) | **must** be `language_code` |
| Time zone | IANA TZ (**should**) | **must** be `time_zone` |
| UTC offset | ISO 8601 offset (**must**) | **must** be `utc_offset` |

## Unicode and string limits (AIP-210)

- In docs, "character" **must** mean a Unicode code point. String length limits **must** be measured and enforced in code points. The implied byte ceiling is 4 × the limit in UTF-8.
- Billing/quota **may** count code points or UTF-8 bytes. If the API doesn't say, the unit is assumed to be characters.
- Unique identifiers **should** be ASCII `[a-zA-Z][a-zA-Z0-9_-]*`, **should not** start with a digit, and **should** be at most 64 characters. If an API allows full Unicode in identifiers, it **must** reject input that is not in NFC. (Resource ID segments have their own rules in AIP-122.)
- Values **should** be stored in NFC. Identifiers **must** be stored in NFC and **must** be NFC-normalized before uniqueness checks.
- Length checks in JavaScript, Java, or C# (`.length`) count UTF-16 code units, so an emoji counts as 2. Use a code-point count to match the AIP. JSON Schema `maxLength` counts code points. (General practice, not an AIP rule.)

## Recent changes

- **2025-10-23** (AIP-140): Unit abbreviations (`_km`, `_px`) explicitly preferred, with a pointer to AIP-141.
- **2025-09-15** (AIP-140): `url` is allowed for fields that can only hold URLs. Older AIP-140 said always use `uri`. Existing `uri` fields holding URLs may stay.
- **2025-06-18**: AIP-190 (general naming conventions) added.
- **2024-12-20** (AIP-140): Abbreviations (`config`, `id`, `info`, `spec`, `stats`) became AIP guidance.
- **2024-11-12 / 2024-12-03** (AIP-143): Region codes now follow the Unicode CLDR list (was the IANA list), with a stronger rationale for `region_code`.
- **2024-08-26** (AIP-140): Exception allowing `string` for data stored base64-encoded.

## Review checklist

Impact after GA: renaming a field or enum value breaks existing clients (AIP-180), and in JSON the name is the wire contract. Before GA, most naming items are cheap polish. Flag them, but don't rank them above correctness issues.

- **Breaks or corrupts data:** identifiers not NFC-normalized before uniqueness checks (duplicate resources). Length limits enforced in bytes or UTF-16 units while documented as characters (valid input rejected, clients disagree). Binary data passed as hand-base64 `string` with no documented encoding.
- **Interop:** custom enums or free-form strings for country, currency, language, or media type (AIP-143). `country_code` instead of `region_code`. UUID or IP fields without a format annotation, or compared as plain text.
- **Must-level naming:** non-snake-case proto names, digit-leading words, verb field names, singular repeated fields, `first_name`/`last_name`, a resource without `name`.
- **Should-level polish:** `is_` prefixes, prepositions, `items_collected` word order, `colour`, `configuration`, `display_name` uniqueness constraints, `*_name` used for non-name data.
- **Standard fields:** `update_time` not bumped on user changes. `delete_time` set on live resources. `uid` client-settable or not UUID4. Resources expiring or purging before the advertised `expire_time`/`purge_time`.

## Common mistakes

- Citing AIP-148 for `etag`, `request_id`, `filter`, or `validate_only`. AIP-148 only points to AIP-154/155/160/163.
- Saying `url` is always wrong. That changed in 2025.
- Saying `update_time` tracks only user edits. User changes **must** refresh it; service-internal changes **may**.
- Treating the `is_` rule, the preposition rule, or `display_name` length as a must. They are should rules. The verb ban and plural-repeated rule are musts.
- Recommending `country_code` with ISO 3166. AIP-143 requires `region_code` with CLDR.
- Calling IANA time zones a must. The code is a **should**; only the `time_zone` field name is a **must**.
- Treating `display_name` or `title` as unique keys.
