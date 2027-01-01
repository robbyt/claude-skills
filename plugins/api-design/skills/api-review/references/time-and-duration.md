# Time and Duration

Sources: [AIP-142: Time and duration](https://google.aip.dev/142)

Related: `create_time`/`update_time`/`delete_time`/`expire_time`/`purge_time` semantics are AIP-148 (see `naming-and-fields.md`). `time_zone` and `utc_offset` field naming is AIP-143. Common component types are AIP-213.

## Type and naming rules (AIP-142)

Time fields **should** use the common components below, not custom integers or strings.

| Concept | Type (**should**) | Name (**should**) | Example |
|---|---|---|---|
| Absolute instant, independent of zone/calendar | `google.protobuf.Timestamp` | ends in `_time`; repeated: `_times` | `create_time`, `publish_time` |
| Span between two instants | `google.protobuf.Duration` | no suffix mandated | `flight_duration` |
| Offset within a stream | `google.protobuf.Duration` | ends in `_offset`, and a comment naming the reference point **must** be present | `start_offset` |
| Calendar date (no zone) | `google.type.Date` | ends in `_date` | `due_date` |
| Wall-clock time (no zone) | `google.type.TimeOfDay` | ends in `_time` | `open_time` |
| Civil date + time, optional zone | `google.type.DateTime` | ends in `_time` | `appointment_time` |

- Activity timestamps **should** use `{imperative}_time` (`publish_time`). They **should not** use past tense: `published_time`, `created_time`, and `last_updated_time` are wrong.
- `Timestamp` and `Duration` have the same wire structure (`seconds`, `nanos`), but the type carries the meaning. Tools map them differently (e.g. Python `datetime` vs `timedelta`). Don't substitute one for the other.
- `Date` and `TimeOfDay` are timezone-naive. Fields that need timezone awareness **should** use `DateTime`.

```proto
message AudioSegment {
  // Offset from the start of the audio stream to the start of this segment.
  google.protobuf.Duration start_offset = 1;   // comment is a must
  google.protobuf.Duration segment_duration = 2;
}
```

## Legacy and external formats (AIP-142)

When an API must follow a separate spec (Unix integers, ISO 8601 strings), fields **may** use other types. "If possible", name them as follows:

- **Integers:** meaning (`time`, `duration`, `delay`, `latency`) **and** a final unit suffix from `seconds`, `millis`, `micros`, or `nanos`. Example: `send_time_millis`.
- **Strings:** the meaning only, **no** unit suffix (e.g. `send_time` holding an ISO 8601 string).
- In all cases, clearly document the expected format and why it was used.

## JSON / HTTP translation (general practice, not AIP rules)

- In the proto3 JSON mapping, `Timestamp` is an RFC 3339 string. Output is normalized to `Z` with 0, 3, 6, or 9 fractional digits (`"2024-01-15T09:30:00Z"`); input accepts offsets.
- `Duration` is a decimal-seconds string with an `s` suffix (`"3600s"`, `"1.5s"`), not ISO 8601 `PT1H`. A plain JSON API that uses ISO 8601 durations differs from an AIP-style JSON API. Either is fine if documented, but don't mix them within one API.
- `Date`, `TimeOfDay`, and `DateTime` have no special JSON mapping. They serialize as objects (`{"year":2024,"month":1,"day":15}`). `DateTime` optionally carries either a `timeZone` (IANA id) or a `utcOffset`; with neither, it is local civil time.
- In OpenAPI, instants are `type: string, format: date-time` (RFC 3339) and dates are `format: date`. OAS 3.0 has no duration format. OAS 3.1 (JSON Schema 2020-12) has `format: duration`, which means ISO 8601 (`PT1H`), so it does not describe proto-JSON `"3600s"`.
- HTTP headers use their own formats: IMF-fixdate (RFC 9110), e.g. `Last-Modified`, or delta-seconds, e.g. `Retry-After: 120`. Don't copy header formats into body fields.

## Review checklist

- **Data errors (high):** a birthday, due date, or business day stored as `Timestamp` or an epoch integer, which shifts to the wrong day across time zones. A recurring wall-clock time ("opens 09:00") stored as a `Timestamp`. An instant stored as a zone-less civil datetime. An integer time field whose unit is not in its name (seconds vs. milliseconds confusion is a 1000× error).
- **Ambiguity (medium):** an `_offset` field with no comment naming the reference point (a **must**). A string time field with no documented format. A `Duration` used for an instant, or the reverse.
- **Naming (polish, but breaking to fix after GA):** `created_at`, `updated_at`, `expires_at` instead of `create_time`, `update_time`, `expire_time`. Past tense (`published_time`). Dates not ending in `_date`. Repeated timestamps not ending in `_times`. String fields with unit suffixes.
- **Consistency:** one API mixing RFC 3339 strings, epoch integers, and ISO 8601 durations with no external-spec reason.

## Common mistakes

- Saying AIP-142 requires ISO 8601 or RFC 3339 strings. It says to use `Timestamp`. String formats appear only under the compatibility exception (the RFC 3339 string is how the JSON mapping renders `Timestamp`).
- Saying string time fields need a unit suffix. Only integer fields do. Strings carry the meaning only.
- Saying `_time` is only for `Timestamp`. Civil times and `DateTime` fields also end in `_time`; only dates use `_date`.
- Calling the `_offset` reference comment a should. The type and suffix are **should**; the comment is **must**.
- Presenting `{imperative}_time` or the `_time` suffix as a must. Both are **should**.
- Citing AIP-142 for `time_zone`/`utc_offset`. Those are AIP-143, where the field names are **must** and the IANA TZ code is **should**.
