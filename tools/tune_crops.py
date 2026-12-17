"""Interactive crop tuner with live OCR feedback per category.

Shows a screenshot on a canvas with one crop box per HUD element (teams,
players_left, kills). Nudge/resize the selected box on screen; after every
change the crop is run through the same pipeline the backend uses (cv2
grayscale + pytesseract) and the feedback line shows what numbers OpenCV
currently sees for each category — green box = numbers readable, red = not.

Keys:
    Tab            cycle selected element
    Arrows         move box 1 px (10 px with Shift)
    Space          toggle move / resize mode
    c              recapture a fresh screenshot from the monitor
    s              save tuned boxes to captures/crops.json
    r              reset to built-in defaults
    Esc or q       quit

Headless check (no GUI):
    python3 tools/tune_crops.py --check

Usage:
    python3 tools/tune_crops.py [--image captures/screenshot.png]
"""

from __future__ import annotations

import argparse
import json
import tkinter as tk
from pathlib import Path

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageTk

ROOT = Path(__file__).resolve().parents[1]

# Measured on captures/screenshot.png (516x216): icon row + number row.
DEFAULTS = {
    "teams": {"x": 240, "y": 82, "w": 34, "h": 65},
    "players_left": {"x": 306, "y": 80, "w": 33, "h": 65},
    "kills": {"x": 374, "y": 78, "w": 31, "h": 65},
}
MAX_W, MAX_H = 980, 520
OCR_CONFIG = "--psm 7 -c tessedit_char_whitelist=0123456789"


def ocr_crop(gray: np.ndarray, box: dict) -> str:
    """Run the backend's OCR pipeline over a crop box. Returns digits or ''."""
    x, y, w, h = box["x"], box["y"], box["w"], box["h"]
    crop = gray[max(0, y):y + h, max(0, x):x + w]
    if crop.size == 0:
        return ""
    upscale = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    text = pytesseract.image_to_string(upscale, config=OCR_CONFIG)
    return "".join(ch for ch in text if ch.isdigit())


def check_headless(image_path: Path) -> int:
    """Print what OCR sees for each default crop box; 0 if all readable."""
    gray = cv2.cvtColor(cv2.imread(str(image_path), cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY)
    ok = True
    for name, box in DEFAULTS.items():
        digits = ocr_crop(gray, box)
        print(f"{name:14} box={box}  ocr={digits!r}")
        ok = ok and bool(digits)
    print("ALL READABLE" if ok else "SOME CROPS MISS THE NUMBERS — tune with the GUI")
    return 0 if ok else 1


class TunerApp:
    def __init__(self, root: tk.Tk, image_path: Path, crops_path: Path) -> None:
        self.root = root
        self.image_path = image_path
        self.crops_path = crops_path
        self.crops = json.loads(crops_path.read_text())["elements"] if crops_path.exists() else json.loads(json.dumps(DEFAULTS))
        self.sel = 0
        self.move_mode = True
        self.feedback = {name: "" for name in self.crops}
        self._load_image()

        self.status = tk.Label(root, anchor="w", font=("Menlo", 13), bg="#1b1b1b", fg="#eee")
        self.status.pack(fill="x")
        self.feedback_bar = tk.Label(root, anchor="w", font=("Menlo", 13), bg="#101010", fg="#9f9")
        self.feedback_bar.pack(fill="x")
        self.canvas = tk.Canvas(root, bg="#111", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        root.bind("<Key>", self._on_key)
        self.canvas.bind("<Button-1>", self._on_click)
        self._redraw()
        self._refresh_ocr()

    # -- image / canvas -----------------------------------------------------
    def _load_image(self) -> None:
        self.img = Image.open(self.image_path).convert("RGB")
        iw, ih = self.img.size
        self.scale = min(1.0, MAX_W / iw, MAX_H / ih)
        self.tk_img = ImageTk.PhotoImage(self.img.resize((int(iw * self.scale), int(ih * self.scale)), Image.NEAREST))
        self.gray = cv2.cvtColor(cv2.imread(str(self.image_path), cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY)

    def _recapture(self) -> None:
        import mss
        from PIL import Image as _Img
        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[1])
        out = ROOT / "captures" / "capture.png"
        _Img.frombytes("RGB", shot.size, shot.rgb).save(out)
        self.image_path = out
        self._load_image()
        self._redraw()
        self._refresh_ocr()

    def _redraw(self) -> None:
        c = self.canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self.tk_img)
        s = self.scale
        for i, (name, box) in enumerate(self.crops.items()):
            x0, y0 = box["x"] * s, box["y"] * s
            x1, y1 = (box["x"] + box["w"]) * s, (box["y"] + box["h"]) * s
            good = bool(self.feedback[name])
            color = "#ffd54a" if i == self.sel else ("#4caf50" if good else "#ff5252")
            c.create_rectangle(x0, y0, x1, y1, outline=color, width=3 if i == self.sel else 2)
            c.create_text(x0 + 4, y0 - 10, anchor="w", text=name, fill=color, font=("Menlo", 11))
        mode = "move" if self.move_mode else "resize"
        self.status.config(
            text=f"[{list(self.crops)[self.sel]}] x={self.crops[list(self.crops)[self.sel]]['x']} "
                 f"y={self.crops[list(self.crops)[self.sel]]['y']} w={self.crops[list(self.crops)[self.sel]]['w']} "
                 f"h={self.crops[list(self.crops)[self.sel]]['h']}  mode={mode}  (Tab cycle, Space mode, s save)"
        )

    # -- OCR feedback --------------------------------------------------------
    def _refresh_ocr(self) -> None:
        for name, box in self.crops.items():
            self.feedback[name] = ocr_crop(self.gray, box)
        parts = "   ".join(f"{n}={self.feedback[n] or '??'}" for n in self.crops)
        all_good = all(self.feedback.values())
        self.feedback_bar.config(text=parts, fg="#9f9" if all_good else "#ff8a80")
        self._redraw()

    def _debounced_ocr(self) -> None:
        if hasattr(self, "_ocr_job"):
            self.root.after_cancel(self._ocr_job)
        self._ocr_job = self.root.after(200, self._refresh_ocr)

    # -- interaction ---------------------------------------------------------
    def _selected(self) -> dict:
        return self.crops[list(self.crops)[self.sel]]

    def _on_key(self, event: tk.Event) -> None:
        names = list(self.crops)
        key = event.keysym
        step = 10 if (event.state & 0x1) else 1
        box = self._selected()
        iw, ih = self.img.size

        if key == "Tab":
            self.sel = (self.sel + 1) % len(names)
        elif key in ("Up", "Down", "Left", "Right"):
            dx, dy = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}[key]
            if self.move_mode:
                box["x"] = max(0, min(iw - box["w"], box["x"] + dx * step))
                box["y"] = max(0, min(ih - box["h"], box["y"] + dy * step))
            else:
                if key == "Left":
                    box["w"] = max(8, box["w"] - step)
                elif key == "Right":
                    box["w"] = min(iw - box["x"], box["w"] + step)
                elif key == "Up":
                    box["h"] = max(8, box["h"] - step)
                else:
                    box["h"] = min(ih - box["y"], box["h"] + step)
        elif key == "space":
            self.move_mode = not self.move_mode
        elif key == "c":
            self._recapture()
            return
        elif key == "s":
            self._save()
            return
        elif key == "r":
            self.crops = json.loads(json.dumps(DEFAULTS))
            self.sel = 0
        elif key in ("Escape", "q"):
            self.root.destroy()
            return
        else:
            return
        self._redraw()
        if key not in ("Tab", "space"):
            self._debounced_ocr()

    def _on_click(self, event: tk.Event) -> None:
        ix, iy = event.x / self.scale, event.y / self.scale
        for i, box in enumerate(self.crops.values()):
            if box["x"] <= ix <= box["x"] + box["w"] and box["y"] <= iy <= box["y"] + box["h"]:
                self.sel = i
                self._redraw()
                return

    def _save(self) -> None:
        iw, ih = self.img.size
        data = {
            "image": {"width": iw, "height": ih},
            "elements": self.crops,
        }
        self.crops_path.write_text(json.dumps(data, indent=2))
        print(f"saved {self.crops_path}: {json.dumps(self.crops)}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Tune per-element crop boxes with live OCR feedback.")
    ap.add_argument("--image", type=Path, default=ROOT / "captures" / "screenshot.png")
    ap.add_argument("--crops", type=Path, default=ROOT / "captures" / "crops.json")
    ap.add_argument("--check", action="store_true", help="headless OCR check, no GUI")
    args = ap.parse_args()

    if args.check:
        raise SystemExit(check_headless(args.image))

    root = tk.Tk()
    root.title("Crop tuner — green box = OCR sees the numbers")
    TunerApp(root, args.image, args.crops)
    root.mainloop()


if __name__ == "__main__":
    main()