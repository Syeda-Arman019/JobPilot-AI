"""Resume parsing utilities for JobPilot AI.

Provides a single function ``parse_resume`` that extracts plain‑text from a PDF or DOCX file.
It does **not** fabricate any candidate data – it only returns the extracted text.

Raises ``ValueError`` for unsupported extensions or empty documents.
Reraises any I/O or parsing errors so the caller can handle them.
"""

import os
from pathlib import Path

# PyPDF2 and python-docx are declared in requirements.txt
# Import lazily to avoid unnecessary import overhead if the function is never used.

def _extract_pdf_text(file_path: Path) -> str:
    """Extract text from a PDF using PyPDF2.
    Returns the concatenated text of all pages.
    """
    from PyPDF2 import PdfReader  # type: ignore
    reader = PdfReader(str(file_path))
    text_parts = []
    for page in reader.pages:
        try:
            txt = page.extract_text() or ""
        except Exception as e:
            raise RuntimeError(f"Failed to extract text from PDF page: {e}")
        text_parts.append(txt)
    return "\n".join(text_parts).strip()


def _extract_docx_text(file_path: Path) -> str:
    """Extract text from a DOCX using python-docx."""
    from docx import Document  # type: ignore
    doc = Document(str(file_path))
    paragraphs = [p.text for p in doc.paragraphs if p.text]
    return "\n".join(paragraphs).strip()


def parse_resume(file_path: str) -> dict:
    """Parse a resume file and return its raw text.

    Parameters
    ----------
    file_path: str
        Absolute path to the uploaded PDF or DOCX file.

    Returns
    -------
    dict
        ``{"text": <extracted plain‑text>}``

    Raises
    ------
    ValueError
        If the file extension is not PDF/DOCX or if the extracted text is empty.
    RuntimeError
        For lower‑level I/O or parsing errors (corrupted file, unreadable, etc.).
    """
    path = Path(file_path)
    if not path.is_file():
        raise ValueError(f"File does not exist: {file_path}")

    ext = path.suffix.lower()
    if ext == ".pdf":
        text = _extract_pdf_text(path)
    elif ext == ".docx":
        text = _extract_docx_text(path)
    else:
        raise ValueError("Unsupported file type. Only .pdf and .docx are allowed.")

    if not text:
        raise ValueError("Extracted document is empty.")

    return {"text": text}
