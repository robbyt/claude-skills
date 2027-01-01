# Versioning and Stability

Sources: [AIP-181: Stability levels](https://google.aip.dev/181), [AIP-185: API Versioning](https://google.aip.dev/185), [AIP-184: API version identifiers](https://google.aip.dev/184), [AIP-205: Beta-blocking changes](https://google.aip.dev/205), [AIP-191: File and directory structure](https://google.aip.dev/191), [AIP-9: Glossary](https://google.aip.dev/9)

What counts as a breaking change (AIP-180) is in `compatibility.md`. This file covers how versions are named, exposed and retired, and what each stability level promises.

## Major versions (AIP-185, AIP-191)

- Every interface **must** have a major version. It goes at the **end of the proto package** (`google.example.library.v1`) and is the **first segment of the REST URI path** (`/v1/...`).
- APIs **must not** expose minor or patch versions: `v1`, never `v1.1` or `v1.4.2`. Compatible changes land in place.
- A new major version **must not** depend on the previous one. An API surface **must not** depend on other APIs except as AIP-213/215 allow.
- Different major versions **must** be usable side by side in one client app for a reasonable transition. An old version **must** go through a reasonable, well-communicated deprecation before shutdown.
- Proto layout (AIP-191): `proto3` **must** be used. One package per API, ending in the version (**must**). The directory **must** match the package. The version **must not** be a filename (`v1.proto` and `v1beta1.proto` are prohibited). Adding a language package option with a non-default value (`go_package`, `csharp_namespace`, ...) is a **breaking change** in that language.

## Stability levels (AIP-181)

| Level | Key rules |
|---|---|
| **Alpha** | Users **must** tolerate change. The set of users **should** be curated and small enough to contact individually. Breaking changes **must** be allowed and expected. |
| **Beta** | **must** be complete and ready to be declared stable. **should** be public, not behind an allowlist. **should** be as stable as possible, but **may** take breaking changes. Breaking changes **must** come only after a reasonable deprecation period, and that period **must** be defined when the component is marked beta. **should** be time-boxed for promotion to stable, with the timeframe stated when marked beta. The rule of thumb is **90 days**. |
| **Stable** | **must** be fully supported for the life of the major version, with **no** breaking changes. When breaks are needed, the producer **should** create a new major version and start a deprecation clock. A turn-down process with a deprecation period **must** be defined when the component is marked stable. |

- **Isolated changes**: rarely, a small breaking change affecting few users **may** be done by deprecating the component. The component **must** then stay supported for the normal stable turndown period. AIP-181 calls this "an extreme course of action", which at Google needs API Governance approval.
- **Emergency changes**: for security or regulatory reasons, any component **may** break at any level, with no deprecation promised.
- These levels "roughly correspond" to GCP launch stages but are not identical.

## Version-naming strategies for alpha/beta (AIP-185)

Pre-stable releases **must** append the stability level after the major version in both the package and the URI, using one of four strategies.

**Channel-based (recommended).** One long-lived channel per level, updated in place:
- `v1alpha` and `v1beta` **must** carry the suffix. Stable **must not** (`v1`).
- Beta **must** be a superset of stable, and alpha a superset of beta.
- Deprecated elements **must not** graduate from alpha to beta or from beta to stable. Nothing arrives "pre-deprecated".
- Beta functionality **may** be removed after deprecation for a sufficient period, **180 days recommended**. Alpha-only functionality **may** be removed without notice. If it is deprecated first, it **should** use the same annotation, with any timeframe.

**Release-based (legacy).** "Not commonly used for new services", and channel-based is preferred:
- Numbered releases `v1beta1`, `v1alpha5`, whose chronological order **should** be documented.
- In-place updates **may** be compatible only. A breaking beta change **should** ship as the next number (`v1beta2`).
- Releases **should** be shut down once their features reach stable. Alpha **may** be shut down anytime. Beta **should** get a reasonable transition, 180 days recommended.
- Stable is still a single in-place `v1` channel.

**Visibility-based.** Elements are tagged with `google.api.*_visibility` labels such as `INTERNAL` or `PREVIEW`. Labels are allowlists granted to consumers. A request may pick one label with `X-Goog-Visibilities`. The label is removed at GA. This needs Google infrastructure support.

**Interface-based (IBV, added 2026-08-17).** Versions are dates. Elements are annotated with the version ranges in which they exist:
- The request **must** carry the version in the `X-Goog-Api-Version` header **or** the `$apiVersion` query parameter. AIP-184 says not both.
- Identifier format (AIP-184): `[VARIANT-]YYYY-MM-DD[-DECORATOR]`, e.g. `2025-01-01`, `v2-2025-01-05`, `2025-02-01-preview`, `2025-02-02-experimental`.
  - The date **must** increase monotonically and **must not** repeat within a variant.
  - GA **must not** use a decorator, except private GA (`YYYY-MM-DD-acme`).
  - `-preview` **must** be used only for pre-GA validation. `-experimental` **must** be used for highly volatile versions.
  - Identifiers **must** be immutable once released and **must** be stored normalized. Letters, digits, `-` and `_` only (**must**). ASCII and at most 64 characters (**should**).
  - Clients **must not** parse identifiers. Treat them as opaque strings with equality only.
- Previews replace alpha/beta channels under IBV and **must not** be used for stable releases.
- Stability levels under IBV (AIP-181):
  - **Experimental**: no call-time or upgrade guarantees, will expire, exempt from compatibility policy.
  - **Preview**: strict time box stated up front, strives for call-time compatibility, **no** upgrade compatibility, not for production.
  - **GA**: long-term support, call-time compatibility guarantee, subject to deprecation policy. Features being deprecated may change incompatibly between consecutive GA versions after the producer's communication process.
- Call-time compatibility means the producer changes a live version under unchanged clients, and the producer owns that. Upgrade compatibility means the consumer moves to a newer version, and the consumer owns that.
- **Upstream inconsistency**: AIP-185 says a request with no version **may** default to a producer-chosen version or consumer override, and **must** be rejected only if there is no default. AIP-184 says a missing identifier **must** fail with 400. Both landed 2026-08-17. Don't present either as settled. Ask which the API documents.

Glossary (AIP-9): the **API variant** is the top-level namespace (`v1beta`, `v2`). The **API version identifier** is the date string. "API version" alone is ambiguous, so AIP-9 says to prefer the specific term.

## Tracking exceptions (AIP-205, AIP-200)

- Known standards problems in alpha that must be fixed before beta **must** be marked `(-- aip.dev/beta-blocker: <what to change> --)`. The comment **must** say what change to make.
- Exceptions that carry into beta/GA use `aip.dev/not-precedent` (AIP-200, see `compatibility.md`).

## REST/HTTP notes (general practice, not AIP rules)

- AIP-185 requires the major version in the URI path for REST. Header- or media-type-only major versioning (`Accept: application/vnd.x.v2+json`) does not follow AIP-185. Date-based header versioning (e.g. a `*-Version: 2025-01-01` header) is the IBV analog for non-Google APIs. Upstream does not spell out how IBV combines with path versions. AIP-185 states the major-version-in-path rule for all interfaces, but AIP-184's examples (`/projects/{project}/...?$apiVersion=2025-01-01`) show no path version and allow a variant prefix in the identifier.
- For deprecation and turndown signals on HTTP, see the `Deprecation` (RFC 9745) and `Sunset` (RFC 8594) headers.

## Recent changes

- **2026-08-17**: IBV added to AIP-185 and AIP-181. AIP-184 (version identifiers) and IBV terms in AIP-9 are new. Date-based versions, the `X-Goog-Api-Version`/`$apiVersion` parameters, and Experimental/Preview/GA levels are now AIP-sanctioned.
- **2024-10-22**: AIP-185 created. It made channel-based (`v1alpha`/`v1beta`) the recommended strategy, release-based (`v1beta1`) legacy, and 180 days the recommended beta-removal window.

## Review checklist

High impact:
- Breaking changes to a stable (`v1`) surface without a new major version. See `compatibility.md` for what breaks.
- Minor or patch versions exposed (`/v1.2/`), or the version missing from the path or package.
- A new major version that imports or depends on the old one, or an old version shut down with no announced deprecation period.
- Beta with no defined deprecation period, or beta functionality removed without deprecation.
- Channel-based: beta lacks functionality that stable has, or alpha lacks functionality that beta has (superset rule, **must**). Deprecated elements promoted to beta or stable.
- IBV: a version identifier mutated after release, previews used as GA, or clients told to parse version strings.

Convention/polish:
- New APIs using release-based `v1beta1` names instead of channels. This is legacy, not wrong.
- Beta behind an allowlist (**should not**), or no stated promotion timeframe.
- A `v1.proto` filename, or a missing `java_*` option (AIP-191).
- Known alpha issues without `aip.dev/beta-blocker` comments.

## Common mistakes

- Using `v1alpha1`/`v1beta1` as the standard example. Channel names `v1alpha`/`v1beta` have been recommended since 2024-10.
- Mixing up the **90-day** beta promotion time box (AIP-181) with the **180-day** recommended beta removal and transition window (AIP-185).
- Saying the major version "should" be in the path. AIP-185 says **must**.
- Saying resource names may change in a new major version. AIP-180 says they **must not**.
- Saying AIPs have no date- or header-based versioning. IBV (2026-08) does exactly that.
