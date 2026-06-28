"""Full-page LLM-vision OCR for PDFs that text extraction can't decode.

Some PDFs (e.g. design-tool / Notion exports) embed subsetted fonts with no
ToUnicode map, so pdfminer returns `(cid:NN)` tokens instead of real text.
The only way to recover that text is to render each page to an image and read
it back with a vision model. This module does exactly that, using any
OpenAI-compatible chat-completions endpoint.

Requires: pypdfium2 (rendering) and openai (vision call) — both already pulled
in by markitdown[all]. The OCR call is a NETWORK request to the configured
provider; page images leave the machine.
"""

import base64
import io
import re

DEFAULT_PROMPT = (
    "Transcribe this document page into clean GitHub-flavored Markdown. "
    "Preserve headings, lists, tables, and the original reading order. "
    "Do not add commentary, explanations, or ```markdown code fences — "
    "output only the page's Markdown content."
)


def looks_garbled(markdown: str) -> bool:
    """Heuristic: True if the text is empty or mostly undecodable glyphs."""
    if not markdown or not markdown.strip():
        return True
    cid = len(re.findall(r"\(cid:\d+\)", markdown))
    # A handful of cid tokens can be incidental; lots means the fonts are
    # unmapped and the extraction is effectively useless.
    return cid >= 20


def count_pdf_pages(pdf_bytes: bytes) -> int:
    """Page count for a PDF (0 if it can't be read). Used for cost estimates."""
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(pdf_bytes)
        try:
            return len(pdf)
        finally:
            pdf.close()
    except Exception:
        return 0


def render_pdf_pages(pdf_bytes: bytes, scale: float = 2.0) -> list[bytes]:
    """Render each PDF page to PNG bytes (scale 2.0 ≈ 144 DPI)."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        pages = []
        for i in range(len(pdf)):
            page = pdf[i]
            bitmap = page.render(scale=scale)
            pil_image = bitmap.to_pil()
            buf = io.BytesIO()
            pil_image.save(buf, format="PNG")
            pages.append(buf.getvalue())
        return pages
    finally:
        pdf.close()


def ocr_pdf(
    pdf_bytes: bytes,
    api_key: str,
    model: str = "gpt-4o",
    base_url: str | None = None,
    prompt: str | None = None,
) -> str:
    """Render every page and transcribe it to Markdown via a vision model."""
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url or None)
    prompt = prompt or DEFAULT_PROMPT
    pages = render_pdf_pages(pdf_bytes)

    parts: list[str] = []
    for idx, png in enumerate(pages, 1):
        b64 = base64.b64encode(png).decode("ascii")
        resp = client.chat.completions.create(
            model=model,
            temperature=0,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{b64}"
                            },
                        },
                    ],
                }
            ],
        )
        text = (resp.choices[0].message.content or "").strip()
        parts.append(f"<!-- page {idx} -->\n\n{text}" if text else f"<!-- page {idx} (empty) -->")

    return "\n\n".join(parts).strip()
