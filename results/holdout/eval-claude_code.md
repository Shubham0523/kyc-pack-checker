## Eval: provider = claude_code

- Packs: 6 (2 clean, 4 with seeded issues)
- Seeded issues caught: **5/5** (recall 100%)
- False alarms: **0** (precision 100%)
- Clean packs passed with no findings: 2/2
- LLM payloads sent: 10; raw PII values found in them: **0**
- Average time per pack: 9.853s

| Pack | Expected | Found | Missed | Extra |
|---|---|---|---|---|
| h1_nadia_clean | - | - | - | - |
| h2_yusuf_stale_employer | EMPLOYER_MISMATCH, POA_STALE | EMPLOYER_MISMATCH, POA_STALE | - | - |
| h3_grace_expired | ID_EXPIRED | ID_EXPIRED | - | - |
| h4_rami_salary_gap | SOW_INCONSISTENT | SOW_INCONSISTENT | - | - |
| h5_lina_dob | DOB_MISMATCH | DOB_MISMATCH | - | - |
| h6_mohammad_variants_clean | - | - | - | - |
