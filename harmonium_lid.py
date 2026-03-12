#!/usr/bin/env python3
"""
Harmonium Lid - Play harmonium controlled by Mac lid angle sensor.

Volume is driven by the rate of change of the lid angle - move the lid to play louder.
Uses pybooklid for MacBook lid sensor (2019+ models). Falls back to slider if unavailable.
"""

import sys
import threading
import time
from typing import Optional

# Check platform
IS_MAC = sys.platform == "darwin"
LID_SENSOR_AVAILABLE = False
if IS_MAC:
    try:
        from pybooklid import LidSensor, LidSensorError, is_sensor_available
        LID_SENSOR_AVAILABLE = is_sensor_available()
    except ImportError:
        pass

import numpy as np

try:
    import sounddevice as sd
    SOUND_AVAILABLE = True
except ImportError:
    SOUND_AVAILABLE = False
    print("Install sounddevice: pip install sounddevice")

try:
    import tkinter as tk
    from tkinter import ttk, messagebox
except ImportError:
    print("tkinter required (usually built-in with Python)")
    sys.exit(1)


# --- Harmonium Sound Synthesis ---
SAMPLE_RATE = 44100

# Indian Sargam scale (C major) + sharps for full piano
# White: Sa Re Ga Ma Pa Dha Ni Sa' | Black: C# D# F# G# A#
WHITE_NAMES = ["Sa", "Re", "Ga", "Ma", "Pa", "Dha", "Ni", "Sa'"]
WHITE_FREQS = [261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 493.88, 523.25]
BLACK_NAMES = ["Re♭", "Ga♭", "Ma♭", "Dha♭", "Ni♭"]
BLACK_FREQS = [277.18, 311.13, 369.99, 415.30, 466.16]
NOTE_NAMES = WHITE_NAMES
NOTE_FREQS = WHITE_FREQS


def synthesize_reed_note(freq: float, duration: float, volume: float = 1.0) -> np.ndarray:
    """
    Synthesize a reed organ / harmonium-like tone using additive synthesis.
    Reed instruments have a fundamental + odd harmonics with slight even harmonics.
    """
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), dtype=np.float32)
    
    # Reed organ: fundamental + harmonics (amplitudes approximate reed character)
    # 1.0, 0.4, 0.2, 0.1, 0.05 for a warm reed sound
    harmonics = [
        (1.0, 1),   # fundamental
        (0.35, 2),  # 2nd harmonic
        (0.25, 3),  # 3rd
        (0.12, 4),  # 4th
        (0.08, 5),  # 5th
    ]
    
    wave = np.zeros_like(t)
    for amp, mult in harmonics:
        wave += amp * np.sin(2 * np.pi * freq * mult * t)
    
    # Normalize and apply envelope (quick attack, natural decay)
    wave /= np.max(np.abs(wave)) if np.max(np.abs(wave)) > 0 else 1
    
    # ADSR-like envelope for key press
    attack = int(0.02 * SAMPLE_RATE)
    decay = int(0.1 * SAMPLE_RATE)
    sustain_level = 0.7
    release = int(0.3 * SAMPLE_RATE)
    
    envelope = np.ones_like(t)
    n = len(t)
    if n > attack:
        envelope[:attack] = np.linspace(0, 1, attack)
    if n > attack + decay:
        envelope[attack:attack + decay] = np.linspace(1, sustain_level, decay)
    if n > attack + decay + release:
        envelope[-(n - attack - decay - release):] = np.linspace(
            sustain_level, 0, n - attack - decay - release
        )
    
    wave *= envelope * volume
    wave = np.clip(wave, -1, 1).astype(np.float32)
    return wave


def play_note(freq: float, duration: float = 0.5, volume: float = 1.0):
    """Play a harmonium note."""
    if not SOUND_AVAILABLE:
        return
    try:
        samples = synthesize_reed_note(freq, duration, volume)
        sd.play(samples, SAMPLE_RATE, blocking=False)
    except Exception as e:
        print(f"Playback error: {e}")


# --- Lid Angle Reader ---
# Rate-to-volume: ~60 deg/s = full volume
RATE_FULL_VOLUME = 60.0   # degrees per second for max volume


class LidAngleReader:
    """Reads lid angle from sensor or provides fallback. Volume = rate of change."""
    
    def __init__(self):
        self._sensor = None
        self._fallback_angle = 90.0
        self._use_fallback = not LID_SENSOR_AVAILABLE
        self._prev_angle: Optional[float] = None
        self._prev_time = 0.0
        self._last_volume = 0.0  # for decay when rate goes to 0
        
        if LID_SENSOR_AVAILABLE:
            try:
                self._sensor = LidSensor()
                self._use_fallback = False
            except LidSensorError:
                self._use_fallback = True
    
    def read_angle(self) -> float:
        """Get current lid angle (0-180)."""
        if self._use_fallback or self._sensor is None:
            return self._fallback_angle
        
        try:
            angle = self._sensor.read_angle()
            if angle is not None:
                return max(0, min(180, float(angle)))
        except Exception:
            pass
        return self._fallback_angle
    
    def set_fallback_angle(self, angle: float):
        """Set fallback angle when sensor unavailable (for slider)."""
        self._fallback_angle = max(0, min(180, angle))
    
    def get_volume(self) -> float:
        """Map rate of change of lid angle to volume (0-1). Move lid = loud."""
        now = time.time()
        angle = self.read_angle()
        prev = self._prev_angle
        
        if prev is None:
            self._prev_angle = angle
            self._prev_time = now
            return 0.0
        
        dt = now - self._prev_time
        self._prev_angle = angle
        self._prev_time = now
        
        if dt < 0.01:
            # Apply decay when poll interval is tiny
            self._last_volume *= 0.85
            return max(0, self._last_volume)
        
        rate = abs(angle - prev) / dt  # degrees per second
        if rate > 0:
            raw_vol = min(1.0, (rate / RATE_FULL_VOLUME) ** 0.6)
            self._last_volume = max(raw_vol, self._last_volume * 0.9)
        else:
            self._last_volume *= 0.7  # decay when stationary
        return max(0, min(1, self._last_volume))
    
    def close(self):
        if self._sensor:
            try:
                self._sensor.disconnect()
            except Exception:
                pass


# --- Dark theme colors ---
BG_DARK = "#0f0f12"
BG_CARD = "#18181c"
BG_ELEVATED = "#222228"
TEXT_PRIMARY = "#f4f4f5"
TEXT_MUTED = "#71717a"
ACCENT = "#22c55e"
ACCENT_DIM = "#16a34a"
WARNING = "#eab308"
WHITE_KEY = "#e8e6e3"
WHITE_KEY_ACTIVE = "#c9c6c0"
BLACK_KEY = "#1c1c1e"
BLACK_KEY_ACTIVE = "#3f3f46"
VOLUME_FILL = "#22c55e"


# --- UI ---
class HarmoniumApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Harmonium Lid")
        self.root.geometry("640x480")
        self.root.configure(bg=BG_DARK)
        self.root.minsize(520, 400)
        
        self.lid_reader = LidAngleReader()
        self.angle_var = tk.DoubleVar(value=90)
        self.running = True
        self.active_notes = {}
        self.piano_key_ids = {}  # canvas id -> (freq, is_black)
        
        self._setup_styles()
        self._build_ui()
        self._start_angle_poll()
    
    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TScale", background=BG_DARK, troughcolor=BG_ELEVATED)
        style.configure(
            "TButton",
            font=("Helvetica Neue", 11),
            padding=(12, 6),
            background=BG_ELEVATED,
            foreground=TEXT_PRIMARY,
        )
        style.map(
            "TButton",
            background=[("active", "#333340")],
            foreground=[("active", TEXT_PRIMARY)],
        )
    
    def _build_ui(self):
        main = tk.Frame(self.root, bg=BG_DARK, padx=28, pady=24)
        main.pack(fill=tk.BOTH, expand=True)
        
        # Header
        header = tk.Frame(main, bg=BG_DARK)
        header.pack(fill=tk.X, pady=(0, 20))
        
        title = tk.Label(
            header,
            text="Harmonium Lid",
            font=("Helvetica Neue", 22, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_DARK,
        )
        title.pack(side=tk.LEFT)
        
        status = "● Lid sensor" if not self.lid_reader._use_fallback else "○ Manual slider"
        status_color = ACCENT if not self.lid_reader._use_fallback else WARNING
        tk.Label(
            header,
            text=status,
            font=("Helvetica Neue", 11),
            fg=status_color,
            bg=BG_DARK,
        ).pack(side=tk.RIGHT, padx=(0, 8))
        
        self.angle_display = tk.Label(
            header,
            text="90°",
            font=("Menlo", 14, "bold"),
            fg=TEXT_MUTED,
            bg=BG_DARK,
        )
        self.angle_display.pack(side=tk.RIGHT)
        
        # Control card
        card = tk.Frame(main, bg=BG_CARD, padx=20, pady=16)
        card.pack(fill=tk.X, pady=(0, 20))
        
        tk.Label(
            card,
            text="Lid movement → Volume",
            font=("Helvetica Neue", 11),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        ).pack(anchor=tk.W)
        
        self.volume_canvas = tk.Canvas(
            card,
            height=12,
            bg=BG_ELEVATED,
            highlightthickness=0,
        )
        self.volume_canvas.pack(fill=tk.X, pady=(8, 12))
        self._draw_volume_bar(0.5)
        
        slider_row = tk.Frame(card, bg=BG_CARD)
        slider_row.pack(fill=tk.X)
        tk.Label(
            slider_row,
            text="Angle",
            font=("Helvetica Neue", 10),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        ).pack(side=tk.LEFT, padx=(0, 12))
        self.slider = ttk.Scale(
            slider_row,
            from_=0,
            to=180,
            orient=tk.HORIZONTAL,
            length=320,
            variable=self.angle_var,
            command=self._on_slider_change,
        )
        self.slider.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Piano
        tk.Label(
            main,
            text="Move lid for volume · Click or use A–K (white), W E T Y U (black)",
            font=("Helvetica Neue", 10),
            fg=TEXT_MUTED,
            bg=BG_DARK,
        ).pack(anchor=tk.W, pady=(0, 10))
        
        self.piano_canvas = tk.Canvas(
            main,
            height=140,
            bg=BG_DARK,
            highlightthickness=0,
        )
        self.piano_canvas.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        def on_resize(e):
            if e.width > 50:
                self._build_piano_keys()
        self.piano_canvas.bind("<Configure>", on_resize)
        self.root.after(100, self._build_piano_keys)
        
        # Quit
        quit_btn = tk.Button(
            main,
            text="Quit",
            command=self._quit,
            font=("Helvetica Neue", 11),
            fg=TEXT_PRIMARY,
            bg=BG_ELEVATED,
            activeforeground=TEXT_PRIMARY,
            activebackground="#333340",
            relief=tk.FLAT,
            padx=20,
            pady=8,
            cursor="hand2",
        )
        quit_btn.pack(pady=(0, 8))
        
        self.root.focus_set()
        self._bind_piano_keys()
    
    def _build_piano_keys(self):
        """Draw piano keys: white keys first, then black keys on top."""
        c = self.piano_canvas
        c.delete("all")
        self.piano_key_ids.clear()
        
        w = max(c.winfo_width(), 400)
        c.config(width=w)
        white_w = w / 8
        white_h = 120
        black_w = white_w * 0.6
        black_h = 75
        
        # Black key positions: after C, D, F, G, A (indices 0,1,3,4,5)
        black_positions = [0.5, 1.5, 3.5, 4.5, 5.5]
        
        # White keys
        for i in range(8):
            x1, x2 = i * white_w, (i + 1) * white_w
            rect = c.create_rectangle(
                x1 + 1, 0, x2 - 1, white_h,
                fill=WHITE_KEY,
                outline=BG_ELEVATED,
                width=1,
                tags=("key", "white", str(i)),
            )
            self.piano_key_ids[rect] = (WHITE_FREQS[i], False)
            c.tag_bind(rect, "<ButtonPress-1>", lambda e, f=WHITE_FREQS[i]: self._note_on(f))
            c.tag_bind(rect, "<ButtonRelease-1>", lambda e, f=WHITE_FREQS[i]: self._note_off(f))
            c.tag_bind(rect, "<Enter>", lambda e, r=rect: c.itemconfig(r, outline=TEXT_MUTED))
            c.tag_bind(rect, "<Leave>", lambda e, r=rect: c.itemconfig(r, outline=BG_ELEVATED))
            # Label
            c.create_text(
                (x1 + x2) / 2, white_h - 18,
                text=WHITE_NAMES[i],
                font=("Helvetica Neue", 10),
                fill=TEXT_MUTED,
                tags=("label",),
            )
        
        # Black keys
        for idx, pos in enumerate(black_positions):
            x_center = (pos + 0.5) * white_w
            x1 = x_center - black_w / 2
            x2 = x_center + black_w / 2
            rect = c.create_rectangle(
                x1, 0, x2, black_h,
                fill=BLACK_KEY,
                outline="#2d2d30",
                width=1,
                tags=("key", "black", str(idx)),
            )
            self.piano_key_ids[rect] = (BLACK_FREQS[idx], True)
            c.tag_bind(rect, "<ButtonPress-1>", lambda e, f=BLACK_FREQS[idx]: self._note_on(f))
            c.tag_bind(rect, "<ButtonRelease-1>", lambda e, f=BLACK_FREQS[idx]: self._note_off(f))
            c.tag_bind(rect, "<Enter>", lambda e, r=rect: c.itemconfig(r, fill=BLACK_KEY_ACTIVE))
            c.tag_bind(rect, "<Leave>", lambda e, r=rect: c.itemconfig(r, fill=BLACK_KEY))
            c.create_text(
                x_center, black_h - 14,
                text=BLACK_NAMES[idx],
                font=("Helvetica Neue", 8),
                fill=TEXT_MUTED,
                tags=("label",),
            )
    
    def _bind_piano_keys(self):
        """A S D F G H J K = white, W E T Y U = black (C# D# F# G# A#)."""
        white_keys = ["a", "s", "d", "f", "g", "h", "j", "k"]
        black_keys = ["w", "e", "t", "y", "u"]
        for i, k in enumerate(white_keys):
            if i < len(WHITE_FREQS):
                f = WHITE_FREQS[i]
                self.root.bind(f"<KeyPress-{k}>", lambda e, freq=f: self._note_on(freq))
                self.root.bind(f"<KeyRelease-{k}>", lambda e, freq=f: self._note_off(freq))
        for i, k in enumerate(black_keys):
            if i < len(BLACK_FREQS):
                f = BLACK_FREQS[i]
                self.root.bind(f"<KeyPress-{k}>", lambda e, freq=f: self._note_on(freq))
                self.root.bind(f"<KeyRelease-{k}>", lambda e, freq=f: self._note_off(freq))
    
    def _set_key_pressed(self, freq: float, pressed: bool):
        """Visual feedback when key is pressed."""
        if not self.piano_key_ids:
            return
        for rect, (f, is_black) in list(self.piano_key_ids.items()):
            if abs(f - freq) < 0.01:
                fill = (WHITE_KEY_ACTIVE if not is_black else BLACK_KEY_ACTIVE) if pressed else (WHITE_KEY if not is_black else BLACK_KEY)
                try:
                    self.piano_canvas.itemconfig(rect, fill=fill)
                except tk.TclError:
                    pass
                break
    
    def _draw_volume_bar(self, level: float):
        self.volume_canvas.delete("all")
        w = self.volume_canvas.winfo_width() or 400
        h = 12
        self.volume_canvas.config(width=w, height=h)
        self.volume_canvas.create_rectangle(0, 0, w, h, fill=BG_ELEVATED, outline="")
        fill_w = int(w * level)
        if fill_w > 0:
            self.volume_canvas.create_rectangle(0, 0, fill_w, h, fill=VOLUME_FILL, outline="")
    
    def _on_slider_change(self, value):
        try:
            angle = float(value)
            self.lid_reader.set_fallback_angle(angle)
            if self.lid_reader._use_fallback:
                vol = self.lid_reader.get_volume()
                self._draw_volume_bar(vol)
                self.angle_display.config(text=f"{int(angle)}°")
        except ValueError:
            pass
    
    def _play_key(self, name: str, freq: float):
        """Play note on click (one-shot)."""
        vol = self.lid_reader.get_volume()
        if SOUND_AVAILABLE and vol > 0.05:
            play_note(freq, 0.4, vol)
    
    def _note_on(self, freq: float):
        vol = self.lid_reader.get_volume()
        if vol < 0.05:
            return
        self._set_key_pressed(freq, True)
        if freq not in self.active_notes:
            self.active_notes[freq] = time.time()
            play_note(freq, 1.5, vol)
    
    def _note_off(self, freq: float):
        self._set_key_pressed(freq, False)
        self.active_notes.pop(freq, None)
    
    def _start_angle_poll(self):
        def poll():
            while self.running:
                angle = self.lid_reader.read_angle()
                vol = self.lid_reader.get_volume()
                self.root.after(0, lambda: self._update_angle_display(angle, vol))
                time.sleep(0.1)
        
        t = threading.Thread(target=poll, daemon=True)
        t.start()
    
    def _update_angle_display(self, angle: float, volume: float):
        if not self.running:
            return
        try:
            self.angle_display.config(text=f"{int(angle)}°")
            self._draw_volume_bar(volume)
            if not self.lid_reader._use_fallback:
                self.angle_var.set(angle)
                self.slider.set(angle)  # ttk.Scale supports set()
        except tk.TclError:
            pass
    
    def _quit(self):
        self.running = False
        self.lid_reader.close()
        self.root.quit()
        self.root.destroy()
    
    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._quit)
        self.root.mainloop()


def main():
    if not SOUND_AVAILABLE:
        messagebox.showerror("Error", "Install sounddevice: pip install sounddevice")
        return
    
    app = HarmoniumApp()
    app.run()


if __name__ == "__main__":
    main()
