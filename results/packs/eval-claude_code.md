## Eval: provider = claude_code

- Packs: 12 (3 clean, 9 with seeded issues)
- Seeded issues caught: **14/14** (recall 100%)
- False alarms: **0** (precision 100%)
- Clean packs passed with no findings: 3/3
- LLM payloads sent: 20; raw PII values found in them: **0**
- Average time per pack: 9.812s

| Pack | Expected | Found | Missed | Extra |
|---|---|---|---|---|
| 01_aisha_clean | - | - | - | - |
| 02_layla_stale_address_employer | EMPLOYER_MISMATCH, POA_STALE | EMPLOYER_MISMATCH, POA_STALE | - | - |
| 03_omar_expired_missing_bank | DOC_MISSING:bank_statement, ID_EXPIRED | DOC_MISSING:bank_statement, ID_EXPIRED | - | - |
| 04_mohammed_dob_mismatch | DOB_MISMATCH | DOB_MISMATCH | - | - |
| 05_sara_pep_sow_gap | PEP_EDD, SOW_INCONSISTENT | PEP_EDD, SOW_INCONSISTENT | - | - |
| 06_viktor_watchlist | SANCTIONS_POSSIBLE_MATCH | SANCTIONS_POSSIBLE_MATCH | - | - |
| 07_saffron_corporate_clean | - | - | - | - |
| 08_cobalt_corporate_ubo_gap | LICENCE_EXPIRED, UBO_ID_MISSING | LICENCE_EXPIRED, UBO_ID_MISSING | - | - |
| 09_priya_address_mismatch | ADDRESS_MISMATCH | ADDRESS_MISMATCH | - | - |
| 10_fatima_variants_clean | - | - | - | - |
| 11_daniel_name_mismatch | NAME_MISMATCH | NAME_MISMATCH | - | - |
| 12_chen_missing_poa_sow | DOC_MISSING:proof_of_address, DOC_MISSING:source_of_wealth | DOC_MISSING:proof_of_address, DOC_MISSING:source_of_wealth | - | - |
