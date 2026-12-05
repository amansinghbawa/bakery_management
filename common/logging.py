"""Log filter that redacts secrets (task 07.5). Attached to every console handler."""

import logging
import re

REDACTED = "[REDACTED]"
PATTERNS = [
    # Authorization headers and bearer tokens
    (
        re.compile(r"(?i)(authorization[\"']?\s*[:=]\s*[\"']?)(bearer\s+)?[^\s,\"'}]+"),
        r"\1" + REDACTED,
    ),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer " + REDACTED),
    # JWTs anywhere (header.payload.signature, base64url)
    (re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"), REDACTED),
    # password, token, refresh, access values in key=value or JSON form
    (
        re.compile(
            r"(?i)([\"']?(?:password|token|refresh|access|secret)[\"']?\s*[:=]\s*[\"']?)[^\s&,\"'}]+"
        ),
        r"\1" + REDACTED,
    ),
]


def redact(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class RedactSecretsFilter(logging.Filter):
    def filter(self, record):
        message = record.getMessage()
        cleaned = redact(message)
        if cleaned != message:
            record.msg, record.args = cleaned, None
        return True
