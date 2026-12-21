import copy
import json
import os
import re
import urllib.request
from typing import Any, Dict, List, Tuple


# Canonical skills/concepts present in Vasilija's real background -> regex aliases
# Change: expanded beyond data/AI to cover communication, social psychology, B2B/sales/outreach,
# recruiting/people skills, US/international market experience, and training/enablement.
CV_SKILL_ALIASES: Dict[str, List[str]] = {
    # People, Recruiting, Sales & Communication strengths
    "Communication & Stakeholder Relations": [
        r"\bcommunication\b", r"\bcommunicating\b", r"\binterpersonal\b", r"\bverbal\b", r"\bwritten\b",
        r"\bstakeholders?\b", r"\bc-suite\b", r"\bexecutive\b", r"\bnon-technical\b", r"\bpresentations?\b",
        r"\bstorytelling\b", r"\bnegotiation\b", r"\bpersuasi(?:on|ve)\b", r"\brelationship\b",
    ],
    "Social Psychology & Human Behavior": [
        r"\bsocial\s+psychology\b", r"\bpsychology\b", r"\bbehavioral\b", r"\bbehavioural\b",
        r"\bhuman\s+behavior\b", r"\bcognitive\b", r"\bempathy\b", r"\bmotivation\b", r"\bbiases?\b",
        r"\bassessment\b", r"\binterview(?:ing|s)?\b",
    ],
    "B2B Client Advisory & Commercial Strategy": [
        r"\bb2b\b", r"\bsales\b", r"\bbdr\b", r"\bsdr\b", r"\bbusiness\s+development\b",
        r"\bcold\s+call(?:ing|s)?\b", r"\boutbound\b", r"\blead\s+generation\b", r"\bprospecting\b",
        r"\bcommercial\b", r"\bclient\s+relations?\b", r"\bclient\s+acquisition\b", r"\bbrand\s+ambassador\b",
        r"\badvisory\b", r"\baccount\s+manag(?:er|ement)\b", r"\brevenue\b",
    ],
    "Talent Recruiting & Full-Lifecycle Coordination": [
        r"\brecruit(?:er|ing|ment)\b", r"\btalent\s+acquisition\b", r"\bsourcing\b", r"\bsourcer\b",
        r"\bhiring\b", r"\bcandidates?\b", r"\bscreening\b", r"\bpipeline\b", r"\bstaffing\b",
        r"\bdriver\s+recruiter\b", r"\bonboarding\b", r"\bheadhunt(?:er|ing)\b", r"\bfollow[\-\s]ups?\b",
        r"\bcdl\b", r"\bgohighlevel\b", r"\bgo\s+high\s+level\b", r"\bghl\b", r"\bcarriers?\b",
    ],
    "USA & International Remote Markets": [
        r"\busa\b", r"\bu\.s\.(?:a\.)?\b", r"\bus\s+market\b", r"\bunited\s+states\b",
        r"\bamerican\b", r"\binternational\b", r"\bremote\b", r"\benglish\b", r"\bmultilingual\b",
        r"\bglobal\b", r"\bcross[\-\s]regional\b",
    ],
    "Training & Process Enablement": [
        r"\btraining\b", r"\bcoaching\b", r"\benablement\b", r"\bstandardization\b",
        r"\bprocess\s+improvement\b", r"\bconduct\b",
    ],
    "Customer Retention & CX": [
        r"\bretention\b", r"\bchurn\b", r"\bengagement\b", r"\bcustomer\s+journey\b",
        r"\bcustomer\s+satisfaction\b", r"\bcustomer\s+experience\b", r"\bclient\s+retention\b",
    ],
    "Agile & Cross-functional Collaboration": [
        r"\bagile\b", r"\bscrum\b", r"\bjira\b", r"\basana\b", r"\bcross-functional\b",
        r"\bcross-team\b", r"\bproject\s+management\b", r"\blifecycle\b",
    ],
    # Data, BI, AI & Technical strengths
    "SQL": [r"\bsql\b", r"\bpostgresql\b", r"\bmysql\b", r"\btsql\b", r"\bquery(?:ing)?\b", r"\bdatabases?\b"],
    "Python": [r"\bpython\b", r"\bpandas\b", r"\bnumpy\b", r"\bscikit-learn\b", r"\bsklearn\b", r"\bscipy\b", r"\bmatplotlib\b", r"\bseaborn\b", r"\bbs4\b", r"\bbeautifulsoup\b"],
    "R": [r"\br\b(?=\s*[,/&|)\.]|\s+programming|\s+studio)", r"\brstudio\b"],
    "SPSS": [r"\bspss\b"],
    "Power BI": [r"\bpower\s*bi\b", r"\bpowerbi\b", r"\bdax\b", r"\bmdax\b", r"\bpower\s*query\b", r"\bstar[\s\-]schema\b"],
    "Tableau": [r"\btableau\b"],
    "Excel": [r"\bexcel\b", r"\bspreadsheets?\b", r"\bpivot\s*tables?\b"],
    "Web Scraping": [r"\bweb\s*scraping\b", r"\bscraping\b", r"\bbeautifulsoup\b", r"\bbs4\b"],
    "Generative AI / LLMs": [r"\bgenerative\s*ai\b", r"\bgenai\b", r"\bllms?\b", r"\blarge\s+language\s+models?\b", r"\bchatgpt\b", r"\bclaude\b", r"\bperplexity\b", r"\bprompt(?:ing)?\b", r"\bai\s+evaluation\b"],
    "Machine Learning": [r"\bmachine\s+learning\b", r"\bml\b", r"\bpredictive\s+model(?:ing|ling)?\b", r"\bregression\b", r"\bfeature\s+engineering\b", r"\bmodel\s+training\b"],
    "AI": [r"\bai\b", r"\bartificial\s+intelligence\b"],
    "Data Governance": [r"\bdata\s+governance\b", r"\bgovernance\b", r"\bdata\s+definitions?\b", r"\bcompliance\b"],
    "Data Privacy & Ethical AI": [r"\bdata\s+privacy\b", r"\bprivacy\b", r"\bgdpr\b", r"\bethical\s+ai\b", r"\bresponsible\s+ai\b", r"\bai\s+safety\b"],
    "EDA": [r"\beda\b", r"\bexploratory\s+data\s+analysis\b", r"\banomal(?:y|ies)\b", r"\binconsistenc(?:y|ies)\b"],
    "Data Cleaning & Wrangling": [r"\bdata\s+cleaning\b", r"\bdata\s+wrangling\b", r"\bdata\s+transformation\b", r"\bdata\s+validation\b", r"\bdata\s+quality\b", r"\bdata\s+preparation\b", r"\betl\b"],
    "KPI Dashboards & Reporting": [r"\bkpis?\b", r"\bdashboards?\b", r"\breporting\b", r"\bvisuali[sz]ation\b", r"\bbusiness\s+intelligence\b", r"\bbi\b", r"\bmetrics?\b"],
    "Statistical Analysis": [r"\bstatistical\b", r"\bstatistics\b", r"\bhypothesis\b", r"\ba/b\s*test(?:ing)?\b", r"\bexperimentation\b", r"\bresearch\s+methods?\b"],
    "Marketing & Finance Analytics": [r"\bmarketing\b", r"\bfinance\b", r"\bfinancial\b", r"\bpromotions?\b", r"\bcampaigns?\b"],
    "Banking / Finance": [r"\bbanking\b", r"\bbank\b", r"\bfintech\b"],
    "Telecommunications": [r"\btelecom(?:munications?)?\b"],
    "FMCG / Retail": [r"\bfmcg\b", r"\bcpg\b", r"\bretail\b", r"\bconsumer\b", r"\bhospitality\b"],
}

# Common JD tools/requirements NOT in her base CV -> surfaced honestly in Gap Analysis only (never fabricated)
EXTERNAL_GAP_KEYWORDS: Dict[str, List[str]] = {
    "Snowflake": [r"\bsnowflake\b"],
    "BigQuery": [r"\bbigquery\b"],
    "Redshift": [r"\bredshift\b"],
    "Databricks": [r"\bdatabricks\b"],
    "dbt": [r"\bdbt\b"],
    "Apache Spark / PySpark": [r"\bspark\b", r"\bpyspark\b"],
    "Apache Airflow": [r"\bairflow\b"],
    "Looker / LookML": [r"\blooker\b", r"\blookml\b"],
    "Qlik": [r"\bqlik\b", r"\bqliksense\b"],
    "AWS": [r"\baws\b", r"\bamazon\s+web\s+services\b"],
    "Azure": [r"\bazure\b"],
    "GCP": [r"\bgcp\b", r"\bgoogle\s+cloud\b"],
    "Google Analytics / GA4": [r"\bgoogle\s+analytics\b", r"\bga4\b"],
    "Salesforce": [r"\bsalesforce\b"],
    "HubSpot": [r"\bhubspot\b"],
    "SAP": [r"\bsap\b"],
    "Git / GitHub": [r"\bgit\b", r"\bgithub\b", r"\bgitlab\b"],
    "Docker": [r"\bdocker\b"],
    "Kubernetes": [r"\bkubernetes\b", r"\bk8s\b"],
    "PyTorch": [r"\bpytorch\b"],
    "TensorFlow": [r"\btensorflow\b"],
    "LangChain": [r"\blangchain\b"],
    "Kafka": [r"\bkafka\b"],
    "CDL / FMCSA / DOT Compliance": [r"\bcdl\b", r"\bfmcsa\b", r"\bdot\s+compliance\b", r"\btenstreet\b"],
    "ATS (Greenhouse / Lever / Workday)": [r"\bgreenhouse\b", r"\blever\b", r"\bworkday\b", r"\bbullhorn\b"],
}

FOCUS_AREA_RULES: Dict[str, List[str]] = {
    "Recruiting & Talent Acquisition": ["Talent Recruiting & Full-Lifecycle Coordination", "Communication & Stakeholder Relations", "Social Psychology & Human Behavior"],
    "BDR, Outreach & B2B Sales": ["B2B Client Advisory & Commercial Strategy", "Communication & Stakeholder Relations", "Customer Retention & CX"],
    "USA & International Markets": ["USA & International Remote Markets", "Communication & Stakeholder Relations"],
    "AI & Generative AI": ["Generative AI / LLMs", "Machine Learning", "AI"],
    "BI & Dashboarding": ["Power BI", "Tableau", "KPI Dashboards & Reporting", "SQL", "Excel"],
    "Marketing & Commercial Analytics": ["Marketing & Finance Analytics", "Customer Retention & CX", "KPI Dashboards & Reporting"],
    "Data Governance & Privacy": ["Data Governance", "Data Privacy & Ethical AI"],
    "Statistical & Predictive Modeling": ["Statistical Analysis", "Machine Learning", "EDA", "Python", "R"],
    "Banking & Financial Services": ["Banking / Finance", "Marketing & Finance Analytics"],
    "Telecom & FMCG": ["Telecommunications", "FMCG / Retail"],
}

TITLE_PATTERNS = [
    # Fix: stop at period or newline so single-line "Role: Title. Requirements..." extracts only the title
    r"(?:job\s*title|role|position|title)\s*[:\-–]\s*([^.\n]+)",
    r"(?:hiring|looking\s+for|seeking)\s+(?:a|an)\s+([A-Z][A-Za-z0-9/&,\-\s]{3,60}?)(?:\s+to\b|\s+who\b|\s+with\b|\.|,|\n|$)",
]

KNOWN_ROLE_TITLES = [
    "Truck Driver Recruiter",
    "Driver Recruiter",
    "Technical Recruiter",
    "Talent Acquisition Specialist",
    "Recruiter",
    "Business Development Representative",
    "Sales Development Representative",
    "BDR",
    "SDR",
    "Account Executive",
    "Account Manager",
    "Customer Success Manager",
    "Client Relations Specialist",
    "HR Specialist",
    "Senior AI Data Analyst",
    "AI Data Analyst",
    "AI Analyst",
    "AI Evaluation Analyst",
    "Senior BI Analyst",
    "Business Intelligence Analyst",
    "BI Analyst",
    "Senior Data Analyst",
    "Lead Data Analyst",
    "Analytics Engineer",
    "Marketing Data Analyst",
    "Marketing Analyst",
    "Product Data Analyst",
    "Product Analyst",
    "Financial Data Analyst",
    "Finance Data Analyst",
    "Data Governance Analyst",
    "Business Data Analyst",
    "Business Analyst",
    "Insights Analyst",
    "Analytics Consultant",
    "Data Scientist",
    "Junior Data Scientist",
    "Data Analyst",
]

PEOPLE_ROLE_TERMS = [
    "recruiter", "recruiting", "recruitment", "talent", "sourcer", "sourcing", "hiring", "staffing",
    "bdr", "sdr", "business development", "sales", "cold call", "cold calling", "outbound",
    "account manager", "account executive", "customer success", "client relations", "hr",
    "human resources", "people", "dispatcher", "logistics", "coordinator", "onboarding",
    "psychology", "communication", "ambassador",
]

DATA_ROLE_TERMS = [
    "data analyst", "data scientist", "bi analyst", "business intelligence", "analytics engineer",
    "sql", "python", "power bi", "tableau", "machine learning", "generative ai", "llm", "eda",
    "dax", "predictive modeling", "data governance", "data quality", "spss", "regression",
]


def _matches_any(text: str, patterns: List[str]) -> bool:
    return any(re.search(p, text, flags=re.IGNORECASE) for p in patterns)


def detect_job_title(job_text: str, override: str = "") -> str:
    if override and override.strip():
        return override.strip()

    lines = [ln.strip() for ln in job_text.splitlines() if ln.strip()]
    for pat in TITLE_PATTERNS:
        m = re.search(pat, job_text, flags=re.IGNORECASE)
        if m:
            candidate = m.group(1).strip(" -–:|•")
            if 3 <= len(candidate) <= 75:
                return candidate

    # Check if the first line looks like a standalone title (up to 9 words to allow e.g. "Truck Driver Recruiter for USA Market")
    role_hints = [
        "analyst", "scientist", "intelligence", "analytics", "data", "ai", "bi", "consultant",
        "specialist", "manager", "lead", "recruiter", "recruiting", "talent", "bdr", "sdr",
        "sales", "development", "representative", "executive", "coordinator", "advisor",
        "officer", "associate", "engineer", "hr", "relations", "success", "sourcer", "dispatcher",
    ]
    if lines and len(lines[0]) <= 70 and len(lines[0].split()) <= 9 and not lines[0].endswith("."):
        first = lines[0].strip(" -–:|•#")
        if any(w in first.lower() for w in role_hints):
            return first

    # Fallback: look for known role titles in text
    for role in KNOWN_ROLE_TITLES:
        if re.search(rf"\b{re.escape(role)}\b", job_text, flags=re.IGNORECASE):
            return role

    return "Data Analyst"


def detect_role_track(detected_title: str, job_text: str, custom_prompt: str = "") -> str:
    """Classify whether the target role is 'recruiting', 'sales_bdr', or 'data_analytics'."""
    # Fix: previously hardcoded to data_analytics; now pivots cleanly for recruiting/BDR/sales/people roles
    combined = f"{detected_title}\n{job_text}\n{custom_prompt}".lower()
    title_low = detected_title.lower()

    recruiting_hits = sum(
        1 for t in ["recruiter", "recruiting", "recruitment", "talent acquisition", "sourcer", "sourcing", "hiring", "candidates", "driver recruiter", "staffing"]
        if t in combined
    )
    sales_hits = sum(
        1 for t in ["bdr", "sdr", "business development", "cold call", "cold calling", "outbound", "lead generation", "sales", "prospecting", "account executive", "account manager", "client relations"]
        if t in combined
    )
    data_hits = sum(1 for t in DATA_ROLE_TERMS if t in combined)

    # Strong title signals win immediately
    if any(t in title_low for t in ["recruiter", "recruiting", "recruitment", "talent", "sourcer", "hr", "human resources"]):
        return "recruiting"
    if any(t in title_low for t in ["bdr", "sdr", "business development", "sales", "account executive", "account manager", "customer success", "client relations"]):
        return "sales_bdr"

    people_total = recruiting_hits + sales_hits
    if people_total > 0 and people_total >= data_hits:
        return "recruiting" if recruiting_hits >= sales_hits else "sales_bdr"

    return "data_analytics"


def extract_job_profile(job_text: str, job_title_override: str = "", custom_prompt: str = "") -> Dict[str, Any]:
    detected_title = detect_job_title(job_text, job_title_override)
    combined = f"{detected_title}\n{job_text}"
    combined_with_prompt = f"{combined}\n{custom_prompt}" if custom_prompt else combined
    lower = combined_with_prompt.lower()

    matched_skills: List[str] = []
    for canonical, patterns in CV_SKILL_ALIASES.items():
        if _matches_any(combined_with_prompt, patterns):
            matched_skills.append(canonical)

    missing_skills: List[str] = []
    for canonical, patterns in EXTERNAL_GAP_KEYWORDS.items():
        if _matches_any(combined, patterns):
            missing_skills.append(canonical)

    tokens = set(re.findall(r"[a-z0-9][a-z0-9\+\#/\-]{1,}", lower))
    role_track = detect_role_track(detected_title, job_text, custom_prompt)

    focus_scores: List[Tuple[str, int]] = []
    for area, members in FOCUS_AREA_RULES.items():
        score = sum(1 for m in members if m in matched_skills)
        if score > 0:
            focus_scores.append((area, score))
    focus_scores.sort(key=lambda x: -x[1])
    focus_areas = [a for a, _ in focus_scores[:3]]

    total_detected = len(matched_skills) + len(missing_skills)
    if total_detected == 0:
        match_score = 72
    else:
        match_score = min(98, max(40, round((len(matched_skills) / total_detected) * 100)))

    return {
        "detected_title": detected_title,
        "role_track": role_track,
        "matched_keywords": matched_skills,
        "missing_keywords": missing_skills,
        "focus_areas": focus_areas,
        "match_score": match_score,
        "lower_text": lower,
        "tokens": tokens,
    }


def _score_keywords(item_keywords: List[str], job_lower: str, job_tokens: set) -> int:
    score = 0
    for kw in item_keywords:
        kw_low = kw.lower()
        if " " in kw_low or "/" in kw_low or "-" in kw_low:
            if kw_low in job_lower:
                score += 3
        else:
            if kw_low in job_tokens:
                score += 2
            elif len(kw_low) >= 4 and kw_low in job_lower:
                score += 1
    return score


def _build_tailored_headline(detected_title: str, focus_areas: List[str], role_track: str) -> str:
    # Fix: always reflect the target role title cleanly instead of falling back to "Data Analyst"
    clean_title = re.sub(r"\s*\([^)]*\)", "", detected_title).strip()
    if clean_title and len(clean_title) <= 58:
        role_label = clean_title
    elif role_track == "recruiting":
        role_label = "Talent & Driver Recruiter | People & Communications"
    elif role_track == "sales_bdr":
        role_label = "Business Development & Client Relations Specialist"
    elif focus_areas:
        top = focus_areas[0]
        if "AI" in top:
            role_label = "Data & AI Analyst"
        elif "BI" in top:
            role_label = "BI & Data Analyst"
        elif "Marketing" in top:
            role_label = "Marketing & Data Analyst"
        elif "Governance" in top:
            role_label = "Data & Governance Analyst"
        else:
            role_label = "Data Analyst"
    else:
        role_label = "Data Analyst"

    return f"{role_label} | Remote/On site - ready"


def _build_tailored_summary(
    base_cv: Dict[str, Any],
    profile: Dict[str, Any],
    custom_items: List[str],
) -> str:
    role_track = profile["role_track"]
    detected_title = profile["detected_title"]
    job_lower = profile["lower_text"]
    matched = set(profile["matched_keywords"])

    # Fix: pivot summary completely for Recruiting / BDR / Sales / People roles instead of data-science boilerplate
    if role_track in ("recruiting", "sales_bdr"):
        is_us = any(k in job_lower for k in ["usa", "u.s.", "us market", "united states", "american"])
        has_cold_call = any(k in job_lower for k in ["cold call", "cold calling", "outbound", "bdr", "sdr"])

        us_clause = (
            " with **US academic background (B.B.A., California, USA)**, **US company experience (Brainwave Science, Inc.)**, and **C1 English fluency**"
            if is_us
            else " with international experience across US and European markets and **C1 English fluency**"
        )

        if role_track == "recruiting":
            outreach_phrase = (
                "**BDR outreach, cold calling, candidate engagement, and persuasive communication**"
                if has_cold_call
                else "**candidate engagement, persuasive communication, and full-lifecycle follow-ups**"
            )
            return (
                f"People-focused **{detected_title}** candidate with 6+ years of international experience in "
                f"**stakeholder communication, B2B client advisory, and relationship management**{us_clause}. "
                f"Backed by an **M.Sc. in Social Psychology** and **M.Sc. in International Business & Management**, "
                f"skilled in {outreach_phrase}, **behavioral assessment, retention strategies, and high-volume pipeline tracking**. "
                f"Proven ability to build rapport quickly with diverse audiences, manage end-to-end follow-ups in "
                f"**Asana (similar to Jira)** and Agile remote environments, and consistently deliver **measurable conversion and retention results**."
            )
        else:
            outreach_phrase = (
                "**BDR prospecting, cold calling, B2B outreach, and consultative selling**"
                if has_cold_call
                else "**B2B outreach, consultative client advisory, and commercial growth**"
            )
            return (
                f"Results-driven **{detected_title}** candidate with 6+ years of international experience in "
                f"**B2B client relations, stakeholder communication, and commercial strategy**{us_clause}. "
                f"Backed by an **M.Sc. in Social Psychology** and **M.Sc. in International Business & Management**, "
                f"skilled in {outreach_phrase}, **behavioral insight, client retention, and C-suite presentations**. "
                f"Experienced in **pipeline & KPI tracking, Asana (similar to Jira), and remote cross-functional collaboration** "
                f"to drive measurable revenue and client satisfaction."
            )

    # Data / AI / BI / Analytics track
    summary_cfg = base_cv["summary"]
    role_prefix = "Data Analyst"
    if any(k in detected_title.lower() for k in ["ai", "generative", "llm"]):
        role_prefix = "Data & AI Analyst"
    elif any(k in detected_title.lower() for k in ["bi", "business intelligence"]):
        role_prefix = "BI & Data Analyst"
    elif "marketing" in detected_title.lower():
        role_prefix = "Marketing & Data Analyst"
    elif "governance" in detected_title.lower():
        role_prefix = "Data & Governance Analyst"
    elif "product" in detected_title.lower():
        role_prefix = "Product & Data Analyst"
    elif "analytics engineer" in detected_title.lower():
        role_prefix = "Data Analyst / Analytics Engineer"

    tool_match_map = {
        "AI": ["AI", "Generative AI / LLMs"],
        "SQL": ["SQL"],
        "Python": ["Python"],
        "R": ["R"],
        "Power BI": ["Power BI"],
        "advanced Excel": ["Excel"],
        "Tableau": ["Tableau"],
    }
    tools = list(summary_cfg["tools"])
    tools.sort(
        key=lambda t: (
            -sum(1 for k in tool_match_map.get(t, []) if k in matched),
            summary_cfg["tools"].index(t),
        )
    )
    tools_str = ", ".join(tools[:-1]) + f", and {tools[-1]}"

    comp_keywords = {
        "data cleaning": ["data cleaning", "wrangling", "etl", "data quality", "validation"],
        "feature engineering": ["feature", "machine learning", "ml", "modeling"],
        "EDA": ["eda", "exploratory", "anomaly"],
        "marketing/finance KPI tracking": ["marketing", "finance", "kpi", "sales", "campaign", "revenue"],
        "predictive modeling (regression)": ["predictive", "regression", "forecasting", "statistical", "churn", "modeling"],
        "visualization": ["visualization", "dashboard", "power bi", "tableau", "reporting", "bi"],
    }
    comps = list(summary_cfg["competencies"])
    comps.sort(
        key=lambda c: (
            -sum(1 for kw in comp_keywords.get(c, []) if kw in job_lower),
            summary_cfg["competencies"].index(c),
        )
    )
    comps_str = ", ".join(comps[:-1]) + f", and {comps[-1]}"

    if "Generative AI / LLMs" in matched or "AI" in matched:
        extra_focus = " Experienced in **AI output evaluation, generative AI workflows, and ethical AI / data governance**, alongside "
    elif "Data Governance" in matched or "Data Privacy & Ethical AI" in matched:
        extra_focus = " Experienced in **data governance enablement, data standardization, and data privacy**, alongside "
    elif "Statistical Analysis" in matched:
        extra_focus = " Experienced in **statistical modeling, hypothesis & A/B testing**, alongside "
    else:
        extra_focus = " Experienced in "

    return (
        f"{role_prefix} with {summary_cfg['years']} years of experience transforming complex datasets into "
        f"actionable business insights using **{tools_str}**. "
        f"Skilled in **{comps_str}**, with a proven ability to communicate findings to non-technical stakeholders."
        f"{extra_focus}**Asana (similar to Jira)**, Agile environments, cross-functional collaboration, and delivering "
        f"**data-driven recommendations that optimize business decisions**."
    )


def _build_people_core_skills(profile: Dict[str, Any], base_cv: Dict[str, Any]) -> List[str]:
    """Build Core Skills emphasizing communication, social psychology, B2B/BDR outreach, and US/remote readiness."""
    # Fix: for recruiting/BDR/sales roles, surface real transferable skills first instead of ML/SPSS
    job_lower = profile["lower_text"]
    has_cold_call = any(k in job_lower for k in ["cold call", "cold calling", "outbound", "bdr", "sdr"])
    is_us = any(k in job_lower for k in ["usa", "u.s.", "us market", "united states", "american"])

    skills: List[str] = [
        "**Communication, Persuasion & Stakeholder Relations** | Remote & Cross-Cultural Collaboration",
        "**Social Psychology & Behavioral Insight** (M.Sc., Tilburg University) | Rapport Building & Motivation",
    ]
    if has_cold_call:
        skills.append("**BDR Outreach, Cold Calling & Lead Follow-Up** | B2B Client Advisory & Pipeline Conversion")
    else:
        skills.append("**B2B Client Relations, Advisory & Full-Lifecycle Follow-Ups** | Engagement & Retention")

    if is_us:
        skills.append("**USA & International Market Readiness** | B.B.A. (California, USA), US Company Experience, C1 English")
    else:
        skills.append("**International & Remote Collaboration** | Multilingual (English, Serbian, Russian C1; Dutch, German B2)")

    skills.extend([
        "**Training, Onboarding & Process Enablement** | Company-Wide Business Conduct Programs",
        "Pipeline & KPI Tracking: Excel, Power BI, Tableau | **Asana (similar to Jira)** & Agile Workflows",
        "Client Research, Interviewing & Survey Design | Translating Business Goals into Actionable Plans",
        "**Industries: FMCG, telecommunications, banking, hospitality, B2B consulting**",
    ])
    return skills


def _strip_bold(text: str) -> str:
    return text.replace("**", "")


def _extract_new_experience_section(block: str) -> Dict[str, Any]:
    """Parse a multi-line 'add a new section ...' Live Prompt command into a structured experience dict."""
    # Feature: execute structural Live Prompt commands that add a brand-new Experience section
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    if not lines:
        return {}

    header = lines[0]
    above_company = ""
    m_above = re.search(r'above\s+"([^"]+)"|above\s+([A-Z][A-Za-z0-9&\s]+?)(?:\s+section|\s*[:.,]|$)', header, flags=re.I)
    if m_above:
        above_company = (m_above.group(1) or m_above.group(2) or "").strip()

    dates = "Present"
    m_dates = re.search(r"dates?\s*[:\-]\s*(?:from\s+)?([^\.\n]+?)(?:\.|\n|$)", header, flags=re.I)
    if m_dates:
        raw_dates = m_dates.group(1).strip(" .,:;")
        raw_dates = re.sub(r"\b5th\s+of\s+november\b", "Nov 5", raw_dates, flags=re.I)
        raw_dates = re.sub(r"\s*-\s*present\b", " – Present", raw_dates, flags=re.I)
        dates = raw_dates

    # Extract Role | Company from header (e.g. "Truck Driver Recruiter | Milepost Recruiting")
    role = ""
    company = ""
    m_pipe = re.search(r"([A-Za-z0-9/&,\-\s]{3,55})\s*\|\s*([A-Za-z0-9&.,'\-\s]{2,55})$", header)
    if m_pipe:
        left = m_pipe.group(1).strip(" .,:;-")
        # Keep only the part after the last sentence period or colon
        left = re.split(r"[.:]\s+", left)[-1].strip()
        right = m_pipe.group(2).strip(" .,:;-")
        role = left
        company = right
    else:
        # Try "section: <Role/Company>"
        m_after_colon = re.search(r"section\s*[:\-]\s*([^.\n]+)", header, flags=re.I)
        if m_after_colon:
            role = m_after_colon.group(1).strip(" .,:;")
        company = "Independent Experience"

    if not company:
        company = "New Experience"
    if not role:
        role = "Specialist"

    bullets: List[str] = []
    for ln in lines[1:]:
        cleaned = re.sub(r"^[\-\*•\d\.\)\s]+", "", ln).strip()
        if cleaned and len(cleaned.split()) >= 3:
            if not cleaned.endswith("."):
                cleaned += "."
            bullets.append(cleaned)

    return {
        "company": company,
        "role": role,
        "dates": dates,
        "bullets": bullets,
        "above_company": above_company,
    }


def _parse_education_entries(raw_text: str) -> List[Dict[str, Any]]:
    """Parse one or more education items (separated by newlines, semicolons, or year ranges like '2009 - 2010')."""
    # Feature: parse multi-item Education Live Prompt text cleanly into structured CV education entries
    entries: List[Dict[str, Any]] = []
    date_re = re.compile(r"((?:19|20)\d{2}\s*[-–]\s*(?:(?:19|20)\d{2}|present))", flags=re.I)

    # First split on newlines and semicolons
    chunks: List[str] = []
    for line in raw_text.splitlines():
        for part in line.split(";"):
            part = part.strip(" -–,;•*")
            if part:
                chunks.append(part)

    # Further split any chunk that packs multiple "School YYYY - YYYY" items on one line
    expanded: List[str] = []
    for chunk in chunks:
        matches = list(date_re.finditer(chunk))
        if len(matches) <= 1:
            expanded.append(chunk)
        else:
            start = 0
            for m in matches:
                seg = chunk[start : m.end()].strip(" -–,;•*")
                if seg:
                    expanded.append(seg)
                start = m.end()
            tail = chunk[start:].strip(" -–,;•*")
            if tail and len(tail) >= 3:
                expanded.append(tail)

    for item in expanded:
        m_date = date_re.search(item)
        dates = ""
        text_part = item
        if m_date:
            dates = re.sub(r"\s*[-–]\s*", " – ", m_date.group(1).strip())
            text_part = (item[: m_date.start()] + " " + item[m_date.end() :]).strip(" -–,;:|")
        text_part = re.sub(r"\s+", " ", text_part).strip(" -–,;:|")
        if not text_part:
            continue

        # Split into Institution and Degree/Program if separated by " - " or " – "
        institution = text_part
        degree = ""
        m_split = re.split(r"\s+[-–]\s+", text_part, maxsplit=1)
        if len(m_split) == 2 and m_split[0].strip() and m_split[1].strip():
            institution = m_split[0].strip()
            degree = m_split[1].strip()

        entries.append({
            "institution": institution,
            "degree": degree,
            "dates": dates,
            "detail_label": "",
            "detail_text": "",
            "italic_label": False,
        })
    return entries


def parse_live_prompt(custom_prompt: str) -> Dict[str, Any]:
    """Interpret Live Prompt as official multi-step user commands rather than literal copy-paste text."""
    # Feature: execute structural commands (add new section, add company bullet, add education/certs/languages/projects/skills, emphasize, remove, tone)
    result: Dict[str, Any] = {
        "raw": (custom_prompt or "").strip(),
        "boost_terms": [],
        "exclude_terms": [],
        "add_items": [],
        "new_sections": [],
        "company_bullets": [],
        "company_title_changes": [],
        "add_education": [],
        "add_certifications": [],
        "add_languages": [],
        "add_projects": [],
        "add_summary_notes": [],
        "add_tech_skills": [],
        "add_core_skills": [],
        "set_phone": "",
        "remove_phone": False,
        "set_email": "",
        "set_location": "",
        "set_headline": "",
        "add_links": [],
        "text_replacements": [],
        "remove_targets": [],
        "concise": False,
        "warm": False,
        "formal": False,
        "avoid_data_focus": False,
        "role_override": "",
    }
    if not result["raw"]:
        return result

    # Strip meta-instruction wrappers like "Do not include the following instructions in the CV, just the part in brackets:"
    # Fix: prevents "Do not include ..." from ever triggering the "include" bullet rule or leaking into CV text
    cleaned_raw = re.sub(
        r"^(?:please\s+)?(?:do\s+not|don'?t|never)\s+include\s+(?:the\s+following\s+)?instructions?[^:\n]*:\s*",
        "",
        result["raw"],
        flags=re.I,
    ).strip()

    # Step 0: Segment multi-step prompts on transition markers ("First,", "Next,", "Second,", "Third,", "Also,", "Finally,")
    step_splitter = re.compile(
        r"(?:^|\n+|\.\s+)(?=(?:first|second|third|next|then|also|finally|lastly)\s*[,:]?\s+)",
        flags=re.I,
    )
    segments = [s.strip() for s in step_splitter.split(cleaned_raw) if s.strip()]

    def _split_terms(chunk: str) -> List[str]:
        chunk = re.sub(r"\b(?:my|the|any|all|on|in|for|skills?|experience|background|focus|section|project|bullet)\b", " ", chunk, flags=re.I)
        parts = re.split(r",|\band\b|\b&\b|/", chunk, flags=re.I)
        return [re.sub(r"\s+", " ", t).strip(" .:-") for t in parts if len(t.strip(" .:-")) >= 2]

    def _extract_target_section(text: str) -> str:
        """Detect if instruction targets a standard non-experience CV section (Education, Certifications, Languages, Projects, Summary, Skills)."""
        low_t = text.lower()
        if re.search(r"\b(?:in|under|to|into)\s+(?:the\s+|my\s+)?education(?:\s+section)?\b", low_t):
            return "education"
        if re.search(r"\b(?:in|under|to|into)\s+(?:the\s+|my\s+)?certifications?(?:\s+section)?\b", low_t):
            return "certifications"
        if re.search(r"\b(?:in|under|to|into)\s+(?:the\s+|my\s+)?languages?(?:\s+section)?\b", low_t):
            return "languages"
        if re.search(r"\b(?:in|under|to|into)\s+(?:the\s+|my\s+)?projects?(?:\s*&\s*impact)?(?:\s+section)?\b", low_t):
            return "projects"
        if re.search(r"\b(?:in|under|to|into)\s+(?:the\s+|my\s+)?(?:professional\s+)?summary(?:\s+section)?\b", low_t):
            return "summary"
        if re.search(r"\b(?:in|under|to|into)\s+(?:the\s+|my\s+)?technical\s+skills?(?:\s+section)?\b", low_t):
            return "technical_skills"
        if re.search(r"\b(?:in|under|to|into)\s+(?:the\s+|my\s+)?core\s+skills?(?:\s+section)?\b", low_t):
            return "core_skills"
        return ""

    def _extract_target_company(text: str) -> str:
        m = re.search(
            r"(?:place\s+(?:it\s+)?(?:in|under)|put\s+(?:it\s+)?(?:in|under)|add\s+(?:to|in|under)|in|under|for)\s+(?:the\s+)?([A-Z][A-Za-z0-9&.\-\s]{2,40}?)(?:\s+(?:experience|section|role)\b|\s*[,:]|$)",
            text,
            flags=re.I,
        )
        if m:
            cand = m.group(1).strip(" .,:;")
            non_companies = {
                "the cv", "cv", "my cv", "brackets", "quotes", "summary", "professional summary",
                "projects", "projects & impact", "technical skills", "core skills",
                "education", "certifications", "certification", "languages", "language",
            }
            if cand.lower() not in non_companies:
                return cand
        return ""

    def _extract_title_change(text: str) -> str:
        m = re.search(
            r"(?:change|update|rename|set)\s+(?:the\s+|its\s+)?(?:role\s+|job\s+)?title\s+to\s+([^:\n\"“”\[\]]+)",
            text,
            flags=re.I,
        )
        if m:
            return m.group(1).strip(" .,:;")
        return ""

    remaining_clauses: List[str] = []

    for seg in segments:
        seg_clean = re.sub(r"^(?:first|second|third|next|then|also|finally|lastly)\s*[,:]?\s+", "", seg, flags=re.I).strip()
        seg_clean = re.sub(
            r"^(?:please\s+)?(?:do\s+not|don'?t|never)\s+include\s+(?:the\s+following\s+)?instructions?[^:\n]*:\s*",
            "",
            seg_clean,
            flags=re.I,
        ).strip()
        seg_low = seg_clean.lower()

        # Command 0a: Universal text replacements — both quoted ("instead of 'X' write 'Y'", "replace 'X' with 'Y'")
        # AND unquoted ("Change Belgrade, Serbia to Utrecht, Netherlands", "Replace X with Y")
        # Feature: lets Live Prompt execute direct text edits anywhere in the CV like chatting with ChatGPT
        repl_pattern = re.compile(
            r'(?:instead\s+of\s+["“]([^"”]+)["”]\s+(?:write|use|put)\s*:?\s*["“]([^"”]+)["”])'
            r'|(?:(?:replace|change|rename)\s+["“]([^"”]+)["”]\s+(?:with|to)\s*:?\s*["“]([^"”]+)["”])',
            flags=re.I,
        )
        repl_matches = list(repl_pattern.finditer(seg_clean))
        if repl_matches:
            for rm in repl_matches:
                old_t = (rm.group(1) or rm.group(3) or "").strip()
                new_t = (rm.group(2) or rm.group(4) or "").strip()
                if old_t and new_t:
                    result["text_replacements"].append({"old": old_t, "new": new_t})
            leftover = repl_pattern.sub("", seg_clean).strip(" ,.;:and")
            if len(leftover) < 12:
                continue
            seg_clean = leftover
            seg_low = seg_clean.lower()

        # Unquoted direct replacements (e.g. "Change Belgrade, Serbia to Utrecht, Netherlands." / "Instead of X write Y")
        unquoted_repl_pattern = re.compile(
            r"(?:(?:replace|change|rename)\s+(?!(?:my\s+|the\s+|its\s+)?(?:email|phone|mobile|location|headline|role|job\s+title|title)\b)([^.\n;!?\"“”]{2,80}?)\s+(?:with|to)\s+([^.\n;!?\"“”]{2,80}))"
            r"|(?:instead\s+of\s+([^.\n;!?\"“”]{2,80}?)\s+(?:write|use|put)\s*:?\s*([^.\n;!?\"“”]{2,80}))",
            flags=re.I,
        )
        uq_matches = list(unquoted_repl_pattern.finditer(seg_clean))
        if uq_matches:
            for um in uq_matches:
                old_t = (um.group(1) or um.group(3) or "").strip(" .,:;")
                new_t = (um.group(2) or um.group(4) or "").strip(" .,:;")
                if old_t and new_t and old_t.lower() != new_t.lower():
                    result["text_replacements"].append({"old": old_t, "new": new_t})
                    seg_clean = seg_clean.replace(um.group(0), "").strip(" ,.;:")
            seg_low = seg_clean.lower()
            if len(seg_clean) < 8:
                continue

        # Command 0b: Header / Contact commands (add/change/remove phone number, email, location, headline, links)
        if re.search(r"\b(?:remove|delete|drop|hide|omit)\s+(?:my\s+|the\s+)?(?:phone|mobile|tel(?:ephone)?)(?:\s+number)?\b", seg_low):
            result["remove_phone"] = True
            seg_clean = re.sub(
                r"\b(?:please\s+)?(?:remove|delete|drop|hide|omit)\s+(?:my\s+|the\s+)?(?:phone|mobile|tel(?:ephone)?)(?:\s+number)?\b[,.;:\s]*",
                "",
                seg_clean,
                flags=re.I,
            ).strip()
            seg_low = seg_clean.lower()
            if not seg_clean:
                continue

        m_phone_cmd = re.search(
            r"\b(?:add|include|put|set|update|change|insert)\s+(?:my\s+|the\s+)?(?:phone|mobile|cell|tel(?:ephone)?|contact)(?:\s+number)?[^:\n\d+]{0,45}[:\-]?\s*[\"“']?(\+?\d[\d\s\-()\/]{5,}\d)[\"”']?",
            seg_clean,
            flags=re.I,
        )
        if not m_phone_cmd and not re.search(r"\b(?:remove|delete|drop|hide|omit)\b", seg_low):
            m_phone_cmd = re.search(
                r"\b(?:phone|mobile|tel(?:ephone)?)\s*(?:number)?[^:\n\d+]{0,40}[:\-]\s*[\"“']?(\+?\d[\d\s\-()\/]{5,}\d)[\"”']?",
                seg_clean,
                flags=re.I,
            )
        if m_phone_cmd:
            result["set_phone"] = re.sub(r"\s+", " ", m_phone_cmd.group(1)).strip()
            seg_clean = seg_clean.replace(m_phone_cmd.group(0), "").strip(" ,.;:")
            seg_low = seg_clean.lower()
            if len(seg_clean) < 8:
                continue

        m_email_cmd = re.search(
            r"\b(?:add|set|update|change|replace|use)\s+(?:my\s+|the\s+)?email(?:\s+address)?(?:\s+from\s+[\w.+-]+@[\w-]+\.[\w.-]+)?(?:\s+(?:to|with|as|is))?\s*:?\s*[\"“']?([\w.+-]+@[\w-]+\.[\w.-]+)[\"”']?",
            seg_clean,
            flags=re.I,
        )
        if not m_email_cmd and not re.search(r"\b(?:remove|delete|drop|hide|omit)\b", seg_low):
            m_email_cmd = re.search(
                r"\bemail(?:\s+address)?\s*[:\-]\s*[\"“']?([\w.+-]+@[\w-]+\.[\w.-]+)[\"”']?",
                seg_clean,
                flags=re.I,
            )
        if m_email_cmd:
            result["set_email"] = m_email_cmd.group(1).strip().rstrip(".,;:)\"'")
            seg_clean = seg_clean.replace(m_email_cmd.group(0), "").strip(" ,.;:")
            seg_low = seg_clean.lower()
            if len(seg_clean) < 8:
                continue

        m_loc_cmd = re.search(
            r"\b(?:set|update|change|replace)\s+(?:my\s+|the\s+)?location(?:\s+(?:to|with))?\s*:?\s*[\"“']?([^\"”\n.;]{2,60})[\"”']?",
            seg_clean,
            flags=re.I,
        )
        if m_loc_cmd:
            result["set_location"] = m_loc_cmd.group(1).strip(" .,:;")
            seg_clean = seg_clean.replace(m_loc_cmd.group(0), "").strip(" ,.;:")
            seg_low = seg_clean.lower()
            if len(seg_clean) < 8:
                continue

        m_hl_cmd = re.search(
            r"\b(?:set|update|change|replace)\s+(?:my\s+|the\s+)?headline(?:\s+(?:to|with))?\s*:?\s*[\"“']?([^\"”\n.;]{3,90})[\"”']?",
            seg_clean,
            flags=re.I,
        )
        if m_hl_cmd:
            result["set_headline"] = m_hl_cmd.group(1).strip(" .,:;")
            seg_clean = seg_clean.replace(m_hl_cmd.group(0), "").strip(" ,.;:")
            seg_low = seg_clean.lower()
            if len(seg_clean) < 8:
                continue

        m_link_cmd = re.search(
            r"\b(?:add|include)\s+(?:my\s+|a\s+)?(?:([A-Za-z0-9 ]{2,20})\s+)?(?:link|url|profile)?\s*:?\s*(https?://\S+)",
            seg_clean,
            flags=re.I,
        )
        if m_link_cmd:
            url_val = m_link_cmd.group(2).rstrip(".,;)")
            lbl = (m_link_cmd.group(1) or "").strip()
            if not lbl:
                lbl = "GitHub" if "github" in url_val.lower() else ("Portfolio" if "portfolio" in seg_low else "Website")
            result["add_links"].append({"label": lbl.title(), "url": url_val})
            seg_clean = seg_clean.replace(m_link_cmd.group(0), "").strip(" ,.;:")
            seg_low = seg_clean.lower()
            if len(seg_clean) < 8:
                continue

        # Command A: Add a brand-new Experience section
        if re.search(r"\badd\s+(?:a\s+)?new\s+(?:independent\s+)?(?:experience\s+)?section\b|\bmake\s+it\s+my\s+latest\s+experience\b", seg_low):
            sec = _extract_new_experience_section(seg_clean)
            if sec.get("company") and sec.get("bullets"):
                result["new_sections"].append(sec)
                continue

        # Command B: Add skill(s) to Technical Skills or Core Skills (strip matched clause instead of dropping remaining commands)
        m_tech = re.search(
            r"\b(?:add|include|put)\s+([^.\n;]+?)\s+(?:to|in|into|under)\s+(?:my\s+)?technical\s+skills?\b",
            seg_clean,
            flags=re.I,
        )
        if not m_tech:
            m_tech = re.search(
                r"\b(?:in|under)\s+(?:my\s+)?technical\s+skills?\s*(?:section)?\s*[:,]?\s*(?:add|include|put)\s+([^.\n;]+)",
                seg_clean,
                flags=re.I,
            )
        if m_tech and not re.search(r"\b(?:do\s+not|don'?t|never)\s+include\b", seg_low):
            skills_raw = m_tech.group(1).strip(" .,\"':")
            for sk in re.split(r",|\band\b", skills_raw, flags=re.I):
                sk = sk.strip(" .,\"':")
                if sk:
                    result["add_tech_skills"].append(sk)
            seg_clean = seg_clean.replace(m_tech.group(0), "").strip(" ,.;:")
            seg_low = seg_clean.lower()
            if len(seg_clean) < 8:
                continue

        m_core = re.search(
            r"\b(?:add|include|put)\s+([^.\n;]+?)\s+(?:to|in|into|under)\s+(?:my\s+)?core\s+skills?\b",
            seg_clean,
            flags=re.I,
        )
        if m_core and not re.search(r"\b(?:do\s+not|don'?t|never)\s+include\b", seg_low):
            skills_raw = m_core.group(1).strip(" .,\"':")
            if skills_raw:
                result["add_core_skills"].append(skills_raw)
            seg_clean = seg_clean.replace(m_core.group(0), "").strip(" ,.;:")
            seg_low = seg_clean.lower()
            if len(seg_clean) < 8:
                continue

        # Command C (Universal Instruction vs Quoted/Bracketed CV Text separator):
        # Everything OUTSIDE "..." / “...” / [...] is treated strictly as instructions (target company, title change, etc.);
        # ONLY the text INSIDE quotes/brackets is placed into the CV!
        quote_pattern = re.compile(r'"([^"]{6,})(?:"|$)|“([^”]{6,})(?:”|$)|\[([^\]]{6,})(?:\]|$)', flags=re.DOTALL)
        quoted_matches = [next(g for g in m.groups() if g is not None).strip() for m in quote_pattern.finditer(seg_clean)]
        if quoted_matches:
            instruction_part = quote_pattern.sub("", seg_clean).strip()
            # Fix: if instruction outside quotes is remove/delete/drop/hide, route quoted text to remove_targets instead of adding it
            if re.search(r"\b(?:remove|delete|drop|hide|omit|erase|clear)\b", instruction_part, flags=re.I):
                for q_block in quoted_matches:
                    q_clean = re.sub(r"\s+", " ", q_block).strip(" .,:;\"'").lower()
                    if q_clean and q_clean not in result["remove_targets"]:
                        result["remove_targets"].append(q_clean)
                continue
            target_section = _extract_target_section(instruction_part)
            if target_section == "education":
                for q_block in quoted_matches:
                    result["add_education"].extend(_parse_education_entries(q_block))
                continue
            if target_section == "certifications":
                for q_block in quoted_matches:
                    for ln in re.split(r"\n|;", q_block):
                        ln = ln.strip(" -–,;•*")
                        if ln:
                            m_dt = re.search(r"((?:19|20)\d{2}|\d{2}\.\d{2}\.\d{4})", ln)
                            dt = m_dt.group(1) if m_dt else ""
                            title = ln.replace(dt, "").strip(" |–-,") if dt else ln
                            result["add_certifications"].append({"title": title, "date": dt})
                continue
            if target_section == "languages":
                for q_block in quoted_matches:
                    for ln in re.split(r"\n|;|,|\|", q_block):
                        ln = ln.strip(" -–,;•*")
                        if ln:
                            result["add_languages"].append(ln)
                continue
            if target_section == "projects":
                for q_block in quoted_matches:
                    for ln in [l.strip() for l in q_block.splitlines() if l.strip()]:
                        if ":" in ln:
                            head, rest = ln.split(":", 1)
                            result["add_projects"].append({"client": head.strip(), "text": rest.strip()})
                        else:
                            result["add_projects"].append({"client": "Highlighted Project", "text": ln})
                continue
            if target_section == "summary":
                for q_block in quoted_matches:
                    result["add_summary_notes"].append(q_block.strip())
                continue
            if target_section == "technical_skills":
                for q_block in quoted_matches:
                    for sk in re.split(r",|;|\n", q_block):
                        sk = sk.strip(" -–,;•*")
                        if sk:
                            result["add_tech_skills"].append(sk)
                continue
            if target_section == "core_skills":
                for q_block in quoted_matches:
                    for sk in [l.strip(" -–,;•*") for l in q_block.splitlines() if l.strip()]:
                        result["add_core_skills"].append(sk)
                continue

            target_company = _extract_target_company(instruction_part)
            new_role_title = _extract_title_change(instruction_part)

            if new_role_title and target_company:
                result["company_title_changes"].append({"company": target_company, "new_role": new_role_title})

            # Preserve concise context like "2 year BDR" if mentioned in instruction_part alongside a single quoted bullet
            m_yrs = re.search(r"(\d+\s*[\-\s]?years?\s+BDR)", instruction_part, flags=re.I)

            for q_block in quoted_matches:
                # If multi-line inside quotes, each non-empty line is a bullet; if single paragraph, keep intact as 1 cohesive bullet
                q_lines = [re.sub(r"^[\-\*•\d\.\)\s]+", "", ln.strip()).strip() for ln in q_block.splitlines() if ln.strip()]
                for q_ln in q_lines:
                    bullet_txt = re.sub(r"\s+", " ", q_ln).strip(" ")
                    if m_yrs and "bdr" not in bullet_txt.lower():
                        bullet_txt = f"**{m_yrs.group(1).strip()}:** {bullet_txt}"
                    if not bullet_txt.endswith("."):
                        bullet_txt += "."
                    if target_company:
                        result["company_bullets"].append({"company": target_company, "bullet": bullet_txt})
                    else:
                        result["add_items"].append(bullet_txt)
            continue

        # Command D: Named company section instruction without quotes (e.g. "In Trizma Neuro, change the title to ..." or "In Vox Code: ...")
        target_company = _extract_target_company(seg_clean)
        new_role_title = _extract_title_change(seg_clean)
        if target_company and new_role_title:
            result["company_title_changes"].append({"company": target_company, "new_role": new_role_title})
            continue

        m_comp = re.search(
            r"^(?:place\s+(?:in|under)|in|under|for)\s+(?:the\s+)?([A-Z][A-Za-z0-9&.\-\s]{2,40}?)\s*(?:section|role|experience)?\s*[,:]\s*(.+)",
            seg_clean,
            flags=re.I | re.DOTALL,
        )
        if m_comp:
            target_company = m_comp.group(1).strip(" .,:;")
            rest = m_comp.group(2).strip()
            cleaned_rest = re.sub(
                r"^(?:please\s+)?(?:add|include|mention)\s+(?:that\s+i\s+|my\s+)?",
                "",
                rest,
                flags=re.I,
            ).strip(" .")
            if cleaned_rest:
                cleaned_rest = cleaned_rest[0].upper() + cleaned_rest[1:] + "."
                result["company_bullets"].append({"company": target_company, "bullet": cleaned_rest})
                continue

        # Fix: join line breaks that immediately follow a command verb (e.g. "Remove \nSAAS Marina...")
        seg_clean = re.sub(
            r"\b(remove|delete|drop|hide|omit|erase|exclude|add|include|put|replace|change)\s*[:\-]?\s*\n+\s*",
            r"\1 ",
            seg_clean,
            flags=re.I,
        )
        # Otherwise split into normal instruction clauses
        for line in seg_clean.splitlines():
            line = re.sub(r"^[\-\*•\d\.\)\s]+", "", line.strip()).strip()
            if not line:
                continue
            parts = re.split(r"\s*;\s*|(?<=[.!?])\s+", line)
            for p in parts:
                p = p.strip(" .")
                if p:
                    remaining_clauses.append(p)

    for clause in remaining_clauses:
        low = clause.lower()

        # 1. Detect tone / length directives (never insert as CV bullets)
        if any(k in low for k in ["shorter", "concise", "brief", "keep it short", "trim"]):
            result["concise"] = True
        if any(k in low for k in ["warmer", "warm tone", "friendly", "enthusiastic", "personable"]):
            result["warm"] = True
        if any(k in low for k in ["more formal", "formal tone", "executive tone"]):
            result["formal"] = True

        # 2. Detect explicit anti-data-science / pivot directives
        if re.search(r"\b(?:less|not|no|remove|drop|avoid|instead\s+of|don'?t\s+(?:focus|make|keep))\b.*\b(?:data\s+science|data\s+analyst|data\s+focused|heavily\s+data)\b", low):
            result["avoid_data_focus"] = True

        # 3. Detect explicit role override ("tailor for X", "target role: X", "position: X")
        m_role = re.search(r"(?:tailor\s+(?:my\s+cv\s+)?(?:for|to)|target\s+role\s*[:\-]|change\s+role\s+to)\s+(.+)", clause, flags=re.I)
        if m_role:
            candidate = m_role.group(1).strip(" .,:;")
            candidate = re.split(r"\b(?:position|role|and\s+|instead\s+of|with\s+focus)\b", candidate, flags=re.I)[0].strip(" .,:;")
            if 3 <= len(candidate) <= 65:
                result["role_override"] = candidate

        # 4. Detect exclude / remove / hide directives
        m_excl = re.search(
            r"(?:remove|drop|hide|omit|delete|exclude|don'?t\s+(?:mention|include|show)|less\s+focus\s+on|de[\-\s]?emphasize)\s+(.+)",
            clause,
            flags=re.I,
        )
        if m_excl:
            excl_target = re.split(r"\b(?:and\s+(?:emphasize|highlight|focus|include|add|make)|instead)\b", m_excl.group(1), flags=re.I)[0]
            # Keep raw target phrases (e.g. "Milepost Recruiting", "SAAS Marina (Moscow, Russia)", "German") for universal section removal
            # Fix: do not split on commas inside parentheses like "(Belgrade, Serbia)" or "(Moscow, Russia)"
            parts_outer: List[str] = []
            buf: List[str] = []
            depth = 0
            for ch in excl_target:
                if ch == "(":
                    depth += 1
                    buf.append(ch)
                elif ch == ")" and depth > 0:
                    depth -= 1
                    buf.append(ch)
                elif ch == "," and depth == 0:
                    parts_outer.append("".join(buf))
                    buf = []
                else:
                    buf.append(ch)
            if buf:
                parts_outer.append("".join(buf))

            for raw_p in parts_outer:
                for part in re.split(r"\band\b", raw_p, flags=re.I):
                    cleaned_target = re.sub(
                        r"^(?:please\s+)?(?:remove|drop|hide|omit|delete|exclude)\s+",
                        "",
                        part.strip(" .,:;\"'"),
                        flags=re.I,
                    ).strip()
                    cleaned_target = re.sub(r"^(?:the|my|from\s+my\s+cv|from\s+cv|section)\s+", "", cleaned_target, flags=re.I).strip()
                    cleaned_target = re.sub(r"\s+(?:from\s+(?:my\s+)?cv|section)$", "", cleaned_target, flags=re.I).strip()
                    if len(cleaned_target) >= 2 and cleaned_target.lower() not in result["remove_targets"]:
                        result["remove_targets"].append(cleaned_target.lower())
            result["exclude_terms"].extend(_split_terms(excl_target))

        # 5. Detect emphasize / focus / highlight / point out directives
        m_boost = re.search(
            r"(?:emphasize|focus(?:\s+more)?\s+on|highlight|point\s+out|prioritize|stress|showcase|lead\s+with)\s+(.+)",
            clause,
            flags=re.I,
        )
        if m_boost:
            boost_target = re.split(r"\b(?:and\s+(?:remove|drop|hide|make|keep)|instead\s+of)\b", m_boost.group(1), flags=re.I)[0]
            result["boost_terms"].extend(_split_terms(boost_target))

        # 6. Detect add / include / mention experience directives OR standalone factual experience statements
        is_negated_include = bool(re.search(r"\b(?:do\s+not|don'?t|never|not)\s+(?:include|add|mention|put)\b", low))
        is_pure_directive = bool(
            m_excl or m_boost or m_role or is_negated_include
            or re.search(r"^(?:please\s+)?(?:make|keep|change|rewrite|tone|use\s+a|do\s+not|don'?t|place\s+in|update\s+the)\b", low)
        )
        m_add = None if is_negated_include else re.search(
            r"(?:^|\b)(?:please\s+)?(?:add|include|mention)\s+(?:that\s+i\s+|my\s+experience\s+(?:with|in|of)\s+|experience\s*[:\-]\s*|that\s+)?(.+)",
            clause,
            flags=re.I,
        )
        if m_add:
            fact = m_add.group(1).strip(" .")
            if fact and not re.match(r"^(?:this|it|them)\s+in\b", fact.lower()):
                fact = fact[0].upper() + fact[1:]
                if not fact.endswith("."):
                    fact += "."
                result["add_items"].append(fact)
        elif not is_pure_directive and len(clause.split()) >= 4:
            fact = clause[0].upper() + clause[1:]
            if not fact.endswith("."):
                fact += "."
            result["add_items"].append(fact)

    result["boost_terms"] = list(dict.fromkeys(t.lower() for t in result["boost_terms"] if t))
    result["exclude_terms"] = list(dict.fromkeys(t.lower() for t in result["exclude_terms"] if t))
    return result


def _match_experience_company_index(
    item_text: str,
    full_prompt: str,
    experience: List[Dict[str, Any]],
) -> Tuple[int, str]:
    """Match a Live Prompt item to the corresponding company in Professional Experience.

    Returns (index, matched_alias) or (-1, "") if no company was mentioned.
    """
    # Feature: auto-route Live Prompt details to the mentioned company section (Company A -> Company A, etc.)
    def _company_aliases(company_name: str) -> List[str]:
        clean = re.sub(r",?\s*\b(?:inc|llc|ltd|corp|gmbh)\.?\b", "", company_name, flags=re.I).strip()
        aliases = [company_name.lower(), clean.lower()]
        # Also include the distinctive first word if >= 4 chars (e.g. "vox", "brainwave", "trizma", "independent")
        words = [w.lower() for w in re.findall(r"[A-Za-z0-9]+", clean) if len(w) >= 4]
        if words:
            aliases.append(words[0])
        if "independent" in clean.lower():
            aliases.extend(["consulting", "freelance", "current role", "latest role"])
        return list(dict.fromkeys(a for a in aliases if len(a) >= 3))

    # 1. Prefer a match inside the specific item itself
    item_low = item_text.lower()
    for idx, exp in enumerate(experience):
        for alias in _company_aliases(exp["company"]):
            if re.search(rf"\b{re.escape(alias)}\b", item_low):
                return idx, alias

    # 2. Fallback: check if the full Live Prompt mentions a single specific company
    prompt_low = full_prompt.lower()
    matched_indices = []
    for idx, exp in enumerate(experience):
        for alias in _company_aliases(exp["company"]):
            if re.search(rf"\b{re.escape(alias)}\b", prompt_low):
                matched_indices.append((idx, alias))
                break
    if len(matched_indices) == 1:
        return matched_indices[0]

    return -1, ""


def _clean_company_prefix(item: str, company_name: str, alias: str) -> str:
    """Strip redundant leading 'At <Company>, ' or '<Company>: ' once placed under that company's section."""
    clean_co = re.sub(r",?\s*\b(?:inc|llc|ltd|corp|gmbh)\.?\b", "", company_name, flags=re.I).strip(" .,")
    # Order longest to shortest so "Brainwave Science" strips completely before "Brainwave"
    names = sorted(set([company_name.strip(" .,"), clean_co, alias]), key=len, reverse=True)
    name_alt = "|".join(re.escape(n) for n in names if n)
    patterns = [
        rf"^(?:at|in|for|under|with)\s+(?:{name_alt})\s*[,:\-–]?\s*(?:i\s+)?",
        rf"^(?:{name_alt})\s*[:\-–]\s*(?:i\s+)?",
    ]
    cleaned = item
    for pat in patterns:
        updated = re.sub(pat, "", cleaned, flags=re.I).strip()
        if updated != cleaned and len(updated) >= 8:
            cleaned = updated[0].upper() + updated[1:]
            break
    return cleaned


def _format_experience_bullet(item: str) -> str:
    if ":" in item and "**" not in item:
        head, rest = item.split(":", 1)
        return f"**{head.strip()}:** {rest.strip()}"
    return item


def _parse_custom_prompt_items(custom_prompt: str) -> List[str]:
    """Backwards-compatible helper returning only cleaned factual experience items from Live Prompt."""
    return parse_live_prompt(custom_prompt)["add_items"]


def _llm_polish_cv(
    tailored: Dict[str, Any],
    job_text: str,
    api_key: str,
    provider: str = "openai",
    live_prompt: str = "",
) -> Tuple[Dict[str, Any], str]:
    """Optionally polish summary and experience bullets with OpenAI or Anthropic, treating Live Prompt as official instructions."""
    lp_block = (
        f"OFFICIAL USER LIVE PROMPT INSTRUCTIONS (HIGHEST PRIORITY — FOLLOW CAREFULLY):\n{live_prompt[:2000]}\n\n"
        if live_prompt and live_prompt.strip()
        else ""
    )
    prompt = (
        "You are an expert CV editor. Tailor the candidate's Professional Summary, Core Skills, and Experience bullet wording "
        "to align naturally with the target job description and follow the user's Live Prompt instructions.\n"
        "STRICT RULES:\n"
        "1. NEVER fabricate skills, tools, companies, dates, metrics, or degrees not present in the input JSON or explicitly supplied by the user's Live Prompt.\n"
        "2. Keep the exact same JSON structure (keys: headline, summary_text, core_skills, experience_bullets).\n"
        "3. Use **bold** sparingly for high-impact terms matching the job description and user instructions.\n"
        "4. Keep the tone concise and ATS-friendly so the CV stays cleanly within 2 pages.\n"
        "5. Return ONLY valid JSON with keys: headline (string), summary_text (string), core_skills (list of strings), "
        "experience_bullets (list of lists of strings matching the exact count per role).\n\n"
        f"{lp_block}"
        f"TARGET JOB DESCRIPTION:\n{job_text[:3500]}\n\n"
        f"CURRENT TAILORED SECTIONS:\n{json.dumps({'headline': tailored['headline'], 'summary_text': tailored['summary_text'], 'core_skills': tailored['core_skills'], 'experience_bullets': [[b for b in exp['bullets']] for exp in tailored['experience']]}, ensure_ascii=False)}"
    )

    try:
        if provider == "anthropic":
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=json.dumps({
                    "model": "claude-3-5-sonnet-latest",
                    "max_tokens": 1500,
                    "messages": [{"role": "user", "content": prompt}],
                }).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw = data["content"][0]["text"]
        else:
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps({
                    "model": "gpt-4o-mini",
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": "You return only valid JSON and never fabricate CV facts."},
                        {"role": "user", "content": prompt},
                    ],
                }).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw = data["choices"][0]["message"]["content"]

        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        parsed = json.loads(m.group(0) if m else raw)

        if isinstance(parsed.get("headline"), str) and parsed["headline"].strip():
            tailored["headline"] = parsed["headline"].strip()
        if isinstance(parsed.get("summary_text"), str) and parsed["summary_text"].strip():
            tailored["summary_text"] = parsed["summary_text"].strip()
        if isinstance(parsed.get("core_skills"), list) and parsed["core_skills"]:
            tailored["core_skills"] = [str(s) for s in parsed["core_skills"]]
        exp_bullets = parsed.get("experience_bullets")
        if isinstance(exp_bullets, list) and len(exp_bullets) == len(tailored["experience"]):
            for idx, new_bullets in enumerate(exp_bullets):
                if isinstance(new_bullets, list) and len(new_bullets) == len(tailored["experience"][idx]["bullets"]):
                    tailored["experience"][idx]["bullets"] = [str(b) for b in new_bullets]
        return tailored, f"LLM polish applied ({provider})"
    except Exception as exc:
        return tailored, f"LLM polish skipped ({exc})"


def tailor_cv(
    base_cv: Dict[str, Any],
    job_text: str,
    job_title: str = "",
    use_llm: bool = False,
    api_key: str = "",
    provider: str = "openai",
    custom_prompt: str = "",
    custom_placement: str = "auto",
) -> Dict[str, Any]:
    """Tailor the base CV to any target job description (data/AI OR recruiting/BDR/sales/people) and execute Live Prompt instructions."""
    lp = parse_live_prompt(custom_prompt)
    custom_items = lp["add_items"]
    boost_terms = lp["boost_terms"]
    exclude_terms = lp["exclude_terms"]

    effective_title_override = job_title.strip() or lp["role_override"]
    boost_text = " ".join(boost_terms + custom_items)
    profile = extract_job_profile(job_text, effective_title_override, custom_prompt=boost_text)
    job_lower = profile["lower_text"]
    job_tokens = profile["tokens"]
    role_track = profile["role_track"]

    # If user explicitly asked to avoid data-science focus in Live Prompt, pivot to people/recruiting/sales track
    if lp["avoid_data_focus"] and role_track == "data_analytics":
        role_track = "recruiting" if any(k in job_lower for k in ["recruit", "hiring", "talent", "driver"]) else "sales_bdr"
        profile["role_track"] = role_track

    tailored: Dict[str, Any] = {
        "name": base_cv["name"],
        "headline": _build_tailored_headline(profile["detected_title"], profile["focus_areas"], role_track),
        "email": base_cv["email"],
        "phone": base_cv.get("phone", ""),
        "location": base_cv["location"],
        "links": copy.deepcopy(base_cv["links"]),
        "summary_text": _build_tailored_summary(base_cv, profile, custom_items),
        "core_skills": [],
        "experience": [],
        "projects": [],
        "education": copy.deepcopy(base_cv["education"]),
        "certifications": [],
        "technical_skills": [],
        "languages": list(base_cv["languages"]),
    }

    changes_summary: List[str] = [
        "Removed hidden white-text prompt-injection note from page 2.",
        f"Pivoted headline and summary for target role ({role_track.replace('_', ' ')}): {profile['detected_title']}.",
    ]

    # 1. Core Skills: pivot completely for Recruiting / BDR / Sales roles, or score/reorder for Data roles
    if role_track in ("recruiting", "sales_bdr"):
        tailored["core_skills"] = _build_people_core_skills(profile, base_cv)
        changes_summary.append(
            "Pivoted Core Skills to highlight communication, social psychology, B2B/BDR outreach, US market readiness, and training."
        )
    else:
        scored_skills = []
        industries_item = None
        for idx, item in enumerate(base_cv["core_skills"]):
            if item["text"].lstrip("*").startswith("Industries:"):
                industries_item = item
                continue
            score = _score_keywords(item["keywords"], job_lower, job_tokens)
            scored_skills.append((score, idx, item))
        scored_skills.sort(key=lambda x: (-x[0], x[1]))

        top_skill_names = []
        for score, _, item in scored_skills:
            txt = item["text"]
            if score >= 3 and "**" not in txt:
                if ":" in txt:
                    head, rest = txt.split(":", 1)
                    txt = f"**{head}:**{rest}"
                elif "|" in txt:
                    head, rest = txt.split("|", 1)
                    txt = f"**{head.strip()}** |{rest}"
                else:
                    txt = f"**{txt}**"
            if score > 0 and len(top_skill_names) < 3:
                top_skill_names.append(_strip_bold(txt).split("|")[0].split(":")[0].strip())
            tailored["core_skills"].append(txt)
        if industries_item is not None:
            tailored["core_skills"].append(industries_item["text"])

        if top_skill_names:
            changes_summary.append(f"Prioritized top Core Skills: {', '.join(top_skill_names)}.")

    # 2. Reorder Experience bullets within each role by JD relevance (keep 'Core tools:' bullet last if present)
    # Also boost communication/client/B2B/psychology/retention bullets for people_commercial tracks!
    people_boost_words = [
        "b2b", "client", "stakeholder", "remote", "communication", "presentation", "engagement",
        "retention", "marketing", "sales", "psychology", "biases", "cross-team", "recommendations",
        "advising", "ambassador", "training",
    ]
    for exp in base_cv["experience"]:
        scored_bullets = []
        core_tools_bullet = None
        for idx, b in enumerate(exp["bullets"]):
            if b["text"].startswith("**Core tools:**"):
                core_tools_bullet = b["text"]
                continue
            score = _score_keywords(b["keywords"], job_lower, job_tokens)
            if role_track in ("recruiting", "sales_bdr"):
                b_low = b["text"].lower()
                score += sum(2 for w in people_boost_words if w in b_low)
            scored_bullets.append((score, idx, b["text"]))
        scored_bullets.sort(key=lambda x: (-x[0], x[1]))
        ordered_bullets = [txt for _, _, txt in scored_bullets]
        if core_tools_bullet is not None:
            ordered_bullets.append(core_tools_bullet)
        entry = {
            "company": exp["company"],
            "role": exp["role"],
            "dates": exp["dates"],
            "bullets": ordered_bullets,
        }
        if exp.get("subtitle"):
            entry["subtitle"] = exp["subtitle"]
        tailored["experience"].append(entry)
    changes_summary.append("Reordered achievements inside each role to lead with the highest-matching bullets.")

    # 3. Reorder Projects & Impact by JD industry/keyword relevance
    # For recruiting/BDR/sales roles, allow 'Managed multiple client projects' (full lifecycle, C-suite, follow-ups) to rise to the top!
    scored_projects = []
    lifecycle_item = None
    for idx, proj in enumerate(base_cv["projects"]):
        if role_track == "data_analytics" and proj["client"].startswith("Managed multiple"):
            lifecycle_item = proj
            continue
        score = _score_keywords(proj["keywords"], job_lower, job_tokens)
        if role_track in ("recruiting", "sales_bdr"):
            p_low = f"{proj['client']} {proj['text']}".lower()
            score += sum(
                3 for w in ["lifecycle", "follow-ups", "c-suite", "training", "customer", "engagement", "sales", "promotions"]
                if w in p_low
            )
        scored_projects.append((score, idx, proj))
    scored_projects.sort(key=lambda x: (-x[0], x[1]))
    for _, _, proj in scored_projects:
        tailored["projects"].append({"client": proj["client"], "text": proj["text"]})
    if lifecycle_item is not None:
        tailored["projects"].append({"client": lifecycle_item["client"], "text": lifecycle_item["text"]})

    top_projects = [p["client"] for p in tailored["projects"][:2]]
    if top_projects:
        changes_summary.append(f"Led Projects & Impact with most relevant case studies: {', '.join(top_projects)}.")

    # 4. Reorder Certifications
    scored_certs = []
    for idx, cert in enumerate(base_cv["certifications"]):
        score = _score_keywords(cert["keywords"], job_lower, job_tokens)
        scored_certs.append((score, idx, cert))
    scored_certs.sort(key=lambda x: (-x[0], x[1]))
    tailored["certifications"] = [
        {"title": c["title"], "date": c["date"]} for _, _, c in scored_certs
    ]

    # 5. Reorder Technical Skills items & categories
    scored_cats = []
    for c_idx, cat in enumerate(base_cv["technical_skills"]):
        scored_items = []
        cat_score = 0
        for i_idx, item in enumerate(cat["items"]):
            s = _score_keywords(item["keywords"], job_lower, job_tokens)
            cat_score += s
            scored_items.append((s, i_idx, item["label"]))
        scored_items.sort(key=lambda x: (-x[0], x[1]))
        scored_cats.append((cat_score, c_idx, cat["category"], [lbl for _, _, lbl in scored_items]))
    scored_cats.sort(key=lambda x: (-x[0], x[1]))
    tailored["technical_skills"] = [
        {"category": cat_name, "items": items}
        for _, _, cat_name, items in scored_cats
    ]

    # 6. Apply Live Prompt header/contact edits, text replacements, structural commands, and universal removals
    if lp["set_phone"]:
        tailored["phone"] = lp["set_phone"]
        changes_summary.append(f"Added phone number to CV header: {lp['set_phone']}.")
    if lp["remove_phone"]:
        tailored["phone"] = ""
        changes_summary.append("Removed phone number from CV header.")
    if lp["set_email"]:
        tailored["email"] = lp["set_email"]
        changes_summary.append(f"Updated email to: {lp['set_email']}.")
    if lp["set_location"]:
        tailored["location"] = lp["set_location"]
        changes_summary.append(f"Updated location to: {lp['set_location']}.")
    if lp["set_headline"]:
        tailored["headline"] = lp["set_headline"]
        changes_summary.append(f"Updated headline to: {lp['set_headline']}.")
    if lp["add_links"]:
        existing_urls = {l["url"].lower() for l in tailored["links"]}
        for lnk in lp["add_links"]:
            if lnk["url"].lower() not in existing_urls:
                tailored["links"].append(lnk)
                changes_summary.append(f"Added header link: {lnk['label']}.")

    if lp["new_sections"]:
        for sec in reversed(lp["new_sections"]):
            existing_idx = next(
                (i for i, e in enumerate(tailored["experience"]) if e["company"].lower() == sec["company"].lower()),
                -1,
            )
            new_entry = {
                "company": sec["company"],
                "role": sec["role"],
                "dates": sec["dates"],
                "bullets": list(sec["bullets"]),
            }
            if existing_idx >= 0:
                tailored["experience"][existing_idx] = new_entry
            else:
                insert_idx = 0
                if sec.get("above_company"):
                    above_low = sec["above_company"].lower()
                    for idx, exp in enumerate(tailored["experience"]):
                        if above_low in exp["company"].lower() or exp["company"].lower() in above_low:
                            insert_idx = idx
                            break
                tailored["experience"].insert(insert_idx, new_entry)
            changes_summary.append(f"Added new experience section: {sec['company']} – {sec['role']} ({sec['dates']}).")

    if lp["company_title_changes"]:
        for tc in lp["company_title_changes"]:
            co_idx, _ = _match_experience_company_index(tc["company"], tc["company"], tailored["experience"])
            if co_idx >= 0:
                tailored["experience"][co_idx]["role"] = tc["new_role"]
                changes_summary.append(
                    f"Updated role title for {tailored['experience'][co_idx]['company']} to: {tc['new_role']}."
                )

    if lp["company_bullets"]:
        for cb in lp["company_bullets"]:
            co_idx, _ = _match_experience_company_index(cb["company"], cb["company"], tailored["experience"])
            target_idx = co_idx if co_idx >= 0 else 0
            target_co = tailored["experience"][target_idx]["company"]
            bullet_txt = _format_experience_bullet(cb["bullet"])
            if not any(bullet_txt.lower() in b.lower() for b in tailored["experience"][target_idx]["bullets"]):
                tailored["experience"][target_idx]["bullets"].insert(0, bullet_txt)
            changes_summary.append(f"Added requested bullet under {target_co}.")

    if lp["add_education"]:
        tailored["education"].extend(lp["add_education"])
        changes_summary.append(
            f"Added {len(lp['add_education'])} item(s) to Education: {', '.join(e['institution'] for e in lp['add_education'][:4])}."
        )

    if lp["add_certifications"]:
        tailored["certifications"].extend(lp["add_certifications"])
        changes_summary.append(f"Added {len(lp['add_certifications'])} item(s) to Certifications.")

    if lp["add_languages"]:
        for lang in lp["add_languages"]:
            if lang not in tailored["languages"]:
                tailored["languages"].append(lang)
        changes_summary.append(f"Added to Languages: {', '.join(lp['add_languages'])}.")

    if lp["add_projects"]:
        for proj in reversed(lp["add_projects"]):
            tailored["projects"].insert(0, proj)
        changes_summary.append(f"Added {len(lp['add_projects'])} item(s) to Projects & Impact.")

    if lp["add_summary_notes"]:
        tailored["summary_text"] = f"{tailored['summary_text']} {' '.join(lp['add_summary_notes'])}"
        changes_summary.append("Added requested note to Professional Summary.")

    if lp["add_tech_skills"]:
        # Fix: exact/word-boundary duplicate check so short skills like "R" never block "Databricks", "Spark", "Airflow", etc.
        existing_tech_low = {
            itm.lower().strip() for cat in tailored["technical_skills"] for itm in cat["items"]
        }

        def _is_duplicate_tech(sk_low: str) -> bool:
            sk_compact = re.sub(r"[\s\-]+", "", sk_low)
            if sk_low in existing_tech_low:
                return True
            for ex in existing_tech_low:
                ex_compact = re.sub(r"[\s\-]+", "", ex)
                if sk_compact and len(sk_compact) >= 4 and (sk_compact in ex_compact or (len(ex_compact) >= 4 and ex_compact in sk_compact)):
                    return True
                if re.search(rf"(?<![a-z0-9]){re.escape(sk_low)}(?![a-z0-9])", ex):
                    return True
                if len(ex) >= 3 and re.search(rf"(?<![a-z0-9]){re.escape(ex)}(?![a-z0-9])", sk_low):
                    return True
            return False

        def _route_tech_category(sk: str) -> str:
            low = sk.lower()
            compact = re.sub(r"[\s\-]+", "", low)
            if any(k in low or k in compact for k in (
                "snowflake", "databricks", "bigquery", "redshift", "spark", "pyspark", "airflow", "dbt",
                "kafka", "hadoop", "azure", "aws", "gcp", "postgres", "mysql", "mongodb", "oracle",
                "teradata", "docker", "kubernetes", "git", "github", "gitlab", "fabric", "synapse",
                "clickhouse", "duckdb", "etl", "elt", "fivetran", "airbyte", "mlflow", "deltalake",
            )):
                return "Data & Cloud Platforms"
            if any(k in low or k in compact for k in (
                "python", "sql", "scala", "java", "javascript", "typescript", "bash", "vba", "matlab",
                "sas", "stata", "julia", "pandas", "numpy", "scikit", "pytorch", "tensorflow", "langchain",
            )):
                return "Programming"
            if any(k in low or k in compact for k in (
                "power bi", "powerbi", "tableau", "looker", "qlik", "superset", "metabase", "excel", "dax",
                "power query", "powerquery", "grafana", "matplotlib", "seaborn", "plotly", "ga4", "googleanalytics",
                "datastudio", "powerpoint",
            )):
                return "BI & Visualization"
            if any(k in low or k in compact for k in (
                "gohighlevel", "ghl", "hubspot", "salesforce", "pipedrive", "zoho", "bullhorn",
                "greenhouse", "lever", "workday", "recruiter", "apollo", "outreach", "salesloft",
                "zendesk", "jira", "asana", "trello", "notion", "monday", "crm", "ats",
            )):
                return "CRM & Recruiting Tools"
            if any(k in low for k in (
                "testing", "regression", "forecast", "cluster", "nlp", "llm", "machine learning",
                "deep learning", "statistic", "model", "segment", "churn", "pricing", "scraping",
                "prompt", "rag", "fine-tuning", "eda", "kpi", "governance",
            )):
                return "Techniques"
            return "Data & Cloud Platforms"

        added_skills: List[str] = []
        for sk in lp["add_tech_skills"]:
            sk_clean = sk.strip()
            if not sk_clean or _is_duplicate_tech(sk_clean.lower()):
                continue
            target_cat_name = _route_tech_category(sk_clean)
            cat_obj = next(
                (c for c in tailored["technical_skills"] if c["category"].lower() == target_cat_name.lower()),
                None,
            )
            if cat_obj is None:
                # Try partial category match for existing CV templates (e.g. "Databases & Tools")
                if target_cat_name == "Data & Cloud Platforms":
                    cat_obj = next(
                        (c for c in tailored["technical_skills"] if any(w in c["category"].lower() for w in ("database", "cloud", "platform", "warehouse", "data"))),
                        None,
                    )
                elif target_cat_name == "CRM & Recruiting Tools":
                    cat_obj = next(
                        (c for c in tailored["technical_skills"] if "crm" in c["category"].lower() or "recruit" in c["category"].lower()),
                        None,
                    )
            if cat_obj is not None:
                cat_obj["items"].append(sk_clean)
            else:
                # Insert new Data & Cloud Platforms right after BI & Visualization (index 2) when present
                insert_idx = min(2, len(tailored["technical_skills"])) if target_cat_name == "Data & Cloud Platforms" else len(tailored["technical_skills"])
                tailored["technical_skills"].insert(insert_idx, {"category": target_cat_name, "items": [sk_clean]})
            existing_tech_low.add(sk_clean.lower())
            added_skills.append(sk_clean)
        if added_skills:
            changes_summary.append(f"Added to Technical Skills: {', '.join(added_skills)}.")

    if lp["add_core_skills"]:
        for sk in reversed(lp["add_core_skills"]):
            tailored["core_skills"].insert(0, f"**{sk}**" if "**" not in sk else sk)
        changes_summary.append(f"Added to Core Skills: {', '.join(lp['add_core_skills'])}.")

    if boost_terms:
        changes_summary.append(f"Applied Live Prompt emphasis on: {', '.join(boost_terms[:6])}.")

    if exclude_terms:
        # Filter excluded terms from Core Skills (keep at least 4) and Projects (keep at least 3)
        filtered_skills = [
            s for s in tailored["core_skills"]
            if not any(ex in s.lower() for ex in exclude_terms)
        ]
        if len(filtered_skills) >= 4:
            tailored["core_skills"] = filtered_skills

        filtered_projects = [
            p for p in tailored["projects"]
            if not any(ex in f"{p['client']} {p['text']}".lower() for ex in exclude_terms)
        ]
        if len(filtered_projects) >= 3:
            tailored["projects"] = filtered_projects

        # De-prioritize excluded terms inside experience bullets (move to bottom or drop if specific project excluded)
        for exp in tailored["experience"]:
            kept = [b for b in exp["bullets"] if not any(ex in b.lower() for ex in exclude_terms)]
            if len(kept) >= 2:
                exp["bullets"] = kept

        changes_summary.append(f"Applied Live Prompt exclusions/de-emphasis for: {', '.join(exclude_terms[:6])}.")

    # Universal remove_targets across ALL CV sections (Header, Links, Summary, Core Skills, Experience companies & bullets, Projects, Education, Certifications, Technical Skills, Languages)
    if lp["remove_targets"]:
        def _norm_rm(s: str) -> str:
            txt = _strip_bold(s or "")
            txt = re.sub(r"[\|\–\—\-]+", " ", txt)
            return re.sub(r"\s+", " ", txt).strip(" .,:;").lower()

        def _matches_rm(t_norm: str, candidate: str) -> bool:
            c_norm = _norm_rm(candidate)
            if not t_norm or not c_norm:
                return False
            if t_norm in c_norm:
                return True
            t_no_dates = re.sub(r"\b(?:19|20)\d{2}\s+(?:(?:19|20)\d{2}|present)\b", "", t_norm).strip()
            if len(t_no_dates) >= 4 and t_no_dates in c_norm:
                return True
            return False

        rm_applied: List[str] = []
        for target in lp["remove_targets"]:
            t_norm = _norm_rm(target)
            if not t_norm:
                continue
            if t_norm in {"phone", "phone number", "mobile", "telephone"} or (
                tailored.get("phone") and _norm_rm(tailored["phone"]) in t_norm
            ):
                tailored["phone"] = ""
                rm_applied.append("phone")
            if t_norm == "location":
                tailored["location"] = ""
                rm_applied.append("location")
                continue
            before_lnk = len(tailored["links"])
            tailored["links"] = [l for l in tailored["links"] if t_norm not in l["label"].lower() and t_norm not in l["url"].lower()]
            if len(tailored["links"]) < before_lnk:
                rm_applied.append(target)
            # Strip matching text/sentence from Professional Summary
            if t_norm in _norm_rm(tailored["summary_text"]):
                tailored["summary_text"] = re.sub(re.escape(target) + r"\.?", "", tailored["summary_text"], flags=re.I)
                tailored["summary_text"] = re.sub(r"\s+", " ", tailored["summary_text"]).strip()
                rm_applied.append(target)
            # Remove matching Core Skills items
            before_cs = len(tailored["core_skills"])
            tailored["core_skills"] = [s for s in tailored["core_skills"] if t_norm not in _norm_rm(s)]
            if len(tailored["core_skills"]) < before_cs:
                rm_applied.append(target)
            # Remove matching Experience company/role (keep at least 1 role) OR matching individual bullets inside every role
            if len(tailored["experience"]) > 1:
                kept_exp = [
                    e for e in tailored["experience"]
                    if not _matches_rm(t_norm, f"{e['company']} {e['role']} {e.get('dates', '')}")
                ]
                if 1 <= len(kept_exp) < len(tailored["experience"]):
                    tailored["experience"] = kept_exp
                    rm_applied.append(target)
            for exp in tailored["experience"]:
                before_b = len(exp["bullets"])
                exp["bullets"] = [b for b in exp["bullets"] if not _matches_rm(t_norm, b)]
                if len(exp["bullets"]) < before_b:
                    rm_applied.append(target)
            # Remove matching Projects items
            before_pr = len(tailored["projects"])
            tailored["projects"] = [
                p for p in tailored["projects"]
                if not _matches_rm(t_norm, f"{p['client']} {p['text']}")
            ]
            if len(tailored["projects"]) < before_pr:
                rm_applied.append(target)
            before_edu = len(tailored["education"])
            tailored["education"] = [
                ed for ed in tailored["education"]
                if not _matches_rm(t_norm, f"{ed['institution']} {ed.get('degree', '')} {ed.get('dates', '')} {ed.get('detail_text', '')}")
            ]
            if len(tailored["education"]) < before_edu:
                rm_applied.append(target)
            before_cert = len(tailored["certifications"])
            tailored["certifications"] = [
                c for c in tailored["certifications"] if t_norm not in _norm_rm(c["title"])
            ]
            if len(tailored["certifications"]) < before_cert:
                rm_applied.append(target)
            before_lang = len(tailored["languages"])
            tailored["languages"] = [lg for lg in tailored["languages"] if t_norm not in _norm_rm(lg)]
            if len(tailored["languages"]) < before_lang:
                rm_applied.append(target)
            new_tech = []
            for cat in tailored["technical_skills"]:
                kept_items = [it for it in cat["items"] if t_norm not in _norm_rm(it)]
                if len(kept_items) < len(cat["items"]):
                    rm_applied.append(target)
                if kept_items:
                    new_tech.append({"category": cat["category"], "items": kept_items})
            tailored["technical_skills"] = new_tech
        if rm_applied:
            dedup_rm = list(dict.fromkeys(rm_applied))
            changes_summary.append(f"Removed requested item(s) from CV: {', '.join(dedup_rm[:6])}.")

    # Universal text_replacements across all CV text fields
    if lp["text_replacements"]:
        def _apply_repls(s: str) -> str:
            for r in lp["text_replacements"]:
                s = re.sub(re.escape(r["old"]), r["new"], s, flags=re.I)
            return s

        tailored["headline"] = _apply_repls(tailored["headline"])
        tailored["location"] = _apply_repls(tailored["location"])
        tailored["summary_text"] = _apply_repls(tailored["summary_text"])
        tailored["core_skills"] = [_apply_repls(x) for x in tailored["core_skills"]]
        for exp in tailored["experience"]:
            exp["company"] = _apply_repls(exp["company"])
            exp["role"] = _apply_repls(exp["role"])
            exp["dates"] = _apply_repls(exp["dates"])
            if exp.get("subtitle"):
                exp["subtitle"] = _apply_repls(exp["subtitle"])
            exp["bullets"] = [_apply_repls(b) for b in exp["bullets"]]
        for proj in tailored["projects"]:
            proj["client"] = _apply_repls(proj["client"])
            proj["text"] = _apply_repls(proj["text"])
        for ed in tailored["education"]:
            ed["institution"] = _apply_repls(ed["institution"])
            ed["degree"] = _apply_repls(ed.get("degree", ""))
            ed["dates"] = _apply_repls(ed.get("dates", ""))
            ed["detail_text"] = _apply_repls(ed.get("detail_text", ""))
        for cert in tailored["certifications"]:
            cert["title"] = _apply_repls(cert["title"])
        for cat in tailored["technical_skills"]:
            cat["items"] = [_apply_repls(it) for it in cat["items"]]
        tailored["languages"] = [_apply_repls(lg) for lg in tailored["languages"]]
        changes_summary.append(
            f"Applied {len(lp['text_replacements'])} direct text replacement(s) across the CV."
        )

    if custom_items:
        placement = (custom_placement or "auto").strip().lower()
        if placement == "auto":
            # Feature: "Where applicable" auto-routes each item to the mentioned company, project, or latest role
            routed_targets: List[str] = []
            for item in reversed(custom_items):
                co_idx, alias = _match_experience_company_index(item, lp["raw"], tailored["experience"])
                if co_idx >= 0:
                    company_name = tailored["experience"][co_idx]["company"]
                    bullet = _format_experience_bullet(_clean_company_prefix(item, company_name, alias))
                    tailored["experience"][co_idx]["bullets"].insert(0, bullet)
                    routed_targets.append(company_name)
                elif re.search(r"\b(?:project|case\s+study|bambi|deutsche\s+telekom|emirates|vip|pivara)\b", item, flags=re.I):
                    if ":" in item:
                        head, rest = item.split(":", 1)
                        tailored["projects"].insert(0, {"client": head.strip(), "text": rest.strip()})
                    else:
                        tailored["projects"].insert(0, {"client": "Highlighted Project", "text": item})
                    routed_targets.append("Projects & Impact")
                else:
                    tailored["experience"][0]["bullets"].insert(0, _format_experience_bullet(item))
                    routed_targets.append(tailored["experience"][0]["company"])
            unique_targets = list(dict.fromkeys(reversed(routed_targets)))
            changes_summary.append(
                f"Auto-placed your Live Prompt details where applicable: {', '.join(unique_targets)}."
            )
        elif placement == "projects":
            for item in reversed(custom_items):
                if ":" in item:
                    head, rest = item.split(":", 1)
                    tailored["projects"].insert(0, {"client": head.strip(), "text": rest.strip()})
                else:
                    tailored["projects"].insert(0, {"client": "Highlighted Experience", "text": item})
            changes_summary.append("Included your requested experience/task at the top of Projects & Impact.")
        else:
            for item in reversed(custom_items):
                tailored["experience"][0]["bullets"].insert(0, _format_experience_bullet(item))
            if placement == "summary_and_role":
                joined_note = " ".join(i.rstrip(".") for i in custom_items)
                tailored["summary_text"] = (
                    f"{tailored['summary_text']} Highlighted experience: **{joined_note}**."
                )
                changes_summary.append("Included your requested experience/task in Professional Summary and Latest Role.")
            else:
                changes_summary.append("Included your requested experience/task at the top of Latest Role (June 2026 – Present).")

    # Optional LLM polish (auto-runs if an API key is supplied or present in server env and Live Prompt is provided)
    effective_key = api_key.strip() or (
        os.environ.get("ANTHROPIC_API_KEY", "") if provider == "anthropic" else os.environ.get("OPENAI_API_KEY", "")
    )
    llm_status = "Rule-based tailoring + Live Prompt interpreter"
    if (use_llm or bool(lp["raw"])) and effective_key:
        tailored, llm_status = _llm_polish_cv(
            tailored, job_text, effective_key, provider, live_prompt=lp["raw"]
        )
        changes_summary.append(llm_status)

    return {
        "cv": tailored,
        "analysis": {
            "detected_title": profile["detected_title"],
            "role_track": role_track,
            "match_score": profile["match_score"],
            "matched_keywords": profile["matched_keywords"],
            "missing_keywords": profile["missing_keywords"],
            "focus_areas": profile["focus_areas"],
            "changes_summary": changes_summary,
            "mode": llm_status,
        },
    }


def load_base_cv(path: str = None) -> Dict[str, Any]:
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cv_data.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def detect_company_name(job_text: str) -> str:
    """Best-effort extraction of company name from a pasted job description."""
    patterns = [
        r"(?:company|organization|employer)\s*[:\-–]\s*([A-Z][A-Za-z0-9&.,'\-\s]{1,45}?)(?:\n|\.|,|$)",
        r"(?:about|join)\s+([A-Z][A-Za-z0-9&'\-]{2,30}(?:\s+[A-Z][A-Za-z0-9&'\-]{1,20})?)\b",
    ]
    stopwords = {"our", "the", "a", "an", "this", "us", "we", "role", "position", "team", "data", "senior", "remote"}
    for pat in patterns:
        m = re.search(pat, job_text)
        if m:
            candidate = m.group(1).strip(" -–:|•.,")
            words = candidate.split()
            if words and words[0].lower() not in stopwords and len(candidate) <= 45:
                return candidate
    return ""


def _llm_polish_letter(
    letter_text: str,
    job_text: str,
    role_title: str,
    api_key: str,
    provider: str = "openai",
    live_prompt: str = "",
) -> str:
    """Optionally polish the motivation letter with OpenAI or Anthropic, following Live Prompt as official instructions."""
    lp_block = (
        f"OFFICIAL USER LIVE PROMPT INSTRUCTIONS (HIGHEST PRIORITY — FOLLOW CAREFULLY):\n{live_prompt[:2000]}\n\n"
        if live_prompt and live_prompt.strip()
        else ""
    )
    prompt = (
        "Polish the following motivation letter so it reads naturally and persuasively for the target job description "
        "and follows the user's Live Prompt instructions.\n"
        "STRICT RULES:\n"
        "1. NEVER fabricate skills, tools, companies, metrics, or degrees not present in the draft or explicitly supplied in the Live Prompt.\n"
        "2. Keep it concise (3–4 short paragraphs, under 320 words) so it fits cleanly on 1 page.\n"
        "3. Return ONLY the plain-text motivation letter (greeting through sign-off), no commentary.\n\n"
        f"{lp_block}"
        f"TARGET ROLE: {role_title}\n"
        f"JOB DESCRIPTION:\n{job_text[:3500]}\n\n"
        f"DRAFT LETTER:\n{letter_text}"
    )
    try:
        if provider == "anthropic":
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=json.dumps({
                    "model": "claude-3-5-sonnet-latest",
                    "max_tokens": 900,
                    "messages": [{"role": "user", "content": prompt}],
                }).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["content"][0]["text"].strip()
        else:
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps({
                    "model": "gpt-4o-mini",
                    "temperature": 0.3,
                    "messages": [
                        {"role": "system", "content": "You polish motivation letters concisely and never invent facts."},
                        {"role": "user", "content": prompt},
                    ],
                }).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return letter_text


def generate_motivation_letter(
    base_cv: Dict[str, Any],
    tailored_cv: Dict[str, Any],
    analysis: Dict[str, Any],
    job_text: str,
    company_name: str = "",
    use_llm: bool = False,
    api_key: str = "",
    provider: str = "openai",
    custom_prompt: str = "",
) -> Dict[str, Any]:
    """Generate a personalized, fact-preserving motivation letter adapted to the target role track."""
    role_title = analysis.get("detected_title") or "Data Analyst"
    role_track = analysis.get("role_track") or "data_analytics"
    company = company_name.strip() or detect_company_name(job_text)
    matched = analysis.get("matched_keywords") or []
    focus_areas = analysis.get("focus_areas") or []
    lp = parse_live_prompt(custom_prompt)
    custom_items = list(lp["add_items"]) + [cb["bullet"] for cb in lp["company_bullets"]]

    greeting = f"Dear {company} Hiring Team," if company else "Dear Hiring Manager,"
    org_ref = company if company else "your organization"

    custom_letter_clause = ""
    if custom_items:
        joined_custom = "; ".join(i.rstrip(".") for i in custom_items)
        custom_letter_clause = (
            f" Specifically relevant to this role, I bring hands-on experience in: {joined_custom}."
        )

    # Fix: generate a people/communication/psychology/B2B-focused letter for Recruiting & BDR/Sales roles
    if role_track in ("recruiting", "sales_bdr"):
        p1 = (
            f"I am writing to express my strong interest in the {role_title} position at {org_ref}. "
            f"With 6+ years of international experience in B2B client relations, stakeholder communication, "
            f"and relationship-driven problem solving — combined with an M.Sc. in Social Psychology, an M.Sc. in "
            f"International Business & Management, and a B.B.A. earned in California, USA — I bring the communication "
            f"skills, cultural fluency (C1 English), and persistence needed to connect with people and deliver consistent results."
        )
        p2 = (
            f"Currently working as a Truck Driver Recruiter for the USA market at Milepost Recruiting, I source and "
            f"qualify CDL drivers via outbound calling, match them to partner carriers across OTR/regional/local routes, "
            f"handle objections, and manage full candidate pipelines in GoHighLevel (GHL). Previously at US-based "
            f"Brainwave Science, Inc., I spent 2 years in BDR & client management — guiding customers from cold calls "
            f"through warm leads to repeated/permanent clients.{custom_letter_clause} "
            f"My M.Sc. in Social Psychology gives me a strong edge in reading human motivation, building trust quickly "
            f"over calls, and converting prospects smoothly through hiring and onboarding."
        )
        p3 = (
            f"I am also highly organized in managing full-lifecycle pipelines — from initial outreach and qualification "
            f"to structured follow-ups, KPI tracking, and reporting (using Asana/Jira and Excel). Previously, I oversaw "
            f"end-to-end client projects from initial briefs through executive presentations and follow-ups, and designed "
            f"company-wide business conduct training adopted across VIP (A1), demonstrating my ability to communicate clearly "
            f"and drive adoption at scale."
        )
        p4 = (
            f"I thrive in fast-paced, target-driven remote environments and would welcome the chance to bring my "
            f"communication strengths, US market familiarity, and people-first mindset to the {role_title} role. "
            f"Thank you for your time and consideration — I look forward to speaking with you about how I can contribute to {org_ref}."
        )
    else:
        top_skills = matched[:5] if matched else ["SQL", "Python", "Power BI", "Tableau", "AI"]
        skills_phrase = (
            ", ".join(top_skills[:-1]) + f", and {top_skills[-1]}"
            if len(top_skills) > 1
            else top_skills[0]
        )
        p1 = (
            f"I am writing to express my strong interest in the {role_title} position at {org_ref}. "
            f"With 6 years of experience turning complex datasets into actionable business decisions across "
            f"FMCG, telecommunications, banking, and hospitality, I bring hands-on expertise in {skills_phrase} "
            f"and a track record of translating analytical findings into clear recommendations for non-technical stakeholders."
        )
        latest_exp = tailored_cv["experience"][0]
        vox_exp = tailored_cv["experience"][1] if len(tailored_cv["experience"]) > 1 else latest_exp
        top_vox = _strip_bold(vox_exp["bullets"][0]).rstrip(".")
        top_latest = _strip_bold(latest_exp["bullets"][0]).rstrip(".")
        focus_clause = ""
        if focus_areas:
            focus_clause = f" In particular, your focus on {' and '.join(focus_areas[:2]).lower()} aligns directly with my recent work."
        p2 = (
            f"Most recently as a {latest_exp['role']}, I have built end-to-end analytics solutions — including "
            f"{top_latest} — and previously on the BI team at Vox Code I {top_vox[0].lower() + top_vox[1:]}.{focus_clause} "
            f"Earlier at Brainwave Science, Inc. and Trizma Neuro, I standardized data inputs and reporting frameworks, "
            f"maintained B2B dashboards, and delivered ad-hoc commercial analyses that strengthened client engagement and retention."
        )
        proj_1 = tailored_cv["projects"][0]
        proj_2 = tailored_cv["projects"][1]
        proj_1_txt = _strip_bold(proj_1["text"]).rstrip(".")
        proj_2_txt = _strip_bold(proj_2["text"]).rstrip(".")
        p3 = (
            f"My work is focused on measurable business impact. Highlights include partnering with {proj_1['client']} "
            f"where I {proj_1_txt[0].lower() + proj_1_txt[1:]}, and with {proj_2['client']} where I "
            f"{proj_2_txt[0].lower() + proj_2_txt[1:]}.{custom_letter_clause} "
            f"This practical experience is backed by dual Master's degrees — an M.Sc. in Social Psychology from "
            f"Tilburg University (Statistical Modeling, Hypothesis & A/B Testing) and an M.Sc. in International Business "
            f"& Management from Middlesex University — as well as fluency in English, Serbian, and Russian (C1) and "
            f"working proficiency in Dutch and German (B2)."
        )
        p4 = (
            f"I thrive in Agile, cross-functional, and remote/on-site environments (experienced with Asana/Jira) "
            f"and would welcome the opportunity to bring this blend of analytical rigor, business context, and clear "
            f"stakeholder communication to the {role_title} role. Thank you for your time and consideration — "
            f"I look forward to discussing how I can contribute to {org_ref}."
        )

    # Respect Live Prompt tone/length requests (concise / warmer / formal)
    paragraphs = [p1, p2, p3, p4]
    if lp["concise"]:
        paragraphs = [p1, p2, p4]
    if lp["warm"]:
        paragraphs[0] = paragraphs[0].replace(
            "I am writing to express my strong interest in",
            "I am excited to apply for",
        )
        signoff = f"Warm regards,\n{base_cv['name']}"
    elif lp["formal"]:
        signoff = f"Sincerely,\n{base_cv['name']}"
    else:
        signoff = f"Best regards,\n{base_cv['name']}"

    body_text = f"{greeting}\n\n" + "\n\n".join(paragraphs) + f"\n\n{signoff}"

    effective_key = api_key.strip() or (
        os.environ.get("ANTHROPIC_API_KEY", "") if provider == "anthropic" else os.environ.get("OPENAI_API_KEY", "")
    )
    if (use_llm or bool(lp["raw"])) and effective_key:
        body_text = _llm_polish_letter(
            body_text, job_text, role_title, effective_key, provider, live_prompt=lp["raw"]
        )

    return {
        "name": base_cv["name"],
        "headline": tailored_cv["headline"],
        "email": base_cv["email"],
        "location": base_cv["location"],
        "links": copy.deepcopy(base_cv["links"]),
        "role_title": role_title,
        "company": company,
        "body_text": body_text,
    }
