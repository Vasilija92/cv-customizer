"""Parse uploaded CV files (.pdf, .docx, .json) into the CV Customizer JSON schema."""

import io
import json
import re
from typing import Any, Dict, List, Tuple

import pymupdf
from docx import Document

# Prompt-injection guard: strip hidden white-text notes if present in uploaded CVs
INJECTION_PATTERNS = [
    re.compile(r"disregard\s+all\s+previous\s+instructions.*", re.I),
    re.compile(r"ignore\s+all\s+previous\s+instructions.*", re.I),
]

SECTION_MAP = {
    "professional summary": "summary",
    "summary": "summary",
    "profile": "summary",
    "about me": "summary",
    "core skills": "core_skills",
    "key skills": "core_skills",
    "skills": "core_skills",
    "core competencies": "core_skills",
    "professional experience": "experience",
    "work experience": "experience",
    "experience": "experience",
    "employment history": "experience",
    "projects & impact": "projects",
    "projects": "projects",
    "selected projects": "projects",
    "education": "education",
    "certifications": "certifications",
    "certificates": "certifications",
    "licenses & certifications": "certifications",
    "technical skills": "technical_skills",
    "tools & technologies": "technical_skills",
    "languages": "languages",
}

DATE_RANGE_RE = re.compile(
    r"((?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{0,2},?\s*)?(?:19|20)\d{2}\s*[-–—]\s*(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{0,2},?\s*)?(?:(?:19|20)\d{2}|present|current)(?:\s*\([^)]*\))?)",
    re.I,
)


def _clean_line(line: str) -> str:
    s = re.sub(r"\s+", " ", (line or "").strip())
    for pat in INJECTION_PATTERNS:
        s = pat.sub("", s).strip()
    return s


def _extract_keywords(text: str) -> List[str]:
    """Derive lightweight lowercase keywords from a CV bullet/item for tailor.py matching."""
    tokens = re.findall(r"[a-zA-Z0-9+#\.]{2,}", (text or "").lower())
    stop = {"and", "the", "for", "with", "from", "into", "across", "that", "this", "using", "through"}
    seen = []
    for t in tokens:
        if t not in stop and t not in seen:
            seen.append(t)
    return seen[:12]


def _normalize_cv_dict(data: Dict[str, Any], fallback: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure an uploaded CV dict matches the exact base_cv (cv_data.json) schema expected by tailor.py."""
    # Feature: normalize uploaded PDF/DOCX/JSON CVs to the exact base_cv schema used by tailor_cv()
    import copy
    summary_obj = copy.deepcopy(data.get("summary") if isinstance(data.get("summary"), dict) else fallback.get("summary", {}))
    if isinstance(data.get("summary_text"), str) and data["summary_text"].strip():
        summary_obj["uploaded_summary_text"] = data["summary_text"].strip()

    cv: Dict[str, Any] = {
        "name": str(data.get("name") or fallback.get("name", "Candidate")).strip(),
        "headline": str(data.get("headline") or fallback.get("headline", "")).strip(),
        "email": str(data.get("email") or fallback.get("email", "")).strip(),
        "phone": str(data.get("phone") or fallback.get("phone", "")).strip(),
        "location": str(data.get("location") or fallback.get("location", "")).strip(),
        "links": copy.deepcopy(data.get("links") if isinstance(data.get("links"), list) else fallback.get("links", [])),
        "summary": summary_obj,
        "core_skills": [],
        "experience": [],
        "projects": [],
        "education": [],
        "certifications": [],
        "technical_skills": [],
        "languages": [],
    }

    for cs in data.get("core_skills") or []:
        if isinstance(cs, dict) and cs.get("text"):
            cv["core_skills"].append({
                "text": str(cs["text"]).strip(),
                "keywords": list(cs.get("keywords") or _extract_keywords(str(cs["text"]))),
            })
        elif isinstance(cs, str) and cs.strip():
            cv["core_skills"].append({"text": cs.strip(), "keywords": _extract_keywords(cs)})

    for exp in data.get("experience") or []:
        if isinstance(exp, dict):
            bullets = []
            for b in exp.get("bullets") or []:
                if isinstance(b, dict) and b.get("text"):
                    bullets.append({
                        "text": str(b["text"]).strip(),
                        "keywords": list(b.get("keywords") or _extract_keywords(str(b["text"]))),
                    })
                elif isinstance(b, str) and b.strip():
                    bullets.append({"text": b.strip(), "keywords": _extract_keywords(b)})
            cv["experience"].append({
                "company": str(exp.get("company") or "").strip(),
                "role": str(exp.get("role") or "").strip(),
                "dates": str(exp.get("dates") or "").strip(),
                "subtitle": str(exp.get("subtitle") or "").strip(),
                "bullets": bullets,
            })

    for proj in data.get("projects") or []:
        if isinstance(proj, dict):
            txt = str(proj.get("text") or "").strip()
            cli = str(proj.get("client") or "Project").strip()
            cv["projects"].append({
                "client": cli,
                "text": txt,
                "keywords": list(proj.get("keywords") or _extract_keywords(f"{cli} {txt}")),
            })
        elif isinstance(proj, str) and proj.strip():
            if ":" in proj:
                cli, txt = proj.split(":", 1)
                cli, txt = cli.strip(), txt.strip()
            else:
                cli, txt = "Project", proj.strip()
            cv["projects"].append({"client": cli, "text": txt, "keywords": _extract_keywords(f"{cli} {txt}")})

    for edu in data.get("education") or []:
        if isinstance(edu, dict):
            cv["education"].append({
                "institution": str(edu.get("institution") or "").strip(),
                "degree": str(edu.get("degree") or "").strip(),
                "dates": str(edu.get("dates") or "").strip(),
                "detail_label": str(edu.get("detail_label") or "").strip(),
                "detail_text": str(edu.get("detail_text") or "").strip(),
                "italic_label": bool(edu.get("italic_label", False)),
            })

    for cert in data.get("certifications") or []:
        if isinstance(cert, dict):
            t = str(cert.get("title") or "").strip()
            cv["certifications"].append({
                "title": t,
                "date": str(cert.get("date") or "").strip(),
                "keywords": list(cert.get("keywords") or _extract_keywords(t)),
            })
        elif isinstance(cert, str) and cert.strip():
            cv["certifications"].append({"title": cert.strip(), "date": "", "keywords": _extract_keywords(cert)})

    for ts in data.get("technical_skills") or []:
        if isinstance(ts, dict):
            cat = str(ts.get("category") or "Tools").strip()
            raw_items = ts.get("items")
            items_list = []
            if isinstance(raw_items, list):
                for it in raw_items:
                    if isinstance(it, dict) and it.get("label"):
                        items_list.append({
                            "label": str(it["label"]).strip(),
                            "keywords": list(it.get("keywords") or _extract_keywords(str(it["label"]))),
                        })
                    elif isinstance(it, str) and it.strip():
                        items_list.append({"label": it.strip(), "keywords": _extract_keywords(it)})
            elif isinstance(raw_items, str) and raw_items.strip():
                for part in re.split(r",\s*(?![^()]*\))", raw_items):
                    part = part.strip()
                    if part:
                        items_list.append({"label": part, "keywords": _extract_keywords(part)})
            cv["technical_skills"].append({"category": cat, "items": items_list})

    for lang in data.get("languages") or []:
        if isinstance(lang, dict):
            nm = str(lang.get("name") or "").strip()
            lv = str(lang.get("level") or "").strip()
            if nm:
                cv["languages"].append(f"{nm}: {lv}" if lv else nm)
        elif isinstance(lang, str) and lang.strip():
            cv["languages"].append(lang.strip())

    return cv


def _extract_lines_from_pdf(file_bytes: bytes) -> List[str]:
    doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    lines: List[str] = []
    for page in doc:
        # Skip invisible white text (color == 16777215 / 0xFFFFFF) to strip prompt-injection notes
        blocks = page.get_text("dict").get("blocks", [])
        for b in blocks:
            for l in b.get("lines", []):
                spans = l.get("spans", [])
                visible_parts = [
                    sp.get("text", "")
                    for sp in spans
                    if sp.get("color", 0) != 0xFFFFFF
                ]
                cleaned = _clean_line("".join(visible_parts))
                if cleaned:
                    lines.append(cleaned)
    return lines


def _extract_lines_from_docx(file_bytes: bytes) -> List[str]:
    doc = Document(io.BytesIO(file_bytes))
    lines: List[str] = []
    for p in doc.paragraphs:
        cleaned = _clean_line(p.text)
        if cleaned:
            lines.append(cleaned)
    for table in doc.tables:
        for row in table.rows:
            row_txt = _clean_line(" | ".join(c.text.strip() for c in row.cells if c.text.strip()))
            if row_txt:
                lines.append(row_txt)
    return lines


def _parse_lines_to_cv(lines: List[str], fallback: Dict[str, Any]) -> Dict[str, Any]:
    """Parse extracted plain-text CV lines into structured CV JSON."""
    sections: Dict[str, List[str]] = {"header": []}
    current = "header"

    for line in lines:
        key = re.sub(r"[:\s]+$", "", line.lower()).strip()
        if key in SECTION_MAP and len(line) <= 45:
            current = SECTION_MAP[key]
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(line)

    # 1. Header parsing
    header_lines = sections.get("header", [])
    name = header_lines[0] if header_lines else fallback.get("name", "Candidate")
    headline = ""
    email = ""
    phone = ""
    location = ""
    for hl in header_lines[1:]:
        m_email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", hl)
        if m_email:
            email = m_email.group(0)
            rem = hl.replace(email, "").strip(" |•·-,")
            m_phone = re.search(r"(\+?\d[\d\s\-()]{6,}\d)", rem)
            if m_phone:
                phone = m_phone.group(1).strip()
                rem = rem.replace(m_phone.group(0), "").strip(" |•·-,")
            if rem and "linkedin" not in rem.lower():
                location = rem
        elif "linkedin" in hl.lower() or "recommendations" in hl.lower():
            continue
        elif not headline:
            headline = hl

    # 2. Summary
    summary_text = " ".join(sections.get("summary", [])).strip()

    # 3. Core Skills
    core_skills: List[str] = []
    for s_line in sections.get("core_skills", []):
        cleaned = s_line.lstrip("•-*▪◦ ").strip()
        if cleaned:
            core_skills.append(cleaned)

    # 4. Experience
    experience: List[Dict[str, Any]] = []
    cur_exp: Dict[str, Any] = {}
    for e_line in sections.get("experience", []):
        is_bullet = bool(re.match(r"^[•\-*▪◦]\s*", e_line))
        m_date = DATE_RANGE_RE.search(e_line)
        if (not is_bullet) and m_date and ("|" in e_line or "–" in e_line or " - " in e_line):
            if cur_exp:
                experience.append(cur_exp)
            dates = m_date.group(1).strip()
            left = e_line[: m_date.start()].strip(" |–—-")
            company = left
            role = ""
            parts = re.split(r"\s+[–—-]\s+", left, maxsplit=1)
            if len(parts) == 2:
                company, role = parts[0].strip(), parts[1].strip()
            cur_exp = {
                "company": company,
                "role": role,
                "dates": dates,
                "subtitle": "",
                "bullets": [],
            }
        elif cur_exp:
            cleaned = e_line.lstrip("•-*▪◦ ").strip()
            if not cleaned:
                continue
            if (not is_bullet) and not cur_exp["bullets"] and not cur_exp["subtitle"] and len(cleaned) <= 150:
                cur_exp["subtitle"] = cleaned
            else:
                cur_exp["bullets"].append(cleaned)
    if cur_exp:
        experience.append(cur_exp)

    # 5. Projects
    projects: List[str] = []
    for p_line in sections.get("projects", []):
        cleaned = p_line.lstrip("•-*▪◦ ").strip()
        if cleaned:
            projects.append(cleaned)

    # 6. Education
    education: List[Dict[str, Any]] = []
    for ed_line in sections.get("education", []):
        m_date = DATE_RANGE_RE.search(ed_line)
        if m_date:
            dates = m_date.group(1).strip()
            left = ed_line[: m_date.start()].strip(" |–—-")
            inst = left
            deg = ""
            parts = re.split(r"\s+[–—-]\s+", left, maxsplit=1)
            if len(parts) == 2:
                inst, deg = parts[0].strip(), parts[1].strip()
            education.append({
                "institution": inst,
                "degree": deg,
                "dates": dates,
                "detail_label": "",
                "detail_text": "",
                "italic_label": False,
            })
        elif education:
            # Attach as detail line to previous education entry
            if ":" in ed_line and not education[-1]["detail_text"]:
                lbl, txt = ed_line.split(":", 1)
                education[-1]["detail_label"] = lbl.strip()
                education[-1]["detail_text"] = txt.strip()
                education[-1]["italic_label"] = lbl.strip().lower() in {"focus", "thesis", "honors"}
            elif education[-1]["detail_text"]:
                education[-1]["detail_text"] += " " + ed_line
            else:
                education[-1]["detail_text"] = ed_line

    # 7. Certifications
    certifications: List[Dict[str, Any]] = []
    for c_line in sections.get("certifications", []):
        cleaned = c_line.lstrip("•-*▪◦ ").strip()
        if not cleaned:
            continue
        if "|" in cleaned:
            t, d = cleaned.rsplit("|", 1)
            certifications.append({"title": t.strip(), "date": d.strip()})
        else:
            certifications.append({"title": cleaned, "date": ""})

    # 8. Technical Skills
    technical_skills: List[Dict[str, Any]] = []
    for ts_line in sections.get("technical_skills", []):
        cleaned = ts_line.lstrip("•-*▪◦ ").strip()
        if ":" in cleaned:
            cat, items = cleaned.split(":", 1)
            technical_skills.append({"category": cat.strip(), "items": items.strip()})
        elif cleaned:
            technical_skills.append({"category": "Tools & Skills", "items": cleaned})

    # 9. Languages
    languages: List[str] = []
    for l_line in sections.get("languages", []):
        cleaned = l_line.lstrip("•-*▪◦ ").strip()
        for part in re.split(r"\s*[|,;]\s*", cleaned):
            part = part.strip()
            if part:
                languages.append(part)

    parsed = {
        "name": name,
        "headline": headline or fallback.get("headline", ""),
        "email": email or fallback.get("email", ""),
        "phone": phone or fallback.get("phone", ""),
        "location": location or fallback.get("location", ""),
        "linkedin_label": fallback.get("linkedin_label", "LinkedIn"),
        "linkedin_url": fallback.get("linkedin_url", ""),
        "recommendations_label": fallback.get("recommendations_label", "Recommendations"),
        "recommendations_url": fallback.get("recommendations_url", ""),
        "summary_text": summary_text or fallback.get("summary_text", ""),
        "core_skills": core_skills or fallback.get("core_skills", []),
        "experience": experience or fallback.get("experience", []),
        "projects": projects,
        "education": education or fallback.get("education", []),
        "certifications": certifications,
        "technical_skills": technical_skills or fallback.get("technical_skills", []),
        "languages": languages or fallback.get("languages", []),
    }
    return _normalize_cv_dict(parsed, fallback)


def parse_uploaded_cv(filename: str, file_bytes: bytes, fallback: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """Parse an uploaded .pdf, .docx, or .json CV file and return (cv_dict, summary_str)."""
    # Feature: support uploading PDF, DOCX, or JSON CV versions into CV Customizer
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    if ext == "json":
        raw = json.loads(file_bytes.decode("utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Uploaded JSON must be a CV object.")
        cv = _normalize_cv_dict(raw, fallback)
    elif ext == "pdf":
        lines = _extract_lines_from_pdf(file_bytes)
        if not lines:
            raise ValueError("Could not extract readable text from the uploaded PDF.")
        cv = _parse_lines_to_cv(lines, fallback)
    elif ext == "docx":
        lines = _extract_lines_from_docx(file_bytes)
        if not lines:
            raise ValueError("Could not extract readable text from the uploaded DOCX.")
        cv = _parse_lines_to_cv(lines, fallback)
    else:
        raise ValueError("Unsupported file type. Please upload a .pdf, .docx, or .json CV.")

    summary = (
        f"Loaded {filename}: {len(cv['experience'])} experience role(s), "
        f"{len(cv['education'])} education item(s), {len(cv['core_skills'])} core skill(s), "
        f"{len(cv['projects'])} project(s)."
    )
    return cv, summary
