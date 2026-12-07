"""Command line: kyc-check {generate,run,eval,audit}"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .audit import AuditLog
from .evaluate import eval_markdown, evaluate
from .llm import PROVIDERS
from .pipeline import ROOT, report_markdown, run_pack
from .synth import generate, generate_holdout

PROVIDER_CHOICES = ["offline"] + list(PROVIDERS)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kyc-check", description="First-pass checker for KYC onboarding packs.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="(re)build the synthetic sample packs")
    g.add_argument("--out", default=str(ROOT / "samples" / "packs"))

    r = sub.add_parser("run", help="check one pack folder of PDFs")
    r.add_argument("pack")
    r.add_argument("--provider", choices=PROVIDER_CHOICES, default="offline")
    r.add_argument("--model")
    r.add_argument("--as-of", help="review date, YYYY-MM-DD (default from checklist.yaml)")
    r.add_argument("--json", action="store_true")
    r.add_argument("--show-masked", action="store_true", help="print what the LLM would see")
    r.add_argument("--audit", default="runs/audit.jsonl")

    e = sub.add_parser("eval", help="score against ground truth for every sample pack")
    e.add_argument("--packs", default=str(ROOT / "samples" / "packs"))
    e.add_argument("--provider", choices=PROVIDER_CHOICES, default="offline")
    e.add_argument("--model")
    e.add_argument("--out", help="write markdown + json results here")

    a = sub.add_parser("audit", help="verify the audit log hash chain")
    a.add_argument("--log", default="runs/audit.jsonl")

    args = ap.parse_args(argv)
    if args.cmd == "generate":
        idx = generate(Path(args.out))
        print(f"wrote {len(idx)} synthetic packs to {args.out}")
        n = generate_holdout(Path(args.out).parent / "holdout")
        print(f"wrote {n} holdout packs (different templates) to {Path(args.out).parent / 'holdout'}")
    elif args.cmd == "run":
        rep = run_pack(args.pack, provider=args.provider, model=args.model, as_of=args.as_of, audit_path=args.audit)
        if args.json:
            print(json.dumps(rep.to_dict(), indent=2))
        else:
            print(report_markdown(rep))
            if args.show_masked:
                print("\n## What the LLM sees (masked)\n")
                for f, t in rep.masked_preview.items():
                    print(f"--- {f}\n{t}\n")
    elif args.cmd == "eval":
        res = evaluate(args.packs, provider=args.provider, model=args.model)
        md = eval_markdown(res)
        print(md)
        if args.out:
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            (out / f"eval-{args.provider}.md").write_text(md + "\n")
            (out / f"eval-{args.provider}.json").write_text(json.dumps(res, indent=2))
    elif args.cmd == "audit":
        ok, msg = AuditLog(args.log).verify()
        print(("OK: " if ok else "TAMPERED: ") + msg)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
