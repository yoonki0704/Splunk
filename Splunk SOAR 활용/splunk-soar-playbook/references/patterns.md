# Playbook patterns

Each pattern below is a shape, not a drop-in: the action names, asset names and result datapaths are
placeholders that must be resolved against the target instance first.

## 1. IOC enrichment (fan-out, then decide)

The bread-and-butter playbook: collect indicators from the artifacts, enrich them in parallel, then
branch on the verdict.

```python
@phantom.playbook_block()
def on_start(container):
    url_reputation_1(container=container)
    ip_reputation_1(container=container)
    return
```

Two actions started from the same function run in parallel. If a later block needs both, gate it:

```python
@phantom.playbook_block()
def join_decision_1(action=None, success=None, container=None, results=None, handle=None, **kwargs):
    if not phantom.completed(action_names=["url_reputation_1", "ip_reputation_1"]):
        return
    decision_1(container=container, results=results)
    return
```

Deduplicate indicators before enriching — `set()` over the collected values — otherwise the same
hash gets five reputation lookups and burns the API quota.

## 2. Allowlist check before anything expensive or destructive

Keep the allowlist in a custom list so analysts can edit it without a code change.

```python
rows = phantom.collect2(container=container, datapath=["artifact:*.cef.sourceAddress", "artifact:*.id"])
ok, message, allow_rows = phantom.get_list(list_name="corp_allowlist_ips")
if not ok:
    phantom.error("allowlist unavailable, stopping: {}".format(message))
    phantom.discontinue()
    return
allowlist = {row[0] for row in allow_rows if row}

parameters = [{"ip": r[0], "context": {"artifact_id": r[1]}}
              for r in rows if r[0] is not None and r[0] not in allowlist]

if not parameters:
    phantom.debug("every address allowlisted; nothing to do")
    phantom.discontinue()
    return
```

## 3. Containment with an approval gate

Never wire a destructive action straight to a decision. Two options, and they compose:

```python
phantom.act("block ip", parameters=parameters, name="block_ip_1",
            assets=["firewall"], reviewer="soc-leads", callback=block_ip_1_cb)
```

`reviewer=` holds the action until a member of the group approves. For a richer gate with context
and a timeout branch, prompt first:

```python
phantom.prompt2(container=container, role="Incident Commander",
                message="Block {0} on the perimeter firewall? Reputation: {1}",
                respond_in_mins=30, name="approve_block_1",
                parameters=["artifact:*.cef.sourceAddress",
                            "ip_reputation_1:action_result.summary.malicious"],
                response_types=[{"prompt": "Block?", "options": {"type": "list",
                                 "choices": ["Yes", "No"]}}],
                callback=approve_block_1_cb)
```

In the callback, treat *timeout* and *no answer* as **do not block**. A prompt that times out must
never fall through into the containment branch.

Ask, per destructive action: is it reversible, who can undo it, and is the blast radius bounded if a
false positive triggers it on 200 artifacts at once?

## 4. Phishing triage

A typical chain, each step gated on the previous one's verdict:

1. `collect2` the email artifact — `emailHeaders`, `requestURL`, `fileHash`, `fromEmail`.
2. Detonate attachments (`"detonate file"`) and check URLs (`"url reputation"`) in parallel.
3. `phantom.decision` on the worst verdict across both.
4. Malicious → `phantom.set_severity(container, "high")`, `phantom.promote(container)` to a case,
   `"run query"` against the SIEM for other recipients, then an approval-gated
   `"delete email"` / `"block sender"`.
5. Benign → `phantom.add_note(...)` with the evidence and `phantom.close(container)`.

Record the reason for the verdict in a note either way. A closed container with no note is
unauditable.

## 5. Child playbooks for reuse

Factor shared logic (an enrichment pipeline, a notification fan-out) into an **input playbook**
(`playbook_type: data`) with declared `input_spec` / `output_spec`, then call it:

```python
phantom.playbook(playbook="local/enrich_ip", container=container, name="enrich_ip_1",
                 inputs={"ip": source_ips}, callback=next_block)
```

`source_ips` is a list already read with `collect2()`. Datapath strings are not resolved in `inputs`.

Automation playbooks take no `inputs` — only input-type playbooks do. Keep the parent responsible for
decisions and the child responsible for data gathering; a child that mutates containers is hard to
reuse.

## 6. Loops over results

The VPE's loop block, and `loop_state_json` in the block signature, exist for iterating an action
block over a list that exceeds one batch. Prefer building one `parameters` list and letting a single
`phantom.act()` fan out over it — the engine parallelizes per-parameter runs already. Reach for an
explicit loop only for pagination or rate-limit-driven batching, and always bound the iteration
count.

## 7. Scheduled / long-running work

`time.sleep()` blocks an engine worker and is never acceptable. For "check again in an hour", use
`start_time=` on `phantom.act()`, or a scheduled playbook on the container label, and persist the
state between runs with `phantom.save_object(key=..., container_id=container['id'], auto_delete=True)`.

## 8. Error handling

`success=True` only means the action did not fail on *every* asset and *every* parameter, so partial
failure looks like success:

```python
def my_cb(action=None, success=None, container=None, results=None, handle=None):
    if not success:
        phantom.error(f"{action.get('action')} failed: {phantom.parse_errors(results)}")
        error_path_1(container=container)
        return
    errors = phantom.parse_errors(results)
    if errors:
        phantom.debug(f"partial failure: {errors}")
    ...
```

Every branch needs a terminal path. A playbook that silently stops on an unhandled verdict looks
identical, in the run list, to one that succeeded.
