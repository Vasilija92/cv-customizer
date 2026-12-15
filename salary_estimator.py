"""Live web-researched Salary Estimator by job role, country, and company."""

import html
import re
import statistics
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from ddgs import DDGS

from tailor import detect_company_name, detect_job_title

# Country detection map: (canonical_country, currency_code, currency_symbol, talent_subdomain, aliases)
COUNTRY_CATALOG: List[Tuple[str, str, str, str, List[str]]] = [
    ("United States", "USD", "$", "www", [
        "united states", "usa market", "us market", "u.s.a", "u.s.", " usa", "usa ",
        "new york", "california", "texas", "chicago", "boston", "san francisco", "remote us",
    ]),
    ("Serbia", "EUR", "€", "", ["serbia", "belgrade", "beograd", "novi sad", "nis", "srbija"]),
    ("Germany", "EUR", "€", "de", ["germany", "deutschland", "berlin", "munich", "frankfurt", "hamburg"]),
    ("Netherlands", "EUR", "€", "nl", ["netherlands", "holland", "amsterdam", "rotterdam", "tilburg", "utrecht"]),
    ("United Kingdom", "GBP", "£", "uk", ["united kingdom", "uk market", " uk", "london", "manchester", "britain", "england"]),
    ("Austria", "EUR", "€", "at", ["austria", "vienna", "wien", "graz"]),
    ("Switzerland", "CHF", "CHF ", "ch", ["switzerland", "zurich", "geneva", "basel", "bern"]),
    ("France", "EUR", "€", "fr", ["france", "paris", "lyon"]),
    ("Spain", "EUR", "€", "es", ["spain", "madrid", "barcelona"]),
    ("Italy", "EUR", "€", "it", ["italy", "milan", "rome"]),
    ("Poland", "EUR", "€", "pl", ["poland", "warsaw", "krakow"]),
    ("Croatia", "EUR", "€", "", ["croatia", "zagreb"]),
    ("Ireland", "EUR", "€", "ie", ["ireland", "dublin"]),
    ("Belgium", "EUR", "€", "be", ["belgium", "brussels"]),
    ("Sweden", "EUR", "€", "se", ["sweden", "stockholm"]),
    ("Canada", "CAD", "CA$", "ca", ["canada", "toronto", "vancouver", "montreal"]),
    ("Australia", "AUD", "A$", "au", ["australia", "sydney", "melbourne"]),
    ("United Arab Emirates", "AED", "AED ", "ae", ["uae", "dubai", "abu dhabi", "united arab emirates"]),
    ("Europe", "EUR", "€", "", ["europe", "eu remote", "emea"]),
]

# Approximate FX rates to USD for apples-to-apples comparison across multi-currency search snippets
TO_USD = {
    "USD": 1.0,
    "EUR": 1.08,
    "GBP": 1.27,
    "CHF": 1.13,
    "CAD": 0.73,
    "AUD": 0.65,
    "AED": 0.272,
    "RSD": 0.0092,
    "PLN": 0.25,
}

CURRENCY_SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CHF": "CHF ",
    "CAD": "CA$",
    "AUD": "A$",
    "AED": "AED ",
    "RSD": "RSD ",
}

# Match currency amounts like $85,880, $95k, € 80 000, €51,875, RSD 104,143, 1,476,700 RSD, £45,000
AMOUNT_RE = re.compile(
    r"(?:(?P<pre_cur>US\$|CA\$|A\$|\$|€|£|USD|EUR|GBP|CHF|RSD|CAD|AUD|AED|PLN)\s*(?P<num1>\d[\d,\.\s]{0,11}\d(?:\s*[kK])?|\d+(?:\s*[kK])))"
    r"|(?:(?P<num2>\d[\d,\.\s]{0,11}\d(?:\s*[kK])?|\d+(?:\s*[kK]))\s*(?P<post_cur>USD|EUR|GBP|CHF|RSD|CAD|AUD|AED|PLN|€|\$|£))",
    re.I,
)

SALARY_CONTEXT_RE = re.compile(
    r"\b(?:salary|salaries|gehalt|salaris|salaire|pay|compensation|wage|wages|earn|earns|earning|income|net|gross|"
    r"per\s+year|per\s+month|per\s+hour|annually|monthly|hourly|jahr|jaar|glassdoor|payscale|levels\.fyi|"
    r"comparably|velvetjobs|infoplate|salary\.com|indeed|ziprecruiter|talent\.com|kununu)\b",
    re.I,
)

# 1-hour in-memory TTL cache to prevent redundant live queries
_SALARY_CACHE: Dict[Tuple[str, str, str], Tuple[float, Dict[str, Any]]] = {}
_CACHE_TTL_SECS = 3600.0


def detect_country(job_text: str, override: str = "") -> Tuple[str, str, str, str]:
    """Detect target country, primary currency, symbol, and Talent.com subdomain."""
    # Feature: identify country and currency from the Job Description box for localized salary research
    if override.strip():
        ov = override.strip().lower()
        for cname, ccode, csym, sub, aliases in COUNTRY_CATALOG:
            if ov == cname.lower() or any(a.strip() in ov for a in aliases):
                return cname, ccode, csym, sub
        return override.strip(), "USD", "$", ""

    low = " " + (job_text or "").lower() + " "
    for cname, ccode, csym, sub, aliases in COUNTRY_CATALOG:
        for alias in aliases:
            if re.search(rf"(?<![a-z]){re.escape(alias.strip())}(?![a-z])", low):
                return cname, ccode, csym, sub
    # Default to Serbia (user's base location) if no country is specified in the JD
    return "Serbia", "EUR", "€", ""


def detect_seniority(role: str, job_text: str) -> str:
    combined = f"{role} {job_text[:400]}".lower()
    if any(k in combined for k in ["principal", "director", "head of", "vp "]):
        return "Lead / Director"
    if any(k in combined for k in ["senior", "sr.", "sr ", "lead"]):
        return "Senior"
    if any(k in combined for k in ["junior", "jr.", "jr ", "entry", "intern"]):
        return "Junior"
    return "Mid-level"


def _normalize_currency(raw_cur: str) -> str:
    c = (raw_cur or "").strip().upper()
    if c in {"$", "US$", "USD"}:
        return "USD"
    if c in {"€", "EUR"}:
        return "EUR"
    if c in {"£", "GBP"}:
        return "GBP"
    if c in {"CA$", "CAD"}:
        return "CAD"
    if c in {"A$", "AUD"}:
        return "AUD"
    if c in {"CHF", "RSD", "AED", "PLN"}:
        return c
    return "USD"


def _parse_numeric_value(raw_num: str) -> Optional[float]:
    s = re.sub(r"\s+", " ", (raw_num or "").strip().lower())
    mult = 1.0
    if s.endswith("k"):
        mult = 1000.0
        s = s[:-1].strip()
    # Handle space-separated thousands like "80 000"
    if re.fullmatch(r"\d{1,3}(?: \d{3})+", s):
        s = s.replace(" ", "")
    elif " " in s:
        # Take only the first numeric token if trailing digits belong to a year
        s = s.split(" ")[0]
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if all(len(p) == 3 for p in parts[1:]):
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif "." in s:
        parts = s.split(".")
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            s = s.replace(".", "")
    try:
        return float(s) * mult
    except ValueError:
        return None


def _infer_period(snippet: str, match_start: int, match_end: int) -> str:
    """Infer whether a salary figure in a snippet is annual, monthly, or hourly."""
    # Fix: check text immediately AFTER the number first (supporting English/German/Dutch/French units)
    after = snippet[match_end : min(len(snippet), match_end + 30)].lower()
    if any(k in after for k in ["per hour", "/hr", "/hour", "an hour", "hourly", "/ stunde", "per uur", "/ heure"]):
        return "hourly"
    if any(k in after for k in ["per month", "/mo", "/month", "monthly", "a month", "/ monat", "per maand", "/ mois"]):
        return "monthly"
    if any(k in after for k in ["per year", "/yr", "/year", "annually", "annual", "a year", "/ jahr", "per jaar", "/ an"]):
        return "annual"
    before = snippet[max(0, match_start - 30) : match_start].lower()
    if any(k in before for k in ["hourly", "per hour"]):
        return "hourly"
    if any(k in before for k in ["monthly", "per month"]):
        return "monthly"
    if any(k in before for k in ["annual", "annually", "yearly", "per year"]):
        return "annual"
    return "unknown"


def _extract_annual_salaries_in_currency(text: str, target_currency: str) -> List[float]:
    """Extract plausible annual salary figures from a snippet and convert to target_currency."""
    results: List[float] = []
    target_rate = TO_USD.get(target_currency, 1.0)
    low_text = text.lower()

    for m in AMOUNT_RE.finditer(text):
        raw_cur = m.group("pre_cur") or m.group("post_cur")
        raw_num = m.group("num1") or m.group("num2")
        val = _parse_numeric_value(raw_num)
        if val is None or val <= 0:
            continue

        # Skip small bonus mentions like "with a $9k bonus"
        ctx_after = text[m.end() : min(len(text), m.end() + 25)].lower()
        if "bonus" in ctx_after and val < 25000:
            continue

        cur = _normalize_currency(raw_cur)
        usd_val = val * TO_USD.get(cur, 1.0)
        period = _infer_period(text, m.start(), m.end())

        if period == "hourly":
            if 5 <= usd_val <= 250:
                usd_annual = usd_val * 2080
            else:
                continue
        elif period == "monthly":
            if 400 <= usd_val <= 25000:
                usd_annual = usd_val * 12
            else:
                continue
        elif period == "annual":
            if 600 <= usd_val <= 5500 and ("rsd" in low_text or cur == "RSD"):
                usd_annual = usd_val * 12
            elif 8000 <= usd_val <= 450000:
                usd_annual = usd_val
            else:
                continue
        else:
            if 10 <= usd_val <= 160:
                usd_annual = usd_val * 2080
            elif 700 <= usd_val <= 6500:
                usd_annual = usd_val * 12
            elif 12000 <= usd_val <= 400000:
                usd_annual = usd_val
            else:
                continue

        if 8000 <= usd_annual <= 400000:
            target_annual = usd_annual / target_rate
            results.append(round(target_annual, -2))

    return results


def _source_label(title: str, href: str) -> str:
    for known in [
        "Glassdoor", "Levels.fyi", "Payscale", "Salary.com", "Indeed", "LinkedIn",
        "Comparably", "VelvetJobs", "ZipRecruiter", "InfoPlate.rs", "SalaryExpert",
        "Built In", "Talent.com", "Economic Research Institute", "Kununu",
    ]:
        if known.lower() in (title or "").lower() or known.lower() in (href or "").lower():
            return known
    if href and href.startswith("http"):
        host = urlparse(href).netloc.replace("www.", "")
        if host:
            return host
    return "Web Salary Listing"


def _fetch_talent_com_salary(role: str, subdomain: str, target_currency: str) -> Tuple[List[float], Optional[Dict[str, Any]]]:
    """Direct live lookup on Talent.com's country salary database (fast, reliable, clickable URL)."""
    if not subdomain:
        return [], None
    url = f"https://{subdomain}.talent.com/salary?job={urllib.parse.quote_plus(role)}"
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        body = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=8).read().decode("utf-8", "ignore")
        m_title = re.search(r"<title>(.*?)</title>", body, re.S)
        m_desc = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', body, re.I)
        if not m_desc:
            return [], None
        title = html.unescape(m_title.group(1)).strip() if m_title else f"{role} Salary | Talent.com"
        desc = html.unescape(m_desc.group(1)).strip()
        extracted = _extract_annual_salaries_in_currency(desc, target_currency)
        if not extracted:
            return [], None
        # Keep the annual figure (first extracted amount) rather than double-counting annual + hourly from the same sentence
        src = {
            "scope": "market",
            "source": "Talent.com",
            "title": title,
            "snippet": desc[:200],
            "url": url,
        }
        return [extracted[0]], src
    except Exception:
        return [], None


def _run_ddgs_search(query: str, max_results: int = 8) -> List[Dict[str, str]]:
    """Query live web search backends and retain only genuine salary-context results."""
    for backend in ("google", "duckduckgo", "brave"):
        try:
            with DDGS() as ddgs:
                raw = list(ddgs.text(query, max_results=max_results, backend=backend))
            filtered = [
                r for r in raw
                if SALARY_CONTEXT_RE.search(f"{r.get('title', '')} {r.get('body', '')}")
            ]
            if filtered:
                return filtered
        except Exception:
            continue
    return []


def _format_money(amount: float, currency: str) -> str:
    sym = CURRENCY_SYMBOLS.get(currency, f"{currency} ")
    return f"{sym}{int(round(amount, -2)):,}"


def _summarize_range(values: List[float], currency: str) -> Optional[Dict[str, Any]]:
    if not values:
        return None
    vals = sorted(values)
    # Use 25th–75th percentile when >= 4 data points so single noisy snippets cannot skew the range
    if len(vals) >= 4:
        q = statistics.quantiles(vals, n=4)
        low_a = round(q[0], -2)
        med_a = round(q[1], -2)
        high_a = round(q[2], -2)
    else:
        low_a = vals[0]
        high_a = vals[-1]
        med_a = statistics.median(vals)

    if abs(high_a - low_a) < max(500, med_a * 0.04):
        low_a = round(med_a * 0.88, -2)
        high_a = round(med_a * 1.12, -2)

    low_m = round(low_a / 12.0, -1)
    high_m = round(high_a / 12.0, -1)
    med_m = round(med_a / 12.0, -1)

    return {
        "currency": currency,
        "low_annual": int(low_a),
        "high_annual": int(high_a),
        "median_annual": int(med_a),
        "low_monthly": int(low_m),
        "high_monthly": int(high_m),
        "median_monthly": int(med_m),
        "formatted_annual": f"{_format_money(low_a, currency)} – {_format_money(high_a, currency)} / year",
        "formatted_monthly": f"{_format_money(low_m, currency)} – {_format_money(high_m, currency)} / month",
        "formatted_median": f"{_format_money(med_a, currency)} / yr ({_format_money(med_m, currency)} / mo)",
        "sample_count": len(vals),
    }


def estimate_salary(
    job_text: str,
    job_title: str = "",
    country_override: str = "",
    company_override: str = "",
) -> Dict[str, Any]:
    """Research live market & company-specific salary ranges for a role and country."""
    # Feature: live web-researched Salary Estimator comparing role + country + optional company listings
    role = detect_job_title(job_text, override=job_title)
    clean_role = re.sub(r"\s*\([^)]*\)\s*", " ", role).strip()
    clean_role = re.sub(r"\s+for\s+(?:the\s+)?(?:usa|us|uk|eu|european)\s+market\b", "", clean_role, flags=re.I).strip()
    if not clean_role:
        clean_role = "Data Analyst"

    country, currency, _, talent_sub = detect_country(job_text, override=country_override)
    seniority = detect_seniority(role, job_text)
    company = (company_override or "").strip() or detect_company_name(job_text)

    cache_key = (clean_role.lower(), country.lower(), company.lower())
    cached = _SALARY_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < _CACHE_TTL_SECS:
        return cached[1]

    market_values: List[float] = []
    sources: List[Dict[str, Any]] = []
    seen_titles = set()

    # 1a. Direct Talent.com live lookup (instant + clickable URL)
    t_vals, t_src = _fetch_talent_com_salary(clean_role, talent_sub, currency)
    if t_vals and t_src:
        market_values.extend(t_vals)
        sources.append(t_src)
        seen_titles.add(t_src["title"])

    # 1b. Live web search across Glassdoor, Levels.fyi, InfoPlate.rs, Payscale, Salary.com, etc.
    market_results = _run_ddgs_search(f"{clean_role} salary {country}", max_results=8)
    for r in market_results:
        title = (r.get("title") or "").strip()
        body = (r.get("body") or "").strip()
        href = (r.get("href") or "").strip()
        extracted = _extract_annual_salaries_in_currency(f"{title}. {body}", currency)
        if extracted:
            market_values.extend(extracted)
            if title not in seen_titles and len(sources) < 6:
                seen_titles.add(title)
                sources.append({
                    "scope": "market",
                    "source": _source_label(title, href),
                    "title": title,
                    "snippet": body[:200],
                    "url": href if href.startswith("http") else "",
                })

    # 2. Live company-specific search when a company is detected or provided
    company_values: List[float] = []
    company_sources: List[Dict[str, Any]] = []
    if company:
        comp_token = company.split()[0].lower()
        for comp_query in (f"{company} {clean_role} salary {country}", f"{company} {clean_role} salary"):
            comp_results = _run_ddgs_search(comp_query, max_results=6)
            for r in comp_results:
                title = (r.get("title") or "").strip()
                body = (r.get("body") or "").strip()
                href = (r.get("href") or "").strip()
                combined = f"{title}. {body}"
                if comp_token not in combined.lower():
                    continue
                extracted = _extract_annual_salaries_in_currency(combined, currency)
                if extracted:
                    company_values.extend(extracted)
                    if len(company_sources) < 4:
                        company_sources.append({
                            "scope": "company",
                            "source": _source_label(title, href),
                            "title": title,
                            "snippet": body[:200],
                            "url": href if href.startswith("http") else "",
                        })
            if company_values:
                break

    market_range = _summarize_range(market_values, currency)
    company_range = _summarize_range(company_values, currency) if company else None

    if company and not company_range:
        company_note = f"No public {clean_role} salary listings were found specifically for {company} in {country}; showing market benchmarks for {country}."
    elif company and company_range:
        company_note = f"Found {company_range['sample_count']} live salary data point(s) referencing {company}."
    else:
        company_note = "No specific company detected in the job description — enter a company name below to check company-specific pay."

    if market_range:
        methodology = (
            f"Based on live web research comparing {market_range['sample_count']} listed salary data point(s) "
            f"for {clean_role} in {country} (normalized to {currency})."
        )
    else:
        methodology = (
            f"Live search returned limited numeric listings for '{clean_role}' in {country}. "
            f"Try specifying a broader role title or country override."
        )

    result = {
        "role": clean_role,
        "country": country,
        "currency": currency,
        "seniority": seniority,
        "company": company,
        "market_range": market_range,
        "company_range": company_range,
        "company_note": company_note,
        "methodology": methodology,
        "sources": company_sources + sources,
    }
    if market_range or company_range:
        _SALARY_CACHE[cache_key] = (time.time(), result)
    return result
