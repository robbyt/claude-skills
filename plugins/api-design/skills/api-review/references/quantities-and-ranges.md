# Quantities and Ranges

Sources: [AIP-141: Quantities](https://google.aip.dev/141), [AIP-145: Ranges](https://google.aip.dev/145). Cross-references: AIP-140 (field names; `per` is exempt from the no-prepositions rule), AIP-142 (time and duration, see `time-and-duration.md`), AIP-213 (`google.type.Interval`, `google.type.Money`).

## Quantities (AIP-141)

### Units in names
- A quantity with a clear unit **must** carry the unit as a suffix: `distance_miles`, `size_bytes`, `width_px`.
- Units **should** use generally accepted abbreviations, and abbreviations **should not** be pluralized: `distance_km`, not `distance_kilometers` and not `distance_kms`.
- A count of items **should** use the suffix `_count`, not the prefix `num_`: `node_count`, not `num_nodes`.

### Integer types
- Fields **must not** use unsigned integer types (`uint32`, `uint64`, and the unsigned `fixed32`/`fixed64`). Many languages and systems handle them poorly. Use signed types and document or validate non-negativity.
- JSON/OpenAPI (general practice, not an AIP rule): the rule is about wire types. An OpenAPI schema with `type: integer, format: int64, minimum: 0` is the equivalent. In proto3 JSON, `int64`/`uint64` serialize as strings. Clients that parse them as JS numbers lose precision above 2^53.

### Compound units (added 2025-07-09)
- Underscores between units **may** be used for clarity. Unabbreviated units **must** be separated. Abbreviated units **should not** be separated unless that would be ambiguous.
- Compound units **should** be plural: every component singular except the last, which is plural unless abbreviated.
  - `energy_kwh` (not `energy_kw_h`)
  - `energy_kw_fortnights` (not `energy_kwfortnight`, `energy_kw_fortnight`)
- Metric prefixes **must not** be split from their base unit (so `kilo_meters` is wrong).

### Inverse units (added 2025-07-09)
- Inverse units **should** come after all non-inverse units, joined with `per`. The inverse part **should** be singular.
  - `speed_miles_per_hour` (not `speed_mph`)
  - `speed_meters_per_second` (not `speed_meters_per_seconds`, `speed_meter_per_second`)
  - `event_count_per_hour` (not `events_per_hour`, `event_counts_per_hour`, `hourly_events`)
  - `price_per_kwh` (value is a `google.type.Money`)
- Exception: where a derived unit with a special name exists, it **should** be used, e.g. hertz for reciprocal time (`frequency_hz`-style rather than `..._per_second`).

### Specialized messages
- APIs **may** define a message for a quantity. This is useful when it groups several values (like `google.protobuf.Duration`) or when the unit itself varies (like `google.type.Money`, which carries `currency_code`).
- For fields of such a type, the field name **should** use the message name as its suffix when that reads naturally.
- General practice, not an AIP rule: in a plain JSON API, a `{ "value": ..., "unit": ... }` object is the same pattern. Use it only when the unit genuinely varies. Otherwise fix the unit in the field name.

## Ranges (AIP-145)

- A range **should** ordinarily be two fields of the same type, prefixed `start_` and `end_`: `start_page`, `end_page`.
- Ranges **should** be half-open, `[start, end)`: inclusive start, exclusive end. Reasons: there is no need for "limit values" like `23:59:59`, it matches most languages, and abutting ranges chain (`[0,x) [x,y)`).

### Timestamp ranges
- A timestamp range that fits the semantics of `google.type.Interval` (inclusive start, exclusive end) **should** use `Interval` rather than separate fields, so client code can be reused.
- APIs **may** use separate start/end timestamp fields instead, particularly when the message *is* the interval plus extra data, where nesting adds little.
- Don't flag `start_time`/`end_time` on such a message as a violation.

### Inclusive exceptions
- Where strong colloquial precedent means closed intervals (calendar dates like "April 21-23", days of the week like "Monday through Friday"), use inclusive end values with the prefixes `first_` and `last_` (**should**): `first_date`, `last_date`.
- Other ranges in the same service **should** stay exclusive.
- The service **must** clearly document each range as inclusive or exclusive. This is the one hard requirement in AIP-145.

REST query parameters (general practice, not an AIP rule): apply the same semantics to range filters (`?start_time=...&end_time=...` means `[start, end)`), and say so in the parameter docs. For date-only filters, prefer `first_date`/`last_date` or state inclusivity explicitly.

## Recent changes

- **2025-07-09** (AIP-141): added the compound-unit and inverse-unit rules, made explicit that abbreviations are not pluralized, and made `per` the way to express inverse units. Cite the current rules.
- AIP-145 has not changed since 2022-01-27, when the `google.type.Interval` guidance for timestamp ranges was added.

## Review checklist

- **Client break / data corruption**: unsigned ints in a proto API, which some languages mishandle. 64-bit counters parsed as JS numbers. A range whose inclusivity is undocumented (the **must**): off-by-one errors in billing windows, quotas, and pagination by time.
- **Ambiguity with real cost**: quantities with no unit (`size`, `timeout`, `distance`). Inclusive `end_*` on timestamps (clients must use `23:59:59.999...`). `end_date` that is inclusive but not named `last_date`.
- **Convention/polish**: `num_x` instead of `x_count`. Pluralized abbreviations. `mph`-style fused inverse abbreviations. Separate timestamp fields where `Interval` would fit (a should, with an explicit may-alternative).

## Common mistakes

- Treating `Interval` as mandatory. AIP-145 gives a should with an explicit may-alternative.
- Claiming AIP-145 requires half-open ranges. It is a **should**, with a documented inclusive exception. Only the documentation of inclusivity is a **must**.
- Saying unit suffixes are only a style preference. For quantities with a clear unit, the suffix is a **must**.
- Flagging `event_count_per_hour` as a preposition violation. AIP-140 exempts `per` in units.
- Recommending an integer `*_seconds` field for durations. AIP-142 prefers `google.protobuf.Duration` (see `time-and-duration.md`).
