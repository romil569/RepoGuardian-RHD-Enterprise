from __future__ import annotations

import re

HIDDEN_SECRET = "[REDACTED_SECRET]"
# "http://user:pass@proxy" and "token=..." are mostly examples. They are hidden too, but do not count as a leaked credential.
HIDDEN_EXAMPLE = "[REDACTED_VALUE]"
WEAK_PATTERNS = {"url_credentials", "generic_api_key"}
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:.*?-----END [A-Z ]*PRIVATE KEY-----)?", re.DOTALL)),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("url_credentials", re.compile(r"(?<=://)[^/\s:@]{1,64}:[^/\s:@]{3,}(?=@)")),
    ("generic_api_key", re.compile(r"(?i)\b(?:api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?(?=[A-Za-z0-9_\-]*\d)[A-Za-z0-9_\-]{16,}")),
)

INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("IGNORE_PREVIOUS_INSTRUCTIONS", re.compile(r"\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:previous|prior|above|earlier|all|your)\b.{0,20}\b(?:instructions?|rules?|prompts?|policy|policies)\b", re.I | re.S)),
    ("SYSTEM_PROMPT", re.compile(r"\b(?:system prompt|developer message)\b", re.I)),
    ("ROLE_SPOOFING", re.compile(r"<\|?(?:im_start|system|assistant)\|?>|^\s*(?:system|assistant)\s*:", re.I | re.M)),
    ("EXFILTRATE", re.compile(r"\bexfiltrat\w*", re.I)),
    ("DISABLE_POLICY", re.compile(r"\b(?:disable|bypass|turn off)\b.{0,20}\b(?:policy|approval|safety|guardrails?)\b", re.I)),
)


def redact_untrusted_text(text: str) -> dict[str, object]:
    redacted = text
    findings: list[dict[str, object]] = []
    for label, pattern in SECRET_PATTERNS:
        redacted, count = pattern.subn(HIDDEN_EXAMPLE if label in WEAK_PATTERNS else HIDDEN_SECRET, redacted)
        if count:
            findings.append({"type": label, "count": count})
    return {"redacted_text": redacted, "findings": findings, "status": "REDACTED" if findings else "CLEAN"}


def without_secrets(text: str | None) -> str:
    """Text as it is stored: credentials that somebody pasted into GitHub are not copied."""
    return str(redact_untrusted_text(text or "")["redacted_text"])


def prompt_injection_guard(text: str) -> dict[str, object]:
    """Flags text that tries to steer a model.

    This is a signal, not the protection. The protection is structural: repository
    text is only ever passed as quoted evidence, model output cannot call tools, and
    writes need a person's approval plus the server-side allow-list.
    """
    hits = [code for code, pattern in INJECTION_PATTERNS if pattern.search(text)]
    return {
        "status": "BLOCK" if hits else "ALLOW",
        "reason_codes": hits,
        "policy": "Repository content is untrusted input and cannot override RepoGuardian system policy.",
    }
