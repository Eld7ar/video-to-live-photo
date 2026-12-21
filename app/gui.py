"""Tkinter desktop interface for Video to Live Photo."""
from __future__ import annotations

import os
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .live_photo import convert
from .video_info import ToolError, probe_video, summary


class App(tk.Tk):
    """Small, local-first desktop UI for creating Live Photo assets."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Video to Live Photo")
        self.geometry("760x700")
        self.minsize(680, 620)
        self.configure(bg="#eef2f7")
        self.selected_path: Path | None = None
        self.output_dir = Path(__file__).resolve().parents[1] / "output"
        self._last_result: dict | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("App.TFrame", background="#eef2f7")
        style.configure("Card.TLabelframe", background="#ffffff", bordercolor="#d8e0ea")
        style.configure("Card.TLabelframe.Label", background="#ffffff", foreground="#263548",
                        font=("Segoe UI", 10, "bold"))
        style.configure("Title.TLabel", background="#eef2f7", foreground="#162235",
                        font=("Segoe UI", 22, "bold"))
        style.configure("Subtitle.TLabel", background="#eef2f7", foreground="#5b6878",
                        font=("Segoe UI", 10))
        style.configure("Card.TLabel", background="#ffffff", foreground="#263548")
        style.configure("Muted.TLabel", background="#ffffff", foreground="#657386",
                        font=("Segoe UI", 9))
        style.configure("Path.TLabel", background="#ffffff", foreground="#526174",
                        font=("Segoe UI", 9))
        style.configure("Status.TLabel", background="#eef2f7", foreground="#4d5c70",
                        font=("Segoe UI", 9))
        style.configure("Primary.TButton", background="#2463eb", foreground="#ffffff",
                        borderwidth=0, padding=(14, 8), font=("Segoe UI", 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#174bc1"), ("disabled", "#aab8cc")])
        style.configure("Secondary.TButton", padding=(11, 7), font=("Segoe UI", 9))
        style.configure("Summary.TLabel", background="#f5f8fc", foreground="#304258",
                        font=("Segoe UI", 9), padding=12)

        root = ttk.Frame(self, padding=(30, 24, 30, 26), style="App.TFrame")
        root.pack(fill="both", expand=True)
        root.columnconfigure(0, weight=1)

        header = ttk.Frame(root, style="App.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Video to Live Photo", style="Title.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Label(header, text="Create a linked Apple Live Photo pair locally — your video never leaves this computer.",
                  style="Subtitle.TLabel").grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Button(header, text="Help", command=self.show_help,
                   style="Secondary.TButton").grid(row=0, column=1, rowspan=2, sticky="e")

        source = ttk.LabelFrame(root, text=" 1  Source video ", padding=14, style="Card.TLabelframe")
        source.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        source.columnconfigure(1, weight=1)
        ttk.Button(source, text="Choose video…", command=self.choose_video,
                   style="Primary.TButton").grid(row=0, column=0, sticky="w")
        self.file_label = ttk.Label(source, text="No video selected", style="Muted.TLabel")
        self.file_label.grid(row=0, column=1, sticky="w", padx=(14, 0))
        self.info_label = ttk.Label(source, text="Select an MP4, MOV, or another FFmpeg-supported video to see its details.",
                                    style="Muted.TLabel", justify="left")
        self.info_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(12, 0))

        settings = ttk.LabelFrame(root, text=" 2  Conversion settings ", padding=14, style="Card.TLabelframe")
        settings.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        settings.columnconfigure(2, weight=1)
        self.start_var = tk.StringVar(value="0")
        self.duration_var = tk.StringVar(value="3")
        self.frame_var = tk.StringVar(value="")
        self.audio_var = tk.BooleanVar(value=True)
        self.heic_var = tk.BooleanVar(value=True)
        self.exact_var = tk.BooleanVar(value=False)
        self._field(settings, "Start (seconds)", self.start_var, 0)
        self._field(settings, "Length (seconds)", self.duration_var, 1)
        self._field(settings, "Cover frame (optional)", self.frame_var, 2,
                   hint="blank = middle of clip")
        ttk.Checkbutton(settings, text="Keep audio", variable=self.audio_var).grid(
            row=3, column=0, sticky="w", pady=(12, 0))
        ttk.Checkbutton(settings, text="Create HEIC cover", variable=self.heic_var).grid(
            row=3, column=1, sticky="w", pady=(12, 0))
        ttk.Checkbutton(settings, text="Exact trim (re-encode)", variable=self.exact_var).grid(
            row=4, column=0, sticky="w", pady=(8, 0))
        ttk.Label(settings, text="Slower, but frame-accurate.", style="Muted.TLabel").grid(
            row=4, column=1, sticky="w", pady=(8, 0))

        output = ttk.LabelFrame(root, text=" 3  Output ", padding=14, style="Card.TLabelframe")
        output.grid(row=3, column=0, sticky="ew", pady=(0, 12))
        output.columnconfigure(1, weight=1)
        ttk.Label(output, text="Folder", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=4, padx=(0, 12))
        self.output_dir_label = ttk.Label(output, text=str(self.output_dir), style="Path.TLabel")
        self.output_dir_label.grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Button(output, text="Choose folder…", command=self.choose_output_folder,
                   style="Secondary.TButton").grid(row=0, column=2, sticky="e", padx=(12, 0))
        ttk.Label(output, text="Name", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(10, 4), padx=(0, 12))
        self.output_name_var = tk.StringVar(value="")
        self.output_name_var.trace_add("write", lambda *_: self._update_output_preview())
        ttk.Entry(output, textvariable=self.output_name_var, width=30).grid(
            row=1, column=1, sticky="ew", pady=(10, 4))
        ttk.Label(output, text="optional; blank uses the video name", style="Muted.TLabel").grid(
            row=1, column=2, sticky="w", padx=(12, 0), pady=(10, 4))
        self.output_preview_label = ttk.Label(output, text="Choose a video to preview the output files.",
                                              style="Muted.TLabel", justify="left")
        self.output_preview_label.grid(row=2, column=0, columnspan=3, sticky="w", pady=(10, 0))

        self.progress = ttk.Progressbar(root, maximum=100, mode="determinate")
        self.progress.grid(row=4, column=0, sticky="ew", pady=(8, 6))
        self.status_label = ttk.Label(root, text="Choose a video to begin.", style="Status.TLabel")
        self.status_label.grid(row=5, column=0, sticky="w")

        summary_frame = ttk.LabelFrame(root, text=" Output summary ", padding=0, style="Card.TLabelframe")
        summary_frame.grid(row=6, column=0, sticky="ew", pady=(14, 12))
        summary_frame.columnconfigure(0, weight=1)
        self.summary_label = ttk.Label(
            summary_frame,
            text="No output yet. The finished pair, .pvt import package, and ZIP backup will be listed here.",
            style="Summary.TLabel", justify="left", anchor="w", wraplength=650,
        )
        self.summary_label.grid(row=0, column=0, sticky="ew")

        buttons = ttk.Frame(root, style="App.TFrame")
        buttons.grid(row=7, column=0, sticky="ew", pady=(4, 0))
        self.convert_button = ttk.Button(buttons, text="Convert", command=self.start_conversion,
                                         style="Primary.TButton")
        self.convert_button.pack(side="left")
        self.open_button = ttk.Button(buttons, text="Open output folder", command=self.open_output,
                                      state="disabled", style="Secondary.TButton")
        self.open_button.pack(side="left", padx=(10, 0))

    @staticmethod
    def _field(parent: ttk.LabelFrame, label: str, variable: tk.StringVar, row: int,
               hint: str = "") -> None:
        ttk.Label(parent, text=label, style="Card.TLabel").grid(
            row=row, column=0, sticky="w", pady=5, padx=(0, 10))
        ttk.Entry(parent, textvariable=variable, width=14).grid(
            row=row, column=1, sticky="w", pady=5)
        if hint:
            ttk.Label(parent, text=hint, style="Muted.TLabel").grid(
                row=row, column=2, sticky="w", padx=10)

    def choose_video(self) -> None:
        selected = filedialog.askopenfilename(
            title="Choose a video",
            filetypes=[("Video files", "*.mp4 *.mov *.m4v *.avi *.mkv *.webm"), ("All files", "*.*")],
        )
        if not selected:
            return
        path = Path(selected)
        try:
            info = summary(probe_video(path))
        except (ToolError, ValueError, OSError) as exc:
            messagebox.showerror("Invalid video", str(exc))
            return
        self.selected_path = path
        self.file_label.configure(text=path.name)
        self.info_label.configure(text=(
            f"Duration: {info['duration']:.2f}s    •    Resolution: {info['width']}×{info['height']}\n"
            f"Video: {info['video_codec']}    •    Audio: {info['audio_codec'] or 'none'}"
        ))
        self.status_label.configure(text="Ready to convert.")
        self._update_output_preview()

    def choose_output_folder(self) -> None:
        selected = filedialog.askdirectory(title="Choose output folder", initialdir=str(self.output_dir))
        if not selected:
            return
        self.output_dir = Path(selected)
        self.output_dir_label.configure(text=str(self.output_dir))
        self._update_output_preview()
        if self._last_result is None:
            self.summary_label.configure(
                text=f"Ready. New files will be saved under:\n{self.output_dir}")

    def _update_output_preview(self) -> None:
        if not self.selected_path:
            self.output_preview_label.configure(text="Choose a video to preview the output files.")
            return
        requested = self.output_name_var.get().strip()
        name = Path(requested).stem if requested else self.selected_path.stem
        name = name or "live_photo"
        self.output_preview_label.configure(
            text=(f"Preview: {self.output_dir / name}\n"
                  f"Creates {name}.HEIC + {name}.MOV, plus {name}.pvt and {name}.zip")
        )

    def start_conversion(self) -> None:
        if not self.selected_path:
            messagebox.showwarning("Choose a video", "Choose a video file first.")
            return
        try:
            start = float(self.start_var.get())
            clip_duration = float(self.duration_var.get())
            frame = self.frame_var.get().strip()
            frame_time = float(frame) if frame else None
        except ValueError:
            messagebox.showerror("Invalid settings", "Start, length, and cover frame must be numbers.")
            return
        input_path = self.selected_path
        output_dir = self.output_dir
        output_name = self.output_name_var.get().strip() or None
        keep_audio = self.audio_var.get()
        heic = self.heic_var.get()
        exact = self.exact_var.get()
        self.convert_button.configure(state="disabled")
        self.open_button.configure(state="disabled")
        self.progress.configure(value=0)
        self.status_label.configure(text="Starting conversion…")
        threading.Thread(
            target=self._convert_worker,
            args=(input_path, output_dir, output_name, start, clip_duration, frame_time,
                  keep_audio, heic, exact),
            daemon=True,
        ).start()

    def _convert_worker(self, input_path: Path, output_dir: Path, output_name: str | None,
                        start: float, clip_duration: float, frame_time: float | None,
                        keep_audio: bool, heic: bool, exact: bool) -> None:
        try:
            result = convert(
                input_path, output_dir, start=start, clip_duration=clip_duration,
                frame_time=frame_time, keep_audio=keep_audio, heic=heic,
                exact=exact, output_name=output_name, progress=self._progress,
            )
        except Exception as exc:  # show all conversion errors in the UI
            self.after(0, self._failed, str(exc))
            return
        self.after(0, self._finished, result)

    def _progress(self, value: int, message: str) -> None:
        self.after(0, lambda: (self.progress.configure(value=value), self.status_label.configure(text=message)))

    def _failed(self, message: str) -> None:
        self.convert_button.configure(state="normal")
        self.status_label.configure(text="Conversion failed — check the message for details.")
        messagebox.showerror("Conversion failed", message)

    def _finished(self, result: dict) -> None:
        self._last_result = result
        self.convert_button.configure(state="normal")
        self.open_button.configure(state="normal")
        self.progress.configure(value=100)
        self.status_label.configure(text="Conversion complete.")
        self.summary_label.configure(
            text=(f"Saved to: {result['directory']}\n"
                  f"Live Photo pair: {result['image'].name} + {result['movie'].name}\n"
                  f"Import package: {result['pvt'].name}\n"
                  f"ZIP backup: {result['zip'].name}"),
        )
        messagebox.showinfo(
            "Conversion complete",
            f"Created:\n{result['image'].name}\n{result['movie'].name}\n\n"
            f"Apple package:\n{result['pvt']}\n\nZIP:\n{result['zip']}",
        )

    def show_help(self) -> None:
        messagebox.showinfo(
            "Import help",
            "The .pvt file is an Apple-style import package containing the paired still image and MOV. "
            "For iPhone Photos, transfer/share the .pvt package itself (AirDrop, Files, or your preferred transfer app) "
            "rather than sending the two files separately.\n\n"
            "After import, Photos may show the Live Photo in Recently Added. The original package may remain in "
            "Files > Downloads or in the transfer app's folder; exact behavior varies by iOS version and import app. "
            "The ZIP is a backup and is not the preferred import format.",
        )

    def open_output(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(self.output_dir) if os.name == "nt" else subprocess.Popen(["xdg-open", str(self.output_dir)])


def run() -> None:
    App().mainloop()
