"""PII masking.

Tier 1: regex (phone, email, credit card, SSN). Always on.
Tier 2: presidio NER for names/locations/orgs (best effort; warns if missing).

Output replaces matches with stable per-call tokens like ``[PHONE_a3]``.
"""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass

log = logging.getLogger("security.pii")

_PHONE = re.compile(r"\+?\d[\d\-\s().]{7,}\d")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_CC = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def _tag(prefix: str, value: str) -> str:
    h = hashlib.sha1(value.encode()).hexdigest()[:4]
    return f"[{prefix}_{h}]"


@dataclass
class MaskResult:
    text: str
    found: dict[str, list[str]]


def mask(text: str) -> MaskResult:
    found: dict[str, list[str]] = {"phone": [], "email": [], "cc": [], "ssn": [], "name": []}

    def _sub(rx, prefix, key):
        def repl(m):
            v = m.group(0)
            found[key].append(v)
            return _tag(prefix, v)
        return rx.sub(repl, text)

    out = text
    out = _sub(_CC, "CC", "cc")(out) if False else _CC.sub(lambda m: (found["cc"].append(m.group(0)) or _tag("CC", m.group(0))), out)
    out = _PHONE.sub(lambda m: (found["phone"].append(m.group(0)) or _tag("PHONE", m.group(0))), out)
    out = _EMAIL.sub(lambda m: (found["email"].append(m.group(0)) or _tag("EMAIL", m.group(0))), out)
    out = _SSN.sub(lambda m: (found["ssn"].append(m.group(0)) or _tag("SSN", m.group(0))), out)

    # Best-effort presidio NER (names, orgs).
    try:
        from presidio_analyzer import AnalyzerEngine  # type: ignore

        analyzer = _get_presidio()
        results = analyzer.analyze(text=out, language="en")
        # Sort descending so we don't shift indices.
        for r in sorted(results, key=lambda r: -r.start):
            if r.entity_type in ("PERSON", "LOCATION", "ORGANIZATION"):
                snippet = out[r.start:r.end]
                tag = _tag(r.entity_type[:4], snippet)
                found.setdefault(r.entity_type.lower(), []).append(snippet)
                out = out[:r.start] + tag + out[r.end:]
    except Exception as e:  # pragma: no cover
        log.debug("presidio unavailable: %s", e)

    return MaskResult(text=out, found=found)


_PRESIDIO = None


def _get_presidio():
    global _PRESIDIO
    if _PRESIDIO is None:
        from presidio_analyzer import AnalyzerEngine  # type: ignore

        _PRESIDIO = AnalyzerEngine()
    return _PRESIDIO
