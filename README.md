# CV Customizer

Tailor Vasilija Šuljagić's CV to any job role or job description without fabricating experience, and export clean 2-page PDF and editable DOCX files.

## Setup

```bash
pip install -r requirements.txt
```

## Web App

```bash
gunicorn --bind 0.0.0.0:5051 --workers 2 app:app
```

Open `http://localhost:5051` to paste a job description, inspect ATS match and missing keywords, edit any section live, and download PDF or DOCX.

## CLI

```bash
python3 customize_cv.py --job "Senior BI & Power BI Analyst..." --format both
# or from a file:
python3 customize_cv.py --job-file job_description.txt --format pdf
```

Optional LLM polish (if `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` is set):

```bash
python3 customize_cv.py --job-file jd.txt --llm --provider openai
```

## Structure

- `cv_data.json` — Clean base CV data (single source of truth).
- `tailor.py` — Job description parser, fact-preserving tailoring engine, ATS match & gap report.
- `export.py` — 2-page PDF (WeasyPrint) and DOCX (python-docx) generators.
- `app.py` & `templates/index.html` — Flask web interface.
- `customize_cv.py` — Command-line interface.
