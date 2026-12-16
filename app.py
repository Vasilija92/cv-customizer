import io
import os
import re
from flask import Flask, jsonify, render_template, request, send_file

from cv_parser import parse_uploaded_cv
from export import (
    build_document_name,
    build_letter_document_name,
    export_docx_bytes,
    export_letter_docx_bytes,
    export_letter_pdf_bytes,
    export_pdf_bytes,
    render_cv_html,
    render_letter_html,
)
from salary_estimator import estimate_salary
from tailor import generate_motivation_letter, load_base_cv, tailor_cv

app = Flask(__name__)

BASE_CV = load_base_cv()


def _safe_filename(cv: dict, title: str, ext: str) -> str:
    # Change: use '<person name>-<role name> - CV <current month> <current year>.<ext>'
    return f"{build_document_name(cv, title)}.{ext}"


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/base-cv", methods=["GET"])
def get_base_cv():
    # Return default clean CV (white-text note already removed)
    result = tailor_cv(BASE_CV, "Data Analyst SQL Python Power BI Tableau AI", job_title="Data Analyst")
    return jsonify({
        "cv": result["cv"],
        "html": render_cv_html(result["cv"]),
        "analysis": result["analysis"],
    })


@app.route("/api/upload-cv", methods=["POST"])
def api_upload_cv():
    # Feature: allow uploading a .pdf, .docx, or .json CV version to use as the active base CV
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "Please select a .pdf, .docx, or .json CV file to upload."}), 400
    file_bytes = f.read()
    if len(file_bytes) > 10 * 1024 * 1024:
        return jsonify({"error": "File is too large (max 10 MB)."}), 400
    try:
        uploaded_base, summary = parse_uploaded_cv(f.filename, file_bytes, BASE_CV)
        preview_res = tailor_cv(uploaded_base, uploaded_base.get("headline") or "Data Analyst", job_title="Data Analyst")
    except Exception as exc:
        return jsonify({"error": f"Could not parse uploaded CV: {exc}"}), 400
    return jsonify({
        "base_cv": uploaded_base,
        "cv": preview_res["cv"],
        "html": render_cv_html(preview_res["cv"]),
        "filename": f.filename,
        "summary": summary,
    })


@app.route("/api/estimate-salary", methods=["POST"])
def api_estimate_salary():
    # Feature: live web-researched Salary Estimator by job role, country, and company
    payload = request.get_json(force=True) or {}
    job_text = (payload.get("job_text") or "").strip()
    job_title = (payload.get("job_title") or "").strip()
    country = (payload.get("country") or "").strip()
    company = (payload.get("company") or "").strip()
    if not job_text and not job_title:
        return jsonify({"error": "Please paste a job role or description first."}), 400
    est = estimate_salary(
        job_text=job_text,
        job_title=job_title,
        country_override=country,
        company_override=company,
    )
    return jsonify(est)


@app.route("/api/tailor", methods=["POST"])
def api_tailor():
    payload = request.get_json(force=True) or {}
    job_text = (payload.get("job_text") or "").strip()
    job_title = (payload.get("job_title") or "").strip()
    # Feature: use uploaded CV version if supplied, otherwise default saved BASE_CV
    active_base = payload.get("base_cv") if isinstance(payload.get("base_cv"), dict) else BASE_CV
    # Feature: accept Live Prompt experience/task to include in both CV and Motivation Letter
    custom_prompt = (payload.get("custom_prompt") or "").strip()
    custom_placement = (payload.get("custom_placement") or "auto").strip()
    use_llm = bool(payload.get("use_llm", False))
    api_key = (payload.get("api_key") or "").strip()
    provider = (payload.get("provider") or "openai").strip().lower()

    if not job_text and not custom_prompt:
        return jsonify({"error": "Please paste a job role/description or enter a Live Prompt instruction."}), 400
    # Fix: allow running Live Prompt commands directly on the active/uploaded CV even without re-pasting a JD
    if not job_text:
        inferred_role = (active_base.get("headline") or "Data Analyst").split("|")[0].strip()
        job_text = job_title or inferred_role
        if not job_title:
            job_title = inferred_role

    result = tailor_cv(
        base_cv=active_base,
        job_text=job_text,
        job_title=job_title,
        use_llm=use_llm,
        api_key=api_key,
        provider=provider,
        custom_prompt=custom_prompt,
        custom_placement=custom_placement,
    )
    # Feature: automatically generate personalized motivation letter from the same job description + Live Prompt
    letter = generate_motivation_letter(
        base_cv=active_base,
        tailored_cv=result["cv"],
        analysis=result["analysis"],
        job_text=job_text,
        use_llm=use_llm,
        api_key=api_key,
        provider=provider,
        custom_prompt=custom_prompt,
    )
    return jsonify({
        "cv": result["cv"],
        "html": render_cv_html(result["cv"], role_name=result["analysis"]["detected_title"]),
        "analysis": result["analysis"],
        "letter": letter,
        "letter_html": render_letter_html(letter, role_name=result["analysis"]["detected_title"]),
    })


@app.route("/api/motivation-letter", methods=["POST"])
def api_motivation_letter():
    # Feature: dedicated endpoint to generate/regenerate personalized motivation letter from the JD box + Live Prompt
    payload = request.get_json(force=True) or {}
    job_text = (payload.get("job_text") or "").strip()
    job_title = (payload.get("job_title") or "").strip()
    active_base = payload.get("base_cv") if isinstance(payload.get("base_cv"), dict) else BASE_CV
    company_name = (payload.get("company_name") or "").strip()
    custom_prompt = (payload.get("custom_prompt") or "").strip()
    custom_placement = (payload.get("custom_placement") or "auto").strip()
    use_llm = bool(payload.get("use_llm", False))
    api_key = (payload.get("api_key") or "").strip()
    provider = (payload.get("provider") or "openai").strip().lower()

    if not job_text and not custom_prompt:
        return jsonify({"error": "Please paste a job role/description or enter a Live Prompt instruction."}), 400
    # Fix: allow running Live Prompt commands directly on the active/uploaded CV even without re-pasting a JD
    if not job_text:
        inferred_role = (active_base.get("headline") or "Data Analyst").split("|")[0].strip()
        job_text = job_title or inferred_role
        if not job_title:
            job_title = inferred_role

    result = tailor_cv(
        base_cv=active_base,
        job_text=job_text,
        job_title=job_title,
        use_llm=False,
        custom_prompt=custom_prompt,
        custom_placement=custom_placement,
    )
    letter = generate_motivation_letter(
        base_cv=active_base,
        tailored_cv=result["cv"],
        analysis=result["analysis"],
        job_text=job_text,
        company_name=company_name,
        use_llm=use_llm,
        api_key=api_key,
        provider=provider,
        custom_prompt=custom_prompt,
    )
    return jsonify({
        "cv": result["cv"],
        "html": render_cv_html(result["cv"], role_name=result["analysis"]["detected_title"]),
        "analysis": result["analysis"],
        "letter": letter,
        "letter_html": render_letter_html(letter, role_name=result["analysis"]["detected_title"]),
    })


@app.route("/api/preview-letter", methods=["POST"])
def api_preview_letter():
    payload = request.get_json(force=True) or {}
    letter = payload.get("letter")
    title = payload.get("title") or ""
    if not letter:
        return jsonify({"error": "Missing motivation letter payload."}), 400
    return jsonify({"letter_html": render_letter_html(letter, role_name=title)})


@app.route("/api/preview", methods=["POST"])
def api_preview():
    payload = request.get_json(force=True) or {}
    cv = payload.get("cv")
    if not cv:
        return jsonify({"error": "Missing CV payload."}), 400
    return jsonify({"html": render_cv_html(cv)})


@app.route("/api/export/<fmt>", methods=["POST"])
def api_export(fmt: str):
    # Fix: accept both standard HTML form POST (cv_json/title) and JSON POST so browser
    # downloads work natively via Content-Disposition without relying on blob URLs.
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        cv = payload.get("cv")
        title = payload.get("title") or "Tailored"
    else:
        import json as _json
        raw_cv = request.form.get("cv_json", "")
        cv = _json.loads(raw_cv) if raw_cv else None
        title = request.form.get("title") or "Tailored"

    if not cv:
        return jsonify({"error": "Missing CV payload."}), 400

    fmt = fmt.lower()
    if fmt == "pdf":
        data = export_pdf_bytes(cv, role_name=title)
        resp = send_file(
            io.BytesIO(data),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=_safe_filename(cv, title, "pdf"),
        )
        resp.headers["Cache-Control"] = "no-store"
        return resp
    if fmt == "docx":
        data = export_docx_bytes(cv)
        resp = send_file(
            io.BytesIO(data),
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=_safe_filename(cv, title, "docx"),
        )
        resp.headers["Cache-Control"] = "no-store"
        return resp
    return jsonify({"error": "Unsupported format. Use pdf or docx."}), 400


@app.route("/api/export-letter/<fmt>", methods=["POST"])
def api_export_letter(fmt: str):
    # Feature: native form/JSON POST export for motivation letter PDF & DOCX
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        letter = payload.get("letter")
        title = payload.get("title") or ""
    else:
        import json as _json
        raw_letter = request.form.get("letter_json", "")
        letter = _json.loads(raw_letter) if raw_letter else None
        title = request.form.get("title") or ""

    if not letter:
        return jsonify({"error": "Missing motivation letter payload."}), 400

    fmt = fmt.lower()
    filename = f"{build_letter_document_name(letter, title)}.{fmt}"
    if fmt == "pdf":
        data = export_letter_pdf_bytes(letter, role_name=title)
        resp = send_file(
            io.BytesIO(data),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )
        resp.headers["Cache-Control"] = "no-store"
        return resp
    if fmt == "docx":
        data = export_letter_docx_bytes(letter, role_name=title)
        resp = send_file(
            io.BytesIO(data),
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=filename,
        )
        resp.headers["Cache-Control"] = "no-store"
        return resp
    return jsonify({"error": "Unsupported format. Use pdf or docx."}), 400


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    app.run(host="0.0.0.0", port=port, debug=False)
