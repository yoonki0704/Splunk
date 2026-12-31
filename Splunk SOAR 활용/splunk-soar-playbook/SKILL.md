---
name: splunk-soar-playbook
description: "Author, review, and ship Splunk SOAR (Phantom) playbooks — Python playbook API code that stays editable in the Visual Playbook Editor, custom functions, datapaths, REST import/run, and Enterprise Security (ES) finding/investigation playbooks. WHEN: \"Splunk SOAR\", \"SOAR playbook\", \"Phantom playbook\", \"phantom.act\", \"phantom.rules\", \"VPE\", \"custom function\", \"SOAR container/artifact/CEF\", \"playbook_run\", \"Enterprise Security playbook\", \"ES finding/investigation automation\", \"Mission Control playbook\", \"builtin_mc_connector\"."
---

# Splunk SOAR Playbook Development

Build playbooks that **run correctly** and **stay editable in the Visual Playbook Editor (VPE)**.
A playbook is a Python module executed by the SOAR automation engine against a *container*
(an event or case) and its *artifacts* (the normalized CEF data attached to it).

Two things make SOAR playbooks unlike ordinary Python, and most mistakes come from ignoring them:

1. **The engine, not the interpreter, controls the flow.** `phantom.act()`, `phantom.custom_function()`
   and `phantom.playbook()` return immediately and the engine calls your `callback=` later. Code
   written after those calls runs *before* the action finishes.
2. **Data is addressed by datapath strings, not by Python attribute access.** You reach artifact
   fields and action results through `phantom.collect2()` / `phantom.decision()` datapaths such as
   `artifact:*.cef.sourceAddress` or `url_reputation_1:action_result.summary.malicious`.

## Before writing any code

Never invent a connector, an action name, an asset or an output datapath — a hallucinated one fails
only at runtime, in production. Resolve each of these first:

| Unknown | How to resolve |
| --- | --- |
| Which app/connector provides the action | SOAR UI *Apps*, or `GET /rest/app?_filter_name__icontains="..."`; a SOAR MCP server's `list_apps` |
| The exact action name (`"url reputation"`, not `"url_reputation"`) | The app's documentation page in SOAR, or `GET /rest/app_action?_filter_app=<id>` |
| The asset name to pass in `assets=[...]` | SOAR UI *Assets*, or `GET /rest/asset`; `phantom.get_assets(action=...)` from inside a playbook |
| The output datapath (e.g. the malicious count) | Run the action once on a test container and read the result JSON, or the app's *action result* schema in the UI |
| The CEF field the ingest actually populates | Inspect a real artifact: `GET /rest/container/<id>/artifacts` |

If the required connector or asset does not exist, **stop and say so**. Do not silently substitute a
different vendor's app.

Also confirm, because the answers change the generated code: SOAR **on-prem vs Cloud**, the
**version** (6.x, 7.x, 8.x — it fixes the `python_version`/`schema` in an export), the **repository**
the playbook lands in (`local/...`), the **playbook type** (`automation`, input/`data`, or `es`), and
whether destructive actions need an **approval gate**.

**If the playbook acts on a Splunk Enterprise Security finding or investigation, read
`references/enterprise-security.md` before anything else.** ES playbooks are a separate type: they
read `finding:` datapaths instead of `artifact:*.cef.`, write back through the Enterprise Security
connector (`assets=["builtin_mc_connector"]`) instead of the container APIs, and cannot be set Active.
Start from `templates/es_playbook_template.py`.

## Writing the playbook

Start from `templates/playbook_template.py`. It is the VPE-compatible shape: one decorated function
per block, edges realized as `callback=` or direct calls.

Non-negotiables:

- `import phantom.rules as phantom`; define `on_start(container)` and `on_finish(container, summary)`.
- **No module-level globals for state.** The engine does not preserve them across callbacks. Pass
  state with the `handle=` parameter of `phantom.act()` (serialized, **4 KB limit**) or
  `phantom.save_object()` / `phantom.get_object()` for anything larger or cross-run.
- Give every block a unique `name=` (`name="url_reputation_1"`). Downstream datapaths are built from
  that name, and it must be unique across *all* block names in the playbook, not just actions.
- Build `parameters` as a list of dicts and **guard the call**: `if parameters: phantom.act(...)`.
  Calling an action with an empty parameter list produces a confusing no-op run.
- Carry `"context": {"artifact_id": <id>}` in each parameter dict when the input came from an
  artifact. That is what lets `<action_name>:artifact:*.cef.<field>` correlate results back.
- Several `phantom.act()` calls in the *same* function run **in parallel**; to serialize, call the
  next action from the previous one's callback. Use `phantom.completed(...)` or a join when a block
  must wait for several upstream branches.
- `phantom.act()`, `phantom.custom_function()` and `phantom.playbook()` are **not** callable from
  inside a custom function. Custom functions are pure-ish data transforms.
- Log with `phantom.debug()` / `phantom.error()`, never `print()`. Never `time.sleep()` — use
  `start_time=` on `phantom.act()` or a scheduled playbook.
- Never hardcode credentials, tokens or hostnames. Credentials belong in the asset configuration;
  allowlists and thresholds belong in custom lists (`phantom.get_list()`).

Then validate before you ship:

```bash
python3 scripts/validate_playbook.py path/to/playbook.py          # warnings allowed
python3 scripts/validate_playbook.py path/to/playbook.py --strict # warnings are errors
```

The validator is static only. It catches missing entry points, bad callback signatures, globals
used as state, missing `name=`, unguarded `parameters`, unreachable blocks, `print`/`sleep`,
suspicious datapaths, and old or incomplete Enterprise Security action calls. It cannot tell you whether an action name or datapath really exists.

## Shipping and testing

Import over REST rather than pasting into the UI when you want a repeatable flow:
`POST /rest/import_playbook` with a base64-encoded gzipped TAR holding `<name>.py` + `<name>.json`
(`scripts/pack_playbook.py` builds and verifies that bundle), then run it with
`POST /rest/playbook_run` against a throwaway container and poll `GET /rest/playbook_run/<id>`.
Details and auth in `references/rest-api.md`.

Always prove the effect, not just the status. `status: "success"` means the engine finished, not
that the playbook did its job — assert the container's severity, note, tag or ticket actually changed.

Test on a container you created (`POST /rest/container` with `label` matching the playbook's label,
then `POST /rest/artifact`). Never test against a real case.

## References

Read these only when the task needs them.

| File | Contents |
| --- | --- |
| `references/playbook-api.md` | Signatures: `act`, `decision`, `condition`, `format`, `prompt`/`prompt2`, `task`, `playbook`, `custom_function`, `collect`/`collect2`, container APIs, custom lists, object store |
| `references/datapaths.md` | Datapath grammar, the full classification table, and what each API accepts |
| `references/vpe-and-export-format.md` | Block-function shape, `@phantom.playbook_block()`, and the exported `.py` + `.json` (`coa`) structure |
| `references/rest-api.md` | Auth, playbook import/export, running playbooks, containers, artifacts, action runs |
| `references/enterprise-security.md` | ES-type playbooks: `finding:` datapaths, Enterprise Security actions and parameters, investigation and response plan patterns, converting Mission Control playbooks |
| `references/patterns.md` | Worked patterns: IOC enrichment, phishing triage, containment with approval, child playbooks, loops |
| `references/review-checklist.md` | Pre-merge review checklist for SOC-grade playbooks |

Templates: `templates/playbook_template.py`, `templates/es_playbook_template.py` (with an importable
`.json`), `templates/custom_function_template.py`.

## Talking to the user

Answer in the user's language. Keep connector names, action names and datapaths verbatim in
English — they are identifiers, and translating them breaks the playbook.
