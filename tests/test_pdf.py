import fitz

from app.services.pdf_service import extract_pdf_text, validate_pdf_bytes


def test_extract_pdf_text():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Python Developer with SQL and Django experience.")
    data = document.tobytes()
    document.close()
    validate_pdf_bytes(data, "resume.pdf", 5 * 1024 * 1024)
    text = extract_pdf_text(data)
    assert "Python Developer" in text
