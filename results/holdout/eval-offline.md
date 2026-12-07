## Eval: provider = offline

- Packs: 6 (2 clean, 4 with seeded issues)
- Seeded issues caught: **0/5** (recall 0%)
- False alarms: **18** (precision 0%)
- Clean packs passed with no findings: 0/2
- LLM payloads sent: 0; raw PII values found in them: **0**
- Average time per pack: 0.008s

| Pack | Expected | Found | Missed | Extra |
|---|---|---|---|---|
| h1_nadia_clean | - | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth | - | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth |
| h2_yusuf_stale_employer | EMPLOYER_MISMATCH, POA_STALE | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth | EMPLOYER_MISMATCH, POA_STALE | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth |
| h3_grace_expired | ID_EXPIRED | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth | ID_EXPIRED | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth |
| h4_rami_salary_gap | SOW_INCONSISTENT | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth | SOW_INCONSISTENT | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth |
| h5_lina_dob | DOB_MISMATCH | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth | DOB_MISMATCH | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth |
| h6_mohammad_variants_clean | - | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth | - | DOC_MISSING:bank_statement, DOC_MISSING:emirates_id, DOC_MISSING:source_of_wealth |
