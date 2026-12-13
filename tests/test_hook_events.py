from basicly import hook_events


def test_every_guard_event_is_a_claude_hook_event() -> None:
    assert set(hook_events.GUARD_EVENTS) <= set(hook_events.AGENT_HOOK_EVENTS)


def test_the_step_stages_map_to_their_claude_events() -> None:
    assert hook_events.AGENT_HOOK_EVENTS["stop"] == "Stop"
    assert hook_events.AGENT_HOOK_EVENTS["posttoolusefailure"] == "PostToolUseFailure"
