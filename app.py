import io
import os
import re
from flask import Flask, jsonify, render_template, request, send_file

from export import build_document_name, export_docx_bytes, export_pdf_bytes, render_cv_html
from tailor import load_base_cv, tailor_cv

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


@app.route("/api/tailor", methods=["POST"])
def api_tailor():
    payload = request.get_json(force=True) or {}
    job_text = (payload.get("job_text") or "").strip()
    job_title = (payload.get("job_title") or "").strip()
    use_llm = bool(payload.get("use_llm", False))
    api_key = (payload.get("api_key") or "").strip()
    provider = (payload.get("provider") or "openai").strip().lower()

    if not job_text:
        return jsonify({"error": "Please paste a job role or job description."}), 400

    result = tailor_cv(
        base_cv=BASE_CV,
        job_text=job_text,
        job_title=job_title,
        use_llm=use_llm,
        api_key=api_key,
        provider=provider,
    )
    return jsonify({
        "cv": result["cv"],
        "html": render_cv_html(result["cv"]),
        "analysis": result["analysis"],
    })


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


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    app.run(host="0.0.0.0", port=port, debug=False)
