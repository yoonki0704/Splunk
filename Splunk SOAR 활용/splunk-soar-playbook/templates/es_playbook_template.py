"""
Adds a triage note to the Splunk Enterprise Security finding or investigation it runs on. Safe first test of an ES pairing: it reads the finding and writes one note, nothing else.
"""


import phantom.rules as phantom
import json
from datetime import datetime, timedelta


@phantom.playbook_block()
def on_start(container):
    phantom.debug('on_start() called')

    # call 'add_triage_note' block
    add_triage_note(container=container)

    return

@phantom.playbook_block()
def add_triage_note(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("add_triage_note() called")

    # phantom.debug('Action: {0} {1}'.format(action['name'], ('SUCCEEDED' if success else 'FAILED')))

    content_formatted_string = phantom.format(
        container=container,
        template="""SOAR playbook reached this item.\n\n- Name: {0}\n- Status: {1}\n- Urgency: {2}\n- Owner: {3}\n""",
        parameters=[
            "finding:name",
            "finding:status",
            "finding:urgency",
            "finding:owner"
        ])

    finding_data = phantom.collect2(container=container, datapath=["finding:id","finding:name","finding:status","finding:urgency","finding:owner"])

    parameters = []

    # build parameters list for 'add_triage_note' call
    for finding_data_item in finding_data:
        if finding_data_item[0] is not None and content_formatted_string is not None:
            parameters.append({
                "id": finding_data_item[0],
                "title": "SOAR pairing test",
                "content": content_formatted_string,
            })

    ################################################################################
    ## Custom Code Start
    ################################################################################

    if not parameters:
        phantom.error("finding:id is empty; run this playbook from an ES finding or investigation")
        return

    ################################################################################
    ## Custom Code End
    ################################################################################

    phantom.act("add finding or investigation note", parameters=parameters, name="add_triage_note", assets=["builtin_mc_connector"])

    return


@phantom.playbook_block()
def on_finish(container, summary):
    phantom.debug("on_finish() called")

    ################################################################################
    ## Custom Code Start
    ################################################################################

    # This function is called after all actions are completed.
    # summary of all the action and/or all details of actions
    # can be collected here.

    # summary_json = phantom.get_summary()
    # if 'result' in summary_json:
        # for action_result in summary_json['result']:
            # if 'action_run_id' in action_result:
                # action_results = phantom.get_action_results(action_run_id=action_result['action_run_id'], result_data=False, flatten=False)
                # phantom.debug(action_results)

    ################################################################################
    ## Custom Code End
    ################################################################################

    return
