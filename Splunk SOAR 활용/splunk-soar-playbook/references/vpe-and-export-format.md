# VPE-compatible code and the export format

A playbook that the Visual Playbook Editor can open is not just valid Python — its structure has to
match what the VPE expects, because the editor round-trips between a visual graph and the generated
module. Hand-written code that ignores the convention still runs, but opens as an opaque "code
block" or not at all.

## Block function shape

One decorated function per block. The VPE emits exactly this signature:

```python
@phantom.playbook_block()
def url_reputation_1(action=None, success=None, container=None, results=None, handle=None,
                     filtered_artifacts=None, filtered_results=None, custom_function=None,
                     loop_state_json=None, **kwargs):
    phantom.debug("url_reputation_1() called")
    ...
    return
```

Keep the decorator on every block, including `on_start` and `on_finish`. Keep `**kwargs` — the
engine adds keyword arguments between versions.

```python
@phantom.playbook_block()
def on_start(container):
    phantom.debug('on_start() called')
    first_block(container=container)
    return

@phantom.playbook_block()
def on_finish(container, summary):
    phantom.debug('on_finish() called')
    return
```

## Edges become calls

| Edge | Code |
| --- | --- |
| action → next | `callback=next_block` on `phantom.act()`; **omit** `callback` when the next node is the end |
| format/code/utility → next | a direct `next_block(container=container)` before `return` |
| decision → branch | inside `if found_match_1:` call the branch block(s), then `return` |
| join | `advanced.join` on the node; in code, gate with `phantom.completed(...)` |

Block function name == VPE node `data.functionName` == the `name=` passed to the API. If these three
ever disagree, the playbook renders one graph and executes another.

## Canonical block bodies

Action with datapath parameters (the common case):

```python
container_artifact_data = phantom.collect2(
    container=container, datapath=["artifact:*.cef.requestURL", "artifact:*.id"])

parameters = []
for item in container_artifact_data:
    if item[0] is not None:
        parameters.append({"url": item[0], "context": {"artifact_id": item[1]}})

if parameters:
    phantom.act("url reputation", parameters=parameters, name="url_reputation_1",
                assets=["virustotal"], callback=decision_1)
```

Action with literal parameters builds the dicts directly, with no `collect2` and no `context`.

Decision:

```python
found_match_1 = phantom.decision(
    container=container, logical_operator="and",
    conditions=[["url_reputation_1:action_result.summary.malicious", ">", 2]],
    conditions_dps=[["url_reputation_1:action_result.summary.malicious", ">", 2]],
    name="decision_1:condition_1", delimiter=",")

if found_match_1:
    format_1(action=action, success=success, container=container, results=results, handle=handle)
    return
return
```

Note `name="decision_1:condition_1"` — decision blocks name each condition branch.

Format:

```python
template = """URL {0} was flagged by {1} engines."""
parameters = ["url_reputation_1:action_result.parameter.url",
              "url_reputation_1:action_result.summary.malicious"]
phantom.format(container=container, template=template, parameters=parameters,
               name="format_1", drop_none=True)
add_note_1(container=container)
```

In `automation` and `data` playbooks there is **no native "add note" block** (ES-type playbooks use the
`add finding or investigation note` action; see `enterprise-security.md`). Notes come from a code block that reads the formatted text
and calls `phantom.add_note()`:

```python
format_data = phantom.collect2(container=container, datapath=["format_1:formatted_data"],
                               action_results=results)
content = format_data[0][0] if format_data and format_data[0][0] is not None else ""
success, message, note_id = phantom.add_note(
    container=container, note_type="general", title="URL reputation",
    content=content, note_format="markdown")
```

## Export archive

A playbook export is a gzipped TAR containing exactly two files:

```
<name>.py      # the generated module — derived from the graph; do not hand-edit an export
<name>.json    # the playbook object: metadata + graph
```

### `<name>.json` top level

Keys: `blockly`, `blockly_xml`, `category`, `coa`, `create_time`, `draft_mode`, `labels`, `tags`.

- `blockly` — a **boolean** flag meaning "built in the visual editor". Not the graph.
- `blockly_xml` — a parallel Blockly XML rendering. A desync risk if you mutate `coa.data` directly.
- `coa` — the playbook proper.
- `labels` — `["*"]` for all container labels, or specific ones; decides which events trigger it.
  ES-type playbooks carry `["es_soar_integration"]`.

### `coa`

Keys: `data`, `input_spec`, `output_spec`, `playbook_trigger`, `playbook_type`, `python_version`,
`schema`, `version`.

| Field | Values seen | Notes |
| --- | --- | --- |
| `playbook_type` | `automation`, `data` (input/sub-playbook), `es` (Enterprise Security) | selects the template |
| `playbook_trigger` | `artifact_created`, also `container_resolved` / label-based per the REST reference | |
| `python_version` | e.g. `3.13` on 8.5 | must match the platform |
| `schema` | e.g. `5.0.24` | platform-specific |
| `version` | e.g. `8.5.0.248` | the SOAR build that produced it |
| `input_spec` | `null` for automation; `[{"contains": ["ip"], "description": "", "name": "..."}]` for `data` | inputs of an input playbook |
| `output_spec` | `null` for automation; `[{"contains": [], "datapaths": [...], "deduplicate": false, "name": "..."}]` for `data` | outputs of an input playbook |

`python_version`, `schema` and `version` are tied to the SOAR build. Take them from a real export of
the **target** instance; do not copy them across majors.

### `coa.data` — the graph

Keys: `description`, `edges`, `hash`, `nodes`, `notes`.

`nodes` is a dict keyed by stringified integers. Every node has `{id, type, x, y, data, errors, warnings}`.

```json
{"data": {"advanced": {"join": []}, "functionName": "on_start", "id": "0", "type": "start"},
 "errors": {}, "id": "0", "type": "start", "warnings": {}, "x": 1000, "y": 420}
```

An action node's `data` carries: `action` (`"url reputation"`), `actionType` (`"investigate"`),
`connector` (`"VirusTotal v3"`), `connectorConfigs` (`["virustotal"]`), `connectorId` (asset UUID),
`connectorVersion`, `functionId`, `functionName`, `parameters`
(`{"url": "artifact:*.cef.requestURL"}`), `requiredParameters`
(`[{"data_type": "string", "field": "url"}]`), `tab` (`"byConnector"`), `advanced.join`, `loop`, `type`.

An Enterprise Security action node has the same shape with `type: "enterpriseSecurity"`,
`connector: "Enterprise Security"` and `connectorConfigs: ["builtin_mc_connector"]`. See
`templates/es_playbook_template.json`.

`edges` is a list:

```json
{"id": "port_2_to_port_3", "sourceNode": "2", "sourcePort": "2_out",
 "targetNode": "3", "targetPort": "3_in"}
```

`coa.data.hash` is a 40-hex digest over the graph (nodes + edges — two exports differing only in
`playbook_type` share a hash). The exact algorithm is not documented and is not reproduced by the
obvious sha1 serializations, so **do not hand-assemble a graph and expect the hash to validate**.

### Practical consequence

Generating `coa.data` by hand is reverse-engineering, not an API: node schemas differ per block type
and per version, `blockly_xml` and `hash` can desync, and `connectorId` must be a real asset UUID
from the target instance.

Two safe routes:

1. **Export, edit, re-import.** Export a playbook from the target SOAR that already contains the
   block types you need, use it as the structural ground truth, change what you must, re-import, then
   confirm the import validated (`passed_validation`) and the node/edge counts are what you expect.
2. **Write the `.py` and let the VPE/engine own the graph.** Fine when the playbook does not need to
   be visually editable.

Either way, **verify by importing and running**, not by inspecting JSON.
