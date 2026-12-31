# Playbook automation API

Source: Splunk SOAR *Python Playbook API Reference* (on-prem 6.4.x–8.6, Cloud). The
flow-control, format, filter, prompt, playbook and custom-list signatures were checked against the 8.6
reference. Check anything else against the docs for the target version before use — the API surface grows between majors.

All of it is reached through `import phantom.rules as phantom`.

---

## Flow control

### `phantom.act()`

```python
phantom.act(action, parameters=[], assets=None, tags=None,
            callback=None, reviewer=None, handle=None,
            start_time=None, name=None, asset_type=None,
            app=None)
```

| Parameter | Notes |
| --- | --- |
| `action` | The action name as the app declares it, e.g. `"block ip"`, `"file reputation"`. |
| `parameters` | List of dicts; keys are specific to the action. One dict = one action run. |
| `assets` | List of asset names/IDs. **If omitted the action runs on every asset that supports it** — usually not what you want. |
| `tags` | Asset tags; when both `tags` and `assets` are given, only assets carrying the tag run. |
| `callback` | Called when the action completes, **whether it succeeded or failed**. |
| `reviewer` | Username, email or group that must approve before the action runs. Approval by any one member of a group suffices. SLA escalation settings bound the hold. |
| `handle` | Arbitrary Python object passed through to the callback. **Max 4 KB** — use `save_object()` above that. |
| `start_time` | Schedule the action for later instead of running it now. |
| `name` | Block name; the prefix for every downstream datapath. Must be unique across all block names. |
| `asset_type`, `app` | Narrow which app/asset type provides the action when several do. The latest installed app wins by default. |

Callable from `on_start()` or from any `phantom.act()` callback. **Not** callable from a custom
function. Multiple calls inside one function execute **in parallel**. Actions on assets with primary
approvers or a `reviewer` wait for approval.

Callback signature:

```python
def my_cb(action=None, success=None, container=None, results=None, handle=None):
    ...
```

- `action` — `{"action_run_id": 205, "action": "whois ip", "action_name": "whois ip", "name": "my_whois_ip_action"}`.
  The `action` field supersedes `action_name`.
- `success` — `False` only when the action failed on **all** assets **and** all parameters. Partial
  failure still reports `True`, so inspect results with `phantom.parse_errors()` /
  `phantom.parse_success()` rather than trusting the flag.
- `container` — the container dict.
- `results` — the action results list; feed it to `collect2(action_results=results, ...)`.
- `handle` — whatever you passed in.

### `phantom.custom_function()`

```python
phantom.custom_function(custom_function=None, parameters=None, callback=None, name=None)
```

Identifier format is `<repository>/<name>` (`local/make_upper`) or `<repository>/drafts/<name>`
(`local/drafts/first_ten`). A bare name without a repository is invalid.

Callback receives `custom_function=`, `success=`, `container=`, `results=`, `handle=`. `success` is
`True` unless the function raised an uncaught exception. Results shape:

```python
[{"custom_function_name": "to_upper",
  "custom_function_results": [{"data": {"upper": "HELLO"}, "parameter": {"value": "hello"}}],
  "custom_function_run_id": 14, "message": "", "name": "to_upper_1", "status": "success"}]
```

`custom_function_results` has the same length as the `parameters` list you passed.
Not callable from inside a custom function.

### `phantom.playbook()`

```python
phantom.playbook(playbook=None, container=None, handle=None, show_debug=False, callback=None,
                 inherit_scope=True, inputs=None, name=None)
```

Runs a child playbook (`"repo/name"`) and returns its `playbook_run_id`. `name` is required when
`callback` is set; without a callback the parent does not wait. `inputs` takes resolved,
JSON-serializable values, so read datapaths with `collect2()` first. Input-type playbooks accept `inputs`; automation playbooks do not.
Not callable from inside a custom function.

### `phantom.completed()`

```python
phantom.completed(action_names=None, playbook_names=None, custom_function_names=None, trace=False)
```

Returns whether the named blocks have finished — the join primitive when several branches converge.

### `phantom.discontinue()`

```python
phantom.discontinue()
```

Stops the current playbook run. Use it for an explicit "nothing to do here" exit.

---

## Branching and data shaping

### `phantom.decision()`

```python
phantom.decision(container=None, action_results=None, conditions=[], conditions_dps=[],
                 logical_operator='or', scope='new', filtered_artifacts=[], filtered_results=[],
                 limit=100, name=None, trace=False, case_sensitive=True, delimiter=",", auto=True)
```

Returns a truthy match. Conditions are `[datapath, operator, value]` triples. Numeric comparison
values are unquoted, strings quoted. The VPE emits `conditions` and `conditions_dps` with identical
content — keep them in sync.

### `phantom.condition()`

```python
phantom.condition(container=None, action_results=None, conditions=[], conditions_dps=[],
                  logical_operator='or', scope='new', filtered_artifacts=[], filtered_results=[],
                  limit=100, name=None, trace=False, case_sensitive=True, delimiter=",", auto=True)
```

The filter primitive: returns two lists, matching artifact IDs and matching action results, which you then
pass as `filtered_results=` / `filter_artifacts=` to `collect2()`.

### `phantom.format()`

```python
phantom.format(container=None, template=None, parameters=None, scope='new', name=None,
               trace=False, separator=None, drop_none=False)
```

Renders `{0}`, `{1}`, … from the datapaths in `parameters` into `template`. Retrieve the rendered
text downstream with `phantom.get_format_data(name="format_1")` or the datapath
`format_1:formatted_data`.

### `phantom.render_template()`

```python
phantom.render_template(template, context)
```

Django template rendering, for richer output than `format()`.

### `phantom.prompt()` / `phantom.prompt2()`

```python
phantom.prompt(user=None, message='', respond_in_mins=30, callback=None, name=None, options=None,
               parameters=None, container=None, scope='new', trace=False, separator=None,
               drop_none=False)
phantom.prompt2(user=None, role="Automation", message='', respond_in_mins=30, response_types=None,
                callback=None, name=None, parameters=None, container=None, scope='new',
                trace=False, separator=None, drop_none=False)
```

`prompt` takes `options`; `prompt2` takes `response_types` and addresses roles through `role=`. Both
need `container=`. On timeout the callback receives `success=False`.

Asks a human and resumes in the callback. `prompt2` is the newer form and what the VPE emits; use it
for approval gates on destructive actions, with an explicit timeout and a safe default path for the
timeout branch.

### `phantom.task()`

```python
phantom.task(user=None, message=None, respond_in_mins=0, callback=None, name=None)
```

Assigns a work item without blocking on a structured answer.

---

## Reading data

### `phantom.collect2()` — the one to use

```python
phantom.collect2(container=None, action_results=None, action_name=None, datapath=None,
                 filter_artifacts=None, tags=None, scope='new', limit=100, trace=False)
```

`datapath` is a **list** of datapath strings; the return value is a list of rows, one per matched
item, with one column per requested datapath — so request the correlating `artifact:*.id` alongside
the value you need:

```python
rows = phantom.collect2(container=container, datapath=["artifact:*.cef.requestURL", "artifact:*.id"])
# [["http://evil.example", 7], ["http://other.example", 8]]
```

Missing values come back as `None`, so test `row[0] is not None` before using it.
`scope='new'` (the default) limits collection to artifacts new to this run; `'all'` takes everything.

**Literals are not interpreted as literals by `collect2`** — a bare string is read as a *result
header* (a top-level key of the result object). `phantom.condition()` does treat literals as
literals. Prefix with the block name (`geolocate_ip_1:action_result.parameter.ip`) to remove the
ambiguity. Supported from within a custom function.

### `phantom.collect()` (legacy)

```python
phantom.collect(container, datapath, scope='new', limit=100, none_if_first=False)
```

Kept for older playbooks; `collect2` supersedes it.

### Result helpers

| API | Purpose |
| --- | --- |
| `phantom.collect_from_contains(container=None, action_results=None, contains=None, ...)` | Collect by CEF *contains* type (`"ip"`, `"hash"`, `"url"`) instead of field name |
| `phantom.get_action_results(action=None, ...)` | Fetch results synchronously by action run |
| `phantom.get_custom_function_results(custom_function_run_id)` | Same for a custom function run |
| `phantom.get_format_data(name=None)` | The rendered text of a `format()` block |
| `phantom.get_filtered_data(name=None)` | The output of a `condition()`/filter block |
| `phantom.get_summary()` | JSON summary of every action result in the run — handy in `on_finish()` |
| `phantom.parse_errors(r)` / `print_errors(r)` / `parse_success(r)` / `parse_results(r)` | Flatten results into readable per-asset, per-parameter errors and successes |
| `phantom.get_apps(action, asset, app_type)` / `phantom.get_assets(action=None, tags=None, types=None)` | Discover what is installed and configured at runtime |
| `phantom.get_container(id)` / `phantom.get_current_container_id_()` / `phantom.get_raw_data(container)` | Container access |
| `phantom.get_playbook_info()` | Metadata about the running playbook |

---

## Changing the container

All of these are supported from within a custom function.

```python
phantom.set_severity(container, severity)                       # severity is a name: "high"
phantom.add_tags(container=None, tags=None, trace=False)        # -> (success, message)
phantom.add_note(container=None, note_type=None, note_format="markdown", trace=False,
                 title=..., content=...)                        # -> (success, message, note_id)
phantom.update(container, update_dict)                          # -> (success, message)
phantom.promote(container=None, template=None, trace=False)     # container -> case
phantom.close(container)                                        # status -> Resolved
```

- `add_note` with `note_type="artifact"` or `"task"` also needs `artifact_id=` / `task_id=`.
  `note_format` is `"markdown"` or `"HTML"`; only a limited subset of each renders.
- `update` takes a plain dict: `{"label": "email", "sensitivity": "red"}`. To append a tag without
  clobbering, read first: `tags = phantom.get_container(container['id'])['tags']`, append, then update.
- `promote` without a `template` uses the default case template, and errors if none is set.

---

## Persisting data

```python
phantom.save_object(key=None, value=None, container_id=None, auto_delete=False,
                    playbook_name=None, repo_name=None)
phantom.get_object(key=None, clear_data=False, container_id=None,
                   playbook_name=None, repo_name=None)
```

Only `json.dump`-serializable values. `auto_delete=True` (requires `container_id`) drops the data
when the container closes. `get_object`'s `key` accepts Postgres `LIKE` patterns (`%`, `_`).
Neither is callable from a custom function.

`phantom.save_data(value)` / `phantom.get_data(key, clear_data=True)` are the older pair —
`save_data` is deprecated in favour of `save_object`.

## Custom lists

```python
phantom.add_list(list_name=None, values=None)                   # append a row, creating the list
phantom.get_list(list_name=None, values=None, column_index=-1, trace=False)
phantom.set_list(list_name=None, values=None)                   # replace contents; list of lists
phantom.delete_from_list(list_name, value, column=None, remove_all=False, remove_row=False)
```

`get_list` returns `(success, message, rows)`; the others return `(success, message)`.

Custom lists are lists of lists of strings, editable by analysts in the UI under *Home > Custom
Lists*. This is the right home for allowlists, VIP users, and tunable thresholds — not literals in
the playbook.

## Logging

```python
phantom.debug(message)
phantom.error(message)
```

Visible in the debug console when logging is enabled for the run.

**Mutation caveat:** `debug` and `error` encode their arguments to UTF-8 and, for lists and dicts,
decode unicode strings *in place at any nesting level* — so logging an object can mutate it. Pass a
`copy.deepcopy()` when the object is used afterwards.
