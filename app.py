"""Local MarkItDown web app.

Drag-and-drop any file MarkItDown supports, pick the output .md name,
then download a single file or batch-download everything as a zip.

Run:
    ./run.sh
or:
    python app.py
and open http://127.0.0.1:5000
"""

import io
import os
import zipfile

from flask import Flask, jsonify, render_template, request, send_file
from markitdown import MarkItDown, StreamInfo

import ocr

app = Flask(__name__)
# Re-read templates on each request so UI edits show on a browser refresh
# without restarting the server.
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True

# Bind to localhost only — this is a local tool, not a public service.
HOST = os.environ.get("MARKITDOWN_HOST", "127.0.0.1")
# Default 5001: macOS AirPlay Receiver (ControlCenter) squats on port 5000.
PORT = int(os.environ.get("MARKITDOWN_PORT", "5001"))

# Plugins disabled by default; flip via env if you have them installed.
_enable_plugins = os.environ.get("MARKITDOWN_PLUGINS", "0") == "1"
md = MarkItDown(enable_plugins=_enable_plugins)


def _suggest_name(original: str) -> str:
    base = os.path.splitext(os.path.basename(original or "output"))[0]
    return f"{base or 'output'}.md"


@app.route("/")
def index():
    # Tell the UI whether OCR is already paired (key in env/.env) so it can
    # skip asking for one.
    ocr_ready = bool(os.environ.get("OPENAI_API_KEY"))
    return render_template("index.html", ocr_ready=ocr_ready)


@app.route("/convert", methods=["POST"])
def convert():
    """Convert one uploaded file and return its Markdown as JSON."""
    upload = request.files.get("file")
    if upload is None or upload.filename == "":
        return jsonify(error="No file provided."), 400

    filename = upload.filename
    raw = upload.read()

    # Optional OCR settings (sent from the UI). When an API key is present we
    # can fall back to vision OCR for PDFs whose text can't be extracted.
    # The UI field wins; otherwise fall back to OPENAI_API_KEY from the env/.env.
    api_key = (request.form.get("api_key") or os.environ.get("OPENAI_API_KEY") or "").strip()
    ocr_model = (request.form.get("model") or "gpt-4o").strip() or "gpt-4o"
    base_url = (request.form.get("base_url") or "").strip() or None
    force_ocr = request.form.get("force_ocr") == "1"

    suffix = os.path.splitext(filename)[1]
    is_pdf = suffix.lower() == ".pdf" or (upload.mimetype or "").endswith("pdf")

    # Hand MarkItDown the filename + mimetype so it can pick the right
    # converter; it falls back to content sniffing (magika) if needed.
    stream_info = StreamInfo(
        filename=filename,
        extension=suffix or None,
        mimetype=upload.mimetype or None,
    )
    try:
        # convert_stream avoids touching the filesystem and is the narrowest
        # API for in-memory uploads (see README Security Considerations).
        result = md.convert_stream(io.BytesIO(raw), stream_info=stream_info)
        markdown = result.markdown or ""
    except Exception as exc:  # noqa: BLE001 - surface any converter error to the UI
        return jsonify(error=f"{type(exc).__name__}: {exc}"), 422

    garbled = is_pdf and ocr.looks_garbled(markdown)
    pages = ocr.count_pdf_pages(raw) if is_pdf else 0
    ocr_used = False

    # OCR only runs when the UI explicitly asks for it (force_ocr) — never
    # automatically — so the user can see a cost estimate and confirm first.
    if is_pdf and api_key and force_ocr:
        try:
            markdown = ocr.ocr_pdf(raw, api_key, model=ocr_model, base_url=base_url)
            ocr_used = True
            garbled = False
        except Exception as exc:  # noqa: BLE001
            return jsonify(error=f"OCR failed: {type(exc).__name__}: {exc}"), 422

    return jsonify(
        original=filename,
        suggested_name=_suggest_name(filename),
        markdown=markdown,
        garbled=garbled,
        ocr_used=ocr_used,
        can_ocr=is_pdf,
        pages=pages,
    )


@app.route("/zip", methods=["POST"])
def zip_all():
    """Bundle a list of {filename, content} items into a single zip."""
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    if not items:
        return jsonify(error="Nothing to zip."), 400

    buf = io.BytesIO()
    seen = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in items:
            name = (item.get("filename") or "output.md").strip() or "output.md"
            # Strip any directory components to avoid zip-slip (e.g. "../x.md").
            name = os.path.basename(name.replace("\\", "/")) or "output.md"
            if not name.lower().endswith(".md"):
                name += ".md"
            # Avoid collisions inside the archive.
            count = seen.get(name, 0)
            seen[name] = count + 1
            if count:
                stem, ext = os.path.splitext(name)
                name = f"{stem}-{count}{ext}"
            zf.writestr(name, item.get("content", ""))
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name="markitdown_output.zip",
    )


if __name__ == "__main__":
    print(f"MarkItDown web app running at http://{HOST}:{PORT}")
    app.run(host=HOST, port=PORT, debug=False)
