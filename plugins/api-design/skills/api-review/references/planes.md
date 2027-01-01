# API Planes: Management vs Data

Sources: [AIP-111: Planes](https://google.aip.dev/111)

AIP-111 itself is short and mostly descriptive. Its main job is to define the terms. The strict plane-dependent rules live in other AIPs (121, 128, 133-135), which are collected below with their own citations.

## Definitions (AIP-111)

- **Management plane:** a uniform, resource-oriented API that mainly provisions, configures and audits resources. Examples are VMs, VPNs, disks, a blob store *instance*, and a project or account.
- **Data plane:** a heterogeneous API (ideally resource-oriented) that reads and writes user data, usually against something the management plane provisioned. Examples are table rows, queue push/pull, and blob upload/download.
- Control plane and similar terms from network architecture are deliberately not defined.

## Rules in AIP-111

- Data plane APIs **may** be heterogeneous across the API surface, for throughput, latency, or to match an existing interface spec (e.g. ANSI SQL).
- Data plane resources and methods **may** be exposed through resource-oriented management APIs. If they are, they **must** meet the management plane requirements of AIP-131 through AIP-135.
- Declarative clients (Terraform, Config Connector, etc.) operate on the management plane exclusively. This is a statement of fact, not a requirement that every management resource be declarative-friendly.
- Data planes are often on the critical path, so they have higher availability, performance-sensitivity and throughput requirements than management planes. This is also descriptive, not normative.

## Plane-dependent rules elsewhere

| Rule | Management plane | Data plane | Source |
|---|---|---|---|
| Mutation completion implies steady state (read-your-writes on Get) | **must** | not required | AIP-121 |
| User-specified ID on Create | **must** allow | **should** allow | AIP-133 |
| `{resource}_id` field in Create request | **must** include | **should** include | AIP-133 |
| Standard method shapes (AIP-131-135) | apply | apply if exposed resource-oriented (**must**, AIP-111) | AIP-111 |
| Non-standard version identifier formats | **may**, only under special availability/performance/functional constraints | **may**, same condition (AIP-184 cites "certain data plane APIs" as the example) | AIP-184 |

Notes:
- AIP-133/134/135 word consistency as "the operation should have strong consistency: completion ... **must** mean ...". AIP-121 states it as a plain **must** for the management plane. Cite AIP-121.
- AIP-133 lists the cases where a data plane resource may skip user-specified IDs: identical records need no disambiguation (e.g. rows without a primary key), and the resource will not be exposed in declarative clients. An API **may** make `{resource}_id` `OPTIONAL` and generate an ID when it is omitted.
- Etags are not a management-plane rule. A resource **may** include an `etag` (AIP-154). Declarative-friendly resources **must** (AIP-154, AIP-128).
- Declarative-friendly is opt-in (AIP-128 `style: DECLARATIVE_FRIENDLY`). Once opted in, a resource **must** use only strongly-consistent standard methods for its lifecycle, **must** have `etag`, **must** include the AIP-148 standard fields, **must** use Update (not Add/Remove) for repeated fields, **should not** use custom methods, and **should** use LROs for Create (AIP-133). See `declarative-interfaces.md`.

## HTTP / REST reading (general practice, not AIP rules)

- A reviewer of a plain JSON API should classify each endpoint, not the whole service. `/v1/instances` (provisioning) is management plane. `/v1/instances/{i}/rows:batchWrite` or a streaming ingest endpoint is data plane.
- For the management plane, strong consistency means a `GET` right after a `2xx` from `POST`/`PATCH`/`DELETE` (or a completed LRO) reflects the change. A `202 Accepted` with eventual visibility needs an operation resource to poll. It is not acceptable to return `2xx` "done" and have the resource appear later.
- Data-plane endpoints may use non-REST protocols (gRPC streaming, SQL wire protocols, S3-style object APIs). Do not flag those for missing standard methods unless they are presented as resources.

## Review checklist

- **Breaks clients:** management-plane mutations that report completion before the resource is readable or reflects the update (orchestration and IaC tools race and fail). A management-plane Create with no way to set the ID: retries after a timeout create duplicates, and declarative tools cannot adopt resources by name (AIP-133). A data-plane resource presented as a resource-oriented collection but not following AIP-131-135.
- **Contract clarity:** the plane of each surface is not stated. A data-plane exception (server-assigned IDs, heterogeneous protocol) is not justified by throughput, latency, or an external spec.
- **Not a finding by itself:** a data plane that is not resource-oriented, a data plane with server-only IDs where records need no disambiguation, a management resource without an etag (unless it is declarative-friendly).

## Common mistakes

- "Management plane **must** have etags (AIP-154)." Wrong. Etags are **may**, except on declarative-friendly resources.
- "Management plane must support declarative clients." AIP-111 only says declarative clients operate there. Declarative-friendly is opt-in (AIP-128).
- "Data plane standard methods are only recommended." If data-plane resources are exposed resource-oriented, AIP-131-135 are **must** (AIP-111).
- Citing AIP-111 for the user-specified-ID rule or the consistency rule. Those are AIP-133 and AIP-121.
- Equating "backend API" or "internal API" with management plane. The plane depends on what the method operates on (configuration vs user data), not on who calls it.

No AIP-111 changes since its introduction (2023-06-10). The definition of planes was moved out of AIP-128 into AIP-111 on 2023-06-17.
