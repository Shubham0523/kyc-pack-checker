"""Score the checker against the ground truth that ships with each synthetic pack."""
from __future__ import annotations

import json
from pathlib import Path

from .pipeline import run_pack


def evaluate(packs_dir, provider="offline", api_key=None, model=None, audit_path="runs/eval-audit.jsonl", transport=None):
    rows, tp, fp, fn = [], 0, 0, 0
    leaks_total, payloads_total = 0, 0
    for pack in sorted(p for p in Path(packs_dir).iterdir() if p.is_dir()):
        truth = json.loads((pack / "truth.json").read_text())
        r = run_pack(pack, provider=provider, api_key=api_key, model=model, as_of=truth["as_of"],
                     audit_path=audit_path, transport=transport)
        got, exp = {f.code for f in r.findings}, set(truth["expected"])
        t, p, n = len(got & exp), len(got - exp), len(exp - got)
        tp, fp, fn = tp + t, fp + p, fn + n
        # Leak test uses the generator's full list of PII, not the detector's own list.
        leaked = sorted({v for pl in r.outbound_payloads for v in truth["pii_values"] if v.lower() in pl.lower()})
        leaks_total += len(leaked)
        payloads_total += len(r.outbound_payloads)
        rows.append({"pack": pack.name, "expected": sorted(exp), "found": sorted(got),
                     "missed": sorted(exp - got), "extra": sorted(got - exp), "status": r.status,
                     "seconds": r.seconds, "llm_calls": r.llm_calls, "pii_replacements": sum(r.pii_masked.values()),
                     "leaked_values": len(leaked)})
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    clean_packs = [r for r in rows if not r["expected"]]
    return {
        "provider": provider,
        "packs": len(rows),
        "seeded_issues": tp + fn,
        "caught": tp,
        "missed": fn,
        "false_alarms": fp,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "clean_packs_passed": sum(1 for r in clean_packs if not r["found"]),
        "clean_packs": len(clean_packs),
        "outbound_llm_payloads": payloads_total,
        "raw_pii_values_in_payloads": leaks_total,
        "avg_seconds_per_pack": round(sum(r["seconds"] for r in rows) / len(rows), 3),
        "rows": rows,
    }


def eval_markdown(res: dict) -> str:
    out = [f"## Eval: provider = {res['provider']}", "",
           f"- Packs: {res['packs']} ({res['clean_packs']} clean, {res['packs'] - res['clean_packs']} with seeded issues)",
           f"- Seeded issues caught: **{res['caught']}/{res['seeded_issues']}** (recall {res['recall']:.0%})",
           f"- False alarms: **{res['false_alarms']}** (precision {res['precision']:.0%})",
           f"- Clean packs passed with no findings: {res['clean_packs_passed']}/{res['clean_packs']}",
           f"- LLM payloads sent: {res['outbound_llm_payloads']}; raw PII values found in them: **{res['raw_pii_values_in_payloads']}**",
           f"- Average time per pack: {res['avg_seconds_per_pack']}s", "",
           "| Pack | Expected | Found | Missed | Extra |", "|---|---|---|---|---|"]
    for r in res["rows"]:
        out.append(f"| {r['pack']} | {', '.join(r['expected']) or '-'} | {', '.join(r['found']) or '-'} | "
                   f"{', '.join(r['missed']) or '-'} | {', '.join(r['extra']) or '-'} |")
    return "\n".join(out)
