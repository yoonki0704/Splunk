# splunk-soar-playbook skill

An agent skill for authoring, reviewing and shipping Splunk SOAR (Phantom) playbooks.

## Install

The `SKILL.md` frontmatter format is shared by Cursor and Claude Code, so drop the whole directory
into whichever your agent reads:

```bash
# Cursor (per project)
mkdir -p .cursor/skills && cp -r splunk-soar-playbook .cursor/skills/

# Cursor (per user)
mkdir -p ~/.cursor/skills && cp -r splunk-soar-playbook ~/.cursor/skills/

# Claude Code (per project)
mkdir -p .claude/skills && cp -r splunk-soar-playbook .claude/skills/
```

The agent loads `SKILL.md` when the conversation matches the `WHEN:` triggers in its description,
and pulls in `references/*` only when a task needs them.

## Layout

```
SKILL.md                              entry point: rules, workflow, pointers
references/playbook-api.md            phantom.* signatures and semantics
references/datapaths.md               datapath grammar and classification table
references/vpe-and-export-format.md   block-function shape and the .py + .json (coa) export
references/rest-api.md                auth, import, run, container/artifact fixtures
references/enterprise-security.md     ES-type playbooks: finding: datapaths, ES actions, patterns
references/patterns.md                worked patterns (enrichment, triage, approval gates, loops)
references/review-checklist.md        pre-merge checklist
templates/playbook_template.py        VPE-compatible skeleton that validates clean
templates/es_playbook_template.py     ES-type playbook that adds one note; first pairing test
templates/es_playbook_template.json   its export JSON, for import with pack_playbook.py
templates/custom_function_template.py custom function skeleton
scripts/validate_playbook.py          static validator for playbook modules
scripts/pack_playbook.py              build/inspect the base64+gzip+TAR REST import bundle
```

## Scripts

Python 3.8+, standard library only, no SOAR connection required.

```bash
python3 scripts/validate_playbook.py my_playbook.py --strict
python3 scripts/validate_playbook.py --custom-function my_cf.py
python3 scripts/pack_playbook.py pack my_playbook.py my_playbook.json -o payload.b64
python3 scripts/pack_playbook.py unpack export.tgz --outdir ./unpacked
```

Validator codes: `E000` syntax, `E001` missing import, `E002`/`E003` missing entry points,
`E005` bad callback signature, `E006` engine-only API in a custom function, `E007` duplicate block
name, `E008` missing action name; `W001` no `name=`, `W002` no `assets=`, `W003` unguarded
parameters, `W004` module global as state, `W005` `print`, `W006` `sleep`, `W007` datapath missing
the `cef` layer, `W008` `conditions`/`conditions_dps` mismatch, `W009` unreachable block,
`W010` missing `@phantom.playbook_block()`, `W011` hardcoded credential, `W012` swallowed exception,
`W013` kwargs-only callback, `W014` oversized `handle=`, `W015` prompt without a timeout,
`W016` ambiguous unprefixed `collect2` datapath, `W017` old Mission Control action name, `W018` ES
action with another asset, `W019` ES action without a required parameter, `W020` `finding:`
datapath passed to an action as plain text.

## Provenance

API signatures, datapath classifications and REST contracts are based on the official Splunk
documentation (*Python Playbook API Reference* and *REST API Reference*, on-prem 6.4.x through 8.6
and Cloud). `references/enterprise-security.md` marks the source of each fact: the SOAR 8.8.1 engine,
playbooks published by Splunk and the community, Splunk documentation, or a test on an unpaired SOAR
8.8.1.2 with a stand-in ES connector. It has not been tested against a paired ES. The VPE block shape and export structure follow what SOAR's own exports contain.

Version-sensitive values — `python_version`, `schema`, `version` in a `coa`, and the exact available
API surface — must be taken from the target instance, not from this skill.
