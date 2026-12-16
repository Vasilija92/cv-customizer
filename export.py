from datetime import datetime
import html
import io
import re
import unicodedata
from typing import Any, Dict, List, Tuple


def _ascii_clean(text: str) -> str:
    """Transliterate diacritics to ASCII and strip filesystem-unsafe characters."""
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", normalized)
    return re.sub(r"\s+", " ", cleaned).strip()


def build_document_name(cv: Dict[str, Any], role_name: str = "") -> str:
    """Build filename stem: '<person name>-<role name> - CV <current month> <current year>'."""
    # Change: standardized exported CV filename format requested by user
    person = _ascii_clean(cv.get("name") or "Candidate")
    role = _ascii_clean(role_name)
    if not role:
        headline = cv.get("headline") or "Data Analyst"
        role = _ascii_clean(headline.split("|")[0]) or "Data Analyst"
    now = datetime.now()
    month_year = now.strftime("%B %Y")
    return f"{person}-{role} - CV {month_year}"

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
import weasyprint


def _md_bold_to_html(text: str) -> str:
    """Escape HTML and convert **bold** markers to <strong> tags."""
    escaped = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)


def _split_md_bold(text: str) -> List[Tuple[str, bool]]:
    """Split text into (segment, is_bold) tuples."""
    parts: List[Tuple[str, bool]] = []
    pos = 0
    for m in re.finditer(r"\*\*(.+?)\*\*", text):
        if m.start() > pos:
            parts.append((text[pos:m.start()], False))
        parts.append((m.group(1), True))
        pos = m.end()
    if pos < len(text):
        parts.append((text[pos:], False))
    return parts


def render_cv_html(cv: Dict[str, Any], role_name: str = "") -> str:
    """Render tailored CV dict to clean, ATS-friendly HTML matching Vasilija's 2-page layout."""
    doc_title = build_document_name(cv, role_name)
    links_html = " &nbsp;|&nbsp; ".join(
        f'<a href="{html.escape(lnk["url"])}">{html.escape(lnk["label"])}</a>'
        for lnk in cv.get("links", [])
    )

    core_skills_html = "\n".join(
        f"<li>{_md_bold_to_html(skill)}</li>" for skill in cv.get("core_skills", [])
    )

    exp_blocks = []
    for exp in cv.get("experience", []):
        bullets_html = "\n".join(
            f"<li>{_md_bold_to_html(b)}</li>" for b in exp.get("bullets", [])
        )
        # Change: render optional role subtitle (used by June 2026 - Present entry)
        subtitle_html = (
            f'<div class="exp-subtitle">{html.escape(exp["subtitle"])}</div>'
            if exp.get("subtitle")
            else ""
        )
        exp_blocks.append(
            f"""
            <div class="exp-item">
                <div class="exp-header">
                    <strong>{html.escape(exp['company'])} – {html.escape(exp['role'])}</strong>
                    <span class="sep">|</span>
                    <span class="dates">{html.escape(exp['dates'])}</span>
                </div>
                {subtitle_html}
                <ul>
                    {bullets_html}
                </ul>
            </div>
            """
        )
    experience_html = "\n".join(exp_blocks)

    projects_html = "\n".join(
        f"<li><strong>{html.escape(p['client'])}:</strong> {_md_bold_to_html(p['text'])}</li>"
        for p in cv.get("projects", [])
    )

    edu_blocks = []
    for edu in cv.get("education", []):
        # Fix: render degree, dates, and detail line conditionally so simple education entries have no stray separators
        deg_html = f" – {html.escape(edu['degree'])}" if edu.get("degree") else ""
        dates_html = (
            f'<span class="sep">|</span><span class="dates">{html.escape(edu["dates"])}</span>'
            if edu.get("dates")
            else ""
        )
        detail_html = ""
        if edu.get("detail_text"):
            if edu.get("detail_label"):
                label_html = (
                    f"<em>{html.escape(edu['detail_label'])}:</em> "
                    if edu.get("italic_label")
                    else f"{html.escape(edu['detail_label'])}: "
                )
            else:
                label_html = ""
            detail_html = f'<div class="edu-detail">{label_html}{html.escape(edu["detail_text"])}</div>'
        edu_blocks.append(
            f"""
            <div class="edu-item">
                <div>
                    <strong>{html.escape(edu['institution'])}</strong>{deg_html}
                    {dates_html}
                </div>
                {detail_html}
            </div>
            """
        )
    education_html = "\n".join(edu_blocks)

    certs_html = "\n".join(
        f"<li><strong>{html.escape(c['title'])}</strong> <span class=\"sep\">|</span> <span class=\"dates\">{html.escape(c['date'])}</span></li>"
        for c in cv.get("certifications", [])
    )

    tech_html = "\n".join(
        f"<li><strong>{html.escape(cat['category'])}:</strong> {html.escape(', '.join(cat['items']))}</li>"
        for cat in cv.get("technical_skills", [])
    )

    languages_str = " | ".join(html.escape(lang) for lang in cv.get("languages", []))

    # Feature: include optional phone number in CV header contact line when present
    contact_parts = [p for p in [cv.get("email", ""), cv.get("phone", ""), cv.get("location", "")] if p]
    contact_html = " &nbsp;|&nbsp; ".join(html.escape(p) for p in contact_parts)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{html.escape(doc_title)}</title>
<style>
  /* Change: removed forced page break and tuned spacing so all 5 roles + sections stay strictly 2 pages */
  @page {{
    size: letter;
    margin: 0.32in 0.44in 0.32in 0.44in;
  }}
  * {{
    box-sizing: border-box;
  }}
  body {{
    font-family: Verdana, "DejaVu Sans", Arial, sans-serif;
    color: #222222;
    font-size: 7.75pt;
    line-height: 1.23;
    margin: 0;
    padding: 0;
  }}
  .header {{
    margin-bottom: 4pt;
  }}
  .name {{
    font-size: 13.5pt;
    font-weight: 700;
    margin: 0 0 2pt 0;
    color: #222222;
  }}
  .headline {{
    font-size: 8.5pt;
    font-weight: 700;
    margin: 0 0 1.5pt 0;
    color: #222222;
  }}
  .contact {{
    font-size: 8pt;
    margin: 0 0 1pt 0;
    color: #222222;
  }}
  .links {{
    font-size: 8pt;
    margin: 0;
  }}
  .links a {{
    color: #1155cc;
    text-decoration: underline;
  }}
  hr.divider {{
    border: none;
    border-top: 1px solid #d4d4d4;
    margin: 4.5pt 0 3.5pt 0;
  }}
  h2 {{
    font-size: 10.2pt;
    font-weight: 700;
    margin: 0 0 3pt 0;
    color: #222222;
    page-break-after: avoid;
  }}
  p.summary {{
    margin: 0;
    text-align: left;
  }}
  ul {{
    margin: 1.5pt 0 0 0;
    padding-left: 13pt;
  }}
  li {{
    margin-bottom: 1pt;
  }}
  .exp-item {{
    margin-bottom: 4pt;
    page-break-inside: avoid;
  }}
  .exp-item:last-child {{
    margin-bottom: 0;
  }}
  .exp-header {{
    margin-bottom: 1.5pt;
  }}
  .exp-subtitle {{
    font-style: italic;
    color: #333333;
    margin-bottom: 2pt;
  }}
  .dates {{
    font-style: italic;
    color: #333333;
  }}
  .sep {{
    margin: 0 3pt;
    color: #555555;
  }}
  .edu-item {{
    margin-bottom: 4pt;
    page-break-inside: avoid;
  }}
  .edu-item:last-child {{
    margin-bottom: 0;
  }}
  .edu-detail {{
    margin-top: 1pt;
  }}
  .page-break {{
    page-break-before: always;
  }}
</style>
</head>
<body>
  <div class="header">
    <div class="name">{html.escape(cv['name'])}</div>
    <div class="headline">{html.escape(cv['headline'])}</div>
    <div class="contact">{contact_html}</div>
    <div class="links">{links_html}</div>
  </div>

  <hr class="divider">
  <h2>Professional Summary</h2>
  <p class="summary">{_md_bold_to_html(cv['summary_text'])}</p>

  <hr class="divider">
  <h2>Core Skills</h2>
  <ul>
    {core_skills_html}
  </ul>

  <hr class="divider">
  <h2>Professional Experience</h2>
  {experience_html}

  <hr class="divider">
  <h2>Projects &amp; Impact</h2>
  <ul>
    {projects_html}
  </ul>

  <hr class="divider">
  <h2>Education</h2>
  {education_html}

  <hr class="divider">
  <h2>Certifications</h2>
  <ul>
    {certs_html}
  </ul>

  <hr class="divider">
  <h2>Technical Skills</h2>
  <ul>
    {tech_html}
  </ul>

  <hr class="divider">
  <h2>Languages</h2>
  <ul>
    <li>{languages_str}</li>
  </ul>
</body>
</html>
"""


def export_pdf_bytes(cv: Dict[str, Any], role_name: str = "") -> bytes:
    html_str = render_cv_html(cv, role_name=role_name)
    return weasyprint.HTML(string=html_str).write_pdf()


def export_pdf(cv: Dict[str, Any], output_path: str, role_name: str = "") -> str:
    pdf_bytes = export_pdf_bytes(cv, role_name=role_name)
    with open(output_path, "wb") as f:
        f.write(pdf_bytes)
    return output_path


def _add_bottom_border(paragraph, color_hex: str = "D4D4D4"):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color_hex)
    pBdr.append(bottom)
    pPr.append(pBdr)


def _add_hyperlink(paragraph, text: str, url: str, font_name: str = "Verdana", font_size: float = 9.0):
    part = paragraph.part
    r_id = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rPr.append(rFonts)

    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(font_size * 2)))
    rPr.append(sz)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "1155CC")
    rPr.append(color)

    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)

    new_run.append(rPr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def _append_md_runs(paragraph, text: str, font_size: float = 9.0, color: RGBColor = RGBColor(0x22, 0x22, 0x22)):
    for seg, is_bold in _split_md_bold(text):
        run = paragraph.add_run(seg)
        run.bold = is_bold
        run.font.name = "Verdana"
        run.font.size = Pt(font_size)
        run.font.color.rgb = color


def export_docx_bytes(cv: Dict[str, Any]) -> bytes:
    doc = Document()
    for section in doc.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)
        # Change: tightened DOCX margins & typography so expanded CV stays cleanly at 2 pages
        section.top_margin = Inches(0.38)
        section.bottom_margin = Inches(0.38)
        section.left_margin = Inches(0.48)
        section.right_margin = Inches(0.48)

    dark = RGBColor(0x22, 0x22, 0x22)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Verdana"
    normal_style.font.size = Pt(9)
    normal_style.font.color.rgb = dark

    # Header
    p_name = doc.add_paragraph()
    p_name.paragraph_format.space_before = Pt(0)
    p_name.paragraph_format.space_after = Pt(4)
    r = p_name.add_run(cv["name"])
    r.bold = True
    r.font.name = "Verdana"
    r.font.size = Pt(15)
    r.font.color.rgb = dark

    p_head = doc.add_paragraph()
    p_head.paragraph_format.space_before = Pt(0)
    p_head.paragraph_format.space_after = Pt(2)
    r = p_head.add_run(cv["headline"])
    r.bold = True
    r.font.name = "Verdana"
    r.font.size = Pt(9.5)
    r.font.color.rgb = dark

    p_contact = doc.add_paragraph()
    p_contact.paragraph_format.space_before = Pt(0)
    p_contact.paragraph_format.space_after = Pt(2)
    contact_line = "  |  ".join(p for p in [cv.get("email", ""), cv.get("phone", ""), cv.get("location", "")] if p)
    r = p_contact.add_run(contact_line)
    r.font.name = "Verdana"
    r.font.size = Pt(9)
    r.font.color.rgb = dark

    p_links = doc.add_paragraph()
    p_links.paragraph_format.space_before = Pt(0)
    p_links.paragraph_format.space_after = Pt(6)
    for idx, lnk in enumerate(cv.get("links", [])):
        if idx > 0:
            sep = p_links.add_run("  |  ")
            sep.font.name = "Verdana"
            sep.font.size = Pt(9)
            sep.font.color.rgb = dark
        _add_hyperlink(p_links, lnk["label"], lnk["url"])
    _add_bottom_border(p_links)

    def add_section_heading(title: str, page_break: bool = False):
        if page_break:
            doc.add_page_break()
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(title)
        run.bold = True
        run.font.name = "Verdana"
        run.font.size = Pt(12.5)
        run.font.color.rgb = dark
        return p

    def add_divider():
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        _add_bottom_border(p)

    # Professional Summary
    add_section_heading("Professional Summary")
    p_sum = doc.add_paragraph()
    p_sum.paragraph_format.space_before = Pt(0)
    p_sum.paragraph_format.space_after = Pt(4)
    _append_md_runs(p_sum, cv["summary_text"], font_size=9.0, color=dark)
    add_divider()

    # Core Skills
    add_section_heading("Core Skills")
    for skill in cv.get("core_skills", []):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1.5)
        _append_md_runs(p, skill, font_size=8.8, color=dark)
    add_divider()

    # Professional Experience
    add_section_heading("Professional Experience")
    for exp in cv.get("experience", []):
        p_exp = doc.add_paragraph()
        p_exp.paragraph_format.space_before = Pt(4)
        p_exp.paragraph_format.space_after = Pt(2)
        p_exp.paragraph_format.keep_with_next = True

        r1 = p_exp.add_run(f"{exp['company']} – {exp['role']} ")
        r1.bold = True
        r1.font.name = "Verdana"
        r1.font.size = Pt(9)
        r1.font.color.rgb = dark

        r2 = p_exp.add_run("| ")
        r2.font.name = "Verdana"
        r2.font.size = Pt(9)
        r2.font.color.rgb = dark

        r3 = p_exp.add_run(exp["dates"])
        r3.italic = True
        r3.font.name = "Verdana"
        r3.font.size = Pt(8.2)
        r3.font.color.rgb = dark

        if exp.get("subtitle"):
            ps = doc.add_paragraph()
            ps.paragraph_format.space_before = Pt(0)
            ps.paragraph_format.space_after = Pt(1.5)
            rs = ps.add_run(exp["subtitle"])
            rs.italic = True
            rs.font.name = "Verdana"
            rs.font.size = Pt(8.1)
            rs.font.color.rgb = dark

        for b in exp.get("bullets", []):
            pb = doc.add_paragraph(style="List Bullet")
            pb.paragraph_format.space_before = Pt(0)
            pb.paragraph_format.space_after = Pt(1)
            _append_md_runs(pb, b, font_size=8.1, color=dark)

    # Projects & Impact (flows naturally without forced page break to stay at 2 pages)
    add_divider()
    add_section_heading("Projects & Impact", page_break=False)
    for proj in cv.get("projects", []):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        rc = p.add_run(f"{proj['client']}: ")
        rc.bold = True
        rc.font.name = "Verdana"
        rc.font.size = Pt(8.8)
        rc.font.color.rgb = dark
        _append_md_runs(p, proj["text"], font_size=8.8, color=dark)
    add_divider()

    # Education
    add_section_heading("Education")
    for edu in cv.get("education", []):
        pe = doc.add_paragraph()
        pe.paragraph_format.space_before = Pt(3)
        pe.paragraph_format.space_after = Pt(1)
        r1 = pe.add_run(edu["institution"])
        r1.bold = True
        r1.font.name = "Verdana"
        r1.font.size = Pt(9)
        r1.font.color.rgb = dark

        if edu.get("degree"):
            r2 = pe.add_run(f" – {edu['degree']}")
            r2.font.name = "Verdana"
            r2.font.size = Pt(9)
            r2.font.color.rgb = dark

        if edu.get("dates"):
            r_sep = pe.add_run(" | ")
            r_sep.font.name = "Verdana"
            r_sep.font.size = Pt(9)
            r_sep.font.color.rgb = dark
            r3 = pe.add_run(edu["dates"])
            r3.italic = True
            r3.font.name = "Verdana"
            r3.font.size = Pt(9)
            r3.font.color.rgb = dark

        if edu.get("detail_text"):
            pd = doc.add_paragraph()
            pd.paragraph_format.space_before = Pt(0)
            pd.paragraph_format.space_after = Pt(3)
            if edu.get("detail_label"):
                rl = pd.add_run(f"{edu['detail_label']}: ")
                rl.italic = bool(edu.get("italic_label"))
                rl.font.name = "Verdana"
                rl.font.size = Pt(8.8)
                rl.font.color.rgb = dark

            rt = pd.add_run(edu["detail_text"])
            rt.font.name = "Verdana"
            rt.font.size = Pt(8.8)
            rt.font.color.rgb = dark
        else:
            pe.paragraph_format.space_after = Pt(2.5)
    add_divider()

    # Certifications
    add_section_heading("Certifications")
    for cert in cv.get("certifications", []):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1.5)
        r1 = p.add_run(cert["title"])
        r1.bold = True
        r1.font.name = "Verdana"
        r1.font.size = Pt(8.8)
        r1.font.color.rgb = dark

        r2 = p.add_run(" | ")
        r2.font.name = "Verdana"
        r2.font.size = Pt(8.8)
        r2.font.color.rgb = dark

        r3 = p.add_run(cert["date"])
        r3.italic = True
        r3.font.name = "Verdana"
        r3.font.size = Pt(8.8)
        r3.font.color.rgb = dark
    add_divider()

    # Technical Skills
    add_section_heading("Technical Skills")
    for cat in cv.get("technical_skills", []):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1.5)
        r1 = p.add_run(f"{cat['category']}: ")
        r1.bold = True
        r1.font.name = "Verdana"
        r1.font.size = Pt(8.8)
        r1.font.color.rgb = dark

        r2 = p.add_run(", ".join(cat["items"]))
        r2.font.name = "Verdana"
        r2.font.size = Pt(8.8)
        r2.font.color.rgb = dark
    add_divider()

    # Languages
    add_section_heading("Languages")
    p_lang = doc.add_paragraph(style="List Bullet")
    p_lang.paragraph_format.space_before = Pt(0)
    p_lang.paragraph_format.space_after = Pt(0)
    rl = p_lang.add_run(" | ".join(cv.get("languages", [])))
    rl.font.name = "Verdana"
    rl.font.size = Pt(8.8)
    rl.font.color.rgb = dark

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_docx(cv: Dict[str, Any], output_path: str) -> str:
    data = export_docx_bytes(cv)
    with open(output_path, "wb") as f:
        f.write(data)
    return output_path


def build_letter_document_name(letter: Dict[str, Any], role_name: str = "") -> str:
    """Build filename stem: '<person name>-<role name> - Motivation Letter <current month> <current year>'."""
    # Feature: matching naming convention for exported motivation letters
    person = _ascii_clean(letter.get("name") or "Candidate")
    role = _ascii_clean(role_name or letter.get("role_title") or "Data Analyst")
    month_year = datetime.now().strftime("%B %Y")
    return f"{person}-{role} - Motivation Letter {month_year}"


def render_letter_html(letter: Dict[str, Any], role_name: str = "") -> str:
    """Render personalized motivation letter to clean 1-page HTML matching Vasilija's CV styling."""
    # Feature: 1-page Verdana motivation letter template matching CV visual identity
    doc_title = build_letter_document_name(letter, role_name)
    date_str = datetime.now().strftime("%B %d, %Y")
    links_html = " &nbsp;|&nbsp; ".join(
        f'<a href="{html.escape(lnk["url"])}">{html.escape(lnk["label"])}</a>'
        for lnk in letter.get("links", [])
    )
    paragraphs = [p.strip() for p in (letter.get("body_text") or "").split("\n\n") if p.strip()]
    body_html = "\n".join(
        "<p>" + html.escape(p).replace("\n", "<br>") + "</p>"
        for p in paragraphs
    )
    role_display = html.escape(role_name or letter.get("role_title") or "Data Analyst")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{html.escape(doc_title)}</title>
<style>
  @page {{
    size: letter;
    margin: 0.65in 0.72in 0.65in 0.72in;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: Verdana, "DejaVu Sans", Arial, sans-serif;
    color: #222222;
    font-size: 9.5pt;
    line-height: 1.55;
    margin: 0;
    padding: 0;
  }}
  .header {{
    margin-bottom: 10pt;
  }}
  .name {{
    font-size: 15pt;
    font-weight: 700;
    margin: 0 0 4pt 0;
  }}
  .headline {{
    font-size: 9.5pt;
    font-weight: 700;
    margin: 0 0 3pt 0;
  }}
  .contact, .links {{
    font-size: 9pt;
    margin: 0 0 2pt 0;
  }}
  .links a {{
    color: #1155cc;
    text-decoration: underline;
  }}
  hr.divider {{
    border: none;
    border-top: 1px solid #d4d4d4;
    margin: 10pt 0 14pt 0;
  }}
  .meta-row {{
    display: flex;
    justify-content: space-between;
    font-size: 9pt;
    color: #444444;
    margin-bottom: 14pt;
  }}
  .subject {{
    font-weight: 700;
    color: #222222;
  }}
  p {{
    margin: 0 0 11pt 0;
    text-align: left;
  }}
</style>
</head>
<body>
  <div class="header">
    <div class="name">{html.escape(letter['name'])}</div>
    <div class="headline">{html.escape(letter.get('headline', ''))}</div>
    <div class="contact">{html.escape(letter.get('email', ''))} &nbsp;|&nbsp; {html.escape(letter.get('location', ''))}</div>
    <div class="links">{links_html}</div>
  </div>
  <hr class="divider">
  <div class="meta-row">
    <div class="subject">Application: {role_display}</div>
    <div>{html.escape(date_str)}</div>
  </div>
  {body_html}
</body>
</html>
"""


def export_letter_pdf_bytes(letter: Dict[str, Any], role_name: str = "") -> bytes:
    html_str = render_letter_html(letter, role_name=role_name)
    return weasyprint.HTML(string=html_str).write_pdf()


def export_letter_pdf(letter: Dict[str, Any], output_path: str, role_name: str = "") -> str:
    data = export_letter_pdf_bytes(letter, role_name=role_name)
    with open(output_path, "wb") as f:
        f.write(data)
    return output_path


def export_letter_docx_bytes(letter: Dict[str, Any], role_name: str = "") -> bytes:
    """Export personalized motivation letter as an editable DOCX matching CV styling."""
    # Feature: DOCX export for personalized motivation letter
    doc = Document()
    for section in doc.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)
        section.left_margin = Inches(0.72)
        section.right_margin = Inches(0.72)

    dark = RGBColor(0x22, 0x22, 0x22)
    muted = RGBColor(0x44, 0x44, 0x44)

    p_name = doc.add_paragraph()
    p_name.paragraph_format.space_after = Pt(3)
    r = p_name.add_run(letter["name"])
    r.bold = True
    r.font.name = "Verdana"
    r.font.size = Pt(15)
    r.font.color.rgb = dark

    p_head = doc.add_paragraph()
    p_head.paragraph_format.space_after = Pt(2)
    r = p_head.add_run(letter.get("headline", ""))
    r.bold = True
    r.font.name = "Verdana"
    r.font.size = Pt(9.5)
    r.font.color.rgb = dark

    p_contact = doc.add_paragraph()
    p_contact.paragraph_format.space_after = Pt(2)
    r = p_contact.add_run(f"{letter.get('email', '')}  |  {letter.get('location', '')}")
    r.font.name = "Verdana"
    r.font.size = Pt(9)
    r.font.color.rgb = dark

    p_links = doc.add_paragraph()
    p_links.paragraph_format.space_after = Pt(8)
    for idx, lnk in enumerate(letter.get("links", [])):
        if idx > 0:
            sep = p_links.add_run("  |  ")
            sep.font.name = "Verdana"
            sep.font.size = Pt(9)
            sep.font.color.rgb = dark
        _add_hyperlink(p_links, lnk["label"], lnk["url"])
    _add_bottom_border(p_links)

    p_meta = doc.add_paragraph()
    p_meta.paragraph_format.space_before = Pt(8)
    p_meta.paragraph_format.space_after = Pt(10)
    r_subj = p_meta.add_run(f"Application: {role_name or letter.get('role_title', 'Data Analyst')}   |   ")
    r_subj.bold = True
    r_subj.font.name = "Verdana"
    r_subj.font.size = Pt(9.2)
    r_subj.font.color.rgb = dark
    r_date = p_meta.add_run(datetime.now().strftime("%B %d, %Y"))
    r_date.font.name = "Verdana"
    r_date.font.size = Pt(9)
    r_date.font.color.rgb = muted

    for block in [p.strip() for p in (letter.get("body_text") or "").split("\n\n") if p.strip()]:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(9)
        p.paragraph_format.line_spacing = 1.25
        run = p.add_run(block)
        run.font.name = "Verdana"
        run.font.size = Pt(9.5)
        run.font.color.rgb = dark

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_letter_docx(letter: Dict[str, Any], output_path: str, role_name: str = "") -> str:
    data = export_letter_docx_bytes(letter, role_name=role_name)
    with open(output_path, "wb") as f:
        f.write(data)
    return output_path
