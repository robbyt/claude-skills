# Jobs

Sources: [AIP-152: Jobs](https://google.aip.dev/152)

Related: long-running operations (AIP-151, see `long-running-operations.md`), custom methods (AIP-136), errors (AIP-193).

## When a Job fits (AIP-152)

A `Job` resource is for a long task where a transient LRO is not a good fit. AIP-152's examples: the task runs repeatedly, or configuring it needs different permissions than running it. An API **may** define a Job resource with distinct setup, configuration and execution.

| | LRO (AIP-151) | Job (AIP-152) |
|---|---|---|
| Lifetime | Transient; **may** expire | Persistent, configured resource |
| Configuration | In the request | Stored on the Job (standard methods) |
| Execution | One per call | `Run` any number of times; background/recurring runs possible |
| Permissions | One method permission | Separate permissions for configuring and running are possible |

## Resource (AIP-152)

```proto
message WriteBookJob {
  option (google.api.resource) = {
    type: "library.googleapis.com/WriteBookJob"
    pattern: "publishers/{publisher}/writeBookJobs/{write_book_job}"
  };
  // name and configuration fields...
}
```

- The resource name (message name) **must** end with `Job`.
- The prefix **should** be a valid RPC name with a verb and a noun (`WriteBook` + `Job`).
- The service **should** define all five standard methods (Get, List, Create, Update, Delete: AIP-131 to AIP-135) and use them as the primary way to configure the job.

## Run method (AIP-152)

```proto
rpc RunWriteBookJob(RunWriteBookJobRequest) returns (google.longrunning.Operation) {
  option (google.api.http) = {
    post: "/v1/{name=publishers/*/writeBookJobs/*}:run"
    body: "*"
  };
  option (google.longrunning.operation_info) = {
    response_type: "RunWriteBookJobResponse"
    metadata_type: "RunWriteBookJobMetadata"
  };
}
```

- The service **should** define a `Run` custom method that executes the job immediately.
- The RPC name **must** begin with `Run`. The rest **should** be the singular job resource name.
- The request message **must** be named `<RpcName>Request`.
- The method **should** return an LRO. The LRO **must** resolve to a response message that includes the result of running the job. That message **must** be named `<RpcName>Response`.
- The metadata message **may** be any message.
- The HTTP verb **must** be `POST`. The URI path **must** end with `:run`.
- The body clause **should** be `"*"`. The URI path **should** contain a single `name` variable for the job.
- Errors that prevent the job from *starting* **must** be an AIP-193 error response. Errors during execution **may** be placed in the metadata, and **must** still be `google.rpc.Status`.

### Run request (AIP-152)

- A singular `string name` field **must** be included.
  - It **should** be annotated `REQUIRED` and **should** carry a `resource_reference` to the job type.
- AIP-152 does **not** forbid other fields, required or optional, on the Run request. (AIP-231/233/234/235 have a "no other required fields" rule for batch requests. AIP-152 does not.) Keeping configuration on the Job, not in Run parameters, follows the pattern's intent. It is a design judgment, not a stated rule.

## Executions and results (AIP-152)

- Results **should** normally be delivered as the final response of `Run`.
- When that is not enough (e.g. scheduled background runs), the service **may** store execution resources as a sub-collection under the job, e.g. `.../writeBookJobs/{write_book_job}/executions/{execution}`.
  - A service that does this **should** define Get, List and Delete for executions.
  - The operation returned by `Run` **should** refer to the child execution resource.

## HTTP/REST translation

```
POST /v1/publishers/acme/writeBookJobs?writeBookJobId=nightly   # Create (AIP-133)
PATCH /v1/publishers/acme/writeBookJobs/nightly?updateMask=...   # Update config (AIP-134)
POST /v1/publishers/acme/writeBookJobs/nightly:run              # Run, body {} (AIP-152)
  -> 200, Operation JSON { "name": "...", "done": false, "metadata": {...} }
GET  /v1/publishers/acme/writeBookJobs/nightly/executions       # past runs (optional)
```

A REST API without gRPC transcoding can use `202 Accepted` + `Location` for `:run` (general practice, not an AIP rule). Separate IAM permissions for `update` vs `run` are what make the "different permissions" case work. AIP-152 motivates this but does not name permissions.

## Review checklist

- **Breaks clients / wrong model**
  - Long-running `Run` that blocks synchronously (AIP-152 says it should return an LRO; client timeouts).
  - `Run` mutates via `GET` or lacks the `:run` suffix (must be POST and `:run`).
  - LRO response not a `<RpcName>Response` with the job result (must). Returning the Job resource itself breaks this rule.
  - Recurring or background jobs with no way to retrieve results (no execution sub-collection, nothing in the response).
  - Start-time errors (bad config, permission) hidden in metadata instead of an immediate error (must).
- **Convention / polish**
  - Message name doesn't end in `Job` (must). Prefix isn't verb+noun (should).
  - Missing standard methods for configuration (should).
  - `name` on the Run request not `REQUIRED` or without `resource_reference` (should).
  - A Job used for a one-shot task with no stored configuration. A plain LRO on a custom method is simpler. This is a design judgment.

## Common mistakes

- Stating "Run must return an LRO". It is **should**. The **must** is that the LRO, if used, resolves to `<RpcName>Response`.
- Stating "Run must not take other required fields". AIP-152 has no such rule.
- Stating "body must be `*`". It is **should**. POST and the `:run` suffix are the musts.
- Stating "prefix must be verb+noun". Only the `Job` suffix is a must.
