# PDF Splitter Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a tkinter GUI app that splits large PDFs into chunks under a configurable size limit for NotebookLM uploads.

**Architecture:** Splitting logic lives in `splitter.py` (pure function, no GUI), GUI lives in `gui.py` (tkinter, calls splitter in a background thread), `main.py` is the entry point. This separation allows the core logic to be tested independently.

**Tech Stack:** Python 3, pypdf>=3.0, tkinter

---

## File Structure

| File | Responsibility |
|---|---|
| `.gitignore` | Ignore `__pycache__/`, `*.pyc`, `.pytest_cache/` |
| `requirements.txt` | Dependency declaration |
| `splitter.py` | Pure splitting logic: takes a PDF path + size limit, returns output paths, reports warnings |
| `tests/test_splitter.py` | Tests for splitting logic |
| `gui.py` | Tkinter GUI: file picker, size input, progress bar, cancel, threading |
| `main.py` | Entry point: launches the GUI |

---

### Task 1: Project setup and requirements

**Files:**
- Create: `.gitignore`
- Create: `requirements.txt`
- Create: `tests/__init__.py`

- [ ] **Step 1: Create .gitignore**

```
__pycache__/
*.pyc
.pytest_cache/
```

- [ ] **Step 2: Create requirements.txt**

```
pypdf>=3.0
```

- [ ] **Step 3: Create empty test package**

Create `tests/__init__.py` (empty file).

- [ ] **Step 4: Install dependencies**

Run: `pip install -r requirements.txt`
Expected: pypdf installs successfully

- [ ] **Step 5: Commit**

```bash
git init
git add .gitignore requirements.txt tests/__init__.py
git commit -m "chore: project setup with pypdf dependency"
```

---

### Task 2: Splitting logic — core function

**Files:**
- Create: `splitter.py`
- Create: `tests/test_splitter.py`

The splitter exposes one main function:

```python
def split_pdf(
    input_path: str,
    max_size_mb: float = 200,
    on_progress: callable = None,
    on_warning: callable = None,
    cancel_flag: threading.Event = None
) -> list[str]:
    """Split a PDF into chunks under max_size_mb. Returns list of output file paths."""
```

- [ ] **Step 1: Write failing test — file already under limit**

```python
# tests/test_splitter.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_splitter.py::test_file_under_limit_returns_empty_list -v`
Expected: FAIL — `splitter` module not found

- [ ] **Step 3: Write the splitter**

```python
# splitter.py
import os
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

    if file_size <= max_size_bytes:
        return []

    reader = PdfReader(input_path)

    if reader.is_encrypted:
        raise ValueError("Cannot split encrypted PDF.")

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
        # Clean up all temp files
        import shutil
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
    """Remove pages from the end until the chunk fits under the limit."""
    current_end = end
    while current_end > start + 1:
        current_end -= 1
        size = _measure_chunk(reader, start, current_end, tmp_dir)
        if size <= max_size_bytes:
            return current_end - start
    # Single page — return 1 even if it's over the limit
    return 1


def _expand_chunk(reader, start, end, total_pages, max_size_bytes, tmp_dir):
    """Try adding more pages while staying under the limit."""
    current_end = end
    while current_end < total_pages:
        current_end += 1
        size = _measure_chunk(reader, start, current_end, tmp_dir)
        if size > max_size_bytes:
            return current_end - 1 - start
    return current_end - start
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_splitter.py::test_file_under_limit_returns_empty_list -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add splitter.py tests/test_splitter.py
git commit -m "feat: add core PDF splitting logic with warning and encryption support"
```

---

### Task 3: Splitting logic — tests

**Files:**
- Modify: `tests/test_splitter.py`

- [ ] **Step 1: Write test — PDF splits into multiple chunks**

```python
def test_split_creates_multiple_chunks():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "big.pdf")
        create_test_pdf(pdf_path, num_pages=50)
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
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_splitter.py::test_split_creates_multiple_chunks -v`
Expected: PASS

- [ ] **Step 3: Write test — output file naming**

```python
def test_output_file_naming():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "report.pdf")
        create_test_pdf(pdf_path, num_pages=50)
        file_size = os.path.getsize(pdf_path)
        limit_mb = (file_size / 2) / (1024 * 1024)
        limit_mb = max(limit_mb, 10)
        result = split_pdf(pdf_path, max_size_mb=limit_mb)
        for i, path in enumerate(result, 1):
            assert os.path.basename(path) == f"report_part{i}.pdf"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_splitter.py::test_output_file_naming -v`
Expected: PASS

- [ ] **Step 5: Write test — cancellation stops early**

```python
def test_cancellation_stops_early():
    import threading
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "big.pdf")
        create_test_pdf(pdf_path, num_pages=100)
        file_size = os.path.getsize(pdf_path)
        limit_mb = max((file_size / 10) / (1024 * 1024), 10)
        cancel = threading.Event()

        def cancel_after_first(progress):
            cancel.set()

        result = split_pdf(pdf_path, max_size_mb=limit_mb, on_progress=cancel_after_first, cancel_flag=cancel)
        assert len(result) == 1
```

- [ ] **Step 6: Run test to verify it passes**

Run: `pytest tests/test_splitter.py::test_cancellation_stops_early -v`
Expected: PASS

- [ ] **Step 7: Write test — encrypted PDF raises ValueError**

```python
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
```

- [ ] **Step 8: Write test — progress callback is called with increasing values**

```python
def test_progress_callback_called():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "big.pdf")
        create_test_pdf(pdf_path, num_pages=50)
        file_size = os.path.getsize(pdf_path)
        limit_mb = max((file_size / 3) / (1024 * 1024), 10)
        progress_values = []

        def track_progress(fraction):
            progress_values.append(fraction)

        split_pdf(pdf_path, max_size_mb=limit_mb, on_progress=track_progress)
        assert len(progress_values) >= 2
        # Values should be increasing
        for i in range(1, len(progress_values)):
            assert progress_values[i] > progress_values[i - 1]
        # Last value should be 1.0
        assert progress_values[-1] == 1.0
```

- [ ] **Step 9: Write test — overwriting existing output files**

```python
def test_overwrites_existing_output_files():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "doc.pdf")
        create_test_pdf(pdf_path, num_pages=50)
        file_size = os.path.getsize(pdf_path)
        limit_mb = max((file_size / 2) / (1024 * 1024), 10)

        # Create a dummy file that should be overwritten
        dummy_path = os.path.join(tmpdir, "doc_part1.pdf")
        with open(dummy_path, "w") as f:
            f.write("dummy")

        result = split_pdf(pdf_path, max_size_mb=limit_mb)
        assert dummy_path in result or os.path.join(tmpdir, "doc_part1.pdf") in result
        # The file should be a valid PDF now, not "dummy"
        from pypdf import PdfReader
        reader = PdfReader(result[0])
        assert len(reader.pages) > 0
```

- [ ] **Step 10: Write test — original file is not modified**

```python
def test_original_file_not_modified():
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "original.pdf")
        create_test_pdf(pdf_path, num_pages=50)
        original_size = os.path.getsize(pdf_path)
        file_size = original_size
        limit_mb = max((file_size / 2) / (1024 * 1024), 10)

        with open(pdf_path, "rb") as f:
            original_bytes = f.read()

        split_pdf(pdf_path, max_size_mb=limit_mb)

        with open(pdf_path, "rb") as f:
            after_bytes = f.read()

        assert original_bytes == after_bytes
```

- [ ] **Step 11: Write test — size limit below 10 raises ValueError**

```python
def test_size_limit_below_minimum_raises_valueerror():
    import pytest
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "test.pdf")
        create_test_pdf(pdf_path, num_pages=1)
        with pytest.raises(ValueError, match="at least 10 MB"):
            split_pdf(pdf_path, max_size_mb=5)
```

- [ ] **Step 12: Run all tests**

Run: `pytest tests/test_splitter.py -v`
Expected: All PASS

- [ ] **Step 13: Commit**

```bash
git add tests/test_splitter.py
git commit -m "test: comprehensive tests for splitting, cancellation, errors, and edge cases"
```

---

### Task 4: GUI implementation

**Files:**
- Create: `gui.py`

- [ ] **Step 1: Write the GUI**

```python
# gui.py
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from splitter import split_pdf


class PdfSplitterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("PDF Splitter for NotebookLM")
        self.root.resizable(False, False)

        self.file_path = tk.StringVar()
        self.size_limit = tk.StringVar(value="200")
        self.progress_var = tk.DoubleVar(value=0.0)
        self.status_text = tk.StringVar(value="Select a PDF to split.")
        self.cancel_flag = threading.Event()
        self.is_splitting = False
        self._warnings = []

        self._build_ui()

    def _build_ui(self):
        frame = ttk.Frame(self.root, padding=20)
        frame.grid(sticky="nsew")

        # File picker row
        ttk.Label(frame, text="PDF File:").grid(row=0, column=0, sticky="w", pady=(0, 5))
        file_frame = ttk.Frame(frame)
        file_frame.grid(row=0, column=1, sticky="ew", pady=(0, 5))
        self.file_label = ttk.Label(file_frame, textvariable=self.file_path, width=50, anchor="w")
        self.file_label.pack(side="left", fill="x", expand=True)
        ttk.Button(file_frame, text="Browse", command=self._browse).pack(side="right", padx=(5, 0))

        # Size limit row
        ttk.Label(frame, text="Max size (MB):").grid(row=1, column=0, sticky="w", pady=(0, 5))
        ttk.Entry(frame, textvariable=self.size_limit, width=10).grid(row=1, column=1, sticky="w", pady=(0, 5))

        # Buttons row
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=2, column=0, columnspan=2, pady=10)
        self.split_btn = ttk.Button(btn_frame, text="Split PDF", command=self._start_split)
        self.split_btn.pack(side="left", padx=(0, 5))
        self.cancel_btn = ttk.Button(btn_frame, text="Cancel", command=self._cancel, state="disabled")
        self.cancel_btn.pack(side="left")

        # Progress bar
        self.progress_bar = ttk.Progressbar(frame, variable=self.progress_var, maximum=1.0)
        self.progress_bar.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 5))

        # Status label
        ttk.Label(frame, textvariable=self.status_text, wraplength=400).grid(
            row=4, column=0, columnspan=2, sticky="w"
        )

    def _browse(self):
        path = filedialog.askopenfilename(filetypes=[("PDF files", "*.pdf")])
        if path:
            self.file_path.set(path)
            self.status_text.set("Ready to split.")

    def _validate(self):
        if not self.file_path.get():
            messagebox.showerror("Error", "Please select a PDF file.")
            return False
        if not os.path.isfile(self.file_path.get()):
            messagebox.showerror("Error", "File not found.")
            return False
        try:
            limit = float(self.size_limit.get())
            if limit < 10:
                messagebox.showerror("Error", "Size limit must be at least 10 MB.")
                return False
        except ValueError:
            messagebox.showerror("Error", "Size limit must be a number.")
            return False
        return True

    def _start_split(self):
        if not self._validate():
            return
        self.is_splitting = True
        self._warnings = []
        self.cancel_flag.clear()
        self.progress_var.set(0.0)
        self.split_btn.config(state="disabled")
        self.cancel_btn.config(state="normal")
        self.status_text.set("Splitting...")

        thread = threading.Thread(target=self._run_split, daemon=True)
        thread.start()
        self._poll_progress()

    def _run_split(self):
        try:
            result = split_pdf(
                self.file_path.get(),
                max_size_mb=float(self.size_limit.get()),
                on_progress=self._on_progress,
                on_warning=self._on_warning,
                cancel_flag=self.cancel_flag,
            )
            if self.cancel_flag.is_set():
                self.root.after(0, self._finish, "Cancelled.")
            elif not result:
                self.root.after(0, self._finish, "File is already under the size limit.")
            else:
                msg = f"Done! Split into {len(result)} files."
                if self._warnings:
                    msg += " Warning: " + "; ".join(self._warnings)
                self.root.after(0, self._finish, msg)
        except Exception as e:
            self.root.after(0, self._finish, f"Error: {e}")

    def _on_progress(self, fraction):
        self.progress_var.set(fraction)

    def _on_warning(self, message):
        self._warnings.append(message)

    def _poll_progress(self):
        if self.is_splitting:
            self.root.after(100, self._poll_progress)

    def _finish(self, message):
        self.is_splitting = False
        self.status_text.set(message)
        self.split_btn.config(state="normal")
        self.cancel_btn.config(state="disabled")

    def _cancel(self):
        self.cancel_flag.set()
        self.status_text.set("Cancelling...")
```

- [ ] **Step 2: Manually verify the GUI launches**

Run: `python -c "import gui; import tkinter as tk; root = tk.Tk(); app = gui.PdfSplitterApp(root); root.after(1000, root.destroy); root.mainloop(); print('OK')"`
Expected: Window appears briefly, prints "OK"

- [ ] **Step 3: Commit**

```bash
git add gui.py
git commit -m "feat: add tkinter GUI with threading, cancellation, and warnings"
```

---

### Task 5: Entry point and final integration

**Files:**
- Create: `main.py`

- [ ] **Step 1: Create main.py**

```python
# main.py
import tkinter as tk
from gui import PdfSplitterApp


def main():
    root = tk.Tk()
    PdfSplitterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run the app end-to-end**

Run: `python main.py`
Expected: GUI launches. Test manually: browse for a PDF, set a size limit, click Split.

- [ ] **Step 3: Run all tests**

Run: `pytest tests/ -v`
Expected: All PASS

- [ ] **Step 4: Commit**

```bash
git add main.py
git commit -m "feat: add entry point — app is ready to use"
```
