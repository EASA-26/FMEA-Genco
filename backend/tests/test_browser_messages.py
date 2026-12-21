"""The JS copies of the server messages must equal the Python constants.

frontend/src/engine/serverMessages.js is generated, never typed by hand. To regenerate it
(Git Bash, from the checkout root):

    python -c 'import json, pathlib; from backend.tests.test_browser_messages import HEADER, python_messages; pathlib.Path("frontend/src/engine/serverMessages.js").write_text(HEADER + "".join(f"export const {n} = {json.dumps(v)};\n" for n, v in python_messages().items()), encoding="utf-8", newline="\n")'
"""

from __future__ import annotations

import json
import re

from backend.api import report_rules, upload_rules
from backend.auth import service as auth_service
from backend.main import _DEFAULT_ERROR_MESSAGES
from backend.sessions import store
from backend.settings import PROJECT_ROOT

JS_PATH = PROJECT_ROOT / "frontend" / "src" / "engine" / "serverMessages.js"
LINE = re.compile(r'^export const (MSG_[A-Z_]+) = ("(?:[^"\\]|\\.)*");$')
EXPECTED_NAMES = frozenset(
    {
        "MSG_NOT_SIGNED_IN",
        "MSG_LOGIN_FAILED",
        "MSG_LOGIN_RATE_LIMITED",
        "MSG_NOT_FOUND",
        "MSG_NO_REPORT",
        "MSG_UPLOAD_SUPERSEDED",
        "MSG_EXPORT_BLOCKED",
        "MSG_PDF_FAILED",
        "MSG_EMAIL_UNAVAILABLE",
        "MSG_SERVER_ERROR",
        "MSG_BAD_REQUEST_FORMAT",
        "MSG_NO_FILE",
        "MSG_INCOMPLETE",
    }
)
HEADER = (
    "// Copies of the server's messages, generated from the Python constants.\n"
    "// Do not edit by hand: backend/tests/test_browser_messages.py checks every line.\n"
)


def python_messages() -> dict[str, str]:
    messages = {
        "MSG_NOT_SIGNED_IN": auth_service.MSG_NOT_SIGNED_IN,
        "MSG_LOGIN_FAILED": auth_service.MSG_LOGIN_FAILED,
        "MSG_LOGIN_RATE_LIMITED": auth_service.MSG_LOGIN_RATE_LIMITED,
        "MSG_NOT_FOUND": _DEFAULT_ERROR_MESSAGES[404],
        "MSG_NO_REPORT": store.MSG_NO_REPORT,
    }
    for module in (report_rules, upload_rules):
        for name, value in vars(module).items():
            if name.startswith("MSG_"):
                messages[name] = value
    return messages


def js_messages() -> dict[str, str]:
    found: dict[str, str] = {}
    for line in JS_PATH.read_text(encoding="utf-8").splitlines():
        match = LINE.match(line)
        if match:
            found[match.group(1)] = json.loads(match.group(2))
    return found


def test_js_messages_equal_python_constants():
    js = js_messages()
    for name, value in python_messages().items():
        assert js[name] == value, name


def test_js_has_exactly_the_expected_messages():
    assert set(js_messages()) == set(python_messages()) == EXPECTED_NAMES


def test_js_message_lines_are_plain_json_strings():
    for line in JS_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("//"):
            assert LINE.match(line), line
