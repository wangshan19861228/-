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
    "music_profile": 0,  # 0=brown, 1=chords, 2=pentatonic
}

MODE_COLORS = {
    "focus":       ("#e74c3c", "#c0392b"),
    "short_break": ("#2ecc71", "#27ae60"),
    "long_break":  ("#3498db", "#2980b9"),
}

MODE_LABELS = {"focus": "专注", "short_break": "短休", "long_break": "长休"}

MUSIC_PROFILES = [
    {"name": "棕噪+Alpha波", "color": "#3498db", "dark": "#2980b9", "desc": "棕噪声底 + 10Hz 双耳节拍"},
    {"name": "冥想和弦",     "color": "#9b59b6", "dark": "#8e44ad", "desc": "C → F → Am → G 和弦行进"},
    {"name": "五声音阶",     "color": "#1abc9c", "dark": "#16a085", "desc": "C 五声音阶随机旋律"},
]

BASE_WIDTH = 380
BASE_HEIGHT = 520
MIN_WIDTH = 300
MIN_HEIGHT = 400

SAMPLE_RATE = 22050
LOOP_DURATION = 8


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


# ═══════════════════════════════════════════════════════════════
# RoundedButton — Canvas‑based rounded‑corner button
# ═══════════════════════════════════════════════════════════════

class RoundedButton(tk.Canvas):
    def __init__(self, parent, text="", font=None, width=80, height=32, radius=8,
                 bg="#2a2a4e", fg="white", active_bg="#3a3a5e", active_fg="white",
                 command=None, state="normal", **kwargs):
        self._text = text
        self._font = font or ("Microsoft YaHei", 11)
        self._radius = radius
        self._bg = bg
        self._fg = fg
        self._active_bg = active_bg
        self._active_fg = active_fg
        self._command = command
        self._btn_state = state
        self._hovered = False
        self._req_w = width
        self._req_h = height

        parent_bg = parent.cget("bg") if parent.cget("bg") else "#1a1a2e"
        tk.Canvas.__init__(self, parent, width=width, height=height,
                          highlightthickness=0, bd=0, bg=parent_bg, **kwargs)

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.after(1, self._redraw)

    def _redraw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 2: w = self._req_w
        if h < 2: h = self._req_h
        r = self._radius

        if self._btn_state == "disabled":
            bg, fg = "#3a3a5e", "#666666"
        elif self._hovered:
            bg, fg = self._active_bg, self._active_fg
        else:
            bg, fg = self._bg, self._fg

        self._draw_rounded_rect(0, 0, w, h, r, fill=bg)
        self.create_text(w // 2, h // 2, text=self._text,
                         font=self._font, fill=fg)

    def _draw_rounded_rect(self, x1, y1, x2, y2, r, fill):
        self.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="")
        self.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline="")
        d = 2 * r
        self.create_arc(x1, y1, x1 + d, y1 + d, start=90, extent=90,
                        fill=fill, outline="", style="pieslice")
        self.create_arc(x2 - d, y1, x2, y1 + d, start=0, extent=90,
                        fill=fill, outline="", style="pieslice")
        self.create_arc(x2 - d, y2 - d, x2, y2, start=270, extent=90,
                        fill=fill, outline="", style="pieslice")
        self.create_arc(x1, y2 - d, x1 + d, y2, start=180, extent=90,
                        fill=fill, outline="", style="pieslice")

    def _on_enter(self, e):
        if self._btn_state != "disabled":
            self._hovered = True
            self._redraw()

    def _on_leave(self, e):
        self._hovered = False
        self._redraw()

    def _on_click(self, e):
        if self._btn_state != "disabled" and self._command:
            self._command()

    def configure(self, **kwargs):
        if "text" in kwargs:        self._text = kwargs.pop("text")
        if "bg" in kwargs:          self._bg = kwargs.pop("bg")
        if "fg" in kwargs:          self._fg = kwargs.pop("fg")
        if "activebackground" in kwargs: self._active_bg = kwargs.pop("activebackground")
        if "activeforeground" in kwargs: self._active_fg = kwargs.pop("activeforeground")
        if "state" in kwargs:       self._btn_state = kwargs.pop("state")
        if "command" in kwargs:     self._command = kwargs.pop("command")
        if "font" in kwargs:        self._font = kwargs.pop("font")
        tk.Canvas.configure(self, **kwargs)
        self._redraw()

    def set_colors(self, bg, fg, active_bg, active_fg):
        self._bg = bg
        self._fg = fg
        self._active_bg = active_bg
        self._active_fg = active_fg
        self._redraw()


# ═══════════════════════════════════════════════════════════════
# Audio generators — three focus‑music profiles
# ═══════════════════════════════════════════════════════════════

def _write_wav_head(wav, channels, sample_rate, sampwidth=2):
    wav.setnchannels(channels)
    wav.setsampwidth(sampwidth)
    wav.setframerate(sample_rate)


def _clamp(v):
    return max(-1.0, min(1.0, v))


def _pack_stereo(left, right):
    return struct.pack("<hh", int(left * 32767), int(right * 32767))


def generate_brown_noise(filepath):
    """Brown noise + 10Hz Alpha binaural beat."""
    duration = LOOP_DURATION
    n = duration * SAMPLE_RATE
    la, ra = 0.0, 0.0
    with wave.open(filepath, "w") as wav:
        _write_wav_head(wav, 2, SAMPLE_RATE)
        for i in range(n):
            t = i / SAMPLE_RATE
            la = la * 0.98 + (random.random() * 2 - 1) * 0.015
            ra = ra * 0.98 + (random.random() * 2 - 1) * 0.015
            lt = math.sin(2 * math.pi * 200 * t) * 0.12
            rt = math.sin(2 * math.pi * 210 * t) * 0.12
            left = _clamp(la * 0.4 + lt)
            right = _clamp(ra * 0.4 + rt)
            wav.writeframes(_pack_stereo(left, right))


def generate_chord_pad(filepath):
    """Slow chord progression: Cmaj7 → Fmaj7 → Am7 → G7."""
    # chord frequencies (Hz)
    chords = [
        (261.63, 329.63, 392.00, 493.88),   # Cmaj7
        (349.23, 440.00, 523.25, 659.25),   # Fmaj7
        (220.00, 261.63, 329.63, 392.00),   # Am7
        (196.00, 246.94, 293.66, 349.23),   # G7
    ]
    chord_samples = SAMPLE_RATE * 3  # 3 seconds per chord
    total = chord_samples * 4

    with wave.open(filepath, "w") as wav:
        _write_wav_head(wav, 2, SAMPLE_RATE)
        for i in range(total):
            t = i / SAMPLE_RATE
            chord_idx = i // chord_samples
            pos_in_chord = (i % chord_samples) / chord_samples

            # amplitude envelope: fade in/out each chord
            env = min(pos_in_chord * 4, 1.0, (1 - pos_in_chord) * 4)
            env = max(0.0, min(1.0, env))

            # build chord tone with slight detune spread
            freqs = chords[chord_idx]
            left = 0.0
            right = 0.0
            for fi, f in enumerate(freqs):
                detune = 0.3 + fi * 0.15
                left += math.sin(2 * math.pi * f * t) * detune
                right += math.sin(2 * math.pi * f * (t + 0.002)) * detune

            left *= env * 0.08
            right *= env * 0.08

            # subtle brown noise bed
            brown = (random.random() * 2 - 1) * 0.03
            left += brown
            right += brown

            wav.writeframes(_pack_stereo(_clamp(left), _clamp(right)))


def generate_pentatonic(filepath):
    """C pentatonic melody with ambient pad."""
    pentatonic = [261.63, 293.66, 329.63, 392.00, 440.00, 523.25, 587.33, 659.25]
    total = LOOP_DURATION * SAMPLE_RATE
    note_len = SAMPLE_RATE // 2  # 0.5 second notes

    with wave.open(filepath, "w") as wav:
        _write_wav_head(wav, 2, SAMPLE_RATE)

        note_i = 0
        current_note = pentatonic[2]  # start on E

        for i in range(total):
            t = i / SAMPLE_RATE
            pos = (i % note_len) / note_len

            # change note occasionally (weighted random walk)
            if pos < 0.02:
                step = random.choice([-2, -1, 1, 2])
                idx = min(max(0, pentatonic.index(current_note) + step),
                         len(pentatonic) - 1)
                current_note = pentatonic[idx]

            # soft pluck envelope
            env = math.exp(-pos * 5) * 0.9 + 0.1

            # melody tone (soft triangle-ish via sine harmonics)
            tone = math.sin(2 * math.pi * current_note * t)
            tone += math.sin(2 * math.pi * current_note * 2 * t) * 0.3
            tone *= env * 0.15

            # ambient pad underneath
            pad = (math.sin(2 * math.pi * 130.81 * t) * 0.04 +
                   math.sin(2 * math.pi * 196.00 * t) * 0.03)

            left = _clamp(tone + pad)
            right = _clamp(tone * 0.95 + pad)

            wav.writeframes(_pack_stereo(left, right))


GENERATORS = [generate_brown_noise, generate_chord_pad, generate_pentatonic]


def generate_music_file(profile, filepath):
    GENERATORS[profile](filepath)


# ═══════════════════════════════════════════════════════════════
# PomodoroTimer
# ═══════════════════════════════════════════════════════════════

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
        self.music_profile = self.config.get("music_profile", 0)
        self.music_playing = False
        self.music_file = None

        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.minsize(MIN_WIDTH, MIN_HEIGHT)
        self.root.geometry(f"{BASE_WIDTH}x{BASE_HEIGHT}")
        self.root.attributes("-topmost", self.topmost)
        self.root.configure(bg="#1a1a2e")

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

        # title bar
        title_frame = tk.Frame(self.root, bg=bg)
        title_frame.pack(fill="x", padx=12, pady=(14, 4))

        tk.Label(title_frame, text="🍅 番茄钟", font=("Microsoft YaHei", 18, "bold"),
                 bg=bg, fg=fg).pack(side="left")

        self.pin_btn = RoundedButton(title_frame, text="📌", font=("Microsoft YaHei", 9),
                                     width=36, height=28, radius=6,
                                     command=self.toggle_topmost)
        self.pin_btn.pack(side="right")
        self._update_pin_button()

        # mode buttons
        mode_frame = tk.Frame(self.root, bg=bg)
        mode_frame.pack(pady=(0, 4))
        self.mode_btns = {}
        for key in ("focus", "short_break", "long_break"):
            btn = RoundedButton(mode_frame, text=MODE_LABELS[key],
                                font=("Microsoft YaHei", 11),
                                width=72, height=30, radius=8,
                                command=lambda k=key: self.switch_mode(k))
            btn.pack(side="left", padx=4)
            self.mode_btns[key] = btn

        # canvas progress ring
        self.canvas = tk.Canvas(self.root, bg=bg, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=20, pady=(0, 0))

        # status label
        self.status_label = tk.Label(self.root, text="准备就绪",
                                     font=("Microsoft YaHei", 12),
                                     bg=bg, fg="#888888")
        self.status_label.pack(pady=(2, 0))

        # control buttons
        ctrl_frame = tk.Frame(self.root, bg=bg)
        ctrl_frame.pack(pady=(6, 4))
        self.start_btn = RoundedButton(ctrl_frame, text="▶ 开始",
                                       font=("Microsoft YaHei", 12),
                                       width=80, height=34, radius=8,
                                       command=self.start)
        self.start_btn.pack(side="left", padx=4)
        self.pause_btn = RoundedButton(ctrl_frame, text="⏸ 暂停",
                                       font=("Microsoft YaHei", 12),
                                       width=80, height=34, radius=8,
                                       command=self.pause, state="disabled")
        self.pause_btn.pack(side="left", padx=4)
        self.reset_btn = RoundedButton(ctrl_frame, text="↺ 重置",
                                       font=("Microsoft YaHei", 12),
                                       width=80, height=34, radius=8,
                                       command=self.reset)
        self.reset_btn.pack(side="left", padx=4)

        # pomodoro counter
        self.count_label = tk.Label(self.root, text="🍅 × 0 已完成",
                                    font=("Microsoft YaHei", 11),
                                    bg=bg, fg="#aaaaaa")
        self.count_label.pack(pady=(2, 0))

        # bottom toolbar
        tb = tk.Frame(self.root, bg=bg)
        tb.pack(pady=(2, 10))

        # music cycle button
        self.music_btn = RoundedButton(tb, text="",
                                       font=("Microsoft YaHei", 10),
                                       width=90, height=30, radius=8,
                                       command=self.cycle_music)
        self.music_btn.pack(side="left", padx=4)
        self._update_music_button()

        # settings
        RoundedButton(tb, text="⚙ 设置", font=("Microsoft YaHei", 10),
                     width=64, height=30, radius=8,
                     bg="#3a3a5e", fg="#cccccc",
                     active_bg="#4a4a6e", active_fg="white",
                     command=self.open_settings).pack(side="left", padx=4)

        self.apply_button_colors()

    def _update_pin_button(self):
        if self.topmost:
            self.pin_btn.set_colors("#e74c3c", "white", "#c0392b", "white")
        else:
            self.pin_btn.set_colors("#2a2a4e", "#666666", "#3a3a5e", "#888888")

    def toggle_topmost(self):
        self.topmost = not self.topmost
        self.root.attributes("-topmost", self.topmost)
        self.config["topmost"] = self.topmost
        save_config(self.config)
        self._update_pin_button()

    def _update_music_button(self):
        if self.music_enabled:
            p = MUSIC_PROFILES[self.music_profile]
            self.music_btn.set_colors(p["color"], "white", p["dark"], "white")
            self.music_btn.configure(text=p["name"])
        else:
            self.music_btn.set_colors("#2a2a4e", "#666666", "#3a3a5e", "#888888")
            self.music_btn.configure(text="🎵 关")

    # ─── music ─────────────────────────────────────────────────

    def _music_temp_path(self, profile):
        return os.path.join(tempfile.gettempdir(), f"pomodoro_music_{profile}.wav")

    def _ensure_music_file(self):
        path = self._music_temp_path(self.music_profile)
        if not os.path.exists(path):
            generate_music_file(self.music_profile, path)
        self.music_file = path

    def start_music(self):
        if not self.music_enabled:
            return
        self._ensure_music_file()
        winsound.PlaySound(self.music_file, winsound.SND_LOOP | winsound.SND_ASYNC)
        self.music_playing = True

    def stop_music(self):
        winsound.PlaySound(None, winsound.SND_ASYNC)
        self.music_playing = False

    def cycle_music(self):
        """Cycle through: music profiles → off."""
        if self.music_enabled:
            # next profile (wraps to 0), or turn off after last
            if self.music_profile == len(MUSIC_PROFILES) - 1:
                self.music_enabled = False
            else:
                self.music_profile += 1
        else:
            self.music_enabled = True
            self.music_profile = 0

        self.config["music"] = self.music_enabled
        self.config["music_profile"] = self.music_profile
        save_config(self.config)
        self._update_music_button()
        self.music_file = None  # force re‑generate

        self.stop_music()
        if self.music_enabled and self.mode == "focus" and self.running:
            self.start_music()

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
                btn.set_colors(main, "white", dark, "white")
            else:
                btn.set_colors("#2a2a4e", "#888888", "#3a3a5e", "#aaaaaa")

        for btn in (self.start_btn, self.pause_btn, self.reset_btn):
            btn.set_colors(main, "white", dark, "white")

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
        dlg.geometry("300x350")
        dlg.resizable(False, False)
        dlg.configure(bg="#1e1e3a")
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.update_idletasks()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        dw, dh = 300, 350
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

        # music profile selector
        mp_frame = tk.Frame(dlg, bg=bg)
        mp_frame.pack(pady=(14, 0), padx=20, fill="x")
        tk.Label(mp_frame, text="专注音乐", font=("Microsoft YaHei", 11),
                 bg=bg, fg=fg).pack(side="left")

        mp_var = tk.StringVar(value=MUSIC_PROFILES[self.music_profile]["name"])
        mp_dropdown = ttk.Combobox(mp_frame, textvariable=mp_var,
                                   values=[p["name"] for p in MUSIC_PROFILES],
                                   state="readonly", width=14)
        mp_dropdown.pack(side="right")

        def save():
            try:
                cfg = {}
                for key, var in entries.items():
                    mins = int(var.get())
                    if mins < 1 or mins > 120:
                        raise ValueError(f"{MODE_LABELS[key]} 请输入1-120之间的数字")
                    cfg[key] = mins * 60
                cfg["music_profile"] = [p["name"] for p in MUSIC_PROFILES].index(mp_var.get())
                self.config.update(cfg)
                save_config(self.config)

                # apply music profile change
                new_profile = cfg["music_profile"]
                if new_profile != self.music_profile:
                    self.music_profile = new_profile
                    self.music_file = None
                    self._update_music_button()
                    if self.music_enabled and self.mode == "focus" and self.running:
                        self.stop_music()
                        self.start_music()

                if not was_running:
                    self.seconds_left = self.config[self.mode]
                    self.total_seconds = self.seconds_left
                    self.update_display()
                dlg.destroy()
            except ValueError as e:
                messagebox.showwarning("输入错误", str(e), parent=dlg)

        btn_frame = tk.Frame(dlg, bg=bg)
        btn_frame.pack(pady=(16, 0))
        RoundedButton(btn_frame, text="保存", font=("Microsoft YaHei", 11),
                     width=64, height=30, radius=8,
                     bg="#2ecc71", fg="white",
                     active_bg="#27ae60", active_fg="white",
                     command=save).pack(side="left", padx=4)
        RoundedButton(btn_frame, text="取消", font=("Microsoft YaHei", 11),
                     width=64, height=30, radius=8,
                     bg="#555555", fg="white",
                     active_bg="#444444", active_fg="white",
                     command=dlg.destroy).pack(side="left", padx=4)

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
