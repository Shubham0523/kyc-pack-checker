"""Deterministic checks. These always run locally on the real (unmasked) values."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

from rapidfuzz import fuzz

from .extract import Doc, Field

DATE_FORMATS = ["%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"]
ORG_SUFFIX_RE = re.compile(r"\b(l\.?l\.?c\.?|fze|fz-llc|fzco|ltd|limited|pjsc|dmcc)\b\.?", re.I)
ADDRESS_ABBR = {r"\bapt\b": "apartment", r"\bbldg\b": "building", r"\bst\b": "street", r"\brd\b": "road"}


def parse_date(s: str) -> date | None:
    s = s.strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def norm_name(s: str) -> str:
    s = s.replace(",", " ").replace("-", " ").lower()
    return re.sub(r"\s+", " ", s).strip()


def norm_org(s: str) -> str:
    s = ORG_SUFFIX_RE.sub("", s.lower())
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", s)).strip()


def norm_addr(s: str) -> str:
    s = s.lower()
    for k, v in ADDRESS_ABBR.items():
        s = re.sub(k, v, s)
    return re.sub(r"[^a-z0-9 ]", " ", s)


def money(s: str) -> float | None:
    m = re.search(r"[\d,]+(?:\.\d+)?", s or "")
    return float(m.group(0).replace(",", "")) if m else None


@dataclass
class Finding:
    code: str
    severity: str
    message: str
    evidence: list[str] = field(default_factory=list)
    ask_client: str | None = None  # what to request from the client, if anything

    def to_dict(self):
        return self.__dict__.copy()


class Checker:
    def __init__(self, cfg: dict, watchlist: list[str], as_of: date | None = None):
        self.cfg = cfg
        self.r = cfg["rules"]
        self.sev = cfg["severity"]
        self.watchlist = watchlist
        self.as_of = as_of or parse_date(cfg["as_of"]) or date.today()

    def _f(self, code, message, evidence=(), ask=None):
        return Finding(code, self.sev.get(code.split(":")[0], "high"), message, list(evidence), ask)

    def run(self, docs: list[Doc]) -> tuple[str, list[Finding], list[dict]]:
        by = {}
        for d in docs:
            by.setdefault(d.doc_type, []).append(d)
        app = (by.get("application") or [None])[0]
        kind = "corporate" if app and "company_name" in app.fields else "individual"
        findings: list[Finding] = []
        checklist: list[dict] = []

        # 1. required documents
        for t in self.cfg["required_documents"][kind]:
            present = t in by
            checklist.append({"item": f"{t.replace('_', ' ')} provided", "status": "ok" if present else "missing"})
            if not present:
                findings.append(self._f(f"DOC_MISSING:{t}", f"No {t.replace('_', ' ')} in the pack.",
                                        ask=f"a copy of your {t.replace('_', ' ')}"))

        def first(t, f) -> Field | None:
            for d in by.get(t, []):
                if f in d.fields:
                    return d.fields[f]
            return None

        def expiry_check(t, code, label):
            for d in by.get(t, []):
                fx = d.fields.get("expiry")
                dt = parse_date(fx.value) if fx else None
                if dt and dt < self.as_of:
                    who = d.fields.get("full_name").value if d.fields.get("full_name") else d.file
                    findings.append(self._f(code, f"{label} for {who} expired on {fx.value}.", [fx.cite()],
                                            ask=f"a valid (unexpired) {label.lower()}"))
                    return "expired"
            return "ok" if by.get(t) else "n/a"

        # 2. expiry
        if kind == "individual":
            checklist.append({"item": "passport valid", "status": expiry_check("passport", "ID_EXPIRED", "Passport")})
            s = expiry_check("emirates_id", "ID_EXPIRED", "Emirates ID")
            checklist.append({"item": "Emirates ID valid", "status": s})
        else:
            checklist.append({"item": "trade licence valid",
                              "status": expiry_check("trade_licence", "LICENCE_EXPIRED", "Trade licence")})

        # 3. proof of address age
        poa = first("proof_of_address", "date")
        if poa:
            dt = parse_date(poa.value)
            age = (self.as_of - dt).days if dt else None
            ok = age is not None and age <= self.r["proof_of_address_max_age_days"]
            checklist.append({"item": f"proof of address within {self.r['proof_of_address_max_age_days']} days",
                              "status": "ok" if ok else "stale"})
            if not ok:
                findings.append(self._f("POA_STALE", f"Proof of address is dated {poa.value} ({age} days old).",
                                        [poa.cite()], ask="a utility bill or tenancy contract from the last 3 months"))

        # 4. name consistency
        if kind == "individual" and app and "full_name" in app.fields:
            ref = app.fields["full_name"]
            bad = []
            for t in ("passport", "emirates_id", "proof_of_address", "bank_statement", "salary_certificate", "source_of_wealth"):
                f = first(t, "full_name")
                if f and fuzz.token_sort_ratio(norm_name(ref.value), norm_name(f.value)) < self.r["name_match_min"]:
                    bad.append(f)
            checklist.append({"item": "name consistent across documents", "status": "mismatch" if bad else "ok"})
            for f in bad:
                findings.append(self._f("NAME_MISMATCH", f"Name '{f.value}' does not match the application ('{ref.value}').",
                                        [ref.cite(), f.cite()],
                                        ask="an explanation of the name difference (and supporting document if the name changed)"))

        # 5. date of birth
        if kind == "individual":
            dobs = [first(t, "dob") for t in ("application", "passport", "emirates_id")]
            dobs = [d for d in dobs if d]
            distinct = {parse_date(d.value) for d in dobs}
            checklist.append({"item": "date of birth consistent", "status": "mismatch" if len(distinct) > 1 else "ok"})
            if len(distinct) > 1:
                findings.append(self._f("DOB_MISMATCH", "Date of birth differs between documents: "
                                        + ", ".join(f"{d.value} ({d.file})" for d in dobs) + ".",
                                        [d.cite() for d in dobs], ask="confirmation of your date of birth"))

        # 6. address
        if kind == "individual" and app and poa:
            a, p = app.fields.get("address"), first("proof_of_address", "address")
            if a and p:
                score = fuzz.token_set_ratio(norm_addr(a.value), norm_addr(p.value))
                ok = score >= self.r["address_match_min"]
                checklist.append({"item": "proof of address matches application", "status": "ok" if ok else "mismatch"})
                if not ok:
                    findings.append(self._f("ADDRESS_MISMATCH", f"Utility bill address '{p.value}' differs from the "
                                            f"application address '{a.value}'.", [a.cite(), p.cite()],
                                            ask="a proof of address for your current residential address, or an updated address"))

        # 7. employer
        if kind == "individual":
            sources = []
            for t, f in (("application", "employer"), ("salary_certificate", "employer"), ("source_of_wealth", "employer")):
                x = first(t, f)
                if x:
                    sources.append(x)
            for d in by.get("bank_statement", []):
                sources += d.lists.get("salary_payers", [])[:1]
            groups = {}
            for s in sources:
                key = next((k for k in groups if fuzz.token_set_ratio(norm_org(k), norm_org(s.value)) >= self.r["employer_match_min"]), s.value)
                groups.setdefault(key, []).append(s)
            checklist.append({"item": "employer consistent", "status": "mismatch" if len(groups) > 1 else "ok"})
            if len(groups) > 1:
                findings.append(self._f("EMPLOYER_MISMATCH", "Employer differs between documents: "
                                        + "; ".join(f"'{k}' in " + ", ".join(x.file for x in v) for k, v in groups.items()) + ".",
                                        [x.cite() for v in groups.values() for x in v],
                                        ask="an explanation of your employment history (e.g. a letter from your current employer)"))

        # 8. stated salary in SoW vs certificate
        if kind == "individual":
            a, b = first("source_of_wealth", "salary"), first("salary_certificate", "salary")
            if a and b and money(a.value) and money(b.value):
                diff = abs(money(a.value) - money(b.value)) / money(b.value) * 100
                ok = diff <= self.r["salary_tolerance_pct"]
                checklist.append({"item": "source of wealth matches salary evidence", "status": "ok" if ok else "mismatch"})
                if not ok:
                    findings.append(self._f("SOW_INCONSISTENT", f"Source-of-wealth letter states AED {a.value}/month; "
                                            f"salary certificate shows {b.value}.", [a.cite(), b.cite()],
                                            ask="evidence for the salary stated in your source-of-wealth letter"))

        # 9. PEP
        pep = first("application", "pep")
        is_pep = bool(pep and pep.value.strip().lower().startswith("y"))
        checklist.append({"item": "PEP status", "status": "PEP - EDD needed" if is_pep else "not PEP"})
        if is_pep:
            findings.append(self._f("PEP_EDD", "Client declares PEP status: enhanced due diligence and senior "
                                    "management approval needed before onboarding.", [pep.cite()],
                                    ask="details of your public role and dates"))

        # 10. watchlist
        names = []
        if app and "full_name" in app.fields:
            names.append(app.fields["full_name"])
        for d in by.get("ubo_register", []):
            names += [Field(o.value.split("|")[0], o.file, o.line) for o in d.lists.get("owners", [])]
        hits = []
        for n in names:
            for w in self.watchlist:
                sc = fuzz.token_sort_ratio(norm_name(n.value), norm_name(w))
                if sc >= self.r["watchlist_match_min"]:
                    hits.append((n, w, sc))
        checklist.append({"item": "watchlist screening", "status": "possible match" if hits else "clear"})
        for n, w, sc in hits:
            findings.append(self._f("SANCTIONS_POSSIBLE_MATCH", f"'{n.value}' is a {sc:.0f}% match to watchlist entry "
                                    f"'{w}'. A compliance officer must review before anything else happens.", [n.cite()]))

        # 11. beneficial owners (corporate)
        if kind == "corporate":
            owners = [o for d in by.get("ubo_register", []) for o in d.lists.get("owners", [])]
            ids = [d.fields["full_name"].value for d in by.get("passport", []) if "full_name" in d.fields]
            missing = []
            for o in owners:
                name, pct = o.value.split("|")
                pct = money(pct)
                if pct is None:
                    continue
                if pct >= self.r["ubo_threshold_pct"] and not any(
                        fuzz.token_sort_ratio(norm_name(name), norm_name(i)) >= self.r["name_match_min"] for i in ids):
                    missing.append((name, pct, o))
            checklist.append({"item": f"ID for every owner >= {self.r['ubo_threshold_pct']}%",
                              "status": "missing" if missing else "ok"})
            for name, pct, o in missing:
                findings.append(self._f("UBO_ID_MISSING", f"Beneficial owner {name} ({pct:.0f}%) has no passport in the pack.",
                                        [o.cite()], ask=f"a passport copy for {name}"))
        return kind, findings, checklist
