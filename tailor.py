import copy
import json
import os
import re
import urllib.request
from typing import Any, Dict, List, Tuple


# Canonical skills/concepts present in Vasilija's real background -> regex aliases
CV_SKILL_ALIASES: Dict[str, List[str]] = {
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
    "Data Governance": [r"\bdata\s+governance\b", r"\bgovernance\b", r"\bstandardization\b", r"\bdata\s+definitions?\b", r"\bcompliance\b"],
    "Data Privacy & Ethical AI": [r"\bdata\s+privacy\b", r"\bprivacy\b", r"\bgdpr\b", r"\bethical\s+ai\b", r"\bresponsible\s+ai\b", r"\bai\s+safety\b"],
    "EDA": [r"\beda\b", r"\bexploratory\s+data\s+analysis\b", r"\banomal(?:y|ies)\b", r"\binconsistenc(?:y|ies)\b"],
    "Data Cleaning & Wrangling": [r"\bdata\s+cleaning\b", r"\bdata\s+wrangling\b", r"\bdata\s+transformation\b", r"\bdata\s+validation\b", r"\bdata\s+quality\b", r"\bdata\s+preparation\b", r"\betl\b"],
    "KPI Dashboards & Reporting": [r"\bkpis?\b", r"\bdashboards?\b", r"\breporting\b", r"\bvisuali[sz]ation\b", r"\bbusiness\s+intelligence\b", r"\bbi\b", r"\bmetrics?\b"],
    "Statistical Analysis": [r"\bstatistical\b", r"\bstatistics\b", r"\bhypothesis\b", r"\ba/b\s*test(?:ing)?\b", r"\bexperimentation\b", r"\bresearch\s+methods?\b"],
    "Marketing & Finance Analytics": [r"\bmarketing\b", r"\bfinance\b", r"\bfinancial\b", r"\bpromotions?\b", r"\bcampaigns?\b", r"\bsales\b", r"\bcommercial\b", r"\brevenue\b"],
    "Customer Retention & CX": [r"\bretention\b", r"\bchurn\b", r"\bengagement\b", r"\bcustomer\s+journey\b", r"\bcustomer\s+satisfaction\b", r"\bcustomer\s+experience\b", r"\bb2b\b"],
    "Stakeholder Communication": [r"\bstakeholders?\b", r"\bc-suite\b", r"\bexecutive\b", r"\bnon-technical\b", r"\bpresentations?\b", r"\bstorytelling\b", r"\bcommunication\b"],
    "Agile & Cross-functional": [r"\bagile\b", r"\bscrum\b", r"\bjira\b", r"\basana\b", r"\bcross-functional\b", r"\bcross-team\b", r"\bremote\b"],
    "Banking / Finance": [r"\bbanking\b", r"\bbank\b", r"\bfintech\b", r"\bfinance\b", r"\bfinancial\b"],
    "Telecommunications": [r"\btelecom(?:munications?)?\b"],
    "FMCG / Retail": [r"\bfmcg\b", r"\bcpg\b", r"\bretail\b", r"\bconsumer\b", r"\bhospitality\b"],
}

# Common JD skills NOT in her base CV -> surfaced honestly in Gap Analysis only (never fabricated)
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
}

FOCUS_AREA_RULES: Dict[str, List[str]] = {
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
    r"(?:hiring|looking\s+for|seeking)\s+(?:a|an)\s+([A-Z][A-Za-z0-9/&,\-\s]{3,55}?)(?:\s+to\b|\s+who\b|\s+with\b|\.|,|\n|$)",
]

KNOWN_ROLE_TITLES = [
    "Senior AI Data Analyst",
    "AI Data Analyst",
    "AI Analyst",
    "AI Evaluation Analyst",
    "Senior BI Analyst",
    "Business Intelligence Analyst",
    "BI Analyst",
    "Senior Data Analyst",
    "Lead Data Analyst",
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
            if 3 <= len(candidate) <= 70:
                return candidate

    # Check if the first line looks like a standalone title (max 5 words)
    if lines and len(lines[0]) <= 55 and len(lines[0].split()) <= 5 and not lines[0].endswith("."):
        first = lines[0].strip(" -–:|•#")
        if any(w in first.lower() for w in ["analyst", "scientist", "intelligence", "analytics", "data", "ai", "bi", "consultant", "specialist", "manager", "lead"]):
            return first

    # Fallback: look for known role titles in text
    for role in KNOWN_ROLE_TITLES:
        if re.search(rf"\b{re.escape(role)}\b", job_text, flags=re.IGNORECASE):
            return role

    return "Data Analyst"


def extract_job_profile(job_text: str, job_title_override: str = "") -> Dict[str, Any]:
    detected_title = detect_job_title(job_text, job_title_override)
    combined = f"{detected_title}\n{job_text}"
    lower = combined.lower()

    matched_skills: List[str] = []
    for canonical, patterns in CV_SKILL_ALIASES.items():
        if _matches_any(combined, patterns):
            matched_skills.append(canonical)

    missing_skills: List[str] = []
    for canonical, patterns in EXTERNAL_GAP_KEYWORDS.items():
        if _matches_any(combined, patterns):
            missing_skills.append(canonical)

    # Extract raw tokens for fine-grained keyword scoring
    tokens = set(re.findall(r"[a-z0-9][a-z0-9\+\#/\-]{1,}", lower))

    focus_scores: List[Tuple[str, int]] = []
    for area, members in FOCUS_AREA_RULES.items():
        score = sum(1 for m in members if m in matched_skills)
        if score > 0:
            focus_scores.append((area, score))
    focus_scores.sort(key=lambda x: -x[1])
    focus_areas = [a for a, _ in focus_scores[:3]]

    total_detected = len(matched_skills) + len(missing_skills)
    if total_detected == 0:
        match_score = 75
    else:
        match_score = min(98, max(35, round((len(matched_skills) / total_detected) * 100)))

    return {
        "detected_title": detected_title,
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


def _build_tailored_headline(detected_title: str, focus_areas: List[str]) -> str:
    clean_title = re.sub(r"\s*\([^)]*\)", "", detected_title).strip()
    # Keep headline grounded and concise
    if clean_title and len(clean_title) <= 45 and any(
        w in clean_title.lower()
        for w in ["analyst", "analytics", "bi", "intelligence", "ai", "data", "insights", "research", "governance"]
    ):
        role_label = clean_title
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


def _build_tailored_summary(base_cv: Dict[str, Any], profile: Dict[str, Any]) -> str:
    summary_cfg = base_cv["summary"]
    job_lower = profile["lower_text"]
    matched = set(profile["matched_keywords"])
    detected_title = profile["detected_title"]

    # Role opener grounded in her real 6 years of experience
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

    # Prioritize matched tools first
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

    # Prioritize matched competencies first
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

    # Add truthful focus clause when strongly relevant
    extra_focus = ""
    if "Generative AI / LLMs" in matched or "AI" in matched:
        extra_focus = " Experienced in **AI output evaluation, generative AI workflows, and ethical AI / data governance**, alongside "
    elif "Data Governance" in matched or "Data Privacy & Ethical AI" in matched:
        extra_focus = " Experienced in **data governance enablement, data standardization, and data privacy**, alongside "
    elif "Statistical Analysis" in matched:
        extra_focus = " Experienced in **statistical modeling, hypothesis & A/B testing**, alongside "
    else:
        extra_focus = " Experienced in "

    jira_or_asana = "**Asana (similar to Jira)**"
    return (
        f"{role_prefix} with {summary_cfg['years']} years of experience transforming complex datasets into "
        f"actionable business insights using **{tools_str}**. "
        f"Skilled in **{comps_str}**, with a proven ability to communicate findings to non-technical stakeholders."
        f"{extra_focus}{jira_or_asana}, Agile environments, cross-functional collaboration, and delivering "
        f"**data-driven recommendations that optimize business decisions**."
    )


def _strip_bold(text: str) -> str:
    return text.replace("**", "")


def _llm_polish_cv(
    tailored: Dict[str, Any],
    job_text: str,
    api_key: str,
    provider: str = "openai",
) -> Tuple[Dict[str, Any], str]:
    """Optionally polish summary and experience bullets with OpenAI or Anthropic without inventing facts."""
    prompt = (
        "You are an expert CV editor. Tailor the candidate's Professional Summary and Experience bullet wording "
        "to align naturally with the target job description.\n"
        "STRICT RULES:\n"
        "1. NEVER fabricate skills, tools, companies, dates, metrics, or degrees not present in the input JSON.\n"
        "2. Keep the exact same JSON structure (keys: headline, summary_text, experience_bullets).\n"
        "3. Use **bold** sparingly for high-impact terms matching the job description.\n"
        "4. Keep the tone concise and ATS-friendly so the CV stays cleanly within 2 pages.\n"
        "5. Return ONLY valid JSON with keys: headline (string), summary_text (string), "
        "experience_bullets (list of lists of strings matching the exact count per role).\n\n"
        f"TARGET JOB DESCRIPTION:\n{job_text[:4000]}\n\n"
        f"CURRENT TAILORED SECTIONS:\n{json.dumps({'headline': tailored['headline'], 'summary_text': tailored['summary_text'], 'experience_bullets': [[b for b in exp['bullets']] for exp in tailored['experience']]}, ensure_ascii=False)}"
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

        # Extract JSON block if wrapped in markdown fences
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        parsed = json.loads(m.group(0) if m else raw)

        if isinstance(parsed.get("headline"), str) and parsed["headline"].strip():
            tailored["headline"] = parsed["headline"].strip()
        if isinstance(parsed.get("summary_text"), str) and parsed["summary_text"].strip():
            tailored["summary_text"] = parsed["summary_text"].strip()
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
) -> Dict[str, Any]:
    """Tailor the base CV to a target job description without fabricating facts."""
    profile = extract_job_profile(job_text, job_title)
    job_lower = profile["lower_text"]
    job_tokens = profile["tokens"]

    tailored: Dict[str, Any] = {
        "name": base_cv["name"],
        "headline": _build_tailored_headline(profile["detected_title"], profile["focus_areas"]),
        "email": base_cv["email"],
        "location": base_cv["location"],
        "links": copy.deepcopy(base_cv["links"]),
        "summary_text": _build_tailored_summary(base_cv, profile),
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
        f"Adapted headline and summary for target role: {profile['detected_title']}.",
    ]

    # 1. Reorder Core Skills by JD relevance (keep Industries at bottom for clean reading)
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
            # Bold the leading label before ':' or '|' if high match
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
    for exp in base_cv["experience"]:
        scored_bullets = []
        core_tools_bullet = None
        for idx, b in enumerate(exp["bullets"]):
            if b["text"].startswith("**Core tools:**"):
                core_tools_bullet = b["text"]
                continue
            score = _score_keywords(b["keywords"], job_lower, job_tokens)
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
    scored_projects = []
    lifecycle_item = None
    for idx, proj in enumerate(base_cv["projects"]):
        if proj["client"].startswith("Managed multiple"):
            lifecycle_item = proj
            continue
        score = _score_keywords(proj["keywords"], job_lower, job_tokens)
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

    # Optional LLM polish
    effective_key = api_key.strip() or (
        os.environ.get("ANTHROPIC_API_KEY", "") if provider == "anthropic" else os.environ.get("OPENAI_API_KEY", "")
    )
    llm_status = "Rule-based tailoring (no API key required)"
    if use_llm and effective_key:
        tailored, llm_status = _llm_polish_cv(tailored, job_text, effective_key, provider)
        changes_summary.append(llm_status)

    return {
        "cv": tailored,
        "analysis": {
            "detected_title": profile["detected_title"],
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
    # Feature: extract company name for personalized motivation letter greeting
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
) -> str:
    """Optionally polish the motivation letter with OpenAI or Anthropic without inventing facts."""
    prompt = (
        "Polish the following motivation letter so it reads naturally and persuasively for the target job description.\n"
        "STRICT RULES:\n"
        "1. NEVER fabricate skills, tools, companies, metrics, or degrees not present in the draft.\n"
        "2. Keep it concise (3–4 short paragraphs, under 320 words) so it fits cleanly on 1 page.\n"
        "3. Return ONLY the plain-text motivation letter (greeting through sign-off), no commentary.\n\n"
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
) -> Dict[str, Any]:
    """Generate a personalized, fact-preserving motivation letter from the same job description."""
    # Feature: personalized motivation letter grounded in Vasilija's real CV & matched JD priorities
    role_title = analysis.get("detected_title") or "Data Analyst"
    company = company_name.strip() or detect_company_name(job_text)
    matched = analysis.get("matched_keywords") or []
    focus_areas = analysis.get("focus_areas") or []

    # Select top matched tools/skills for opening paragraph
    top_skills = matched[:5] if matched else ["SQL", "Python", "Power BI", "Tableau", "AI"]
    if len(top_skills) > 1:
        skills_phrase = ", ".join(top_skills[:-1]) + f", and {top_skills[-1]}"
    else:
        skills_phrase = top_skills[0]

    greeting = f"Dear {company} Hiring Team," if company else "Dear Hiring Manager,"
    org_ref = company if company else "your organization"

    # Paragraph 1: Role motivation & core value proposition
    p1 = (
        f"I am writing to express my strong interest in the {role_title} position at {org_ref}. "
        f"With 6 years of experience turning complex datasets into actionable business decisions across "
        f"FMCG, telecommunications, banking, and hospitality, I bring hands-on expertise in {skills_phrase} "
        f"and a track record of translating analytical findings into clear recommendations for non-technical stakeholders."
    )

    # Paragraph 2: Connect top-ranked real experience bullets to the JD's focus areas
    # Change: lead with latest Data Analyst / Analytics Engineer work plus Vox Code BI/AI background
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

    # Paragraph 3: Top 2 JD-matched client projects + academic/multilingual edge
    proj_1 = tailored_cv["projects"][0]
    proj_2 = tailored_cv["projects"][1]
    proj_1_txt = _strip_bold(proj_1["text"]).rstrip(".")
    proj_2_txt = _strip_bold(proj_2["text"]).rstrip(".")
    p3 = (
        f"My work is focused on measurable business impact. Highlights include partnering with {proj_1['client']} "
        f"where I {proj_1_txt[0].lower() + proj_1_txt[1:]}, and with {proj_2['client']} where I "
        f"{proj_2_txt[0].lower() + proj_2_txt[1:]}. "
        f"This practical experience is backed by dual Master's degrees — an M.Sc. in Social Psychology from "
        f"Tilburg University (Statistical Modeling, Hypothesis & A/B Testing) and an M.Sc. in International Business "
        f"& Management from Middlesex University — as well as fluency in English, Serbian, and Russian (C1) and "
        f"working proficiency in Dutch and German (B2)."
    )

    # Paragraph 4: Closing
    p4 = (
        f"I thrive in Agile, cross-functional, and remote/on-site environments (experienced with Asana/Jira) "
        f"and would welcome the opportunity to bring this blend of analytical rigor, business context, and clear "
        f"stakeholder communication to the {role_title} role. Thank you for your time and consideration — "
        f"I look forward to discussing how I can contribute to {org_ref}."
    )

    body_text = f"{greeting}\n\n{p1}\n\n{p2}\n\n{p3}\n\n{p4}\n\nBest regards,\n{base_cv['name']}"

    effective_key = api_key.strip() or (
        os.environ.get("ANTHROPIC_API_KEY", "") if provider == "anthropic" else os.environ.get("OPENAI_API_KEY", "")
    )
    if use_llm and effective_key:
        body_text = _llm_polish_letter(body_text, job_text, role_title, effective_key, provider)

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
