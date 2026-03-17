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
        self.root.after(0, self.progress_var.set, fraction)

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
