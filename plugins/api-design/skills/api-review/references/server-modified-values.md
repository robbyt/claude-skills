# Server-Modified Values and Defaults

Sources: [AIP-129: Server-Modified Values and Defaults](https://google.aip.dev/129)

Related: `field-behavior.md` (AIP-203 `OUTPUT_ONLY`, `UNORDERED_LIST`), `naming-and-fields.md` (AIP-202 `field_info` formats), `declarative-interfaces.md` (AIP-128/009 declarative clients), `compatibility.md` (AIP-180 default-value rules).

Why it matters: declarative clients (Terraform, Pulumi, Config Connector) compare what they sent with what they read back. If the server rewrites a client value, the client sees a diff every time and keeps "correcting" it. AIP-129 says this can become an infinite loop.

## Single owner (AIP-129)

- Every field **must** have one owner: client or server.
- Server-owned fields **must** be marked `OUTPUT_ONLY`. Every other field **must** be treated as client-owned.
- The server **must** respect the value of a client-owned field, *or its absence*, and **must not** modify it. A server default for an unset field therefore does not go into that field. It goes into an `effective_*` field (below).

## Effective values (AIP-129)

When the service generates (UUID), allocates (dynamic IP), or assigns (latest package version) a value because the client didn't specify one, the attribute **must** be two fields:

- a mutable, optionally user-set field that the service **must not** modify, and
- an `OUTPUT_ONLY` field with the value the service chose, named by adding `effective_` to the mutable field's name (**must**).

```proto
message VirtualMachine {
  string ip_address = 4 [(google.api.field_behavior) = OPTIONAL];
  string effective_ip_address = 5 [(google.api.field_behavior) = OUTPUT_ONLY];
}
```

```
POST /v1/projects/p1/virtualMachines      {}        # client opts into dynamic IP
→ 200 { "name": "projects/p1/virtualMachines/vm-1",
        "effectiveIpAddress": "10.0.0.5" }          # ipAddress stays unset
```

If the client sets `ipAddress: "10.0.0.1"`, the response **must** echo `"10.0.0.1"` in `ipAddress`. The effective field reports what is actually in use.

## User-specified values and normalization (AIP-129)

- For user-specified fields, the response value **must** be the same as the value in the create or update request. Strings come back unchanged.
- The only exception: a string field with a data type annotation **may** be returned in normalized form.
- A normalized field **must** be annotated with `google.api.field_info` (format, AIP-202). A comment alone does not satisfy this.
- The allowed normalizations are uuid, ipv4, ipv6, and email.

| Format | Permitted normalization | Source |
|---|---|---|
| `UUID4` | lowercase | AIP-202 |
| `IPV4` | strip leading zeros in each octet (`001.022.233.040` → `1.22.233.40`) | AIP-202 |
| `IPV6` | lowercase and compress zeros per RFC 5952 (`2001:0DB8:0::0` → `2001:db8::`) | AIP-202 |
| email | downcasing or canonicalization (e.g. `ADA@example.com` → `ada@example.com`) | AIP-129 rationale |

- Consumers **must not** compare UUID or IP values as plain text. They **must** use an RFC-compliant comparison (AIP-202). The annotation tells clients *how to compare*, not the normalization algorithm.
- Gap: AIP-129 lists email, but AIP-202's `FieldInfo.Format` defines only `UUID4`, `IPV4`, `IPV6`, and `IPV4_OR_IPV6`. There is currently no email format value to annotate with. Flag email normalization as under-specified rather than citing a specific annotation.

## Defaults and AIP-180 (related, not AIP-129)

- A static default on a resource field **must not** change within a major version (AIP-180).
- How a defaulted field is serialized (omitted vs. present) **must not** change within a version (AIP-180).
- The format or construction algorithm of an existing field's value **must not** change, even for `OUTPUT_ONLY` fields (AIP-180).
- AIP-180's own example shows a server filling an unset enum with `FICTION`. That sits uneasily with AIP-129's "respect the lack of a value". For new designs, treat AIP-129 as the more specific rule and put server-chosen values in `effective_*` (reviewer judgment, not stated in either AIP).

## REST / declarative translation (general practice, not AIP rules)

- This matches the Kubernetes `spec`/`status` split: `spec` is client-owned, `status` is server-owned.
- Common violations to look for: trimming whitespace, case-folding names or tags, rounding decimals or truncating timestamp precision, reordering lists (unless the field is documented `UNORDERED_LIST`, AIP-203), expanding shorthand (`"1h"` → `"3600s"` in a string field), or filling defaults into the request field. None of these are on AIP-129's allowed list.
- Terraform providers work around violations with diff-suppress functions or "computed" attributes. A design that needs those is showing the problem AIP-129 prevents.

## Review checklist

- **Breaks declarative clients (high):** the server writes defaults, allocations, or computed values into a client-owned field. The response differs from the request for an unannotated string. A field is both user-settable and server-updated.
- **Breaks after GA (high):** a static default changes, a normalization or format changes, or a defaulted field starts or stops appearing in responses (AIP-180).
- **Contract gaps (medium):** normalization without a `field_info` format (or, for REST, no documented comparison rule). An effective value not named `effective_<field>`. An effective field not marked `OUTPUT_ONLY`.
- **Client bugs (medium):** clients or tests comparing UUIDs or IPs as plain text.

## Common mistakes

- Saying "documenting the normalization in the field comment" satisfies AIP-129. It requires the `google.api.field_info` annotation.
- Describing IPv6 normalization as "expand shorthand". It is the reverse: zeros are compressed per RFC 5952.
- Saying UUID normalization "adds hyphens", or that email normalization lowercases only the domain. Neither is in the AIPs.
- Showing `effective_*` as a value that overrides what the client explicitly set. The effective field reports what the service picked when the client didn't specify a value. An explicit client value **must** be respected.
- Treating `effective_` as a should. The two-field split and the `effective_` prefix are both **must**.
