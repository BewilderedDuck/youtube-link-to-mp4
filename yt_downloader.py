#!/usr/bin/env python3
"""
Local video downloader (yt-dlp + ffmpeg) with a simple GUI.
No ads, no website, everything runs on your machine.

Setup:
    pip install -U yt-dlp
    install ffmpeg (Windows: winget install ffmpeg | Mac: brew install ffmpeg
                    | Linux: sudo apt install ffmpeg)
Run:
    python yt_downloader.py
"""
import queue
import shutil
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

try:
    import yt_dlp
except ImportError:
    yt_dlp = None

QUALITIES = {
    "Best available": None,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
    "Audio only (MP3)": "audio",
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Local Video Downloader")
        self.geometry("560x380")
        self.minsize(480, 340)
        self.q = queue.Queue()
        self.folder = tk.StringVar(value=str(Path.home() / "Downloads"))
        self.quality = tk.StringVar(value="Best available")
        self.playlist = tk.BooleanVar(value=False)
        self._build()
        self.after(100, self._poll)
        if yt_dlp is None:
            messagebox.showerror("Missing yt-dlp", "Run:  pip install -U yt-dlp")
        elif not shutil.which("ffmpeg"):
            self._log("WARNING: ffmpeg not found. Merging to MP4 and MP3 needs it.")

    def _build(self):
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)

        ttk.Label(f, text="Link:").grid(row=0, column=0, sticky="w")
        self.url = ttk.Entry(f)
        self.url.grid(row=0, column=1, columnspan=2, sticky="ew", pady=4)
        self.url.focus()
        self.url.bind("<Return>", lambda e: self.start())

        ttk.Label(f, text="Quality:").grid(row=1, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.quality, values=list(QUALITIES),
                     state="readonly", width=18).grid(row=1, column=1, sticky="w", pady=4)
        ttk.Checkbutton(f, text="Download whole playlist", variable=self.playlist
                        ).grid(row=1, column=2, sticky="e")

        ttk.Label(f, text="Save to:").grid(row=2, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.folder).grid(row=2, column=1, sticky="ew", pady=4)
        ttk.Button(f, text="Browse", command=self._browse).grid(row=2, column=2, padx=(6, 0))

        self.btn = ttk.Button(f, text="Download", command=self.start)
        self.btn.grid(row=3, column=0, columnspan=3, sticky="ew", pady=8)

        self.bar = ttk.Progressbar(f, maximum=100)
        self.bar.grid(row=4, column=0, columnspan=3, sticky="ew")
        self.status = ttk.Label(f, text="Ready")
        self.status.grid(row=5, column=0, columnspan=3, sticky="w", pady=4)

        self.logbox = tk.Text(f, height=7, state="disabled", wrap="word")
        self.logbox.grid(row=6, column=0, columnspan=3, sticky="nsew")
        f.rowconfigure(6, weight=1)

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.folder.get())
        if d:
            self.folder.set(d)

    def _log(self, msg):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def start(self):
        url = self.url.get().strip()
        if not url or yt_dlp is None:
            return
        self.btn.state(["disabled"])
        self.bar["value"] = 0
        threading.Thread(target=self._download, args=(url,), daemon=True).start()

    def _hook(self, d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            pct = d["downloaded_bytes"] / total * 100 if total else 0
            speed = d.get("_speed_str", "").strip()
            eta = d.get("_eta_str", "").strip()
            self.q.put(("progress", pct, f"{pct:.0f}%  {speed}  ETA {eta}"))
        elif d["status"] == "finished":
            self.q.put(("progress", 100, "Processing..."))

    def _download(self, url):
        choice = QUALITIES[self.quality.get()]
        opts = {
            "outtmpl": str(Path(self.folder.get()) / "%(title).150B [%(id)s].%(ext)s"),
            "noplaylist": not self.playlist.get(),
            "progress_hooks": [self._hook],
            "quiet": True,
            "no_warnings": True,
            "restrictfilenames": False,
            "windowsfilenames": True,
        }
        if choice == "audio":
            opts["format"] = "ba/b"
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                       "preferredcodec": "mp3",
                                       "preferredquality": "192"}]
        else:
            cap = f"[height<={choice}]" if choice else ""
            opts["format"] = f"bv*{cap}+ba/b{cap}"
            # prefer H.264/AAC so the MP4 plays everywhere
            opts["format_sort"] = ["res", "vcodec:h264", "acodec:m4a"]
            opts["merge_output_format"] = "mp4"
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                self.q.put(("log", "Fetching info..."))
                info = ydl.extract_info(url, download=True)
                title = info.get("title", "video")
            self.q.put(("done", f"Done: {title}"))
        except Exception as e:  # noqa: BLE001
            self.q.put(("error", str(e)))

    def _poll(self):
        try:
            while True:
                kind, *rest = self.q.get_nowait()
                if kind == "progress":
                    self.bar["value"] = rest[0]
                    self.status.config(text=rest[1])
                elif kind == "log":
                    self._log(rest[0])
                elif kind == "done":
                    self.bar["value"] = 100
                    self.status.config(text="Finished")
                    self._log(rest[0])
                    self.btn.state(["!disabled"])
                elif kind == "error":
                    self.status.config(text="Error")
                    self._log("ERROR: " + rest[0])
                    self.btn.state(["!disabled"])
        except queue.Empty:
            pass
        self.after(100, self._poll)


if __name__ == "__main__":
    App().mainloop()
