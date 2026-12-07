"""Run one onboarding pack end to end."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from .audit import AuditLog
from .checks import Checker, Finding, parse_date
from .extract import LLMExtractor, RulesExtractor, read_pack
from .llm import LLMClient
from .pii import PIIProxy, Vault

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CHECKLIST = ROOT / "checklist.yaml"
DEFAULT_WATCHLIST = ROOT / "samples" / "watchlist.csv"

EMAIL_SYSTEM = (
    "You draft short, polite client emails for a wealth manager's onboarding team. Personal values are "
    "tokens like <<PERSON_ab12cd>>; keep tokens exactly as written. Plain text, no markdown, under 160 words. "
    "Do not mention internal risk terms (PEP, sanctions, watchlist, EDD). Do not invent requirements."
)


def load_watchlist(path=DEFAULT_WATCHLIST) -> list[str]:
    p = Path(path)
    if not p.exists():
        return []
    return [l.strip() for l in p.read_text().splitlines() if l.strip() and not l.startswith("#") and l.strip() != "name"]


@dataclass
class Report:
    pack: str
    kind: str
    extractor: str
    findings: list[Finding]
    checklist: list[dict]
    email: str
    status: str
    pii_masked: dict = field(default_factory=dict)
    masked_preview: dict = field(default_factory=dict)
    llm_calls: int = 0
    seconds: float = 0.0
    outbound_payloads: list[str] = field(default_factory=list)

    def to_dict(self):
        d = self.__dict__.copy()
        d["findings"] = [f.to_dict() for f in self.findings]
        d.pop("outbound_payloads")
        return d


def template_email(name: str, findings: list[Finding]) -> str:
    asks = []
    for f in findings:
        if f.ask_client and f.ask_client not in asks:
            asks.append(f.ask_client)
    first = name.split()[0].title() if name else "there"
    if not asks:
        return (f"Dear {first},\n\nThank you for sending your documents. Everything we need is in place and "
                "your application is now with our team for final review.\n\nKind regards,\nClient Onboarding")
    lines = "\n".join(f"  {i}. {a[0].upper() + a[1:]}" for i, a in enumerate(asks, 1))
    return (f"Dear {first},\n\nThank you for sending your onboarding documents. To complete our review, "
            f"could you please send us:\n\n{lines}\n\nYou can reply to this email with the files attached. "
            "If anything is unclear, just let us know.\n\nKind regards,\nClient Onboarding")


def run_pack(folder, provider: str = "offline", api_key: str | None = None, model: str | None = None,
             checklist_path=DEFAULT_CHECKLIST, watchlist_path=DEFAULT_WATCHLIST, as_of: str | None = None,
             audit_path="runs/audit.jsonl", vault_path=":memory:", transport=None) -> Report:
    t0 = time.time()
    folder = Path(folder)
    cfg = yaml.safe_load(Path(checklist_path).read_text())
    audit = AuditLog(audit_path)
    proxy = PIIProxy(Vault(vault_path))
    docs = read_pack(folder)
    audit.write("pack_loaded", pack=folder.name, documents=len(docs))

    for d in docs:
        proxy.learn(d.text)
    preview, counts = {}, {}
    for d in docs:
        masked, c = proxy.mask(d.numbered())
        preview[d.file] = masked
        for k, v in c.items():
            counts[k] = counts.get(k, 0) + v
    audit.write("pii_masked", pack=folder.name, values=len(proxy.found), replacements=counts)

    client = None
    if provider == "offline":
        extractor = RulesExtractor()
    else:
        client = LLMClient(provider, api_key=api_key, model=model, proxy=proxy, audit=audit, transport=transport)
        extractor = LLMExtractor(client, proxy)
    docs = extractor.extract_pack(docs) if hasattr(extractor, "extract_pack") else [extractor.extract(d) for d in docs]

    checker = Checker(cfg, load_watchlist(watchlist_path), parse_date(as_of) if as_of else None)
    kind, findings, checklist = checker.run(docs)
    audit.write("checks_run", pack=folder.name, extractor=extractor.name,
                findings=[f.code for f in findings])

    app = next((d for d in docs if d.doc_type == "application"), None)
    name = ""
    if app:
        f = app.fields.get("full_name") or app.fields.get("company_name")
        name = f.value if f else ""
        if kind == "corporate":
            sig = next((l.split(":", 1)[1].strip() for l in app.lines if l.lower().startswith("authorised signatory")), "")
            name = sig or name

    blocked_only = all(f.code == "SANCTIONS_POSSIBLE_MATCH" for f in findings) and findings
    if any(f.code == "SANCTIONS_POSSIBLE_MATCH" for f in findings):
        email = ("[No client email drafted: possible watchlist match. Escalate to the compliance officer "
                 "before contacting the client.]")
    elif client is not None and findings:
        masked_name, _ = proxy.mask(name)
        asks = [f.ask_client for f in findings if f.ask_client]
        masked_asks = [proxy.mask(a)[0] for a in asks]
        prompt = (f"Client name: {masked_name}\nItems to request from the client:\n"
                  + "\n".join(f"- {a}" for a in masked_asks)
                  + "\nWrite the email, addressed to the client by first name, signed 'Client Onboarding'.")
        email = proxy.unmask(client.complete(EMAIL_SYSTEM, prompt))
    else:
        email = template_email(name, findings)
    audit.write("email_drafted", pack=folder.name, by="llm" if client and findings else "template",
                awaiting="human approval")

    blockers = [f for f in findings if f.severity == "blocker"]
    status = "escalate" if any(f.code == "SANCTIONS_POSSIBLE_MATCH" for f in findings) else (
        "blocked" if blockers else ("needs info" if findings else "ready for review"))
    del blocked_only
    return Report(
        pack=folder.name, kind=kind, extractor=extractor.name, findings=findings, checklist=checklist,
        email=email, status=status, pii_masked=counts, masked_preview=preview,
        llm_calls=client.calls if client else 0, seconds=round(time.time() - t0, 3),
        outbound_payloads=client.sent_payloads if client else [],
    )


def report_markdown(r: Report) -> str:
    out = [f"# KYC pack review: {r.pack}", "",
           f"- Client type: {r.kind}", f"- Status: **{r.status}**", f"- Extractor: {r.extractor}",
           f"- Time: {r.seconds}s", "", "## Checklist", "", "| Item | Status |", "|---|---|"]
    out += [f"| {c['item']} | {c['status']} |" for c in r.checklist]
    out += ["", "## Findings", ""]
    if not r.findings:
        out.append("None.")
    for f in r.findings:
        out.append(f"- **{f.code}** ({f.severity}): {f.message}  ")
        out.append(f"  Evidence: {'; '.join(f.evidence) or '-'}")
    out += ["", "## Draft email (needs human approval)", "", "```", r.email, "```", "",
            "_Synthetic data. Demo only. Not legal or compliance advice._"]
    return "\n".join(out)
