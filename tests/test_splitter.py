import os
import tempfile
from pypdf import PdfWriter
from splitter import split_pdf


def create_test_pdf(path, num_pages=1):
    """Helper: create a small PDF with N blank pages."""
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=612, height=792)
    with open(path, "wb") as f:
        writer.write(f)


def test_file_under_limit_returns_empty_list():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "small.pdf")
        create_test_pdf(pdf_path, num_pages=1)
        result = split_pdf(pdf_path, max_size_mb=200)
        assert result == []
