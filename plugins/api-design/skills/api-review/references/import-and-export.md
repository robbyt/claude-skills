# Import and Export

Sources: [AIP-153: Import and export](https://google.aip.dev/153)

Related: LROs (AIP-151, see `long-running-operations.md`), reading across collections with `-` (AIP-159, see `cross-collection-reads.md`), errors (AIP-193).

APIs **may** support import/export, either of many resources (into/out of a collection) or of data within a single resource (AIP-153). Both shapes **should** follow the common patterns below.

## Multiple resources (AIP-153)

```proto
rpc ImportBooks(ImportBooksRequest) returns (google.longrunning.Operation) {
  option (google.api.http) = { post: "/v1/{parent=publishers/*}/books:import" body: "*" };
  option (google.longrunning.operation_info) = {
    response_type: "ImportBooksResponse"
    metadata_type: "ImportBooksMetadata"
  };
}
```

- The method **must** return an LRO (AIP-151) unless the service can guarantee it will *never* need more than a few seconds.
- The HTTP verb **must** be `POST` and `body` **must** be `"*"`.
- A `parent` field **should** be in the URI.
  - If import into or export from multiple parents is needed, the API **should** keep `parent` and accept `-` for multiple parents (AIP-159).
  - On import, if the user gives a specific parent, the API **must** reject any imported resource that would land under a different parent.
- The URI suffix **should** be `:import` or `:export`.

## Data for a single resource (AIP-153)

```proto
rpc ImportPages(ImportPagesRequest) returns (google.longrunning.Operation) {
  option (google.api.http) = { post: "/v1/{book=publishers/*/books/*}:importPages" body: "*" };
  ...
}
```

- Same LRO **must** (unless guaranteed a few seconds) and same `POST` / `body: "*"` **must**.
- The field for the target resource **should** be in the URI. It **should** be named after the resource (`book`) and **should not** be called `name`.
- The URI suffix should include the verb and a noun for the data (`:importPages`, `:exportPages`). This is lowercase "should" in the source.

## Request message (AIP-153)

There are two kinds of configuration: source/destination-specific, and about the data itself.

```proto
message ImportBooksRequest {
  string parent = 1 [(google.api.field_behavior) = REQUIRED,
    (google.api.resource_reference).child_type = "library.googleapis.com/Book"];
  oneof source {
    AuthorSource author_source = 2;
    TranslatorSource translator_source = 3;
  }
  string isbn_prefix = 4;   // data config: top level
}
```

- Source/destination configuration messages **must** be inside `oneof source` (import) or `oneof destination` (export), **even if there is only one option**. This keeps room to add more later.
- Configuration about the data itself (common to all sources) **must** be at the top level of the request, not inside a source message.
- Import and export configuration **may** differ (e.g. import from a file, export to a directory).

## Inline sources (AIP-153)

- APIs **may** allow inline import/export, where the content travels in the request or response.
- The message **should** be named `InlineSource` / `InlineDestination`.
- It **should** contain a repeated field of the resource. If the resource is complex, the API **may** use a separate inline representation. In that case the same format **must** be used for import and export.

## Partial failures (AIP-153)

- Partial failures are normally discouraged, but import/export **should** report partial failure information in the operation metadata.
- Each individual error **should** be a `google.rpc.Status` (AIP-193).
- AIP-153 does not specify the container shape. The batch AIPs' `map<int32, google.rpc.Status> failed_requests` (AIP-233/234/235) is keyed by request index, which has no equivalent for file-sourced records. Reviewers should ask how a failed record is identified (file, line/offset, record key). (design judgment, not an AIP rule)

## HTTP/REST translation

```
POST /v1/publishers/acme/books:import
{ "authorSource": { ... }, "isbnPrefix": "978-0" }
-> 200, Operation JSON; poll GET /v1/{operation name}

POST /v1/publishers/-/books:export          # all publishers, if documented (AIP-159)
{ "printerDestination": { ... }, "filter": "year > 2000" }
```

- JSON field names are lowerCamelCase of the proto names. The `oneof` becomes mutually exclusive JSON keys; protobuf JSON parsers typically reject a body that sets two. (proto3 JSON mapping, not an AIP rule)
- Plain REST APIs often return `202 Accepted` + `Location` for the job/operation. Large payloads usually go by reference (storage URI, signed URL), not inline. (general practice, not an AIP rule)

## Review checklist

- **Breaks clients or loses data**
  - Synchronous import/export with no guaranteed bound of a few seconds (must be an LRO).
  - Import with a specific parent silently creates resources under another parent (must reject).
  - No partial-failure reporting: users cannot tell which records were dropped (should).
  - Source/destination fields flat at top level, not in a `oneof`. Adding a second source later then breaks the shape (must, even with one option).
  - Inline import and export use different formats (must match when a custom inline representation is used). Round-trip breaks.
- **Convention / polish**
  - Suffix not `:import`/`:export` (should). Single-resource suffix lacks a noun (`:import` instead of `:importPages`).
  - Single-resource target field called `name` (should not).
  - Data config (filters, prefixes) nested inside a source message (a **must** violation, though it rarely breaks clients by itself).
  - Cross-parent export done with a custom field instead of `parent` = `-` (should).

## Common mistakes

- "Parent must be in the URI". It is **should**.
- "Cross-parent import may use `-`". When multiple parents are needed, keeping `parent` and accepting `-` is a **should**, not a may.
- Treating the `oneof` as optional when there is one source. The AIP says **must**, even with a single option.
- Calling the LRO requirement absolute. The exception is a service that can guarantee it will never exceed a few seconds.
