# -*- coding: utf-8 -*-
"""视频处理小工具：导出音轨 + 提取文字 + 翻译 + 外挂字幕。

双击本文件运行（或 python 视频处理工具.py）。
流程：选视频 → 导出音轨（可选）→ 转写（可选）→ 翻译（可选）→ 生成 .srt
"""
import json
import queue
import subprocess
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
DEVICES = [("自动", "auto"), ("显卡 CUDA", "cuda"), ("CPU", "cpu")]
AUDIO_FMTS = [("不导出", ""), ("M4A (AAC)", "m4a"), ("MP3", "mp3"), ("WAV 16k", "wav")]
VIDEO_TYPES = [("视频/音频", "*.mp4 *.mkv *.avi *.mov *.ts *.flv *.webm *.m2ts "
                          "*.wav *.mp3 *.m4a *.flac *.aac *.ogg")]


def has_cuda():
    try:
        r = subprocess.run(["nvidia-smi"], capture_output=True, timeout=8)
        return r.returncode == 0
    except Exception:
        return False


def export_audio(src: Path, fmt: str, outdir: Path, on_log):
    """导出音轨。m4a 先尝试无损 copy，失败再转 AAC。"""
    outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / (src.stem + "." + fmt)
    if fmt == "wav":
        cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
               "-f", "wav", str(out)]
    elif fmt == "mp3":
        cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-acodec", "libmp3lame",
               "-ab", "192k", str(out)]
    else:  # m4a
        cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-acodec", "copy", str(out)]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0 and fmt == "m4a":
        on_log("无损复制失败，改为 AAC 192k 重编码…")
        cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-acodec", "aac",
               "-ab", "192k", str(out)]
        p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", "replace")[-300:]
        raise RuntimeError("ffmpeg 导出音轨失败：" + err)
    on_log("音轨已导出：" + str(out))
    return out


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("视频处理工具 · 音轨 + 字幕")
        self.geometry("820x700")
        self.q = queue.Queue()
        self.worker = None
        self.out_dir = None
        self._build()
        self.after(120, self._poll)

    # ---------- 界面 ----------
    def _build(self):
        p = {"padx": 8, "pady": 4}

        # ① 选视频
        f1 = ttk.LabelFrame(self, text="① 选择视频（可多选）")
        f1.pack(fill="x", **p)
        self.path = tk.StringVar()
        ttk.Entry(f1, textvariable=self.path, width=72).pack(side="left", **p)
        ttk.Button(f1, text="选择文件…", command=self.choose).pack(side="left", **p)

        # ② 导出音轨
        f2 = ttk.LabelFrame(self, text="② 导出音轨（可选）")
        f2.pack(fill="x", **p)
        self.do_audio = tk.BooleanVar(value=True)
        ttk.Checkbutton(f2, text="导出音轨", variable=self.do_audio).grid(
            row=0, column=0, sticky="w", **p)
        ttk.Label(f2, text="格式").grid(row=0, column=1, sticky="w", **p)
        self.fmt = ttk.Combobox(f2, values=[n for n, _ in AUDIO_FMTS],
                                width=12, state="readonly")
        self.fmt.current(1)
        self.fmt.grid(row=0, column=2, sticky="w", **p)
        ttk.Label(f2, text="输出目录").grid(row=1, column=0, sticky="w", **p)
        self.audio_dir = tk.StringVar()
        ttk.Entry(f2, textvariable=self.audio_dir, width=52).grid(
            row=1, column=1, columnspan=2, sticky="w", **p)
        ttk.Button(f2, text="浏览…", command=self.choose_audio_dir).grid(
            row=1, column=3, sticky="w", **p)
        ttk.Label(f2, text="（留空 = 和视频同目录）", foreground="#888").grid(
            row=1, column=4, sticky="w", **p)

        # ③ 提取文字
        f3 = ttk.LabelFrame(self, text="③ 提取文字（语音转写，可选）")
        f3.pack(fill="x", **p)
        self.do_asr = tk.BooleanVar(value=True)
        ttk.Checkbutton(f3, text="转写", variable=self.do_asr).grid(
            row=0, column=0, sticky="w", **p)
        ttk.Label(f3, text="语言").grid(row=0, column=1, sticky="w", **p)
        self.lang = ttk.Combobox(f3, values=[n for n, _ in LANGS],
                                 width=8, state="readonly")
        self.lang.current(0)
        self.lang.grid(row=0, column=2, sticky="w", **p)
        ttk.Label(f3, text="模型").grid(row=0, column=3, sticky="w", **p)
        self.model = ttk.Combobox(f3, values=MODELS, width=16, state="readonly")
        self.model.current(1)  # 默认 large-v3（质量优先）
        self.model.grid(row=0, column=4, sticky="w", **p)
        ttk.Label(f3, text="设备").grid(row=1, column=1, sticky="w", **p)
        self.device = ttk.Combobox(f3, values=[n for n, _ in DEVICES],
                                   width=12, state="readonly")
        self.device.current(0)
        self.device.grid(row=1, column=2, sticky="w", **p)
        ttk.Label(f3, text="预设").grid(row=2, column=0, sticky="w", **p)
        self.preset = ttk.Combobox(
            f3, values=["自定义", "标准（快）", "高质量（慢）"],
            width=14, state="readonly")
        self.preset.current(0)
        self.preset.bind("<<ComboboxSelected>>", lambda e: self.apply_preset())
        self.preset.grid(row=2, column=1, sticky="w", **p)
        ttk.Label(f3, text="beam").grid(row=2, column=2, sticky="w", **p)
        self.beam = ttk.Spinbox(f3, from_=1, to=20, width=4)
        self.beam.set(5)
        self.beam.grid(row=2, column=3, sticky="w", **p)
        self.vad = tk.BooleanVar(value=True)
        ttk.Checkbutton(f3, text="VAD 降噪", variable=self.vad).grid(
            row=2, column=4, sticky="w", **p)

        # ④ 翻译
        f4 = ttk.LabelFrame(self, text="④ 翻译（可选）")
        f4.pack(fill="x", **p)
        self.do_tr = tk.BooleanVar(value=True)
        ttk.Checkbutton(f4, text="翻译", variable=self.do_tr).grid(
            row=0, column=0, sticky="w", **p)
        ttk.Label(f4, text="引擎").grid(row=0, column=1, sticky="w", **p)
        self.prov = ttk.Combobox(f4, values=["qwen", "deepseek"],
                                 width=10, state="readonly")
        self.prov.current(0)
        self.prov.grid(row=0, column=2, sticky="w", **p)
        self.bi = tk.BooleanVar(value=False)
        ttk.Checkbutton(f4, text="双语字幕（中文+原文）",
                        variable=self.bi).grid(row=0, column=3, columnspan=2,
                                               sticky="w", **p)

        # ⑤ 开始
        f5 = ttk.LabelFrame(self, text="⑤ 开始")
        f5.pack(fill="x", **p)
        self.btn = ttk.Button(f5, text="开始处理", command=self.start)
        self.btn.pack(side="left", **p)
        self.open_btn = ttk.Button(f5, text="打开输出目录", command=self.open_dir,
                                   state="disabled")
        self.open_btn.pack(side="left", **p)
        self.resume = tk.BooleanVar(value=True)
        ttk.Checkbutton(f5, text="断点续跑（跳过已完成）",
                        variable=self.resume).pack(side="left", **p)

        bar = ttk.LabelFrame(self, text="进度")
        bar.pack(fill="x", **p)
        self.stage = tk.StringVar(value="就绪")
        ttk.Label(bar, textvariable=self.stage, anchor="w").pack(fill="x", **p)
        self.bar = ttk.Progressbar(bar, maximum=100, mode="determinate")
        self.bar.pack(fill="x", **p)

        log = ttk.LabelFrame(self, text="日志")
        log.pack(fill="both", expand=True, **p)
        self.txt = scrolledtext.ScrolledText(log, height=14, wrap="word")
        self.txt.pack(fill="both", expand=True, padx=4, pady=4)

    # ---------- 交互 ----------
    def choose(self):
        fs = filedialog.askopenfilenames(title="选择视频（可多选）",
                                         filetypes=VIDEO_TYPES)
        if fs:
            self.path.set("；".join(fs))
            if not self.audio_dir.get().strip():
                self.audio_dir.set(str(Path(fs[0]).parent))

    def choose_audio_dir(self):
        d = filedialog.askdirectory(title="音轨输出目录")
        if d:
            self.audio_dir.set(d)

    def apply_preset(self):
        p = self.preset.get()
        if "高质量" in p:
            self.model.set("large-v3")
            self.beam.set(10)
            self.bi.set(True)
            self.vad.set(False)
        elif "标准" in p:
            self.model.set("large-v3-turbo")
            self.beam.set(5)
            self.bi.set(False)
            self.vad.set(True)

    def open_dir(self):
        if self.out_dir:
            import os
            os.startfile(str(self.out_dir))

    def log(self, m):
        self.txt.insert("end", str(m) + "\n")
        self.txt.see("end")

    def start(self):
        if self.worker and self.worker.is_alive():
            return
        files = [x for x in self.path.get().split("；") if x.strip()]
        files = [x for x in files if Path(x).exists()]
        if not files:
            messagebox.showwarning("提示", "先选择视频文件")
            return
        if not (self.do_audio.get() or self.do_asr.get() or self.do_tr.get()):
            messagebox.showwarning("提示", "至少勾选一步（导出音轨/转写/翻译）")
            return
        self.btn.config(state="disabled")
        self.open_btn.config(state="disabled")
        self.bar["value"] = 0
        self.stage.set("准备中…")
        self.txt.delete("1.0", "end")
        self.worker = threading.Thread(target=self._work, args=(files,), daemon=True)
        self.worker.start()

    # ---------- 后台 ----------
    def _work(self, files):
        try:
            self._total = len(files)
            fmt = dict(AUDIO_FMTS)[self.fmt.get()]
            outdir = Path(self.audio_dir.get().strip()) if self.audio_dir.get().strip() \
                else Path(files[0]).parent
            total = len(files)
            dev = self.device.get()
            if dev == "auto":
                dev = "cuda" if has_cuda() else "cpu"
                self.q.put(("log", "设备：" + ("显卡 CUDA" if dev == "cuda" else "CPU")))
            compute = "int8_float16" if dev == "cuda" else "int8"

            for idx, src in enumerate(files):
                src = Path(src)
                self.q.put(("stage", f"[{idx+1}/{total}] {src.name}"))
                self.q.put(("log", f"\n===== {src.name} ====="))
                audio = None
                try:
                    # ② 导出音轨
                    if fmt:
                        target = outdir / (src.stem + "." + fmt)
                        if self.resume.get() and target.exists() and target.stat().st_size > 0:
                            self.q.put(("log", "音轨已存在，跳过：" + str(target)))
                            audio = target
                        else:
                            audio = export_audio(src, fmt, outdir,
                                                 lambda m: self.q.put(("log", m)))
                    # ③ 转写
                    seg_file = src.with_suffix(".segments.json")
                    if self.do_asr.get():
                        if self.resume.get() and seg_file.exists() and seg_file.stat().st_size > 10:
                            self.q.put(("log", "已有转写结果，跳过：" + str(seg_file)))
                        else:
                            asr_src = src
                            # 导出的是 wav 就直接拿来转写，省一次提取
                            if audio and fmt == "wav":
                                asr_src = audio
                            def p1(pp, m, _i=idx):
                                self.q.put(("p1", _i, pp))
                                self.q.put(("stage", f"[{_i+1}/{total}] {m}"))
                            seg_file = asr.run(
                                asr_src, model=self.model.get(),
                                lang=dict(LANGS)[self.lang.get()],
                                out=str(seg_file), device=dev, compute_type=compute,
                                beam_size=int(self.beam.get()),
                                vad_filter=self.vad.get(),
                                on_progress=p1,
                                on_log=lambda m: self.q.put(("log", m)))
                    # ④ 翻译
                    if self.do_tr.get():
                        if not Path(seg_file).exists():
                            self.q.put(("log", "跳过翻译（没有转写结果）"))
                            continue
                        if not translate_srt.CFG.exists():
                            self.q.put(("log", "⚠️ 缺 config.json，跳过翻译（先跑 0_装环境.bat 并填 key）"))
                            continue
                        cfg = translate_srt.load_cfg()
                        cfg["provider"] = self.prov.get()
                        items = [s for s in
                                 json.loads(Path(seg_file).read_text(encoding="utf-8"))
                                 if s.get("text")]
                        self.q.put(("log", f"共 {len(items)} 句，开始翻译（{cfg['model']}）..."))

                        def p2(pp, m, _i=idx):
                            self.q.put(("p2", _i, pp))
                            self.q.put(("stage", f"[{_i+1}/{total}] {m}"))
                        tr = translate_srt.translate_all(
                            cfg, items, 30, on_progress=p2,
                            cache_path=str(seg_file.with_suffix(".tr.json")))
                        out = Path(seg_file).with_suffix(".srt")
                        translate_srt.write_srt(items, tr, out, self.bi.get())
                        self.q.put(("log", "字幕已生成：" + str(out)))
                    self.q.put(("file_done", idx))
                except Exception as e:  # noqa: BLE001
                    self.q.put(("log", "❌ 处理失败：" + str(e)))
                    self.q.put(("file_done", idx))

            self.q.put(("done", str(outdir)))
        except Exception as e:  # noqa: BLE001
            self.q.put(("error", str(e)))

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "log":
                    self.log(item[1])
                elif kind == "stage":
                    self.stage.set(item[1])
                elif kind == "p1":
                    _, i, pp = item
                    self.bar["value"] = int((i + pp * 0.7) / max(1, self._total) * 100)
                elif kind == "p2":
                    _, i, pp = item
                    self.bar["value"] = int((i + 0.7 + pp * 0.3) / max(1, self._total) * 100)
                elif kind == "file_done":
                    self.bar["value"] = int((item[1] + 1) / max(1, self._total) * 100)
                elif kind == "done":
                    self._finish(item[1])
                elif kind == "error":
                    self.btn.config(state="normal")
                    self.stage.set("出错了")
                    self.log("❌ " + item[1])
                    messagebox.showerror("出错", item[1])
        except queue.Empty:
            pass
        self.after(120, self._poll)

    _total = 1

    def _finish(self, outdir):
        self.stage.set("全部完成 ✅")
        self.bar["value"] = 100
        self.btn.config(state="normal")
        self.open_btn.config(state="normal")
        self.out_dir = Path(outdir)
        self.log("\n全部完成，输出目录：" + outdir)
        messagebox.showinfo("完成", "处理完成！\n输出目录：\n" + outdir)


if __name__ == "__main__":
    App().mainloop()
