import fitz


class PDFValidationError(Exception):
    pass


def validate_pdf_bytes(data: bytes, filename: str, max_bytes: int) -> None:
    if not data:
        raise PDFValidationError("The PDF file is empty.")
    if len(data) > max_bytes:
        raise PDFValidationError(f"The PDF exceeds the {max_bytes // (1024 * 1024)} MB size limit.")
    if not filename.lower().endswith(".pdf"):
        raise PDFValidationError("Please upload a PDF file.")
    if not data.startswith(b"%PDF-"):
        raise PDFValidationError("Please upload a valid PDF file.")


def extract_pdf_text(data: bytes) -> str:
    try:
        document = fitz.open(stream=data, filetype="pdf")
        if document.needs_pass:
            document.close()
            raise PDFValidationError("Encrypted PDF files are unsupported. Please upload an unlocked PDF.")
        pages = []
        for page_number, page in enumerate(document, start=1):
            text = page.get_text("text").strip()
            if text:
                pages.append(f"[Page {page_number}]\n{text}")
        document.close()
    except PDFValidationError:
        raise
    except Exception as exc:
        raise PDFValidationError("The PDF is malformed or could not be parsed.") from exc

    extracted = "\n\n".join(pages).strip()
    if not extracted:
        raise PDFValidationError(
            "No text could be extracted. This appears to be a scanned or image-only PDF."
        )
    return extracted
