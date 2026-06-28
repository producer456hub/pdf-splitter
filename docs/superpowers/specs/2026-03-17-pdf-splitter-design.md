# PDF Splitter for NotebookLM — Design Spec

## Problem

Google NotebookLM has a file size limit for PDF uploads. Users with large PDFs (>200MB) need to split them into smaller chunks before uploading.

## Solution

A Python GUI application (tkinter) that splits a PDF into multiple files, each under a user-configurable size limit (default 200MB).

## Project Structure

```
pdf-splitter/
  main.py          # Entry point — run with `python main.py`
  splitter.py      # Splitting logic (importable, no GUI dependency)
  gui.py           # Tkinter GUI
  requirements.txt # pypdf>=3.0
```

Splitting logic is separated from GUI so it can be tested and used independently.

## GUI Layout

Single window with:
- **File picker** — "Browse" button + label showing selected file path
- **Size limit field** — numeric input in MB, default 200. Validated: minimum 10MB, non-numeric/negative/blank values rejected with an error message.
- **Split button** — starts the splitting process
- **Cancel button** — appears during splitting, allows the user to abort. The current chunk is discarded and already-written chunks remain on disk.
- **Progress bar** — shows chunk completion progress
- **Status label** — displays results ("Split into 3 files") or errors

Framework: tkinter (built into Python, no extra install).

## Threading

The splitting runs in a background thread (`threading.Thread`) to keep the GUI responsive. The worker thread communicates progress back to the main thread via a shared variable polled with tkinter's `after()` method. The cancel button sets a flag that the worker checks between chunks.

## Splitting Logic

1. User selects a PDF and clicks "Split"
2. Validate the size limit input (must be numeric, >= 10MB)
3. If the file is already under the limit, show a message and skip
4. Open the PDF with `pypdf`
5. Hybrid estimation + verification approach:
   - Estimate pages per chunk using `file_size / page_count`
   - Write estimated chunk to a temp file (using Python's `tempfile` module), check actual size
   - If over limit, remove pages one at a time until it fits
   - If under 80% of the limit, try adding more pages to avoid unnecessarily small chunks
   - Temp files are cleaned up in a `finally` block to handle crashes/cancellation
6. Save chunks as `<filename>_part1.pdf`, `<filename>_part2.pdf`, etc. in the same directory as the source file
7. If output files already exist, overwrite them (simple and predictable)
8. Update progress bar after each chunk is finalized
9. Check cancellation flag between chunks; if set, stop and clean up the in-progress chunk

## Dependencies

- `pypdf>=3.0` — PDF reading/writing
- `tkinter` — GUI (built-in with Python)

## Error Handling

- **Invalid/missing file** — error message in status label
- **Encrypted PDF** — message that file can't be split
- **Single page exceeds limit** — warning that a chunk exceeds the limit because one page is too large on its own; the chunk is still written with a warning
- **Disk/write errors** — caught and displayed as error message
- **Invalid size limit** — reject with message, don't start splitting

All errors shown via message boxes or status label. No unhandled crashes.

## Output

- Files saved alongside the original: `<name>_part1.pdf`, `<name>_part2.pdf`, ...
- Existing files with the same name are overwritten
- Original file is not modified
