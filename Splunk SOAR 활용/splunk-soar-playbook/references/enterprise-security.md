# Playbooks for Splunk Enterprise Security (ES type)

Read this when the playbook acts on an ES **finding** or **investigation** (ES 8.x paired with SOAR),
or when you are asked about "Mission Control" playbooks, the older name for the same integration.

Each fact here is tagged by where it came from:

- **[engine]** read from the SOAR 8.8.1 engine source
- **[observed]** seen in playbooks exported by Splunk or by a community author
- **[docs]** stated in Splunk's documentation
- **[tested]** run on a SOAR 8.8.1.2 that was **not** paired, with a stand-in for the ES connector

Nothing here was run against a real paired ES. Confirm action parameters on the target (next section).

## Resolve these on the target first

The Enterprise Security connector is **not** in the SOAR installer. SOAR downloads it from ES once the
two are paired, so its actions and parameters depend on the customer's ES version.

`$SOAR_ADMIN` is an administrator's username; `curl` then asks for the password. The default *Automation*
role can run playbooks but may not read apps or import playbooks. **[tested]**

```bash
# The app and its ID. An empty result means SOAR is not paired yet, or the connector did not sync.
curl -k -u "$SOAR_ADMIN" \
  "https://$SOAR_HOST/rest/app?_filter_name__icontains=\"enterprise\""

# Its actions, with parameters and output datapaths
curl -k -u "$SOAR_ADMIN" \
  "https://$SOAR_HOST/rest/app_action?_filter_app=<id>&page_size=0"
```

Also ask the user for the ES **status**, **urgency** and **disposition** names. They are configurable,
and an update that uses a name ES does not know will not do what you want.

## Choose the playbook type

| Goal | `playbook_type` | `labels` |
| --- | --- | --- |
| Act on a finding or investigation | `es` | `["es_soar_integration"]` |
| Reusable step called by other playbooks | `data` (input) | `["*"]` |
| Act on a SOAR container, no ES involved | `automation` | your event label |

ES type behaves differently from `automation`: **[docs]**

- It is offered only when SOAR is paired with ES.
- It cannot be marked *Active*. It runs from the finding's or investigation's *Automation* tab, from
  an ES automation rule, from a response plan task, from the debugger, or as a sub-playbook.
- It runs only on items labelled `es_soar_integration`. The label is reserved: you cannot create it by
  hand on an unpaired SOAR. **[tested]**
- A normal local SOAR user cannot run it, not even an administrator. Use the Splunk (ES) account, or an
  *Automation* user's token for REST. Otherwise `playbook_run` answers 401 "Cannot run es type
  playbook if user type normal...". **[tested]**
- ES automation rules accept only ES-type playbooks, and one detection can belong to only one rule.

## Reading the finding: `finding:`

`finding:X` is an alias. The engine rewrites it to `container:data.X`, so it works wherever a
container datapath works: `collect2`, `decision`, `condition`, `format`, `prompt2`. **[engine]**
Do not write `finding:data.X`; that becomes `container:data.data.X`.

| Datapath **[observed]** | Use |
| --- | --- |
| `finding:id` | the ID to pass to nearly every ES action |
| `finding:finding_id`, `finding:investigation_id` | the same idea, when you must tell the two apart |
| `finding:name`, `finding:description` | title and description |
| `finding:status`, `finding:urgency`, `finding:owner`, `finding:sensitivity`, `finding:disposition` | triage fields |
| `finding:custom_fields.<name>` | custom fields on the investigation |
| `finding:consolidated_findings.<field>` | fields of the underlying finding: `rule_title`, `source`, `_raw`, `dest`, `url`, `risk_object_identity`, `risk_object_type`, and whatever else the detection outputs |

The fields under `consolidated_findings` come from the detection's search, so read a real finding
before using one.

### What you actually get back **[tested]**

| Case | Result |
| --- | --- |
| Field missing, or datapath misspelled | `collect2` returns `[[None]]`: one row, no error. `if finding_data:` is therefore always true; test the value |
| Same, in `phantom.format()` | the text `None`; pass `drop_none=True` to leave it out |
| Plain list, `"dest": ["h1", "h2"]` | **one** row holding the whole list, `[[["h1", "h2"]]]`. Expand it yourself; `dest.*` returns `None` |
| List of objects, `finding:notes.*.title` | one row per object, `[["n1"], ["n2"]]` |
| `decision` with `==` on text | case-sensitive: `high` does not match `High` |
| `decision` with `==` on a list | always false, with an error in the log; use `in` |

A field that is a string on one finding can be a list on a grouped finding. Handle both:

```python
raw = phantom.collect2(container=container, datapath=["finding:consolidated_findings.dest"])[0][0]
hosts = raw if isinstance(raw, list) else [raw]
hosts = sorted({h for h in hosts if h})
```

### Stale data

- Inside one block `finding:` does not change. The next block re-reads SOAR's copy. **[tested]**
- That copy still has to be synced from ES. After your playbook, or an analyst answering a prompt,
  changes the finding, run `refresh finding or investigation` and read its action result.
- After `phantom.update(container, ...)`, every `finding:` path returns `None` for the rest of that
  block, because the call drops the finding data from `container`. Read first, then update. **[tested]**

### ID formats

| Looks like | What it is |
| --- | --- |
| `<GUID>@@notable@@<hash>` | finding reference ID |
| `<GUID>` | investigation ID |
| `ES-00009` | display ID, for people; do not pass it to actions |

## Writing to ES: the Enterprise Security actions

They are ordinary `phantom.act()` calls with a fixed asset name:

```python
finding_data = phantom.collect2(container=container, datapath=["finding:id"])

parameters = []
for item in finding_data:
    if item[0] is not None:
        parameters.append({"id": item[0], "title": "Triage", "content": content})

if parameters:
    phantom.act("add finding or investigation note", parameters=parameters,
                name="add_triage_note", assets=["builtin_mc_connector"], callback=next_block)
```

In a paired SOAR, use these actions for anything the ES analyst must see. In the engine source,
`phantom.set_status()` and `phantom.update()` accept an ES investigation GUID but only look up and
update the **SOAR container** behind it. **[engine]** Whether that change reaches ES was not verified,
so do not rely on `phantom.add_note()`, `set_status()` or `set_severity()` to update ES.

### Actions seen in real playbooks **[observed]**

Required parameters are what the exports declare. "Others seen" is not a complete list.

| Action | Required | Others seen |
| --- | --- | --- |
| `add finding or investigation note` | `id`, `content` (older connectors also `title`) | `title`, `files` |
| `update finding or investigation` | `id` | `status`, `owner`, `urgency`, `disposition`, `description`, `name`, `incident_note: {title, content}` |
| `get finding or investigation` | `id` | `finding_time`, `map_consolidated_findings` |
| `refresh finding or investigation` | `id` | |
| `get finding by id` | `id` | `earliest`, `latest` |
| `set custom fields` | **`incident_id`** (not `id`), `pairs: [{name, value}]` | |
| `list investigations` | none | `status`, `investigation_search_term` |
| `start investigations` | `name` (newer connectors also `inherit_fields`) | `finding_ids`, `status`, `owner`, `urgency`, `sensitivity`, `disposition`, `description`, `investigation_type`, `findings_data` |
| `add finding to investigation` | `id`, `inherit_fields` | `incident_ids` |
| `get notes in finding or investigation` | `id` | |
| `create risk modifier of a risk entity` | `entity` | `entity_type`, `risk_modifier` |
| `create event` | `id`, `pairs` | |
| `get events` | `id` | |
| `add investigation file` | `id`, `data`, `file_name`, `source_type` | |
| `add response plan` | `id`, `response_template_id` | |
| `get phase id` | `id`, `phase_name`, `response_template_name` | |
| `get task id` | `id`, `task_name`, `phase_name`, `response_template_name` | |
| `add task note` | `id`, `title`, `content`, `phase_id`, `response_plan_id`, `task_id` | |
| `update task in current phase` | `id`, `task_id` | `status`, `name`, `order`, `owner` |

Output datapaths used downstream **[observed]**:

| Action | Path after `<block>:action_result.` |
| --- | --- |
| `refresh finding or investigation` | `data.*.data.owner`, `.status`, `.urgency`, `.investigation_id` (note the second `data`) |
| `get finding or investigation` | `data.*.investigation_id`, `.name`, `.consolidated_findings.*`, `.response_plans.*.id` |
| `list investigations` | `data.*.investigation_id`, `data.*.name` |
| `start investigations`, `add finding to investigation` | `data.*.id` |
| `get phase id` / `get task id` | `data.*.phase_id` / `data.*.task_id` |
| `get notes in finding or investigation` | `data.*.items` |

Splunk documents more actions than these (delete and sync of files, phases, events, task files and
notes). Look their parameters up on the target; do not guess them from the names.

## Patterns

### Triage with an analyst decision

```
on_start
  -> update finding: status "In Progress"
  -> enrichment A and enrichment B in parallel -> join (phantom.completed)
  -> decision
       malicious -> prompt2 to the finding owner
                      answered  -> containment -> update finding: disposition, note
                      timed out -> note "no answer", no containment
       else      -> update finding: note with the evidence
```

Give the timeout its own branch by testing `<prompt>:action_result.status != "success"`.

### Find or create an investigation

1. `list investigations`, filtered by `status` and `investigation_search_term`.
2. Decide on `list_investigations_1:action_result.data.*.investigation_id == None`.
3. None: `start investigations` with `finding_ids`. Otherwise: `add finding to investigation`.
4. Join, then write the note.

Two findings arriving together can both see "none" and open two investigations. If duplicates matter,
let one ES automation rule do the grouping, or re-check after creating.

### Complete a response plan task

`get finding or investigation` (response plan ID) -> `get phase id` -> `get task id` ->
`add task note` with the evidence -> `update task in current phase` with `status: "Ended"`.
Phase, task and template names must match the response plan exactly.

### Keep an external ticket number

`create ticket` -> `set custom fields` with `incident_id: finding:id` and
`pairs: [{"name": "snow_incident", "value": <ticket number>}]`. Later playbooks read
`finding:custom_fields.snow_incident`. Splunk's `ServiceNow_Create_Incident_Es` playbook does this.

## Traps

- **Do not save an ES playbook in the editor of an unpaired SOAR.** There the editor does not treat
  `finding:` as a datapath and rewrites the code to pass the literal text `"finding:id"` to the
  action. On save it looks fine and it validates. Importing over REST does not do this,
  and neither did saving with the editor's ES switch forced on, as pairing does. The validator reports
  the damage as `W020`. **[tested]**
- **A green run proves nothing.** The run status is `success` even when an ES action failed, and even
  when the finding was empty and nothing was called. Check `success` in the callback, or the action
  run's own status. **[tested]**
- **N x M calls.** With inputs from two blocks, the visual editor nests one loop per block. Three
  results and two rows give six notes. Collapse lists to one string with `phantom.format()` first.
- **`id` versus `incident_id`.** `set custom fields` alone keeps the old name.
- **Empty strings in an update.** Exports send `"description": ""` for untouched fields. Whether ES
  clears the field or ignores it was not verified, so leave out what you do not mean to change.
- **Loops between rules and playbooks.** A playbook that creates findings can trigger the rule that
  runs it. Exclude its own findings from the detection or the rule.

## Running and debugging

1. Save the playbook (ES type, not Active). **[docs]**
2. Start with `templates/es_playbook_template.py` and `.json`: it only adds one note. Import it after
   pairing:

```bash
python3 scripts/pack_playbook.py pack templates/es_playbook_template.py \
  templates/es_playbook_template.json -o es.b64
printf '{"scm": "local", "force": true, "playbook": "%s"}' "$(tr -d '\n' < es.b64)" > es.json
curl -k -u "$SOAR_ADMIN" "https://$SOAR_HOST/rest/import_playbook" -d @es.json
```

3. Run it from a test finding's *Automation* tab, or from the debugger against that finding, signed in
   to SOAR with the Splunk account ES uses. **[docs]**
4. Check the result **in ES**: the note is there, the status changed.
5. Attach the automation rule last, scoped to one detection.

## Converting old Mission Control playbooks

Mapping from the migration in the SOAR 8.8.1 visual editor. **[engine]**

| Old action | Current action |
| --- | --- |
| `get incident` | `get finding or investigation` |
| `update incidents` | `update finding or investigation` |
| `create incidents` | `start investigations` |
| `add incident note` / `update incident note` / `delete incident note` | `add` / `update` / `delete finding or investigation note` |
| `get notes in incident` | `get notes in finding or investigation` |
| `add incident file` | `add investigation file` |
| `get files in incident` / `delete incident file` | `list file attachments` / `delete file attachments` |
| `create events` / `update events` | `create event` / `update event` |
| `get tasks` / `add task` / `update task` | `get investigation tasks` / `add task to current phase` / `update task in current phase` |
| `get phase` / `set phase` | `get current phase` / `set current phase` |
| `get response templates` | `get response plans` |
| `set summary fields` / `remove summary fields` | `set custom fields` / `remove custom fields` |

Renamed parameters:

| Action | Old | New |
| --- | --- | --- |
| `update finding or investigation` | `incident_id`, `assignee`, `incident_type` | `id`, `owner`, `investigation_type` |
| `start investigations` | `assignee`, `incident_type` | `owner`, `investigation_type` |
| `create event` | `incident_id` | `id` |
| `update event` | `incident_id`, `event_id` | `id`, `mc_event_id` |

Old playbooks also read the ID from `container:external_id`; use `finding:id` instead.

## Examples to read

- <https://github.com/phantomcyber/playbooks> (Apache-2.0): `ServiceNow_Create_Incident_Es`,
  `ServiceNow_Update_Incident_Notes`. The `Mission_Control_*` ones use the old action names.
- <https://github.com/splunk/edu-soar-labs>: Splunk's training solutions for SOAR 8.5. The repository
  has no license file, so learn from them but do not copy code into a deliverable.
