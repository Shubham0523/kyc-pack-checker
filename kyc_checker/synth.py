"""Generate synthetic KYC onboarding packs (PDFs) with ground-truth labels.

Every person, company, bank, utility and ID number here is invented.
Every page carries a SYNTHETIC banner. Nothing is derived from real data.
"""
from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

BANNER = "SYNTHETIC DOCUMENT - GENERATED FOR A SOFTWARE DEMO - NOT A REAL RECORD"
AS_OF = "2026-12-01"

BASE = {
    "given": "Aisha",
    "surname": "Rahman",
    "dob": "14 Feb 1990",
    "nationality": "Jordanian",
    "passport_no": "N4829173",
    "passport_expiry": "03 Sep 2031",
    "eid": "784-1990-4829173-2",
    "eid_expiry": "11 Jan 2028",
    "address": "Apartment 1204, Palm Crest Tower, Marina Walk, Dubai",
    "email": "aisha.rahman@example.com",
    "phone": "+971 50 123 4567",
    "employer": "Harbour Line Shipping LLC",
    "occupation": "Operations Manager",
    "salary": 38000,
    "iban": "AE07 0331 2345 6789 0123 456",
    "poa_date": "18 Oct 2026",
    "investment": 1500000,
    "pep": "No",
    "sow_style": "a",
    "since": 2016,
}


def person(**kw):
    p = copy.deepcopy(BASE)
    p.update(kw)
    p.setdefault("full", f"{p['given']} {p['surname']}")
    for k in ("passport_name", "eid_name", "poa_name", "bank_name", "payslip_name", "sow_name"):
        p.setdefault(k, None)
    for k in ("eid_dob", "poa_address", "payslip_employer", "bank_employer", "sow_employer", "sow_salary"):
        p.setdefault(k, None)
    return p


# ---------- document renderers: each returns (title, list of lines) ----------

def application(p):
    return "CLIENT ONBOARDING APPLICATION - INDIVIDUAL", [
        "Meridian Example Wealth (DIFC) Ltd - fictional firm",
        "",
        f"Full Name: {p['full']}",
        f"Date of Birth: {p['dob']}",
        f"Nationality: {p['nationality']}",
        f"Passport Number: {p['passport_no']}",
        f"Emirates ID: {p['eid']}",
        f"Residential Address: {p['address']}",
        f"Email: {p['email']}",
        f"Mobile: {p['phone']}",
        f"Employer: {p['employer']}",
        f"Occupation: {p['occupation']}",
        f"Expected Investment: AED {p['investment']:,}",
        f"Politically Exposed Person: {p['pep']}",
        "",
        "I confirm the information above is true and complete.",
    ]


def passport(p):
    given, surname = (p["passport_name"] or (p["given"], p["surname"]))
    return "PASSPORT - DATA PAGE (SPECIMEN)", [
        "Republic of Exemplaria - fictional issuing state",
        f"Surname: {surname.upper()}",
        f"Given Names: {given.upper()}",
        f"Nationality: {p['nationality']}",
        f"Date of Birth: {p['dob']}",
        f"Passport No: {p['passport_no']}",
        f"Date of Expiry: {p['passport_expiry']}",
    ]


def emirates_id(p):
    return "RESIDENT IDENTITY CARD (SPECIMEN)", [
        f"ID Number: {p['eid']}",
        f"Name: {p['eid_name'] or p['full']}",
        f"Date of Birth: {p['eid_dob'] or p['dob']}",
        f"Expiry Date: {p['eid_expiry']}",
    ]


def utility_bill(p):
    return "UTILITY BILL", [
        "Gulf Example Utilities (fictional provider)",
        f"Account Holder: {p['poa_name'] or p['full']}",
        f"Service Address: {p['poa_address'] or p['address']}",
        f"Bill Date: {p['poa_date']}",
        "Electricity: AED 412.50",
        "Water: AED 96.20",
        "Total Due: AED 508.70",
    ]


def bank_statement(p):
    emp = p["bank_employer"] or p["payslip_employer"] or p["employer"]
    sal = f"{p['salary']:,}.00"
    return "BANK STATEMENT", [
        "Example Bank PJSC (fictional bank)",
        f"Account Holder: {p['bank_name'] or p['full']}",
        f"IBAN: {p['iban']}",
        "Statement Period: 01 Aug 2026 to 31 Oct 2026",
        "",
        "Date | Description | Amount (AED)",
        f"28 Aug 2026 | Salary credit from {emp} | {sal}",
        "02 Sep 2026 | Card purchase Example Grocers | -1,245.30",
        f"28 Sep 2026 | Salary credit from {emp} | {sal}",
        "05 Oct 2026 | Rent transfer | -9,500.00",
        f"28 Oct 2026 | Salary credit from {emp} | {sal}",
        "Closing Balance: AED 412,880.15",
    ]


def salary_certificate(p):
    emp = p["payslip_employer"] or p["employer"]
    return "SALARY CERTIFICATE", [
        f"Issued by: {emp}",
        "Date: 20 Nov 2026",
        "To whom it may concern,",
        f"Employee Name: {p['payslip_name'] or p['full']}",
        f"Employer: {emp}",
        f"Designation: {p['occupation']}",
        f"Monthly Salary: AED {p['salary']:,}",
        "This certificate is issued at the employee's request.",
    ]


def sow_letter(p):
    emp = p["sow_employer"] or p["employer"]
    sal = p["sow_salary"] or p["salary"]
    name = p["sow_name"] or p["full"]
    years = 2026 - p["since"]
    if p["sow_style"] == "a":
        body = [
            f"I, {name}, confirm that my wealth comes mainly from my salary as",
            f"{p['occupation']} at {emp}, where I have worked since {p['since']}.",
            f"My current salary is AED {sal:,} per month. I have saved steadily",
            "over this period and hold the savings in my bank account.",
        ]
    elif p["sow_style"] == "b":
        body = [
            f"My savings were built up over {years} years of employment.",
            f"I am currently employed by {emp} as {p['occupation']},",
            f"earning AED {sal:,} monthly. I also received a gift from my",
            "parents in 2021 which is documented separately.",
        ]
    else:  # "c": PEP case
        body = [
            "My wealth comes from two sources. First, my late father's estate,",
            "which was distributed in 2019. Second, my earnings with",
            f"{emp} (AED {sal:,} per month).",
            "I previously served on a government advisory board until 2024.",
        ]
    return "SOURCE OF WEALTH DECLARATION", [f"Declarant: {name}", ""] + body + ["", "Signed by the declarant."]


def corp_application(c):
    lines = [
        "Meridian Example Wealth (DIFC) Ltd - fictional firm",
        "",
        f"Company Name: {c['company']}",
        f"Licence Number: {c['licence_no']}",
        f"Registered Address: {c['address']}",
        f"Authorised Signatory: {c['signatory']}",
        f"Expected Investment: AED {c['investment']:,}",
        "Politically Exposed Person: No",
    ]
    return "CLIENT ONBOARDING APPLICATION - CORPORATE", lines


def trade_licence(c):
    return "COMMERCIAL LICENCE (SPECIMEN)", [
        "Example Free Zone Authority (fictional)",
        f"Company Name: {c['licence_company'] or c['company']}",
        f"Licence Number: {c['licence_no']}",
        f"Expiry Date: {c['licence_expiry']}",
        "Activity: General Trading",
    ]


def ubo_register(c):
    lines = [f"Company Name: {c['company']}", "", "Shareholder | Nationality | Ownership"]
    for u in c["ubos"]:
        lines.append(f"{u['full']} | {u['nationality']} | {u['pct']}%")
    return "REGISTER OF BENEFICIAL OWNERS", lines


def corp_bank(c):
    return "BANK STATEMENT", [
        "Example Bank PJSC (fictional bank)",
        f"Account Holder: {c['company']}",
        f"IBAN: {c['iban']}",
        "Statement Period: 01 Aug 2026 to 31 Oct 2026",
        "Date | Description | Amount (AED)",
        "12 Aug 2026 | Customer receipt INV-2231 | 240,000.00",
        "30 Sep 2026 | Supplier payment | -118,400.00",
        "Closing Balance: AED 2,904,115.00",
    ]


def ubo_passport(u):
    return "PASSPORT - DATA PAGE (SPECIMEN)", [
        "Republic of Exemplaria - fictional issuing state",
        f"Surname: {u['surname'].upper()}",
        f"Given Names: {u['given'].upper()}",
        f"Nationality: {u['nationality']}",
        f"Date of Birth: {u['dob']}",
        f"Passport No: {u['passport_no']}",
        f"Date of Expiry: {u['passport_expiry']}",
    ]


INDIVIDUAL_DOCS = {
    "application": application,
    "passport": passport,
    "emirates_id": emirates_id,
    "proof_of_address": utility_bill,
    "bank_statement": bank_statement,
    "salary_certificate": salary_certificate,
    "source_of_wealth": sow_letter,
}


def ind(pack_id, story, expected, omit=(), **kw):
    return {"id": pack_id, "kind": "individual", "story": story, "expected": expected, "omit": list(omit), "p": person(**kw)}


PACKS = [
    ind("01_aisha_clean", "Complete, consistent pack. Should pass with no findings.", []),
    ind(
        "02_layla_stale_address_employer",
        "Proof of address is 5 months old; source-of-wealth letter names a different employer from the payslip and salary credits.",
        ["POA_STALE", "EMPLOYER_MISMATCH"],
        given="Layla", surname="Mansour", email="layla.m@example.com", passport_no="P7731045",
        eid="784-1988-7731045-1", dob="02 Jun 1988", poa_date="02 Jul 2026",
        payslip_employer="Crescent Freight LLC", sow_style="b", since=2014,
    ),
    ind(
        "03_omar_expired_missing_bank",
        "Passport expired in October; no bank statement in the pack.",
        ["ID_EXPIRED", "DOC_MISSING:bank_statement"],
        omit=["bank_statement"], given="Omar", surname="Khalil", passport_no="K2210987",
        eid="784-1985-2210987-4", dob="21 Mar 1985", passport_expiry="15 Oct 2026",
    ),
    ind(
        "04_mohammed_dob_mismatch",
        "Name is transliterated differently across documents (Mohammed / Mohamed), which is fine; the date of birth on the ID card does not match.",
        ["DOB_MISMATCH"],
        given="Mohammed", surname="Al Farsi", passport_name=("Mohamed", "Al-Farsi"), eid_name="Mohamed Al Farsi",
        passport_no="F5590213", eid="784-1992-5590213-7", dob="09 Nov 1992", eid_dob="19 Nov 1992",
    ),
    ind(
        "05_sara_pep_sow_gap",
        "Client declares PEP status; the source-of-wealth letter states a salary double the salary certificate.",
        ["PEP_EDD", "SOW_INCONSISTENT"],
        given="Sara", surname="Haddad", pep="Yes", sow_style="c", salary=42000, sow_salary=85000,
        passport_no="H6612390", eid="784-1979-6612390-5", dob="30 Apr 1979",
    ),
    ind(
        "06_viktor_watchlist",
        "Name is a close match to an entry on the (synthetic) watchlist.",
        ["SANCTIONS_POSSIBLE_MATCH"],
        given="Viktor", surname="Drazenko", nationality="Exemplarian", passport_no="D9001284",
        eid="784-1975-9001284-3", dob="12 Dec 1975",
    ),
    ind(
        "09_priya_address_mismatch",
        "Utility bill is for a different address from the application.",
        ["ADDRESS_MISMATCH"],
        given="Priya", surname="Nair", nationality="Indian", passport_no="Z3349021", eid="784-1994-3349021-8",
        dob="05 Jul 1994", poa_address="Villa 18, Street 4, Al Barsha South, Dubai",
    ),
    ind(
        "10_fatima_variants_clean",
        "Harmless formatting differences only: surname-first passport, 'L.L.C.' vs 'LLC', 'Apt' vs 'Apartment'. Should pass.",
        [],
        given="Fatima", surname="Al Mansoori", passport_name=("Fatima", "Al Mansoori"), passport_no="M1182736",
        eid="784-1996-1182736-9", dob="17 Aug 1996", poa_address="Apt 1204, Palm Crest Tower, Marina Walk, Dubai",
        payslip_employer="Harbour Line Shipping L.L.C.",
    ),
    ind(
        "11_daniel_name_mismatch",
        "Surname on the passport differs from the application and other documents.",
        ["NAME_MISMATCH"],
        given="Daniel", surname="Okafor", passport_name=("Daniel", "Okonkwo"), nationality="Nigerian",
        passport_no="A0928374", eid="784-1987-0928374-6", dob="26 Jan 1987",
    ),
    ind(
        "12_chen_missing_poa_sow",
        "No proof of address and no source-of-wealth letter.",
        ["DOC_MISSING:proof_of_address", "DOC_MISSING:source_of_wealth"],
        omit=["proof_of_address", "source_of_wealth"], given="Wei", surname="Chen", nationality="Singaporean",
        passport_no="E7654321", eid="784-1983-7654321-0", dob="08 Sep 1983",
    ),
]

CORP = [
    {
        "id": "07_saffron_corporate_clean",
        "kind": "corporate",
        "story": "Corporate client, two beneficial owners, both identified. Should pass.",
        "expected": [],
        "c": {
            "company": "Saffron Example Trading FZ-LLC", "licence_company": None, "licence_no": "FZ-448812",
            "licence_expiry": "30 Jun 2027", "address": "Office 3102, Example Business Bay Tower, Dubai",
            "signatory": "Rania Saleh", "investment": 5000000, "iban": "AE45 0441 9988 7766 5544 332",
            "ubos": [
                {"given": "Rania", "surname": "Saleh", "full": "Rania Saleh", "nationality": "Lebanese", "pct": 60,
                 "dob": "11 May 1981", "passport_no": "L4455667", "passport_expiry": "20 Feb 2030"},
                {"given": "Karim", "surname": "Aziz", "full": "Karim Aziz", "nationality": "Egyptian", "pct": 40,
                 "dob": "02 Oct 1979", "passport_no": "G7788990", "passport_expiry": "14 Jul 2029"},
            ],
            "omit_ubo_passports": [],
        },
    },
    {
        "id": "08_cobalt_corporate_ubo_gap",
        "kind": "corporate",
        "story": "Licence expired; a 45% beneficial owner has no passport in the pack.",
        "expected": ["LICENCE_EXPIRED", "UBO_ID_MISSING"],
        "c": {
            "company": "Cobalt Example Holdings Ltd", "licence_company": None, "licence_no": "CL-990311",
            "licence_expiry": "31 Aug 2026", "address": "Unit 7, Example Gate Building, Dubai",
            "signatory": "James Whitford", "investment": 12000000, "iban": "AE88 0551 1122 3344 5566 778",
            "ubos": [
                {"given": "James", "surname": "Whitford", "full": "James Whitford", "nationality": "British", "pct": 55,
                 "dob": "23 Jan 1970", "passport_no": "B1029384", "passport_expiry": "09 Sep 2032"},
                {"given": "Elena", "surname": "Petrova", "full": "Elena Petrova", "nationality": "Exemplarian", "pct": 45,
                 "dob": "15 Jun 1983", "passport_no": "R5647382", "passport_expiry": "01 Mar 2031"},
            ],
            "omit_ubo_passports": ["Elena Petrova"],
        },
    },
]

WATCHLIST = [
    "Viktor Drazhenko", "Anton Belisar", "Marco Ventresca", "Hamid Qorvani", "Lucia Ferrant",
]


def write_pdf(path: Path, title: str, lines: list[str]):
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 8)
    c.setFillGray(0.45)
    c.drawString(40, h - 30, BANNER)
    c.setFillGray(0)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, h - 60, title)
    c.setFont("Helvetica", 10.5)
    y = h - 90
    for line in lines:
        c.drawString(40, y, line)
        y -= 16
    c.setFont("Helvetica-Bold", 8)
    c.setFillGray(0.45)
    c.drawString(40, 30, BANNER)
    c.save()


def truth_pii_individual(p):
    """Every sensitive value in the pack, used by the leak test."""
    vals = {p["full"], p["dob"], p["passport_no"], p["eid"], p["address"], p["email"], p["phone"], p["iban"]}
    for k in ("eid_dob", "poa_address"):
        if p.get(k):
            vals.add(p[k])
    if p.get("passport_name"):
        vals.add(" ".join(p["passport_name"]))
    if p.get("eid_name"):
        vals.add(p["eid_name"])
    return sorted(vals)


def generate(out_dir: Path):
    out_dir = Path(out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    index = []
    for pk in PACKS:
        d = out_dir / pk["id"]
        d.mkdir()
        for doc_type, fn in INDIVIDUAL_DOCS.items():
            if doc_type in pk["omit"]:
                continue
            title, lines = fn(pk["p"])
            write_pdf(d / f"{doc_type}.pdf", title, lines)
        truth = {"id": pk["id"], "kind": "individual", "story": pk["story"], "expected": pk["expected"],
                 "as_of": AS_OF, "pii_values": truth_pii_individual(pk["p"])}
        (d / "truth.json").write_text(json.dumps(truth, indent=2))
        index.append(truth)
    for pk in CORP:
        c = pk["c"]
        d = out_dir / pk["id"]
        d.mkdir()
        for name, fn in (("application", corp_application), ("trade_licence", trade_licence),
                         ("ubo_register", ubo_register), ("bank_statement", corp_bank)):
            title, lines = fn(c)
            write_pdf(d / f"{name}.pdf", title, lines)
        pii = {c["iban"], c["signatory"]}
        for i, u in enumerate(c["ubos"], 1):
            pii |= {u["full"], u["dob"], u["passport_no"]}
            if u["full"] in c["omit_ubo_passports"]:
                continue
            title, lines = ubo_passport(u)
            write_pdf(d / f"passport_ubo{i}.pdf", title, lines)
        truth = {"id": pk["id"], "kind": "corporate", "story": pk["story"], "expected": pk["expected"],
                 "as_of": AS_OF, "pii_values": sorted(pii)}
        (d / "truth.json").write_text(json.dumps(truth, indent=2))
        index.append(truth)
    (out_dir.parent / "watchlist.csv").write_text(
        "# SYNTHETIC watchlist for demo only. These are invented names, not a real sanctions list.\nname\n"
        + "\n".join(WATCHLIST) + "\n"
    )
    return sorted(index, key=lambda t: t["id"])


# ---------------------------------------------------------------------------
# Holdout set: same kind of client packs, but different document templates
# (other labels, titles, file names, date formats and prose). Written to test
# how well each extractor copes with layouts it was not written against.
# ---------------------------------------------------------------------------

def h_application(p):
    return "APPLICATION TO OPEN AN INVESTMENT ACCOUNT", [
        "Fictional Capital Partners (DIFC) Ltd",
        f"Name of Applicant: {p['full']}",
        f"D.O.B.: {p['dob']}",
        f"Passport No.: {p['passport_no']}",
        f"Emirates ID No.: {p['eid']}",
        f"Home Address: {p['address']}",
        f"Current Employer: {p['employer']}",
        f"Job Title: {p['occupation']}",
        f"Are you a PEP?: {p['pep']}",
        f"Contact: {p['email']} / {p['phone']}",
    ]


def h_passport(p):
    given, surname = (p["passport_name"] or (p["given"], p["surname"]))
    return "PASSPORT (SPECIMEN)", [
        f"Family Name / Surname: {surname.upper()}",
        f"First Name(s): {given.upper()}",
        f"Birth Date: {p['passport_dob'] or p['dob']}",
        f"Document No.: {p['passport_no']}",
        f"Valid Until: {p['passport_expiry']}",
    ]


def h_id_card(p):
    return "IDENTITY CARD - RESIDENT (SPECIMEN)", [
        f"Card Number: {p['eid']}",
        f"Holder Name: {p['full']}",
        f"DOB: {p['eid_dob'] or p['dob']}",
        f"Card Expiry: {p['eid_expiry']}",
    ]


def h_tenancy(p):
    return "TENANCY CONTRACT", [
        "Fictional Properties LLC (landlord)",
        f"Tenant Name: {p['full']}",
        f"Premises: {p['poa_address'] or p['address']}",
        f"Contract Date: {p['poa_date']}",
        "Annual Rent: AED 114,000",
    ]


def h_payslip(p):
    emp = p["payslip_employer"] or p["employer"]
    return "PAYSLIP - OCTOBER 2026", [
        f"Company: {emp}",
        f"Employee: {p['full']}",
        f"Position: {p['occupation']}",
        f"Gross Monthly Pay: AED {p['salary']:,}",
    ]


def h_statement(p):
    emp = p["bank_employer"] or p["payslip_employer"] or p["employer"]
    return "ACCOUNT STATEMENT", [
        "Fictional National Bank",
        f"Customer: {p['full']}",
        f"IBAN: {p['iban']}",
        f"30/09/2026  SAL TRF {emp.upper()}  {p['salary']:,}.00 CR",
        f"30/10/2026  SAL TRF {emp.upper()}  {p['salary']:,}.00 CR",
        "Balance carried forward: AED 233,410.00",
    ]


def h_declaration(p):
    emp = p["sow_employer"] or p["employer"]
    sal = p["sow_salary"] or p["salary"]
    return "DECLARATION OF SOURCE OF FUNDS AND WEALTH", [
        f"Client: {p['full']}",
        f"I work for {emp} as {p['occupation']} and my monthly package is",
        f"AED {sal:,}. The funds I plan to invest are savings from this income.",
    ]


HOLDOUT_DOCS = {
    "application_form": h_application,
    "passport_copy": h_passport,
    "id_card": h_id_card,
    "tenancy": h_tenancy,
    "payslip_oct": h_payslip,
    "statement_oct": h_statement,
    "declaration": h_declaration,
}

HOLDOUT = [
    ind("h1_nadia_clean", "Clean pack, different templates.", [],
        given="Nadia", surname="Karam", passport_no="C1203948", eid="784-1991-1203948-3", dob="22 May 1991",
        address="Flat 702, Example Heights, JLT Cluster Q, Dubai", poa_date="01 Oct 2026"),
    ind("h2_yusuf_stale_employer", "Tenancy contract older than 90 days; declaration names a different employer.",
        ["POA_STALE", "EMPLOYER_MISMATCH"], given="Yusuf", surname="Demir", passport_no="T5512093",
        eid="784-1986-5512093-1", dob="03 Mar 1986", poa_date="15 Mar 2026", sow_employer="Bluewater Logistics LLC"),
    ind("h3_grace_expired", "Passport expired.", ["ID_EXPIRED"], given="Grace", surname="Mwangi", nationality="Kenyan",
        passport_no="W8812309", eid="784-1990-8812309-5", dob="19 Sep 1990", passport_expiry="30 Nov 2026"),
    ind("h4_rami_salary_gap", "Declared monthly package is double the payslip.", ["SOW_INCONSISTENT"],
        given="Rami", surname="Aoun", passport_no="J4410982", eid="784-1982-4410982-2", dob="12 Dec 1982",
        salary=30000, sow_salary=60000),
    ind("h5_lina_dob", "ID card date of birth is one year off.", ["DOB_MISMATCH"], given="Lina", surname="Sabbagh",
        passport_no="Q3301827", eid="784-1991-3301827-9", dob="07 Mar 1991", eid_dob="07 Mar 1992"),
    ind("h6_mohammad_variants_clean", "Transliteration and abbreviation differences only.", [],
        given="Mohammad", surname="Siddiqui", passport_name=("Mohammed", "Siddiqui"), passport_no="S7781203",
        eid="784-1989-7781203-4", dob="25 Jul 1989", address="Apartment 15, Building 3, Example Gardens, Dubai",
        poa_address="Apt 15, Bldg 3, Example Gardens, Dubai", payslip_employer="Example Engineering L.L.C.",
        employer="Example Engineering LLC"),
]


def generate_holdout(out_dir: Path):
    out_dir = Path(out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    for pk in HOLDOUT:
        p = pk["p"]
        p.setdefault("passport_dob", None)
        d = out_dir / pk["id"]
        d.mkdir()
        for fname, fn in HOLDOUT_DOCS.items():
            title, lines = fn(p)
            write_pdf(d / f"{fname}.pdf", title, lines)
        truth = {"id": pk["id"], "kind": "individual", "story": pk["story"], "expected": pk["expected"],
                 "as_of": AS_OF, "pii_values": truth_pii_individual(p), "set": "holdout"}
        (d / "truth.json").write_text(json.dumps(truth, indent=2))
    return len(HOLDOUT)
