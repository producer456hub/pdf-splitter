# main.py
import tkinter as tk
from gui import PdfSplitterApp


def main():
    root = tk.Tk()
    PdfSplitterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
