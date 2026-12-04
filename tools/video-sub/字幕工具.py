# -*- coding: utf-8 -*-
"""视频转中文字幕 —— 带进度小界面。

双击本文件（或 python 字幕工具.py）打开。
"""
import json
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asr          # noqa: E402
import translate_srt  # noqa: E402

LANGS = [("韩语", "ko"), ("日语", "ja"), ("中文", "zh"), ("英语", "en")]
MODELS = ["large-v3-turbo", "large-v3", "medium", "small"]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("视频转中文字幕")
        self.geometry("780x640")
        self.q = queue.Queue()
        self.worker = None
        self.out_srt = None
        self._build()
        self.after(120, self._poll)

    # ---------- 界面 ----------
    def _build(self):
        p = {"padx": 8, "pady": 4}

        top = ttk.LabelFrame(self, text="① 选视频")
        top.pack(fill="x", **p)
        self.path = tk.StringVar()
        ttk.Entry(top, textvariable=self.path, width=70).pack(side="left", **p)
        ttk.Button(top, text="选择文件…", command=self.choose).pack(side="left", **p)

        opt = ttk.LabelFrame(self, text="② 选项")
        opt.pack(fill="x", **p)
        ttk.Label(opt, text="语言").grid(row=0, column=0, sticky="w", **p)
        self.lang = ttk.Combobox(opt, values=[n for n, _ in LANGS],
                                 width=8, state="readonly")
        self.lang.current(0)
        self.lang.grid(row=0, column=1, sticky="w", **p)

        ttk.Label(opt, text="模型").grid(row=0, column=2, sticky="w", **p)
        self.model = ttk.Combobox(opt, values=MODELS, width=16, state="readonly")
        self.model.current(0)
        self.model.grid(row=0, column=3, sticky="w", **p)

        ttk.Label(opt, text="翻译引擎").grid(row=1, column=0, sticky="w", **p)
        self.prov = ttk.Combobox(opt, values=["qwen", "deepseek"],
                                 width=10, state="readonly")
        self.prov.current(0)
        self.prov.grid(row=1, column=1, sticky="w", **p)

        self.bi = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="双语字幕（中文+原文）",
                        variable=self.bi).grid(row=1, column=2, columnspan=2, sticky="w", **p)

        run = ttk.LabelFrame(self, text="③ 开始")
        run.pack(fill="x", **p)
        self.btn = ttk.Button(run, text="开始转字幕", command=self.start)
        self.btn.pack(side="left", **p)
        self.open_btn = ttk.Button(run, text="打开所在文件夹", command=self.open_dir,
                                   state="disabled")
        self.open_btn.pack(side="left", **p)

        bar = ttk.LabelFrame(self, text="进度")
        bar.pack(fill="x", **p)
        self.stage = tk.StringVar(value="就绪")
        ttk.Label(bar, textvariable=self.stage, anchor="w").pack(fill="x", **p)
        self.bar = ttk.Progressbar(bar, maximum=100, mode="determinate")
        self.bar.pack(fill="x", **p)

        log = ttk.LabelFrame(self, text="日志")
        log.pack(fill="both", expand=True, **p)
        self.txt = scrolledtext.ScrolledText(log, height=12, wrap="word")
        self.txt.pack(fill="both", expand=True, padx=4, pady=4)

    # ---------- 交互 ----------
    def choose(self):
        f = filedialog.askopenfilename(
            title="选择视频", filetypes=[("视频/音频", "*.mp4 *.mkv *.avi *.mov *.ts "
                                                    "*.flv *.webm *.wav *.mp3 *.m4a")])
        if f:
            self.path.set(f)

    def open_dir(self):
        if self.out_srt:
            import os
            os.startfile(str(Path(self.out_srt).parent))

    def log(self, m):
        self.txt.insert("end", str(m) + "\n")
        self.txt.see("end")

    def start(self):
        if self.worker and self.worker.is_alive():
            return
        src = self.path.get().strip()
        if not src or not Path(src).exists():
            messagebox.showwarning("提示", "先选一个视频文件")
            return
        lang = dict(LANGS)[self.lang.get()]
        self.btn.config(state="disabled")
        self.open_btn.config(state="disabled")
        self.bar["value"] = 0
        self.stage.set("准备中…")
        self.txt.delete("1.0", "end")
        self.worker = threading.Thread(target=self._work, args=(src, lang), daemon=True)
        self.worker.start()

    # ---------- 后台 ----------
    def _work(self, src, lang):
        try:
            self.q.put(("stage", "提取音轨 / 转写中…"))

            def p1(p, m):
                self.q.put(("p1", p))
                self.q.put(("stage", m))

            seg_file = asr.run(
                src, model=self.model.get(), lang=lang,
                on_progress=p1, on_log=lambda m: self.q.put(("log", m)))

            self.q.put(("p1", 1.0))
            cfg = translate_srt.load_cfg()
            cfg["provider"] = self.prov.get()
            items = [s for s in json.loads(Path(seg_file).read_text(encoding="utf-8"))
                     if s.get("text")]
            self.q.put(("log", f"共 {len(items)} 句，开始翻译（{cfg['model']}）..."))

            def p2(p, m):
                self.q.put(("p2", p))
                self.q.put(("stage", m))

            tr = translate_srt.translate_all(cfg, items, 30, on_progress=p2)
            out = Path(seg_file).with_suffix(".srt")
            translate_srt.write_srt(items, tr, out, self.bi.get())
            self.out_srt = out
            self.q.put(("done", str(out)))
        except Exception as e:  # noqa: BLE001
            self.q.put(("error", str(e)))

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.log(val)
                elif kind == "stage":
                    self.stage.set(val)
                elif kind == "p1":
                    self.bar["value"] = int(val * 50)      # 转写占前 50%
                elif kind == "p2":
                    self.bar["value"] = 50 + int(val * 50)  # 翻译占后 50%
                elif kind == "done":
                    self.stage.set("完成 ✅")
                    self.bar["value"] = 100
                    self.btn.config(state="normal")
                    self.open_btn.config(state="normal")
                    self.log("字幕生成：" + val)
                    messagebox.showinfo("完成", "字幕已生成：\n" + val)
                elif kind == "error":
                    self.btn.config(state="normal")
                    self.stage.set("出错了")
                    self.log("❌ " + val)
                    messagebox.showerror("出错", val)
        except queue.Empty:
            pass
        self.after(120, self._poll)


if __name__ == "__main__":
    App().mainloop()
