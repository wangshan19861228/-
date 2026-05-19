import tkinter as tk
from tkinter import ttk, messagebox
import json
import math
import os
import random
import struct
import tempfile
import time
import wave
import winsound

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

DEFAULT_CONFIG = {
    "focus": 25 * 60,
    "short_break": 5 * 60,
    "long_break": 15 * 60,
    "topmost": True,
    "music": True,
}

MODE_COLORS = {
    "focus":       ("#e74c3c", "#c0392b"),
    "short_break": ("#2ecc71", "#27ae60"),
    "long_break":  ("#3498db", "#2980b9"),
}

MODE_LABELS = {"focus": "专注", "short_break": "短休", "long_break": "长休"}

BASE_WIDTH = 380
BASE_HEIGHT = 520
MIN_WIDTH = 300
MIN_HEIGHT = 400

# audio constants
SAMPLE_RATE = 22050
LOOP_DURATION = 8  # seconds per loop


def load_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        return {k: cfg.get(k, DEFAULT_CONFIG[k]) for k in DEFAULT_CONFIG}
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(DEFAULT_CONFIG)


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def generate_focus_audio(filepath):
    """Generate brown noise + alpha binaural beats WAV file."""
    n_samples = LOOP_DURATION * SAMPLE_RATE
    left_acc = 0.0
    right_acc = 0.0

    with wave.open(filepath, "w") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)

        for i in range(n_samples):
            t = i / SAMPLE_RATE

            # brown noise via leaky integrator
            left_acc = left_acc * 0.98 + (random.random() * 2 - 1) * 0.015
            right_acc = right_acc * 0.98 + (random.random() * 2 - 1) * 0.015

            # alpha binaural beat: 200 Hz left, 210 Hz right → 10 Hz beat
            left_tone = math.sin(2 * math.pi * 200 * t) * 0.12
            right_tone = math.sin(2 * math.pi * 210 * t) * 0.12

            left = max(-1.0, min(1.0, left_acc * 0.4 + left_tone))
            right = max(-1.0, min(1.0, right_acc * 0.4 + right_tone))

            wav.writeframes(struct.pack("<hh",
                int(left * 32767), int(right * 32767)))


class PomodoroTimer:
    def __init__(self):
        self.config = load_config()
        self.mode = "focus"
        self.seconds_left = self.config[self.mode]
        self.total_seconds = self.seconds_left
        self.running = False
        self.pomodoro_count = 0
        self.start_timestamp = None
        self.after_id = None
        self.topmost = self.config.get("topmost", True)
        self.music_enabled = self.config.get("music", True)
        self.music_playing = False
        self.music_file = None

        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.minsize(MIN_WIDTH, MIN_HEIGHT)
        self.root.geometry(f"{BASE_WIDTH}x{BASE_HEIGHT}")
        self.root.attributes("-topmost", self.topmost)
        self.root.configure(bg="#1a1a2e")

        # center window
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - BASE_WIDTH) // 2
        y = (sh - BASE_HEIGHT) // 2
        self.root.geometry(f"{BASE_WIDTH}x{BASE_HEIGHT}+{x}+{y}")

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Configure>", self.on_resize)

        self.setup_ui()
        self.update_display()
        if self.music_enabled and self.mode == "focus":
            self.start_music()
        self.root.mainloop()

    # ─── UI setup ──────────────────────────────────────────────

    def setup_ui(self):
        bg = "#1a1a2e"
        fg = "#eeeeee"

        # title bar (title + pin button)
        title_frame = tk.Frame(self.root, bg=bg)
        title_frame.pack(fill="x", padx=12, pady=(14, 4))

        tk.Label(title_frame, text="🍅 番茄钟", font=("Microsoft YaHei", 18, "bold"),
                 bg=bg, fg=fg).pack(side="left")

        self.pin_btn = tk.Button(title_frame, text="", font=("Microsoft YaHei", 9),
                                 width=3, relief="flat", command=self.toggle_topmost)
        self.pin_btn.pack(side="right")
        self._update_pin_button()

        # mode buttons
        mode_frame = tk.Frame(self.root, bg=bg)
        mode_frame.pack(pady=(0, 4))
        self.mode_btns = {}
        for key in ("focus", "short_break", "long_break"):
            btn = tk.Button(mode_frame, text=MODE_LABELS[key], font=("Microsoft YaHei", 11),
                            width=8, relief="flat",
                            command=lambda k=key: self.switch_mode(k))
            btn.pack(side="left", padx=4)
            self.mode_btns[key] = btn

        # canvas progress ring (expands to fill space)
        self.canvas = tk.Canvas(self.root, bg=bg, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=20, pady=(0, 0))

        # status label
        self.status_label = tk.Label(self.root, text="准备就绪", font=("Microsoft YaHei", 12),
                                     bg=bg, fg="#888888")
        self.status_label.pack(pady=(2, 0))

        # control buttons
        ctrl_frame = tk.Frame(self.root, bg=bg)
        ctrl_frame.pack(pady=(6, 4))
        self.start_btn = tk.Button(ctrl_frame, text="▶ 开始", font=("Microsoft YaHei", 12),
                                   width=8, relief="flat", command=self.start)
        self.start_btn.pack(side="left", padx=4)
        self.pause_btn = tk.Button(ctrl_frame, text="⏸ 暂停", font=("Microsoft YaHei", 12),
                                   width=8, relief="flat", command=self.pause, state="disabled")
        self.pause_btn.pack(side="left", padx=4)
        self.reset_btn = tk.Button(ctrl_frame, text="↺ 重置", font=("Microsoft YaHei", 12),
                                   width=8, relief="flat", command=self.reset)
        self.reset_btn.pack(side="left", padx=4)

        # pomodoro counter
        self.count_label = tk.Label(self.root, text="🍅 × 0 已完成", font=("Microsoft YaHei", 11),
                                    bg=bg, fg="#aaaaaa")
        self.count_label.pack(pady=(2, 0))

        # bottom toolbar: music + settings
        tb = tk.Frame(self.root, bg=bg)
        tb.pack(pady=(2, 10))
        self.music_btn = tk.Button(tb, text="", font=("Microsoft YaHei", 10),
                                   width=4, relief="flat", command=self.toggle_music)
        self.music_btn.pack(side="left", padx=4)
        self._update_music_button()
        tk.Button(tb, text="⚙ 设置", font=("Microsoft YaHei", 10),
                  relief="flat", command=self.open_settings).pack(side="left", padx=4)

        self.apply_button_colors()

    def _update_pin_button(self):
        if self.topmost:
            self.pin_btn.configure(text="📌", bg="#e74c3c", fg="white",
                                   activebackground="#c0392b", activeforeground="white")
        else:
            self.pin_btn.configure(text="📌", bg="#2a2a4e", fg="#666666",
                                   activebackground="#3a3a5e", activeforeground="#888888")

    def toggle_topmost(self):
        self.topmost = not self.topmost
        self.root.attributes("-topmost", self.topmost)
        self.config["topmost"] = self.topmost
        save_config(self.config)
        self._update_pin_button()

    def _update_music_button(self):
        if self.music_enabled:
            self.music_btn.configure(text="🎵", bg="#3498db", fg="white",
                                     activebackground="#2980b9", activeforeground="white")
        else:
            self.music_btn.configure(text="🎵", bg="#2a2a4e", fg="#666666",
                                     activebackground="#3a3a5e", activeforeground="#888888")

    # ─── music ─────────────────────────────────────────────────

    def _ensure_music_file(self):
        if self.music_file is None or not os.path.exists(self.music_file):
            self.music_file = os.path.join(tempfile.gettempdir(), "pomodoro_focus.wav")
            if not os.path.exists(self.music_file):
                generate_focus_audio(self.music_file)

    def start_music(self):
        if not self.music_enabled:
            return
        self._ensure_music_file()
        winsound.PlaySound(self.music_file, winsound.SND_LOOP | winsound.SND_ASYNC)
        self.music_playing = True

    def stop_music(self):
        winsound.PlaySound(None, winsound.SND_ASYNC)
        self.music_playing = False

    def toggle_music(self):
        self.music_enabled = not self.music_enabled
        self.config["music"] = self.music_enabled
        save_config(self.config)
        self._update_music_button()

        if self.music_enabled:
            if self.mode == "focus" and self.running:
                self.start_music()
        else:
            self.stop_music()

    # ─── responsive layout ─────────────────────────────────────

    def on_resize(self, event):
        if event.widget != self.root:
            return
        self.update_display()

    def _get_canvas_pixels(self):
        self.root.update_idletasks()
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w < 20 or h < 20:
            return 240, 240
        return w, h

    # ─── drawing ───────────────────────────────────────────────

    def draw_ring(self, fraction):
        self.canvas.delete("all")
        w, h = self._get_canvas_pixels()
        cx, cy = w // 2, h // 2

        base_ring = 95
        base_canvas = 240
        scale = min(w, h) / base_canvas
        r = int(base_ring * scale)
        width = max(6, int(12 * scale))

        bg_color = "#2a2a4e"
        main_color, _ = MODE_COLORS[self.mode]

        self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                outline=bg_color, width=width)

        if fraction > 0.001:
            start_angle = 90
            extent = -fraction * 360
            self.canvas.create_arc(cx - r, cy - r, cx + r, cy + r,
                                   start=start_angle, extent=extent,
                                   outline=main_color, width=width, style="arc")

        font_size = max(18, int(42 * scale))
        time_str = self.format_time(self.seconds_left)
        main_color, _ = MODE_COLORS[self.mode]
        text_color = main_color if self.running else "#cccccc"
        self.canvas.create_text(cx, cy, text=time_str,
                                font=("Consolas", font_size, "bold"),
                                fill=text_color)

    # ─── timer logic ───────────────────────────────────────────

    def start(self):
        if self.seconds_left <= 0:
            self.reset()
        self.running = True
        self.start_timestamp = time.time()
        self.start_seconds_snapshot = self.seconds_left
        self.start_btn.configure(state="disabled")
        self.pause_btn.configure(state="normal")
        self.status_label.configure(text="进行中...")
        self.root.title(f"番茄钟 - {self.format_time(self.seconds_left)}")
        if self.music_enabled and self.mode == "focus" and not self.music_playing:
            self.start_music()
        self.tick()

    def pause(self):
        self.running = False
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.status_label.configure(text="已暂停")
        self.root.title("番茄钟 - 已暂停")
        self.update_display()

    def reset(self):
        self.running = False
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.seconds_left = self.config[self.mode]
        self.total_seconds = self.seconds_left
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.status_label.configure(text="准备就绪")
        self.root.title("番茄钟")
        self.update_display()

    def tick(self):
        if not self.running:
            return
        elapsed = time.time() - self.start_timestamp
        remaining = self.start_seconds_snapshot - int(elapsed)
        if remaining < 0:
            remaining = 0
        self.seconds_left = remaining
        self.update_display()
        self.root.title(f"番茄钟 - {self.format_time(self.seconds_left)}")

        if self.seconds_left <= 0:
            self.running = False
            self.on_complete()
            return

        drift = elapsed % 1
        delay = max(50, int(1000 * (1.0 - drift)))
        self.after_id = self.root.after(delay, self.tick)

    def on_complete(self):
        self.status_label.configure(text="时间到！")
        self.root.title("番茄钟 - 时间到！")
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.update_display()

        for _ in range(3):
            winsound.Beep(800, 200)
            time.sleep(0.1)
            winsound.Beep(1000, 300)
            time.sleep(0.1)

        mode_name = MODE_LABELS[self.mode]
        if self.mode == "focus":
            self.pomodoro_count += 1
            self.update_count_label()
            self.stop_music()
            if self.pomodoro_count % 4 == 0:
                self.switch_mode("long_break", silent=True)
            else:
                self.switch_mode("short_break", silent=True)
        else:
            self.switch_mode("focus", silent=True)

        messagebox.showinfo("番茄钟", f"「{mode_name}」时间到！")

    # ─── mode switching ────────────────────────────────────────

    def switch_mode(self, mode, silent=False):
        was_running = self.running
        if self.running:
            self.running = False
            if self.after_id is not None:
                self.root.after_cancel(self.after_id)
                self.after_id = None
        self.mode = mode
        self.seconds_left = self.config[mode]
        self.total_seconds = self.seconds_left
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.update_display()
        self.apply_button_colors()
        mode_name = MODE_LABELS[mode]
        self.status_label.configure(
            text=f"「{mode_name}」- 准备就绪" if not silent else f"「{mode_name}」- 自动切换")
        self.root.title(f"番茄钟 - {mode_name}")

        # music: play during focus, stop during breaks
        if mode == "focus":
            if self.music_enabled and not self.music_playing:
                self.start_music()
        else:
            self.stop_music()

        if was_running and silent:
            self.start()

    # ─── display updates ───────────────────────────────────────

    def update_display(self):
        fraction = 0.0
        if self.total_seconds > 0:
            fraction = max(0.0, self.seconds_left / self.total_seconds)
        self.draw_ring(fraction)

    def apply_button_colors(self):
        main, dark = MODE_COLORS[self.mode]

        for key, btn in self.mode_btns.items():
            if key == self.mode:
                btn.configure(bg=main, fg="white", activebackground=dark, activeforeground="white")
            else:
                btn.configure(bg="#2a2a4e", fg="#888888", activebackground="#3a3a5e",
                              activeforeground="#aaaaaa")

        for btn in (self.start_btn, self.pause_btn, self.reset_btn):
            btn.configure(bg=main, fg="white", activebackground=dark, activeforeground="white")

    def update_count_label(self):
        self.count_label.configure(text=f"🍅 × {self.pomodoro_count} 已完成")

    @staticmethod
    def format_time(total_seconds):
        m = total_seconds // 60
        s = total_seconds % 60
        return f"{m:02d}:{s:02d}"

    # ─── settings window ───────────────────────────────────────

    def open_settings(self):
        was_running = self.running
        if was_running:
            self.pause()

        dlg = tk.Toplevel(self.root)
        dlg.title("设置")
        dlg.geometry("300x260")
        dlg.resizable(False, False)
        dlg.configure(bg="#1e1e3a")
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.update_idletasks()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        dw, dh = 300, 260
        dlg.geometry(f"{dw}x{dh}+{px + (pw - dw)//2}+{py + (ph - dh)//2}")

        fg = "#eeeeee"
        bg = "#1e1e3a"
        entry_bg = "#2a2a4e"

        entries = {}
        fields = [
            ("focus",       "专注时长 (分钟)", self.config["focus"] // 60),
            ("short_break", "短休时长 (分钟)", self.config["short_break"] // 60),
            ("long_break",  "长休时长 (分钟)", self.config["long_break"] // 60),
        ]

        for key, label_text, val in fields:
            rf = tk.Frame(dlg, bg=bg)
            rf.pack(pady=(10, 0), padx=20, fill="x")
            tk.Label(rf, text=label_text, font=("Microsoft YaHei", 11),
                     bg=bg, fg=fg).pack(side="left")
            var = tk.StringVar(value=str(val))
            ent = tk.Entry(rf, textvariable=var, width=6, font=("Consolas", 13),
                           bg=entry_bg, fg=fg, insertbackground=fg,
                           relief="flat", justify="center")
            ent.pack(side="right")
            entries[key] = var

        def save():
            try:
                cfg = {}
                for key, var in entries.items():
                    mins = int(var.get())
                    if mins < 1 or mins > 120:
                        raise ValueError(f"{MODE_LABELS[key]} 请输入1-120之间的数字")
                    cfg[key] = mins * 60
                self.config.update(cfg)
                save_config(self.config)
                if not was_running:
                    self.seconds_left = self.config[self.mode]
                    self.total_seconds = self.seconds_left
                    self.update_display()
                dlg.destroy()
            except ValueError as e:
                messagebox.showwarning("输入错误", str(e), parent=dlg)

        btn_frame = tk.Frame(dlg, bg=bg)
        btn_frame.pack(pady=(16, 0))
        tk.Button(btn_frame, text="保存", font=("Microsoft YaHei", 11),
                  width=8, relief="flat", bg="#2ecc71", fg="white",
                  activebackground="#27ae60", command=save).pack(side="left", padx=4)
        tk.Button(btn_frame, text="取消", font=("Microsoft YaHei", 11),
                  width=8, relief="flat", bg="#555555", fg="white",
                  activebackground="#444444", command=dlg.destroy).pack(side="left", padx=4)

        dlg.protocol("WM_DELETE_WINDOW", dlg.destroy)
        dlg.wait_window(dlg)

        if was_running:
            self.start()

    # ─── window close ──────────────────────────────────────────

    def on_close(self):
        if self.running:
            ok = messagebox.askyesno("番茄钟", "计时器正在运行，确定要退出吗？")
            if not ok:
                return
        self.stop_music()
        self.root.destroy()


if __name__ == "__main__":
    PomodoroTimer()
