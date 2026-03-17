import os
import random
import string
import tempfile
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject
from splitter import split_pdf


def create_test_pdf(path, num_pages=1):
    """Helper: create a small PDF with N blank pages."""
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=612, height=792)
    with open(path, "wb") as f:
        writer.write(f)


def create_large_test_pdf(path, num_pages=200):
    """Helper: create a PDF with N pages that each have a large content stream (~65 KB/page)."""
    writer = PdfWriter()
    for i in range(num_pages):
        page = writer.add_blank_page(width=612, height=792)
        lines = []
        for rep in range(500):
            y = (rep * 1.5) % 792
            text = "".join(random.choices(string.ascii_letters + string.digits, k=100))
            lines.append(f"BT /F1 10 Tf 10 {y:.1f} Td ({text}) Tj ET")
        content = "\n".join(lines).encode()
        stream_obj = DecodedStreamObject()
        stream_obj.set_data(content)
        page[NameObject("/Contents")] = writer._add_object(stream_obj)
    with open(path, "wb") as f:
        writer.write(f)


def test_file_under_limit_returns_empty_list():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "small.pdf")
        create_test_pdf(pdf_path, num_pages=1)
        result = split_pdf(pdf_path, max_size_mb=200)
        assert result == []


def test_split_creates_multiple_chunks():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "big.pdf")
        create_large_test_pdf(pdf_path, num_pages=200)
        file_size = os.path.getsize(pdf_path)
        limit_mb = (file_size / 2) / (1024 * 1024)
        limit_mb = max(limit_mb, 10)
        result = split_pdf(pdf_path, max_size_mb=limit_mb)
        assert len(result) >= 2
        for path in result:
            assert os.path.exists(path)
            assert os.path.getsize(path) <= limit_mb * 1024 * 1024 or _is_single_page(path)


def _is_single_page(path):
    from pypdf import PdfReader
    return len(PdfReader(path).pages) == 1


def test_output_file_naming():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "report.pdf")
        create_large_test_pdf(pdf_path, num_pages=200)
        file_size = os.path.getsize(pdf_path)
        limit_mb = (file_size / 2) / (1024 * 1024)
        limit_mb = max(limit_mb, 10)
        result = split_pdf(pdf_path, max_size_mb=limit_mb)
        for i, path in enumerate(result, 1):
            assert os.path.basename(path) == f"report_part{i}.pdf"


def test_cancellation_stops_early():
    import threading
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "big.pdf")
        create_large_test_pdf(pdf_path, num_pages=200)
        file_size = os.path.getsize(pdf_path)
        limit_mb = max((file_size / 10) / (1024 * 1024), 10)
        cancel = threading.Event()

        def cancel_after_first(progress):
            cancel.set()

        result = split_pdf(pdf_path, max_size_mb=limit_mb, on_progress=cancel_after_first, cancel_flag=cancel)
        assert len(result) == 1


def test_encrypted_pdf_raises_valueerror():
    import pytest
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "encrypted.pdf")
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.encrypt("password")
        with open(pdf_path, "wb") as f:
            writer.write(f)
        with pytest.raises(ValueError, match="Cannot split encrypted PDF"):
            split_pdf(pdf_path, max_size_mb=10)


def test_progress_callback_called():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "big.pdf")
        create_large_test_pdf(pdf_path, num_pages=200)
        file_size = os.path.getsize(pdf_path)
        limit_mb = max((file_size / 3) / (1024 * 1024), 10)
        progress_values = []

        def track_progress(fraction):
            progress_values.append(fraction)

        split_pdf(pdf_path, max_size_mb=limit_mb, on_progress=track_progress)
        assert len(progress_values) >= 2
        for i in range(1, len(progress_values)):
            assert progress_values[i] > progress_values[i - 1]
        assert progress_values[-1] == 1.0


def test_overwrites_existing_output_files():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "doc.pdf")
        create_large_test_pdf(pdf_path, num_pages=200)
        file_size = os.path.getsize(pdf_path)
        limit_mb = max((file_size / 2) / (1024 * 1024), 10)

        dummy_path = os.path.join(tmpdir, "doc_part1.pdf")
        with open(dummy_path, "w") as f:
            f.write("dummy")

        result = split_pdf(pdf_path, max_size_mb=limit_mb)
        assert dummy_path in result or os.path.join(tmpdir, "doc_part1.pdf") in result
        from pypdf import PdfReader
        reader = PdfReader(result[0])
        assert len(reader.pages) > 0


def test_original_file_not_modified():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "original.pdf")
        create_large_test_pdf(pdf_path, num_pages=200)
        file_size = os.path.getsize(pdf_path)
        limit_mb = max((file_size / 2) / (1024 * 1024), 10)

        with open(pdf_path, "rb") as f:
            original_bytes = f.read()

        split_pdf(pdf_path, max_size_mb=limit_mb)

        with open(pdf_path, "rb") as f:
            after_bytes = f.read()

        assert original_bytes == after_bytes


def test_size_limit_below_minimum_raises_valueerror():
    import pytest
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "test.pdf")
        create_test_pdf(pdf_path, num_pages=1)
        with pytest.raises(ValueError, match="at least 10 MB"):
            split_pdf(pdf_path, max_size_mb=5)
