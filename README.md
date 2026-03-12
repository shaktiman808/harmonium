# Harmonium Lid

Play a virtual Indian harmonium controlled by your MacBook's lid angle sensor. Open the lid for louder volume, close it to soften—just like a real harmonium.

## Requirements

- **macOS** (for lid sensor; app runs on other systems with manual slider)
- **MacBook 2019 or newer** for lid angle sensor support
- Python 3.8+
- **tkinter** (usually built-in; on Homebrew Python: `brew install python-tk@3.13`)

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
python harmonium_lid.py
```

## How it works

- **Lid angle → Volume**: 0° (closed) = silent, 180° (open) = full volume
- **Keys**: Click the Sa–Sa' buttons or use keys `A`–`K` to play notes
- **Fallback**: If your Mac doesn't have a lid sensor, use the manual angle slider

## Notes

- The lid sensor requires a supported MacBook (2019+). On older Macs or non-Mac systems, the slider controls volume.
- Uses additive synthesis for a reed-organ style harmonium sound.

## Credits

- **[pybooklid](https://github.com/tcsenpai/pybooklid)** — MacBook lid angle sensor access (by tcsenpai)
- **Lid angle sensor reference** — [alessaba's gist](https://gist.github.com/alessaba/098f83c587e1372d30dea36a7c18b7cc) on IOKit HID interface
- **sounddevice** — Audio playback
- **NumPy** — Sound synthesis
