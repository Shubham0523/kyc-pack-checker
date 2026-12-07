"""Streamlit demo: streamlit run app.py"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from kyc_checker.audit import AuditLog
from kyc_checker.llm import PROVIDERS
from kyc_checker.pipeline import run_pack

ROOT = Path(__file__).parent
SAMPLES = {**{p.name: p for p in sorted((ROOT / "samples" / "packs").iterdir()) if p.is_dir()},
           **{p.name: p for p in sorted((ROOT / "samples" / "holdout").iterdir()) if p.is_dir()}}
AUDIT = ROOT / "runs" / "app-audit.jsonl"

st.set_page_config(page_title="KYC Pack Checker", layout="wide")
st.title("KYC Pack Checker")
st.caption("First-pass review of a client onboarding pack: gaps, mismatches, expiry, and a draft follow-up email "
           "for a person to approve. **All sample data is synthetic.** Not legal or compliance advice.")

with st.sidebar:
    st.header("AI provider")
    options = ["offline"] + [p for p in PROVIDERS if p != "claude_code"]
    labels = {"offline": "Offline rules (no key, nothing leaves this machine)", "groq": "Groq (free tier)",
              "gemini": "Google Gemini (free tier)", "anthropic": "Anthropic Claude", "openai": "OpenAI",
              "custom": "OpenAI-compatible URL (e.g. local Ollama)"}
    provider = st.selectbox("Provider", options, format_func=lambda x: labels.get(x, x))
    key, model = None, None
    if provider != "offline":
        key = st.text_input("Your API key", type="password",
                            help="Kept in this browser session only. Never written to disk or logs.")
        model = st.text_input("Model (optional)", placeholder=PROVIDERS[provider]["model"]) or None
        st.info("Names, ID numbers, IBANs, dates of birth and addresses are swapped for tokens before "
                "anything is sent. A guard blocks the request if a raw value slips through.")
    as_of = st.text_input("Review date", value="2026-12-01")

c1, c2 = st.columns([2, 3])
with c1:
    source = st.radio("Pack", ["Sample pack", "Upload PDFs"], horizontal=True)
    folder = None
    if source == "Sample pack":
        name = st.selectbox("Sample", list(SAMPLES))
        folder = SAMPLES[name]
        truth = json.loads((folder / "truth.json").read_text())
        st.write(f"_Scenario:_ {truth['story']}")
        st.write("Files: " + ", ".join(p.name for p in sorted(folder.glob('*.pdf'))))
    else:
        files = st.file_uploader("Onboarding documents (text PDFs)", type="pdf", accept_multiple_files=True)
        if files:
            tmp = Path(tempfile.mkdtemp())
            for f in files:
                (tmp / f.name).write_bytes(f.getvalue())
            folder = tmp
    go = st.button("Check pack", type="primary", disabled=folder is None)

if go and folder is not None:
    try:
        with st.spinner("Reading documents..."):
            st.session_state.rep = run_pack(folder, provider=provider, api_key=key, model=model,
                                            as_of=as_of, audit_path=AUDIT)
    except Exception as e:  # show errors in the UI instead of a stack trace
        st.error(f"{type(e).__name__}: {e}")

rep = st.session_state.get("rep")
if rep:
    with c2:
        color = {"ready for review": "green", "needs info": "orange", "blocked": "red", "escalate": "red"}[rep.status]
        st.markdown(f"### Status: :{color}[{rep.status}]")
        st.caption(f"{rep.kind} client · {rep.extractor} · {rep.seconds}s · {rep.llm_calls} LLM call(s)")
        t1, t2, t3, t4, t5 = st.tabs(["Findings", "Checklist", "Draft email", "What the AI saw", "Audit log"])
        with t1:
            if not rep.findings:
                st.success("No issues found.")
            for f in rep.findings:
                icon = {"blocker": "🛑", "high": "⚠️", "review": "🔎"}.get(f.severity, "•")
                st.markdown(f"{icon} **{f.code}** ({f.severity}): {f.message}")
                st.caption("Evidence: " + "; ".join(f.evidence))
        with t2:
            st.dataframe(pd.DataFrame(rep.checklist), hide_index=True, use_container_width=True)
        with t3:
            text = st.text_area("Edit before sending", rep.email, height=300)
            if st.button("Approve draft"):
                AuditLog(AUDIT).write("email_approved", pack=rep.pack, edited=text != rep.email)
                st.success("Approved and logged. (This demo does not send email.)")
        with t4:
            st.write("Masked replacements: ", rep.pii_masked)
            f = st.selectbox("Document", list(rep.masked_preview))
            st.code(rep.masked_preview[f], language="text")
        with t5:
            ok, msg = AuditLog(AUDIT).verify()
            (st.success if ok else st.error)(f"Hash chain: {msg}")
            st.dataframe(pd.DataFrame(AuditLog(AUDIT).entries()[-15:])[["ts", "event", "details"]],
                         hide_index=True, use_container_width=True)
