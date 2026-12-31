"""
URL reputation triage.

Trigger: artifact_created on label "events".
Reads:   artifact:*.cef.requestURL
Effect:  raises container severity to high and adds a note when the URL is flagged.

Replace every PLACEHOLDER before use:
  - "url reputation"      -> the action name your installed app declares
  - assets=["virustotal"] -> a configured asset name on this instance
  - the summary datapath  -> the path you observed in a real action result
"""

import phantom.rules as phantom
import json


@phantom.playbook_block()
def on_start(container):
    phantom.debug('on_start() called')

    url_reputation_1(container=container)

    return


@phantom.playbook_block()
def url_reputation_1(action=None, success=None, container=None, results=None, handle=None,
                     filtered_artifacts=None, filtered_results=None, custom_function=None,
                     loop_state_json=None, **kwargs):
    phantom.debug('url_reputation_1() called')

    container_artifact_data = phantom.collect2(
        container=container,
        datapath=["artifact:*.cef.requestURL", "artifact:*.id"])

    parameters = []
    seen = set()
    for container_artifact_item in container_artifact_data:
        url = container_artifact_item[0]
        if url is None or url in seen:
            continue
        seen.add(url)
        parameters.append({
            "url": url,
            "context": {'artifact_id': container_artifact_item[1]},
        })

    if not parameters:
        phantom.debug('no requestURL on any artifact; nothing to enrich')
        return

    phantom.act("url reputation", parameters=parameters, name="url_reputation_1",
                assets=["virustotal"], callback=decision_1)

    return


@phantom.playbook_block()
def decision_1(action=None, success=None, container=None, results=None, handle=None,
               filtered_artifacts=None, filtered_results=None, custom_function=None,
               loop_state_json=None, **kwargs):
    phantom.debug('decision_1() called')

    if not success:
        phantom.error('url_reputation_1 failed: {}'.format(phantom.parse_errors(results)))
        return

    found_match_1 = phantom.decision(
        container=container,
        logical_operator="and",
        conditions=[["url_reputation_1:action_result.summary.malicious", ">", 0]],
        conditions_dps=[["url_reputation_1:action_result.summary.malicious", ">", 0]],
        name="decision_1:condition_1",
        delimiter=",")

    if found_match_1:
        format_1(action=action, success=success, container=container, results=results, handle=handle)
        return

    phantom.debug('no malicious verdict; leaving the container untouched')
    return


@phantom.playbook_block()
def format_1(action=None, success=None, container=None, results=None, handle=None,
             filtered_artifacts=None, filtered_results=None, custom_function=None,
             loop_state_json=None, **kwargs):
    phantom.debug('format_1() called')

    template = """URL `{0}` was flagged as malicious by {1} engine(s)."""
    parameters = [
        "url_reputation_1:action_result.parameter.url",
        "url_reputation_1:action_result.summary.malicious",
    ]

    phantom.format(container=container, template=template, parameters=parameters,
                   name="format_1", drop_none=True)

    escalate_1(action=action, success=success, container=container, results=results, handle=handle)

    return


@phantom.playbook_block()
def escalate_1(action=None, success=None, container=None, results=None, handle=None,
               filtered_artifacts=None, filtered_results=None, custom_function=None,
               loop_state_json=None, **kwargs):
    phantom.debug('escalate_1() called')

    format_data = phantom.collect2(container=container,
                                   datapath=["format_1:formatted_data"],
                                   action_results=results)
    content = format_data[0][0] if format_data and format_data[0][0] is not None else ''

    note_success, note_message, note_id = phantom.add_note(
        container=container, note_type="general", title="URL reputation",
        content=content, note_format="markdown")
    phantom.debug('add_note: success={} message={}'.format(note_success, note_message))

    phantom.set_severity(container, "high")

    return


@phantom.playbook_block()
def on_finish(container, summary):
    phantom.debug('on_finish() called')
    phantom.debug(json.dumps(phantom.get_summary(), indent=2))
    return
