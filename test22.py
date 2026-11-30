"""
JARVIS v6 - RELAXED AIR TOUCH (Windows)

NEW in v6: RELAX motion (default). A trackpad for your wrist: the whole screen from small movements.
  * You calibrate a COMFORTABLE range (not a stretch). X and Y are measured separately, so the
    up/down wrist tilt (which moves the hand less in the camera image) needs no extra effort.
  * Speed-adaptive: slow = precise, medium = comfortable, quick wrist flick = far.
  * Edge assist: near the top / bottom / left / right the gain rises smoothly, so the last bit of
    the screen is easy to reach. It depends only on WHERE the finger is (no jumps, no drift).
  * Fist = clutch: lower your arm, reposition, open the hand; the finger stays where it was.
  Ctrl+Alt+F = more sensitive   Ctrl+Alt+S = less sensitive   Ctrl+Alt+D = diagnostics overlay
  Ctrl+Alt+K = recalibrate your comfortable range (do it once after updating to this version)
  Check the maths without a camera: python jarvis_stage3.py --selftest
  HUD EDITION: a separate floating status window (always on top, click-through, never takes focus):
  system / camera / hand state, gesture, tracking, FPS, movement. F8 shows / hides it,
  Shift+F8 moves it to the next screen corner. --no-hud turns it off, --hud-hidden starts it hidden.
  Old behaviour (hand position = screen position): --motion absolute

JARVIS v5 + AIR TOUCH (Windows)

AIR TOUCH MODE (default): like a touch screen, but you never touch anything
  Your hand never moves the mouse cursor. A small ring on the screen is your VIRTUAL FINGER:
  it floats wherever your hand points (hover). Your gestures become REAL Windows touch input:
    pinch (thumb + index)    touch down / tap          (hold + move = drag or swipe)
    two quick pinches        double-tap
    index + middle up        swipe-scroll (move your hand up/down, the content follows it)
    thumb + middle pinch     press-and-hold (opens the right-click menu)
    fist                     pause (the virtual finger stays where it is)
  Needs Windows 8/10/11 touch injection; if it is missing the script falls back to cursor mode.
  Ctrl+Alt+M switches between AIR TOUCH and the classic CURSOR mode at any time.
  Air touch has its OWN reach box. First run calibrates it: reach to where the top-left and
  bottom-right corners of your screen would be (Ctrl+Alt+K to redo it).

JARVIS v5 - Stage 3 "effortless core" (Windows)

Goal: the least effort possible. Elbow on the armrest, wrist and fingers only.

ONE HAND DOES EVERYTHING (the other hand is optional)
  move your hand        trackpad-style cursor (slow = precise, fast flick = far)
  thumb + INDEX pinch   click / drag          (cursor stays where you AIMED)
  thumb + MIDDLE pinch  right-click           (experimental, see EXTRA_PINCHES)
  thumb + RING pinch    middle-click          (experimental)
  index + middle up     scroll (move hand up/down)
  fist                  pause / clutch (re-position your hand freely)
  optional 2nd hand     visible = ARMED, pinch = right-click, fist = FREEZE (as before)

NO RITUALS
  Starts ASLEEP and costs almost nothing. Hold an OPEN PALM for ~0.6 s to wake.
  Sleeps by itself after 12 s without a hand, or when you hold a fist for 2.5 s.
  Ctrl+Alt+J still toggles it by hand.

FEEDBACK WHERE YOUR EYES ARE
  A small click-through ring follows the cursor: it shrinks as you close a pinch,
  turns solid on press, green while dragging, red when paused. Short beeps on wake / sleep.

SETUP
  Camera is auto-detected on first run and remembered (Ctrl+Alt+N = next camera).
  First run starts the quick calibration by itself. Move within your RELAXED reach:
  small movements are fine: that reach is what spans the screen.

Hotkeys (hold Ctrl+Alt, any window):  J wake/sleep   H swap hands   K calibrate   M air-touch/cursor
                                      F more sensitive   S less sensitive   D diagnostics
                                      (F8 = show / hide the HUD, Shift+F8 = move it)
                                      N next camera  P preview on/off   Q quit
Command line:  --mode touch|cursor  --motion relative|absolute  --diag  --selftest  --no-hud  --hud-hidden  --camera N  --list-cameras  --no-preview  --no-halo  --no-sound  --awake

Safety: slam your PHYSICAL mouse into a screen corner to abort (PyAutoGUI failsafe).
Moving the physical mouse while active simply re-syncs the cursor to it.
"""
import argparse
import collections
import ctypes
import gc
import json
import math
import os
import queue
import threading
import time

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

import cv2
import numpy as np
import pyautogui
import mediapipe as mp

# ====================== Config ======================
CAM_INDEX = "auto"             # "auto" = detect once and remember; or a fixed number like 2
WIDTH, HEIGHT = 1280, 720
PROC_WIDTH = 640
DIM = 1.0
WINDOW = "JARVIS"

DOMINANT = "Right"             # "Right" or "Left"
REQUIRE_MODIFIER_HAND = False  # True = the other hand must be visible to arm (old v4 behaviour)
SINGLE_HAND_ANY = True         # a lone hand controls the cursor, whichever hand it is

# Global hotkeys: hold Ctrl+Alt and press the letter
HOTKEYS = {"toggle": "J", "swap": "H", "calibrate": "K", "mode": "M", "camera": "N", "preview": "P", "quit": "Q",
           "faster": "F", "slower": "S", "diag": "D"}

# Camera watchdog
CAMERA_TIMEOUT = 0.6           # seconds without a new frame = camera lost
RECONNECT_EVERY = 2.0          # seconds between reconnect attempts

# Hand locking
MAX_HANDS_DETECTED = 4
MIN_PALM_FRAC = 0.035          # palm width / frame width below this = too far away, ignored
REL_SIZE_MIN = 0.60            # ignore hands smaller than 60% of the biggest hand in view
OWNER_LOCK = True              # after calibration, also require your hand size
OWNER_SIZE_RANGE = (0.60, 1.70)  # accepted size relative to your calibrated hand size

# Gestures (3D)
Z_WEIGHT = 0.6                 # how much depth counts (0 = pure 2D, 1 = full). Try 0.3 - 1.0
EXT_ANGLE = 140                # finger counts as "extended" above this joint angle (degrees)
CONFIRM_FRAMES = 2
CONFIRM_BY_MODE = {"SCROLL": 4, "PAUSED": 3, "RPINCH": 4, "MPINCH": 5}   # these must hold longer
EXTRA_PINCHES = True           # thumb+middle = right-click, thumb+ring = middle-click (set False to disable)
PINCH_MIN_ANGLE = 95           # a pinching middle/ring finger must be at least this open (PIP angle)
PINCH_LOOKBACK = 0.10          # a click lands where the cursor was this long before the pinch began
CLICK_SOUND = False            # tiny tick on click
DEFAULT_PINCH_ON = 0.30        # used until you calibrate
DEFAULT_PINCH_OFF = 0.42
DEFAULT_ZONE_X = (0.20, 0.80)
DEFAULT_ZONE_Y = (0.15, 0.70)
CURSOR_POINTS = (5, 9)
DRAG_THRESHOLD = 35
LOST_GRACE = 6
SCROLL_GAIN = 15
SCROLL_DEADZONE = 1.5

# Cursor smoothing
MIN_CUTOFF = 1.0
BETA = 0.007
GLIDE_SPEED = 18.0

# Effortless mode: wake / sleep
START_AWAKE = False
AUTO_WAKE = True               # hold an open palm to wake
WAKE_HOLD = 0.6                # seconds the palm must be held (and fairly still)
WAKE_GRACE = 0.35              # tracking dropouts shorter than this don't restart the hold
SLEEP_IDLE = 12.0              # no hand for this long -> sleep (0 = never)
SLEEP_FIST_HOLD = 2.5          # hold a fist this long -> sleep (0 = off)
ASLEEP_FPS_IDLE = 6            # hand-detection rate while asleep and nothing in view
ASLEEP_FPS_ACTIVE = 15         # ... while asleep but a hand is in view (so waking feels instant)
MODEL_COMPLEXITY = 1           # MediaPipe: 0 = lighter/faster, 1 = more accurate

# Air touch (no cursor movement: a virtual finger + real Windows touch input)
CONTROL_MODE = "touch"         # "touch" = air touch | "cursor" = classic trackpad-style (Ctrl+Alt+M switches live)
TOUCH_MIN_CUTOFF = 1.8         # virtual-finger steadiness when you hold still (lower = steadier, heavier)
TOUCH_BETA = 0.015             # virtual-finger snappiness when you move fast
TOUCH_GLIDE_SPEED = 22.0       # how smoothly the virtual finger follows your hand (lower = floatier)
TOUCH_EDGE_MARGIN = 6          # px kept free at the screen edge (avoids Windows edge-swipe gestures)
TOUCH_DRAG_THRESHOLD = 40      # px you must move while pinching before a tap turns into a drag
TOUCH_LONG_PRESS = 0.7         # seconds of press-and-hold for thumb+middle pinch (opens the context menu)
TOUCH_DOUBLE_TAP_WINDOW = 0.6  # a 2nd tap within this time and radius lands exactly on the 1st tap
TOUCH_DOUBLE_TAP_RADIUS = 70
SCROLL_START_PX = 20           # swipe-scroll starts only after the hand moved this far (prevents accidental taps)
TOUCH_SCROLL_AXIS_LOCK = True  # a swipe-scroll goes straight up/down or left/right, not diagonal
TOUCH_FEEDBACK = 3             # Windows touch dots: 1 = default, 2 = indirect, 3 = none (our own ring is the feedback)
DEFAULT_TZONE_X = (0.15, 0.85)  # air-touch reach box until you calibrate (fractions of the camera view)
DEFAULT_TZONE_Y = (0.10, 0.80)
TOUCH_MOTION = "relative"      # "relative" = relaxed trackpad-style virtual finger | "absolute" = hand position = screen position
# --- Relaxed motion: a trackpad for your wrist ---
RELAX_SENS = 1.0               # overall sensitivity (Ctrl+Alt+F / S, remembered). 1.0 = your calibrated COMFORTABLE range spans the screen at normal hand speed
SENS_MIN, SENS_MAX = 0.4, 3.0
RELAX_GAIN_SLOW = 0.50         # gain for very slow, precise movement (clicking small targets)
RELAX_GAIN_FAST = 2.60         # gain for quick wrist flicks (crossing the screen)
RELAX_SPEED_MID = 0.90         # hand speed (comfortable-range widths per second) where the gain is halfway between slow and fast
RELAX_MIN_CUTOFF = 0.55        # smoothing when you move slowly (lower = steadier, a little floatier)
RELAX_BETA = 0.004             # how quickly the smoothing relaxes when you move fast
RELAX_DEADZONE = 0.30          # px per frame: tremor / tracker-noise threshold (soft: no jump when crossed)
RELAX_MAX_STEP = 90.0          # px per frame: one frame can never move the finger further than this
EDGE_ZONE_X = 0.12             # fraction of the screen width near left/right where reach assist fades in
EDGE_ZONE_Y = 0.20             # fraction of the screen height near top/bottom (bigger: wrist tilt moves the hand less in the image)
EDGE_ASSIST_X = 0.60           # extra gain right at the left/right edge (0.6 = +60%)
EDGE_ASSIST_Y = 1.10           # extra gain right at the top/bottom edge
EDGE_ASSIST_SLOW = 0.40        # share of the assist kept at very slow speed (slow targets at the edge stay precise)
LEGACY_RANGE_X, LEGACY_RANGE_Y = 0.60, 0.50   # old calibrations measured a STRETCHED reach: shrink it to a comfortable one (Y more)
MIN_RANGE_X, MIN_RANGE_Y = 0.05, 0.035        # smallest comfortable range accepted (fraction of the camera view)
DIAG = False                   # diagnostics overlay at start (Ctrl+Alt+D toggles it live)

# --- Floating HUD (a separate always-on-top status window; never takes focus, clicks pass through it) ---
HUD_ENABLED = True
HUD_START_VISIBLE = True
HUD_CORNER = "top-right"       # top-right | bottom-right | bottom-left | top-left (Shift+F8 cycles)
HUD_MARGIN = 18                # px from the edge of the screen's work area (taskbar-aware)
HUD_ALPHA = 0.92               # window opacity
HUD_HOTKEY_VK = 0x77           # F8 shows / hides the HUD (Win32 virtual-key code, 0 = no hotkey). Ctrl/Alt+F8 are ignored
HUD_PUBLISH_HZ = 15            # how often the camera loop hands a status snapshot to the HUD
HUD_STALE_AFTER = 2.0          # seconds without an update from JARVIS -> the HUD says NO SIGNAL instead of showing old values

# Relative (trackpad-style) motion
REACH_BOOST = 1.0              # extra gain on top of your calibrated relaxed reach (>1 = even smaller movements)
ACCEL_MIN = 0.6                # gain for slow, precise movement
ACCEL_MAX = 2.0                # gain for fast flicks
ACCEL_SPEED = 1200.0           # hand speed (screen-px/s equivalent) where full acceleration is reached
GLITCH_FRAC = 0.30             # ignore single-frame jumps bigger than this fraction of the screen width
DEFAULT_PALM_FRAC = 0.09       # palm width / frame width, used until calibrated
TAKEOVER_PX = 40               # physical mouse is this far from where we put it -> re-sync to it

CAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_calibration.json")

CYAN = (255, 220, 0)
AMBER = (0, 190, 255)
RED = (60, 60, 255)
GREEN = (120, 255, 120)
DIMC = (120, 110, 0)

pyautogui.PAUSE = 0
pyautogui.FAILSAFE = True
SCREEN_W, SCREEN_H = pyautogui.size()
mp_hands = mp.solutions.hands


# ====================== Settings (calibration) ======================
class Settings:
    def __init__(self):
        self.pinch_on = DEFAULT_PINCH_ON
        self.pinch_off = DEFAULT_PINCH_OFF
        self.zone_x = DEFAULT_ZONE_X
        self.zone_y = DEFAULT_ZONE_Y
        self.owner_palm = None
        self.calibrated = False
        self.tzone_x = DEFAULT_TZONE_X     # air-touch reach box
        self.tzone_y = DEFAULT_TZONE_Y
        self.touch_calibrated = False
        self.camera = None             # remembered camera index
        self.sens = RELAX_SENS         # remembered relaxed-mode sensitivity
        self.relax_cal = False         # True = the touch reach box is a COMFORTABLE range (new calibration)

    def load(self):
        try:
            with open(CAL_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            return
        except Exception as e:
            print("Could not read settings file, using defaults:", e)
            return
        try:
            cam = d.get("camera")
            self.camera = int(cam) if cam is not None else None
        except (TypeError, ValueError):
            self.camera = None
        try:
            sv = d.get("sens")
            if sv is None and d.get("relax_boost"):
                sv = float(d["relax_boost"]) / 1.8      # earlier v6 builds stored a boost (default 1.8)
            if sv:
                self.sens = min(SENS_MAX, max(SENS_MIN, float(sv)))
            self.relax_cal = bool(d.get("relax_cal", False))
        except (TypeError, ValueError):
            pass
        if "pinch_on" not in d:                     # camera-only file: not calibrated yet
            return
        try:
            on, off = float(d["pinch_on"]), float(d["pinch_off"])
            zx = (float(d["zone_x"][0]), float(d["zone_x"][1]))
            zy = (float(d["zone_y"][0]), float(d["zone_y"][1]))
            palm = d.get("owner_palm")
            palm = float(palm) if palm else None
            if not (0 < on < off < 1.5 and zx[1] - zx[0] > 0.1 and zy[1] - zy[0] > 0.08):
                raise ValueError("values out of range")
            self.pinch_on, self.pinch_off = on, off
            self.zone_x, self.zone_y = zx, zy
            self.owner_palm = palm
            self.calibrated = True
            tx, ty = d.get("tzone_x"), d.get("tzone_y")
            if tx and ty:
                a, b = (float(tx[0]), float(tx[1])), (float(ty[0]), float(ty[1]))
                lo_x, lo_y = (MIN_RANGE_X, MIN_RANGE_Y) if self.relax_cal else (0.1, 0.08)
                if a[1] - a[0] > lo_x and b[1] - b[0] > lo_y:
                    self.tzone_x, self.tzone_y, self.touch_calibrated = a, b, True
        except Exception as e:
            print("Could not read calibration, using defaults:", e)

    def save(self):
        d = {"sens": self.sens}
        if self.camera is not None:
            d["camera"] = self.camera
        if self.calibrated:
            d.update({"pinch_on": self.pinch_on, "pinch_off": self.pinch_off,
                      "zone_x": list(self.zone_x), "zone_y": list(self.zone_y),
                      "owner_palm": self.owner_palm})
            if self.touch_calibrated:
                d.update({"tzone_x": list(self.tzone_x), "tzone_y": list(self.tzone_y),
                          "relax_cal": self.relax_cal})
        try:
            with open(CAL_FILE, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=2)
        except Exception as e:
            print("Could not save settings:", e)


# ====================== Filters / camera / cursor ======================
class OneEuro:
    def __init__(self, min_cutoff, beta, d_cutoff=1.0):
        self.mc, self.b, self.dc = min_cutoff, beta, d_cutoff
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def reset(self):
        self.x = self.dx = self.t = None

    def __call__(self, x, t):
        if self.x is None:
            self.x, self.dx, self.t = x, 0.0, t
            return x
        dt = max(t - self.t, 1e-3)
        raw_dx = (x - self.x) / dt
        self.dx += self._alpha(self.dc, dt) * (raw_dx - self.dx)
        cutoff = self.mc + self.b * abs(self.dx)
        self.x += self._alpha(cutoff, dt) * (x - self.x)
        self.t = t
        return self.x


class Camera:
    """Threaded capture with a watchdog (alive()) and restart()."""

    def __init__(self, index, w, h):
        self.index, self.w, self.h = index, w, h
        self.frame, self.n, self.last_time = None, 0, 0.0
        self.lock = threading.Lock()
        self.gen = 0
        self.ok = False
        self._open()

    def _open(self):
        try:
            cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.h)
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            self.ok = cap.isOpened()
        except Exception:
            cap, self.ok = None, False
        if self.ok:
            threading.Thread(target=self._loop, args=(cap, self.gen), daemon=True).start()
        elif cap is not None:
            try:
                cap.release()
            except Exception:
                pass

    def _loop(self, cap, gen):
        while gen == self.gen:
            try:
                ok, f = cap.read()
            except Exception:
                ok, f = False, None
            if ok and f is not None:
                with self.lock:
                    if gen == self.gen:
                        self.frame = f
                        self.n += 1
                        self.last_time = time.time()
            else:
                time.sleep(0.01)
        try:
            cap.release()
        except Exception:
            pass

    def alive(self):
        return self.ok and (time.time() - self.last_time) < CAMERA_TIMEOUT

    def restart(self):
        self.gen += 1          # old reader thread exits and releases its own handle
        self._open()

    def read(self, last_n):
        with self.lock:
            if self.frame is None or self.n == last_n:
                return None, last_n
            return self.frame.copy(), self.n

    def release(self):
        self.gen += 1


class CursorGlider:
    """Moves the real cursor toward a target ~100x/second with easing (fluid motion)."""

    def __init__(self, x, y):
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
        except Exception:
            pass
        self.x, self.y = float(x), float(y)
        self.tx, self.ty = self.x, self.y
        self.enabled = False
        self.failsafe = False
        self.running = True
        self.lock = threading.Lock()
        self._sent = (int(x), int(y))
        threading.Thread(target=self._loop, daemon=True).start()

    def set_target(self, x, y):
        with self.lock:
            self.tx, self.ty = x, y

    def jump(self, x, y):
        with self.lock:
            self.x, self.y = float(x), float(y)
            self.tx, self.ty = self.x, self.y
            self._sent = (int(x), int(y))

    def snap(self):
        with self.lock:
            self.x, self.y = self.tx, self.ty
            pos = (int(round(self.x)), int(round(self.y)))
            self._sent = pos
        try:
            pyautogui.moveTo(pos[0], pos[1], _pause=False)
        except pyautogui.FailSafeException:
            self.failsafe = True

    def stop(self):
        self.running = False

    def _loop(self):
        last = time.perf_counter()
        while self.running:
            time.sleep(0.008)
            now = time.perf_counter()
            dt = now - last
            last = now
            if not self.enabled:
                continue
            with self.lock:
                a = 1.0 - math.exp(-GLIDE_SPEED * dt)
                self.x += (self.tx - self.x) * a
                self.y += (self.ty - self.y) * a
                pos = (int(round(self.x)), int(round(self.y)))
            if pos != self._sent:
                self._sent = pos
                try:
                    pyautogui.moveTo(pos[0], pos[1], _pause=False)
                except pyautogui.FailSafeException:
                    self.failsafe = True
                    self.running = False


# ====================== Global hotkeys ======================
def key_down(vk):
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


class Hotkeys:
    """Polls Ctrl+Alt+<letter> with GetAsyncKeyState: works without window focus, no extra install."""

    def __init__(self, bindings):
        self.vk = {name: ord(letter.upper()) for name, letter in bindings.items()}
        self.prev = {name: False for name in bindings}

    def poll(self):
        fired = []
        mods = key_down(0x11) and key_down(0x12)      # Ctrl and Alt
        for name, vk in self.vk.items():
            now = mods and key_down(vk)
            if now and not self.prev[name]:
                fired.append(name)
            self.prev[name] = now
        return fired


# ====================== 3D geometry and gestures ======================
def d3(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (Z_WEIGHT * (a[2] - b[2])) ** 2)


def angle_at(a, b, c):
    """Angle (degrees) at joint b between a and c. Straight finger ~ 180."""
    v1 = (a[0] - b[0], a[1] - b[1], Z_WEIGHT * (a[2] - b[2]))
    v2 = (c[0] - b[0], c[1] - b[1], Z_WEIGHT * (c[2] - b[2]))
    n1 = math.sqrt(sum(x * x for x in v1))
    n2 = math.sqrt(sum(x * x for x in v2))
    if n1 < 1e-6 or n2 < 1e-6:
        return 180.0
    cosv = sum(x * y for x, y in zip(v1, v2)) / (n1 * n2)
    return math.degrees(math.acos(max(-1.0, min(1.0, cosv))))


FINGER_JOINTS = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))   # MCP, PIP, TIP


def palm_size(pts):
    return (d3(pts[0], pts[9]) + d3(pts[5], pts[17])) / 2


def pinch_ratio(pts, tip=8):
    """Thumb tip to a fingertip (8 index, 12 middle, 16 ring), relative to palm size."""
    return d3(pts[4], pts[tip]) / max(palm_size(pts), 1.0)


def finger_states(pts):
    return [angle_at(pts[m], pts[p], pts[t]) > EXT_ANGLE for m, p, t in FINGER_JOINTS]


PINCH_MODES = ("PINCH", "RPINCH", "MPINCH")
PINCH_FINGERS = (("PINCH", 0, 8), ("RPINCH", 1, 12), ("MPINCH", 2, 16))   # mode, finger index, tip landmark


def classify(pts, cur_mode, S):
    """PINCH (thumb+index) | RPINCH (thumb+middle) | MPINCH (thumb+ring) | PAUSED (fist) | SCROLL | CURSOR."""
    ext = finger_states(pts)                         # index, middle, ring, pinky
    ratio = pinch_ratio(pts)                         # thumb-index: also what the HUD / calibration use
    best, best_r, best_i = None, 9.0, 0
    for mode, i, tip in PINCH_FINGERS:
        if i > 0 and not EXTRA_PINCHES:
            continue
        r = ratio if i == 0 else pinch_ratio(pts, tip)
        near = r < S.pinch_on or (cur_mode == mode and r < S.pinch_off)
        if near and r < best_r:
            best, best_r, best_i = mode, r, i
    if best is not None:
        # The CLOSEST fingertip decides. If it fails the sanity checks, nothing counts as a pinch
        # (never fall back to a different click type).
        valid = any(e for j, e in enumerate(ext) if j != best_i)       # another finger up: a fist isn't a pinch
        if valid and best_i > 0:
            m, p, t = FINGER_JOINTS[best_i]
            valid = angle_at(pts[m], pts[p], pts[t]) >= PINCH_MIN_ANGLE   # tightly curled finger isn't pinching
            if best_i == 2 and ext[0] and ext[1]:                        # peace-sign scroll tucks thumb on ring
                valid = False
        if valid:
            return best, ratio
    if not any(ext):
        return "PAUSED", ratio
    if ext[0] and ext[1] and not ext[2] and not ext[3]:
        return "SCROLL", ratio
    return "CURSOR", ratio


class Track:
    """Debounced gesture state for one hand."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.mode, self.cand, self.cnt = "NO HAND", None, 0
        self.lost, self.ratio = 0, None

    def update(self, pts, S):
        raw, self.ratio = classify(pts, self.mode, S)
        self.lost = 0
        if raw == self.cand:
            self.cnt += 1
        else:
            self.cand, self.cnt = raw, 1
        need = CONFIRM_BY_MODE.get(self.cand, CONFIRM_FRAMES)
        if self.cnt >= need and self.cand != self.mode:
            old, self.mode = self.mode, self.cand
            return old
        return None

    def miss(self):
        self.lost += 1
        if self.lost > LOST_GRACE and self.mode != "NO HAND":
            self.reset()
            return True
        return False


# ====================== Hand selection / locking ======================
def make_hand(hl, label, w, h):
    pts = [(p.x * w, p.y * h, p.z * w) for p in hl.landmark]
    return {"pts": pts, "label": label, "palm": palm_size(pts), "x": pts[0][0]}


def select_hands(found, w, S):
    """Keep at most 2 hands that are big enough and (after calibration) your size."""
    if not found:
        return [], []
    biggest = max(f["palm"] for f in found)
    kept, ignored = [], []
    for f in found:
        frac = f["palm"] / w
        ok = frac >= MIN_PALM_FRAC and f["palm"] >= REL_SIZE_MIN * biggest
        if ok and OWNER_LOCK and S.owner_palm:
            ok = OWNER_SIZE_RANGE[0] * S.owner_palm <= frac <= OWNER_SIZE_RANGE[1] * S.owner_palm
        (kept if ok else ignored).append(f)
    kept.sort(key=lambda f: -f["palm"])
    ignored += kept[2:]
    return kept[:2], ignored


# ====================== Calibration wizard ======================
class Calibrator:
    STEPS = [
        ("open", "Hold your AIM hand OPEN, palm toward the camera"),
        ("pinch", "PINCH thumb + index together and hold"),
        ("tl", "TOP-LEFT of your RELAXED reach (elbow rested, small movement is fine)"),
        ("br", "BOTTOM-RIGHT of your RELAXED reach (same: small and lazy)"),
    ]
    TOUCH_STEPS = [
        STEPS[0], STEPS[1],
        ("tl", "Reach to where the TOP-LEFT corner of your screen would be (relax mode shrinks this for you)"),
        ("br", "Reach to where the BOTTOM-RIGHT corner of your screen would be"),
    ]
    RELAX_STEPS = [
        STEPS[0], STEPS[1],
        ("tl", "TOP-LEFT of your COMFORTABLE range (elbow rested, wrist only, do NOT stretch)"),
        ("br", "BOTTOM-RIGHT of your COMFORTABLE range (same: small, lazy, wrist tilt)"),
    ]
    READY, SAMPLE, MIN_SAMPLES = 1.5, 1.5, 8

    def __init__(self):
        self.active = False
        self.touch = False
        self.relax = False
        self.steps = self.STEPS
        self.i, self.t0, self.samples, self.data, self.note = 0, 0.0, [], {}, ""

    def start(self, now, touch=False, relax=False):
        self.active, self.i, self.t0 = True, 0, now
        self.touch = touch
        self.relax = bool(touch and relax)
        self.steps = self.RELAX_STEPS if self.relax else (self.TOUCH_STEPS if touch else self.STEPS)
        self.samples, self.data, self.note = [], {}, ""

    def cancel(self):
        self.active = False

    def progress(self, now):
        return max(0.0, min(1.0, (now - self.t0 - self.READY) / self.SAMPLE))

    def feed(self, now, sample):
        """sample = dict(ratio, palm, ax, ay) or None. Returns the collected data when finished."""
        e = now - self.t0
        if e < self.READY:
            return None
        if sample is None:
            self.t0, self.samples, self.note = now - self.READY, [], "Hand not visible"
            return None
        self.note = ""
        self.samples.append(sample)
        if e < self.READY + self.SAMPLE:
            return None
        if len(self.samples) < self.MIN_SAMPLES:
            self.t0, self.samples, self.note = now, [], "Too few samples, retrying"
            return None
        key = self.steps[self.i][0]
        self.data[key] = {k: float(np.median([s[k] for s in self.samples]))
                          for k in ("ratio", "palm", "ax", "ay")}
        self.i += 1
        self.samples, self.t0 = [], now
        if self.i >= len(self.steps):
            self.active = False
            return self.data
        return None


def apply_calibration(data, S, touch=False, relax=False):
    """Turn calibration samples into settings. Returns (ok, message)."""
    o, p = data["open"]["ratio"], data["pinch"]["ratio"]
    if o - p < 0.15:
        return False, "Open and pinch looked too similar. Press Ctrl+Alt+K and try again."
    on = p + 0.25 * (o - p)
    off = p + 0.45 * (o - p)
    x0, x1 = sorted((data["tl"]["ax"], data["br"]["ax"]))
    y0, y1 = sorted((data["tl"]["ay"], data["br"]["ay"]))
    comfy = bool(touch and relax)       # relaxed mode: the box is a COMFORTABLE range, small is fine
    min_x, min_y = (MIN_RANGE_X, MIN_RANGE_Y) if comfy else (0.15, 0.10)
    if x1 - x0 < min_x or y1 - y0 < min_y:
        return False, "Range too small to measure. Press Ctrl+Alt+K and move your hand a little more."
    shrink = 0.0 if comfy else 0.04    # (absolute modes pull the zone in so screen edges are easy to reach)
    S.pinch_on, S.pinch_off = on, off
    zx = (x0 + shrink * (x1 - x0), x1 - shrink * (x1 - x0))
    zy = (y0 + shrink * (y1 - y0), y1 - shrink * (y1 - y0))
    if touch:                      # air touch has its own reach box
        S.tzone_x, S.tzone_y, S.touch_calibrated = zx, zy, True
        S.relax_cal = comfy
    else:
        S.zone_x, S.zone_y = zx, zy
    S.owner_palm = data["open"]["palm"]
    S.calibrated = True
    S.save()
    return True, "Calibration saved"


# ====================== Effortless mode: motion, power, feedback ======================
class RelativeMotion:
    """Trackpad-style motion: hand movement -> cursor movement, with pointer acceleration.

    * Rest your elbow and move only your wrist: small movements are enough (REACH_BOOST).
    * Slow = precise, fast flick = crosses the screen (ACCEL_MIN .. ACCEL_MAX).
    * Scale-invariant: movement is corrected by hand size, so sitting nearer/farther feels the same.
    * Nothing is absolute, so lowering / raising your hand never makes the cursor jump.
    The hand position is smoothed in screen-like units (same scale as v4), so MIN_CUTOFF / BETA
    keep behaving the way you already tuned them.
    """

    def __init__(self):
        self.fx = OneEuro(MIN_CUTOFF, BETA)
        self.fy = OneEuro(MIN_CUTOFF, BETA)
        self.prev = None
        self.palm = None
        self.abs = AbsoluteMotion()          # used by air-touch mode
        self.relax = RelaxMotion()           # used by relaxed air-touch mode

    def reset(self):
        self.fx.reset()
        self.fy.reset()
        self.prev = None
        self.palm = None
        self.abs.reset()
        self.relax.reset()

    def step(self, ax, ay, palm, fw, fh, S, now, zone_x=None, zone_y=None, boost=None, accel_max=None, cutoff=None, beta=None):
        """Feed the hand anchor (camera px) EVERY frame. Returns the cursor delta (screen px).
        The caller decides whether to apply it (so pausing / clicking never causes a jump later)."""
        zx_, zy_ = zone_x or S.zone_x, zone_y or S.zone_y
        if cutoff is not None:
            self.fx.mc = self.fy.mc = cutoff
            self.fx.b = self.fy.b = beta
        zw = max((zx_[1] - zx_[0]) * fw, 1.0)
        zh = max((zy_[1] - zy_[0]) * fh, 1.0)
        vx = self.fx(ax * SCREEN_W / zw, now)
        vy = self.fy(ay * SCREEN_H / zh, now)
        self.palm = palm if self.palm is None else 0.9 * self.palm + 0.1 * palm
        if self.prev is None:
            self.prev = (vx, vy)
            return 0.0, 0.0
        dx, dy = vx - self.prev[0], vy - self.prev[1]
        self.prev = (vx, vy)
        if math.hypot(dx, dy) > GLITCH_FRAC * SCREEN_W:      # tracker glitch, not a real movement
            return 0.0, 0.0
        speed = math.hypot(self.fx.dx, self.fy.dx)           # filtered speed, screen-px/s equivalent
        t = min(1.0, speed / ACCEL_SPEED)
        accel = ACCEL_MIN + ((accel_max or ACCEL_MAX) - ACCEL_MIN) * t * t
        nominal = (S.owner_palm or DEFAULT_PALM_FRAC) * fw
        corr = min(2.0, max(0.5, nominal / max(self.palm, 1.0)))
        k = (boost or REACH_BOOST) * accel * corr
        return dx * k, dy * k


# ====================== Air touch: real Windows touch input ======================
class _PT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int32), ("top", ctypes.c_int32),
                ("right", ctypes.c_int32), ("bottom", ctypes.c_int32)]


class POINTER_INFO(ctypes.Structure):
    _fields_ = [("pointerType", ctypes.c_uint32), ("pointerId", ctypes.c_uint32),
                ("frameId", ctypes.c_uint32), ("pointerFlags", ctypes.c_uint32),
                ("sourceDevice", ctypes.c_void_p), ("hwndTarget", ctypes.c_void_p),
                ("ptPixelLocation", _PT), ("ptHimetricLocation", _PT),
                ("ptPixelLocationRaw", _PT), ("ptHimetricLocationRaw", _PT),
                ("dwTime", ctypes.c_uint32), ("historyCount", ctypes.c_uint32),
                ("InputData", ctypes.c_int32), ("dwKeyStates", ctypes.c_uint32),
                ("PerformanceCount", ctypes.c_uint64), ("ButtonChangeType", ctypes.c_uint32)]


class POINTER_TOUCH_INFO(ctypes.Structure):
    _fields_ = [("pointerInfo", POINTER_INFO), ("touchFlags", ctypes.c_uint32),
                ("touchMask", ctypes.c_uint32), ("rcContact", _RECT), ("rcContactRaw", _RECT),
                ("orientation", ctypes.c_uint32), ("pressure", ctypes.c_uint32)]


class TouchInjector:
    """Sends REAL Windows touch input (InjectTouchInput): taps, drags and swipes happen without
    moving the mouse cursor. The same thread eases the virtual finger (what the ring shows) and
    keeps a held touch alive with regular updates. Call init() once; it returns False when
    touch injection is not available (older Windows, not Windows)."""
    F_INRANGE, F_INCONTACT, F_DOWN, F_UPDATE, F_UP = 0x2, 0x4, 0x10000, 0x20000, 0x40000

    def __init__(self):
        self.available = False
        self._tried = False
        self._u = None
        self.error = ""
        self.fail = 0
        self.x = self.y = self.tx = self.ty = 0.0
        self.contact = False
        self.release_at = None
        self.running = True
        self.lock = threading.RLock()

    def init(self):
        if self._tried:
            return self.available
        self._tried = True
        try:
            u = ctypes.windll.user32
            u.InitializeTouchInjection.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
            u.InitializeTouchInjection.restype = ctypes.c_int
            u.InjectTouchInput.argtypes = [ctypes.c_uint32, ctypes.POINTER(POINTER_TOUCH_INFO)]
            u.InjectTouchInput.restype = ctypes.c_int
            if u.InitializeTouchInjection(1, TOUCH_FEEDBACK):
                self._u = u
                self.available = True
                threading.Thread(target=self._loop, daemon=True).start()
        except Exception as e:
            self.error = str(e)
        return self.available

    @staticmethod
    def _clamp(x, y):
        m = TOUCH_EDGE_MARGIN
        return min(max(x, m), SCREEN_W - 1 - m), min(max(y, m), SCREEN_H - 1 - m)

    def set_target(self, x, y):
        with self.lock:
            self.tx, self.ty = self._clamp(x, y)

    def jump(self, x, y):
        with self.lock:
            x, y = self._clamp(x, y)
            self.x = self.tx = x
            self.y = self.ty = y

    def down(self, x, y):
        """Touch down at (x, y). Returns False if a touch is already held or injection failed."""
        with self.lock:
            if not self.available or self.contact:
                return False
            self.jump(x, y)
            if not self._send(self.F_DOWN | self.F_INRANGE | self.F_INCONTACT):
                return False
            self.contact, self.release_at = True, None
            return True

    def long_press(self, x, y, seconds):
        if self.down(x, y):
            with self.lock:
                self.release_at = time.time() + seconds
            return True
        return False

    def up(self):
        with self.lock:
            if self.contact:
                self._send(self.F_UP)
                self.contact, self.release_at = False, None

    def stop(self):
        self.up()
        self.running = False

    def _send(self, flags):
        c = POINTER_TOUCH_INFO()
        pi = c.pointerInfo
        pi.pointerType = 2                       # PT_TOUCH
        pi.pointerId = 0
        pi.pointerFlags = flags
        x, y = int(round(self.x)), int(round(self.y))
        pi.ptPixelLocation.x, pi.ptPixelLocation.y = x, y
        c.touchMask = 0x1 | 0x2 | 0x4            # contact area | orientation | pressure
        c.rcContact.left, c.rcContact.right = x - 4, x + 4
        c.rcContact.top, c.rcContact.bottom = y - 4, y + 4
        c.orientation = 90
        c.pressure = 512
        try:
            ok = bool(self._u.InjectTouchInput(1, ctypes.byref(c)))
        except Exception as e:
            ok, self.error = False, str(e)
        if ok:
            self.fail = 0
        else:
            self.fail += 1
            if not self.error:
                self.error = "InjectTouchInput failed (a protected/admin window can block touch)"
        return ok

    def _loop(self):
        last = time.perf_counter()
        last_send = 0.0
        while self.running:
            time.sleep(0.008)
            now = time.perf_counter()
            dt = now - last
            last = now
            with self.lock:
                a = 1.0 - math.exp(-TOUCH_GLIDE_SPEED * dt)
                self.x += (self.tx - self.x) * a
                self.y += (self.ty - self.y) * a
                if not self.contact:
                    continue
                if self.release_at is not None and time.time() >= self.release_at:
                    self._send(self.F_UP)
                    self.contact, self.release_at = False, None
                elif now - last_send >= 0.012:           # also the keep-alive for a held touch
                    last_send = now
                    self._send(self.F_UPDATE | self.F_INRANGE | self.F_INCONTACT)
                    if self.fail > 20:                   # injection keeps failing: give up this touch
                        self.contact, self.release_at = False, None


def _smooth01(t):
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t)


class RelaxMotion:
    """Relaxed air-touch pointing: a really good laptop trackpad for your wrist.

    * COMFORT RANGE per axis: the range you calibrated (X and Y separately) spans the whole screen at
      normal hand speed. Wrist tilt (up/down) moves the hand less in the camera image than wrist
      swing (left/right), so every axis gets its own scale: neither needs more effort than the other.
    * SPEED-ADAPTIVE GAIN: very slow = precise (RELAX_GAIN_SLOW), medium = about 1:1, quick flicks =
      far (RELAX_GAIN_FAST). Smooth and bounded. Speed is measured in comfortable-range widths per
      second, so a vertical flick and a horizontal flick feel the same.
    * EDGE ASSIST: the gain rises smoothly near the screen edges (top/bottom more than left/right). It
      depends only on WHERE the finger is, never on the direction of travel, so there are no jumps,
      jitter returns to the same spot (no ratchet, no drift), and leaving an edge is never harder
      than approaching it. The finger is clamped, not wound up: it can't get stuck at an edge.
    * The finger position lives here and survives reset() (fist clutch, hand lost, camera hiccup).
    """

    def __init__(self):
        self.fx = OneEuro(RELAX_MIN_CUTOFF, RELAX_BETA)
        self.fy = OneEuro(RELAX_MIN_CUTOFF, RELAX_BETA)
        self.x, self.y = SCREEN_W / 2.0, SCREEN_H / 2.0
        self.prev = None            # last filtered hand position (comfort units: 1000 = the whole range)
        self.prev_t = None
        self.palm = None
        self.speed = 0.0            # smoothed hand speed, comfortable ranges per second
        self.info = {}

    def reset(self):
        """Clutch / hand lost: forget the hand but KEEP the finger where it is."""
        self.fx.reset()
        self.fy.reset()
        self.prev = self.prev_t = self.palm = None
        self.speed = 0.0

    @staticmethod
    def bounds():
        m = TOUCH_EDGE_MARGIN
        return m, SCREEN_W - 1 - m, m, SCREEN_H - 1 - m

    def set_pos(self, x, y):
        lo_x, hi_x, lo_y, hi_y = self.bounds()
        self.x, self.y = min(max(x, lo_x), hi_x), min(max(y, lo_y), hi_y)

    def move(self, dx, dy):
        self.set_pos(self.x + dx, self.y + dy)

    @staticmethod
    def ranges(S, fw, fh):
        """The comfortable hand range in camera px that spans the whole screen at normal speed."""
        wx = max(S.tzone_x[1] - S.tzone_x[0], 1e-3)
        wy = max(S.tzone_y[1] - S.tzone_y[0], 1e-3)
        if not S.relax_cal:                 # old calibration = a stretched reach: shrink it to a comfortable one
            wx *= LEGACY_RANGE_X
            wy *= LEGACY_RANGE_Y
        return max(wx, MIN_RANGE_X) * fw, max(wy, MIN_RANGE_Y) * fh

    @staticmethod
    def speed_gain(speed):
        """Pointer-acceleration curve. Returns (gain, t) with t in 0..1 = how 'fast' the movement is."""
        sq = speed * speed
        t = sq / (sq + RELAX_SPEED_MID * RELAX_SPEED_MID)
        return RELAX_GAIN_SLOW + (RELAX_GAIN_FAST - RELAX_GAIN_SLOW) * t, t

    @staticmethod
    def edge_gain(p, lo, hi, zone, assist, t):
        """Gain multiplier near an edge. Depends on position only (so it is reversible). Returns (gain, proximity 0..1)."""
        if zone <= 0:
            return 1.0, 0.0
        prox = 1.0 - min(p - lo, hi - p) / zone
        s = _smooth01(prox)
        w = EDGE_ASSIST_SLOW + (1.0 - EDGE_ASSIST_SLOW) * t
        return 1.0 + assist * s * w, max(0.0, min(1.0, prox))

    def edge_state(self):
        lo_x, hi_x, lo_y, hi_y = self.bounds()
        flags = []
        if self.y - lo_y < EDGE_ZONE_Y * SCREEN_H:
            flags.append("TOP")
        if hi_y - self.y < EDGE_ZONE_Y * SCREEN_H:
            flags.append("BOTTOM")
        if self.x - lo_x < EDGE_ZONE_X * SCREEN_W:
            flags.append("LEFT")
        if hi_x - self.x < EDGE_ZONE_X * SCREEN_W:
            flags.append("RIGHT")
        at = self.x <= lo_x + 0.5 or self.x >= hi_x - 0.5 or self.y <= lo_y + 0.5 or self.y >= hi_y - 0.5
        return flags, at

    def step(self, ax, ay, palm, fw, fh, S, now):
        """Feed the hand anchor (camera px) EVERY frame. Returns the finger delta (screen px); the caller
        decides whether to apply it with move() (pinching / pausing never cause a jump later)."""
        rx, ry = self.ranges(S, fw, fh)
        ux, uy = self.fx(ax * 1000.0 / rx, now), self.fy(ay * 1000.0 / ry, now)
        self.palm = palm if self.palm is None else 0.9 * self.palm + 0.1 * palm
        if self.prev is None:
            self.prev, self.prev_t = (ux, uy), now
            self.speed = 0.0
            return 0.0, 0.0
        dux, duy = ux - self.prev[0], uy - self.prev[1]
        dt = max(now - self.prev_t, 1e-3)
        self.prev, self.prev_t = (ux, uy), now
        if math.hypot(dux * SCREEN_W, duy * SCREEN_H) / 1000.0 > GLITCH_FRAC * SCREEN_W:
            return 0.0, 0.0                                   # tracker glitch, not a real movement
        inst = math.hypot(dux, duy) / 1000.0 / dt
        self.speed += 0.5 * (inst - self.speed)
        mult, t = self.speed_gain(self.speed)
        nominal = (S.owner_palm or DEFAULT_PALM_FRAC) * fw
        corr = min(2.0, max(0.5, nominal / max(self.palm, 1.0)))     # sitting nearer / farther feels the same
        lo_x, hi_x, lo_y, hi_y = self.bounds()
        egx, _ = self.edge_gain(self.x, lo_x, hi_x, EDGE_ZONE_X * SCREEN_W, EDGE_ASSIST_X, t)
        egy, _ = self.edge_gain(self.y, lo_y, hi_y, EDGE_ZONE_Y * SCREEN_H, EDGE_ASSIST_Y, t)
        k = mult * S.sens * corr
        dx = dux / 1000.0 * SCREEN_W * k * egx
        dy = duy / 1000.0 * SCREEN_H * k * egy
        sp = math.hypot(dx, dy)
        if sp <= RELAX_DEADZONE:
            dx = dy = 0.0                                     # soft threshold: continuous, no jump
        else:
            f = (sp - RELAX_DEADZONE) / sp
            dx, dy = dx * f, dy * f
            if sp - RELAX_DEADZONE > RELAX_MAX_STEP:
                f = RELAX_MAX_STEP / (sp - RELAX_DEADZONE)
                dx, dy = dx * f, dy * f
        self.info = {"speed": self.speed, "mult": mult, "rx": rx, "ry": ry, "egx": egx, "egy": egy,
                     "gx": SCREEN_W / rx * k * egx, "gy": SCREEN_H / ry * k * egy}
        return dx, dy


class AbsoluteMotion:
    """Air touch: your hand's position inside your reach box maps straight onto the screen,
    like a finger on glass. Nothing is relative, so the virtual finger is always exactly where
    your hand points."""

    def __init__(self):
        self.fx = OneEuro(TOUCH_MIN_CUTOFF, TOUCH_BETA)
        self.fy = OneEuro(TOUCH_MIN_CUTOFF, TOUCH_BETA)
        self.first = True
        self.was_first = False
        self.raw = (0.0, 0.0)            # unfiltered target (used to tell a tap from a real drag)

    def reset(self):
        self.fx.reset()
        self.fy.reset()
        self.first = True

    def step(self, ax, ay, fw, fh, S, now):
        zx, zy = S.tzone_x, S.tzone_y
        u = min(1.0, max(0.0, (ax / fw - zx[0]) / max(zx[1] - zx[0], 1e-3)))
        v = min(1.0, max(0.0, (ay / fh - zy[0]) / max(zy[1] - zy[0], 1e-3)))
        m = TOUCH_EDGE_MARGIN
        x = m + u * (SCREEN_W - 1 - 2 * m)
        y = m + v * (SCREEN_H - 1 - 2 * m)
        self.raw = (x, y)
        self.was_first, self.first = self.first, False
        return self.fx(x, now), self.fy(y, now)


class History:
    """Short memory of where the cursor was, so a click lands where you AIMED, not where
    the hand drifted to while the fingers were closing."""

    def __init__(self, keep=1.0):
        self.d = collections.deque()
        self.keep = keep

    def clear(self):
        self.d.clear()

    def add(self, t, x, y):
        self.d.append((t, x, y))
        while self.d and t - self.d[0][0] > self.keep:
            self.d.popleft()

    def at(self, t):
        """Cursor position at time t (newest sample not later than t, else the oldest we have)."""
        if not self.d:
            return None
        best = self.d[0]
        for s in self.d:
            if s[0] <= t:
                best = s
            else:
                break
        return best[1], best[2]


def is_open_palm(pts):
    return all(finger_states(pts))


class Power:
    """ASLEEP <-> AWAKE.
    Wake:  hold an open palm (fairly still) for WAKE_HOLD seconds.
    Sleep: no hand for SLEEP_IDLE seconds, or a fist held for SLEEP_FIST_HOLD seconds.
    """

    def __init__(self, awake=False):
        self.awake = awake
        self.last_hand = time.time()
        self._clear()

    def _clear(self):
        self.palm_since = self.palm_seen = self.palm_anchor = None
        self.fist_since = None

    def set(self, awake, now):
        self.awake = awake
        self.last_hand = now
        self._clear()

    def wake_progress(self, now):
        if self.palm_since is None:
            return 0.0
        return max(0.0, min(1.0, (now - self.palm_since) / WAKE_HOLD))

    def feed(self, now, hand):
        """hand = the hand to judge (dict with pts/palm) or None. Returns 'wake', 'sleep' or None."""
        if hand is not None:
            self.last_hand = now
        if not self.awake:
            return self._feed_asleep(now, hand)
        if SLEEP_IDLE and now - self.last_hand > SLEEP_IDLE:
            self.set(False, now)
            return "sleep"
        if SLEEP_FIST_HOLD and hand is not None and not any(finger_states(hand["pts"])):
            if self.fist_since is None:
                self.fist_since = now
            elif now - self.fist_since >= SLEEP_FIST_HOLD:
                self.set(False, now)
                return "sleep"
        else:
            self.fist_since = None
        return None

    def _feed_asleep(self, now, hand):
        if not AUTO_WAKE:
            return None
        if hand is not None and is_open_palm(hand["pts"]):
            wrist = hand["pts"][0]
            moved = (self.palm_anchor is not None and
                     math.hypot(wrist[0] - self.palm_anchor[0], wrist[1] - self.palm_anchor[1])
                     > 0.8 * hand["palm"])
            if self.palm_since is None or moved:           # waving around is not a wake gesture
                self.palm_since, self.palm_anchor = now, wrist
            self.palm_seen = now
            if now - self.palm_since >= WAKE_HOLD:
                self.set(True, now)
                return "wake"
        elif self.palm_since is not None and now - self.palm_seen > WAKE_GRACE:
            self._clear()
        return None


class Sound:
    """Tiny non-blocking beeps (Windows). Silent anywhere else."""
    PATTERNS = {"wake": [(660, 70), (990, 90)], "sleep": [(740, 70), (480, 110)],
                "error": [(300, 160)], "click": [(1500, 15)]}

    def __init__(self, enabled=True):
        self.ws = None
        if enabled:
            try:
                import winsound
                self.ws = winsound
            except Exception:
                pass

    def play(self, name):
        if self.ws is not None and name in self.PATTERNS:
            threading.Thread(target=self._run, args=(self.PATTERNS[name],), daemon=True).start()

    def _run(self, pattern):
        for f, ms in pattern:
            try:
                self.ws.Beep(f, ms)
            except Exception:
                return


class Halo:
    """A small click-through ring that follows the REAL cursor, so you get feedback where your
    eyes are (not in the camera window). The ring shrinks as you close a pinch.
    Runs in its own thread with its own tkinter window; if tkinter is missing it just stays off."""
    SIZE = 76
    KEY = "#010203"                      # transparent colour
    COL = {"idle": "#00dcff", "pinch": "#ffbe00", "down": "#ffbe00", "drag": "#78ff78",
           "scroll": "#78ff78", "frozen": "#ff3c3c", "rclick": "#ffbe00", "mclick": "#78ff78", "tap": "#ffbe00"}

    def __init__(self, enabled=True):
        self.state = ("off", 0.0)
        self.pos = None                  # None = follow the real cursor; (x, y) = follow the virtual finger
        self.flash_kind, self.flash_until = None, 0.0
        self.running = enabled
        if enabled:
            threading.Thread(target=self._run, daemon=True).start()

    def set(self, kind, progress=0.0):
        self.state = (kind, float(progress))

    def set_pos(self, xy):
        self.pos = xy

    def flash(self, kind, seconds=0.28):
        self.flash_kind, self.flash_until = kind, time.time() + seconds

    def stop(self):
        self.running = False

    @staticmethod
    def _click_through(root):
        try:
            user32 = ctypes.windll.user32
            root.update_idletasks()
            hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
            style = user32.GetWindowLongW(hwnd, -20)
            # LAYERED | TRANSPARENT (click-through) | TOOLWINDOW | NOACTIVATE
            user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80 | 0x08000000)
        except Exception:
            pass

    def _run(self):
        try:
            import ctypes.wintypes
            import tkinter as tk
            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-transparentcolor", self.KEY)
            root.configure(bg=self.KEY)
            size = self.SIZE
            root.geometry(f"{size}x{size}+-400+-400")
            cv = tk.Canvas(root, width=size, height=size, bg=self.KEY, highlightthickness=0, bd=0)
            cv.pack()
            self._click_through(root)
            pt = ctypes.wintypes.POINT()
        except Exception as e:
            print("Cursor halo disabled:", e)
            return
        c = size // 2
        last = [None]

        def ring(r, col, width=2):
            cv.create_oval(c - r, c - r, c + r, c + r, outline=col, width=width)

        def draw(kind, prog):
            cv.delete("all")
            col = self.COL.get(kind, "#00dcff")
            if kind == "idle":
                ring(16, col)
            elif kind == "pinch":
                ring(20 - 12 * prog, col, 3)
            elif kind == "down":
                cv.create_oval(c - 9, c - 9, c + 9, c + 9, fill=col, outline=col)
                ring(17, col)
            elif kind == "drag":
                ring(13, col, 4)
                cv.create_oval(c - 4, c - 4, c + 4, c + 4, fill=col, outline=col)
            elif kind == "scroll":
                ring(16, col)
                cv.create_line(c - 6, c - 5, c, c - 11, c + 6, c - 5, fill=col, width=3)
                cv.create_line(c - 6, c + 5, c, c + 11, c + 6, c + 5, fill=col, width=3)
            elif kind == "frozen":
                ring(16, col, 3)
                cv.create_line(c - 4, c - 7, c - 4, c + 7, fill=col, width=3)
                cv.create_line(c + 4, c - 7, c + 4, c + 7, fill=col, width=3)
            elif kind in ("rclick", "mclick"):
                ring(24, col, 3)
                cv.create_text(c, c, text="R" if kind == "rclick" else "M", fill=col,
                               font=("Segoe UI", 13, "bold"))
            elif kind == "tap":
                ring(24, col, 3)
                cv.create_oval(c - 7, c - 7, c + 7, c + 7, fill=col, outline=col)

        def tick():
            if not self.running:
                root.destroy()
                return
            try:
                kind, prog = self.state
                if self.flash_kind and time.time() < self.flash_until:
                    kind, prog = self.flash_kind, 1.0
                if kind == "off":
                    if last[0] != "off":
                        root.geometry("+-400+-400")
                        cv.delete("all")
                        last[0] = "off"
                else:
                    if self.pos is not None:
                        hx, hy = self.pos
                    else:
                        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                        hx, hy = pt.x, pt.y
                    root.geometry(f"+{int(hx) - c}+{int(hy) - c}")
                    key = (kind, round(prog, 1))
                    if key != last[0]:
                        draw(kind, prog)
                        last[0] = key
            except Exception as e:
                print("Cursor halo stopped:", e)
                root.destroy()
                return
            root.after(16, tick)

        root.after(16, tick)
        try:
            root.mainloop()
        except Exception:
            pass


# ====================== Floating HUD (separate always-on-top status window) ======================
# Architecture: the camera loop NEVER touches the GUI. Every ~66 ms it builds a small snapshot (plain
# strings / numbers, see hud_snapshot) and hands it to JarvisHUD.publish(), which only swaps a reference
# under a lock (latest-wins, never blocks, never grows a backlog). The HUD lives in its own thread with
# its own tkinter window; only that thread touches tkinter objects (same pattern as Halo). Commands
# (show / hide / corner / stop) travel through a thread-safe queue. If tkinter is missing or anything in
# the HUD fails, the HUD switches itself off and JARVIS keeps running.
class RateMeter:
    """Events per second over the last second (used for the processing FPS)."""

    def __init__(self, window=1.0):
        self.window = window
        self.t = collections.deque(maxlen=240)

    def tick(self, now):
        self.t.append(now)

    def rate(self, now):
        while self.t and now - self.t[0] > self.window:
            self.t.popleft()
        if len(self.t) < 2:
            return None
        span = self.t[-1] - self.t[0]
        return (len(self.t) - 1) / span if span > 1e-6 else None


class CounterRate:
    """Turns a growing counter (frames captured so far) into a rate, refreshed every half second."""

    def __init__(self):
        self.n0 = self.t0 = None
        self.value = None

    def update(self, n, now):
        if self.t0 is None:
            self.n0, self.t0 = n, now
            return None
        if now - self.t0 >= 0.5:
            self.value = (n - self.n0) / (now - self.t0)
            self.n0, self.t0 = n, now
        return self.value


def _clip(text, n):
    text = str(text)
    return text if len(text) <= n else text[:n - 1] + "…"


def _fmt(v, spec, none="—"):
    return none if v is None else format(v, spec)


def _gesture_text(d_mode, touch_mode):
    table = {
        "NO HAND": ("NONE", ""),
        "CURSOR": ("POINT", "hover"),
        "PINCH": ("PINCH", "touch · drag" if touch_mode else "click · drag"),
        "RPINCH": ("THUMB + MIDDLE", "press & hold" if touch_mode else "right-click"),
        "MPINCH": ("THUMB + RING", "unassigned" if touch_mode else "middle-click"),
        "SCROLL": ("TWO FINGERS", "scroll"),
        "PAUSED": ("FIST", "clutch"),
    }
    return table.get(d_mode, (_clip(d_mode, 16), ""))


def hud_snapshot(*, now, awake, cam_ok, cam_connecting, cam_index, cam_fps, proc_fps, infer_ms,
                 hand_seen, n_ignored, d_mode, d_lost, m_mode, touch_mode, relax,
                 cal_active, cal_step, cal_total, wake_progress, sleep_in,
                 mouse_down, locked, scroll_touching, touch_contact,
                 sens, speed, gain, finger, note):
    """Pure function: raw application state (plain values) -> display-ready snapshot for the HUD.
    Every field comes from real application state; nothing is invented. Levels: ok / dim / warn / bad."""
    s = {"t": now}
    s["active"] = ("ACTIVE", "ok") if awake else ("INACTIVE", "dim")
    if touch_mode:
        s["mode"] = "AIR TOUCH · RELAX" if relax else "AIR TOUCH · ABSOLUTE"
    else:
        s["mode"] = "CURSOR · TRACKPAD"

    if cam_ok:
        s["cam"] = ("CONNECTED", "ok", "#%d" % cam_index)
    elif cam_connecting:
        s["cam"] = ("CONNECTING", "warn", "#%d" % cam_index)
    else:
        s["cam"] = ("DISCONNECTED", "bad", "retrying")

    ign = ("%d ignored" % n_ignored) if n_ignored else ""
    if not cam_ok:
        s["hand"] = ("NOT DETECTED", "dim", "no camera")
    elif hand_seen:
        s["hand"] = ("DETECTED", "ok", ign)
    else:
        s["hand"] = ("NOT DETECTED", "dim", ign)

    if not cam_ok:
        s["track"] = ("NO CAMERA", "bad")
    elif cal_active:
        s["track"] = ("CALIBRATING", "warn")
    elif not awake:
        s["track"] = ("SCANNING", "dim") if hand_seen else ("STANDBY", "dim")
    elif d_mode != "NO HAND":
        s["track"] = ("RECOVERING", "warn") if d_lost > 0 else ("LOCKED", "ok")
    else:
        s["track"] = ("ACQUIRING", "warn") if hand_seen else ("SEARCHING", "dim")

    glabel, ghint = _gesture_text(d_mode, touch_mode)
    if not cam_ok:
        s["gesture"] = ("—", "dim", "")
    elif not awake and not cal_active:
        if wake_progress > 0:
            s["gesture"] = ("OPEN PALM", "ok", "waking %d%%" % int(wake_progress * 100))
        else:
            s["gesture"] = ("—", "dim", "")
    elif d_mode == "NO HAND":
        s["gesture"] = (glabel, "dim", ghint)
    else:
        s["gesture"] = (glabel, "warn" if d_mode == "PAUSED" else "ok", ghint)

    if not cam_ok:
        s["state"] = ("CAMERA LOST", "bad")
    elif cal_active:
        s["state"] = ("CALIBRATING · step %d/%d" % (cal_step, cal_total), "warn")
    elif not awake:
        if wake_progress > 0:
            s["state"] = ("WAKING · %d%%" % int(wake_progress * 100), "warn")
        else:
            s["state"] = ("STANDBY · palm to wake", "dim")
    elif m_mode == "PAUSED":
        s["state"] = ("FROZEN · 2nd hand fist", "warn")
    elif touch_mode and scroll_touching:
        s["state"] = ("EXECUTING · scrolling", "ok")
    elif mouse_down:
        verb = "touch down" if touch_mode else "button down"
        s["state"] = ("EXECUTING · " + ("dragging" if not locked else verb), "ok")
    elif touch_mode and touch_contact:
        s["state"] = ("EXECUTING · press & hold", "ok")
    elif d_mode == "PAUSED":
        s["state"] = ("CLUTCH · finger held", "warn")
    elif d_mode == "SCROLL":
        s["state"] = ("READY · move hand to scroll", "dim")
    elif d_mode == "NO HAND":
        s["state"] = ("WAITING FOR HAND", "dim")
    else:
        s["state"] = ("WAITING FOR GESTURE", "dim")

    if cam_ok:
        s["proc"] = _fmt(proc_fps, ".0f")
        s["camfps"] = _fmt(cam_fps, ".0f")
        s["infer"] = _fmt(infer_ms, ".0f") + (" ms" if infer_ms is not None else "")
    else:                                                    # no camera: never show old numbers as if they were live
        s["proc"] = s["camfps"] = s["infer"] = "—"

    if touch_mode and relax:
        s["move"] = ("RELATIVE · ADAPTIVE", "ok")
        s["move_a"] = "sens ×%.2f · gain %s · %s" % (
            sens, ("×%.2f" % gain) if gain is not None else "—", ("%.2f/s" % speed) if speed is not None else "—")
    elif touch_mode:
        s["move"] = ("ABSOLUTE · HAND = POSITION", "ok")
        s["move_a"] = "reach box mapped to the screen"
    else:
        s["move"] = ("RELATIVE · ACCELERATED", "ok")
        s["move_a"] = "accel ×%.1f to ×%.1f" % (ACCEL_MIN, ACCEL_MAX)
    s["move_b"] = ("finger  %d, %d" % (finger[0], finger[1])) if (touch_mode and finger is not None) else ""

    if note:
        s["foot"] = (_clip(note, 44), "warn")
    elif sleep_in is not None and awake:
        s["foot"] = ("auto-sleep in %d s" % int(math.ceil(sleep_in)), "dim")
    else:
        s["foot"] = ("", "dim")
    return s


def hud_placeholder(age):
    """What the HUD shows when it has no fresh data (nothing yet, or the main loop stopped updating)."""
    s = {"t": 0.0, "active": ("INITIALIZING", "dim") if age is None else ("NO SIGNAL", "warn"),
         "mode": "—", "cam": ("—", "dim", ""), "hand": ("—", "dim", ""), "gesture": ("—", "dim", ""),
         "state": ("—", "dim"), "track": ("—", "dim"), "proc": "—", "camfps": "—", "infer": "—",
         "move": ("—", "dim"), "move_a": "", "move_b": ""}
    s["foot"] = (("waiting for JARVIS…", "dim") if age is None
                 else ("JARVIS is not responding · %d s" % int(age), "warn"))
    return s


class _Win32:
    """The few Win32 calls the HUD needs. Uses its own private user32 handle (so it cannot change how other
    parts of the program call user32). Every call is guarded: off Windows, or on any error, it does nothing."""
    VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12

    def __init__(self):
        self.u = self.wt = None
        try:
            import ctypes.wintypes as wt
            u = ctypes.WinDLL("user32")
            u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
            u.GetWindowLongW.restype = ctypes.c_long
            u.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
            u.SetWindowLongW.restype = ctypes.c_long
            u.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
            u.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            u.GetParent.argtypes = [wt.HWND]
            u.GetParent.restype = wt.HWND
            u.GetAsyncKeyState.argtypes = [ctypes.c_int]
            u.GetAsyncKeyState.restype = ctypes.c_short
            u.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
            self.u, self.wt = u, wt
        except Exception:
            self.u = self.wt = None

    def key_down(self, vk):
        if not self.u or not vk:
            return False
        try:
            return bool(self.u.GetAsyncKeyState(vk) & 0x8000)
        except Exception:
            return False

    def hwnd(self, root):
        if not self.u:
            return None
        try:
            root.update_idletasks()
            wid = root.winfo_id()
            return self.u.GetParent(wid) or wid
        except Exception:
            return None

    def make_passive(self, hwnd):
        """LAYERED | TRANSPARENT (clicks and touches pass through) | TOOLWINDOW (no taskbar button) | NOACTIVATE (never takes focus)."""
        if not (self.u and hwnd):
            return
        try:
            st = self.u.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF
            val = (st | 0x80000 | 0x20 | 0x80 | 0x08000000) & 0xFFFFFFFF
            self.u.SetWindowLongW(hwnd, -20, val - 0x100000000 if val >= 0x80000000 else val)
        except Exception:
            pass

    def round_corners(self, hwnd):
        if not hwnd or self.u is None:
            return
        try:
            ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)   # Windows 11: rounded
        except Exception:
            pass

    def show(self, hwnd, visible):
        if self.u and hwnd:
            try:
                self.u.ShowWindow(hwnd, 4 if visible else 0)       # SW_SHOWNOACTIVATE / SW_HIDE
            except Exception:
                pass

    def topmost(self, hwnd):
        if self.u and hwnd:
            try:
                self.u.SetWindowPos(hwnd, self.wt.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)   # NOSIZE | NOMOVE | NOACTIVATE
            except Exception:
                pass

    def work_area(self):
        """Primary monitor work area (left, top, right, bottom): the screen minus the taskbar."""
        if not self.u:
            return None
        try:
            r = self.wt.RECT()
            if self.u.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
        return None


class _HudView:
    """Everything that touches tkinter. Created and used ONLY inside the HUD thread."""
    W, H, PAD = 320, 372, 16
    BG, EDGE, ACCENT, LABEL, VALUE = "#060b12", "#123247", "#22d3ee", "#4d6879", "#d3ecf6"
    LEVEL = {"ok": "#35dcff", "dim": "#5d7787", "warn": "#ffbe55", "bad": "#ff6b7a"}
    FADE = 0.22                                   # seconds for a colour change
    CORNERS = ("top-right", "bottom-right", "bottom-left", "top-left")
    ROWS = (("mode", "MODE", 66), ("cam", "CAMERA", 88), ("hand", "HAND", 110),
            ("gesture", "GESTURE", 152), ("state", "STATE", 178), ("track", "TRACKING", 200))

    def __init__(self, owner, win32):
        import tkinter as tk
        import tkinter.font as tkfont
        self.tk, self.o, self.win = tk, owner, win32
        root = tk.Tk()
        self.root = root
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.0)
        root.configure(bg=self.BG)
        self.sc = max(1.0, root.winfo_fpixels("1i") / 96.0)          # follow Windows display scaling
        sc = self.sc
        self.w, self.h = int(self.W * sc), int(self.H * sc)
        root.geometry("%dx%d+-4000+-4000" % (self.w, self.h))
        self.cv = tk.Canvas(root, width=self.w, height=self.h, bg=self.BG, highlightthickness=0, bd=0)
        self.cv.pack()
        self.hwnd = win32.hwnd(root)
        win32.make_passive(self.hwnd)
        win32.round_corners(self.hwnd)
        self.fnt = lambda size, weight="normal", fam="Segoe UI": (fam, -int(round(size * sc)), weight)
        self.font_m = tkfont.Font(family="Segoe UI", size=-int(round(12 * sc)))
        self.font_s = tkfont.Font(family="Segoe UI", size=-int(round(9 * sc)))
        self.items, self.kind = {}, {}
        self.text_now, self.color_now, self.color_goal = {}, {}, {}
        self.text_req, self.last_body = {}, None
        self.fade = {}
        self.alpha = 0.0
        self.shown = False
        self.want_visible = bool(owner._want_visible)
        self.corner = owner._corner if owner._corner in self.CORNERS else self.CORNERS[0]
        self.key_prev = False
        self.render_key = None
        self.last_render = self.last_tick = self.last_house = 0.0
        self.geom = None
        self._build()

    # ------------------------------------------------------------ construction
    def _rgb(self, hexcol):
        return tuple(int(hexcol[i:i + 2], 16) for i in (1, 3, 5))

    def _add(self, name, kind, item, color):
        self.items[name], self.kind[name] = item, kind
        self.color_now[name] = self.color_goal[name] = self._rgb(color)

    def _text(self, name, x, y, text, size, color, anchor="w", weight="normal", fam="Segoe UI"):
        sc = self.sc
        item = self.cv.create_text(int(x * sc), int(y * sc), text=text, anchor=anchor, fill=color,
                                   font=self.fnt(size, weight, fam))
        self._add(name, "text", item, color)
        self.text_now[name] = text

    def _build(self):
        cv, sc, PAD, W = self.cv, self.sc, self.PAD, self.W
        cv.create_rectangle(0, 0, self.w - 1, self.h - 1, outline=self.EDGE, width=1)
        cv.create_line(0, 1, int(64 * sc), 1, fill=self.ACCENT, width=2)                      # accent light
        self._text("title", PAD, 26, "JARVIS", 15, self.VALUE, weight="bold")
        self._text("title_v", PAD + 74, 28, "HUD", 9, self.LABEL)
        self._text("head", W - PAD, 26, "INITIALIZING", 12, self.LEVEL["dim"], anchor="e", weight="bold")
        for y in (46, 128, 218, 272, 346):
            cv.create_line(int(PAD * sc), int(y * sc), int((W - PAD) * sc), int(y * sc), fill=self.EDGE)
        for key, label, y in self.ROWS:
            big = key == "gesture"
            dot = cv.create_oval(int((PAD + 1) * sc), int((y - 3) * sc), int((PAD + 7) * sc), int((y + 3) * sc),
                                 fill=self.LEVEL["dim"], outline=self.LEVEL["dim"])
            self._add("dot_" + key, "dot", dot, self.LEVEL["dim"])
            self._text("lab_" + key, PAD + 16, y, label, 9, self.LABEL)
            self._text("val_" + key, PAD + 92, y, "—", 13 if big else 12, self.LEVEL["dim"], weight="bold" if big else "normal")
            self._text("det_" + key, W - PAD, y, "", 9, self.LABEL, anchor="e")
        for i, (key, label) in enumerate((("proc", "PROC FPS"), ("camfps", "CAM FPS"), ("infer", "INFERENCE"))):
            x = PAD + i * 100
            self._text("lab_" + key, x, 236, label, 9, self.LABEL)
            self._text("val_" + key, x, 255, "—", 14, self.VALUE, fam="Consolas")
        cv.create_oval(int((PAD + 1) * sc), int((294 - 3) * sc), int((PAD + 7) * sc), int((294 + 3) * sc),
                       fill=self.ACCENT, outline=self.ACCENT)
        self._text("lab_move", PAD + 16, 294, "MOVE", 9, self.LABEL)
        self._text("val_move", PAD + 92, 294, "—", 12, self.LEVEL["dim"])
        self._text("val_move_a", PAD + 92, 314, "", 9, self.LABEL)
        self._text("val_move_b", PAD + 92, 330, "", 9, self.LABEL)
        self._text("foot", PAD, 362, "", 9, self.LEVEL["dim"])

    # ------------------------------------------------------------ drawing helpers
    def _set_text(self, name, text, maxw=None, small=False):
        req = (text, maxw, small)
        if self.text_req.get(name) == req:                           # nothing new: no Tk calls at all
            return
        self.text_req[name] = req
        if maxw is not None and not (small and len(text) * 5.4 <= maxw):     # short small text obviously fits: skip the slow Tk measure
            measure = (self.font_s if small else self.font_m).measure
            while len(text) > 1 and measure(text) > maxw * self.sc:
                text = text[:-2] + "…"
        if self.text_now.get(name) != text:
            self.text_now[name] = text
            self.cv.itemconfigure(self.items[name], text=text)

    def _set_color(self, name, level_or_hex):
        col = self.LEVEL.get(level_or_hex, level_or_hex)
        goal = self._rgb(col)
        if goal != self.color_goal[name]:
            self.color_goal[name] = goal
            self.fade[name] = (self.color_now[name], goal, time.time())

    def _advance_fades(self, now):
        for name in list(self.fade):
            a, b, t0 = self.fade[name]
            u = max(0.0, min(1.0, (now - t0) / self.FADE))
            cur = tuple(max(0, min(255, int(round(a[i] + (b[i] - a[i]) * u)))) for i in range(3))
            self.color_now[name] = cur
            hexcol = "#%02x%02x%02x" % cur
            if self.kind[name] == "dot":
                self.cv.itemconfigure(self.items[name], fill=hexcol, outline=hexcol)
            else:
                self.cv.itemconfigure(self.items[name], fill=hexcol)
            if u >= 1.0:
                del self.fade[name]

    def _apply(self, snap):
        body = {k: v for k, v in snap.items() if k != "t"}
        if body == self.last_body:                                   # same content as last time: nothing to redraw
            return
        self.last_body = body
        text, lvl = snap["active"]
        self._set_text("head", text)
        self._set_color("head", lvl)
        self._row("mode", snap["mode"], "ok" if snap["active"][1] == "ok" else "dim", "")
        self._row("cam", *snap["cam"])
        self._row("hand", *snap["hand"])
        self._row("gesture", *snap["gesture"])
        self._row("state", snap["state"][0], snap["state"][1], "")
        self._row("track", snap["track"][0], snap["track"][1], "")
        for key in ("proc", "camfps", "infer"):
            self._set_text("val_" + key, snap[key])
        self._set_text("val_move", snap["move"][0], 196)
        self._set_color("val_move", snap["move"][1])
        self._set_text("val_move_a", snap["move_a"], 196, small=True)
        self._set_text("val_move_b", snap["move_b"], 196, small=True)
        self._set_text("foot", snap["foot"][0], 288, small=True)
        self._set_color("foot", snap["foot"][1])
        self.o._rendered = dict(self.text_now)                       # read-only copy for tests / diagnostics

    def _row(self, key, text, level, detail):
        self._set_text("val_" + key, text, 196 - (len(detail) * 5 if detail else 0))
        self._set_text("det_" + key, detail)
        self._set_color("val_" + key, level)
        self._set_color("dot_" + key, level)

    # ------------------------------------------------------------ window management
    def _place(self):
        wa = self.win.work_area() or (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        l, t, r, b = wa
        m = int(HUD_MARGIN * self.sc)
        x = r - self.w - m if "right" in self.corner else l + m
        y = t + m if "top" in self.corner else b - self.h - m
        geom = "%dx%d+%d+%d" % (self.w, self.h, x, y)
        if geom != self.geom:
            self.geom = geom
            self.root.geometry(geom)

    def _show_window(self):
        self.win.show(self.hwnd, True)
        if not self.win.u:
            self.root.deiconify()
        self._place()
        self.win.topmost(self.hwnd)
        self.shown = True
        self.render_key = None

    def _hide_window(self):
        self.win.show(self.hwnd, False)
        if not self.win.u:
            self.root.withdraw()
        self.shown = False

    def _commands(self):
        while True:
            try:
                cmd = self.o._cmds.get_nowait()
            except queue.Empty:
                return
            if cmd == "toggle":
                self.want_visible = not self.want_visible
            elif cmd == "show":
                self.want_visible = True
            elif cmd == "hide":
                self.want_visible = False
            elif cmd == "corner":
                self.corner = self.CORNERS[(self.CORNERS.index(self.corner) + 1) % len(self.CORNERS)]
                self.o._corner = self.corner
                self.geom = None
                if self.shown:
                    self._place()

    def _hotkey(self):
        vk = self.o._hotkey_vk
        down = bool(vk) and self.win.key_down(vk)
        if down and not self.key_prev:
            if not (self.win.key_down(_Win32.VK_CONTROL) or self.win.key_down(_Win32.VK_MENU)):
                self.o._cmds.put("corner" if self.win.key_down(_Win32.VK_SHIFT) else "toggle")
        self.key_prev = down

    def _visibility(self, now):
        dt, self.last_tick = min(0.2, now - self.last_tick), now
        goal = self.o._alpha if self.want_visible else 0.0
        if self.want_visible and not self.shown:
            self._show_window()
        if self.alpha != goal:
            step = dt / 0.16 * self.o._alpha
            self.alpha = min(goal, self.alpha + step) if goal > self.alpha else max(goal, self.alpha - step)
            self.root.attributes("-alpha", self.alpha)
        if not self.want_visible and self.shown and self.alpha <= 0.0:
            self._hide_window()
        self.o._visible = self.want_visible

    def _tick(self):
        try:
            if self.o._stop.is_set():
                self.root.destroy()                                  # ends mainloop
                return
            now = time.time()
            self._commands()
            self._hotkey()
            self._visibility(now)
            if self.shown:
                with self.o._lock:
                    snap, t, ver = self.o._state, self.o._state_t, self.o._ver
                age = None if snap is None else now - t
                stale = snap is None or age > self.o._stale_after
                key = (ver, stale, int(age) if (stale and age is not None) else -1)
                if key != self.render_key and (now - self.last_render >= 0.10 or stale != (self.render_key or (0, False))[1]):
                    self.render_key, self.last_render = key, now
                    self._apply(hud_placeholder(age) if stale else snap)
                if self.fade:
                    self._advance_fades(now)
                if now - self.last_house > 1.5:                      # stay on top, follow taskbar / resolution changes
                    self.last_house = now
                    self._place()
                    self.win.topmost(self.hwnd)
        except Exception as e:
            print("HUD stopped:", e)
            self.o._failed = True
            try:
                self.root.destroy()
            except Exception:
                pass
            return
        self.root.after(33, self._tick)

    def loop(self):
        self.root.after(33, self._tick)
        self.root.mainloop()

    def destroy(self):
        try:
            self.root.destroy()
        except Exception:
            pass
        self.font_m = self.font_s = self.cv = self.root = None


class JarvisHUD:
    """Floating, translucent, click-through status window. Thread-safe facade; everything is safe to call from
    any thread and never raises:
        publish(snapshot)   hand over the latest status (latest wins; never blocks)
        update(fn, *args)   build a snapshot with fn(*args) (errors are contained) and publish it
        toggle() / show() / hide() / cycle_corner()
        stop()              close the window and join the thread (idempotent)
        available           False when the HUD is off, could not start, or has shut itself down"""

    def __init__(self, enabled=True, visible=True, corner=None, hotkey_vk=None, alpha=None,
                 stale_after=None, win32=None):
        self.available = False
        self._lock = threading.Lock()
        self._state, self._state_t, self._ver = None, 0.0, 0
        self._cmds = queue.SimpleQueue()
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._want_visible = bool(visible)
        self._visible = bool(visible)
        self._corner = corner or HUD_CORNER
        self._hotkey_vk = HUD_HOTKEY_VK if hotkey_vk is None else hotkey_vk
        self._alpha = HUD_ALPHA if alpha is None else alpha
        self._stale_after = HUD_STALE_AFTER if stale_after is None else stale_after
        self._win32 = win32
        self._rendered = {}
        self._failed = False
        self._warned = False
        self._thread = None
        if enabled:
            self._thread = threading.Thread(target=self._run, name="jarvis-hud", daemon=True)
            self._thread.start()
            self._ready.wait(5.0)

    @property
    def visible(self):
        return self._visible and self.available

    def publish(self, snap):
        try:
            with self._lock:
                self._state, self._state_t = snap, time.time()
                self._ver += 1
        except Exception:
            pass

    def update(self, builder, *args):
        try:
            self.publish(builder(*args))
        except Exception as e:
            if not self._warned:
                self._warned = True
                print("HUD status update failed (JARVIS keeps running):", e)

    def _send(self, cmd):
        if self.available:
            self._cmds.put(cmd)

    def toggle(self):
        self._send("toggle")

    def show(self):
        self._send("show")

    def hide(self):
        self._send("hide")

    def cycle_corner(self):
        self._send("corner")

    def stop(self, timeout=2.0):
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout)

    def _run(self):
        view = None
        try:
            view = _HudView(self, self._win32 if self._win32 is not None else _Win32())
        except Exception as e:
            print("HUD disabled:", e)
            self._ready.set()
            return
        self.available = True
        self._ready.set()
        try:
            view.loop()
        except Exception as e:
            print("HUD stopped:", e)
        finally:
            self.available = False
            try:
                view.destroy()
            finally:
                view = None
                gc.collect()                                         # free tkinter objects inside THIS thread


# ====================== Camera detection ======================
def probe_cameras(max_index=6):
    """Indexes of cameras that really deliver frames."""
    found = []
    for i in range(max_index):
        cap, ok = None, False
        try:
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            ok = cap.isOpened() and any(cap.read()[0] for _ in range(5))
        except Exception:
            ok = False
        finally:
            try:
                if cap is not None:
                    cap.release()
            except Exception:
                pass
        if ok:
            found.append(i)
    return found


def choose_camera(arg_index, S):
    """--camera N  >  CAM_INDEX number  >  remembered camera  >  auto-detect. Returns (index, known list)."""
    if arg_index is not None:
        return arg_index, []
    if isinstance(CAM_INDEX, int):
        return CAM_INDEX, []
    if S.camera is not None:
        return S.camera, []
    print("Looking for cameras (first run only)...")
    found = probe_cameras()
    if not found:
        print("No camera found. Will keep retrying camera 0. (Use --camera N to force one.)")
        return 0, []
    print(f"Cameras found: {found}. Using {found[0]}.  Ctrl+Alt+N switches camera and remembers it.")
    S.camera = found[0]
    S.save()
    return found[0], found


# ====================== Drawing ======================
DOM_COL = {"CURSOR": CYAN, "PINCH": AMBER, "RPINCH": AMBER, "MPINCH": GREEN,
           "SCROLL": GREEN, "PAUSED": RED, "NO HAND": DIMC}


def draw_skeleton(frame, pts, col, label, ring_points=None):
    P = [(int(p[0]), int(p[1])) for p in pts]
    for a, b in mp_hands.HAND_CONNECTIONS:
        cv2.line(frame, P[a], P[b], DIMC, 2, cv2.LINE_AA)
    for i, p in enumerate(P):
        if i in (4, 8, 12, 16, 20):
            cv2.circle(frame, p, 12, col, 2, cv2.LINE_AA)
            cv2.circle(frame, p, 4, AMBER, -1, cv2.LINE_AA)
        else:
            cv2.circle(frame, p, 3, col, -1, cv2.LINE_AA)
    if ring_points:
        ax = int(sum(P[i][0] for i in ring_points) / len(ring_points))
        ay = int(sum(P[i][1] for i in ring_points) / len(ring_points))
        cv2.circle(frame, (ax, ay), 22, col, 2, cv2.LINE_AA)
        cv2.putText(frame, label, (ax + 28, ay - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2, cv2.LINE_AA)
    else:
        cv2.putText(frame, label, (P[9][0] + 20, P[9][1] - 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2, cv2.LINE_AA)


def draw_ignored(frame, hand):
    x, y = int(hand["pts"][0][0]), int(hand["pts"][0][1])
    cv2.circle(frame, (x, y), 18, RED, 1, cv2.LINE_AA)
    cv2.putText(frame, "IGNORED", (x + 22, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, RED, 1, cv2.LINE_AA)


def centered(frame, text, y, scale, col, thick=2):
    h, w = frame.shape[:2]
    (tw, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
    cv2.putText(frame, text, (max(10, (w - tw) // 2), y), cv2.FONT_HERSHEY_SIMPLEX, scale, col, thick, cv2.LINE_AA)


def draw_camera_lost(view, connecting):
    view[:] = (view * 0.35).astype(np.uint8)
    h = view.shape[0]
    if connecting:
        centered(view, "CONNECTING TO CAMERA...", h // 2, 1.0, AMBER)
    else:
        centered(view, "CAMERA LOST", h // 2 - 10, 1.4, RED, 3)
        centered(view, "Control stopped. Reconnecting automatically...", h // 2 + 40, 0.7, AMBER)


def draw_calibration(frame, cal, now):
    h, w = frame.shape[:2]
    frame[:] = (frame * 0.55).astype(np.uint8)
    centered(frame, f"CALIBRATION  {cal.i + 1}/{len(cal.steps)}", h // 2 - 70, 1.0, CYAN, 2)
    centered(frame, cal.steps[cal.i][1], h // 2 - 20, 0.8, AMBER, 2)
    ready = (now - cal.t0) < cal.READY
    centered(frame, "Get ready..." if ready else "Hold still...", h // 2 + 25, 0.7, GREEN, 2)
    bw = 360
    x0, y0 = (w - bw) // 2, h // 2 + 50
    cv2.rectangle(frame, (x0, y0), (x0 + bw, y0 + 14), DIMC, 1)
    cv2.rectangle(frame, (x0, y0), (x0 + int(bw * cal.progress(now)), y0 + 14), CYAN, -1)
    if cal.note:
        centered(frame, cal.note, h // 2 + 100, 0.6, RED, 1)
    centered(frame, "Ctrl+Alt+K again to cancel", h // 2 + 135, 0.5, DIMC, 1)


def draw_hud(frame, fps, D, M, control_on, mod_ok, dominant, S, zone, n_ignored, status, idle_left=None, mode_txt=""):
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = zone
    cv2.rectangle(frame, (x1, y1), (x2, y2), DIMC, 1, cv2.LINE_AA)
    L = 40
    for (x, y, dx, dy) in [(20, 20, 1, 1), (w - 20, 20, -1, 1), (20, h - 20, 1, -1), (w - 20, h - 20, -1, -1)]:
        cv2.line(frame, (x, y), (x + dx * L, y), CYAN, 2, cv2.LINE_AA)
        cv2.line(frame, (x, y), (x, y + dy * L), CYAN, 2, cv2.LINE_AA)

    mod_name = "LEFT" if dominant == "Right" else "RIGHT"
    cv2.putText(frame, ("J.A.R.V.I.S  //  " + (mode_txt or "EFFORTLESS CONTROL")), (40, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, CYAN, 2, cv2.LINE_AA)
    cv2.putText(frame, f"FPS: {fps:4.1f}   AIM: {dominant.upper()} ({D.mode})   SWITCH: {mod_name} ({M.mode})",
                (40, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.55, AMBER, 1, cv2.LINE_AA)
    if not control_on:
        txt, col = "ASLEEP  (hold an open palm to wake, or Ctrl+Alt+J)", RED
    elif not mod_ok:
        txt, col = f"STANDBY: raise your {mod_name} hand to arm", AMBER
    elif M.mode == "PAUSED":
        txt, col = "CURSOR FROZEN (open hand to resume)", CYAN
    elif idle_left is not None:
        txt, col = f"AWAKE - no hand in view, sleeping in {idle_left:0.0f}s", GREEN
    else:
        txt, col = "AWAKE", GREEN
    cv2.putText(frame, txt, (40, 115), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2, cv2.LINE_AA)

    cal_txt = "CALIBRATED" if S.calibrated else "NOT CALIBRATED: press Ctrl+Alt+K"
    cv2.putText(frame, f"{cal_txt}   HANDS IGNORED: {n_ignored}", (40, 140),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, GREEN if S.calibrated else AMBER, 1, cv2.LINE_AA)
    if status:
        cv2.putText(frame, status, (40, 165), cv2.FONT_HERSHEY_SIMPLEX, 0.55, CYAN, 2, cv2.LINE_AA)

    legend = "CTRL+ALT+  " + "   ".join(f"{k}: {n}" for n, k in
                                       (("wake/sleep", HOTKEYS["toggle"]), ("swap", HOTKEYS["swap"]),
                                        ("calibrate", HOTKEYS["calibrate"]), ("mode", HOTKEYS["mode"]), ("camera", HOTKEYS["camera"]), ("preview", HOTKEYS["preview"]), ("quit", HOTKEYS["quit"])))
    cv2.putText(frame, legend, (w - 880, h - 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, DIMC, 1, cv2.LINE_AA)

    bx, by, bw, bh = 40, h - 60, 220, 14
    cv2.rectangle(frame, (bx, by), (bx + bw, by + bh), DIMC, 1)
    cv2.putText(frame, "PINCH", (bx, by - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.45, CYAN, 1, cv2.LINE_AA)
    full = max(0.7, S.pinch_off * 1.5)
    for thr in (S.pinch_on, S.pinch_off):
        tx = bx + int(bw * (1 - min(thr / full, 1)))
        cv2.line(frame, (tx, by - 3), (tx, by + bh + 3), AMBER, 1)
    if D.ratio is not None:
        fill = int(bw * (1 - min(D.ratio / full, 1)))
        cv2.rectangle(frame, (bx, by), (bx + fill, by + bh), AMBER if D.ratio < S.pinch_on else CYAN, -1)


def draw_asleep(frame, power, now, S, status=""):
    h, w = frame.shape[:2]
    frame[:] = (frame * 0.35).astype(np.uint8)
    centered(frame, "ASLEEP", h // 2 - 40, 1.4, DIMC, 3)
    centered(frame, "Hold an open palm to wake  (or Ctrl+Alt+J)", h // 2 + 5, 0.7, AMBER, 2)
    prog = power.wake_progress(now)
    if prog > 0:
        bw = 300
        x0, y0 = (w - bw) // 2, h // 2 + 30
        cv2.rectangle(frame, (x0, y0), (x0 + bw, y0 + 12), DIMC, 1)
        cv2.rectangle(frame, (x0, y0), (x0 + int(bw * prog), y0 + 12), GREEN, -1)
    if not S.calibrated:
        centered(frame, "Not calibrated yet: Ctrl+Alt+K", h // 2 + 70, 0.55, AMBER, 1)
    if status:
        centered(frame, status, h // 2 + 100, 0.6, CYAN, 1)


# ====================== Main ======================
def draw_diag(frame, R, S):
    """Diagnostics overlay: is a reach problem caused by calibration, tracking or scaling?"""
    h, w = frame.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    if R is None:
        rows = [("DIAGNOSTICS need RELAX TOUCH mode (Ctrl+Alt+M, or --motion relative)", AMBER)]
    else:
        i = R.info or {}
        flags, at = R.edge_state()
        near = "+".join(flags) if flags else "none"
        edge_col = RED if at else (AMBER if flags else GREEN)
        cal_txt = "comfort calibration" if S.relax_cal else "LEGACY calibration (press Ctrl+Alt+K)"
        rows = [
            ("finger X %5.0f/%d  Y %5.0f/%d   (%3.0f%% , %3.0f%%)" % (R.x, SCREEN_W, R.y, SCREEN_H,
                                                                     100.0 * R.x / SCREEN_W, 100.0 * R.y / SCREEN_H), CYAN),
            ("hand speed %4.2f ranges/s   speed gain x%4.2f   sensitivity x%.2f" % (
                i.get("speed", 0.0), i.get("mult", 0.0), S.sens), CYAN),
            ("gain  X %5.2f   Y %5.2f   screen-px per hand-px" % (i.get("gx", 0.0), i.get("gy", 0.0)), CYAN),
            ("edge assist  X x%4.2f   Y x%4.2f" % (i.get("egx", 1.0), i.get("egy", 1.0)), CYAN),
            ("comfort range %4.0f x %4.0f camera px   [%s]" % (i.get("rx", 0.0), i.get("ry", 0.0), cal_txt), CYAN),
            ("near edge: %s%s" % (near, "   << AT EDGE" if at else ""), edge_col),
        ]
    lh = 22
    x0, y0 = 10, h - 14 - lh * len(rows)
    overlay = frame.copy()
    cv2.rectangle(overlay, (x0 - 6, y0 - 20), (x0 + 520, h - 8), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)
    for n, (txt, col) in enumerate(rows):
        cv2.putText(frame, txt, (x0, y0 + n * lh), font, 0.5, col, 1, cv2.LINE_AA)
    if R is not None:                                        # little map of the screen with the edge zones
        mw = 176
        mh = max(40, int(mw * SCREEN_H / SCREEN_W))
        mx, my = w - mw - 12, h - mh - 12
        cv2.rectangle(frame, (mx, my), (mx + mw, my + mh), CYAN, 1)
        zx, zy = int(EDGE_ZONE_X * mw), int(EDGE_ZONE_Y * mh)
        cv2.rectangle(frame, (mx + zx, my + zy), (mx + mw - zx, my + mh - zy), DIMC, 1)
        dot = (mx + int(R.x / SCREEN_W * mw), my + int(R.y / SCREEN_H * mh))
        cv2.circle(frame, dot, 5, RED if R.edge_state()[1] else GREEN, -1)


def parse_args():
    ap = argparse.ArgumentParser(description="JARVIS gesture control")
    ap.add_argument("--camera", type=int, help="camera index (skips auto-detect)")
    ap.add_argument("--list-cameras", action="store_true", help="show working cameras and exit")
    ap.add_argument("--no-preview", action="store_true", help="start without the camera window")
    ap.add_argument("--no-halo", action="store_true", help="disable the cursor halo overlay")
    ap.add_argument("--no-sound", action="store_true", help="disable beeps")
    ap.add_argument("--awake", action="store_true", help="start awake instead of asleep")
    ap.add_argument("--mode", choices=["touch", "cursor"], help="air touch (default) or classic cursor control")
    ap.add_argument("--diag", action="store_true", help="show the diagnostics overlay (finger position, gains, edge state)")
    ap.add_argument("--no-hud", action="store_true", help="do not show the floating status HUD")
    ap.add_argument("--hud-hidden", action="store_true", help="start with the HUD hidden (F8 shows it)")
    ap.add_argument("--selftest", action="store_true", help="check the motion maths without a camera and exit")
    ap.add_argument("--motion", choices=["relative", "absolute"], help="relaxed trackpad-style (default) or hand-position = screen-position")
    return ap.parse_args()


def selftest():
    """Numerical checks of the relaxed-motion maths (no camera, no Windows needed)."""
    import tempfile
    global CAL_FILE
    real_cal, tmp = CAL_FILE, tempfile.mkdtemp()
    CAL_FILE = os.path.join(tmp, "cal.json")           # never touch your real calibration file
    fails = []

    def check(name, ok, detail=""):
        print(("PASS  " if ok else "FAIL  ") + name + (("   " + detail) if detail else ""))
        if not ok:
            fails.append(name)

    FW, FH, FPS = 1280, 720, 30.0
    PALM = DEFAULT_PALM_FRAC * FW

    def make_S(relax_cal=True, tx=(0.40, 0.60), ty=(0.40, 0.55)):
        S = Settings()
        S.tzone_x, S.tzone_y, S.touch_calibrated, S.relax_cal = tx, ty, True, relax_cal
        return S

    class Sim:
        def __init__(self, S, ax=FW / 2.0, ay=FH / 2.0):
            self.R, self.S, self.t, self.ax, self.ay = RelaxMotion(), S, 100.0, ax, ay
            self.R.set_pos(SCREEN_W / 2.0, SCREEN_H / 2.0)
            self.rx, self.ry = RelaxMotion.ranges(S, FW, FH)

        def frame(self, ax=None, ay=None, move=True):
            if ax is not None:
                self.ax, self.ay = ax, ay
            self.t += 1.0 / FPS
            d = self.R.step(self.ax, self.ay, PALM, FW, FH, self.S, self.t)
            if move:
                self.R.move(*d)
            return d

        def hold(self, n):
            for _ in range(n):
                self.frame()

        def go(self, x, y, speed):
            n = max(1, int(math.ceil(math.hypot((x - self.ax) / self.rx, (y - self.ay) / self.ry) / (speed / FPS))))
            x0, y0 = self.ax, self.ay
            return [self.frame(x0 + (x - x0) * i / n, y0 + (y - y0) * i / n) for i in range(1, n + 1)]

    lo_x, hi_x, lo_y, hi_y = RelaxMotion.bounds()
    try:
        print("--- speed curve")
        sp = [0, 0.05, 0.1, 0.3, 0.6, 1.0, 2.0, 5.0, 20.0]
        g = [RelaxMotion.speed_gain(v)[0] for v in sp]
        check("gain rises smoothly with speed", all(b > a for a, b in zip(g, g[1:])),
              "  ".join("%.2f" % v for v in g))
        check("gain stays inside [slow, fast]", g[0] >= RELAX_GAIN_SLOW - 1e-9 and g[-1] <= RELAX_GAIN_FAST + 1e-9)
        check("precise at very low speed (gain <= 0.6)", RelaxMotion.speed_gain(0.1)[0] <= 0.6, "%.2f" % g[2])

        print("--- edge gain")
        ys = [lo_y + (hi_y - lo_y) * i / 2000.0 for i in range(2001)]
        eg = [RelaxMotion.edge_gain(v, lo_y, hi_y, EDGE_ZONE_Y * SCREEN_H, EDGE_ASSIST_Y, 1.0)[0] for v in ys]
        check("edge gain is exactly 1.0 in the middle of the screen", abs(eg[1000] - 1.0) < 1e-12)
        check("edge gain is continuous (no jumps)", max(abs(b - a) for a, b in zip(eg, eg[1:])) < 0.01,
              "max step %.4f" % max(abs(b - a) for a, b in zip(eg, eg[1:])))
        check("edge gain is symmetric top/bottom (position only, so reversible)",
              max(abs(eg[i] - eg[-1 - i]) for i in range(1001)) < 1e-9)
        check("edge gain is bounded by 1 + assist", max(eg) <= 1.0 + EDGE_ASSIST_Y + 1e-9, "max %.2f" % max(eg))

        print("--- reach: all four corners from the screen centre (comfort-range calibration)")
        S = make_S()
        rx, ry = RelaxMotion.ranges(S, FW, FH)
        print("      comfort range = %.0f x %.0f camera px of a %dx%d view" % (rx, ry, FW, FH))
        for name, sx, sy in (("top-left", -1, -1), ("top-right", 1, -1), ("bottom-left", -1, 1), ("bottom-right", 1, 1)):
            sim = Sim(S)
            sim.hold(10)
            sim.go(FW / 2.0 + sx * rx / 2.0, FH / 2.0 + sy * ry / 2.0, 0.5)
            sim.hold(20)
            fx = (sim.R.x - SCREEN_W / 2.0) / ((hi_x if sx > 0 else lo_x) - SCREEN_W / 2.0)
            fy = (sim.R.y - SCREEN_H / 2.0) / ((hi_y if sy > 0 else lo_y) - SCREEN_H / 2.0)
            check("reaches %s with half the comfortable range" % name, fx >= 0.97 and fy >= 0.97,
                  "reached %.0f%% of the way in X, %.0f%% in Y" % (100 * fx, 100 * fy))

        print("--- hand travel needed to go from the centre to each edge (in comfortable ranges)")
        res = {}
        for axis, sgn, label in (("y", -1, "top"), ("y", 1, "bottom"), ("x", -1, "left"), ("x", 1, "right")):
            for speed in (0.3, 0.6):
                sim = Sim(S)
                sim.hold(10)
                travelled, hit = 0.0, False
                for _ in range(400):
                    step = speed / FPS
                    if axis == "y":
                        sim.frame(sim.ax, sim.ay + sgn * step * sim.ry)
                        hit = sim.R.y <= lo_y + 0.5 or sim.R.y >= hi_y - 0.5
                    else:
                        sim.frame(sim.ax + sgn * step * sim.rx, sim.ay)
                        hit = sim.R.x <= lo_x + 0.5 or sim.R.x >= hi_x - 0.5
                    travelled += step
                    if hit:
                        break
                res[(label, speed)] = travelled if hit else 9.9
        for speed in (0.3, 0.6):
            row = "  ".join("%s %.2f" % (lab, res[(lab, speed)]) for lab in ("top", "bottom", "left", "right"))
            print("      speed %.1f ranges/s: %s   (1.00 = the whole comfortable range; 0.50 = half)" % (speed, row))
        check("every edge is reached within 0.60 of the comfortable range at normal speed",
              all(res[(lab, 0.6)] <= 0.60 for lab in ("top", "bottom", "left", "right")))
        check("even slow, careful movement reaches every edge within 0.85",
              all(res[(lab, 0.3)] <= 0.85 for lab in ("top", "bottom", "left", "right")))
        check("vertical needs no more effort than horizontal (within 0.08)",
              abs(res[("top", 0.6)] - res[("left", 0.6)]) <= 0.08 and abs(res[("bottom", 0.6)] - res[("right", 0.6)]) <= 0.08)

        print("--- old calibration file (stretched reach) vs the previous v6 maths")
        L = make_S(relax_cal=False, tx=(0.15, 0.85), ty=(0.10, 0.80))
        lrx, lry = RelaxMotion.ranges(L, FW, FH)
        zh = (0.80 - 0.10) * FH
        old_travel = (SCREEN_H / 2.0 - TOUCH_EDGE_MARGIN) / (SCREEN_H / zh * 1.8 * 0.6)      # previous slow-speed gain
        sim = Sim(L)
        sim.hold(10)
        trav = 0.0
        while sim.R.y > lo_y + 0.5 and trav < 3 * sim.ry:
            sim.frame(sim.ax, sim.ay - 0.6 / FPS * sim.ry)
            trav += 0.6 / FPS * sim.ry
        print("      centre -> top edge: previous v6 (slow) needed %.0f px of hand travel (%.0f%% of the frame height), now %.0f px (%.0f%%)"
              % (old_travel, 100 * old_travel / FH, trav, 100 * trav / FH))
        check("old calibrations also reach the top with much less travel", trav < 0.55 * old_travel)

        print("--- smoothness near the edge (no sudden jumps)")
        sim = Sim(S)
        sim.hold(10)
        dys = []
        for _ in range(200):
            d = sim.frame(sim.ax, sim.ay - 0.4 / FPS * sim.ry)
            if sim.R.y > lo_y + 1.0:
                dys.append(-d[1])
        dys = dys[12:]
        worst = max(abs(b - a) / max(abs(a), 1e-6) for a, b in zip(dys, dys[1:]))
        check("per-frame finger speed changes smoothly while sweeping into the top edge", worst < 0.10,
              "worst frame-to-frame change %.1f%%" % (100 * worst))

        print("--- no drift: jitter near the top edge")
        sim = Sim(S)
        sim.R.set_pos(SCREEN_W / 2.0, lo_y + 70)
        ys = []
        for i in range(240):
            sim.frame(FW / 2.0, FH / 2.0 + 3.0 * math.sin(2 * math.pi * 3.0 * i / FPS))
            ys.append(sim.R.y)
        drift = sum(ys[180:210]) / 30.0 - sum(ys[30:60]) / 30.0
        check("a steady wobble near the edge does not walk the finger", abs(drift) < 4.0, "net drift %.2f px" % drift)

        print("--- never stuck at an edge")
        sim = Sim(S)
        sim.hold(10)
        sim.go(sim.ax, sim.ay - 0.9 * sim.ry, 0.5)
        sim.hold(8)
        at_edge = sim.R.y <= lo_y + 0.5
        n_resp = None
        for i in range(1, 25):
            sim.frame(sim.ax, sim.ay + 0.3 / FPS * sim.ry)
            if sim.R.y > lo_y + 1.0 and n_resp is None:
                n_resp = i
        check("the finger was clamped at the top edge", at_edge)
        check("it starts moving again within 5 frames of reversing the hand", n_resp is not None and n_resp <= 5,
              "responded after %s frames" % n_resp)
        check("0.24 of a range back moves it away from the edge by > 80 px", sim.R.y - lo_y > 80, "%.0f px" % (sim.R.y - lo_y))

        print("--- clutch (fist) keeps the finger position")
        sim = Sim(S)
        sim.R.set_pos(700.0, 300.0)
        sim.hold(5)
        sim.R.reset()
        check("reset() keeps the finger where it is", (sim.R.x, sim.R.y) == (700.0, 300.0))
        d = sim.frame(FW / 2.0 + 300, FH / 2.0 - 150)
        check("hand re-appearing somewhere else causes NO jump", d == (0.0, 0.0))
        d = sim.frame(FW / 2.0 + 300 + 15, FH / 2.0 - 150)
        sim.frame(FW / 2.0 + 300 + 30, FH / 2.0 - 150)
        d = sim.frame(FW / 2.0 + 300 + 45, FH / 2.0 - 150)
        check("movement after the clutch is relative to the old position", d[0] > 0 and sim.R.x > 700.0)

        print("--- calibration and saved settings")
        d_old = {"relax_boost": 2.6, "camera": 1, "pinch_on": 0.3, "pinch_off": 0.42, "zone_x": [0.2, 0.8],
                 "zone_y": [0.15, 0.7], "owner_palm": 0.1, "tzone_x": [0.15, 0.85], "tzone_y": [0.1, 0.8]}
        with open(CAL_FILE, "w", encoding="utf-8") as f:
            json.dump(d_old, f)
        T = Settings()
        T.load()
        check("an existing calibration file still loads", T.calibrated and T.touch_calibrated and T.camera == 1)
        check("old files are treated as a stretched reach (legacy)", not T.relax_cal)
        check("earlier saved boost is converted to the new sensitivity", abs(T.sens - 2.6 / 1.8) < 1e-9, "x%.2f" % T.sens)
        d_v5 = {"pinch_on": 0.3, "pinch_off": 0.42, "zone_x": [0.2, 0.8], "zone_y": [0.15, 0.7]}
        with open(CAL_FILE, "w", encoding="utf-8") as f:
            json.dump(d_v5, f)
        T = Settings()
        T.load()
        check("an even older file (no touch box) still loads", T.calibrated and not T.touch_calibrated)
        data = {k: {"ratio": r, "palm": 0.1, "ax": ax_, "ay": ay_} for k, r, ax_, ay_ in
                (("open", 0.9, 0.5, 0.5), ("pinch", 0.2, 0.5, 0.5), ("tl", 0.9, 0.45, 0.46), ("br", 0.9, 0.53, 0.50))}
        T = Settings()
        ok, msg = apply_calibration(data, T, True, True)
        check("a SMALL comfortable range (8% x 4% of the view) is accepted", ok and T.relax_cal, msg)
        check("... and used exactly as measured (no shrink)", T.tzone_x == (0.45, 0.53) and T.tzone_y == (0.46, 0.50))
        T2 = Settings()
        ok2, _ = apply_calibration(data, T2, True, False)
        check("the same small range is still rejected for the stretched (absolute) calibration", not ok2)
        T3 = Settings()
        T3.load()
        check("saved comfort calibration round-trips", T3.relax_cal and T3.tzone_x == (0.45, 0.53) and T3.tzone_y == (0.46, 0.50))
        tiny = {k: dict(v) for k, v in data.items()}
        tiny["br"]["ay"] = 0.462
        ok3, _ = apply_calibration(tiny, Settings(), True, True)
        check("an almost-zero range is rejected with a helpful message", not ok3)

        print("--- HUD status logic (pure functions, no window)")
        base = dict(now=10.0, awake=True, cam_ok=True, cam_connecting=False, cam_index=1, cam_fps=30.0, proc_fps=29.0,
                    infer_ms=14.0, hand_seen=True, n_ignored=0, d_mode="CURSOR", d_lost=0, m_mode="NO HAND",
                    touch_mode=True, relax=True, cal_active=False, cal_step=1, cal_total=4, wake_progress=0.0,
                    sleep_in=None, mouse_down=False, locked=False, scroll_touching=False, touch_contact=False,
                    sens=1.0, speed=0.4, gain=1.1, finger=(960.4, 540.9), note="")

        def snap(**kw):
            d = dict(base)
            d.update(kw)
            return hud_snapshot(**d)

        a = snap()
        check("awake + hand + camera is reported as ACTIVE / CONNECTED / DETECTED / LOCKED",
              a["active"][0] == "ACTIVE" and a["cam"][0] == "CONNECTED" and a["hand"][0] == "DETECTED"
              and a["track"][0] == "LOCKED" and a["state"][0] == "WAITING FOR GESTURE")
        check("mode and movement describe relaxed air touch", a["mode"] == "AIR TOUCH · RELAX" and a["move"][0].startswith("RELATIVE"))
        check("camera numbers are shown as measured", (a["proc"], a["camfps"], a["infer"]) == ("29", "30", "14 ms"))
        check("asleep -> INACTIVE and STANDBY", snap(awake=False, hand_seen=False, d_mode="NO HAND")["active"][0] == "INACTIVE"
              and snap(awake=False, hand_seen=False, d_mode="NO HAND")["state"][0].startswith("STANDBY"))
        w = snap(awake=False, wake_progress=0.4, d_mode="NO HAND")
        check("waking shows the real progress", w["state"][0] == "WAKING · 40%" and w["gesture"][2] == "waking 40%")
        c = snap(cam_ok=False)
        check("camera loss: DISCONNECTED, no hand, CAMERA LOST, no stale gesture",
              c["cam"][:2] == ("DISCONNECTED", "bad") and c["hand"][0] == "NOT DETECTED" and c["state"][0] == "CAMERA LOST"
              and c["track"][0] == "NO CAMERA" and c["gesture"][0] == "—")
        check("start-up camera is CONNECTING, not DISCONNECTED", snap(cam_ok=False, cam_connecting=True)["cam"][0] == "CONNECTING")
        check("touch down -> EXECUTING", snap(d_mode="PINCH", mouse_down=True, locked=True)["state"] == ("EXECUTING · touch down", "ok"))
        check("moving while pinched -> dragging", snap(d_mode="PINCH", mouse_down=True, locked=False)["state"][0] == "EXECUTING · dragging")
        check("swipe-scroll -> EXECUTING", snap(d_mode="SCROLL", scroll_touching=True, touch_contact=True)["state"][0] == "EXECUTING · scrolling")
        check("long press -> EXECUTING", snap(d_mode="RPINCH", touch_contact=True)["state"][0] == "EXECUTING · press & hold")
        check("fist -> clutch", snap(d_mode="PAUSED")["state"][0].startswith("CLUTCH") and snap(d_mode="PAUSED")["gesture"][0] == "FIST")
        check("2nd-hand fist -> frozen", snap(m_mode="PAUSED")["state"][0].startswith("FROZEN"))
        check("hand lost for a moment -> RECOVERING", snap(hand_seen=False, d_lost=2)["track"][0] == "RECOVERING")
        check("no hand -> SEARCHING", snap(hand_seen=False, d_mode="NO HAND")["track"][0] == "SEARCHING")
        check("cursor mode names its gestures differently",
              snap(touch_mode=False, d_mode="RPINCH")["gesture"][2] == "right-click"
              and snap(touch_mode=True, d_mode="RPINCH")["gesture"][2] == "press & hold")
        check("idle countdown only appears when it is real", snap(sleep_in=7.2)["foot"][0] == "auto-sleep in 8 s"
              and snap(sleep_in=None)["foot"][0] == "")
        check("the app's own status message is shown", snap(note="AWAKE")["foot"][0] == "AWAKE")
        check("no live speed or gain is claimed when there is no hand", "—" in snap(speed=None, gain=None)["move_a"])
        check("long texts are clipped", len(snap(note="x" * 200)["foot"][0]) <= 44)
        check("no camera -> no FPS / inference numbers are shown as live",
              (c["proc"], c["camfps"], c["infer"]) == ("—", "—", "—"))
        ph, ph0 = hud_placeholder(3.4), hud_placeholder(None)
        check("no data -> INITIALIZING; stale data -> NO SIGNAL", ph0["active"][0] == "INITIALIZING" and ph["active"][0] == "NO SIGNAL")
        rm = RateMeter()
        for i in range(40):
            rm.tick(5.0 + i / 30.0)
        check("RateMeter reports the real tick rate", abs(rm.rate(5.0 + 39 / 30.0) - 30.0) < 1.0)
        check("RateMeter goes quiet when frames stop", rm.rate(9.0) is None)
        cr = CounterRate()
        cr.update(0, 0.0)
        cr.update(10, 0.3)
        check("CounterRate measures frames per second", abs(cr.update(30, 1.0) - 30.0) < 1e-9)
    finally:
        CAL_FILE = real_cal
    print("\nALL CHECKS PASSED" if not fails else "\n%d CHECK(S) FAILED: %s" % (len(fails), ", ".join(fails)))
    return not fails


def main():
    args = parse_args()
    if args.selftest:
        raise SystemExit(0 if selftest() else 1)
    S = Settings()
    S.load()
    if args.list_cameras:
        found = probe_cameras()
        print("Cameras found:", found if found else "none")
        return

    cam_index, cams = choose_camera(args.camera, S)
    dominant = DOMINANT
    cam = Camera(cam_index, WIDTH, HEIGHT)
    hands = mp_hands.Hands(max_num_hands=MAX_HANDS_DETECTED, model_complexity=MODEL_COMPLEXITY,
                           min_detection_confidence=0.6, min_tracking_confidence=0.6)
    hot = Hotkeys(HOTKEYS)
    cal = Calibrator()
    sound = Sound(not args.no_sound)
    halo = Halo(not args.no_halo)
    motion = RelativeMotion()
    history = History()
    power = Power()
    glider = CursorGlider(*pyautogui.position())
    cur_x, cur_y = float(glider.x), float(glider.y)

    mouse_down = False
    locked = False
    lock_dx = lock_dy = 0.0
    D, M = Track(), Track()
    scroll_ref, scroll_acc = None, 0.0
    was_active = False
    cam_was_ok = False
    last_reconnect = time.time()
    last_view = None
    last_n = 0
    prev_t, fps = time.time(), 0.0
    quit_flag = False
    status_msg, status_until = "", 0.0
    n_ignored = 0
    last_wrist = None
    pinch_t0 = 0.0
    next_detect = 0.0
    seen_hand_t = 0.0
    show_preview = not args.no_preview
    window_open = False
    auto_cal_done = False
    hint_done = False
    takeover_on = True
    takeover_hits = collections.deque()
    touch_mode = ((args.mode or CONTROL_MODE) == "touch")
    inj = TouchInjector()
    if touch_mode and not inj.init():
        print("Windows touch injection is not available here, using cursor mode instead.", inj.error)
        touch_mode = False
    press_pos = (0.0, 0.0)
    press_raw = (0.0, 0.0)
    last_tap = (-99.0, 0.0, 0.0)
    scroll_anchor = None
    scroll_axis = None
    scroll_touching = False
    relax = ((args.motion or TOUCH_MOTION) == "relative")
    R = motion.relax                                  # the relaxed virtual finger (keeps its place while you clutch)
    diag_on = bool(args.diag or DIAG)
    KEYMAP = {ord("c"): "toggle", ord("h"): "swap", ord("k"): "calibrate", ord("n"): "camera",
              ord("p"): "preview", ord("d"): "diag", ord("q"): "quit", 27: "quit"}

    def release_mouse():
        nonlocal mouse_down, scroll_touching
        if mouse_down and not touch_mode:
            pyautogui.mouseUp()
        mouse_down = False
        if touch_mode:
            inj.up()                     # lifts any touch we are holding (tap, drag, swipe, press-and-hold)
        scroll_touching = False

    def set_status(msg, seconds=5.0):
        nonlocal status_msg, status_until
        status_msg, status_until = msg, time.time() + seconds

    def wake_now():
        nonlocal cur_x, cur_y, scroll_ref, scroll_acc, last_wrist, was_active
        power.set(True, time.time())
        glider.jump(*pyautogui.position())
        cur_x, cur_y = float(glider.x), float(glider.y)
        motion.reset()
        history.clear()
        D.reset()
        M.reset()
        scroll_ref, scroll_acc, last_wrist, was_active = None, 0.0, None, False
        sound.play("wake")
        set_status("AWAKE", 2.0)

    def sleep_now():
        nonlocal scroll_ref, scroll_acc, last_wrist, was_active
        release_mouse()
        glider.enabled = False
        power.set(False, time.time())
        motion.reset()
        history.clear()
        D.reset()
        M.reset()
        scroll_ref, scroll_acc, last_wrist, was_active = None, 0.0, None, False
        halo.set("off")
        sound.play("sleep")
        set_status("ASLEEP - hold an open palm to wake", 3.0)

    def do_action(name):
        nonlocal dominant, quit_flag, show_preview, cams, touch_mode, diag_on
        if name == "quit":
            quit_flag = True
        elif name == "toggle":
            if power.awake:
                sleep_now()
            else:
                wake_now()
        elif name == "swap":
            dominant = "Left" if dominant == "Right" else "Right"
            release_mouse()
            D.reset()
            M.reset()
            motion.reset()
            set_status(f"AIM HAND: {dominant.upper()}", 2.0)
        elif name == "calibrate":
            release_mouse()
            if cal.active:
                cal.cancel()
                set_status("Calibration cancelled", 3.0)
            else:
                cal.start(time.time(), touch_mode, relax)
        elif name == "mode":
            if not touch_mode and not inj.init():
                set_status("Touch injection is not available on this PC", 4.0)
                return
            release_mouse()
            touch_mode = not touch_mode
            motion.reset()
            history.clear()
            D.reset()
            M.reset()
            halo.set_pos(None)
            set_status("MODE: AIR TOUCH" if touch_mode else "MODE: CURSOR", 3.0)
        elif name in ("faster", "slower"):
            S.sens = round(min(SENS_MAX, S.sens * 1.2) if name == "faster" else max(SENS_MIN, S.sens / 1.2), 2)
            S.save()
            set_status(f"SENSITIVITY x{S.sens}", 2.0)
        elif name == "diag":
            diag_on = not diag_on
            set_status("Diagnostics on" if diag_on else "Diagnostics off", 2.0)
        elif name == "preview":
            show_preview = not show_preview
            set_status("Preview on" if show_preview else "Preview off", 2.0)
        elif name == "camera":
            if power.awake:
                sleep_now()
            if len(cams) < 2:
                print("Looking for cameras...")
                cams = sorted(set(probe_cameras()) | {cam.index})
            if len(cams) < 2:
                set_status("Only one camera found", 4.0)
                return
            nxt = cams[(cams.index(cam.index) + 1) % len(cams)] if cam.index in cams else cams[0]
            cam.index = nxt
            cam.restart()
            S.camera = nxt
            S.save()
            set_status(f"Camera {nxt} (remembered)", 4.0)

    if args.awake or START_AWAKE:
        wake_now()

    # ---------- Floating HUD: the loop only hands it a small snapshot (see hud_snapshot) ----------
    hud = JarvisHUD(enabled=HUD_ENABLED and not args.no_hud, visible=HUD_START_VISIBLE and not args.hud_hidden)
    proc_meter, cam_rate = RateMeter(), CounterRate()
    infer_ms = None
    hud_hand_t, hud_next = 0.0, 0.0

    def hud_state(now):
        seen = cam_ok and (now - hud_hand_t) < 0.35
        live = power.awake and seen
        info = R.info if (touch_mode and relax) else {}
        finger = (R.x, R.y) if (touch_mode and relax) else ((inj.x, inj.y) if touch_mode else None)
        sleep_in = (max(0.0, SLEEP_IDLE - (now - power.last_hand))
                    if (power.awake and SLEEP_IDLE and cam_ok and not seen) else None)
        return hud_snapshot(
            now=now, awake=power.awake, cam_ok=cam_ok, cam_connecting=(cam.n == 0), cam_index=cam.index,
            cam_fps=cam_rate.update(cam.n, now), proc_fps=proc_meter.rate(now), infer_ms=infer_ms,
            hand_seen=seen, n_ignored=n_ignored, d_mode=D.mode, d_lost=D.lost, m_mode=M.mode,
            touch_mode=touch_mode, relax=relax, cal_active=cal.active, cal_step=cal.i + 1,
            cal_total=len(cal.steps), wake_progress=power.wake_progress(now), sleep_in=sleep_in,
            mouse_down=mouse_down, locked=locked, scroll_touching=scroll_touching, touch_contact=inj.contact,
            sens=S.sens, speed=(R.speed if live else None), gain=(info.get("mult") if live else None),
            finger=finger, note=(status_msg if now < status_until else ""))

    try:
        while True:
            wait = 1 if (power.awake or cal.active) else 8
            frame, last_n = cam.read(last_n)
            now = time.time()
            cam_ok = cam.alive()
            if cam_ok:
                last_reconnect = now
                if (not S.calibrated or (touch_mode and not S.touch_calibrated)) and not auto_cal_done:
                    auto_cal_done = True
                    cal.start(now, touch_mode, relax)
                    set_status("Quick calibration (Ctrl+Alt+K to skip)", 5.0)
                if touch_mode and relax and S.touch_calibrated and not S.relax_cal and not hint_done:
                    hint_done = True
                    set_status("Tip: press Ctrl+Alt+K once to set your COMFORTABLE range (better top/bottom reach)", 9.0)
            view_on = show_preview or cal.active or diag_on
            if not view_on and window_open:
                try:
                    cv2.destroyWindow(WINDOW)
                except Exception:
                    pass
                window_open = False

            if not cam_ok:
                # ---------- WATCHDOG: camera lost ----------
                if cam_was_ok:
                    release_mouse()
                    glider.enabled = False
                    halo.set("off")
                    D.reset()
                    M.reset()
                    motion.reset()
                    history.clear()
                    scroll_ref, scroll_acc, last_wrist = None, 0.0, None
                    was_active = False
                    sound.play("error")
                power.last_hand = now           # an outage must not count as 'no hand -> sleep'
                if now - last_reconnect > RECONNECT_EVERY:
                    cam.restart()
                    last_reconnect = now
                if view_on:
                    view = (last_view.copy() if last_view is not None
                            else np.zeros((HEIGHT, WIDTH, 3), np.uint8))
                    draw_camera_lost(view, cam.n == 0)
                    cv2.imshow(WINDOW, view)
                    window_open = True
                wait = 30

            elif frame is not None:
                frame = cv2.flip(frame, 1)
                h, w = frame.shape[:2]
                detect = power.awake or cal.active or now >= next_detect

                if not detect:
                    # asleep and nothing worth looking at: skip the heavy hand detection
                    halo.set("off")
                    if view_on:
                        draw_asleep(frame, power, now, S, status_msg if now < status_until else "")
                        cv2.imshow(WINDOW, frame)
                        window_open = True
                else:
                    small = cv2.resize(frame, (PROC_WIDTH, int(PROC_WIDTH * h / w)))
                    t_inf = time.perf_counter()
                    res = hands.process(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
                    dt_inf = (time.perf_counter() - t_inf) * 1000.0
                    infer_ms = dt_inf if infer_ms is None else 0.9 * infer_ms + 0.1 * dt_inf
                    proc_meter.tick(now)
                    if DIM != 1.0:
                        frame = cv2.convertScaleAbs(frame, alpha=DIM, beta=0)
                    zx_, zy_ = (S.tzone_x, S.tzone_y) if touch_mode else (S.zone_x, S.zone_y)
                    zone = (int(zx_[0] * w), int(zy_[0] * h), int(zx_[1] * w), int(zy_[1] * h))

                    # ---------- Find hands and lock onto yours ----------
                    found = []
                    if res.multi_hand_landmarks:
                        for hl, hd in zip(res.multi_hand_landmarks, res.multi_handedness):
                            found.append(make_hand(hl, hd.classification[0].label, w, h))
                    chosen, ignored = select_hands(found, w, S)
                    n_ignored = len(ignored)
                    if chosen:
                        hud_hand_t = now
                    if found:
                        seen_hand_t = now
                    if not power.awake:
                        near = now - seen_hand_t < 1.5
                        next_detect = now + 1.0 / (ASLEEP_FPS_ACTIVE if near else ASLEEP_FPS_IDLE)

                    # ---------- Calibration wizard ----------
                    if cal.active:
                        sample = None
                        if found:
                            f = max(found, key=lambda f: f["palm"])
                            axc = sum(f["pts"][i][0] for i in CURSOR_POINTS) / len(CURSOR_POINTS)
                            ayc = sum(f["pts"][i][1] for i in CURSOR_POINTS) / len(CURSOR_POINTS)
                            sample = {"ratio": pinch_ratio(f["pts"]), "palm": f["palm"] / w,
                                      "ax": axc / w, "ay": ayc / h}
                        result = cal.feed(now, sample)
                        if result is not None:
                            ok, msg = apply_calibration(result, S, cal.touch, cal.relax)
                            D.reset()
                            M.reset()
                            motion.reset()
                            if ok and not power.awake:
                                wake_now()
                            set_status(msg, 6.0)

                    if not power.awake and not cal.active:
                        # ================= ASLEEP: only look for the wake palm =================
                        best = max(chosen, key=lambda f: f["palm"]) if chosen else None
                        if power.feed(now, best) == "wake":
                            wake_now()
                        halo.set("off")
                        if view_on:
                            draw_asleep(frame, power, now, S, status_msg if now < status_until else "")
                            for f in ignored:
                                draw_ignored(frame, f)
                            prog = power.wake_progress(now)
                            for f in chosen:
                                draw_skeleton(frame, f["pts"], GREEN if prog > 0 else DIMC,
                                              f"WAKING {int(prog * 100)}%" if prog > 0 else "")
                            cv2.imshow(WINDOW, frame)
                            window_open = True
                    else:
                        # ================= AWAKE =================
                        dom = mod = None
                        if len(chosen) >= 2:
                            chosen.sort(key=lambda f: f["x"])      # mirrored view: picture-left = your left
                            left, right = chosen[0], chosen[-1]
                            dom, mod = (right, left) if dominant == "Right" else (left, right)
                        elif len(chosen) == 1:
                            if SINGLE_HAND_ANY or chosen[0]["label"] == dominant:
                                dom = chosen[0]                    # one hand does everything
                            else:
                                mod = chosen[0]

                        # ---------- Sleep rules (idle / held fist) ----------
                        if cal.active:
                            power.last_hand = now
                        elif power.feed(now, dom or mod) == "sleep":
                            sleep_now()
                            dom = mod = None

                        # ---------- A different hand took over the aim role? ----------
                        if dom is not None:
                            wr = dom["pts"][0]
                            if (last_wrist is not None and
                                    math.hypot(wr[0] - last_wrist[0], wr[1] - last_wrist[1]) > 3.0 * dom["palm"]):
                                release_mouse()
                                motion.reset()
                                D.reset()
                                scroll_ref = None
                            last_wrist = wr

                        # ---------- Gesture tracks ----------
                        prev_cand = D.cand
                        d_old = D.update(dom["pts"], S) if dom else None
                        d_lost = (dom is None) and D.miss()
                        if dom and D.cand in PINCH_MODES and prev_cand not in PINCH_MODES:
                            pinch_t0 = now                          # a pinch just started forming
                        m_old = M.update(mod["pts"], S) if mod else None
                        if mod is None:
                            M.miss()

                        mod_ok = (M.mode != "NO HAND") or not REQUIRE_MODIFIER_HAND
                        active = power.awake and mod_ok and not cal.active
                        if active and not was_active:
                            glider.jump(*pyautogui.position())
                            cur_x, cur_y = float(glider.x), float(glider.y)
                            motion.reset()
                            history.clear()
                        glider.enabled = active and not touch_mode
                        frozen = (M.mode == "PAUSED")
                        if was_active and not active:
                            release_mouse()
                            scroll_ref = None

                        # ---------- Physical mouse moved? Re-sync to it instead of fighting it ----------
                        if active and was_active and not mouse_down and takeover_on and not touch_mode:
                            p = pyautogui.position()
                            sx, sy = glider._sent
                            if abs(p[0] - sx) > TAKEOVER_PX or abs(p[1] - sy) > TAKEOVER_PX:
                                glider.jump(p[0], p[1])
                                cur_x, cur_y = float(p[0]), float(p[1])
                                motion.reset()
                                takeover_hits.append(now)
                                while takeover_hits and now - takeover_hits[0] > 1.0:
                                    takeover_hits.popleft()
                                if len(takeover_hits) >= 4:        # constantly 'moved' = a coordinate mismatch
                                    takeover_on = False
                                    set_status("Mouse-takeover detection turned off (position mismatch)", 6.0)

                        # ---------- Aim-hand motion (relative) ----------
                        dx = dy = 0.0
                        px = py = None
                        if dom:
                            pts = dom["pts"]
                            ax = sum(pts[i][0] for i in CURSOR_POINTS) / len(CURSOR_POINTS)
                            ay = sum(pts[i][1] for i in CURSOR_POINTS) / len(CURSOR_POINTS)
                            if touch_mode and relax:
                                fresh = R.prev is None
                                dx, dy = R.step(ax, ay, dom["palm"], w, h, S, now)
                                if fresh:
                                    inj.jump(R.x, R.y)                   # carry on from where the finger was
                                if D.mode == "SCROLL":
                                    move = not frozen
                                elif D.mode == "PINCH":
                                    if mouse_down and locked:            # a tap stays put until it becomes a drag
                                        lock_dx += dx
                                        lock_dy += dy
                                        if math.hypot(lock_dx, lock_dy) > TOUCH_DRAG_THRESHOLD:
                                            locked = False
                                            R.move(lock_dx, lock_dy)
                                        move = False
                                    else:
                                        move = not frozen
                                elif D.mode == "RPINCH":
                                    move = not inj.contact and not frozen
                                else:
                                    move = D.mode == "CURSOR" and D.cand not in PINCH_MODES and not frozen
                                if move:
                                    R.move(dx, dy)
                                px, py = R.x, R.y
                            elif touch_mode:
                                px, py = motion.abs.step(ax, ay, w, h, S, now)
                                if motion.abs.was_first:
                                    inj.jump(px, py)
                            else:
                                dx, dy = motion.step(ax, ay, dom["palm"], w, h, S, now)

                        if not touch_mode:
                            # ---------- Events: aim hand ----------
                            if d_lost:
                                release_mouse()
                                motion.reset()
                                scroll_ref = None
                                last_wrist = None
                            if d_old is not None:
                                scroll_ref, scroll_acc = None, 0.0
                                if d_old == "PINCH":
                                    release_mouse()
                                if active and D.mode in PINCH_MODES:
                                    pos = history.at(pinch_t0 - PINCH_LOOKBACK)
                                    if pos is not None:                 # click where you aimed
                                        cur_x, cur_y = pos
                                    glider.set_target(cur_x, cur_y)
                                    glider.snap()
                                    if D.mode == "PINCH":
                                        pyautogui.mouseDown()
                                        mouse_down = True
                                        locked = True
                                        lock_dx = lock_dy = 0.0
                                        if CLICK_SOUND:
                                            sound.play("click")
                                    elif D.mode == "RPINCH":
                                        pyautogui.rightClick()
                                        halo.flash("rclick")
                                    else:
                                        pyautogui.middleClick()
                                        halo.flash("mclick")

                            # ---------- Events: optional second hand ----------
                            if m_old is not None and M.mode in PINCH_MODES and active:
                                glider.snap()
                                pyautogui.rightClick()
                                halo.flash("rclick")

                            # ---------- Continuous actions ----------
                            if active and dom:
                                move_ok = False
                                if D.mode == "CURSOR":
                                    move_ok = D.cand not in PINCH_MODES and not frozen
                                elif D.mode == "PINCH":
                                    if mouse_down and locked:
                                        lock_dx += dx
                                        lock_dy += dy
                                        if math.hypot(lock_dx, lock_dy) > DRAG_THRESHOLD:
                                            locked = False             # moved far enough: it's a drag now
                                    elif not frozen:
                                        move_ok = True
                                elif D.mode == "SCROLL":
                                    y = (pts[8][1] + pts[12][1]) / 2
                                    if scroll_ref is not None:
                                        dyy = scroll_ref - y
                                        if abs(dyy) > SCROLL_DEADZONE:
                                            scroll_acc += dyy * SCROLL_GAIN
                                            n = int(scroll_acc)
                                            if n:
                                                pyautogui.scroll(n)
                                                scroll_acc -= n
                                    scroll_ref = y
                                if move_ok:
                                    cur_x = min(max(cur_x + dx, 6.0), SCREEN_W - 7.0)
                                    cur_y = min(max(cur_y + dy, 6.0), SCREEN_H - 7.0)
                                    glider.set_target(cur_x, cur_y)
                                history.add(now, cur_x, cur_y)
                        else:
                            # ---------- AIR TOUCH: virtual finger + real Windows touch input ----------
                            if d_lost:
                                release_mouse()
                                motion.reset()
                                scroll_ref, scroll_anchor, last_wrist = None, None, None
                            if d_old is not None:
                                scroll_ref, scroll_acc = None, 0.0
                                scroll_anchor = None
                                if d_old == "PINCH" and mouse_down:              # leaving the pinch = lift the finger
                                    inj.up()
                                    mouse_down = False
                                if scroll_touching:
                                    inj.up()
                                    scroll_touching = False
                                if active and px is not None and D.mode in ("PINCH", "RPINCH"):
                                    pos = history.at(pinch_t0 - PINCH_LOOKBACK) or (px, py)      # touch lands where you AIMED
                                    if (now - last_tap[0] < TOUCH_DOUBLE_TAP_WINDOW and
                                            math.hypot(pos[0] - last_tap[1], pos[1] - last_tap[2]) < TOUCH_DOUBLE_TAP_RADIUS):
                                        pos = (last_tap[1], last_tap[2])                         # double-tap lands on the first tap
                                    if D.mode == "PINCH":
                                        if inj.down(pos[0], pos[1]):
                                            mouse_down, locked, press_pos = True, True, pos
                                            press_raw = motion.abs.raw
                                            R.set_pos(pos[0], pos[1])
                                            lock_dx = lock_dy = 0.0
                                            last_tap = (now, pos[0], pos[1])
                                            halo.flash("tap")
                                            if CLICK_SOUND:
                                                sound.play("click")
                                    elif inj.long_press(pos[0], pos[1], TOUCH_LONG_PRESS):       # press-and-hold = context menu
                                        halo.flash("rclick", TOUCH_LONG_PRESS)

                            if m_old is not None and M.mode in PINCH_MODES and active and px is not None:
                                if inj.long_press(px, py, TOUCH_LONG_PRESS):                     # optional 2nd hand: press-and-hold
                                    halo.flash("rclick", TOUCH_LONG_PRESS)

                            if active and px is not None:
                                if D.mode == "SCROLL":
                                    if scroll_anchor is None:
                                        scroll_anchor = (px, py)
                                    if not scroll_touching and math.hypot(px - scroll_anchor[0], py - scroll_anchor[1]) > SCROLL_START_PX:
                                        scroll_axis = None
                                        if TOUCH_SCROLL_AXIS_LOCK:
                                            scroll_axis = "y" if abs(py - scroll_anchor[1]) >= abs(px - scroll_anchor[0]) else "x"
                                        if inj.down(scroll_anchor[0], scroll_anchor[1]):
                                            scroll_touching = True
                                    if scroll_touching:
                                        inj.set_target(scroll_anchor[0] if scroll_axis == "y" else px,
                                                       scroll_anchor[1] if scroll_axis == "x" else py)
                                    else:
                                        inj.set_target(px, py)                                   # not swiping yet: just hovering
                                elif D.mode == "PINCH":
                                    if mouse_down and locked:
                                        inj.set_target(press_pos[0], press_pos[1])               # a tap stays put
                                        if not relax and math.hypot(motion.abs.raw[0] - press_raw[0], motion.abs.raw[1] - press_raw[1]) > TOUCH_DRAG_THRESHOLD:
                                            locked = False                                       # moved far enough: it's a drag now
                                    else:
                                        inj.set_target(px, py)
                                elif D.mode == "CURSOR":
                                    if D.cand not in PINCH_MODES and not frozen:
                                        inj.set_target(px, py)                                   # hover
                                elif D.mode == "RPINCH" and not inj.contact:
                                    inj.set_target(px, py)
                                history.add(now, px, py)

                        was_active = active

                        # ---------- Cursor halo (feedback where your eyes are) ----------
                        halo.set_pos((inj.x, inj.y) if touch_mode else None)
                        if not active or dom is None:
                            halo.set("off")
                        elif frozen or D.mode == "PAUSED":
                            halo.set("frozen")
                        elif D.mode == "PINCH":
                            halo.set("drag" if (mouse_down and not locked) else "down")
                        elif D.mode in PINCH_MODES:
                            halo.set("pinch", 1.0)
                        elif D.mode == "SCROLL":
                            halo.set("scroll")
                        else:
                            top = S.pinch_off * 1.3
                            prog = 0.0
                            if D.ratio is not None:
                                prog = max(0.0, min(1.0, (top - D.ratio) / max(top - S.pinch_on, 1e-3)))
                            halo.set("pinch" if prog > 0.05 else "idle", prog)

                        # ---------- Drawing ----------
                        fps = 0.9 * fps + 0.1 * (1 / max(now - prev_t, 1e-6))
                        prev_t = now
                        if view_on:
                            for f in ignored:
                                draw_ignored(frame, f)
                            if dom:
                                draw_skeleton(frame, dom["pts"], DOM_COL[D.mode], D.mode, CURSOR_POINTS)
                            if mod:
                                mlabel = "RIGHT-CLICK" if M.mode in PINCH_MODES else \
                                    {"PAUSED": "FREEZE"}.get(M.mode, "OPTIONAL")
                                mcol = AMBER if M.mode in PINCH_MODES else \
                                    {"PAUSED": CYAN}.get(M.mode, GREEN)
                                draw_skeleton(frame, mod["pts"], mcol, mlabel)
                            idle_left = (max(0.0, SLEEP_IDLE - (now - power.last_hand))
                                         if (SLEEP_IDLE and power.awake and dom is None and mod is None) else None)
                            draw_hud(frame, fps, D, M, power.awake, mod_ok, dominant, S, zone, n_ignored,
                                     status_msg if now < status_until else "", idle_left,
                                     ("RELAX TOUCH" if relax else "AIR TOUCH") if touch_mode else "CURSOR MODE")
                            if cal.active:
                                draw_calibration(frame, cal, now)
                            elif diag_on:
                                draw_diag(frame, R if (touch_mode and relax) else None, S)
                            last_view = frame
                            cv2.imshow(WINDOW, frame)
                            window_open = True

            cam_was_ok = cam_ok
            if hud.available and now >= hud_next:
                hud_next = now + 1.0 / HUD_PUBLISH_HZ
                hud.update(hud_state, now)

            # ---------- Keys and global hotkeys ----------
            if window_open:
                key = cv2.waitKey(wait) & 0xFF
            else:
                time.sleep(0.004)
                key = 255
            for name in hot.poll():
                do_action(name)
            if key in KEYMAP:
                do_action(KEYMAP[key])
            if glider.failsafe:
                print("Failsafe triggered (mouse hit a screen corner). Exiting.")
                break
            if quit_flag:
                break
    except pyautogui.FailSafeException:
        print("Failsafe triggered (mouse hit a screen corner). Exiting.")
    finally:
        hud.stop()
        halo.stop()
        glider.stop()
        release_mouse()
        inj.stop()
        hands.close()
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
