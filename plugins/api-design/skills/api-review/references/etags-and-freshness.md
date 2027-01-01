# ETags and Resource Freshness Validation

Sources: [AIP-154: Resource freshness validation](https://google.aip.dev/154), [AIP-134: Standard methods: Update](https://google.aip.dev/134), [AIP-135: Standard methods: Delete](https://google.aip.dev/135), [AIP-203: Field behavior documentation](https://google.aip.dev/203), [AIP-194: Automatic retry configuration](https://google.aip.dev/194), [AIP-127: HTTP and gRPC Transcoding](https://google.aip.dev/127)

An etag is a server-computed checksum of a resource's current content. The client sends it back
on a mutation, and the server acts only if it still matches. This stops lost updates, where
two read-modify-write cycles run in parallel and the later write silently overwrites the earlier one.

## When an etag is required

- A resource **may** include an `etag` field wherever the client must have an up-to-date
  copy before acting (AIP-154). For resources that need this on Update, the resource
  **should** contain a `string etag` field (AIP-134).
- A declarative-friendly resource (AIP-128) **must** include an `etag` field (AIP-154).
- Declarative-friendly resources **must** provide the `etag` field on Delete requests (AIP-135).

Outside declarative-friendly resources, a missing etag is not an AIP violation. It is a
design risk only where concurrent writers are realistic.

## Field rules (AIP-154)

- **Must** be a `string` and **must** be named `etag`.
- **Must** be provided by the server on output. Values **should** conform to RFC 7232 and
  **should** include the quotes: `"foo"`, not `foo`.
- On the **resource**, the etag **should not** have any `field_behavior` annotation.
  AIP-203 restates this as the one exception to its "annotate every request field" rule.
- On a **request message** (e.g. `DeleteBookRequest`), the etag **should** be annotated
  `REQUIRED` or `OPTIONAL`.
- An etag **may** be used on custom methods the same way.

```proto
message DeleteBookRequest {
  string name = 1 [(google.api.field_behavior) = REQUIRED, ...];
  string etag = 2 [(google.api.field_behavior) = OPTIONAL];
}
```

Update needs no separate request field. It uses the `etag` inside the resource body
(AIP-154, AIP-134). The `update_mask` does not affect the etag check, because the etag is not
a field being updated (AIP-134).

## Server behavior (AIP-154, AIP-134, AIP-135)

| Client sends | Server |
|---|---|
| Matching etag | **Must** permit the request (unless it fails for some other reason) |
| Non-matching etag | **Must** return `ABORTED`, unless another error takes precedence (e.g. `PERMISSION_DENIED`) |
| No etag | **Should** permit the request. Services with strong consistency or parallelism needs **may** always require it and reject with `INVALID_ARGUMENT` |

On Delete with `allow_missing=true` and a resource that does not exist, the etag is ignored
and the request is a no-op (AIP-135).

## Strong vs weak (AIP-154)

- Strong: equal etags mean byte-for-byte identical. Weak: equal etags mean semantically
  equivalent.
- Resources **may** use either, but **should** document which.
- Weak etags **must** have the `W/` prefix (RFC 7232).

## Retrying after ABORTED (AIP-194)

`ABORTED` **should not** be retried as the same individual request. It **should** be retried
at a higher level: re-read the resource, re-apply the change, and send it with the new etag.
Resending the same request with the stale etag fails again.

## REST / HTTP translation

- Google-style transcoded JSON: the etag is a JSON body field on Update (`"etag": "\"abc\""`)
  and a query parameter on Delete (`DELETE /v1/...?etag=...`), because GET/DELETE have no
  body (AIP-127). `ABORTED` maps to HTTP **409**, and `INVALID_ARGUMENT` maps to **400**.
- Plain HTTP APIs (general practice, not an AIP rule): the server sends an `ETag` response
  header and the client sends an `If-Match` request header. The statuses differ from the
  AIP: a failed `If-Match` is **412 Precondition Failed** (RFC 9110), and "precondition
  required but missing" is **428 Precondition Required** (RFC 6585). Either convention is
  defensible. Check that the API documents one and uses it consistently.
- RFC 9110 (2022) obsoletes RFC 7232. The etag syntax is unchanged. AIP-154 still cites 7232
  (general practice note).
- RFC 9110 compares `If-Match` etags strongly, so a weak `W/` etag never matches `If-Match`.
  An HTTP API that issues weak etags and expects clients to send them in `If-Match` cannot
  support conditional writes per spec (general practice, not an AIP rule).
- If an API exposes both an `etag` body field and `ETag`/`If-Match` headers, they must carry
  the same value, and the API must define which one wins (general practice).
- AIP-154 covers write preconditions. `If-None-Match`/304 caching of GET is plain HTTP
  practice and is not covered by the AIP.

## Recent changes

- **2026-06-08** (AIP-203, upstream commit "copy resource etag exemption"): AIP-203 now
  says explicitly that the resource `etag` is exempt from mandatory `field_behavior` and
  **should not** have one. Older advice to mark the resource etag `OUTPUT_ONLY` is wrong.
- 2021-03-05 (older, but still repeated): the mismatch error changed from
  `FAILED_PRECONDITION` (400) to `ABORTED` (409) in AIP-154 and AIP-134. AIP-135 matched it on
  2022-02-02.

## Review checklist

- **Lost-update risk (data loss):** a mutable resource with several realistic writers
  (UI plus automation, or several services) and no etag, or an etag that is returned but
  never checked on Update/Delete.
- **Breaks the check:** a resource etag marked `OUTPUT_ONLY`. Under AIP-203 the server
  **must** clear output-only fields on input, so the freshness check is silently disabled,
  and generated clients may drop the field.
- **Breaks clients:** a mismatch returned as 200 or 500, or an etag that changes when
  nothing changed (e.g. built from a timestamp with read-time jitter). Clients then loop on
  `ABORTED` forever.
- **Declarative-friendly resource:** no resource etag, or Delete without an `etag` request
  field. Both are **must** violations (AIP-154, AIP-135).
- **Status code:** mismatch uses `FAILED_PRECONDITION`/400 instead of `ABORTED`/409. In a
  plain-HTTP API, 412 is a legitimate alternative, so do not flag it as wrong.
- **Polish:** missing quotes in values, strong/weak not documented, request-message etag
  missing `OPTIONAL`/`REQUIRED`.

## Common mistakes

- Saying every resource must have an etag. That is true only for declarative-friendly
  resources. Otherwise the AIP says **may** (AIP-154) or **should** when Update needs it
  (AIP-134).
- Saying a missing etag must be rejected. The default is **should permit**, and rejecting is
  an opt-in **may**, using `INVALID_ARGUMENT`, not `ABORTED`.
- Recommending that clients or libraries auto-retry `ABORTED` with the same request (AIP-194).
- Treating AIP-154's 409 and HTTP's 412 as the same convention. They differ, as described
  above.
- Putting the etag check ahead of the permission check. Other errors such as
  `PERMISSION_DENIED` take precedence.
