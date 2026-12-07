"""Deterministic PII masking proxy.

Before any text leaves the machine for an LLM, sensitive values are replaced
with stable tokens like <<PASSPORT_3f9a1c>>. The same value always gets the
same token (HMAC with a local secret), so the model can still tell that two
documents carry the same, or a different, passport number without seeing it.
Tokens in the model's answer are swapped back locally.

A final guard scans every outbound payload for any known raw value and
refuses to send it if one slipped through.

This is a demo of the pattern, not a certified compliance control.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from pathlib import Path

TOKEN_RE = re.compile(r"<<([A-Z_]+)_([0-9a-f]{6})>>")

# Structured identifiers found anywhere in the text.
PATTERNS = {
    "EMIRATES_ID": re.compile(r"\b784-\d{4}-\d{7}-\d\b"),
    "IBAN": re.compile(r"\bAE\d{2}(?:\s?\d{4}){4}\s?\d{3}\b"),
    "EMAIL": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"),
    "PHONE": re.compile(r"\+971[\s-]?\d{1,2}[\s-]?\d{3}[\s-]?\d{4}\b"),
}

# Values that follow a label, e.g. "Passport No: N4829173". Labels are matched by
# keyword so that unfamiliar templates ("Holder Name", "D.O.B.", "Premises") are covered.
LABEL_LINE = re.compile(r"^\s*([A-Za-z][A-Za-z ./()?'-]{1,40}?)\s*:\s*(.+?)\s*$", re.M)
LABEL_KINDS = [
    ("DOB", re.compile(r"birth|\bdob\b|d\.o\.b", re.I)),
    ("PASSPORT", re.compile(r"passport (?:no|number)|document no", re.I)),
    ("ADDRESS", re.compile(r"address|premises", re.I)),
    ("PERSON", re.compile(r"name|holder|tenant|customer|client|applicant|employee|declarant|signatory|surname", re.I)),
]
ORG_VALUE = re.compile(r"\b(?:LLC|L\.L\.C\.|FZE|FZ-LLC|FZCO|Ltd|Limited|PJSC|DMCC|Holdings|Trading)\b", re.I)
LABEL_SKIP = re.compile(r"company|bank|issued|landlord|employer|activity|period|description|position|title|designation", re.I)
# Shareholder rows in a UBO register: "Name | Nationality | 60%"
UBO_ROW = re.compile(r"^\s*([A-Z][a-zA-Z'\- ]+?)\s*\|\s*[A-Za-z]+\s*\|\s*\d+%\s*$", re.M)
# Names inside prose: "I, Layla Mansour, confirm"
PROSE_NAME = re.compile(r"\bI,\s+([A-Z][a-z]+(?:[ -][A-Z][a-zA-Z]+)+),")
PASSPORT_SHAPE = re.compile(r"\b[A-Z]\d{7}\b")


def _norm(v: str) -> str:
    return re.sub(r"\s+", " ", v.strip()).lower()


class Vault:
    """Token <-> value store. Local SQLite; the secret never leaves the machine."""

    def __init__(self, path: str | Path = ":memory:"):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute("create table if not exists meta(k text primary key, v text)")
        self.db.execute("create table if not exists vault(token text primary key, kind text, value text)")
        row = self.db.execute("select v from meta where k='secret'").fetchone()
        if row is None:
            self.secret = secrets.token_hex(32)
            self.db.execute("insert into meta values('secret', ?)", (self.secret,))
            self.db.commit()
        else:
            self.secret = row[0]

    def token_for(self, kind: str, value: str) -> str:
        digest = hmac.new(self.secret.encode(), f"{kind}|{_norm(value)}".encode(), hashlib.sha256).hexdigest()[:6]
        tok = f"<<{kind}_{digest}>>"
        self.db.execute("insert or ignore into vault values(?,?,?)", (tok, kind, value))
        return tok

    def value_for(self, token: str) -> str | None:
        row = self.db.execute("select value from vault where token=?", (token,)).fetchone()
        return row[0] if row else None

    def all_values(self) -> list[str]:
        return [r[0] for r in self.db.execute("select value from vault")]


class PIIProxy:
    def __init__(self, vault: Vault | None = None):
        self.vault = vault or Vault()
        self.found: dict[str, str] = {}  # raw value -> kind

    def learn(self, text: str):
        """First pass: collect sensitive values from a document."""
        for kind, rx in PATTERNS.items():
            for m in rx.finditer(text):
                self.found[m.group(0)] = kind
        for m in LABEL_LINE.finditer(text):
            label, val = m.group(1), m.group(2).strip()
            if LABEL_SKIP.search(label) or not val:
                continue
            for kind, rx in LABEL_KINDS:
                if rx.search(label):
                    if kind == "PERSON" and ORG_VALUE.search(val):
                        break  # a company, not a person
                    if kind == "PERSON" and ("@" in val or re.search(r"\d", val)):
                        break  # e.g. "Contact: email / phone" is caught by the patterns above
                    self.found[val] = kind
                    break
        for m in UBO_ROW.finditer(text):
            self.found[m.group(1).strip()] = "PERSON"
        for m in PROSE_NAME.finditer(text):
            self.found[m.group(1).strip()] = "PERSON"
        for m in PASSPORT_SHAPE.finditer(text):
            self.found.setdefault(m.group(0), "PASSPORT")

    def _targets(self):
        """Values to replace, longest first, plus name parts so 'HADDAD' alone is caught."""
        targets = dict(self.found)
        for val, kind in list(self.found.items()):
            if kind == "PERSON":
                for part in re.split(r"[\s,\-]+", val):
                    if len(part) >= 3 and part.lower() not in {"the", "and", "bin", "binte"}:
                        targets.setdefault(part, "PERSON")
        return sorted(targets.items(), key=lambda kv: -len(kv[0]))

    def mask(self, text: str) -> tuple[str, dict[str, int]]:
        counts: dict[str, int] = {}
        out = text
        for val, kind in self._targets():
            # name parts and labelled values: case-insensitive, whole-word
            rx = re.compile(rf"(?<![\w<]){re.escape(val)}(?![\w>])", re.I)
            tok = self.vault.token_for(kind, val)
            out, n = rx.subn(tok, out)
            if n:
                counts[kind] = counts.get(kind, 0) + n
        return out, counts

    def unmask(self, text: str) -> str:
        def sub(m):
            v = self.vault.value_for(m.group(0))
            return v if v is not None else m.group(0)
        return TOKEN_RE.sub(sub, text)

    def leaks(self, payload: str, extra_values: list[str] | None = None) -> list[str]:
        """Raw sensitive values still present in an outbound payload."""
        vals = set(self.found) | set(extra_values or [])
        low = payload.lower()
        return sorted(v for v in vals if len(v) >= 4 and v.lower() in low)


class LeakBlocked(RuntimeError):
    pass
