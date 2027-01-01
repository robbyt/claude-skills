# Singleton Resources

Sources: [AIP-156: Singleton resources](https://google.aip.dev/156)

A singleton is a resource of which exactly one instance always exists within its parent. The typical case is a config or settings object.

## Rules (AIP-156)

- An API **may** define singletons. A singleton **must** always exist because its parent exists, with exactly one per parent.
- A singleton **must not** have a user-provided or system-generated ID. Its name is the parent's name plus one static segment: `users/1234/config`. Singletons are always singular (`config`, not `configs`, in the name).
- The resource definition **must** provide both `singular` and `plural` (`plural` is needed for List and for a possible future move to a real collection).
- A singleton **may** parent other resources.
- A singleton **must not** define standard `Create` or `Delete`. It is created and deleted implicitly with its parent.
- A singleton **should** define `Get` and `Update`, and **may** define custom methods.
  - It **must not** define `Update` if all of its fields are output only.
- A singleton **may** define `List`, but it **must** implement it per AIP-159 (reading across collections):
  - The trailing collection segment **should** be the `plural`: `/v1/{parent=users/*}/configs`.
  - With a concrete parent ID instead of `-`, the service **should** return a collection of one.
- AIP-121 exempts singletons from its "every resource **must** support List" rule.

```proto
message Config {
  option (google.api.resource) = {
    type: "api.googleapis.com/Config"
    pattern: "users/{user}/config"
    singular: "config"
    plural: "configs"
  };
  string name = 1 [(google.api.field_behavior) = IDENTIFIER];
}
// GetConfig:    get:   "/v1/{name=users/*/config}"
// UpdateConfig: patch: "/v1/{config.name=users/*/config}"  body: "config"
// ListConfigs:  get:   "/v1/{parent=users/*}/configs"   (parent uses child_type)
```

## HTTP / REST translation

| Operation | HTTP | Note |
|---|---|---|
| Get | `GET /v1/users/1234/config` | |
| Update | `PATCH /v1/users/1234/config` (+ `updateMask`) | AIP-134 rules apply (PATCH, field mask). `PUT` is only allowed for full-replacement-only methods, and AIP-134 strongly discourages it |
| List across parents | `GET /v1/users/-/configs` | AIP-159: the URI pattern **must** use `*`, not a hard-coded `-`, and support **must** be documented |
| Create / Delete | none | answer `POST`/`DELETE` on the singleton path with `405 Method Not Allowed` (general practice, not an AIP rule) |

Follows from "must always exist" (inference, not explicit AIP text): Get on an existing parent's singleton should not return `404 NOT_FOUND`. Return the default-valued config instead. `404` is correct when the parent does not exist.

"Reset to defaults" is not standardized. Use Update with a field mask, or a custom method such as `:reset` (AIP-156 **may** / AIP-136). Do not use Delete.

## When to use (general practice, not AIP rules)

- Singleton: exactly one per parent, exists for the parent's whole life, no meaningful ID. Examples are per-user settings, per-project billing config, per-repo security policy.
- Collection: zero or more per parent, user-created and user-deleted. If "zero" is a real state that clients must create, or a second instance is plausible, do not use a singleton. A singleton with Create/Delete is a collection in disguise.

## Recent changes

- 2024-04-15: singletons **must** specify `singular` and `plural`. Older designs omit `plural`.
- 2023-08-10: standard List support added (via AIP-159).
- 2023-07-26: read-only singletons must not have Update. The changelog entry says "should not", but the current rule text says **must not**. Cite the rule text.

## Review checklist

- **Breaks clients / lifecycle bugs:** Create or Delete defined on a singleton (clients can get into "parent exists, singleton missing" states). Get returns `404` for an existing parent. An ID field (`config_id`) or an ID segment in the pattern (`users/{user}/configs/{config}` while only one ever exists). Update defined on a fully output-only singleton.
- **Contract correctness:** List not following AIP-159 (hard-coded `-`, undocumented wildcard). `plural` missing from the annotation.
- **Polish:** plural name segment (`users/1/configs` as the singleton's own name). List path segment not the `plural`. Missing `child_type` on `ListConfigsRequest.parent`.

## Common mistakes

- "Singletons must define Get and Update." The rule is **should**. Only the ban on Create/Delete, and the ban on Update for all-output-only singletons, are **must not**.
- "Singletons cannot be listed." List is **may**, via AIP-159.
- "Singletons cannot have children." They **may** parent other resources.
- Treating a `settings` field embedded in the parent as equivalent. An embedded message has no name, no separate permissions, and no Get/Update of its own. Choosing one over the other is a design decision, not an AIP-156 rule.
