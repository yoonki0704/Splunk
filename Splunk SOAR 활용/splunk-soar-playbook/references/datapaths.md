# Datapaths

A datapath is a string address into a JSON object the engine holds: an artifact, an action result, a
custom function result, or the container. It is the only way playbook blocks exchange data.

## Grammar

```
[<block_name>:]<object>[:*].<key>[.<key>...]
```

- `<block_name>:` — the `name=` of an upstream block. Scopes the path to that block's output. Any
  block on a path leading to the current one may be referenced.
- `*` — iterate over **all** items (all artifacts, all result rows) rather than one.
- Each `.` descends one level.

Reading `artifact:*.cef.sourceHostName`: object `artifact`, iterate all artifacts, descend into the
`cef` key, take `sourceHostName`.

## Classification table

| Datapath form | Classification | Example | Accepted by |
| --- | --- | --- | --- |
| `artifact:` | unnamed artifact | `artifact:*.cef.bytesIn` | `condition`, `collect2`, `prompt` |
| `<action_name>:artifact:` | named artifact | `geolocate_ip_1:artifact:*.cef.bytesIn` | `condition`, `collect2`, `prompt` |
| `filtered_artifact:` | filtered artifact | `filtered_artifact:*.cef.bytesIn` | `condition`, `collect2` |
| `action_result.` | action result | `action_result.parameter.ip` | `condition`, `collect2` |
| `<action_name>:action_result.` | named action result | `geolocate_ip_1:action_result.parameter.ip` | `condition`, `collect2` |
| `<action_name>:filtered-action_result.` | filtered action result | `geolocate_ip_1:filtered-action_result.parameter.ip` | `condition`, `collect2` |
| `container:` | container attribute | `container:custom_fields.disposition` | `condition`, `collect2`, `prompt` |
| `finding:` | ES finding or investigation; alias of `container:data.` | `finding:id` | same as `container:`; see `enterprise-security.md` |
| `custom_function_result.` | custom function result | `custom_function_result.success` | `condition`, `collect2` |
| `<name>:custom_function_result.` | named custom function result | `normalize_ip_1:custom_function_result.success` | `condition`, `collect2` |
| `<name>:formatted_data` | format block output | `format_1:formatted_data` | `collect2` |

## Artifacts and CEF

Artifacts are indexed by their CEF data, so **only CEF data is reachable through `artifact:` CEF
datapaths** — `label` and `description` are not. The artifact's own top-level fields that are
addressable are things like `artifact:*.id`; everything substantive sits under `cef`.

`artifact:*.sourceAddress` (no `cef`) is one of the most common bugs: a datapath that silently
resolves to nothing. Field datapaths need at least two separators: `artifact:*.cef.sourceAddress`.

Common CEF fields: `sourceAddress`, `destinationAddress`, `sourceHostName`, `destinationHostName`,
`requestURL`, `fileHash`, `fileHashSha256`, `fileName`, `sourceUserName`, `destinationUserName`,
`emailHeaders`, `bytesIn`, `bytesOut`, `deviceCustomString1`…`6`. The ingest app decides which are
populated — read a real artifact instead of assuming.

To select by semantic type rather than field name, use `phantom.collect_from_contains(contains="ip")`;
CEF fields carry a *contains* type (`ip`, `url`, `hash`, `domain`, `file path`, …) that also drives
which actions SOAR offers for a field in the UI.

## Action-result CEF datapaths

When an action receives CEF data as input, its result carries the correlated CEF data back, keyed by
artifact ID. Downstream blocks can then read:

```
input   artifact:*.cef.sourceAddress
block   ip_reputation_1
output  ip_reputation_1:artifact:*.cef.sourceAddress
```

Correlation is what the hidden `context` parameter buys you. The VPE-generated code attaches
`"context": {"artifact_id": <id>}` to every parameter dict built from an artifact; each context gets
a unique GUID and an optional `parent_action`. Drop the `context` and results can no longer be traced
back to the artifact they came from.

## Literals

`phantom.condition()` treats a literal value in a condition as a literal. `phantom.collect2()` does
**not** — it reads a bare string as a *result header*, i.e. a top-level key of the action result
object. Always prefix `collect2` datapaths with the block name.

## Result object shape

An action result object looks roughly like:

```json
{
  "name": "url_reputation_1",
  "action_results": [
    {
      "parameter": {"url": "http://evil.example", "context": {"artifact_id": 7}},
      "data": [{"attributes": {"last_analysis_stats": {"malicious": 3}}}],
      "summary": {"malicious": 3},
      "status": "success",
      "message": "..."
    }
  ]
}
```

Hence `url_reputation_1:action_result.summary.malicious` for the summary count and
`url_reputation_1:action_result.data.*.attributes....` for raw payload fields. `summary` defaults to
`{}` when the app does not set it (since Phantom 4.9), so a summary datapath can legitimately
resolve to nothing — prefer `summary` when the app documents it, and fall back to `data.*`.

Shapes are **per app and per app version**. Run the action once against a test container and read the
JSON before you write the datapath.
