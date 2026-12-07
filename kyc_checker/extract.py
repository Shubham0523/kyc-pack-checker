"""Read a pack of PDFs, classify each document and pull out fields.

Two extractors share one output shape:
- RulesExtractor: offline, regex over labelled lines and a few prose patterns.
- LLMExtractor: sends PII-masked text to an LLM and maps tokens back locally.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

BANNER_RE = re.compile(r"SYNTHETIC DOCUMENT", re.I)

DOC_TYPES = {
    "application": ["CLIENT ONBOARDING APPLICATION"],
    "passport": ["PASSPORT"],
    "emirates_id": ["RESIDENT IDENTITY CARD", "EMIRATES ID"],
    "proof_of_address": ["UTILITY BILL", "TENANCY CONTRACT"],
    "bank_statement": ["BANK STATEMENT"],
    "salary_certificate": ["SALARY CERTIFICATE", "PAYSLIP"],
    "source_of_wealth": ["SOURCE OF WEALTH"],
    "trade_licence": ["COMMERCIAL LICENCE", "TRADE LICENCE"],
    "ubo_register": ["BENEFICIAL OWNERS"],
}

# field name -> label aliases, per doc type
FIELDS = {
    "application": {
        "full_name": ["Full Name"], "dob": ["Date of Birth"], "passport_no": ["Passport Number"],
        "emirates_id": ["Emirates ID"], "address": ["Residential Address"], "employer": ["Employer"],
        "occupation": ["Occupation"], "pep": ["Politically Exposed Person"], "company_name": ["Company Name"],
        "licence_no": ["Licence Number"], "investment": ["Expected Investment"],
    },
    "passport": {"surname": ["Surname"], "given_names": ["Given Names"], "dob": ["Date of Birth"],
                 "passport_no": ["Passport No"], "expiry": ["Date of Expiry"], "nationality": ["Nationality"]},
    "emirates_id": {"full_name": ["Name"], "dob": ["Date of Birth"], "id_number": ["ID Number"], "expiry": ["Expiry Date"]},
    "proof_of_address": {"full_name": ["Account Holder"], "address": ["Service Address"], "date": ["Bill Date"]},
    "bank_statement": {"full_name": ["Account Holder"], "iban": ["IBAN"]},
    "salary_certificate": {"full_name": ["Employee Name"], "employer": ["Employer"], "salary": ["Monthly Salary"]},
    "source_of_wealth": {"full_name": ["Declarant"]},
    "trade_licence": {"company_name": ["Company Name"], "licence_no": ["Licence Number"], "expiry": ["Expiry Date"]},
    "ubo_register": {"company_name": ["Company Name"]},
}

ORG_SUFFIX = r"(?:LLC|L\.L\.C\.|FZE|FZ-LLC|FZCO|Ltd|PJSC|DMCC)"
ORG = rf"([A-Z][A-Za-z&\-]*(?:\s+[A-Z][A-Za-z&\-]*)*\s+{ORG_SUFFIX})"


@dataclass
class Field:
    value: str
    file: str
    line: int

    def cite(self) -> str:
        return f"{self.file} line {self.line}"


@dataclass
class Doc:
    file: str
    lines: list[str]
    doc_type: str = "unknown"
    fields: dict = field(default_factory=dict)  # name -> Field
    lists: dict = field(default_factory=dict)   # name -> list[Field]

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    def numbered(self) -> str:
        return "\n".join(f"L{i}: {l}" for i, l in enumerate(self.lines, 1))


def read_pack(folder: str | Path) -> list[Doc]:
    docs = []
    for pdf in sorted(Path(folder).glob("*.pdf")):
        text = "\n".join(p.extract_text() or "" for p in PdfReader(str(pdf)).pages)
        lines = [l.rstrip() for l in text.splitlines() if l.strip() and not BANNER_RE.search(l)]
        docs.append(Doc(file=pdf.name, lines=lines))
    return docs


def classify(doc: Doc) -> str:
    head = " ".join(doc.lines[:3]).upper()
    for t, keys in DOC_TYPES.items():
        if any(k in head for k in keys):
            return t
    stem = Path(doc.file).stem.lower()
    for t in DOC_TYPES:
        if stem.startswith(t):
            return t
    return "unknown"


class RulesExtractor:
    name = "rules (offline)"

    def extract(self, doc: Doc) -> Doc:
        doc.doc_type = classify(doc)
        for fname, aliases in FIELDS.get(doc.doc_type, {}).items():
            for i, line in enumerate(doc.lines, 1):
                m = re.match(rf"^\s*(?:{'|'.join(map(re.escape, aliases))})\s*:\s*(.+?)\s*$", line, re.I)
                if m:
                    doc.fields[fname] = Field(m.group(1), doc.file, i)
                    break
        if doc.doc_type == "passport" and "surname" in doc.fields and "given_names" in doc.fields:
            s, g = doc.fields["surname"], doc.fields["given_names"]
            doc.fields["full_name"] = Field(f"{g.value} {s.value}", doc.file, s.line)
        if doc.doc_type == "bank_statement":
            credits = []
            for i, line in enumerate(doc.lines, 1):
                m = re.search(rf"Salary (?:credit|transfer) from\s+{ORG}", line, re.I)
                if m:
                    credits.append(Field(m.group(1), doc.file, i))
            doc.lists["salary_payers"] = credits
        if doc.doc_type == "source_of_wealth":
            for i, line in enumerate(doc.lines, 1):
                ctx = " ".join(doc.lines[i - 1:i + 1])
                m = re.search(rf"\b(?:at|by|with|for)\s+{ORG}", ctx)
                if m and "employer" not in doc.fields:
                    doc.fields["employer"] = Field(m.group(1), doc.file, i)
                m = re.search(r"AED\s*([\d,]+)\s*(?:per month|monthly|a month)", ctx, re.I)
                if m and "salary" not in doc.fields:
                    doc.fields["salary"] = Field(m.group(1), doc.file, i)
        if doc.doc_type == "ubo_register":
            owners = []
            for i, line in enumerate(doc.lines, 1):
                m = re.match(r"^\s*(.+?)\s*\|\s*([A-Za-z]+)\s*\|\s*(\d+(?:\.\d+)?)%\s*$", line)
                if m:
                    owners.append(Field(f"{m.group(1)}|{m.group(3)}", doc.file, i))
            doc.lists["owners"] = owners
        return doc


LLM_SYSTEM = (
    "You extract fields from KYC onboarding documents. Personal values are replaced by tokens "
    "like <<PERSON_ab12cd>>. Copy tokens exactly as they appear; never guess the hidden value. "
    "Reply with JSON only."
)


def llm_prompt(masked_docs: list[tuple[str, str]]) -> str:
    spec = {t: list(f.keys()) for t, f in FIELDS.items()}
    body = "\n\n".join(f"=== FILE: {name} ===\n{text}" for name, text in masked_docs)
    return (
        "Below are all documents from one client onboarding pack. For EACH file, classify it and extract its fields.\n"
        f"Allowed doc_type values and their fields: {json.dumps(spec)}\n"
        "Notes: a tenancy contract or utility bill is proof_of_address (its date is the bill/contract date). "
        "A payslip or salary letter is salary_certificate (salary = monthly amount). "
        "For source_of_wealth also give employer (the organisation the declarant says they currently work for) "
        "and salary (monthly amount). For passport give surname, given_names, dob, passport_no, expiry. "
        "For bank_statement give salary_payers: organisations paying salary credits. "
        "For ubo_register give owners: [{\"name\", \"pct\", \"line\"}]. Dates as written in the document.\n"
        "Return {\"documents\": [{\"file\": str, \"doc_type\": str, \"fields\": {name: {\"value\": str, \"line\": int}}, "
        "\"salary_payers\": [{\"value\": str, \"line\": int}], \"owners\": [...]}]}.\n"
        "Line numbers are the L-numbers shown. Leave out fields that are not in the document.\n\n" + body
    )


class LLMExtractor:
    """One LLM call per pack (keeps free-tier rate limits happy)."""

    def __init__(self, client, proxy):
        self.client = client
        self.proxy = proxy
        self.name = f"llm ({client.provider}:{client.model})"

    def extract_pack(self, docs: list[Doc]) -> list[Doc]:
        masked = [(d.file, self.proxy.mask(d.numbered())[0]) for d in docs]
        raw = self.client.complete_json(LLM_SYSTEM, llm_prompt(masked))
        data = json.loads(self.proxy.unmask(json.dumps(raw)))
        by_file = {x.get("file"): x for x in data.get("documents", []) if isinstance(x, dict)}
        for doc in docs:
            self._apply(doc, by_file.get(doc.file, {}))
        return docs

    def _apply(self, doc: Doc, data: dict):
        doc.doc_type = data.get("doc_type") if data.get("doc_type") in DOC_TYPES else classify(doc)
        for k, v in (data.get("fields") or {}).items():
            if isinstance(v, dict) and v.get("value") not in (None, ""):
                doc.fields[k] = Field(str(v["value"]), doc.file, int(v.get("line") or 0))
            elif isinstance(v, (str, int, float)) and str(v):
                doc.fields[k] = Field(str(v), doc.file, 0)
        if doc.doc_type == "passport" and "surname" in doc.fields:
            g = doc.fields.get("given_names")
            doc.fields["full_name"] = Field(f"{g.value if g else ''} {doc.fields['surname'].value}".strip(),
                                            doc.file, doc.fields["surname"].line)
        if doc.doc_type == "bank_statement":
            doc.lists["salary_payers"] = [Field(str(x.get("value") if isinstance(x, dict) else x), doc.file,
                                                int(x.get("line") or 0) if isinstance(x, dict) else 0)
                                          for x in data.get("salary_payers") or [] if x]
        if doc.doc_type == "ubo_register":
            doc.lists["owners"] = [Field(f"{x.get('name')}|{x.get('pct')}", doc.file, int(x.get("line") or 0))
                                   for x in data.get("owners") or [] if isinstance(x, dict) and x.get("name")]
