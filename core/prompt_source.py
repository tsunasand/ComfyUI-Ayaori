"""The prompt source of a Ayaori Profile Manager.

The source follows how `server_prompt` and `positive_prompt` are connected,
not the switch (`input_prompt_type`) alone. The Manager decides its own source with this, and
the Server's LoRA gate decides the source of each Manager it feeds with the
same function. The browser holds a copy of the rule (`web/js/core/prompt_source.js`).
"""

SERVER = "server"
POSITIVE = "positive"
NONE = "none"


def decide(server_linked, positive_linked, switch_value):
    """The source from the two connections and the switch value.

    `switch_value` is True / False, a wire (a list, unknown before the run) or
    None (no value). With both connected only False means positive: a wire
    and a missing value stay on the Server, as the LoRA gate always did.
    """
    if server_linked and positive_linked:
        return POSITIVE if switch_value is False else SERVER
    if server_linked:
        return SERVER
    if positive_linked:
        return POSITIVE
    return NONE


def from_prompt_inputs(inputs):
    """The source from one node's `inputs` in the hidden PROMPT.

    The frontend puts only the connections that survive Reroute, mute and
    bypass into PROMPT, so a key that is there counts as connected whatever
    its value.
    """
    if not isinstance(inputs, dict):
        return decide(False, False, None)
    return decide("server_prompt" in inputs, "positive_prompt" in inputs, inputs.get("input_prompt_type"))
