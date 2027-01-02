# Authorization Checks

Sources: [AIP-211: Authorization checks](https://google.aip.dev/211), [AIP-193: Errors](https://google.aip.dev/193) (Permission Denied section)

## Rules

| Rule | Strength | AIP |
|---|---|---|
| Check authorization **before validating** any request | **must** | 211 |
| An operation may need several permissions or preconditions to be authorized | **may** | 211 |
| If the request fails authorization for any reason, return `PERMISSION_DENIED` (HTTP 403) | **must** | 211, 193 |
| Return `PERMISSION_DENIED` whether or not the resource or parent exists. Check permission before existence | **must** | 193 |
| The message should look like `Permission '{p}' denied on resource '{r}' (or it might not exist).` | **should** | 211 |
| If authorization can't be decided because the resource doesn't exist, check the read-children permission on the **parent**. If that passes, return `NOT_FOUND` | **should** | 211 |
| If the caller is authorized but the resource or parent does not exist, return `NOT_FOUND` (404) | **must** | 193 |
| Check only the permission for the method being called. Don't "help out" by checking related permissions that could reveal existence | **should** / **should not** | 211 |

Resulting order:

```
authorize (on resource, or read-children on parent if the resource is absent)
  fail -> PERMISSION_DENIED 403 "... (or it might not exist)"
then existence and request validation
  missing -> NOT_FOUND 404 | bad input -> INVALID_ARGUMENT 400 | ...
```

AIP-211 does not fix the order between `NOT_FOUND` and `INVALID_ARGUMENT` after authorization passes. It only requires authorization first.

### Multiple operations (AIP-211)

Example: a user cannot read a resource in a collection with user-specified IDs, but can create resources there. A duplicate-ID create would reveal that the resource exists. Get and Create **should** each check only their own permissions when picking the error. They should not cross-check each other's permissions. Cross-checking is hard to get right and tends to leak.

Tension with AIP-133: it says that when a Create would duplicate a resource the caller cannot see, the service **must** return `PERMISSION_DENIED` instead of `ALREADY_EXISTS`. That does require knowing whether the caller can see the existing resource. AIP-211's approach (**should**) would return `ALREADY_EXISTS`, which reveals existence. AIP-133 (**must**) requires `PERMISSION_DENIED` in that case. Follow AIP-133, and flag designs that return `ALREADY_EXISTS` to callers who have no read access.

## Why 403 and not 404 (AIP-211 rationale)

RFC 7231 §6.5.3, now RFC 9110 §15.5.4, **allows** a server to return 404 instead of 403 to hide existence. AIP-211 **deliberately chooses 403**:
1. Getting 404 until you have enough permission to get 403 is counter-intuitive and hard to troubleshoot. Sending missing-permission details with a 404 gives a mixed message.
2. 404 is often an actionable result ("get or create"). Overloading it takes that away from clients.
3. 404 is cacheable by default, and permission errors generally are not.
4. 403 matches most real-world authorization systems.

The "(or it might not exist)" suffix is what stops the 403 from confirming existence. The same 403 goes out whether or not the resource exists.

## HTTP/REST notes (general practice, not AIP rules)

- 401 vs 403: 401 (`UNAUTHENTICATED`) means no valid credentials and should carry `WWW-Authenticate`. 403 means the identity is known but lacks permission. Don't return 401 for an authorization failure.
- Many public REST APIs (GitHub, for example) use 404 to hide private resources. That is RFC-compliant but not AIP-aligned. When reviewing a non-AIP API, flag it as a design choice with the trade-offs above, not as a defect. It is a defect only when the API mixes the two, so that the choice of code itself leaks existence.
- Side channels also leak existence: timing differences, different error bodies, `ETag` or `Location` headers, list counts. Check that the 403 for a missing resource matches the 403 for an existing one byte for byte.
- Centralized authorization, and keeping authorization decisions out of BFFs, is an architectural practice. It is not in AIP-211. See `bff-architecture.md`.

## Review checklist

High impact (security, information leakage):
- Validation errors (`INVALID_ARGUMENT` with field details) are returned before the authorization check. This leaks schema or state to unauthorized callers and violates AIP-211 **must**.
- `NOT_FOUND` for unauthorized callers on some paths and `PERMISSION_DENIED` on others. The combination lets a caller enumerate resources.
- `ALREADY_EXISTS` on create reveals resources the caller cannot read.
- The 403 body or headers differ depending on whether the resource exists.

Medium impact:
- The resource is missing and the service returns 403 to callers who do have read-children permission on the parent. They should get `NOT_FOUND`.
- Another method's permission is checked to decide the error code ("help out" logic).

Polish:
- The message doesn't follow `Permission '{p}' denied on resource '{r}' (or it might not exist).` (**should**).
- `ErrorInfo` is missing on the 403. It is required by AIP-193 for every error.

## Common mistakes

- **Claiming AIP-211 endorses 404 to hide existence.** It says the opposite. It cites RFC 7231's permission to do so and rejects it.
- Saying "check existence, then permission". The order is authorization first.
- Treating the parent read-children fallback as a **must**. It is a **should**.
- Citing AIP-211 for authentication (401) behavior. AIP-211 covers authorization only.
