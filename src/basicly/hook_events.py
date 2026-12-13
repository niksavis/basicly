from __future__ import annotations

AGENT_HOOK_EVENTS = {
    "pretooluse": "PreToolUse",
    "posttooluse": "PostToolUse",
    "sessionstart": "SessionStart",
    "userpromptsubmit": "UserPromptSubmit",
    "posttoolusefailure": "PostToolUseFailure",
    "stop": "Stop",
}
GUARD_EVENTS = {
    "pretooluse": "pre",
    "posttooluse": "post",
    "sessionstart": "start",
    "userpromptsubmit": "prompt",
    "posttoolusefailure": "failure",
    "stop": "stop",
}
