# api-design

API design review, audit, and architecture guidance based on Google's API Improvement Proposals (AIPs).

## Skill: API Review

Expert guidance for API design based on the same standards governing all public Google APIs. These principles are universal and apply to any organization building REST, gRPC, or BFF/backend APIs.

**Triggers on:** "review this API", "API design review", "PATCH vs PUT", "etag", "idempotency", "pagination design", "BFF architecture", "resource-oriented design", "TOCTOU", "race condition", "backward compatibility", and more.

### What It Covers

- **Resource-oriented design** (AIP-121, 122, 123, 124, 156) covers hierarchies, resource names, types, associations and singletons.
- **Standard and custom methods** (AIP-131–136) covers Get, List, Create, Update (PATCH and field masks), Delete, and `:verb` business operations.
- **Concurrency and retries** (AIP-154, 155, 194) covers etags, request IDs and retry policy.
- **Fields and data** (AIP-126, 140–149, 157, 158, 160, 161, 203, 213) covers enums, naming, time, quantities, common types, views, pagination, filtering and field masks.
- **Bulk and async work** (AIP-151–153, 159, 231–235, 165) covers long-running operations, jobs, import/export, batch methods and cross-collection reads.
- **Lifecycle, errors and authorization** (AIP-164, 193, 211, 214, 216) covers states, soft delete/undelete/expunge, ErrorInfo, and 403 vs 404.
- **Compatibility and versioning** (AIP-180, 181, 184, 185, 205) covers breaking vs non-breaking changes, stability levels and interface-based versioning.
- **BFF architecture** (general practice) covers layer boundaries, anti-patterns and migration guidance.

### Reference Files

Includes 41 reference documents with detailed AIP guidance, REST translations, and review checklists.

### AIP source

The references were rebuilt from [aip-dev/google.aip.dev](https://github.com/aip-dev/google.aip.dev)
at commit [`b78e92a9bfdaa03013e32325ba84068ebc570cd8`](https://github.com/aip-dev/google.aip.dev/commit/b78e92a9bfdaa03013e32325ba84068ebc570cd8)
(2026-11-20). To refresh them, diff `aip/general/` in that repo from this commit forward and update the matching reference files. `SKILL.md` has a table mapping each file to its AIPs.

### Evals

`evals/` holds the eval set used to tune the skill on Claude Opus 5.6 and Sonnet 5.6. It contains the prompts, input files and assertions in `evals.json`, plus `run_evals.py`, which runs each eval through `claude -p` with and without the plugin, and `blind.py`, which anonymizes answers for grading.

## Usage

Once installed, the skill triggers when working on API design tasks. When reviewing code, it cites the AIP behind its main recommendations, giving teams linkable references at https://google.aip.dev/{number}.
