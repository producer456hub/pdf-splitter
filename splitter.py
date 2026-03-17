import os
import shutil
import tempfile
import threading
from pathlib import Path
from pypdf import PdfReader, PdfWriter


def split_pdf(
    input_path: str,
    max_size_mb: float = 200,
    on_progress: callable = None,
    on_warning: callable = None,
    cancel_flag: threading.Event = None,
) -> list[str]:
    """Split a PDF into chunks under max_size_mb.

    Returns list of output file paths. Returns [] if file is already under the limit.
    Calls on_warning(message) if a single page exceeds the size limit.
    Raises ValueError for encrypted PDFs or invalid inputs.
    """
    if max_size_mb < 10:
        raise ValueError("Size limit must be at least 10 MB.")

    max_size_bytes = int(max_size_mb * 1024 * 1024)
    file_size = os.path.getsize(input_path)

    reader = PdfReader(input_path)

    if reader.is_encrypted:
        raise ValueError("Cannot split encrypted PDF")

    if file_size <= max_size_bytes:
        return []

    total_pages = len(reader.pages)

    if total_pages == 0:
        return []

    input_dir = os.path.dirname(os.path.abspath(input_path))
    stem = Path(input_path).stem
    ext = Path(input_path).suffix

    output_paths = []
    current_page = 0
    part_num = 1

    avg_page_size = file_size / total_pages
    tmp_dir = tempfile.mkdtemp(prefix="pdfsplit_")

    try:
        while current_page < total_pages:
            if cancel_flag and cancel_flag.is_set():
                break

            estimated_pages = max(1, int(max_size_bytes / avg_page_size))
            end_page = min(current_page + estimated_pages, total_pages)

            chunk_pages, oversized = _find_chunk_size(
                reader, current_page, end_page, total_pages, max_size_bytes, tmp_dir
            )

            if oversized and on_warning:
                on_warning(
                    f"Part {part_num}: single page exceeds the size limit "
                    f"and cannot be split further."
                )

            output_path = os.path.join(input_dir, f"{stem}_part{part_num}{ext}")
            writer = PdfWriter()
            for i in range(current_page, current_page + chunk_pages):
                writer.add_page(reader.pages[i])
            with open(output_path, "wb") as f:
                writer.write(f)

            output_paths.append(output_path)
            current_page += chunk_pages
            part_num += 1

            if on_progress:
                on_progress(current_page / total_pages)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return output_paths


def _find_chunk_size(reader, start, end, total_pages, max_size_bytes, tmp_dir):
    """Find how many pages fit under max_size_bytes starting from start.

    Returns (num_pages, oversized) where oversized is True if a single page exceeds the limit.
    """
    size = _measure_chunk(reader, start, end, tmp_dir)
    if size <= max_size_bytes:
        if size < max_size_bytes * 0.8 and end < total_pages:
            num_pages = _expand_chunk(reader, start, end, total_pages, max_size_bytes, tmp_dir)
            return num_pages, False
        return end - start, False
    else:
        num_pages = _shrink_chunk(reader, start, end, max_size_bytes, tmp_dir)
        oversized = (num_pages == 1 and _measure_chunk(reader, start, start + 1, tmp_dir) > max_size_bytes)
        return num_pages, oversized


def _measure_chunk(reader, start, end, tmp_dir):
    """Write pages [start, end) to a temp file and return its size."""
    writer = PdfWriter()
    for i in range(start, end):
        writer.add_page(reader.pages[i])
    tmp_path = os.path.join(tmp_dir, f"chunk_{start}_{end}.pdf")
    try:
        with open(tmp_path, "wb") as f:
            writer.write(f)
        return os.path.getsize(tmp_path)
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _shrink_chunk(reader, start, end, max_size_bytes, tmp_dir):
    """Binary search to find the most pages that fit under the limit."""
    low = start + 1
    high = end
    best = start + 1  # worst case: single page

    while low <= high:
        mid = (low + high) // 2
        size = _measure_chunk(reader, start, mid, tmp_dir)
        if size <= max_size_bytes:
            best = mid
            low = mid + 1
        else:
            high = mid - 1

    return best - start


def _expand_chunk(reader, start, end, total_pages, max_size_bytes, tmp_dir):
    """Binary search to add more pages while staying under the limit."""
    low = end
    high = total_pages
    best = end

    while low <= high:
        mid = (low + high) // 2
        size = _measure_chunk(reader, start, mid, tmp_dir)
        if size <= max_size_bytes:
            best = mid
            low = mid + 1
        else:
            high = mid - 1

    return best - start
