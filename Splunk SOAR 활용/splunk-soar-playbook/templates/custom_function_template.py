"""
Custom function: normalize_indicators

Inputs  (declared in the VPE custom function editor):
    indicators  datatype string   -- a comma-separated or single indicator value
Outputs (declared in the VPE custom function editor):
    normalized  datatype string   -- lowercased, defanged-reversed, whitespace-stripped
    is_private  datatype boolean  -- True for RFC1918 addresses

Custom functions are data transforms. The automation engine's flow-control APIs
(phantom.act, phantom.custom_function, phantom.playbook, phantom.save_object/get_object)
are NOT available here. phantom.debug, phantom.collect2 and the container APIs are.
"""


def normalize_indicators(indicators=None, **kwargs):
    outputs = {}

    import ipaddress
    import phantom.rules as phantom

    if not indicators:
        phantom.debug('normalize_indicators: empty input')
        return outputs

    value = str(indicators).strip().lower()
    value = value.replace('[.]', '.').replace('hxxp', 'http')

    is_private = False
    try:
        is_private = ipaddress.ip_address(value).is_private
    except ValueError:
        phantom.debug('normalize_indicators: {} is not an IP address'.format(value))

    outputs['normalized'] = value
    outputs['is_private'] = is_private

    return outputs
