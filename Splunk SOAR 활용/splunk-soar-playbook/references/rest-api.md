# REST API — the parts a playbook author needs

Base URL is the SOAR host; every path below hangs off `/rest/`. HTTPS only.

## Authentication

Token auth (preferred for automation):

```bash
curl -k -H "ph-auth-token: $SOAR_TOKEN" "https://$SOAR_HOST/rest/container/1"
curl -k -u ":$SOAR_TOKEN" "https://$SOAR_HOST/rest/container/1"   # token as password, no username
```

Basic auth, needed for a few user-scoped operations such as deleting records:

```bash
curl -u "$USER:$PASS" "https://$SOAR_HOST/rest/container/1"
```

Get a token by creating an **Automation**-type user: *Administration > User Management > Users >
+ User*, type `Automation`, set *Allowed IPs* (`any` for unrestricted), assign a role (the built-in
`Automation` role is broad; make a narrower one for least privilege). The user's page then shows:

```json
{"ph-auth-token": "<TOKEN>", "server": "https://<SOAR_HOST>"}
```

The built-in `Automation` role runs playbooks, but on 8.8.1 it was refused for `/rest/app`,
`/rest/app_action` and `/rest/import_playbook`. Use an administrator or a role with those permissions.

The token is only valid from the Allowed IPs. Re-generating it invalidates the old one.

Store the token in a secret/env var, never in the playbook or in a committed file.

## Playbooks

### Import — `POST /rest/import_playbook`

| Field | Required | Description |
| --- | --- | --- |
| `playbook` | yes | base64-encoded, gzipped TAR of the playbook (`<name>.py` + `<name>.json`) |
| `scm` / `scm_id` | yes | repository name or ID the playbook is saved to |
| `force` | no | overwrite a playbook of the same name in that repository |

```json
{"success": true, "message": [true, "Playbook \"example_playbook\" imported"]}
```

`scripts/pack_playbook.py` in this skill builds and round-trip-verifies the bundle.

### Read / update — `GET|POST /rest/playbook/<id>`

Also useful: `GET /rest/playbook?_filter_name="my_playbook"` to resolve a name to an ID, and
`GET /rest/scm` to list repositories.

### Run — `POST /rest/playbook_run`

| Field | Required | Description |
| --- | --- | --- |
| `container_id` | yes | container to run against |
| `playbook_id` | yes | `"<repo>/<name>"` (e.g. `"local/file_analysis"`) or the numeric ID. ES-type playbooks: only a Splunk or Automation user may run them, on items labelled `es_soar_integration` |
| `scope` | no | `"new"`, `"all"`, or a list of artifact IDs |
| `run` | yes | `true` |
| `inputs` | no | JSON object of inputs — **only** for input-type (`data`) playbooks, not automation playbooks |

```bash
curl -k -H "ph-auth-token: $SOAR_TOKEN" "https://$SOAR_HOST/rest/playbook_run" -d '{
  "container_id": 42, "playbook_id": "local/file_analysis", "scope": "new", "run": true
}'
```

```json
{"playbook_run_id": "1", "received": true}
```

`received: true` only means the run was **queued**. It says nothing about whether the playbook works.

### Poll — `GET /rest/playbook_run/<id>`

`status` is `pending`, `running`, `success` or `failed`. Also returned: `container`, `playbook`,
`owner`, `start_time`, `update_time`, `message` (a JSON string with action-run detail; its shape is
explicitly unstable), `cancelled`, `test_mode`, `inputs`, `outputs` (always `null` for automation
playbooks).

Poll with a bounded number of attempts and a sleep, and treat "still `running` at timeout" as a
failure of the test, not a pass.

## Containers and artifacts — building a test fixture

```bash
# 1. container
curl -k -H "ph-auth-token: $SOAR_TOKEN" "https://$SOAR_HOST/rest/container" -d '{
  "name": "pb-test url reputation", "label": "events", "severity": "low",
  "sensitivity": "green", "status": "new"
}'
# -> {"id": 123, "success": true}

# 2. artifact carrying the CEF the playbook reads
curl -k -H "ph-auth-token: $SOAR_TOKEN" "https://$SOAR_HOST/rest/artifact" -d '{
  "container_id": 123, "name": "test artifact", "label": "artifact",
  "cef": {"requestURL": "http://evil.example"},
  "source_data_identifier": "pb-test-1", "run_automation": false
}'
```

`label` must be one of the labels configured on the instance **and** must match a label the playbook
is active on, or it will not trigger. `run_automation: false` stops active playbooks firing while you
set the fixture up; flip it to `true`, or call `/rest/playbook_run`, when you are ready.

Other endpoints worth knowing:

| Endpoint | Use |
| --- | --- |
| `GET /rest/container/<id>` | assert severity, status, tags after a run |
| `GET /rest/container/<id>/artifacts` | see what CEF fields really exist |
| `GET /rest/container/<id>/notes` | assert a note was written |
| `GET /rest/app?_filter_name__icontains="virustotal"` | find the connector |
| `GET /rest/asset` | find the asset name for `assets=[...]` |
| `GET /rest/action_run/<id>` and `GET /rest/app_run?_filter_action_run=<id>` | per-asset action output and debug logs |
| `POST /rest/action_run` | run a single action without a playbook — the fastest way to learn a result datapath |
| `GET /rest/decided_list` | inspect custom lists the playbook reads |

## Querying

Most collection endpoints accept `_filter_<field>`, `page`, `page_size`, `sort`, `order`,
`include_expensive`, `pretty`. Filter values use Django-style lookups: `__icontains`, `__in`, `__gt`.
String values need quoting inside the query string: `?_filter_name="exact name"`.

## Operational notes

- Self-signed certificates are common on-prem; `-k` / `verify=False` is a deliberate choice, so make
  it explicit and configurable rather than a hidden default.
- Writes are not idempotent. Re-POSTing a container creates a second container unless the
  `source_data_identifier` dedupes it.
- Clean up test containers when you are done, so the next run's assertions are not polluted.
