"""Reviewed privacy jurisdiction rules and official free opt-out hubs.

Defaults to voluntary requests. Residency or statutory eligibility is never presumed;
an adult explicitly chooses whether to cite their state or regional privacy law.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Jurisdiction:
    code: str
    name: str
    law: str
    citation: str
    response_days: int
    regulator: str
    regulator_url: str
    reviewed: str
    aliases: tuple[str, ...] = ()


# Section numbers were checked 2026-12-22 against excerpts of official or published codes.
# Where only the act could be confirmed, cite the act. No lawyer reviewed this. Not legal advice.
JURISDICTIONS: dict[str, Jurisdiction] = {
    j.code: j
    for j in (
        Jurisdiction(
            code="voluntary",
            name="Voluntary request (default)",
            law="Voluntary privacy request",
            citation="Applies any applicable privacy law or asks for voluntary compliance",
            response_days=45,
            regulator="Federal Trade Commission (FTC)",
            regulator_url="https://reportfraud.ftc.gov/",
            reviewed="2026-12-22",
        ),
        Jurisdiction(
            code="CA",
            name="California",
            law="California Consumer Privacy Act (CCPA/CPRA)",
            citation="Cal. Civ. Code §§ 1798.105, 1798.120, 1798.99.86",
            response_days=45,
            regulator="California Privacy Protection Agency (CPPA)",
            regulator_url="https://cppa.ca.gov/webapplications/complaint",
            reviewed="2026-12-22",
            aliases=("ca", "california"),
        ),
        Jurisdiction(
            code="VA",
            name="Virginia",
            law="Virginia Consumer Data Protection Act (VCDPA)",
            citation="Va. Code Ann. § 59.1-575 et seq.",
            response_days=45,
            regulator="Virginia Attorney General",
            regulator_url="https://www.oag.state.va.us/consumer-protection/",
            reviewed="2026-12-22",
            aliases=("va", "virginia"),
        ),
        Jurisdiction(
            code="CO",
            name="Colorado",
            law="Colorado Privacy Act (CPA)",
            citation="Colo. Rev. Stat. § 6-1-1301 et seq.",
            response_days=45,
            regulator="Colorado Attorney General",
            regulator_url="https://coag.gov/file-complaint/",
            reviewed="2026-12-22",
            aliases=("co", "colorado"),
        ),
        Jurisdiction(
            code="CT",
            name="Connecticut",
            law="Connecticut Data Privacy Act (CTDPA)",
            citation="Conn. Gen. Stat. § 42-515 et seq.",
            response_days=45,
            regulator="Connecticut Attorney General",
            regulator_url="https://portal.ct.gov/ag/common/complaint-form-landing-page",
            reviewed="2026-12-22",
            aliases=("ct", "connecticut"),
        ),
        Jurisdiction(
            code="TX",
            name="Texas",
            law="Texas Data Privacy and Security Act (TDPSA)",
            citation="Tex. Bus. & Com. Code § 541.051",
            response_days=45,
            regulator="Texas Attorney General",
            regulator_url="https://www.texasattorneygeneral.gov/consumer-protection/file-consumer-complaint",
            reviewed="2026-12-22",
            aliases=("tx", "texas"),
        ),
        Jurisdiction(
            code="OR",
            name="Oregon",
            law="Oregon Consumer Privacy Act (OCPA)",
            citation="Or. Rev. Stat. §§ 646A.574 to 646A.576",
            response_days=45,
            regulator="Oregon Attorney General",
            regulator_url="https://www.doj.state.or.us/consumer-protection/",
            reviewed="2026-12-22",
            aliases=("or", "oregon"),
        ),
        Jurisdiction(
            code="UT",
            name="Utah",
            law="Utah Consumer Privacy Act (UCPA)",
            citation="Utah Code Ann. § 13-61-201",
            response_days=45,
            regulator="Utah Division of Consumer Protection",
            regulator_url="https://dcp.utah.gov/",
            reviewed="2026-12-22",
            aliases=("ut", "utah"),
        ),
        Jurisdiction(
            code="MT",
            name="Montana",
            law="Montana Consumer Data Privacy Act (MCDPA)",
            citation="Mont. Code Ann. § 30-14-2808",
            response_days=45,
            regulator="Montana Attorney General",
            regulator_url="https://dojmt.gov/office-of-consumer-protection/",
            reviewed="2026-12-22",
            aliases=("mt", "montana"),
        ),
        Jurisdiction(
            code="FL",
            name="Florida",
            law="Florida Digital Bill of Rights (FDBR)",
            citation="Fla. Stat. § 501.705",
            response_days=45,
            regulator="Florida Attorney General",
            regulator_url="https://www.myfloridalegal.com/",
            reviewed="2026-12-22",
            aliases=("fl", "florida"),
        ),
        Jurisdiction(
            code="DE",
            name="Delaware",
            law="Delaware Personal Data Privacy Act (DPDPA)",
            citation="Del. Code Ann. tit. 6, § 12D-104",
            response_days=45,
            regulator="Delaware Department of Justice",
            regulator_url="https://attorneygeneral.delaware.gov/fraud/cmu/complaint/",
            reviewed="2026-12-22",
            aliases=("de", "delaware"),
        ),
        Jurisdiction(
            code="IA",
            name="Iowa",
            law="Iowa Consumer Data Protection Act (ICDPA)",
            citation="Iowa Code § 715D.3",
            response_days=90,
            regulator="Iowa Attorney General",
            regulator_url="https://www.iowaattorneygeneral.gov/for-consumers/file-a-consumer-complaint",
            reviewed="2026-12-22",
            aliases=("ia", "iowa"),
        ),
        Jurisdiction(
            code="NE",
            name="Nebraska",
            law="Nebraska Data Privacy Act (NDPA)",
            citation="Neb. Rev. Stat. §§ 87-1107 to 87-1108",
            response_days=45,
            regulator="Nebraska Attorney General",
            regulator_url="https://protectthegoodlife.nebraska.gov/",
            reviewed="2026-12-22",
            aliases=("ne", "nebraska"),
        ),
        Jurisdiction(
            code="NH",
            name="New Hampshire",
            law="New Hampshire Privacy Act (NHPA)",
            citation="N.H. Rev. Stat. Ann. § 507-H:4",
            response_days=45,
            regulator="New Hampshire Attorney General",
            regulator_url="https://www.doj.nh.gov/citizens/consumer-protection-antitrust-bureau",
            reviewed="2026-12-22",
            aliases=("nh", "new hampshire"),
        ),
        Jurisdiction(
            code="NJ",
            name="New Jersey",
            law="New Jersey Data Privacy Act (NJDPA)",
            citation="P.L. 2023, c. 266",
            response_days=45,
            regulator="New Jersey Division of Consumer Affairs",
            regulator_url="https://www.njconsumeraffairs.gov/",
            reviewed="2026-12-22",
            aliases=("nj", "new jersey"),
        ),
        Jurisdiction(
            code="TN",
            name="Tennessee",
            law="Tennessee Information Protection Act (TIPA)",
            citation="Tenn. Code Ann. § 47-18-3304",
            response_days=45,
            regulator="Tennessee Attorney General",
            regulator_url="https://www.tn.gov/attorneygeneral/working-for-tennessee/consumer-affairs.html",
            reviewed="2026-12-22",
            aliases=("tn", "tennessee"),
        ),
        Jurisdiction(
            code="MN",
            name="Minnesota",
            law="Minnesota Consumer Data Privacy Act (MCDPA)",
            citation="Minn. Stat. § 325M.14",
            response_days=45,
            regulator="Minnesota Attorney General",
            regulator_url="https://www.ag.state.mn.us/Office/Complaint.asp",
            reviewed="2026-12-22",
            aliases=("mn", "minnesota"),
        ),
        Jurisdiction(
            code="MD",
            name="Maryland",
            law="Maryland Online Data Privacy Act (MODPA)",
            citation="Md. Code Ann., Com. Law § 14-4705",
            response_days=45,
            regulator="Maryland Attorney General",
            regulator_url="https://www.marylandattorneygeneral.gov/Pages/CPD/Complaint.aspx",
            reviewed="2026-12-22",
            aliases=("md", "maryland"),
        ),
        Jurisdiction(
            code="IN",
            name="Indiana",
            law="Indiana Consumer Data Protection Act (INCDPA)",
            citation="Ind. Code § 24-15-3-1",
            response_days=45,
            regulator="Indiana Attorney General",
            regulator_url="https://www.in.gov/attorneygeneral/",
            reviewed="2026-12-22",
            aliases=("in", "indiana"),
        ),
        Jurisdiction(
            code="KY",
            name="Kentucky",
            law="Kentucky Consumer Data Protection Act (KCDPA)",
            citation="Ky. Rev. Stat. § 367.3615",
            response_days=45,
            regulator="Kentucky Attorney General",
            regulator_url="https://ag.ky.gov/about/Office-Divisions/ODP/KCDPA/Pages/default.aspx",
            reviewed="2026-12-22",
            aliases=("ky", "kentucky"),
        ),
        Jurisdiction(
            code="RI",
            name="Rhode Island",
            law="Rhode Island Data Transparency and Privacy Protection Act (RIDTPPA)",
            citation="R.I. Gen. Laws §§ 6-48.1-5 to 6-48.1-6",
            response_days=45,
            regulator="Rhode Island Attorney General",
            regulator_url="https://riag.ri.gov/",
            reviewed="2026-12-22",
            aliases=("ri", "rhode island"),
        ),
        Jurisdiction(
            code="EU",
            name="European Union / EEA",
            law="General Data Protection Regulation (GDPR)",
            citation="Regulation (EU) 2016/679, Articles 17 & 21",
            response_days=30,
            regulator="National Data Protection Authority (EDPB)",
            regulator_url="https://www.edpb.europa.eu/about-edpb/about-edpb/members_en",
            reviewed="2026-12-22",
            aliases=("eu", "eea", "europe"),
        ),
        Jurisdiction(
            code="UK",
            name="United Kingdom",
            law="UK General Data Protection Regulation (UK GDPR)",
            citation="UK GDPR Articles 17 & 21; Data Protection Act 2018",
            response_days=30,
            regulator="Information Commissioner's Office (ICO)",
            regulator_url="https://ico.org.uk/make-a-complaint/",
            reviewed="2026-12-22",
            aliases=("uk", "united kingdom", "gb"),
        ),
        Jurisdiction(
            code="CA_FED",
            name="Canada",
            law="Personal Information Protection and Electronic Documents Act (PIPEDA)",
            citation="PIPEDA, S.C. 2000, c. 5, Schedule 1",
            response_days=30,
            regulator="Office of the Privacy Commissioner of Canada",
            regulator_url="https://www.priv.gc.ca/en/report-a-concern/",
            reviewed="2026-12-22",
            aliases=("canada",),
        ),
    )
}


OFFICIAL_HUBS: tuple[dict, ...] = (
    {
        "id": "street-view",
        "name": "Google Street View home blur",
        "url": "https://support.google.com/maps/answer/7011973?hl=en",
        "scope": "Google Maps imagery",
        "minutes": 5,
        "region": "ALL",
        "note": "Open your home in Street View and choose Report a problem. Frame only your home and request a blur. Published blurring is permanent. Recheck other angles and newer imagery separately.",
    },
    {
        "id": "apple-imagery",
        "name": "Apple Maps image blurring",
        "url": "https://maps.apple.com/imagecollection/",
        "scope": "Apple Maps imagery",
        "minutes": 5,
        "region": "ALL",
        "note": "Use the official contact on the image collection page to request a blur of your own house, face or plate. Share only what identifies the image. Check Look Around afterward.",
    },
    {
        "id": "global-privacy-control",
        "name": "Global Privacy Control",
        "url": "https://globalprivacycontrol.org/",
        "scope": "Browser privacy preference",
        "minutes": 3,
        "region": "ALL",
        "note": "Enable the signal in a supported browser on each device. It communicates a sale or sharing preference where recognized. Existing records may remain.",
    },
    {
        "id": "breach-notices",
        "name": "Have I Been Pwned notifications",
        "url": "https://haveibeenpwned.com/NotifyMe",
        "scope": "Optional breach alerts",
        "minutes": 3,
        "region": "ALL",
        "note": "Only if you choose to share an email with this service, enter it directly and verify ownership. Never enter a password here. Use unique passwords and MFA. Review alerts at the affected service.",
    },
    {
        "id": "ca-drop",
        "name": "California DROP",
        "url": "https://privacy.ca.gov/drop/",
        "scope": "600+ registered data brokers",
        "minutes": 5,
        "region": "CA",
        "note": "California residents only. One official request covers every broker registered with California; brokers must sync every 45 days.",
    },
    {
        "id": "google-results",
        "name": "Google Results About You",
        "url": "https://myactivity.google.com/results-about-you",
        "scope": "Google Search listings",
        "minutes": 3,
        "region": "ALL",
        "note": "Free Google tool that monitors Search for your phone number, home address and email, and lets you request fast de-indexing.",
    },
    {
        "id": "optout-prescreen",
        "name": "OptOutPrescreen",
        "url": "https://www.optoutprescreen.com/",
        "scope": "Equifax, Experian, Innovis & TransUnion",
        "minutes": 3,
        "region": "US",
        "note": "Official credit-bureau service that stops prescreened credit and insurance offers for 5 years (or permanently by mail).",
    },
    {
        "id": "lexisnexis",
        "name": "LexisNexis Consumer Opt-Out",
        "url": "https://optout.lexisnexis.com/",
        "scope": "Major underlying public-records supplier",
        "minutes": 5,
        "region": "US",
        "note": "Suppresses your public-records profile at one of the largest upstream aggregators.",
    },
    {
        "id": "acxiom",
        "name": "Acxiom Privacy Portal",
        "url": "https://isapps.acxiom.com/optout/optout.aspx",
        "scope": "Major marketing & profile broker",
        "minutes": 3,
        "region": "US",
        "note": "Direct opt-out from one of the largest consumer marketing databases.",
    },
    {
        "id": "donotcall",
        "name": "National Do Not Call Registry",
        "url": "https://www.donotcall.gov/",
        "scope": "FTC telemarketing opt-out",
        "minutes": 2,
        "region": "US",
        "note": "Official free FTC registry to block legitimate telemarketing calls.",
    },
    {
        "id": "dmachoice",
        "name": "DMAchoice Mail Opt-Out",
        "url": "https://www.dmachoice.org/",
        "scope": "Junk postal mail & catalogs",
        "minutes": 4,
        "region": "US",
        "note": "Reduces junk mail from participating marketing lists (small processing fee may apply for online registration).",
    },
)


def suggest(state_values: list[str]) -> str | None:
    """Suggest a matching jurisdiction from profile state values without assuming eligibility."""
    normalized = {v.strip().lower() for v in state_values if v and v.strip()}
    for code, rule in JURISDICTIONS.items():
        if code != "voluntary" and normalized.intersection(rule.aliases):
            return code
    return None


def get(code: str | None) -> Jurisdiction:
    return JURISDICTIONS.get(code or "voluntary", JURISDICTIONS["voluntary"])


def clause(code: str | None) -> str:
    """Legal basis paragraph included in the adult's approved letter."""
    rule = get(code)
    if rule.code == "voluntary":
        return (
            "Please apply every privacy law that covers me. Where none does, I ask that you\n"
            "honor this voluntarily."
        )
    return (
        f"I am submitting this request as a resident covered by the {rule.law}\n"
        f"({rule.citation}), and under any other privacy law that applies to me. Please respond\n"
        f"within the statutory {rule.response_days}-day window. Where no statute applies, I ask\n"
        "that you honor this request voluntarily."
    )


def escalation_letter(
    broker_names: list[str],
    person: str,
    sender: str,
    reference: str,
    sent_date: str | None,
    code: str | None,
    reason: str = "overdue",
) -> dict:
    """Build a polite, firm follow-up, appeal, or regulator escalation draft (local only)."""
    rule = get(code)
    brands = ", ".join(broker_names[:6]) + (
        " and affiliated brands" if len(broker_names) > 6 else ""
    )
    when = f"on {sent_date}" if sent_date else "previously"
    if reason == "denied":
        subject = f"Formal appeal of privacy request refusal [FP-{reference}]"
        opening = (
            f"I submitted a deletion and opt-out request {when} (reference FP-{reference}) "
            f"for {brands}, which you declined."
        )
        ask = (
            "Please treat this message as a formal appeal of that refusal. Provide your written "
            "reconsideration, the specific legal or factual exception relied upon, and instructions "
            "for contacting the relevant supervisory authority if you maintain the refusal."
        )
    else:
        subject = f"Second notice: overdue privacy request [FP-{reference}]"
        opening = (
            f"I submitted a deletion and opt-out request {when} (reference FP-{reference}) "
            f"for {brands} and have not yet received a completed outcome."
        )
        ask = (
            "Please complete deletion and suppression of my personal information promptly and "
            "confirm the outcome in writing to this address."
        )
    basis = (
        f"This request is made under the {rule.law} ({rule.citation}), which provides a "
        f"{rule.response_days}-day response period."
        if rule.code != "voluntary"
        else "I ask that you honor this request under any applicable privacy law or voluntarily."
    )
    body = "\n".join(
        [
            "Hello,",
            "",
            opening,
            "",
            basis,
            "",
            ask,
            "",
            f"Name: {person}",
            f"Email: {sender}",
            "",
            "Thank you,",
            person,
            "",
        ]
    )
    return {
        "subject": subject,
        "body": body,
        "regulator": rule.regulator,
        "regulator_url": rule.regulator_url,
        "law": rule.law,
        "citation": rule.citation,
        "disclaimer": "Draft for your review. Not legal advice. Family Privacy never files regulator complaints automatically.",
    }


def catalog() -> list[dict]:
    return [
        {
            "code": j.code,
            "name": j.name,
            "law": j.law,
            "citation": j.citation,
            "response_days": j.response_days,
            "regulator": j.regulator,
            "regulator_url": j.regulator_url,
            "reviewed": j.reviewed,
        }
        for j in JURISDICTIONS.values()
    ]


def drop_complaint_draft(broker: str, filed_on: str) -> dict:
    """An owner's request for review. No assertion of a missed statutory deadline."""
    rule = get("CA")
    return {
        "regulator_url": rule.regulator_url,
        "body": (
            f"I submitted a California DROP request on {filed_on}. "
            f"I can still see a public listing about me at {broker}.\n\n"
            "Last checked on [date]. My DROP status is [status].\n\n"
            "Please review whether this listing is covered and advise me on next steps. "
            "I can supply the minimum information needed through a secure channel."
        ),
    }
