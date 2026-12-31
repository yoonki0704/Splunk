# Review checklist

Run through this before a playbook goes near a production label. Anything unchecked is a finding.

## Grounding

- [ ] Every action name matches an installed app's declared action, verbatim and case-correct.
- [ ] Every `assets=[...]` name matches a configured asset on the target instance.
- [ ] Every result datapath was observed in a real action result, not inferred from the app's docs.
- [ ] Every CEF field read was observed on a real artifact from the actual ingest source.
- [ ] The playbook's labels match the containers it is meant to run on, and only those.

## Correctness

- [ ] `on_start` / `on_finish` present; every block reachable from `on_start`.
- [ ] No module-level mutable state; `handle=` (≤ 4 KB) or `save_object()` used instead.
- [ ] Every block has a unique `name=`, unique across *all* block types.
- [ ] Every `phantom.act()` call is guarded by a non-empty `parameters` check.
- [ ] Parameters derived from artifacts carry `"context": {"artifact_id": ...}`.
- [ ] Callbacks accept the full keyword signature including `**kwargs`.
- [ ] Decisions: `conditions` and `conditions_dps` identical; numeric values unquoted; the else
      branch is explicit, not an implicit fall-through.
- [ ] Indicators deduplicated before enrichment.
- [ ] No `print()`, no `time.sleep()`, no `while True`.

## Enterprise Security playbooks only

- [ ] Type is `es`, label is `es_soar_integration`, and nobody expects to set it Active.
- [ ] Action names, required parameters and output paths were read from the connector on the paired
      target, not copied from another ES version.
- [ ] Every ES action uses `builtin_mc_connector`; `set custom fields` passes `incident_id`, the others `id`.
- [ ] `finding:` fields were seen on a real finding, and `None` is handled.
- [ ] Status, urgency and disposition values exist in that ES.
- [ ] The finding is refreshed before reading fields changed after the run started.
- [ ] Fields that can be a list on grouped findings are handled as string or list.
- [ ] Action failures are handled; the run status stays `success` when an ES action fails.
- [ ] The result was checked in ES, not only in SOAR.

## Safety

- [ ] Destructive actions (block, isolate, disable, delete, quarantine) sit behind `reviewer=` or a
      `prompt2` approval, and the timeout branch does **not** contain.
- [ ] An allowlist check (custom list, not a literal) runs before containment, covering corporate
      ranges, DNS resolvers, proxies, VIP accounts and domain controllers.
- [ ] Blast radius is bounded: a parameters list with 500 entries cannot block 500 addresses in one
      shot without a human seeing it.
- [ ] Every containment action is documented as reversible, with the reverse action named.
- [ ] No credentials, tokens, API keys or internal hostnames in the code; they live in asset config.
- [ ] `phantom.debug()` does not log credentials, full email bodies, PII or whole result blobs.

## Operability

- [ ] Both the malicious and benign paths write a note explaining the verdict and the evidence.
- [ ] Action failures are handled: `success` is checked and `parse_errors()` inspected for partial
      failure.
- [ ] Every branch terminates, including unexpected verdicts and timeouts.
- [ ] External API call volume is bounded and the third-party rate limit is respected.
- [ ] The run is idempotent, or re-running on the same container is explicitly safe.
- [ ] Tested on a throwaway container, with an assertion on the *effect* (severity, note, tag,
      ticket) rather than on `status: success` alone.
- [ ] Tested on the negative case: no matching artifacts, missing CEF field, failing connector.

## Maintainability

- [ ] Thresholds and allowlists are tunable without editing code (custom lists, container
      custom fields).
- [ ] The playbook description says what it does, what triggers it, and what it changes.
- [ ] If visual editability matters: it opens in the VPE and the graph matches the code.
- [ ] Shared logic is a child input playbook or a custom function, not copy-paste.
