import json
from pathlib import Path

import httpx
import pytest

from kyc_checker.audit import AuditLog
from kyc_checker.evaluate import evaluate
from kyc_checker.llm import LLMClient
from kyc_checker.pii import LeakBlocked, PIIProxy, Vault
from kyc_checker.pipeline import run_pack

ROOT = Path(__file__).resolve().parent.parent
PACKS = ROOT / "samples" / "packs"
HOLDOUT = ROOT / "samples" / "holdout"

TEXT = """Full Name: Layla Mansour
Passport No: P7731045
Emirates ID: 784-1988-7731045-1
IBAN: AE07 0331 2345 6789 0123 456
I, Layla Mansour, confirm my salary. MANSOUR is my surname."""


def test_mask_roundtrip_and_determinism():
    px = PIIProxy(Vault())
    px.learn(TEXT)
    masked, counts = px.mask(TEXT)
    for raw in ["Layla", "Mansour", "MANSOUR", "P7731045", "784-1988-7731045-1", "AE07 0331"]:
        assert raw.lower() not in masked.lower()
    assert counts["PERSON"] >= 3
    assert px.unmask(masked) .count("Layla Mansour") == 2
    again, _ = px.mask(TEXT)
    assert again == masked  # same value -> same token


def test_leak_guard_blocks_raw_values():
    px = PIIProxy(Vault())
    px.learn(TEXT)
    client = LLMClient("groq", api_key="test", proxy=px, transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with pytest.raises(LeakBlocked):
        client.complete("sys", "please process passport P7731045")


def test_audit_chain_detects_tampering(tmp_path):
    log = AuditLog(tmp_path / "a.jsonl")
    for i in range(3):
        log.write("event", n=i)
    assert log.verify()[0]
    lines = (tmp_path / "a.jsonl").read_text().splitlines()
    e = json.loads(lines[1]); e["details"]["n"] = 99
    lines[1] = json.dumps(e, sort_keys=True)
    (tmp_path / "a.jsonl").write_text("\n".join(lines) + "\n")
    ok, msg = log.verify()
    assert not ok and "entry 2" in msg


def test_offline_eval_on_main_set(tmp_path):
    res = evaluate(PACKS, audit_path=tmp_path / "a.jsonl")
    assert res["recall"] == 1.0 and res["precision"] == 1.0


def test_masking_covers_unfamiliar_templates():
    from kyc_checker.extract import read_pack
    for base in (PACKS, HOLDOUT):
        for pack in sorted(p for p in base.iterdir() if p.is_dir()):
            truth = json.loads((pack / "truth.json").read_text())
            docs = read_pack(pack)
            px = PIIProxy(Vault())
            for d in docs:
                px.learn(d.text)
            masked = "\n".join(px.mask(d.numbered())[0] for d in docs).lower()
            assert not [v for v in truth["pii_values"] if v.lower() in masked], pack.name


def test_groq_request_shape_and_no_pii(tmp_path):
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        body = json.loads(request.content)
        if body.get("response_format"):
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"documents": []}'}}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": "Dear client, please send the items."}}]})

    rep = run_pack(PACKS / "02_layla_stale_address_employer", provider="groq", api_key="gsk_test",
                   audit_path=tmp_path / "a.jsonl", transport=httpx.MockTransport(handler))
    assert seen and str(seen[0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer gsk_test"
    truth = json.loads((PACKS / "02_layla_stale_address_employer" / "truth.json").read_text())
    for req in seen:
        payload = req.content.decode().lower()
        assert not [v for v in truth["pii_values"] if v.lower() in payload]
    assert rep.llm_calls >= 1
