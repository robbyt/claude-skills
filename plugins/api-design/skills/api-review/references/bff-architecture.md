# BFF Architecture and Service Boundaries

Sources: none. No AIP covers Backend-for-Frontend layers. **Everything in this file is general practice or an organizational baseline, not an AIP rule**, except where a specific AIP is cited for a backend-API rule. Don't cite an AIP number for a BFF boundary rule.

## Layer responsibilities (general practice)

| Layer | Owns | Does not own |
|---|---|---|
| **BFF** (one per frontend) | Session and cookie handling, token exchange and forwarding, calling backend APIs, **composing and aggregating** several backend calls into one view, response shaping (field selection, renaming, formatting for the UI), pagination passthrough, caching of public or safe data, translating backend errors into UI states | Database or storage access, business rules, authorization decisions, being the system of record |
| **Backend APIs** | Domain operations, validation, invariants, data integrity, authorization enforcement, audit, idempotency and concurrency control | UI formatting, browser session state |
| **AuthZ service** (if present) | Policy evaluation: "is principal P allowed permission X on resource R?" | Business workflow |

## Legitimate BFF work, not a violation

- **Aggregation / composition**: call `GetUser`, `ListOrders` and `GetRecommendations` in parallel and return one screen payload. This is the main reason BFFs exist. It becomes a problem only when the merge step embeds domain rules (below).
- **Response shaping**: drop fields, flatten, rename for the UI, format dates and currency for display, map enums to labels.
- **Session handling**: hold the session cookie, refresh tokens, attach the user's credential to backend calls (e.g. a token-handler pattern for SPAs).
- **Coarse access gating**: "is there a logged-in session?" and routing unauthenticated users to login. That is authentication, not authorization.
- **UI-driven partial results**: rendering a page with one widget missing when one backend call fails. Make it explicit, and don't hide the failure as empty data.

## Violations (general practice)

| Smell in BFF code | Why it's a problem | Fix |
|---|---|---|
| DB driver, ORM, connection pool, or direct reads of another service's storage | BFF becomes coupled to schema; multiple writers break integrity; backend invariants bypassed | Backend API owns all data access; BFF calls it |
| Business rules: eligibility, pricing, workflow or state-machine transitions, validation that decides outcomes | Rules fork across clients (web, mobile, CLI); no single source of truth | Move into a backend method. See "Backend API shape" below |
| Authorization decisions: role checks, "is owner" checks, filtering rows the user may not see | Inconsistent enforcement; other clients hitting the backend directly bypass it | Backend checks permission on every call (AIP-211 ordering applies there); BFF forwards the user's identity |
| Cross-source joins that compute domain facts (e.g. "order is overdue if shipment.date > invoice.due") | That is a business rule disguised as aggregation | Backend exposes the fact as a field or method |
| Swallowing or remapping backend errors: everything to 500, 403 to 404, dropping `ErrorInfo` | Clients lose actionable errors; can leak existence | Pass through code and `ErrorInfo.reason` (AIP-193); map to UI states only at the edge |
| Retries at the BFF on top of client and backend retries | Retry amplification; duplicate writes if mutation retries lack request IDs | One retry layer; only retry per AIP-194 (`retry-strategy.md`) |
| BFF exposed as a public API to third parties | A UI-specific contract turns into an unversioned public one | Publish a real versioned backend API (AIP-185) |

Calibrate impact:
- DB access, authorization decisions and business rules in a BFF are architectural defects with security and integrity consequences.
- Aggregation and shaping are fine.
- Duplicated display formatting across BFFs is only polish.

## Backend API shape that keeps BFFs thin (AIP-cited where stated)

- **Prefer standard methods** (Get/List/Create/Update/Delete) when an operation fits their semantics. AIP-136 says custom methods **should** only be used for what can't be easily expressed with standard methods, but also says not to contort standard methods to "sort of work".
- **Use custom methods for state transitions and real domain actions.** AIP-216 says a `State` field **should not** be set through Update and **should** change through custom methods, e.g. `POST /v1/orders/1:approve` instead of `PATCH {"state":"APPROVED"}`. A disallowed transition **must** return `FAILED_PRECONDITION`. Actions like `:merge` or `:provision` that don't map to CRUD are legitimate custom methods (AIP-136).
- **Declarative-friendly resources** (AIP-128), those meant for Terraform-style tools, **should not** use custom methods, with exceptions for rarely used imperative operations like Move or Rename. They **must** use only strongly consistent standard methods and **must** have an `etag`. If updates take time to realize, they **should** expose an output-only `reconciling` field, which **must** be true while actual and intended state differ. Decide per resource whether it is declarative-friendly or action-oriented. Don't recommend `:approve`-style methods on a resource meant for IaC without noting the conflict.
- **PATCH over PUT** (AIP-134): Update **should** support partial update via PATCH. PUT **may** be used only if the method will only ever do full replacement, and that is "strongly discouraged" because adding fields then breaks old clients.

## Organizational baseline (not AIP requirements)

Teams sharing an application commonly adopt these. **Present them as the org's bar, not as AIP rules.**
1. BFFs contain no database connections, business rules, or authorization decisions.
2. Backend APIs expose domain operations, not raw table CRUD.
3. Mutations accept a request ID or idempotency key. AIP-155 makes `request_id` optional (**may**) and only specifies how it behaves when present.
4. Mutable resources carry an `etag`. AIP-154 makes it **may**. It is **must** only for declarative-friendly resources (AIP-128).
5. Authorization goes through one policy service, e.g. a Zanzibar-style system. AIP-211 specifies check ordering and error codes, not where the policy lives.
6. Contracts are schema-first (protobuf or OpenAPI) with automated breaking-change checks (`compatibility.md`).
7. The API and BFF layers have automated tests.

## Review checklist

- Does the BFF import a DB or ORM client, or read another service's storage? **Blocking.**
- Does the BFF decide who may see or do what, beyond "is there a session"? **Blocking.** The backend must enforce it.
- Does the BFF compute outcomes (prices, eligibility, state changes)? **High.** Move it to the backend.
- Does aggregation only merge and reshape backend responses? **Fine.** Check that partial failures are handled explicitly.
- Does the BFF preserve backend error codes and reasons? **Medium.**
- Does the BFF retry mutations that have no idempotency key? **High.** Risk of duplicate writes.
- Backend: state changes via Update on a `state` field? **Medium** (AIP-216 **should not**). PUT-only update on an evolving resource? **Medium** (AIP-134).

## Common mistakes

- Calling **all** aggregation in a BFF an anti-pattern. Composition is the BFF's job. Embedded domain rules are the problem.
- Citing AIP-136 for "never expose CRUD". AIP-136 **prefers** standard methods. Custom methods are for what CRUD can't express, and state transitions are covered by AIP-216.
- Citing AIP-155 or AIP-154 as **requiring** request IDs or etags everywhere. Both are **may**, except etag on declarative-friendly resources.
- Using AIP-128 to mean "send the whole desired state in one PATCH". AIP-128 is about IaC-compatible resources: strongly consistent standard methods, `reconciling`, etag, custom methods discouraged (**should not**).
