"""
JARVIS STAGE 3 - COMMAND GESTURES + ACTION MANAGER (Windows)

Everything from stage 2 still works exactly as before (air touch, cursor mode, calibration, shaka keyboard...).
Stage 3 adds, without touching the tracking engine:
  * ACTION MANAGER  gesture recognition -> Action Manager -> (input injection | Windows actions | app actions).
    Every action is validated, has a cooldown, and risky ones (close window / tab / desktop) need the same
    gesture REPEATED within a few seconds. Future voice / AI code calls the same manager (see ActionManager.execute
    and ActionManager.handle_request); the gesture engine never has to change.
  * COMMAND GESTURES (all of them are plain CURSOR / PAUSED poses to the old classifier, so nothing old changes).
    Form the pose, keep the hand steady ~0.25 s (the pointer freezes), then SWIPE (left/right/up/down) or HOLD still:
      THREE fingers (index+middle+ring)   desktop layer : swipe L/R = virtual desktop, up = Task View,
                                          down = switch window, hold = screenshot
      HORNS (index+little, thumb tucked)  window layer  : swipe L/R = snap left/right, up = maximise/restore,
                                          down = minimise, hold = close window (asks you to repeat)
      ILY (thumb+index+little out)        system layer  : swipe up/down = brightness, left = mute, right = play/pause,
                                          hold = next gesture profile
      THUMB UP / THUMB DOWN (fist)        hold = volume up / down (repeats while you hold, capped)
      SHAKA hold                          on-screen keyboard (stage 2 gesture; now toggles open/closed)
      TWO OPEN PALMS held 1.5 s           EMERGENCY STOP: lifts every touch, sleeps, refuses actions until released
  * PROFILES + CONTEXT: edit (clipboard), launcher (apps), media; and in browsers / File Explorer the swipes
    become tab / back-forward navigation (AUTO_CONTEXT). Everything is customisable in jarvis_gestures.json
    (python jarvis_stage3.py --init-gestures writes a template). Ctrl+Alt+R reloads it, Ctrl+Alt+G changes profile.
  * RELIABILITY: touch taps are held >= TOUCH_MIN_HOLD, touch injection re-initialises after failures, a dead-man
    release lifts a stuck touch if the program stalls, hybrid mouse fallback (never touch AND mouse for one press),
    drag survives tracker flicker, multi-monitor offsets on top of the existing per-monitor DPI awareness (--monitor / Ctrl+Alt+O).
  New hotkeys: Ctrl+Alt+E emergency stop   G next profile   O next monitor   R reload gesture file
  New command line: --monitor primary|all|N   --gesture-file PATH   --init-gestures   (--selftest now also tests stage 3)

JARVIS v6 - RELAXED AIR TOUCH (Windows)  +  KEYBOARD GESTURE

NEW: hold the SHAKA pose (thumb + little finger stretched out, the other three fingers curled, like a
  phone call sign) steady for ~1 s and the Windows on-screen keyboard opens. Hold, release, wait ~2 s to
  repeat. It never fires during a pinch, scroll, fist, drag or while the hand is moving.
  Settings: KEYBOARD_* constants near the top (KEYBOARD_KIND = "osk" or "touch", KEYBOARD_POSE, timings).

NEW in v6: RELAX motion (default). A trackpad for your wrist: the whole screen from small movements.
  * You calibrate a COMFORTABLE range (not a stretch). X and Y are measured separately, so the
    up/down wrist tilt (which moves the hand less in the camera image) needs no extra effort.
  * Speed-adaptive: slow = precise, medium = comfortable, quick wrist flick = far.
  * Edge assist: near the top / bottom / left / right the gain rises smoothly, so the last bit of
    the screen is easy to reach. It depends only on WHERE the finger is (no jumps, no drift).
  * Fist = clutch: lower your arm, reposition, open the hand; the finger stays where it was.
  Ctrl+Alt+F = more sensitive   Ctrl+Alt+S = less sensitive   Ctrl+Alt+D = diagnostics overlay
  Ctrl+Alt+K = recalibrate your comfortable range (do it once after updating to this version)
  Check the maths without a camera: python test23.py --selftest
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
                                      N next camera  P preview on/off   Q quit
Command line:  --mode touch|cursor  --motion relative|absolute  --diag  --selftest  --camera N  --list-cameras  --no-preview  --no-halo  --no-sound  --awake

Safety: slam your PHYSICAL mouse into a screen corner to abort (PyAutoGUI failsafe).
Moving the physical mouse while active simply re-syncs the cursor to it.
"""
import argparse
import atexit
import collections
import ctypes
import json
import math
import os
import subprocess
import threading
import time

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)      # per-monitor DPI aware (unchanged from stage 2): every coordinate is a real pixel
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
           "faster": "F", "slower": "S", "diag": "D",
           "stop": "E", "profile": "G", "monitor": "O", "reload": "R"}      # stage 3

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

# --- Keyboard gesture: hold a pose to open the Windows on-screen keyboard (hands-free typing) ---
KEYBOARD_GESTURE = True        # False = feature off
KEYBOARD_POSE = "shaka"        # "shaka" = thumb + little finger out, other fingers curled | "ily" = thumb + index + little finger out
KEYBOARD_KIND = "osk"          # "osk" = classic on-screen keyboard (osk.exe, dependable) | "touch" = touch keyboard (TabTip.exe; falls back to osk)
KEYBOARD_HOLD = 0.9            # seconds the pose must be held, steady
KEYBOARD_COOLDOWN = 2.0        # seconds after a trigger before the next one can fire
KEYBOARD_RELEASE = 0.35        # the pose must be gone this long before it can trigger again
KEYBOARD_GRACE = 0.20          # a drop-out shorter than this does not restart the hold (tracker flicker)
KEYBOARD_STILL = 0.5           # the hand may drift at most this many palm-widths during the hold
KEYBOARD_STABILITY = 0.8       # share of the hold's frames that must show the pose (unstable detections never trigger)
KEYBOARD_THUMB_OUT = 0.75      # thumb tip to index knuckle, in palm sizes: above this the thumb counts as stretched out
KEYBOARD_HINT_AFTER = 0.3      # show "hold still" in the status line after this long (0 = never show it)
KEYBOARD_TOGGLE = True         # the keyboard gesture closes the keyboard when it is already open (False = stage 2: only ever opens)

# --- Stage 3: command gestures (pose + swipe / hold) ---------------------------------------------------
COMMAND_GESTURES = True        # False = only the stage 2 gestures
CMD_ARM_TIME = 0.25            # the pose must be held steady this long before swipes / holds count (the pointer freezes meanwhile)
CMD_FREEZE_AFTER = 0.12        # the pointer stops following the hand once a command pose has been stable this long
CMD_GRACE = 0.20               # a pose drop-out shorter than this does not restart anything (tracker flicker)
CMD_REARM = 0.35               # the pose must be gone this long after an action before it can act again
CMD_COOLDOWN = 0.9             # minimum seconds between two command gestures
CMD_HOLD_TIME = 1.2            # steady hold (seconds, counted after the pose armed) for "<pose>.hold" actions
CMD_STILL = 0.45               # the hand may drift at most this many palm-widths during a hold
CMD_SWIPE_DIST = 1.5           # a swipe must travel this many palm-widths ...
CMD_SWIPE_SPEED = 3.0          # ... at least this fast (palm-widths per second) ...
CMD_SWIPE_WINDOW = 0.45        # ... within this many seconds
CMD_AXIS_RATIO = 1.7           # ... and be this much more horizontal than vertical (or vice versa): diagonals are ignored
THUMB_HOLD = 0.7               # thumbs up / down: seconds to hold before the first action
THUMB_REPEAT = 0.45            # then repeat every this many seconds (only for repeatable actions such as volume)
THUMB_MAX_REPEATS = 12         # at most this many repeats per hold; release the thumb to start again
THUMB_VERT_MIN = 0.45          # the thumb (knuckle to tip) must reach this many palm sizes up / down ...
THUMB_AXIS = 1.5               # ... and be this much more vertical than horizontal ...
THUMB_CLEAR = 0.15             # ... and its tip must clear the knuckle line by this many palm sizes
ESTOP_GESTURE = True           # two open palms held = emergency stop
ESTOP_HOLD = 1.5               # seconds both palms must be held up and fairly still
ESTOP_COOLDOWN = 3.0
ESTOP_CLEAR_AFTER = 1.5        # after a stop, hands must be out of view this long before the latch lifts (Ctrl+Alt+J lifts it at once)

# --- Stage 3: Action Manager ---------------------------------------------------------------------------
CONFIRM_TIMEOUT = 4.0          # risky actions: repeat the same gesture within this time to confirm
ACTION_GLOBAL_GAP = 0.35       # minimum seconds between two gesture-triggered actions (any kind)
PROFILE_TIMEOUT = 90.0         # a non-default gesture profile falls back to "default" after this long without a gesture (0 = never)
AUTO_CONTEXT = True            # in browsers / File Explorer the "default" profile gets tab / back-forward navigation
VOLUME_PRESSES = 2             # volume key presses per step (Windows changes 2 % per press)
BRIGHTNESS_STEP = 10           # percent per brightness step (laptop panels / WMI-capable displays only)
BRIGHTNESS_TIMEOUT = 8.0       # give up on the PowerShell brightness helper after this long
BROWSER_EXES = ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe")

# --- Stage 3: touch reliability / hybrid mouse fallback -------------------------------------------------
TOUCH_MIN_HOLD = 0.06          # a tap stays down at least this long (very short taps are dropped by the taskbar / Start menu)
TOUCH_DEADMAN = 1.5            # seconds without a heartbeat from the main loop while a touch is held -> the touch is lifted
MOUSE_FALLBACK = True          # use a real mouse click for a press when touch injection fails / is unsuitable (never both)
MOUSE_FALLBACK_CLASSES = ("TscShellContainerClass",)   # window classes that ignore touch input (Remote Desktop client); add more in your copy
RIGHT_CLICK_METHOD = "touch"   # "touch" = press-and-hold (stage 2 behaviour) | "mouse" = real right-click at the finger position
PINCH_DRAG_RELEASE_EXTRA = 2   # while dragging, leaving the pinch needs this many extra frames (a flickering tracker no longer drops the drag)
MONITOR = "primary"            # which screen the virtual finger covers: "primary" | "all" | 1, 2, 3 ... (1 = primary). Ctrl+Alt+O cycles

# Relative (trackpad-style) motion
REACH_BOOST = 1.0              # extra gain on top of your calibrated relaxed reach (>1 = even smaller movements)
ACCEL_MIN = 0.6                # gain for slow, precise movement
ACCEL_MAX = 2.0                # gain for fast flicks
ACCEL_SPEED = 1200.0           # hand speed (screen-px/s equivalent) where full acceleration is reached
GLITCH_FRAC = 0.30             # ignore single-frame jumps bigger than this fraction of the screen width
DEFAULT_PALM_FRAC = 0.09       # palm width / frame width, used until calibrated
TAKEOVER_PX = 40               # physical mouse is this far from where we put it -> re-sync to it

CAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_calibration.json")
GESTURE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_gestures.json")

CYAN = (255, 220, 0)
AMBER = (0, 190, 255)
RED = (60, 60, 255)
GREEN = (120, 255, 120)
DIMC = (120, 110, 0)

pyautogui.PAUSE = 0
pyautogui.FAILSAFE = True
SCREEN_X0, SCREEN_Y0 = 0, 0                    # top-left of the controlled screen inside the Windows virtual desktop
SCREEN_W, SCREEN_H = pyautogui.size()          # size of the controlled screen (primary monitor until select_monitor() runs)
mp_hands = mp.solutions.hands


# ====================== Screen geometry: monitors and DPI ======================
# The whole engine works in "screen-local" pixels (0..SCREEN_W-1, 0..SCREEN_H-1). Only the code that talks to Windows
# (touch injection, cursor moves, cursor reads, the halo) adds / subtracts SCREEN_X0 / SCREEN_Y0, so the primary
# monitor (offset 0,0) behaves exactly as in stage 2. The process is per-monitor DPI aware, so every number here is
# a real pixel; mixed-DPI desktops therefore line up with what Windows injects.
def list_monitors():
    """[{x, y, w, h, primary}] in Windows virtual-desktop pixels, primary first. [] when it cannot be read."""
    if os.name != "nt":
        return []
    out = []
    try:
        class _MI(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint32), ("rcMonitor", _RECT), ("rcWork", _RECT), ("dwFlags", ctypes.c_uint32)]

        u = ctypes.WinDLL("user32")
        cb_t = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_RECT), ctypes.c_void_p)
        u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MI)]

        def cb(hmon, _hdc, _rc, _lp):
            mi = _MI()
            mi.cbSize = ctypes.sizeof(_MI)
            if u.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                r = mi.rcMonitor
                out.append({"x": r.left, "y": r.top, "w": r.right - r.left, "h": r.bottom - r.top,
                            "primary": bool(mi.dwFlags & 1)})
            return 1

        u.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p, cb_t, ctypes.c_void_p]
        u.EnumDisplayMonitors(None, None, cb_t(cb), None)
    except Exception:
        return []
    out.sort(key=lambda m: (not m["primary"], m["x"], m["y"]))
    return out


def virtual_desktop():
    """(x, y, w, h) of the whole virtual desktop (all monitors), or None."""
    if os.name != "nt":
        return None
    try:
        g = ctypes.windll.user32.GetSystemMetrics
        w, h = g(78), g(79)                       # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN
        return (g(76), g(77), w, h) if w > 0 and h > 0 else None   # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN
    except Exception:
        return None


def parse_monitor_spec(spec):
    """'primary' | 'all' | N (1-based) -> normalised spec, or None when it is not valid."""
    if spec is None:
        return None
    if isinstance(spec, str):
        t = spec.strip().lower()
        if t in ("primary", "all"):
            return t
        if t.isdigit() and int(t) >= 1:
            return int(t)
        return None
    if isinstance(spec, int) and not isinstance(spec, bool) and spec >= 1:
        return spec
    return None


def select_monitor(spec, monitors=None, desktop=None):
    """Point the engine at one monitor ('primary', N) or the whole desktop ('all'). Returns (spec_used, description).
    Falls back to the primary monitor when the request cannot be satisfied. Call before building motion objects."""
    global SCREEN_X0, SCREEN_Y0, SCREEN_W, SCREEN_H
    spec = parse_monitor_spec(spec) or "primary"
    mons = list_monitors() if monitors is None else monitors
    note = ""
    if spec == "all":
        vd = virtual_desktop() if desktop is None else desktop
        if vd:
            SCREEN_X0, SCREEN_Y0, SCREEN_W, SCREEN_H = vd
            return "all", "all monitors %dx%d" % (SCREEN_W, SCREEN_H)
        spec, note = "primary", " (virtual desktop unavailable)"
    if mons:
        idx = 0 if spec == "primary" else spec - 1
        if idx >= len(mons):
            idx, spec, note = 0, "primary", " (that monitor does not exist)"
        m = mons[idx]
        SCREEN_X0, SCREEN_Y0, SCREEN_W, SCREEN_H = m["x"], m["y"], m["w"], m["h"]
        return spec, "monitor %d %dx%d%s" % (idx + 1, SCREEN_W, SCREEN_H, note)
    SCREEN_X0, SCREEN_Y0 = 0, 0
    SCREEN_W, SCREEN_H = pyautogui.size()
    return "primary", "primary %dx%d%s" % (SCREEN_W, SCREEN_H, note)


def next_monitor_spec(current, count):
    """Cycle: primary -> 2 -> ... -> count -> all (only when there is more than one monitor) -> primary."""
    cur = parse_monitor_spec(current) or "primary"
    order = ["primary"] + list(range(2, count + 1)) + (["all"] if count > 1 else [])
    if cur == 1:
        cur = "primary"
    if cur not in order:
        return "primary"
    return order[(order.index(cur) + 1) % len(order)]


def cursor_local():
    """The real cursor position in screen-local pixels, clamped onto the controlled screen."""
    p = pyautogui.position()
    return (min(max(p[0] - SCREEN_X0, 0), SCREEN_W - 1), min(max(p[1] - SCREEN_Y0, 0), SCREEN_H - 1))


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
        self.monitor = None            # remembered monitor choice ("primary" | "all" | N), None = use MONITOR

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
        self.monitor = parse_monitor_spec(d.get("monitor"))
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
        if self.monitor is not None:
            d["monitor"] = self.monitor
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
            pyautogui.moveTo(pos[0] + SCREEN_X0, pos[1] + SCREEN_Y0, _pause=False)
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
                    pyautogui.moveTo(pos[0] + SCREEN_X0, pos[1] + SCREEN_Y0, _pause=False)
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
        self.leave_extra = 0            # extra frames needed to LEAVE a pinch (the caller raises it while a drag is in progress)

    def update(self, pts, S):
        raw, self.ratio = classify(pts, self.mode, S)
        self.lost = 0
        if raw == self.cand:
            self.cnt += 1
        else:
            self.cand, self.cnt = raw, 1
        need = CONFIRM_BY_MODE.get(self.cand, CONFIRM_FRAMES)
        if self.mode == "PINCH" and self.cand != "PINCH":
            need += self.leave_extra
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


# ====================== Keyboard gesture ======================
# Pieces: keyboard_pose() looks at ONE frame; KeyboardGesture turns "pose seen" into "held steady for a while,
# once"; KeyboardLauncher opens the keyboard. None of them uses a thread, a timer or a polling loop: the main
# loop calls them once per frame (only when the hand is in plain CURSOR mode) and the launcher only when fired.
def thumb_out(pts):
    """Thumb stretched away from the palm: straight (IP joint angle) and its tip far from the index knuckle."""
    return (angle_at(pts[2], pts[3], pts[4]) > EXT_ANGLE and
            d3(pts[4], pts[5]) / max(palm_size(pts), 1.0) > KEYBOARD_THUMB_OUT)


def keyboard_pose(pts, S, pose=None):
    """True when the hand shows the keyboard pose. SHAKA: thumb + little finger out, index / middle / ring curled.
    ILY ("I love you" sign): thumb + index + little finger out, middle / ring curled. Both keep the thumb stretched
    AWAY from the fingertips: a thumb tucked beside a curled index finger looks like a pinch (a click) to the
    classifier. The classifier maps both poses to plain CURSOR, so no existing gesture uses them."""
    want = [False, False, False, True] if (pose or KEYBOARD_POSE) == "shaka" else [True, False, False, True]
    if finger_states(pts) != want:                             # index, middle, ring, pinky
        return False
    if pinch_ratio(pts) < S.pinch_off * 1.5:                   # thumb near the index fingertip = a pinch, never this
        return False
    return thumb_out(pts)


def keyboard_gate(active, have_hand, d_mode, d_cand, mouse_down, scroll_touching, touch_contact, frozen, m_cand):
    """May the keyboard pose count right now? Only in plain, settled CURSOR mode with nothing else in progress."""
    return bool(active and have_hand and d_mode == "CURSOR" and d_cand == "CURSOR" and not mouse_down
                and not scroll_touching and not touch_contact and not frozen and m_cand not in PINCH_MODES)


class KeyboardGesture:
    """Hold-to-trigger state machine (pure: no I/O, no timers, no threads). Call update() once per frame.
    Returns "fire" exactly once per deliberate hold, "hint" once when a hold has just become noticeable, else None.
      * the pose must be held KEYBOARD_HOLD seconds, with the hand nearly still (KEYBOARD_STILL palm-widths)
      * short drop-outs (KEYBOARD_GRACE) are tolerated; a flickering detection (< KEYBOARD_STABILITY) never fires
      * after a trigger the pose must be gone for KEYBOARD_RELEASE before it can count again
      * and at least KEYBOARD_COOLDOWN seconds must have passed since the last trigger"""

    def __init__(self, hold=None, cooldown=None, release=None, grace=None, still=None, stability=None, hint_after=None):
        self.hold = KEYBOARD_HOLD if hold is None else hold
        self.cooldown = KEYBOARD_COOLDOWN if cooldown is None else cooldown
        self.release = KEYBOARD_RELEASE if release is None else release
        self.grace = KEYBOARD_GRACE if grace is None else grace
        self.still = KEYBOARD_STILL if still is None else still
        self.stability = KEYBOARD_STABILITY if stability is None else stability
        self.hint_after = KEYBOARD_HINT_AFTER if hint_after is None else hint_after
        self.armed, self.last_fire, self.gap_since = True, -1e9, None
        self.reset()

    def reset(self):
        """Forget the current attempt (the cooldown and the 'must release first' rule are kept)."""
        self.since = self.anchor = None
        self.n = self.hits = 0
        self.hinted = False

    def _moved(self, center, palm):
        if center is None or self.anchor is None:
            return False
        return math.hypot(center[0] - self.anchor[0], center[1] - self.anchor[1]) > self.still * max(palm, 1.0)

    def update(self, now, present, center=None, palm=1.0):
        if not present:
            if self.gap_since is None:
                self.gap_since = now
            gap = now - self.gap_since
            if self.since is not None:
                if gap > self.grace:
                    self.reset()                       # gone too long: start over
                else:
                    self.n += 1                        # a short drop-out counts against stability
            if gap >= self.release:
                self.armed = True                      # fully released: may trigger again
            return None
        self.gap_since = None
        if not self.armed:                             # still holding the gesture that already fired
            return None
        if self.since is None or self._moved(center, palm):
            self.reset()
            self.since, self.anchor, self.n, self.hits = now, center, 1, 1
            return None
        self.n += 1
        self.hits += 1
        held = now - self.since
        if self.hint_after and not self.hinted and held >= self.hint_after:
            self.hinted = True
            return "hint"
        if held >= self.hold and now - self.last_fire >= self.cooldown:
            if self.hits >= self.stability * self.n:
                self.last_fire, self.armed = now, False
                self.reset()
                return "fire"
            self.reset()                               # too flickery to trust: begin again
        return None


class KeyboardLauncher:
    """Opens the Windows on-screen keyboard. One open() = at most one window lookup + at most one process start.
    No threads, no polling, no process scanning. 'Already open' is detected with a single FindWindow call plus the
    handle of the keyboard this object started itself. open() never raises and never waits for the keyboard.
      "osk"   osk.exe  (accessibility keyboard, window class OSKMainClass). The dependable choice.
      "touch" TabTip.exe (touch keyboard). Windows 11 may refuse to show it on PCs without a touch screen unless
              Settings > Personalization > Taskbar > "touch keyboard" is enabled; a failed start falls back to osk."""
    OSK_CLASS, TOUCH_CLASS = "OSKMainClass", "IPTip_Main_Window"

    def __init__(self, kind=None):
        self.kind = kind or KEYBOARD_KIND
        self.proc = None
        self.u = None
        if os.name == "nt":
            try:
                u = ctypes.WinDLL("user32")                    # private handle: other code's ctypes settings stay untouched
                u.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
                u.FindWindowW.restype = ctypes.c_void_p
                u.IsWindowVisible.argtypes = [ctypes.c_void_p]
                u.IsIconic.argtypes = [ctypes.c_void_p]
                u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
                u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
                self.u = u
            except Exception:
                self.u = None

    # --- thin wrappers around the OS (the only things a test needs to replace) ---
    def _window(self, cls):
        return (self.u.FindWindowW(cls, None) or 0) if self.u else 0

    def _visible(self, hwnd):
        return bool(self.u.IsWindowVisible(hwnd)) if self.u else False

    def _iconic(self, hwnd):
        return bool(self.u.IsIconic(hwnd)) if self.u else False

    def _restore(self, hwnd):
        if self.u:
            self.u.ShowWindow(hwnd, 9)                          # SW_RESTORE

    def _post(self, hwnd, msg, wparam=0, lparam=0):
        if self.u:
            self.u.PostMessageW(hwnd, msg, wparam, lparam)

    def _exists(self, path):
        return os.path.isfile(path)

    def _spawn(self, path):
        try:
            return subprocess.Popen([path], close_fds=True, creationflags=0x00000008)   # DETACHED_PROCESS: returns at once
        except OSError:
            os.startfile(path)                                  # ShellExecute fallback (e.g. a manifest that wants it)
            return None

    # --- logic ---
    def _osk_path(self):
        root = os.environ.get("SystemRoot", r"C:\Windows")
        for sub in ("System32", "Sysnative"):                   # Sysnative: 32-bit Python on 64-bit Windows
            path = os.path.join(root, sub, "osk.exe")
            if self._exists(path):
                return path
        return None

    def _touch_path(self):
        for var in ("CommonProgramW6432", "CommonProgramFiles"):
            base = os.environ.get(var)
            if base:
                path = os.path.join(base, "microsoft shared", "ink", "TabTip.exe")
                if self._exists(path):
                    return path
        return None

    def _start(self, path):
        try:
            self.proc = self._spawn(path)
            return True, ""
        except Exception as e:
            self.proc = None
            return False, "%s: %s" % (os.path.basename(path), e)

    # --- stage 3: close / toggle (open() above is unchanged) ---
    def is_open(self):
        """True when a keyboard we know about is on screen or being started (at most two window lookups)."""
        try:
            if self.proc is not None and self.proc.poll() is None:
                return True
            if self._window(self.OSK_CLASS):
                return True
            hwnd = self._window(self.TOUCH_CLASS)
            return bool(hwnd and self._visible(hwnd))
        except Exception:
            return False

    def close(self):
        """Closes the keyboard politely (window message, no process killing). Returns (state, message):
        "closed" | "not_open" | "failed"."""
        try:
            closed = False
            hwnd = self._window(self.OSK_CLASS)
            if hwnd:
                self._post(hwnd, 0x0010)                             # WM_CLOSE
                closed = True
            hwnd = self._window(self.TOUCH_CLASS)
            if hwnd and self._visible(hwnd):
                self._post(hwnd, 0x0112, 0xF060, 0)                  # WM_SYSCOMMAND / SC_CLOSE
                closed = True
            if closed:
                self.proc = None
                return "closed", "keyboard closed"
            if self.proc is not None and self.proc.poll() is None:   # still starting: no window yet
                self.proc.terminate()
                self.proc = None
                return "closed", "keyboard closed"
            return "not_open", "keyboard is not open"
        except Exception as e:
            return "failed", "unexpected error: %s" % e

    def toggle(self):
        """Open when closed (or minimised: restore), close when open. Returns (state, message) like open()/close()."""
        try:
            hwnd = self._window(self.OSK_CLASS)
            if hwnd and self._iconic(hwnd):
                return self.open()                                   # minimised: bring it back instead of closing
            if self.is_open():
                return self.close()
        except Exception as e:
            return "failed", "unexpected error: %s" % e
        return self.open()

    def open(self):
        """Returns (state, message). state: "opened" | "already" | "failed"."""
        try:
            return self._open()
        except Exception as e:
            return "failed", "unexpected error: %s" % e

    def _open(self):
        if self.proc is not None and self.proc.poll() is None:
            return "already", "keyboard already open"           # the one we started is still running (or still starting)
        self.proc = None
        hwnd = self._window(self.OSK_CLASS)                      # already on screen (opened by hand / earlier session)
        if hwnd:
            if self._iconic(hwnd):
                self._restore(hwnd)                              # minimised: bring it back
            return "already", "keyboard already open"
        why = ""
        if self.kind == "touch":
            hwnd = self._window(self.TOUCH_CLASS)
            if hwnd and self._visible(hwnd):
                return "already", "keyboard already open"
            path = self._touch_path()
            if path:
                ok, why = self._start(path)
                if ok:
                    return "opened", "touch keyboard"
            else:
                why = "TabTip.exe not found"
        path = self._osk_path()
        if not path:
            return "failed", (why + "; " if why else "") + "osk.exe not found"
        ok, err = self._start(path)
        return ("opened", "on-screen keyboard") if ok else ("failed", err)


# ====================== Stage 3: command gestures (recognition only) ======================
# Layer 1 of 4. This layer only turns hand landmarks into gesture NAMES such as "three.left" or "horns.hold".
# It knows nothing about Windows, keys or apps: the names go to the Action Manager (layer 2), which looks up what
# they are bound to. Like the keyboard gesture it is pure logic: no threads, no timers, no I/O; the main loop
# calls it once per frame and only while the hand is in a plain CURSOR (or, for thumbs, PAUSED) state.
#
# Poses (all are plain CURSOR / PAUSED to the old classifier, so no stage 2 gesture changes):
#   three      index + middle + ring up, little finger curled          (not the peace-sign scroll: that has ring curled)
#   horns      index + little up, middle + ring curled, thumb tucked
#   ily        index + little up, middle + ring curled, thumb stretched out (disabled when KEYBOARD_POSE == "ily")
#   thumbup / thumbdown   fist with the thumb clearly raised / lowered
#   (shaka stays with the stage 2 KeyboardGesture)
COMMAND_SWIPE_POSES = ("three", "horns", "ily")
COMMAND_DIRECTIONS = ("left", "right", "up", "down")
THUMB_POSES = ("thumbup", "thumbdown")
VALID_GESTURES = frozenset([p + "." + d for p in COMMAND_SWIPE_POSES for d in COMMAND_DIRECTIONS + ("hold",)]
                           + [p + ".hold" for p in THUMB_POSES] + ["shaka.hold"])


def thumb_dir(pts, ext=None):
    """'up' / 'down' when a FIST shows a clearly raised / lowered thumb, else None. A tucked thumb never counts:
    the tip must stand out of the knuckle line by THUMB_CLEAR palm sizes."""
    if ext is None:
        ext = finger_states(pts)
    if any(ext):
        return None
    ps = max(palm_size(pts), 1.0)
    if angle_at(pts[2], pts[3], pts[4]) < EXT_ANGLE:                 # thumb must be straight
        return None
    dx, dy = pts[4][0] - pts[2][0], pts[4][1] - pts[2][1]            # thumb knuckle -> tip (image y grows downward)
    if abs(dy) < THUMB_VERT_MIN * ps or abs(dy) < THUMB_AXIS * abs(dx):
        return None
    knuckles = [pts[i][1] for i in (5, 9, 13, 17)]
    if dy < 0:
        return "up" if pts[4][1] < min(knuckles) - THUMB_CLEAR * ps else None
    return "down" if pts[4][1] > max(knuckles) + THUMB_CLEAR * ps else None


def command_pose(pts, S, ily_ok=True):
    """The command pose this hand shows: three | horns | ily | thumbup | thumbdown | None."""
    ext = finger_states(pts)                                         # index, middle, ring, pinky
    if not any(ext):
        d = thumb_dir(pts, ext)
        return None if d is None else "thumb" + d
    if ext == [True, True, True, False]:
        return "three"
    if ext == [True, False, False, True]:
        if thumb_out(pts):
            return "ily" if ily_ok else None
        return "horns"
    return None


def command_gate(active, have_hand, d_mode, d_cand, mouse_down, scroll_touching, touch_contact, frozen, m_cand, pose):
    """May a command pose count right now? Only in a plain, settled CURSOR state (thumbs: settled fist) and with
    nothing else in progress: no pinch, drag, swipe-scroll, touch contact, second-hand freeze / pinch."""
    if not (active and have_hand and pose and not mouse_down and not scroll_touching and not touch_contact
            and not frozen and m_cand not in PINCH_MODES):
        return False
    want = "PAUSED" if pose in THUMB_POSES else "CURSOR"
    return d_mode == want and d_cand == want


def _mult(v):
    try:
        return min(2.0, max(0.5, float(v)))
    except (TypeError, ValueError):
        return 1.0


class CmdParams:
    """Timings and distances of the command gestures: the module constants x your sensitivity multipliers
    (0.5 .. 2.0 each; in jarvis_gestures.json -> "sensitivity")."""

    def __init__(self, swipe_distance=1.0, swipe_speed=1.0, hold_time=1.0, cooldown=1.0):
        self.arm, self.freeze_after, self.grace, self.rearm = CMD_ARM_TIME, CMD_FREEZE_AFTER, CMD_GRACE, CMD_REARM
        self.cooldown = CMD_COOLDOWN * _mult(cooldown)
        self.hold = CMD_HOLD_TIME * _mult(hold_time)
        self.still = CMD_STILL
        self.swipe_dist = CMD_SWIPE_DIST * _mult(swipe_distance)
        self.swipe_speed = CMD_SWIPE_SPEED * _mult(swipe_speed)
        self.window, self.axis = CMD_SWIPE_WINDOW, CMD_AXIS_RATIO
        self.thumb_hold = THUMB_HOLD * _mult(hold_time)
        self.repeat_every, self.max_repeats = THUMB_REPEAT, THUMB_MAX_REPEATS

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        return cls(d.get("swipe_distance", 1.0), d.get("swipe_speed", 1.0), d.get("hold_time", 1.0), d.get("cooldown", 1.0))


class CommandGestures:
    """Pose -> "ready" -> swipe or hold -> ONE event, then release-to-rearm. Call update() once per frame.
    Returns None or (kind, gesture, is_repeat) with kind "ready" | "hint" | "fire".
      * the pose must be held steady CMD_ARM_TIME before anything can happen (moving with the pose restarts it),
      * a swipe is a fast, mostly straight stroke of CMD_SWIPE_DIST palm-widths; diagonals and slow drifts are ignored,
      * a hold is the hand staying within CMD_STILL palm-widths for CMD_HOLD_TIME,
      * after an event the pose must disappear for CMD_REARM before it can act again (so the return stroke of a
        swipe, or keeping the pose up, never fires a second action), and CMD_COOLDOWN separates any two events,
      * thumbs repeat every THUMB_REPEAT (capped at THUMB_MAX_REPEATS) so volume can be held down; the Action
        Manager lets only repeatable actions through,
      * drop-outs shorter than CMD_GRACE (tracker flicker) are ignored.
    holding(now) tells the caller to keep the pointer still while a pose is stable."""

    def __init__(self, params=None):
        self.p = params or CmdParams()
        self.armed = True
        self.gap_since = None
        self.last_fire = -1e9
        self._reset()

    def _reset(self):
        self.pose = None
        self.since = self.anchor = self.still_since = None
        self.hist = collections.deque()
        self.ready = self.hinted = False
        self.repeats = 0
        self.next_repeat = None

    def holding(self, now):
        return self.pose is not None and self.since is not None and now - self.since >= self.p.freeze_after

    def update(self, now, pose, center=None, palm=1.0):
        p = self.p
        if pose is None:
            if self.gap_since is None:
                self.gap_since = now
            gap = now - self.gap_since
            if self.pose is not None and gap > p.grace:
                self._reset()
            if gap >= p.rearm:
                self.armed = True
            return None
        self.gap_since = None
        palm = max(palm, 1.0)
        cx, cy = center
        if pose != self.pose:                                   # a new pose (or the very first frame of one)
            self._reset()
            self.pose, self.since, self.anchor, self.still_since = pose, now, (cx, cy), now
            self.hist.append((now, cx, cy))
            return None
        self.hist.append((now, cx, cy))
        cut = now - p.window - 0.1
        while len(self.hist) > 1 and self.hist[0][0] < cut:
            self.hist.popleft()
        if not self.armed:
            return None
        moved = math.hypot(cx - self.anchor[0], cy - self.anchor[1])
        if not self.ready:
            if moved > p.still * palm:                          # still travelling: arming starts over
                self.anchor, self.since, self.still_since = (cx, cy), now, now
                self.hist.clear()
                self.hist.append((now, cx, cy))
                return None
            if now - self.since >= p.arm:
                self.ready = True
                self.anchor, self.still_since = (cx, cy), now
                self.hist.clear()
                self.hist.append((now, cx, cy))
                return ("ready", pose, False)
            return None
        if pose in THUMB_POSES:
            return self._thumb(now, pose, cx, cy, palm)
        ev = self._swipe(now, pose, cx, cy, palm)
        if ev:
            return ev
        if moved > p.still * palm:                              # drifted slowly: neither a hold nor a swipe
            self.anchor, self.still_since, self.hinted = (cx, cy), now, False
            return None
        still = now - self.still_since
        if not self.hinted and still >= 0.5 * p.hold:
            self.hinted = True
            return ("hint", pose + ".hold", False)
        if still >= p.hold and now - self.last_fire >= p.cooldown:
            return self._fire(now, pose + ".hold")
        return None

    def _fire(self, now, gesture):
        self.armed = False
        self.last_fire = now
        self.hist.clear()
        return ("fire", gesture, False)

    def _swipe(self, now, pose, cx, cy, palm):
        p, h = self.p, self.hist
        cut = now - p.window
        while len(h) > 1 and h[0][0] < cut:
            h.popleft()
        t0, x0, y0 = h[0]
        dt = now - t0
        if dt < 0.08:
            return None
        dx, dy = cx - x0, cy - y0
        dist = math.hypot(dx, dy)
        if dist < p.swipe_dist * palm or dist < p.swipe_speed * palm * dt:
            return None
        ax, ay = abs(dx), abs(dy)
        if max(ax, ay) < p.axis * min(ax, ay):                  # diagonal: ambiguous, ignore
            return None
        if now - self.last_fire < p.cooldown:
            return None
        d = ("right" if dx > 0 else "left") if ax > ay else ("down" if dy > 0 else "up")
        return self._fire(now, pose + "." + d)

    def _thumb(self, now, pose, cx, cy, palm):
        p = self.p
        if math.hypot(cx - self.anchor[0], cy - self.anchor[1]) > palm:        # thumbs tolerate a wobbly hand
            self.anchor = (cx, cy)
            if self.next_repeat is None:
                self.still_since = now
            return None
        g = pose + ".hold"
        if self.next_repeat is None:
            if now - self.still_since >= p.thumb_hold and now - self.last_fire >= p.cooldown:
                self.last_fire = now
                self.next_repeat = now + p.repeat_every
                return ("fire", g, False)
            return None
        if now >= self.next_repeat:
            if self.repeats >= p.max_repeats:
                self.armed = False                              # capped: release the thumb to start again
                return None
            self.repeats += 1
            self.next_repeat = now + p.repeat_every
            self.last_fire = now
            return ("fire", g, True)
        return None


# ====================== Stage 3: input injection + Windows / application actions ======================
# Layers 2-4 of 4:  KeySender = native keyboard injection (SendInput)   WinSystem = Windows / system actions
# AppLauncher = application actions.  None of them knows about gestures. Each wraps the OS in a few thin
# methods (names start with "_") so the unit tests can replace exactly those and run on any machine.
VK_CODES = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "tab": 0x09, "esc": 0x1B, "enter": 0x0D,
            "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "f4": 0x73, "f5": 0x74, "prtsc": 0x2C,
            "mute": 0xAD, "voldown": 0xAE, "volup": 0xAF, "next": 0xB0, "prev": 0xB1, "play": 0xB3}
_EXTENDED_VK = frozenset([0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0x5B, 0x5C, 0xA3, 0xA5])


def parse_combo(combo):
    """'ctrl+shift+tab' -> [0x11, 0x10, 0x09]. Letters and digits map to their ASCII virtual-key code."""
    keys = [k.strip().lower() for k in str(combo).split("+") if k.strip()]
    if not keys:
        raise ValueError("empty key combination")
    out = []
    for k in keys:
        if k in VK_CODES:
            out.append(VK_CODES[k])
        elif len(k) == 1 and k.isalnum() and k.isascii():
            out.append(ord(k.upper()))
        else:
            raise ValueError("unknown key %r" % k)
    return out


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16), ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("mouseData", ctypes.c_uint32),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_uint32), ("wParamL", ctypes.c_uint16), ("wParamH", ctypes.c_uint16)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):                  # 40 bytes on 64-bit Windows, 28 on 32-bit: the union must hold MOUSEINPUT
    _fields_ = [("type", ctypes.c_uint32), ("u", _INPUTUNION)]


class KeySender:
    """Native keyboard injection with SendInput. A combination goes out as ONE SendInput call (all key-downs, then
    all key-ups in reverse), so the user's real typing can never interleave with it and a modifier cannot get
    stuck. If Windows accepts only part of it, every key of the combination is released again."""

    def __init__(self):
        self.u = None
        if os.name == "nt":
            try:
                u = ctypes.WinDLL("user32", use_last_error=True)
                u.SendInput.argtypes = [ctypes.c_uint, ctypes.POINTER(_INPUT), ctypes.c_int]
                u.SendInput.restype = ctypes.c_uint
                u.MapVirtualKeyW.argtypes = [ctypes.c_uint, ctypes.c_uint]
                u.MapVirtualKeyW.restype = ctypes.c_uint
                self.u = u
            except Exception:
                self.u = None

    @property
    def available(self):
        return self.u is not None

    @staticmethod
    def build_events(vks, repeat=1):
        """[(vk, is_key_up)] for `repeat` presses of the combination."""
        ev = []
        for _ in range(max(1, int(repeat))):
            ev += [(vk, False) for vk in vks]
            ev += [(vk, True) for vk in reversed(vks)]
        return ev

    def send(self, combo, repeat=1):
        """Press a combination ('win+tab' or a list of virtual-key codes). Returns (ok, message)."""
        try:
            vks = parse_combo(combo) if isinstance(combo, str) else [int(v) for v in combo]
        except (ValueError, TypeError) as e:
            return False, str(e)
        return self._inject(self.build_events(vks, repeat), vks)

    def _inject(self, events, vks):
        if self.u is None:
            return False, "native key injection is not available on this system"
        try:
            arr = (_INPUT * len(events))()
            for i, (vk, up) in enumerate(events):
                arr[i].type = 1                                     # INPUT_KEYBOARD
                ki = arr[i].u.ki
                ki.wVk = vk
                ki.wScan = self.u.MapVirtualKeyW(vk, 0) & 0xFF
                ki.dwFlags = (2 if up else 0) | (1 if vk in _EXTENDED_VK else 0)
            n = self.u.SendInput(len(events), arr, ctypes.sizeof(_INPUT))
            if n == len(events):
                return True, ""
            err = _last_error()
            self._release(vks)
            return False, "SendInput sent %d of %d events (error %d; a protected window can block input)" % (n, len(events), err)
        except Exception as e:
            return False, "key injection failed: %s" % e

    def _release(self, vks):
        try:
            arr = (_INPUT * len(vks))()
            for i, vk in enumerate(vks):
                arr[i].type = 1
                arr[i].u.ki.wVk = vk
                arr[i].u.ki.dwFlags = 2 | (1 if vk in _EXTENDED_VK else 0)
            self.u.SendInput(len(vks), arr, ctypes.sizeof(_INPUT))
        except Exception:
            pass


SHELL_CLASSES = frozenset(["Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
                           "TopLevelWindowForOverflowXamlIsland", "Windows.UI.Core.CoreWindow",
                           "XamlExplorerHostIslandWindow", "MultitaskingViewFrame", "ForegroundStaging"])
EXPLORER_CLASSES = frozenset(["CabinetWClass", "ExploreWClass"])
# One-shot, hidden PowerShell: reads the panel brightness, changes it by DELTA %, prints the new level. If the display has
# no WMI brightness control (most desktop monitors) it fails and JARVIS reports "not supported".
BRIGHTNESS_PS = ("$ErrorActionPreference='Stop';"
                 "$m=Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1;"
                 "if($null -eq $m){throw 'unsupported'};"
                 "$n=[Math]::Max(0,[Math]::Min(100,[int]$m.CurrentBrightness+(%d)));"
                 "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Select-Object -First 1 | "
                 "Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=[uint32]1;Brightness=[byte]$n} | Out-Null;"
                 "Write-Output $n")


class WinSystem:
    """Windows / system actions through native APIs (user32 / kernel32 / advapi32 via ctypes; no extra packages).
    Every method returns (ok, message). Window actions refuse to touch the desktop, the taskbar, the Start menu,
    Task View or JARVIS' own windows."""

    def __init__(self, keys=None, browsers=None):
        self.keys = keys or KeySender()
        self.browsers = frozenset(b.lower() for b in (browsers or BROWSER_EXES))
        self.own_pid = os.getpid()
        self.u = self.k = self.a = self.sh = None
        self._we_admin = None
        self._elev = {}                                          # pid -> (time, elevated)
        self._bright = None                                      # (process, started)
        self.bright_unsupported_until = 0.0
        if os.name == "nt":
            try:
                u = ctypes.WinDLL("user32", use_last_error=True)
                k = ctypes.WinDLL("kernel32", use_last_error=True)
                a = ctypes.WinDLL("advapi32", use_last_error=True)
                H, UI, I = ctypes.c_void_p, ctypes.c_uint, ctypes.c_int
                u.GetForegroundWindow.restype = H
                u.GetClassNameW.argtypes = [H, ctypes.c_wchar_p, I]
                u.GetWindowThreadProcessId.argtypes = [H, ctypes.POINTER(ctypes.c_uint32)]
                u.GetWindowLongW.argtypes = [H, I]
                u.GetWindowLongW.restype = ctypes.c_int32
                u.IsZoomed.argtypes = [H]
                u.IsIconic.argtypes = [H]
                u.ShowWindow.argtypes = [H, I]
                u.PostMessageW.argtypes = [H, UI, ctypes.c_size_t, ctypes.c_ssize_t]
                u.WindowFromPoint.argtypes = [_PT]
                u.WindowFromPoint.restype = H
                k.OpenProcess.argtypes = [ctypes.c_uint32, I, ctypes.c_uint32]
                k.OpenProcess.restype = H
                k.CloseHandle.argtypes = [H]
                k.QueryFullProcessImageNameW.argtypes = [H, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32)]
                a.OpenProcessToken.argtypes = [H, ctypes.c_uint32, ctypes.POINTER(H)]
                a.GetTokenInformation.argtypes = [H, I, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
                self.u, self.k, self.a = u, k, a
            except Exception:
                self.u = self.k = self.a = None

    # ---- thin OS wrappers (the only things a test needs to replace) ----
    def _fg(self):
        return (self.u.GetForegroundWindow() or 0) if self.u else 0

    def _class(self, hwnd):
        if not self.u or not hwnd:
            return ""
        buf = ctypes.create_unicode_buffer(256)
        self.u.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def _pid(self, hwnd):
        if not self.u or not hwnd:
            return 0
        pid = ctypes.c_uint32(0)
        self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value

    def _exe(self, pid):
        """Lower-case file name of the process ('chrome.exe'), '' when it cannot be read (e.g. an elevated process)."""
        if not self.k or not pid:
            return ""
        h = self.k.OpenProcess(0x1000, 0, pid)                   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = ctypes.c_uint32(1024)
            if self.k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                return os.path.basename(buf.value).lower()
            return ""
        finally:
            self.k.CloseHandle(h)

    def _style(self, hwnd):
        return (self.u.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF) if self.u else 0

    def _zoomed(self, hwnd):
        return bool(self.u.IsZoomed(hwnd)) if self.u else False

    def _iconic(self, hwnd):
        return bool(self.u.IsIconic(hwnd)) if self.u else False

    def _show(self, hwnd, cmd):
        if self.u:
            self.u.ShowWindow(hwnd, cmd)

    def _post(self, hwnd, msg, wparam=0, lparam=0):
        if self.u:
            self.u.PostMessageW(hwnd, msg, wparam, lparam)

    def _at(self, x, y):
        return (self.u.WindowFromPoint(_PT(int(x), int(y))) or 0) if self.u else 0

    def _is_elevated(self, pid):
        """True / False, or None when unknown. Needs only PROCESS_QUERY_LIMITED_INFORMATION."""
        if not (self.k and self.a and pid):
            return None
        h = self.k.OpenProcess(0x1000, 0, pid)
        if not h:
            return None                                          # cannot even query it: very likely higher privilege
        tok = ctypes.c_void_p()
        try:
            if not self.a.OpenProcessToken(h, 0x0008, ctypes.byref(tok)):        # TOKEN_QUERY
                return None
            val, ret = ctypes.c_uint32(0), ctypes.c_uint32(0)
            ok = self.a.GetTokenInformation(tok, 20, ctypes.byref(val), 4, ctypes.byref(ret))   # TokenElevation
            self.k.CloseHandle(tok)
            return bool(val.value) if ok else None
        finally:
            self.k.CloseHandle(h)

    def _spawn(self, args):
        return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                close_fds=True, creationflags=0x08000000)        # CREATE_NO_WINDOW

    # ---- what is in front ----
    def context(self):
        """dict(hwnd, cls, exe, pid, kind). kind: none | own | shell | browser | explorer | other."""
        try:
            hwnd = self._fg()
            if not hwnd:
                return {"hwnd": 0, "cls": "", "exe": "", "pid": 0, "kind": "none"}
            cls, pid = self._class(hwnd), self._pid(hwnd)
            exe = self._exe(pid) if pid else ""
            if pid == self.own_pid:
                kind = "own"
            elif cls in SHELL_CLASSES:
                kind = "shell"
            elif exe in self.browsers:
                kind = "browser"
            elif exe == "explorer.exe" and cls in EXPLORER_CLASSES:
                kind = "explorer"
            else:
                kind = "other"
            return {"hwnd": hwnd, "cls": cls, "exe": exe, "pid": pid, "kind": kind}
        except Exception:
            return {"hwnd": 0, "cls": "", "exe": "", "pid": 0, "kind": "none"}

    def class_at(self, x, y):
        """Window class under a point (virtual-desktop pixels), '' if unknown. One WindowFromPoint + GetClassName."""
        try:
            return self._class(self._at(x, y))
        except Exception:
            return ""

    def elevated_at(self, x, y):
        """True when the window under the point belongs to an ELEVATED process and JARVIS is not: Windows then blocks
        touch and mouse injection into it (UIPI). False when fine, None when unknown. Cached per process for 10 s."""
        try:
            if self._we_admin is None:
                self._we_admin = bool(ctypes.windll.shell32.IsUserAnAdmin()) if os.name == "nt" else False
            if self._we_admin:
                return False
            hwnd = self._at(x, y)
            pid = self._pid(hwnd) if hwnd else 0
            if not pid or pid == self.own_pid:
                return False if pid else None
            now = time.time()
            hit = self._elev.get(pid)
            if hit and now - hit[0] < 10.0:
                return hit[1]
            res = self._is_elevated(pid)
            self._elev[pid] = (now, res)
            if len(self._elev) > 64:
                self._elev.clear()
            return res
        except Exception:
            return None

    # ---- window management ----
    def _target(self):
        ctx = self.context()
        if ctx["kind"] in ("none", "shell", "own"):
            return None, "no application window in focus"
        return ctx["hwnd"], ""

    def window_minimize(self):
        hwnd, why = self._target()
        if not hwnd:
            return False, why
        if not self._style(hwnd) & 0x20000:                       # WS_MINIMIZEBOX
            return False, "this window cannot be minimised"
        self._show(hwnd, 6)                                       # SW_MINIMIZE
        return True, "Window minimised"

    def window_maximize(self):
        hwnd, why = self._target()
        if not hwnd:
            return False, why
        if self._zoomed(hwnd):
            return True, "Window already maximised"
        if not self._style(hwnd) & 0x10000:                       # WS_MAXIMIZEBOX
            return False, "this window cannot be maximised"
        self._show(hwnd, 3)                                       # SW_MAXIMIZE
        return True, "Window maximised"

    def window_restore(self):
        hwnd, why = self._target()
        if not hwnd:
            return False, why
        if not (self._zoomed(hwnd) or self._iconic(hwnd)):
            return True, "Window already normal size"
        self._show(hwnd, 9)                                       # SW_RESTORE
        return True, "Window restored"

    def window_toggle_max(self):
        hwnd, why = self._target()
        if not hwnd:
            return False, why
        return self.window_restore() if self._zoomed(hwnd) else self.window_maximize()

    def window_close(self):
        """Politely asks the focused window to close (WM_CLOSE: the app can still ask 'save changes?')."""
        hwnd, why = self._target()
        if not hwnd:
            return False, why
        self._post(hwnd, 0x0010)                                  # WM_CLOSE
        return True, "Closing window"

    # ---- brightness (non-blocking: one hidden PowerShell at a time, polled by poll()) ----
    def brightness_step(self, delta):
        now = time.time()
        if now < self.bright_unsupported_until:
            return False, "Brightness control is not supported on this display"
        if self._bright is not None:
            return False, "Brightness change still in progress"
        try:
            proc = self._spawn(["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                                "-Command", BRIGHTNESS_PS % int(delta)])
        except Exception as e:
            self.bright_unsupported_until = now + 120.0
            return False, "Could not start PowerShell for brightness: %s" % e
        self._bright = (proc, now)
        return True, "Brightness %+d%%..." % int(delta)

    def poll(self):
        """Finish background work. Returns [(kind, message)]; called once per main-loop iteration (a cheap poll())."""
        if self._bright is None:
            return []
        proc, t0 = self._bright
        try:
            rc = proc.poll()
        except Exception:
            rc = -1
        if rc is None:
            if time.time() - t0 <= BRIGHTNESS_TIMEOUT:
                return []
            try:
                proc.kill()
            except Exception:
                pass
            rc = -1
        self._bright = None
        out = ""
        try:
            if proc.stdout is not None:
                out = proc.stdout.read().decode("ascii", "ignore").strip()
                proc.stdout.close()
        except Exception:
            pass
        if rc == 0 and out.isdigit():
            return [("ok", "Brightness %s%%" % out)]
        self.bright_unsupported_until = time.time() + 120.0
        return [("error", "Brightness control is not supported on this display")]


DEFAULT_APPS = {                                # launcher allow-list: id -> command, URL / URI, or a list of fallbacks
    "explorer": "explorer.exe", "browser": "https://www.google.com", "terminal": ["wt.exe", "cmd.exe"],
    "notepad": "notepad.exe", "calculator": "calc.exe", "settings": "ms-settings:", "snip": "ms-screenclip:"}


class AppLauncher:
    """Application actions. Only ids from the allow-list (DEFAULT_APPS + "apps" in jarvis_gestures.json) can be
    started, so a voice / AI request can never run an arbitrary command. Uses ShellExecute (os.startfile):
    no shell, no waiting, no extra process handles."""

    def __init__(self, apps=None):
        self.apps = {}
        for k, v in (DEFAULT_APPS if apps is None else apps).items():
            if isinstance(k, str) and k and ((isinstance(v, str) and v) or
                                             (isinstance(v, (list, tuple)) and v and all(isinstance(t, str) and t for t in v))):
                self.apps[k] = v

    def _start(self, target):
        os.startfile(target)

    def launch(self, app_id):
        spec = self.apps.get(app_id)
        if spec is None:
            return False, "unknown app %r" % (app_id,)
        why = ""
        for target in ([spec] if isinstance(spec, str) else list(spec)):
            try:
                self._start(target)
                return True, "Opening " + app_id
            except Exception as e:
                why = str(e)
        return False, "could not start %s: %s" % (app_id, why)


# ====================== Stage 3: bindings, profiles and the Action Manager ======================
DEFAULT_PROFILE_BINDINGS = {
    "default": {
        "three.left": "desktop.left", "three.right": "desktop.right", "three.up": "taskview",
        "three.down": "window.switch", "three.hold": "screenshot",
        "horns.left": "window.snap_left", "horns.right": "window.snap_right", "horns.up": "window.maximize_toggle",
        "horns.down": "window.minimize", "horns.hold": "window.close",
        "ily.up": "brightness.up", "ily.down": "brightness.down", "ily.left": "volume.mute",
        "ily.right": "media.playpause", "ily.hold": "profile.next",
        "thumbup.hold": "volume.up", "thumbdown.hold": "volume.down",
        "shaka.hold": "keyboard.toggle"},
    "edit": {                                    # clipboard + editing
        "three.left": "clipboard.copy", "three.right": "clipboard.paste", "three.up": "clipboard.cut",
        "three.down": "clipboard.history", "three.hold": "clipboard.select_all",
        "horns.left": "edit.undo", "horns.right": "edit.redo"},
    "launcher": {                                # gesture-based application launcher (apps come from the allow-list)
        "three.left": "app:explorer", "three.right": "app:browser", "three.up": "app:terminal",
        "three.down": "app:notepad", "horns.left": "app:calculator", "horns.right": "app:settings",
        "horns.up": "app:snip"},
    "media": {
        "three.left": "media.prev", "three.right": "media.next", "three.up": "volume.up", "three.down": "volume.down",
        "three.hold": "media.playpause"},
}
DEFAULT_CONTEXT_BINDINGS = {                     # only used by the "default" profile when AUTO_CONTEXT is on
    "browser": {"three.left": "browser.tab_prev", "three.right": "browser.tab_next", "three.up": "browser.tab_new",
                "horns.left": "browser.back", "horns.right": "browser.forward", "horns.hold": "browser.tab_close"},
    "explorer": {"horns.left": "explorer.back", "horns.right": "explorer.forward", "horns.up": "explorer.up"},
}
PROFILE_ORDER = ("default", "edit", "launcher", "media")
DEFAULT_SENSITIVITY = {"swipe_distance": 1.0, "swipe_speed": 1.0, "hold_time": 1.0, "cooldown": 1.0}


def parse_binding(text):
    """'volume.up' -> ('volume.up', {}); 'app:notepad' -> ('app.launch', {'app': 'notepad'});
    'profile:edit' -> ('profile.set', {'name': 'edit'}); None / '' / 'none' -> None (slot disabled)."""
    if text is None:
        return None
    t = str(text).strip()
    if not t or t.lower() == "none":
        return None
    if t.startswith("app:") and len(t) > 4:
        return "app.launch", {"app": t[4:]}
    if t.startswith("profile:") and len(t) > 8:
        return "profile.set", {"name": t[8:]}
    return t, {}


class Bindings:
    """gesture slot ("three.left") -> action, per profile, plus context overlays. Loaded from jarvis_gestures.json
    (your entries are merged OVER the built-ins; set a slot to null to disable it). Nothing here runs per frame."""

    def __init__(self):
        self.profiles = {n: dict(b) for n, b in DEFAULT_PROFILE_BINDINGS.items()}
        self.context = {k: dict(v) for k, v in DEFAULT_CONTEXT_BINDINGS.items()}
        self.inherit = {n: n != "default" for n in self.profiles}
        self.order = list(PROFILE_ORDER)
        self.start_profile = "default"
        self.auto_context = AUTO_CONTEXT
        self.timeout = PROFILE_TIMEOUT
        self.sensitivity = dict(DEFAULT_SENSITIVITY)
        self.apps = dict(DEFAULT_APPS)
        self.browsers = list(BROWSER_EXES)
        self.source = "built-in defaults"

    def to_dict(self):
        return {"version": 1,
                "_help": ("Edit and save, then press Ctrl+Alt+R (or restart). Slots are <pose>.<left|right|up|down|hold>; "
                          "poses: three, horns, ily, thumbup, thumbdown, shaka (hold only). Values are action ids "
                          "(see ActionManager.describe_actions), 'app:<id>' or 'profile:<name>'; null disables a slot. "
                          "Your entries override the built-ins; non-default profiles inherit 'default' unless inherit=false."),
                "start_profile": self.start_profile, "auto_context": self.auto_context, "profile_timeout": self.timeout,
                "sensitivity": self.sensitivity, "apps": self.apps, "browser_exes": self.browsers,
                "profile_order": self.order,
                "profiles": {n: {"inherit": self.inherit.get(n, True), "bindings": b} for n, b in self.profiles.items()},
                "context": self.context}

    def load(self, path, valid_action, valid_app=None):
        """Merge a JSON file over the defaults. valid_action(id) -> bool. Returns a list of warnings; a missing file is
        not an error, an unreadable one leaves the defaults untouched."""
        warns = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            return warns
        except Exception as e:
            return ["could not read %s (%s): using built-in gestures" % (os.path.basename(path), e)]
        if not isinstance(d, dict):
            return ["%s: top level must be an object: using built-in gestures" % os.path.basename(path)]

        def clean(slots, where):
            out = {}
            if not isinstance(slots, dict):
                warns.append("%s: expected an object" % where)
                return out
            for g, v in slots.items():
                if g not in VALID_GESTURES:
                    warns.append("%s: unknown gesture %r ignored" % (where, g))
                    continue
                b = parse_binding(v)
                if b is not None and not valid_action(b[0]):
                    warns.append("%s: unknown action %r for %s ignored" % (where, b[0], g))
                    continue
                out[g] = v
            return out

        try:
            if isinstance(d.get("sensitivity"), dict):
                for k in DEFAULT_SENSITIVITY:
                    if k in d["sensitivity"]:
                        self.sensitivity[k] = _mult(d["sensitivity"][k])
            if isinstance(d.get("auto_context"), bool):
                self.auto_context = d["auto_context"]
            if isinstance(d.get("profile_timeout"), (int, float)) and not isinstance(d["profile_timeout"], bool):
                self.timeout = max(0.0, float(d["profile_timeout"]))
            if isinstance(d.get("apps"), dict):
                self.apps = dict(d["apps"])
            if isinstance(d.get("browser_exes"), list):
                self.browsers = [str(b).lower() for b in d["browser_exes"] if isinstance(b, str)]
            for name, body in (d.get("profiles") or {}).items():
                if not isinstance(body, dict):
                    warns.append("profile %r: expected an object" % name)
                    continue
                cur = self.profiles.setdefault(name, {})
                cur.update(clean(body.get("bindings", {}), "profile " + name))
                self.inherit[name] = bool(body.get("inherit", self.inherit.get(name, name != "default")))
            for kind, slots in (d.get("context") or {}).items():
                self.context.setdefault(kind, {}).update(clean(slots, "context " + kind))
            order = d.get("profile_order")
            if isinstance(order, list) and all(isinstance(n, str) for n in order):
                self.order = [n for n in order if n in self.profiles] or list(PROFILE_ORDER)
            else:
                self.order = [n for n in self.order if n in self.profiles] + [n for n in self.profiles if n not in self.order]
            sp = d.get("start_profile")
            if isinstance(sp, str) and sp in self.profiles:
                self.start_profile = sp
            self.source = os.path.basename(path)
        except Exception as e:
            warns.append("%s: %s" % (os.path.basename(path), e))
        return warns

    def has_context(self, gesture):
        return self.auto_context and any(gesture in c and c[gesture] for c in self.context.values())

    def resolve(self, gesture, profile, kind=None):
        """-> (action_id, params) or None. Context overlay (default profile only) > profile > inherited default."""
        if profile == "default" and self.auto_context and kind in self.context:
            v = self.context[kind].get(gesture)
            if v:
                return parse_binding(v)
        prof = self.profiles.get(profile, {})
        if gesture in prof:
            return parse_binding(prof[gesture])
        if profile != "default" and self.inherit.get(profile, True):
            return parse_binding(self.profiles["default"].get(gesture))
        return None

    def next_profile(self, current):
        o = self.order or ["default"]
        return o[(o.index(current) + 1) % len(o)] if current in o else o[0]


class ActionResult:
    """status: ok | started | pending (needs confirmation) | cooldown | rejected | blocked | failed"""
    __slots__ = ("status", "message", "action")

    def __init__(self, status, message, action=""):
        self.status, self.message, self.action = status, message, action

    @property
    def ok(self):
        return self.status in ("ok", "started")

    def to_dict(self):
        return {"status": self.status, "ok": self.ok, "message": self.message, "action": self.action}

    def __repr__(self):
        return "ActionResult(%s, %r, %r)" % (self.status, self.message, self.action)


class ActionSpec:
    __slots__ = ("id", "category", "desc", "fn", "risk", "cooldown", "repeatable", "needs", "params", "urgent")

    def __init__(self, id, category, desc, fn, risk="safe", cooldown=0.6, repeatable=False, needs=None, params=None, urgent=False):
        self.id, self.category, self.desc, self.fn = id, category, desc, fn
        self.risk, self.cooldown, self.repeatable, self.needs, self.params = risk, cooldown, repeatable, needs, params or {}
        self.urgent = urgent                       # safety actions: no cooldown, no global gap, no window check, no confirmation


# (id, category, description, key combination, needs, risk, cooldown)   needs: None | window | browser | explorer
KEY_ACTIONS = (
    ("desktop.left", "desktop", "previous virtual desktop", "win+ctrl+left", None, "safe", 0.8),
    ("desktop.right", "desktop", "next virtual desktop", "win+ctrl+right", None, "safe", 0.8),
    ("desktop.new", "desktop", "new virtual desktop", "win+ctrl+d", None, "safe", 1.5),
    ("desktop.close", "desktop", "close this virtual desktop", "win+ctrl+f4", None, "confirm", 1.5),
    ("taskview", "desktop", "Task View", "win+tab", None, "safe", 0.8),
    ("window.switch", "window", "switch to the previous window", "alt+tab", None, "safe", 0.8),
    ("window.snap_left", "window", "snap window to the left", "win+left", "window", "safe", 0.6),
    ("window.snap_right", "window", "snap window to the right", "win+right", "window", "safe", 0.6),
    ("window.show_desktop", "window", "show / hide the desktop", "win+d", None, "safe", 1.0),
    ("screenshot", "capture", "screenshot (saved in Pictures\\Screenshots)", "win+prtsc", None, "safe", 2.0),
    ("screenshot.snip", "capture", "snipping tool (select an area)", "win+shift+s", None, "safe", 2.0),
    ("clipboard.copy", "clipboard", "copy", "ctrl+c", "window", "safe", 0.6),
    ("clipboard.cut", "clipboard", "cut", "ctrl+x", "window", "safe", 0.6),
    ("clipboard.paste", "clipboard", "paste", "ctrl+v", "window", "safe", 0.6),
    ("clipboard.select_all", "clipboard", "select all", "ctrl+a", "window", "safe", 0.6),
    ("clipboard.history", "clipboard", "clipboard history", "win+v", None, "safe", 0.8),
    ("edit.undo", "clipboard", "undo", "ctrl+z", "window", "safe", 0.5),
    ("edit.redo", "clipboard", "redo", "ctrl+y", "window", "safe", 0.5),
    ("explorer.open", "explorer", "open File Explorer", "win+e", None, "safe", 1.0),
    ("explorer.back", "explorer", "Explorer: back", "alt+left", "explorer", "safe", 0.5),
    ("explorer.forward", "explorer", "Explorer: forward", "alt+right", "explorer", "safe", 0.5),
    ("explorer.up", "explorer", "Explorer: up one folder", "alt+up", "explorer", "safe", 0.5),
    ("explorer.refresh", "explorer", "Explorer: refresh", "f5", "explorer", "safe", 0.8),
    ("explorer.address", "explorer", "Explorer: address bar", "ctrl+l", "explorer", "safe", 0.8),
    ("browser.back", "browser", "browser back", "alt+left", "browser", "safe", 0.5),
    ("browser.forward", "browser", "browser forward", "alt+right", "browser", "safe", 0.5),
    ("browser.refresh", "browser", "reload page", "f5", "browser", "safe", 0.8),
    ("browser.tab_next", "browser", "next tab", "ctrl+tab", "browser", "safe", 0.4),
    ("browser.tab_prev", "browser", "previous tab", "ctrl+shift+tab", "browser", "safe", 0.4),
    ("browser.tab_new", "browser", "new tab", "ctrl+t", "browser", "safe", 0.8),
    ("browser.tab_reopen", "browser", "reopen closed tab", "ctrl+shift+t", "browser", "safe", 0.8),
    ("browser.tab_close", "browser", "close tab", "ctrl+w", "browser", "confirm", 1.0),
    ("browser.address", "browser", "browser address bar", "ctrl+l", "browser", "safe", 0.8),
    ("media.playpause", "media", "play / pause", "play", None, "safe", 0.6),
    ("media.next", "media", "next track", "next", None, "safe", 0.6),
    ("media.prev", "media", "previous track", "prev", None, "safe", 0.6),
    ("volume.mute", "volume", "mute / unmute", "mute", None, "safe", 0.6),
)


class ActionManager:
    """The one place where things get DONE. Gestures, hotkeys and (later) voice / AI modules all call it the same way:

        manager.execute("volume.up", source="voice")            -> ActionResult
        manager.execute("app.launch", {"app": "notepad"})       -> ActionResult
        manager.handle_request({"action": "window.close"})      -> dict   (JSON-friendly wrapper for voice / AI code)
        manager.confirm() / manager.cancel()                    -> answer a pending confirmation
        manager.describe_actions()                              -> the catalogue (id, category, description, risk, params)

    It validates the action id and its parameters, whether the right kind of window is in front (browser / Explorer /
    any app window), enforces a per-action cooldown plus a global gap between gesture actions, ignores gesture
    auto-repeat for anything not marked repeatable, asks for confirmation for risky actions (they run only on
    confirm() within CONFIRM_TIMEOUT, in the same window), and refuses everything while the emergency stop is
    latched. It starts no threads and does no polling of its own; tick() is called from the main loop and is cheap.
    Public methods are guarded by a lock, so a future voice thread may call them."""

    def __init__(self, win=None, apps=None, keyboard=None, bindings=None, clock=None):
        clock = clock or (lambda: time.time())
        self.bindings = bindings or Bindings()
        self.win = win or WinSystem(browsers=self.bindings.browsers)
        self.apps = apps or AppLauncher(self.bindings.apps)
        self.kbd = keyboard or KeyboardLauncher()
        self.clock = clock
        self.lock = threading.RLock()
        self.reg = {}
        self.last_run = {}
        self.last_any = -1e9
        self.pending = None
        self.estopped = False
        self.estop_at = -1e9
        self.estop_clear_since = None
        self.profile = self.bindings.start_profile
        self.profile_last = clock()
        self.messages = collections.deque(maxlen=24)
        self.on_estop = None                                   # callback: the main loop lifts touches and sleeps
        self._register()

    # ---------- registry ----------
    def _add(self, id, category, desc, fn, **kw):
        self.reg[id] = ActionSpec(id, category, desc, fn, **kw)

    def _key_fn(self, combo, msg, repeat=1):
        def fn(_p):
            ok, why = self.win.keys.send(combo, repeat)
            return ok, (msg if ok else why)
        return fn

    def _register(self):
        for id_, cat, desc, combo, needs, risk, cd in KEY_ACTIONS:
            parse_combo(combo)                                 # a typo in the table fails at start-up, not at gesture time
            self._add(id_, cat, desc, self._key_fn(combo, desc[0].upper() + desc[1:]), risk=risk, cooldown=cd, needs=needs)
        w = self.win
        self._add("volume.up", "volume", "volume up", self._key_fn("volup", "Volume up", VOLUME_PRESSES),
                  cooldown=0.25, repeatable=True)
        self._add("volume.down", "volume", "volume down", self._key_fn("voldown", "Volume down", VOLUME_PRESSES),
                  cooldown=0.25, repeatable=True)
        self._add("brightness.up", "system", "brightness up", lambda p: self._bright(+BRIGHTNESS_STEP), cooldown=0.6)
        self._add("brightness.down", "system", "brightness down", lambda p: self._bright(-BRIGHTNESS_STEP), cooldown=0.6)
        self._add("window.minimize", "window", "minimise window", lambda p: w.window_minimize(), needs="window")
        self._add("window.maximize", "window", "maximise window", lambda p: w.window_maximize(), needs="window")
        self._add("window.restore", "window", "restore window", lambda p: w.window_restore(), needs="window")
        self._add("window.maximize_toggle", "window", "maximise / restore window", lambda p: w.window_toggle_max(), needs="window")
        self._add("window.close", "window", "CLOSE the window", lambda p: w.window_close(), risk="confirm", cooldown=1.5,
              needs="window")
        self._add("keyboard.open", "app", "open the on-screen keyboard", lambda p: self._kbd(self.kbd.open()), cooldown=1.0)
        self._add("keyboard.close", "app", "close the on-screen keyboard", lambda p: self._kbd(self.kbd.close()), cooldown=1.0)
        self._add("keyboard.toggle", "app", "on-screen keyboard open / close", self._kbd_toggle, cooldown=1.0)
        self._add("app.launch", "app", "launch an application from the allow-list", lambda p: self.apps.launch(p["app"]),
                  cooldown=1.5, params={"app": lambda v: isinstance(v, str) and v in self.apps.apps})
        self._add("profile.next", "profile", "next gesture profile", lambda p: self._set_profile(self.bindings.next_profile(self.profile)),
                  cooldown=0.8)
        self._add("profile.set", "profile", "choose a gesture profile", lambda p: self._set_profile(p["name"]), cooldown=0.5,
                  params={"name": lambda v: isinstance(v, str) and v in self.bindings.profiles})
        self._add("profile.reset", "profile", "back to the default profile", lambda p: self._set_profile("default"), cooldown=0.0)
        self._add("system.estop", "system", "EMERGENCY STOP", lambda p: self._estop_fn(), cooldown=0.0, urgent=True)

    def _bright(self, delta):
        ok, msg = self.win.brightness_step(delta)
        return (ok, msg, "started") if ok else (ok, msg)

    @staticmethod
    def _kbd(res):
        state, msg = res
        return state != "failed", ("Keyboard: " + msg) if state != "failed" else "KEYBOARD FAILED - " + msg

    def _kbd_toggle(self, _p):
        return self._kbd(self.kbd.toggle() if KEYBOARD_TOGGLE else self.kbd.open())

    def _set_profile(self, name):
        if name not in self.bindings.profiles:
            return False, "unknown profile %r" % name
        self.profile, self.profile_last = name, self.clock()
        return True, "PROFILE: " + name

    def _estop_fn(self):
        self._do_estop()
        return True, "EMERGENCY STOP"

    # ---------- validation ----------
    def _validate(self, spec, params):
        if not isinstance(params, dict):
            return "parameters must be an object"
        extra = set(params) - set(spec.params)
        if extra:
            return "unexpected parameter %s" % sorted(extra)[0]
        for name, check in spec.params.items():
            if name not in params:
                return "missing parameter %r" % name
            try:
                ok = check(params[name])
            except Exception:
                ok = False
            if not ok:
                return "invalid value for %r" % name
        return ""

    def _precheck(self, spec):
        """Is the right kind of window in front for this action? (one context lookup, only when the action needs one)"""
        if not spec.needs:
            return True, ""
        kind = self.win.context()["kind"]
        if spec.needs == "window":
            return (kind not in ("none", "shell", "own")), "no application window in focus"
        names = {"browser": "no browser in focus", "explorer": "File Explorer is not in focus"}
        return kind == spec.needs, names.get(spec.needs, "wrong window")

    # ---------- execution ----------
    def execute(self, action_id, params=None, source="api", repeat=False):
        with self.lock:
            now = self.clock()
            res = self._execute(action_id, {} if params is None else params, source, repeat, now)
            self._push(res, source)
            return res

    def _execute(self, action_id, params, source, repeat, now):
        spec = self.reg.get(action_id) if isinstance(action_id, str) else None
        if spec is None:
            return ActionResult("rejected", "unknown action %r" % (action_id,), str(action_id))
        if self.estopped and action_id != "system.estop":
            return ActionResult("blocked", "emergency stop is active", action_id)
        err = self._validate(spec, params)
        if err:
            return ActionResult("rejected", err, action_id)
        if self.pending and (self.pending["action"] != action_id or self.pending["params"] != params):
            self.pending = None                                # doing something else cancels a pending confirmation
        if spec.urgent:
            return self._run(spec, params, now)                # the emergency stop is never throttled, validated or delayed
        if repeat and not spec.repeatable:
            return ActionResult("cooldown", "repeat ignored", action_id)
        fast = repeat and spec.repeatable
        if not fast:
            if source == "gesture" and now - self.last_any < ACTION_GLOBAL_GAP:
                return ActionResult("cooldown", "too soon after the previous action", action_id)
            if now - self.last_run.get(action_id, -1e9) < spec.cooldown:
                return ActionResult("cooldown", "%s is cooling down" % action_id, action_id)
        ok, why = self._precheck(spec)
        if not ok:
            return ActionResult("rejected", why, action_id)
        if spec.risk == "confirm":
            self.pending = {"action": action_id, "params": dict(params), "expires": now + CONFIRM_TIMEOUT,
                            "hwnd": self.win.context()["hwnd"]}
            return ActionResult("pending", "Repeat the gesture to confirm: %s (%.0f s)" % (spec.desc, CONFIRM_TIMEOUT), action_id)
        return self._run(spec, params, now)

    def _run(self, spec, params, now):
        self.last_run[spec.id] = now
        self.last_any = now
        try:
            out = spec.fn(params)
        except Exception as e:
            return ActionResult("failed", "%s failed: %s" % (spec.id, e), spec.id)
        ok, msg = out[0], out[1]
        if not ok:
            return ActionResult("failed", msg, spec.id)
        return ActionResult(out[2] if len(out) > 2 else "ok", msg, spec.id)

    def confirm(self):
        """Run the pending risky action (if it is still fresh, and the same window is still in front)."""
        with self.lock:
            now = self.clock()
            p, self.pending = self.pending, None
            if not p:
                res = ActionResult("rejected", "nothing to confirm")
            elif self.estopped:
                res = ActionResult("blocked", "emergency stop is active", p["action"])
            elif now > p["expires"]:
                res = ActionResult("rejected", "confirmation expired", p["action"])
            elif p["hwnd"] and self.win.context()["hwnd"] != p["hwnd"]:
                res = ActionResult("rejected", "the window changed: cancelled", p["action"])
            else:
                spec = self.reg[p["action"]]
                ok, why = self._precheck(spec)
                res = self._run(spec, p["params"], now) if ok else ActionResult("rejected", why, spec.id)
            self._push(res, "user")
            return res

    def cancel(self):
        with self.lock:
            had, self.pending = self.pending is not None, None
            return ActionResult("ok" if had else "rejected", "cancelled" if had else "nothing to cancel")

    # ---------- gestures ----------
    def on_gesture(self, gesture, repeat=False):
        """A gesture event from the recogniser (e.g. 'three.left'). Looks up the binding for the current profile / window
        and executes it. The same risky gesture repeated within CONFIRM_TIMEOUT confirms it."""
        with self.lock:
            now = self.clock()
            self.expire(now)
            kind = self.win.context()["kind"] if self.bindings.has_context(gesture) and self.profile == "default" else None
            b = self.bindings.resolve(gesture, self.profile, kind)
            if b is None:
                res = ActionResult("rejected", "%s: no action bound" % gesture)
                self.messages.append(("info", res.message))
                return res
            self.profile_last = now
            action_id, params = b
            if self.pending and self.pending["action"] == action_id and self.pending["params"] == params and not repeat:
                return self.confirm()
            res = self._execute(action_id, params, "gesture", repeat, now)
            self._push(res, "gesture")
            return res

    def describe_gesture(self, gesture):
        """Short text for the status line: what would this gesture do now? (no window lookup: context is ignored)"""
        b = self.bindings.resolve(gesture, self.profile, None)
        spec = self.reg.get(b[0]) if b else None
        return spec.desc if spec else "nothing"

    # ---------- emergency stop ----------
    def emergency_stop(self, source="gesture"):
        return self.execute("system.estop", source=source)

    def _do_estop(self):
        self.estopped, self.estop_at, self.estop_clear_since = True, self.clock(), None
        self.pending = None
        self.profile, self.profile_last = "default", self.clock()
        if self.on_estop:
            try:
                self.on_estop()
            except Exception:
                pass

    def resume(self):
        """Lift the emergency-stop latch (Ctrl+Alt+J / voice 'resume')."""
        with self.lock:
            was, self.estopped, self.estop_clear_since = self.estopped, False, None
            return ActionResult("ok" if was else "rejected", "resumed" if was else "not stopped")

    # ---------- housekeeping (called once per main-loop iteration; cheap) ----------
    def expire(self, now):
        if self.pending and now > self.pending["expires"]:
            self.pending = None
            self.messages.append(("info", "Confirmation timed out"))

    def tick(self, now, hands_visible=True):
        with self.lock:
            self.expire(now)
            for kind, msg in self.win.poll():
                self.messages.append((kind, msg))
            b = self.bindings
            if (self.profile != "default" and b.timeout and now - self.profile_last > b.timeout):
                self.profile = "default"
                self.messages.append(("info", "PROFILE: default (timeout)"))
            if self.estopped:
                if hands_visible:
                    self.estop_clear_since = None
                elif self.estop_clear_since is None:
                    self.estop_clear_since = now
                elif now - self.estop_clear_since >= ESTOP_CLEAR_AFTER and now - self.estop_at >= ESTOP_COOLDOWN:
                    self.estopped, self.estop_clear_since = False, None
                    self.messages.append(("info", "Emergency stop released - hold an open palm to wake"))

    def reload(self, path):
        """Re-read jarvis_gestures.json from scratch. Returns a list of warnings (empty = fine)."""
        with self.lock:
            nb = Bindings()
            warns = nb.load(path, lambda a: a in self.reg)
            self.bindings = nb
            self.win.browsers = frozenset(b.lower() for b in nb.browsers)
            self.apps = AppLauncher(nb.apps)
            self.profile, self.profile_last, self.pending = nb.start_profile, self.clock(), None
            return warns

    def reset_profile(self):
        with self.lock:
            self.profile, self.profile_last, self.pending = "default", self.clock(), None

    def drain(self):
        with self.lock:
            out = list(self.messages)
            self.messages.clear()
            return out

    def _push(self, res, source):
        if res.status in ("ok", "started"):
            self.messages.append(("ok", res.message))
        elif res.status == "pending":
            self.messages.append(("confirm", res.message))
        elif res.status in ("failed", "blocked"):
            self.messages.append(("error", res.message))
        elif res.status == "rejected" and source != "gesture":
            self.messages.append(("info", res.message))
        elif res.status == "rejected":
            self.messages.append(("error", res.message))
        # "cooldown" is silent: it only means the gesture was a repeat

    # ---------- for future voice / AI modules ----------
    def describe_actions(self):
        return [{"id": s.id, "category": s.category, "description": s.desc, "risk": s.risk, "repeatable": s.repeatable,
                 "needs": s.needs, "params": sorted(s.params)} for s in self.reg.values()]

    def handle_request(self, req):
        """JSON-friendly entry point. {"action": "volume.up", "params": {}, "source": "voice"}  or
        {"op": "confirm" | "cancel" | "list" | "status" | "stop" | "resume"}. Always returns a dict, never raises."""
        try:
            if not isinstance(req, dict):
                return ActionResult("rejected", "request must be an object").to_dict()
            op = req.get("op", "execute")
            if op == "list":
                return {"status": "ok", "ok": True, "actions": self.describe_actions()}
            if op == "status":
                return {"status": "ok", "ok": True, "profile": self.profile, "estopped": self.estopped,
                        "pending": self.pending["action"] if self.pending else None}
            if op == "confirm":
                return self.confirm().to_dict()
            if op == "cancel":
                return self.cancel().to_dict()
            if op == "stop":
                return self.emergency_stop(str(req.get("source", "api"))).to_dict()
            if op == "resume":
                return self.resume().to_dict()
            if op == "execute":
                return self.execute(req.get("action"), req.get("params"), str(req.get("source", "api"))).to_dict()
            return ActionResult("rejected", "unknown op %r" % (op,)).to_dict()
        except Exception as e:
            return ActionResult("failed", "request failed: %s" % e).to_dict()


class PressRouter:
    """Hybrid touch / mouse policy for ONE press at a time (so touch and mouse events never double up).
    Touch is the default. A press goes to the real mouse only when injection is currently failing, or the window under
    the finger is of a class that ignores touch (MOUSE_FALLBACK_CLASSES, e.g. the Remote Desktop client).
    elevation_warning() tells you (once per window) when Windows will block input to an administrator window."""

    def __init__(self, win=None, classes=None, enabled=None):
        self.win = win
        self.classes = set(MOUSE_FALLBACK_CLASSES if classes is None else classes)
        self.enabled = MOUSE_FALLBACK if enabled is None else enabled
        self.bad_until = 0.0
        self.warned = {}

    def touch_failed(self, now, seconds=5.0):
        self.bad_until = now + seconds

    def route(self, x, y, now):
        """'touch' or 'mouse' for a press at screen-local (x, y)."""
        if not self.enabled:
            return "touch"
        if now < self.bad_until:
            return "mouse"
        if self.classes and self.win is not None and self.win.class_at(x + SCREEN_X0, y + SCREEN_Y0) in self.classes:
            return "mouse"
        return "touch"

    def elevation_warning(self, x, y, now):
        if self.win is None:
            return None
        if self.win.elevated_at(x + SCREEN_X0, y + SCREEN_Y0):
            key = self.win.class_at(x + SCREEN_X0, y + SCREEN_Y0)
            if now - self.warned.get(key, -1e9) > 30.0:
                self.warned[key] = now
                return "That window runs as administrator: Windows blocks input to it. Start JARVIS as administrator to control it."
        return None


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
def _last_error():
    """GetLastError of the last ctypes call (0 where that does not exist, e.g. when the logic is tested off Windows)."""
    try:
        return ctypes.get_last_error()
    except Exception:
        return 0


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
    touch injection is not available (older Windows, not Windows).

    Stage 3 hardening (the stage 2 behaviour is otherwise unchanged):
      * a plain tap stays down at least TOUCH_MIN_HOLD (taskbar / Start menu drop instantaneous taps)
      * heartbeat(): the main loop calls it every iteration; if a touch is held and the heartbeat stops for
        TOUCH_DEADMAN seconds (program stalled / hung) the touch is lifted by the injector thread itself
      * after repeated failures (desktop switch, UAC, lock screen) injection is re-initialised once every 2 s
      * the Windows error code of a failure is kept in .error_code, and the screen offset of the chosen monitor
        is applied when the coordinates are handed to Windows"""
    F_INRANGE, F_INCONTACT, F_DOWN, F_UPDATE, F_UP = 0x2, 0x4, 0x10000, 0x20000, 0x40000

    def __init__(self):
        self.available = False
        self._tried = False
        self._u = None
        self.error = ""
        self.error_code = 0
        self.fail = 0
        self.reinits = 0
        self.last_reinit = 0.0
        self.deadman_hits = 0
        self.x = self.y = self.tx = self.ty = 0.0
        self.contact = False
        self.release_at = None
        self.deferred = False            # release_at was set by up() (min-hold), not by a long press
        self.long = False                # the held touch is a press-and-hold
        self.down_at = 0.0
        self.beat = time.time()
        self.running = True
        self.lock = threading.RLock()

    def init(self):
        if self._tried:
            return self.available
        self._tried = True
        try:
            u = ctypes.WinDLL("user32", use_last_error=True)
            u.InitializeTouchInjection.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
            u.InitializeTouchInjection.restype = ctypes.c_int
            u.InjectTouchInput.argtypes = [ctypes.c_uint32, ctypes.POINTER(POINTER_TOUCH_INFO)]
            u.InjectTouchInput.restype = ctypes.c_int
            if u.InitializeTouchInjection(1, TOUCH_FEEDBACK):
                self._u = u
                self.available = True
                threading.Thread(target=self._loop, daemon=True).start()
            else:
                self.error_code = _last_error()
                self.error = "InitializeTouchInjection failed (error %d)" % self.error_code
        except Exception as e:
            self.error = str(e)
        return self.available

    def heartbeat(self):
        self.beat = time.time()

    @property
    def busy(self):
        """A real touch is currently held and not just waiting out its minimum hold."""
        return self.contact and not self.deferred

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

    def _clear_contact(self):
        self.contact, self.release_at, self.deferred, self.long = False, None, False, False

    def down(self, x, y):
        """Touch down at (x, y). Returns False if a touch is already held or injection failed
        (in that case NOTHING was sent, so the caller may safely use the mouse fallback instead)."""
        with self.lock:
            if not self.available:
                return False
            if self.contact:
                if not self.deferred:
                    return False
                self._send(self.F_UP)                # the previous tap was only waiting out its minimum hold: finish it
                self._clear_contact()
            self.jump(x, y)
            if not self._send(self.F_DOWN | self.F_INRANGE | self.F_INCONTACT):
                return False
            self.contact, self.release_at, self.deferred, self.long = True, None, False, False
            self.down_at = time.time()
            self.beat = self.down_at
            return True

    def long_press(self, x, y, seconds):
        if self.down(x, y):
            with self.lock:
                self.release_at = time.time() + seconds
                self.long = True
            return True
        return False

    def up(self, force=False):
        """Lift the finger. A plain tap is kept down for TOUCH_MIN_HOLD first (the injector thread lifts it);
        force=True lifts at once (safety paths: sleep, tracking lost, camera lost, quit, emergency stop)."""
        with self.lock:
            if not self.contact:
                return
            if self.long and not force:
                return                                   # a press-and-hold ends by itself; only a safety release cuts it short
            if not force:
                wait = self.down_at + TOUCH_MIN_HOLD - time.time()
                if wait > 0:
                    self.release_at, self.deferred = time.time() + wait, True
                    return
            self._send(self.F_UP)
            self._clear_contact()

    def stop(self):
        self.up(force=True)
        self.running = False

    def _reinit(self):
        """InitializeTouchInjection again (it can be lost after a desktop switch / UAC prompt / lock screen)."""
        self.last_reinit = time.time()
        try:
            if self._u is not None and self._u.InitializeTouchInjection(1, TOUCH_FEEDBACK):
                self.reinits += 1
                self.fail = 0
                self.error = ""
        except Exception as e:
            self.error = str(e)

    def _send(self, flags):
        c = POINTER_TOUCH_INFO()
        pi = c.pointerInfo
        pi.pointerType = 2                       # PT_TOUCH
        pi.pointerId = 0
        pi.pointerFlags = flags
        x, y = int(round(self.x)) + SCREEN_X0, int(round(self.y)) + SCREEN_Y0     # virtual-desktop pixels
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
            try:
                self.error_code = _last_error()
            except Exception:
                pass
            if not self.error:
                self.error = ("InjectTouchInput failed (error %d; a protected / administrator window can block touch)"
                              % self.error_code)
            if self.fail == 3 and time.time() - self.last_reinit > 2.0:
                self._reinit()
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
                wall = time.time()
                if TOUCH_DEADMAN and wall - self.beat > TOUCH_DEADMAN:
                    self._send(self.F_UP)                # the main loop stopped: never leave a touch stuck on the screen
                    self._clear_contact()
                    self.deadman_hits += 1
                elif self.release_at is not None and wall >= self.release_at:
                    self._send(self.F_UP)
                    self._clear_contact()
                elif now - last_send >= 0.012:           # also the keep-alive for a held touch
                    last_send = now
                    self._send(self.F_UPDATE | self.F_INRANGE | self.F_INCONTACT)
                    if self.fail > 20:                   # injection keeps failing: give up this touch
                        self._clear_contact()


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
        if (SLEEP_FIST_HOLD and hand is not None and not any(finger_states(hand["pts"]))
                and thumb_dir(hand["pts"]) is None):      # thumbs up / down (volume) is not a sleeping fist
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
                "error": [(300, 160)], "click": [(1500, 15)],
                "action": [(1300, 22)], "confirm": [(880, 70), (880, 70)]}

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
                                        ("calibrate", HOTKEYS["calibrate"]), ("mode", HOTKEYS["mode"]), ("camera", HOTKEYS["camera"]), ("preview", HOTKEYS["preview"]),
                                        ("profile", HOTKEYS["profile"]), ("STOP", HOTKEYS["stop"]), ("quit", HOTKEYS["quit"])))
    cv2.putText(frame, legend, (w - 1010, h - 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, DIMC, 1, cv2.LINE_AA)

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
    ap.add_argument("--selftest", action="store_true", help="check the motion maths AND the stage 3 action logic without a camera, then exit")
    ap.add_argument("--motion", choices=["relative", "absolute"], help="relaxed trackpad-style (default) or hand-position = screen-position")
    ap.add_argument("--monitor", help="screen to control: primary (default) | all | 1, 2, 3 ... (remembered; Ctrl+Alt+O cycles)")
    ap.add_argument("--gesture-file", help="gesture mapping file (default: jarvis_gestures.json next to this script)")
    ap.add_argument("--init-gestures", action="store_true", help="write a gesture mapping template to edit, then exit")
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

        print("--- keyboard gesture")

        def kbd_hand(kind):
            """Synthetic hand (pixel coordinates, y down): palm about 128 px. Same geometry the classifier sees."""
            P = {0: (640, 560), 5: (600, 430), 9: (640, 420), 13: (680, 430), 17: (715, 445)}
            ext = {"open": [1, 1, 1, 1], "point": [1, 0, 0, 0], "scroll": [1, 1, 0, 0], "fist": [0, 0, 0, 0], "pinch": [0, 1, 1, 1],
                   "shaka": [0, 0, 0, 1], "thumbsup": [0, 0, 0, 0], "ily": [1, 0, 0, 1], "horns": [1, 0, 0, 1],
                   "three": [1, 1, 1, 0]}[kind]
            pts = dict(P)
            for (m, p_, t_), e in zip(((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)), ext):
                mx, my = P[m]
                pts[p_] = (mx, my - 45)
                pts[t_] = (mx, my - 90) if e else (mx + 6, my - 10)
            out_thumb = {2: (580, 515), 3: (540, 490), 4: (500, 465)}          # straight, stretched away from the palm
            tucked = {2: (580, 515), 3: (595, 480), 4: (610, 455)}             # folded against the palm
            pts.update(out_thumb if kind in ("open", "point", "scroll", "shaka", "thumbsup", "ily", "three") else tucked)
            if kind == "pinch":
                pts[4] = (pts[8][0] + 6, pts[8][1] + 6)
            for i in range(21):
                pts.setdefault(i, (pts[0][0] - 40 + i, pts[0][1] - 10))
            return [(pts[i][0], pts[i][1], 0.0) for i in range(21)]

        KS = Settings()
        shaka = kbd_hand("shaka")
        check("the SHAKA pose (thumb + little finger out) is recognised", keyboard_pose(shaka, KS, "shaka"))
        others = ("open", "point", "scroll", "fist", "pinch", "thumbsup", "ily", "horns", "three")
        bad = [k for k in others if keyboard_pose(kbd_hand(k), KS, "shaka")]
        check("no other pose is mistaken for it (open, point, scroll, fist, pinch, thumbs-up, I-love-you, horns, three fingers)", not bad, str(bad))
        others_ily = ("open", "point", "scroll", "fist", "pinch", "thumbsup", "shaka", "horns", "three")
        check("the alternative 'ily' setting accepts thumb + index + little finger and rejects everything else",
              keyboard_pose(kbd_hand("ily"), KS, "ily") and not [k for k in others_ily if keyboard_pose(kbd_hand(k), KS, "ily")])
        expect = {"open": "CURSOR", "point": "CURSOR", "scroll": "SCROLL", "fist": "PAUSED", "pinch": "PINCH", "thumbsup": "PAUSED",
                  "shaka": "CURSOR", "ily": "CURSOR"}
        got = {k: classify(kbd_hand(k), "CURSOR", KS)[0] for k in expect}
        check("existing gestures are classified exactly as before (open, point, scroll, fist, pinch, thumbs-up)", got == expect, str(got))
        trk = Track()
        for _ in range(12):
            trk.update(shaka, KS)
        check("the pose sits in plain CURSOR mode: no click, scroll or pause is triggered by it", trk.mode == "CURSOR" and trk.cand == "CURSOR")

        FPS_K = 30.0

        def run(present_at, seconds, center_at=None, g=None):
            """Feed a KeyboardGesture at 30 fps. present_at(t) -> bool. Returns [(time, event)]."""
            g = g or KeyboardGesture()
            ev = []
            for i in range(int(seconds * FPS_K)):
                t = i / FPS_K
                c = center_at(t) if center_at else (640.0, 420.0)
                e = g.update(100.0 + t, present_at(t), c, 128.0)
                if e:
                    ev.append((t, e))
            return ev

        fires = lambda ev: [t for t, e in ev if e == "fire"]
        ev = run(lambda t: t >= 0.5, 4.0)
        f = fires(ev)
        check("fires after the pose has been held ~0.9 s (not before)", len(f) == 1 and 0.5 + 0.88 <= f[0] <= 0.5 + 1.0, "fired %.2f s after the pose started" % (f[0] - 0.5) if f else "never")
        check("a 0.7 s hold does nothing", not fires(run(lambda t: 0.5 <= t < 1.2, 4.0)))
        check("a 'hold for it' hint appears once, before the trigger", [e for _, e in ev] == ["hint", "fire"])
        check("ONE activation per hold, even if you keep holding for 8 s", len(fires(run(lambda t: t >= 0.3, 8.0))) == 1)
        ev = run(lambda t: (0.3 <= t < 1.6) or t >= 2.4, 8.0)
        f = fires(ev)
        check("release, then hold again: it triggers again", len(f) == 2, str([round(x, 2) for x in f]))
        check("... and the second trigger is at least 2 s after the first (cooldown)", len(f) == 2 and f[1] - f[0] >= 2.0 - 1e-9, "gap %.2f s" % (f[1] - f[0]) if len(f) == 2 else "")
        ev = run(lambda t: (0.3 <= t < 1.5) or (1.9 <= t < 6.0), 7.0)
        f = fires(ev)
        check("a quick release and re-hold still has to wait out the cooldown", len(f) == 2 and 2.0 <= f[1] - f[0] <= 2.15,
              "gap %.2f s" % (f[1] - f[0]) if len(f) == 2 else str(f))
        ev = run(lambda t: t >= 0.3 and not (0.8 <= t < 0.9), 4.0)
        check("a 0.1 s tracker drop-out does not restart the hold", len(fires(ev)) == 1 and fires(ev)[0] <= 0.3 + 1.05)
        ev = run(lambda t: t >= 0.3 and not (0.8 <= t < 1.3), 5.0)
        f = fires(ev)
        check("a 0.5 s drop-out restarts it", len(f) == 1 and f[0] >= 1.3 + 0.88, str(f))
        check("a flickering detection (present every other frame) never triggers", not fires(run(lambda t: int(t * FPS_K) % 2 == 0, 6.0)))
        check("a mostly-present but flickery detection (every 4th frame missing) never triggers", not fires(run(lambda t: int(t * FPS_K) % 4 != 0, 6.0)))
        check("one lost frame in a steady hold is tolerated", len(fires(run(lambda t: t >= 0.3 and int(t * FPS_K) != 20, 4.0))) == 1)
        check("a moving hand (1 palm-width per second) never triggers", not fires(run(lambda t: True, 6.0, center_at=lambda t: (640.0 + 128.0 * t, 420.0))))
        check("a hand held still does", len(fires(run(lambda t: True, 3.0, center_at=lambda t: (640.0 + 2.0 * math.sin(t * 9), 420.0 + 2.0 * math.cos(t * 7))))) == 1)

        print("--- accidental activation (gate)")
        ok_args = dict(active=True, have_hand=True, d_mode="CURSOR", d_cand="CURSOR", mouse_down=False,
                       scroll_touching=False, touch_contact=False, frozen=False, m_cand="NO HAND")
        gate = lambda **kw: keyboard_gate(**dict(ok_args, **kw))
        check("allowed only in plain, settled CURSOR mode", gate())
        blocked = {"asleep / calibrating": dict(active=False), "no hand": dict(have_hand=False), "pinching": dict(d_mode="PINCH"),
                   "pinch forming": dict(d_cand="PINCH"), "scroll": dict(d_mode="SCROLL"), "fist": dict(d_mode="PAUSED"),
                   "right-click pinch": dict(d_mode="RPINCH"), "dragging / touch down": dict(mouse_down=True),
                   "swipe scrolling": dict(scroll_touching=True), "touch contact": dict(touch_contact=True),
                   "second-hand fist (frozen)": dict(frozen=True), "second-hand pinch": dict(m_cand="PINCH")}
        leaks = [k for k, v in blocked.items() if gate(**v)]
        check("blocked during every other gesture / state (%d cases)" % len(blocked), not leaks, str(leaks))
        g = KeyboardGesture()
        evs = []
        for i in range(int(4 * FPS_K)):                                  # shaka for 4 s, but the user is pinching the whole time
            t = i / FPS_K
            evs.append(g.update(100 + t, gate(d_mode="PINCH") and True, (640.0, 420.0), 128.0))
        check("holding the pose while another gesture is active never fires", not any(evs))

        print("--- launching the Windows keyboard (OS calls replaced by fakes)")

        class FakeProc:
            def __init__(self): self.alive = True
            def poll(self): return None if self.alive else 0

        class FakeKbd(KeyboardLauncher):
            def __init__(self, kind="osk", windows=None, files=None, fail=None):
                super().__init__(kind)
                self.u = None
                self.windows, self.files, self.fail = dict(windows or {}), set(files if files is not None else ["osk", "tabtip"]), fail
                self.spawned, self.looked, self.restored = [], 0, 0
                self.iconic = False

            def _window(self, cls):
                self.looked += 1
                return self.windows.get(cls, 0)
            def _visible(self, hwnd): return True
            def _iconic(self, hwnd): return self.iconic
            def _restore(self, hwnd): self.restored += 1
            def _exists(self, path): return ("osk" if "osk" in path.lower() else "tabtip") in self.files
            def _spawn(self, path):
                if self.fail and self.fail in path.lower():
                    raise OSError("simulated launch failure")
                self.spawned.append(os.path.basename(path).lower())
                return FakeProc()

        env_keys = ("SystemRoot", "CommonProgramFiles", "CommonProgramW6432")
        env_saved = {e: os.environ.get(e) for e in env_keys}
        os.environ.update(SystemRoot="C:/Windows", CommonProgramFiles="C:/Program Files/Common Files")
        os.environ.pop("CommonProgramW6432", None)
        k = FakeKbd()
        check("paths: osk.exe from System32, TabTip.exe from Common Files/microsoft shared/ink",
              k._osk_path().lower().endswith("system32/osk.exe") and "microsoft shared" in k._touch_path() and k._touch_path().endswith("TabTip.exe"))
        r1 = k.open()
        r2 = k.open()
        check("not running -> launches osk.exe exactly once", r1[0] == "opened" and k.spawned == ["osk.exe"], str(r1))
        check("a second request while it is running opens NO second instance", r2[0] == "already" and k.spawned == ["osk.exe"])
        k.proc.alive = False
        check("after the user closes it, it can be opened again", k.open()[0] == "opened" and len(k.spawned) == 2)
        k = FakeKbd(windows={KeyboardLauncher.OSK_CLASS: 77})
        check("keyboard already on screen (opened by hand): nothing is launched", k.open()[0] == "already" and not k.spawned)
        k.iconic = True
        k.open()
        check("... and a minimised one is restored", k.restored == 1 and not k.spawned)
        k = FakeKbd(fail="osk")
        r = k.open()
        check("launch failure is reported, not raised", r[0] == "failed" and "simulated launch failure" in r[1], str(r))
        k.fail = None
        check("... and the next try can succeed", k.open()[0] == "opened")
        r = FakeKbd(files=[]).open()
        check("missing osk.exe is reported gracefully", r[0] == "failed" and "not found" in r[1], str(r))
        k = FakeKbd(kind="touch")
        check("touch keyboard setting launches TabTip.exe", k.open()[0] == "opened" and k.spawned == ["tabtip.exe"])
        k = FakeKbd(kind="touch", files=["osk"])
        check("touch keyboard missing -> falls back to osk.exe", k.open()[0] == "opened" and k.spawned == ["osk.exe"])
        k = FakeKbd(kind="touch", fail="tabtip")
        check("touch keyboard fails to start -> falls back to osk.exe", k.open()[0] == "opened" and k.spawned == ["osk.exe"])
        k = FakeKbd(kind="touch", windows={KeyboardLauncher.TOUCH_CLASS: 5})
        check("touch keyboard already visible: nothing is launched", k.open()[0] == "already" and not k.spawned)
        k = FakeKbd()
        k.open()
        check("one request = one window lookup and one process start (no scanning)", k.looked == 1 and len(k.spawned) == 1)

        class Exploding(FakeKbd):
            def _window(self, cls): raise RuntimeError("boom")
        r = Exploding().open()
        check("any unexpected error inside the launcher is contained", r[0] == "failed", str(r))
        for e, v in env_saved.items():
            if v is None:
                os.environ.pop(e, None)
            else:
                os.environ[e] = v
        text = open(__file__, encoding="utf-8").read()
        src = text[text.index("class KeyboardLauncher"):text.index("# ====================== Hand selection")]
        check("the launcher never scans processes (no tasklist / psutil / wmic) and starts nothing synchronously",
              not any(w in src for w in ("tasklist", "psutil", "wmic", "subprocess.run", "check_output", ".wait(", "communicate")))
        check("the real launcher on this machine is safe to create and call", KeyboardLauncher().open()[0] in ("opened", "already", "failed")
              if os.name != "nt" else True)

        print("--- cost on the camera loop")
        hand_k = kbd_hand("shaka")
        gk = KeyboardGesture()
        t0 = time.perf_counter()
        for i in range(20000):
            ok = keyboard_gate(True, True, "CURSOR", "CURSOR", False, False, False, False, "NO HAND")
            gk.update(100.0 + i / 30.0, keyboard_pose(hand_k, KS) if ok else False, hand_k[9], 128.0)
        per = (time.perf_counter() - t0) / 20000
        t1 = time.perf_counter()
        for i in range(20000):
            ok = keyboard_gate(True, True, "PINCH", "PINCH", False, False, False, False, "NO HAND")
            gk.update(100.0 + i / 30.0, False)
        per_idle = (time.perf_counter() - t1) / 20000
        check("added work per frame while the hand is in CURSOR mode is under 150 us (about %.0f us)" % (per * 1e6), per < 150e-6)
        check("added work per frame in every other gesture is under 10 us (about %.1f us)" % (per_idle * 1e6), per_idle < 10e-6)
    finally:
        CAL_FILE = real_cal
    print("\nALL CHECKS PASSED" if not fails else "\n%d CHECK(S) FAILED: %s" % (len(fails), ", ".join(fails)))
    return not fails


# >>> stage3 tests
def selftest_stage3():
    """Stage 3 checks. No camera and no Windows needed: every OS call is replaced by a recording fake, and the last
    section drives the REAL main loop with a scripted camera. Prints PASS / FAIL lines; returns True when all pass."""
    import tempfile
    import types
    g = globals()
    fails = []

    def check(name, ok, detail=""):
        print(("PASS  " if ok else "FAIL  ") + name + (("   " + str(detail)) if detail else ""))
        if not ok:
            fails.append(name)

    saved = {k: g[k] for k in ("SCREEN_X0", "SCREEN_Y0", "SCREEN_W", "SCREEN_H", "CAL_FILE", "TOUCH_DEADMAN", "TOUCH_MIN_HOLD")}
    tmp = tempfile.mkdtemp()
    print("\n=========== STAGE 3 ===========")
    try:
        # ------------------------------------------------------------------ structures
        print("--- Windows structures (layout identical to the Windows headers)")
        big = ctypes.sizeof(ctypes.c_void_p) == 8
        check("INPUT is 40 bytes (64-bit) / 28 bytes (32-bit)", ctypes.sizeof(_INPUT) == (40 if big else 28), ctypes.sizeof(_INPUT))
        check("POINTER_INFO is 96 bytes and POINTER_TOUCH_INFO 144 bytes (64-bit)",
              (ctypes.sizeof(POINTER_INFO), ctypes.sizeof(POINTER_TOUCH_INFO)) == ((96, 144) if big else (ctypes.sizeof(POINTER_INFO), ctypes.sizeof(POINTER_TOUCH_INFO))),
              (ctypes.sizeof(POINTER_INFO), ctypes.sizeof(POINTER_TOUCH_INFO)))

        # ------------------------------------------------------------------ key injection
        print("--- key injection")
        check("combos parse: letters, digits, named keys", parse_combo("Ctrl+Shift+T") == [0x11, 0x10, 0x54] and parse_combo("win+tab") == [0x5B, 0x09])
        bad = []
        for bogus in ("", "+", "ctrl+bogus", "ctrl+é"):
            try:
                parse_combo(bogus)
                bad.append(bogus)
            except ValueError:
                pass
        check("empty / unknown keys are rejected", not bad, bad)
        ev = KeySender.build_events([0x5B, 0x09])
        check("one combo = all downs then all ups in reverse (nothing can interleave or stick)",
              ev == [(0x5B, False), (0x09, False), (0x09, True), (0x5B, True)])
        check("repeat=2 repeats the whole press", len(KeySender.build_events([0xAF], 2)) == 4)
        cat = []
        for row in KEY_ACTIONS:
            try:
                parse_combo(row[3])
            except ValueError:
                cat.append(row[0])
        check("every key combination in the action table is valid (%d actions)" % len(KEY_ACTIONS), not cat, cat)

        class FakeU:
            def __init__(self, accept=None):
                self.accept, self.sent = accept, []

            def MapVirtualKeyW(self, vk, t):
                return vk & 0xFF

            def SendInput(self, n, arr, size):
                self.sent.append([(arr[i].u.ki.wVk, arr[i].u.ki.dwFlags) for i in range(n)])
                return n if self.accept is None else self.accept

        ks = KeySender()
        ks.u = FakeU()
        ok, _ = ks.send("alt+left")
        check("SendInput gets ONE call with extended-key flags where needed",
              ok and len(ks.u.sent) == 1 and ks.u.sent[0] == [(0x12, 0), (0x25, 1), (0x25, 3), (0x12, 2)], ks.u.sent)
        ks.u = FakeU(accept=1)
        ok, why = ks.send("ctrl+c")
        check("a partly accepted combo is reported and every key is released again", (not ok) and len(ks.u.sent) == 2 and
              [x[0] for x in ks.u.sent[1]] == [0x11, 0x43] and all(x[1] & 2 for x in ks.u.sent[1]), why)
        ks.u = None
        check("without Windows it fails gracefully", ks.send("ctrl+c")[0] is False)

        # ------------------------------------------------------------------ poses
        print("--- command poses (synthetic hands, same geometry the classifier sees)")

        def hand(kind, dx=0.0, dy=0.0):
            P = {0: (640, 560), 5: (600, 430), 9: (640, 420), 13: (680, 430), 17: (715, 445)}
            ext = {"open": [1, 1, 1, 1], "point": [1, 0, 0, 0], "scroll": [1, 1, 0, 0], "fist": [0, 0, 0, 0], "pinch": [0, 1, 1, 1],
                   "shaka": [0, 0, 0, 1], "thumbside": [0, 0, 0, 0], "thumbup": [0, 0, 0, 0], "thumbdown": [0, 0, 0, 0],
                   "ily": [1, 0, 0, 1], "horns": [1, 0, 0, 1], "three": [1, 1, 1, 0]}[kind]
            pts = dict(P)
            for (m, p_, t_), e in zip(((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)), ext):
                mx, my = P[m]
                pts[p_] = (mx, my - 45)
                pts[t_] = (mx, my - 90) if e else (mx + 6, my - 10)
            out = {2: (580, 515), 3: (540, 490), 4: (500, 465)}
            tucked = {2: (580, 515), 3: (595, 480), 4: (610, 455)}
            up = {2: (580, 515), 3: (582, 450), 4: (584, 385)}
            down = {2: (580, 515), 3: (582, 580), 4: (584, 645)}
            pts.update({"thumbup": up, "thumbdown": down}.get(kind, out if kind in ("open", "point", "scroll", "shaka", "thumbside", "ily", "three") else tucked))
            if kind == "pinch":
                pts[4] = (pts[8][0] + 6, pts[8][1] + 6)
            for i in range(21):
                pts.setdefault(i, (pts[0][0] - 40 + i, pts[0][1] - 10))
            return [(pts[i][0] + dx, pts[i][1] + dy, 0.0) for i in range(21)]

        PS = Settings()
        want = {"three": "three", "horns": "horns", "ily": "ily", "thumbup": "thumbup", "thumbdown": "thumbdown",
                "open": None, "point": None, "scroll": None, "fist": None, "pinch": None, "shaka": None, "thumbside": None}
        got = {k: command_pose(hand(k), PS) for k in want}
        check("each command pose is recognised and nothing else is", got == want, got)
        check("ILY is switched off when it is the keyboard pose", command_pose(hand("ily"), PS, ily_ok=False) is None)
        old = {k: classify(hand(k), "CURSOR", PS)[0] for k in want}
        exp = {"three": "CURSOR", "horns": "CURSOR", "ily": "CURSOR", "thumbup": "PAUSED", "thumbdown": "PAUSED", "open": "CURSOR",
               "point": "CURSOR", "scroll": "SCROLL", "fist": "PAUSED", "pinch": "PINCH", "shaka": "CURSOR", "thumbside": "PAUSED"}
        check("the stage 2 classifier sees them as before (plain CURSOR / PAUSED): no old gesture changed", old == exp, old)
        check("no command pose is the keyboard pose and the shaka is not a command pose",
              not any(keyboard_pose(hand(k), PS, "shaka") or keyboard_pose(hand(k), PS, "ily") for k in ("three", "horns", "thumbup", "thumbdown"))
              and command_pose(hand("shaka"), PS) is None)
        pw, pf = Power(awake=True), Power(awake=True)
        res_ = [pw.feed(100.0 + i * 0.1, {"pts": hand("thumbup"), "palm": 128.0}) for i in range(60)]
        res_f = [pf.feed(100.0 + i * 0.1, {"pts": hand("fist"), "palm": 128.0}) for i in range(60)]
        check("a raised thumb held 6 s does NOT put JARVIS to sleep (a plain fist still does)", "sleep" not in res_ and "sleep" in res_f)

        # ------------------------------------------------------------------ recogniser
        print("--- pose + swipe / hold recogniser")
        FPS = 30.0

        def run(timeline, seconds, params=None, grab=None):
            """timeline(t) -> (pose, (x, y)); returns [(t, kind, gesture, repeat)]"""
            c = CommandGestures(params)
            out = []
            for i in range(int(seconds * FPS)):
                t = i / FPS
                pose, pos = timeline(t)
                e = c.update(100.0 + t, pose, pos, 128.0)
                if e:
                    out.append((round(t, 2),) + e)
            return out

        fires = lambda ev: [(e[2], e[3]) for e in ev if e[1] == "fire"]
        swipes = lambda ev: [f for f in fires(ev) if not f[0].endswith(".hold")]
        X0, Y0 = 640.0, 420.0

        def stroke(pose, dx, dy, t0=0.5, dur=0.3, until=None):
            def f(t):
                k = min(1.0, max(0.0, (t - t0) / dur))
                return pose, (X0 + dx * k, Y0 + dy * k)
            return f

        for d, dx, dy in (("left", -240, 0), ("right", 240, 0), ("up", 0, -240), ("down", 0, 240)):
            ev = run(stroke("three", dx, dy), 2.5)
            check("THREE + swipe %s -> three.%s exactly once" % (d, d), fires(ev) == [("three." + d, False)], ev)
        check("a swipe needs distance: a half-size stroke is not a swipe", not swipes(run(stroke("horns", -100, 0), 2.5)))
        check("... and speed: the same distance over 2.5 s (slow drift) is not a swipe", not swipes(run(stroke("horns", -240, 0, dur=2.5), 4.0)))
        check("... and must be straight: a diagonal stroke is ignored", not swipes(run(stroke("ily", 200, 180), 2.5)))
        check("a stroke straight after forming the pose (not armed yet) is not a swipe", not swipes(run(stroke("three", -240, 0, t0=0.0, dur=0.3), 2.0)))

        def there_and_back(t):
            if t < 0.5:
                return "three", (X0, Y0)
            if t < 0.8:
                return "three", (X0 - 240 * (t - 0.5) / 0.3, Y0)
            if t < 1.1:
                return "three", (X0 - 240 + 240 * (t - 0.8) / 0.3, Y0)
            return "three", (X0, Y0)
        check("the return stroke of a swipe never fires a second action", len(fires(run(there_and_back, 4.0))) == 1)

        def two_swipes(gap):
            def f(t):
                if t < 2.0:
                    return stroke("three", -240, 0)(t)
                if t < 2.0 + gap:
                    return None, None
                return stroke("three", -240, 0, t0=3.2)(t)
            return f
        ev = fires(run(two_swipes(0.5), 5.0))
        check("release the pose (0.5 s), form it again: it can act again", len(ev) == 2, ev)
        ev = fires(run(two_swipes(0.2), 5.0))
        check("... but a 0.2 s drop-out is tracker flicker: still one action", len(ev) == 1, ev)
        ev = run(lambda t: ("horns", (X0, Y0)), 6.0)
        f_ = fires(ev)
        t_fire = [e[0] for e in ev if e[1] == "fire"]
        check("HORNS held still fires horns.hold once, after about 1.4 s", f_ == [("horns.hold", False)] and 1.3 <= t_fire[0] <= 1.6, t_fire)
        check("... with one 'keep holding' hint and one 'ready' before it", [e[1] for e in ev] == ["ready", "hint", "fire"], [e[1] for e in ev])
        check("a hand drifting at 1 palm-width per second never holds or swipes",
              not fires(run(lambda t: ("three", (X0 + 128.0 * t, Y0)), 6.0)))
        ev = fires(run(lambda t: (("horns", (X0, Y0)) if not (0.8 <= t < 0.9) else (None, None)), 4.0))
        check("a 0.1 s tracker drop-out during a hold is tolerated", len(ev) == 1, ev)
        ev = run(lambda t: (("horns", (X0, Y0)) if not (0.8 <= t < 1.4) else (None, None)), 5.0)
        check("a 0.6 s drop-out restarts the hold", fires(ev) and [e[0] for e in ev if e[1] == "fire"][0] >= 1.4 + 1.3, ev)
        ev = run(lambda t: ("three" if t < 1.0 else "horns", (X0, Y0)), 1.8)
        check("changing pose restarts everything (no hold from a mixed pose)", not fires(ev), ev)
        ev = run(lambda t: ("thumbup", (X0, Y0)), 12.0)
        f_ = fires(ev)
        check("THUMB UP held: first action after ~1 s, then repeats (flagged as repeats), capped at %d" % THUMB_MAX_REPEATS,
              f_[0] == ("thumbup.hold", False) and all(x == ("thumbup.hold", True) for x in f_[1:]) and len(f_) == 1 + THUMB_MAX_REPEATS, len(f_))
        ev = run(lambda t: ("thumbdown" if t < 3 else (None if t < 3.6 else "thumbdown"), (X0 + (20 if int(t * 10) % 2 else 0), Y0)), 7.0)
        check("thumbs tolerate a wobbly hand, and release + re-raise starts a fresh run", len(fires(ev)) >= 6, len(fires(ev)))
        ev = run(stroke("three", -240, 0), 2.5, CmdParams(swipe_distance=2.0))
        check("sensitivity: swipe_distance 2.0 makes the same stroke too short", not swipes(ev))
        ev = run(lambda t: ("horns", (X0, Y0)), 6.0, CmdParams(hold_time=0.5))
        check("sensitivity: hold_time 0.5 fires sooner", [e[0] for e in ev if e[1] == "fire"][0] < 1.1, ev)
        c = CommandGestures()
        c.update(100.0, "three", (X0, Y0), 128.0)
        c.update(100.2, "three", (X0, Y0), 128.0)
        check("the pointer freezes only once a pose is stable (not on a one-frame flicker)", c.holding(100.2) and not CommandGestures().holding(100.0))
        c.update(100.3, None)
        c.update(100.8, None)
        check("... and is released when the pose has been gone for a while", not c.holding(100.8))

        print("--- accidental-activation gate")
        ok_args = dict(active=True, have_hand=True, d_mode="CURSOR", d_cand="CURSOR", mouse_down=False, scroll_touching=False,
                       touch_contact=False, frozen=False, m_cand="NO HAND", pose="three")
        gate = lambda **kw: command_gate(**dict(ok_args, **kw))
        check("allowed in a settled CURSOR state; thumbs only in a settled fist", gate() and gate(pose="thumbup", d_mode="PAUSED", d_cand="PAUSED")
              and not gate(pose="thumbup") and not gate(d_mode="PAUSED", d_cand="PAUSED"))
        blocked = {"asleep": dict(active=False), "no hand": dict(have_hand=False), "pinching": dict(d_mode="PINCH"), "pinch forming": dict(d_cand="PINCH"),
                   "scroll": dict(d_mode="SCROLL"), "drag": dict(mouse_down=True), "swipe-scrolling": dict(scroll_touching=True),
                   "touch contact": dict(touch_contact=True), "second hand fist": dict(frozen=True), "second hand pinch": dict(m_cand="RPINCH"),
                   "no pose": dict(pose=None)}
        leaks = [k for k, v in blocked.items() if gate(**v)]
        check("blocked during every other gesture / state (%d cases)" % len(blocked), not leaks, leaks)

        print("--- emergency stop (two open palms) reuses the tested hold machine")
        es = KeyboardGesture(hold=ESTOP_HOLD, cooldown=ESTOP_COOLDOWN, release=0.5, grace=0.25, still=1.2, stability=0.85, hint_after=0.5)
        evs = [es.update(100.0 + i / FPS, True, (640.0, 420.0), 128.0) for i in range(int(3 * FPS))]
        t_ = [i / FPS for i, e in enumerate(evs) if e == "fire"]
        check("fires once after ~1.5 s of two palms; not at 1.0 s", len(t_) == 1 and 1.45 <= t_[0] <= 1.7, t_)
        es = KeyboardGesture(hold=ESTOP_HOLD, cooldown=ESTOP_COOLDOWN, release=0.5, grace=0.25, still=1.2, stability=0.85, hint_after=0.5)
        evs = [es.update(100.0 + i / FPS, i / FPS < 1.2, (640.0, 420.0), 128.0) for i in range(int(3 * FPS))]
        check("a 1.2 s show of two palms (e.g. while waking) does nothing", "fire" not in evs)
        check("is_open_palm sees the palm, not a fist", is_open_palm(hand("open")) and not is_open_palm(hand("fist")))

        # ------------------------------------------------------------------ Action Manager
        print("--- Action Manager (fakes for keys / windows / apps)")

        class Clock:
            def __init__(self):
                self.t = 1000.0

            def __call__(self):
                return self.t

        class FakeKeys:
            def __init__(self):
                self.sent, self.ok = [], True

            def send(self, combo, repeat=1):
                self.sent.append((combo, repeat))
                return (self.ok, "" if self.ok else "blocked")

        class FakeWin(WinSystem):
            def __init__(self):
                super().__init__(keys=FakeKeys())
                self.hwnd, self.cls, self.pid, self.exe, self.style = 77, "Notepad", 4242, "notepad.exe", 0xFFFFFFFF
                self.zoomed, self.iconic, self.shown, self.posted, self.spawned = False, False, [], [], []
                self.proc = None

            def _fg(self): return self.hwnd
            def _class(self, h): return self.cls if h == self.hwnd else "Other"
            def _pid(self, h): return self.pid
            def _exe(self, pid): return self.exe
            def _style(self, h): return self.style
            def _zoomed(self, h): return self.zoomed
            def _iconic(self, h): return self.iconic
            def _show(self, h, c): self.shown.append((h, c))
            def _post(self, h, m, w=0, l=0): self.posted.append((h, m))

            def _spawn(self, args):
                self.spawned.append(args)
                if isinstance(self.proc, Exception):
                    raise self.proc
                return self.proc

        class FakeApps(AppLauncher):
            def __init__(self, fail=()):
                super().__init__()
                self.started, self.fail = [], fail

            def _start(self, target):
                if target in self.fail:
                    raise OSError("not found")
                self.started.append(target)

        class FakeKbdCtl:
            def __init__(self):
                self.calls = []

            def open(self): self.calls.append("open"); return "opened", "on-screen keyboard"
            def close(self): self.calls.append("close"); return "closed", "keyboard closed"
            def toggle(self): self.calls.append("toggle"); return "opened", "on-screen keyboard"

        def mk(**kw):
            clk = Clock()
            w = FakeWin()
            m = ActionManager(win=w, apps=FakeApps(), keyboard=FakeKbdCtl(), bindings=kw.get("bindings"), clock=clk)
            return m, w, clk

        m, w, clk = mk()
        ids = set(m.reg)
        refs = set()
        for prof in DEFAULT_PROFILE_BINDINGS.values():
            for slot, v in prof.items():
                refs.add((slot, parse_binding(v)[0]))
        for kind, ctxb in DEFAULT_CONTEXT_BINDINGS.items():
            for slot, v in ctxb.items():
                refs.add((slot, parse_binding(v)[0]))
        check("every default binding names a registered action and a valid gesture slot",
              all(a in ids and s in VALID_GESTURES for s, a in refs), [x for x in refs if x[1] not in ids or x[0] not in VALID_GESTURES])
        check("every default 'app:' binding is in the launcher allow-list",
              all(parse_binding(v)[1].get("app") in DEFAULT_APPS for p_ in DEFAULT_PROFILE_BINDINGS.values() for v in p_.values()
                  if parse_binding(v)[0] == "app.launch"))
        check("the catalogue covers all the requested areas",
              {"window", "volume", "system", "app", "capture", "desktop", "clipboard", "explorer", "browser"} <= {a["category"] for a in m.describe_actions()})

        r = m.execute("no.such.action")
        check("unknown action -> rejected", r.status == "rejected" and not r.ok, r)
        check("non-string action id -> rejected, no crash", m.execute(None).status == "rejected" and m.execute(["x"]).status == "rejected")
        check("unexpected parameters are rejected", m.execute("volume.up", {"x": 1}).status == "rejected")
        check("parameters must be an object", m.execute("volume.up", "loud").status == "rejected")
        r = m.execute("volume.up")
        check("volume.up sends VOLUME_PRESSES key presses in one call", r.status == "ok" and w.keys.sent[-1] == ("volup", VOLUME_PRESSES), w.keys.sent)
        clk.t += 1
        r = m.execute("volume.mute")
        check("mute / unmute is the media mute key", r.ok and w.keys.sent[-1][0] == "mute")
        clk.t += 1
        r1 = m.execute("taskview")
        r2 = m.execute("taskview")
        check("a second request inside the cooldown is refused (no double action)", r1.ok and r2.status == "cooldown" and len(w.keys.sent) == 3)
        clk.t += 5
        w.keys.ok = False
        r = m.execute("taskview")
        check("an injection failure is reported as failed, not hidden", r.status == "failed" and "blocked" in r.message, r)
        w.keys.ok = True
        clk.t += 5

        # gesture rules
        n0 = len(w.keys.sent)
        r1 = m.on_gesture("three.left")
        clk.t += 0.1
        r2 = m.on_gesture("three.right")
        check("two gesture actions inside ACTION_GLOBAL_GAP: only the first runs", r1.ok and r2.status == "cooldown" and len(w.keys.sent) == n0 + 1)
        clk.t += 1
        n0 = len(w.keys.sent)
        r = m.on_gesture("volume.up")
        check("a slot that does not exist is rejected quietly", r.status == "rejected" and len(w.keys.sent) == n0)
        r1 = m.on_gesture("thumbup.hold")
        clk.t += 0.3
        r2 = m.on_gesture("thumbup.hold", repeat=True)
        clk.t += 0.3
        r3 = m.on_gesture("thumbup.hold", repeat=True)
        check("repeatable actions (volume) repeat while the thumb is held", r1.ok and r2.ok and r3.ok)
        clk.t += 2
        r = m.on_gesture("three.hold", repeat=True)
        check("a repeat event never triggers a non-repeatable action", r.status == "cooldown")
        clk.t += 2

        # confirmation
        n0 = len(w.posted)
        r1 = m.on_gesture("horns.hold")
        check("close window is NOT done on the first gesture: it asks for confirmation", r1.status == "pending" and len(w.posted) == n0, r1)
        clk.t += 1.5
        r2 = m.on_gesture("horns.hold")
        check("the same gesture repeated confirms: WM_CLOSE posted once to the focused window", r2.ok and w.posted[n0:] == [(77, 0x10)], (r2, w.posted))
        clk.t += 2
        m.on_gesture("horns.hold")
        clk.t += CONFIRM_TIMEOUT + 0.5
        r = m.on_gesture("horns.hold")
        check("an expired confirmation does not run; the repeat starts a new one", r.status == "pending" and len(w.posted) == n0 + 1)
        clk.t += 1.5
        m.on_gesture("three.hold")
        clk.t += 1.5
        r = m.on_gesture("horns.hold")
        check("doing something else cancels the pending confirmation", r.status == "pending")
        clk.t += 1.5
        w.hwnd = 99
        r = m.confirm()
        check("confirm refuses when another window is in front now", r.status == "rejected" and "changed" in r.message and len(w.posted) == n0 + 1, r)
        w.hwnd = 77
        check("confirm with nothing pending is rejected; cancel works", m.confirm().status == "rejected" and m.cancel().status == "rejected")
        clk.t += 2
        m.execute("window.close")
        check("cancel clears a pending action", m.cancel().ok and m.confirm().status == "rejected")
        w.hwnd, w.cls = 5, "Shell_TrayWnd"
        clk.t += 2
        r = m.execute("window.close")
        check("the taskbar / desktop / Start menu can never be closed or minimised",
              r.status == "rejected" and m.execute("window.minimize").status == "rejected" and not w.posted[n0 + 1:])
        w.hwnd, w.cls, w.pid = 6, "Notepad", os.getpid()
        clk.t += 2
        check("JARVIS' own windows are protected too", m.execute("window.close").status == "rejected")
        w.hwnd, w.cls, w.pid = 77, "Notepad", 4242
        clk.t += 2

        # window actions
        r = m.execute("window.minimize")
        check("minimise = ShowWindow(SW_MINIMIZE)", r.ok and w.shown[-1] == (77, 6))
        clk.t += 1
        w.style = 0
        check("a window without a maximise box is refused (nothing is sent)", m.execute("window.maximize").status == "failed" and w.shown[-1] == (77, 6))
        w.style = 0xFFFFFFFF
        clk.t += 1
        m.execute("window.maximize_toggle")
        check("maximise / restore toggle: normal -> maximise", w.shown[-1] == (77, 3))
        w.zoomed = True
        clk.t += 1
        m.execute("window.maximize_toggle")
        check("... maximised -> restore", w.shown[-1] == (77, 9))
        w.zoomed = False

        # context validation
        clk.t += 2
        r = m.execute("browser.tab_next")
        check("browser actions need a browser in front", r.status == "rejected" and "browser" in r.message, r)
        r = m.execute("explorer.back")
        check("Explorer actions need File Explorer in front", r.status == "rejected")
        w.exe, w.cls = "chrome.exe", "Chrome_WidgetWin_1"
        clk.t += 2
        r = m.execute("browser.tab_next")
        check("... and work when one is (Ctrl+Tab)", r.ok and w.keys.sent[-1][0] == "ctrl+tab")
        clk.t += 2
        r = m.on_gesture("three.left")
        check("AUTO_CONTEXT: THREE + left is 'previous tab' in a browser (not 'previous desktop')", r.ok and w.keys.sent[-1][0] == "ctrl+shift+tab", w.keys.sent[-1])
        clk.t += 2
        r = m.on_gesture("horns.hold")
        check("browser: horns.hold asks to close the TAB (not the window)", r.status == "pending" and m.pending["action"] == "browser.tab_close")
        m.cancel()
        w.exe, w.cls = "explorer.exe", "CabinetWClass"
        clk.t += 2
        r = m.on_gesture("horns.left")
        check("File Explorer: horns.left is Back (Alt+Left)", r.ok and w.keys.sent[-1][0] == "alt+left" and m.pending is None)
        w.exe, w.cls = "notepad.exe", "Notepad"
        clk.t += 2
        r = m.on_gesture("horns.left")
        check("elsewhere it is snap-left again", r.ok and w.keys.sent[-1][0] == "win+left")
        w.exe, w.cls, w.hwnd = "chrome.exe", "Chrome_WidgetWin_1", 77
        clk.t += 2
        m.bindings.auto_context = False
        r = m.on_gesture("three.left")
        check("AUTO_CONTEXT off: desktop switching everywhere", r.ok and w.keys.sent[-1][0] == "win+ctrl+left")
        m.bindings.auto_context = True
        w.exe, w.cls = "notepad.exe", "Notepad"

        # profiles
        clk.t += 2
        m.on_gesture("ily.hold")
        check("ily.hold cycles the profile: default -> edit", m.profile == "edit")
        clk.t += 2
        r = m.on_gesture("three.left")
        check("edit profile: THREE + left is COPY", r.ok and w.keys.sent[-1][0] == "ctrl+c")
        clk.t += 2
        r = m.on_gesture("ily.left")
        check("non-default profiles inherit the rest (ILY + left = mute)", r.ok and w.keys.sent[-1][0] == "mute")
        for _ in range(3):
            clk.t += 2
            m.on_gesture("ily.hold")
        check("the profile cycle comes back to default", m.profile == "default")
        clk.t += 2
        m.execute("profile.set", {"name": "launcher"})
        clk.t += 2
        r = m.on_gesture("three.down")
        check("launcher profile: THREE + down starts Notepad", r.ok and m.apps.started == ["notepad.exe"], m.apps.started)
        clk.t += PROFILE_TIMEOUT + 1
        m.tick(clk.t)
        check("a non-default profile times out back to default", m.profile == "default")
        check("an unknown profile name is rejected", m.execute("profile.set", {"name": "../x"}).status == "rejected")

        # apps
        clk.t += 2
        r = m.execute("app.launch", {"app": "calc && del *"})
        check("the launcher only starts allow-listed ids (no arbitrary commands)", r.status == "rejected" and m.apps.started == ["notepad.exe"])
        check("app.launch needs its parameter", m.execute("app.launch").status == "rejected")
        m.apps = FakeApps(fail=("wt.exe",))
        clk.t += 2
        r = m.execute("app.launch", {"app": "terminal"})
        check("a launcher entry with fall-backs tries the next one (wt.exe missing -> cmd.exe)", r.ok and m.apps.started == ["cmd.exe"], m.apps.started)
        ap = AppLauncher({"ok": "x.exe", "bad": 5, "": "y.exe", "list": ["a", ""], "good": ["a", "b"]})
        check("malformed launcher entries are dropped", sorted(ap.apps) == ["good", "ok"], sorted(ap.apps))

        # keyboard
        clk.t += 2
        m.on_gesture("shaka.hold")
        check("the stage 2 keyboard gesture (shaka.hold) now toggles the keyboard through the manager", m.kbd.calls == ["toggle"])
        clk.t += 2
        m.execute("keyboard.close")
        m.execute("keyboard.open")
        check("keyboard.open / keyboard.close exist for voice / AI", m.kbd.calls[-2:] == ["close", "open"] or m.kbd.calls[-1:] == ["close"])

        # emergency stop
        called = []
        m.on_estop = lambda: called.append(1)
        n0 = len(w.keys.sent)
        clk.t += 2
        r = m.emergency_stop()
        clk.t += 2
        r2 = m.execute("volume.up")
        r3 = m.on_gesture("three.left")
        check("EMERGENCY STOP calls the release hook, then refuses every action", r.ok and called == [1] and r2.status == "blocked" and
              r3.status == "blocked" and len(w.keys.sent) == n0)
        m.tick(clk.t + 100, hands_visible=True)
        check("it stays latched while hands are in view", m.estopped)
        t0_ = clk.t + 200
        m.tick(t0_, hands_visible=False)
        m.tick(t0_ + ESTOP_CLEAR_AFTER + 0.1, hands_visible=False)
        check("... and lifts after the hands have been away a while", not m.estopped)
        m.resume()
        clk.t += 5
        m.on_gesture("three.left")
        r = m.emergency_stop("gesture")                      # regression: used to be refused by the global action gap
        check("the emergency stop is NEVER throttled: it works in the same instant as another action", r.ok and m.estopped, r)
        m.resume()
        m.execute("window.close")
        check("... also while a confirmation is pending (which it clears)", m.emergency_stop().ok and m.pending is None)
        w.hwnd, w.cls = 5, "Shell_TrayWnd"
        check("... and with no application window in focus", m.resume().ok and m.emergency_stop().ok)
        w.hwnd, w.cls = 77, "Notepad"
        m.emergency_stop()
        check("resume() lifts it at once (Ctrl+Alt+J)", m.resume().ok and not m.estopped and m.resume().status == "rejected")

        # request API
        clk.t += 5
        out = m.handle_request({"action": "volume.down", "source": "voice"})
        check("handle_request: JSON-friendly result for a voice / AI caller", out["ok"] and out["status"] == "ok" and out["action"] == "volume.down")
        clk.t += 2
        o1 = m.handle_request({"action": "window.close", "source": "ai"})
        check("... risky action from AI / voice also needs confirmation", o1["status"] == "pending")
        o2 = m.handle_request({"op": "confirm"})
        check("... until the caller confirms (after hearing the user)", o2["status"] == "ok")
        check("handle_request never raises on garbage", all(m.handle_request(x)["ok"] is False for x in (None, 5, {"op": "dance"}, {"action": {}})))
        lst = m.handle_request({"op": "list"})
        check("handle_request list = the full catalogue", lst["ok"] and len(lst["actions"]) == len(m.reg))
        check("handle_request status", m.handle_request({"op": "status"})["profile"] == "default")

        # brightness
        print("--- brightness (PowerShell helper replaced by a fake process)")

        class FakeProc:
            def __init__(self, rc=0, out=b"60\r\n"):
                self.rc, self.stdout, self.killed = None, types.SimpleNamespace(read=lambda: out, close=lambda: None), False
                self._rc = rc

            def poll(self): return self.rc
            def kill(self): self.killed, self.rc = True, -9

        m, w, clk = mk()
        w.proc = FakeProc()
        r = m.execute("brightness.up")
        check("brightness.up starts one helper and returns at once (non-blocking)", r.status == "started" and len(w.spawned) == 1)
        check("the helper command stays inside the hidden-PowerShell template (+10)", "powershell.exe" in w.spawned[0][0] and "(10)" in w.spawned[0][-1])
        clk.t += 1
        r = m.execute("brightness.down")
        check("a second request while it is still running is refused", r.status == "failed" and "progress" in r.message)
        w.proc.rc = 0
        m.tick(clk.t)
        check("when it finishes the new level is reported", ("ok", "Brightness 60%") in m.drain())
        clk.t += 1
        w.proc = FakeProc()
        m.execute("brightness.down")
        check("brightness.down uses -10", "(-10)" in w.spawned[-1][-1])
        w.proc.rc = 1
        m.tick(clk.t)
        msgs = m.drain()
        check("a display without WMI brightness -> 'not supported' (documented limitation)", any("not supported" in t for _, t in msgs))
        clk.t += 2
        r = m.execute("brightness.up")
        check("... and it is not retried for a while", r.status == "failed" and len(w.spawned) == 2, r)
        m, w, clk = mk()
        w.proc = OSError("no powershell")
        check("PowerShell missing is reported, not raised", m.execute("brightness.up").status == "failed")
        m, w, clk = mk()
        w.proc = FakeProc()
        m.execute("brightness.up")
        real_t = time.time
        g["time"] = types.SimpleNamespace(time=lambda: real_t() + BRIGHTNESS_TIMEOUT + 1, sleep=time.sleep, perf_counter=time.perf_counter)
        try:
            w.poll()
        finally:
            g["time"] = time
        check("a hung helper is killed after BRIGHTNESS_TIMEOUT", w.proc.killed)

        # ------------------------------------------------------------------ bindings file
        print("--- gesture file (mappings, profiles, sensitivity)")
        gf = os.path.join(tmp, "g.json")
        m, w, clk = mk()
        valid = lambda a: a in m.reg
        check("missing file = built-in gestures, no warnings", Bindings().load(os.path.join(tmp, "none.json"), valid) == [])
        open(gf, "w").write("{ not json")
        b = Bindings()
        check("a broken file is reported and the defaults stay", len(b.load(gf, valid)) == 1 and b.resolve("three.left", "default") == ("desktop.left", {}))
        json.dump({"profiles": {"default": {"bindings": {"three.left": "volume.mute", "three.right": None, "bogus.left": "volume.up",
                                                                "three.up": "nope.action"}},
                                "coding": {"inherit": False, "bindings": {"horns.up": "clipboard.paste"}}},
                   "context": {"browser": {"three.left": "browser.tab_next"}}, "sensitivity": {"swipe_distance": 9, "hold_time": "x"},
                   "apps": {"code": "code.exe"}, "profile_order": ["default", "coding"], "start_profile": "coding", "profile_timeout": 5},
                  open(gf, "w"))
        b = Bindings()
        warns = b.load(gf, valid)
        check("entries override the defaults; null disables a slot", b.resolve("three.left", "default") == ("volume.mute", {}) and
              b.resolve("three.right", "default") is None)
        check("unknown gestures and unknown actions are skipped with a warning (not a crash)", len(warns) == 2 and b.resolve("three.up", "default") == ("taskview", {}), warns)
        check("new profiles, inherit=false, order, start profile, timeout, apps all load",
              b.resolve("horns.up", "coding") == ("clipboard.paste", {}) and b.resolve("three.hold", "coding") is None and b.order[:2] == ["default", "coding"]
              and b.start_profile == "coding" and b.timeout == 5 and "code" in b.apps)
        check("sensitivity multipliers are clamped to 0.5 .. 2.0 and junk is ignored", b.sensitivity["swipe_distance"] == 2.0 and b.sensitivity["hold_time"] == 1.0, b.sensitivity)
        check("context overlays load", b.resolve("three.left", "default", "browser") == ("browser.tab_next", {}))
        tpl = os.path.join(tmp, "tpl.json")
        json.dump(Bindings().to_dict(), open(tpl, "w"), indent=2)
        b2 = Bindings()
        check("the template written by --init-gestures loads back with no warnings and the same behaviour",
              b2.load(tpl, valid) == [] and b2.resolve("three.left", "launcher") == ("app.launch", {"app": "explorer"}))
        m.bindings = Bindings()
        warns = m.reload(gf)
        check("ActionManager.reload applies the file (profile, browsers, apps) in one step", m.profile == "coding" and "code" in m.apps.apps and warns)
        check("parse_binding shorthands", parse_binding("app:notepad") == ("app.launch", {"app": "notepad"}) and
              parse_binding("profile:edit") == ("profile.set", {"name": "edit"}) and parse_binding("none") is None and parse_binding("") is None)

        # ------------------------------------------------------------------ router
        print("--- hybrid touch / mouse routing")
        pr = PressRouter(FakeWin(), classes=("TscShellContainerClass",), enabled=True)
        pr.win.cls = "TscShellContainerClass"
        pr.win._at = lambda x, y: 77
        check("a window class that ignores touch gets the mouse", pr.route(10, 10, 100.0) == "mouse")
        pr.win.cls = "Notepad"
        check("everything else gets touch", pr.route(10, 10, 100.0) == "touch")
        pr.touch_failed(100.0)
        check("after a touch failure the mouse is used for a few seconds, then touch is tried again",
              pr.route(10, 10, 102.0) == "mouse" and pr.route(10, 10, 106.0) == "touch")
        check("fallback disabled -> always touch", PressRouter(FakeWin(), enabled=False).route(1, 1, 0.0) == "touch")
        pr.win.elevated_at = lambda x, y: True
        w1 = pr.elevation_warning(5, 5, 200.0)
        w2 = pr.elevation_warning(5, 5, 205.0)
        check("an administrator window under the finger is explained once (not every tap)", w1 and "administrator" in w1 and w2 is None)

        # ------------------------------------------------------------------ monitors
        print("--- monitors / DPI")
        mons = [{"x": 0, "y": 0, "w": 1920, "h": 1080, "primary": True}, {"x": -1280, "y": 0, "w": 1280, "h": 1024, "primary": False}]
        spec, desc = select_monitor("primary", mons)
        check("primary monitor: engine area and zero offset", (SCREEN_X0, SCREEN_Y0, SCREEN_W, SCREEN_H) == (0, 0, 1920, 1080), desc)
        spec, desc = select_monitor(2, mons)
        check("monitor 2 (left of primary): negative offset is kept", (g["SCREEN_X0"], g["SCREEN_Y0"], g["SCREEN_W"], g["SCREEN_H"]) == (-1280, 0, 1280, 1024), desc)
        spec, desc = select_monitor("all", mons, desktop=(-1280, 0, 3200, 1080))
        check("'all' = the whole virtual desktop", (g["SCREEN_X0"], g["SCREEN_W"]) == (-1280, 3200))
        spec, desc = select_monitor(5, mons)
        check("a monitor that does not exist falls back to primary", spec == "primary" and g["SCREEN_W"] == 1920, desc)
        check("garbage specs mean primary", select_monitor("banana", mons)[0] == "primary" and parse_monitor_spec(True) is None and parse_monitor_spec(0) is None
              and parse_monitor_spec("3") == 3 and parse_monitor_spec(" ALL ") == "all")
        cyc, cur = [], "primary"
        for _ in range(4):
            cur = next_monitor_spec(cur, 3)
            cyc.append(cur)
        check("Ctrl+Alt+O cycles primary -> 2 -> 3 -> all -> primary", cyc == [2, 3, "all", "primary"], cyc)
        check("one monitor: nothing to cycle", next_monitor_spec("primary", 1) == "primary")
        g["SCREEN_X0"], g["SCREEN_Y0"], g["SCREEN_W"], g["SCREEN_H"] = 1920, 0, 2560, 1440          # a second monitor on the right
        fu = types.SimpleNamespace(calls=[])
        inj = TouchInjector()
        inj.available, inj._tried = True, True
        inj._u = types.SimpleNamespace(InjectTouchInput=lambda n, ref: (fu.calls.append((ref._obj.pointerInfo.pointerFlags, ref._obj.pointerInfo.ptPixelLocation.x,
                                                                              ref._obj.pointerInfo.ptPixelLocation.y)) or 1),
                                       InitializeTouchInjection=lambda a, b: 1)
        inj.down(100, 200)
        check("touch coordinates are converted to virtual-desktop pixels (+monitor origin)", fu.calls[-1][1:] == (2020, 200), fu.calls)
        inj.up(force=True)
        g["SCREEN_X0"], g["SCREEN_Y0"], g["SCREEN_W"], g["SCREEN_H"] = saved["SCREEN_X0"], saved["SCREEN_Y0"], saved["SCREEN_W"], saved["SCREEN_H"]
        g["CAL_FILE"] = os.path.join(tmp, "cal.json")
        S1 = Settings()
        S1.monitor = 2
        S1.save()
        S2 = Settings()
        S2.load()
        check("the monitor choice is remembered in the settings file; an old file without it still loads", S2.monitor == 2)
        json.dump({"camera": 1, "sens": 1.4}, open(g["CAL_FILE"], "w"))
        S3 = Settings()
        S3.load()
        check("... settings files from stage 2 keep working", S3.monitor is None and S3.camera == 1 and S3.sens == 1.4)

        # ------------------------------------------------------------------ touch injector
        print("--- touch injector hardening (fake Windows)")

        def mkinj(ok=True):
            fk = types.SimpleNamespace(calls=[], inits=0, ok=ok)

            def inject(n, ref):
                c = ref._obj
                fk.calls.append(c.pointerInfo.pointerFlags)
                return 1 if fk.ok else 0

            def init(a, b):
                fk.inits += 1
                return 1
            i = TouchInjector()
            i.available, i._tried = True, True
            i._u = types.SimpleNamespace(InjectTouchInput=inject, InitializeTouchInjection=init)
            return i, fk

        D_, U_ = TouchInjector.F_DOWN, TouchInjector.F_UP
        inj, fk = mkinj()
        threading.Thread(target=inj._loop, daemon=True).start()
        inj.down(300, 300)
        inj.up()
        d1 = bool(inj.contact)
        time.sleep(0.2)
        check("a tap released at once is kept down for TOUCH_MIN_HOLD, then lifted by the injector thread",
              d1 and not inj.contact and fk.calls[0] & D_ and fk.calls[-1] & U_ and any(c & TouchInjector.F_UPDATE for c in fk.calls[1:-1]), fk.calls)
        n0 = len(fk.calls)
        inj.down(300, 300)
        inj.up(force=True)
        check("force=True lifts at once (safety paths)", not inj.contact and fk.calls[-1] & U_ and len(fk.calls) == n0 + 2)
        inj.down(300, 300)
        inj.up()
        okd = inj.down(310, 310)
        check("a new tap right after a deferred one first finishes the old one (UP, then DOWN)", okd and fk.calls[-2] & U_ and fk.calls[-1] & D_ and inj.contact)
        inj.up(force=True)
        inj.down(300, 300)
        second = inj.down(310, 310)
        check("down() refuses while a real touch is held (and sends nothing)", second is False and inj.busy)
        inj.up(force=True)
        g["TOUCH_DEADMAN"] = 0.25
        inj.down(300, 300)
        time.sleep(0.12)
        inj.heartbeat()
        time.sleep(0.2)
        alive = inj.contact
        time.sleep(0.35)
        check("DEAD-MAN: a heartbeat keeps a held touch alive; when the main loop stops it is lifted by itself",
              alive and not inj.contact and inj.deadman_hits == 1, (alive, inj.contact, inj.deadman_hits))
        g["TOUCH_DEADMAN"] = saved["TOUCH_DEADMAN"]
        inj.running = False
        inj2, fk2 = mkinj(ok=False)
        r_ = [inj2.down(1, 1) for _ in range(4)]
        check("failed injection: down() returns False (so the caller may use the mouse) and touch is re-initialised after 3 failures",
              r_ == [False] * 4 and fk2.inits == 1 and not inj2.contact, (r_, fk2.inits))
        inj3, fk3 = mkinj()
        threading.Thread(target=inj3._loop, daemon=True).start()
        inj3.long_press(50, 50, 0.3)
        inj3.up()
        time.sleep(0.12)
        still_down = inj3.contact
        time.sleep(0.4)
        check("up() does not cut a press-and-hold short; it ends by itself", still_down and not inj3.contact and fk3.calls[-1] & U_)
        inj3.running = False

        # ------------------------------------------------------------------ keyboard close / toggle
        print("--- on-screen keyboard open / close")

        class FProc:
            def __init__(self): self.alive = True
            def poll(self): return None if self.alive else 0
            def terminate(self): self.alive = False

        class Kb(KeyboardLauncher):
            def __init__(self, windows=None):
                super().__init__("osk")
                self.u = None
                self.windows, self.posted, self.spawned, self.iconic, self.restored = dict(windows or {}), [], [], False, 0

            def _window(self, cls): return self.windows.get(cls, 0)
            def _visible(self, h): return True
            def _iconic(self, h): return self.iconic
            def _restore(self, h): self.restored += 1
            def _post(self, h, msg, w=0, l=0): self.posted.append((h, msg, w))
            def _exists(self, p): return True
            def _spawn(self, p): self.spawned.append(p); return FProc()

        k = Kb()
        check("toggle on a closed keyboard opens it", k.toggle()[0] == "opened" and len(k.spawned) == 1)
        k = Kb({KeyboardLauncher.OSK_CLASS: 9})
        check("toggle on an open keyboard closes it with a window message (no process killing)", k.toggle()[0] == "closed" and k.posted == [(9, 0x10, 0)])
        k.iconic = True
        k.posted.clear()
        check("a minimised keyboard is restored instead of closed", k.toggle()[0] != "closed" and not k.posted and k.restored == 1)
        k = Kb({KeyboardLauncher.TOUCH_CLASS: 4})
        check("the touch keyboard is closed with SC_CLOSE", k.close()[0] == "closed" and k.posted == [(4, 0x0112, 0xF060)])
        check("close() when nothing is open says so", Kb().close()[0] == "not_open")
        k = Kb()
        k.open()
        check("a keyboard that is still starting (no window yet) is closed via its process", k.close()[0] == "closed")
        check("the stage 2 open() behaviour is unchanged (already open -> 'already')", Kb({KeyboardLauncher.OSK_CLASS: 9}).open()[0] == "already")

        # ------------------------------------------------------------------ track leniency
        print("--- drag survives tracker flicker")
        S_ = Settings()
        pinch_h, open_h = hand("pinch"), hand("open")

        def flick(extra):
            t = Track()
            for _ in range(5):
                t.update(pinch_h, S_)
            t.leave_extra = extra
            for _ in range(2):
                t.update(open_h, S_)
            t.update(pinch_h, S_)
            return t.mode
        check("two bad frames in the middle of a pinch: without leniency the pinch (and the drag) is dropped", flick(0) != "PINCH")
        check("... with the drag leniency (PINCH_DRAG_RELEASE_EXTRA) it stays", flick(PINCH_DRAG_RELEASE_EXTRA) == "PINCH")
        t = Track()
        for _ in range(5):
            t.update(pinch_h, S_)
        t.leave_extra = PINCH_DRAG_RELEASE_EXTRA
        n = 0
        while t.mode == "PINCH" and n < 20:
            t.update(open_h, S_)
            n += 1
        check("a real release is still recognised (within %d frames)" % (CONFIRM_FRAMES + PINCH_DRAG_RELEASE_EXTRA), n == CONFIRM_FRAMES + PINCH_DRAG_RELEASE_EXTRA, n)

        # ------------------------------------------------------------------ hygiene / cost
        print("--- cost and hygiene")
        text = open(__file__, encoding="utf-8").read()
        new = text[text.index("# ====================== Stage 3: command gestures (recognition only)"):text.index("# ====================== Hand selection")]
        check("the new modules start no threads and never use a shell", not any(x in new for x in ("threading.Thread", "shell=True", "os.system", "subprocess.run", "check_output", "communicate", ".wait(")))
        check("the new modules add no GUI framework or new dependency", not any(x in new for x in ("import tkinter", "import psutil", "import keyboard", "import win32", "import pynput")))
        hp = hand("three")
        cg = CommandGestures()
        t0 = time.perf_counter()
        for i in range(20000):
            pose = command_pose(hp, PS)
            cg.update(100.0 + i / 30.0, pose, (hp[9][0], hp[9][1]), 128.0)
        per = (time.perf_counter() - t0) / 20000
        t1 = time.perf_counter()
        for i in range(20000):
            command_gate(True, True, "PINCH", "PINCH", False, False, False, False, "NO HAND", None)
            cg.update(100.0 + i / 30.0, None)
        per_idle = (time.perf_counter() - t1) / 20000
        check("added work per frame while a hand is in CURSOR mode is under 250 us (about %.0f us)" % (per * 1e6), per < 250e-6)
        check("... and under 10 us in every other gesture (about %.1f us)" % (per_idle * 1e6), per_idle < 10e-6)

        # ------------------------------------------------------------------ the real main loop
        print("--- the REAL main loop, scripted camera (no Windows, no camera)")
        loop_integration(check, hand, tmp)
        print("--- the same loop with Windows REFUSING touch injection (hybrid mouse fallback)")
        loop_integration(check, hand, tmp, "fallback")
    finally:
        for k_, v_ in saved.items():
            g[k_] = v_
        g["time"] = time
    print("\nSTAGE 3: ALL CHECKS PASSED" if not fails else "\nSTAGE 3: %d CHECK(S) FAILED: %s" % (len(fails), ", ".join(fails)))
    return not fails


def loop_integration(check, hand, tmp, mode="main"):
    """Runs main() for real against a scripted camera and hand tracker, with a fake clock (30 fps), fake touch injector, fake
    Windows. Verifies the whole chain: tracker -> classifier -> gesture engine -> Action Manager -> injection, plus the
    safety paths (tracking loss while touching, emergency stop and its latch, thumbs vs sleep)."""
    import types
    import sys as _sys
    g = globals()
    names = ("Camera", "CursorGlider", "TouchInjector", "Hotkeys", "Power", "ActionManager", "CAL_FILE", "time")
    saved = {k: g[k] for k in names}
    saved_hands, saved_inject, saved_argv = mp_hands.Hands, KeySender._inject, _sys.argv
    saved_ws = {k: getattr(WinSystem, k) for k in ("_fg", "_class", "_pid", "_exe", "_style", "_zoomed", "_post")}
    cap, keys, posted, mouse = {}, [], [], []
    T0 = 5000.0
    saved_mouse = {k: getattr(pyautogui, k) for k in ("moveTo", "mouseDown", "mouseUp", "rightClick")}
    pyautogui.moveTo = lambda x, y, *a, **k: mouse.append(("move", x, y))      # never touch the real mouse in a test
    pyautogui.mouseDown = lambda *a, **k: mouse.append(("down",))
    pyautogui.mouseUp = lambda *a, **k: mouse.append(("up",))
    pyautogui.rightClick = lambda *a, **k: mouse.append(("rclick",))

    class FT:
        t = T0

        def time(self): return FT.t
        perf_counter = time

        def sleep(self, s): FT.t += 1.0 / 30.0

    class FakeCam:
        def __init__(self, *a, **k): self.index, self.n = 0, 1
        def alive(self): return True
        def read(self, last_n): return np.zeros((720, 1280, 3), np.uint8), last_n + 1
        def restart(self): pass
        def release(self): pass

    class FakeGlider:
        def __init__(self, x, y): self.x, self.y, self.tx, self.ty, self.enabled, self.failsafe, self._sent = float(x), float(y), float(x), float(y), False, False, (int(x), int(y))
        def set_target(self, x, y): self.tx, self.ty = x, y
        def jump(self, x, y): self.x = self.tx = float(x); self.y = self.ty = float(y); self._sent = (int(x), int(y))
        def snap(self): pass
        def stop(self): pass

    class FakeTouch:
        def __init__(self):
            self.available, self.contact, self.deferred, self.error = True, False, False, ""
            self.x = self.y = 0.0
            self.events, self.targets = [], []
            cap["touch"] = self

        @property
        def busy(self): return self.contact
        def init(self): return True
        def heartbeat(self): pass
        def set_target(self, x, y): self.targets.append((FT.t, x, y)); self.x, self.y = x, y
        def jump(self, x, y): self.x, self.y = x, y
        def down(self, x, y):
            if self.contact:
                return False
            if mode == "fallback":
                self.events.append(("down_failed", FT.t))                       # Windows refuses the injection
                return False
            self.contact = True
            self.events.append(("down", FT.t))
            return True
        def long_press(self, x, y, s): return self.down(x, y)
        def up(self, force=False):
            if self.contact:
                self.contact = False
                self.events.append(("up_forced" if force else "up", FT.t))
        def stop(self): self.up(True)

    class SpyPower(Power):
        def __init__(self, *a, **k): super().__init__(*a, **k); cap["power"] = self

    class SpyActions(ActionManager):
        def __init__(self, *a, **k): super().__init__(*a, **k); cap["actions"] = self

    # --- the scripted scene: (name, seconds, hands(t) -> [pts lists]) ---
    def H(kind, dx=0.0, dy=0.0):
        return [hand(kind, dx, dy)]

    def sw(kind, dx, t0, dur):
        return lambda t: H(kind, dx * min(1.0, max(0.0, (t - t0) / dur)))
    scene = [
        ("start", 0.5, lambda t: H("open")),
        ("move", 1.0, lambda t: H("open", 60 * t)),
        ("idle", 0.4, lambda t: H("open", 60)),
        ("pinch", 0.5, lambda t: H("pinch", 60)),
        ("release", 0.5, lambda t: H("open", 60)),
        ("calm", 0.4, lambda t: H("open", 60)),
        ("three_swipe", 2.0, sw("three", -240, 0.6, 0.3)),
        ("calm2", 0.8, lambda t: H("open")),
        ("three_hold", 2.4, lambda t: H("three")),
        ("calm3", 0.8, lambda t: H("open")),
        ("horns1", 2.2, lambda t: H("horns")),
        ("gap", 0.6, lambda t: H("open")),
        ("horns2", 2.2, lambda t: H("horns")),
        ("calm4", 0.8, lambda t: H("open")),
        ("thumbs", 4.0, lambda t: H("thumbup")),
        ("calm5", 0.8, lambda t: H("open")),
        ("lossdown", 0.5, lambda t: H("pinch")),
        ("loss", 0.6, lambda t: []),
        ("calm6", 0.8, lambda t: H("open")),
        ("estop", 3.0, lambda t: [hand("open", -250), hand("open", 250)]),
        ("latched", 2.0, lambda t: H("open")),
        ("empty", 4.0, lambda t: []),
        ("rewake", 1.5, lambda t: H("open")),
    ]
    if mode == "fallback":
        scene = [
            ("start", 0.5, lambda t: H("open")),
            ("tap", 0.5, lambda t: H("pinch")),
            ("calm", 0.6, lambda t: H("open")),
            ("drag", 1.2, lambda t: H("pinch", 120 * t)),
            ("calm2", 0.8, lambda t: H("open")),
            ("lossdown", 0.5, lambda t: H("pinch")),
            ("loss", 0.6, lambda t: []),
            ("tail", 0.6, lambda t: H("open")),
        ]
    starts, acc = {}, 0.0
    for nm, dur, fn in scene:
        starts[nm] = (acc, acc + dur, fn)
        acc += dur
    TOTAL = acc + 0.3
    marks = {}
    order_names = [n for n, _, _ in scene] + ["end"]

    def snapshot():
        a, p, tc = cap.get("actions"), cap.get("power"), cap.get("touch")
        return {"keys": len(keys), "posted": len(posted), "tev": len(tc.events) if tc else 0, "tgt": len(tc.targets) if tc else 0,
                "estop": a.estopped if a else None, "awake": p.awake if p else None, "pending": (a.pending or {}).get("action") if a else None}

    cur = {"name": None}

    def landmarks(pts):
        lm = [types.SimpleNamespace(x=p[0] / 1280.0, y=p[1] / 720.0, z=0.0) for p in pts]
        return types.SimpleNamespace(landmark=lm)

    class FakeHands:
        def __init__(self, *a, **k): pass

        def process(self, img):
            t = FT.t - T0
            fn = None
            for nm, (a, b, f) in starts.items():
                if a <= t < b:
                    if cur["name"] != nm:
                        cur["name"] = nm
                        marks[nm] = snapshot()
                    fn = f
                    local = t - a
                    break
            hands_ = fn(local) if fn else []
            if not hands_:
                return types.SimpleNamespace(multi_hand_landmarks=None, multi_handedness=None)
            return types.SimpleNamespace(multi_hand_landmarks=[landmarks(h) for h in hands_],
                                         multi_handedness=[types.SimpleNamespace(classification=[types.SimpleNamespace(label="Right")]) for _ in hands_])

        def close(self): pass

    class FakeHot:
        def __init__(self, b): pass
        def poll(self): return ["quit"] if FT.t - T0 > TOTAL else []

    def fake_inject(self, events, vks):
        keys.append((tuple(vks), len(events) // (2 * len(vks))))
        return True, ""

    calfile = os.path.join(tmp, "loopcal.json")
    json.dump({"camera": 0, "sens": 1.0, "pinch_on": 0.30, "pinch_off": 0.42, "zone_x": [0.2, 0.8], "zone_y": [0.15, 0.7], "owner_palm": 0.1,
               "tzone_x": [0.40, 0.60], "tzone_y": [0.40, 0.55], "relax_cal": True}, open(calfile, "w"))
    err = None
    try:
        g.update(Camera=FakeCam, CursorGlider=FakeGlider, TouchInjector=FakeTouch, Hotkeys=FakeHot, Power=SpyPower,
                 ActionManager=SpyActions, CAL_FILE=calfile, time=FT())
        mp_hands.Hands = FakeHands
        KeySender._inject = fake_inject
        WinSystem._fg = lambda self: 77
        WinSystem._class = lambda self, h: "Notepad"
        WinSystem._pid = lambda self, h: 4242
        WinSystem._exe = lambda self, p: "notepad.exe"
        WinSystem._style = lambda self, h: 0xFFFFFFFF
        WinSystem._zoomed = lambda self, h: False
        WinSystem._post = lambda self, h, m, w=0, l=0: posted.append((h, m))
        _sys.argv = ["jarvis", "--camera", "0", "--awake", "--no-preview", "--no-halo", "--no-sound", "--gesture-file", os.path.join(tmp, "nope.json")]
        try:
            main()
        except Exception as e:
            err = e
            import traceback
            traceback.print_exc()
    finally:
        g.update(saved)
        mp_hands.Hands, KeySender._inject, _sys.argv = saved_hands, saved_inject, saved_argv
        for k, v in saved_mouse.items():
            setattr(pyautogui, k, v)
        for k, v in saved_ws.items():
            setattr(WinSystem, k, v)
    marks["end"] = snapshot() if cap else {}
    if os.environ.get("JARVIS_TEST_TRACE"):
        print("   trace keys:", keys)
        print("   trace posted:", posted)
        print("   trace touch events:", [(e[0], round(e[1] - T0, 2)) for e in cap["touch"].events] if cap else None)
        for nm in order_names:
            print("   mark %-12s %s" % (nm, marks.get(nm)))
    check("main() runs the whole scripted session without an exception", err is None, err)
    if err is not None or not cap:
        return False
    if mode == "fallback":
        tc = cap["touch"]
        te = [e[0] for e in tc.events]
        downs, ups = mouse.count(("down",)), mouse.count(("up",))
        moves_in_drag = [m_ for m_ in mouse if m_[0] == "move"]
        check("touch injection refused: the press goes to the real mouse instead (3 presses: tap, drag, tracking-lost one)", downs == 3 and ups == 3, mouse[:12])
        check("only ONE touch attempt was made; the next presses went straight to the mouse (no repeated failing calls)", te.count("down_failed") == 1 and "down" not in te, te)
        check("never touch AND mouse for one press: no touch contact was ever created", not tc.contact and "up" not in te)
        check("a mouse-backed drag moves the real cursor with the finger", len(moves_in_drag) >= 10 and abs(moves_in_drag[-1][1] - moves_in_drag[0][1]) > 40, len(moves_in_drag))
        check("tracking lost during a mouse press releases the mouse button (nothing left held)", mouse[-1] == ("up",) or mouse.count(("down",)) == mouse.count(("up",)), mouse[-4:])
        return True
    order = [n for n, _, _ in scene] + ["end"]

    def delta(name, key):
        nxt = order[order.index(name) + 1]
        return marks[nxt][key] - marks[name][key]

    def seen(name):
        return name in marks and order[order.index(name) + 1] in marks
    tc = cap["touch"]
    check("pinch -> exactly one native touch DOWN, release -> one UP (a tap)",
          [e[0] for e in tc.events[:2]] == ["down", "up"], tc.events[:3])
    moved = [x for x in tc.targets if starts["move"][0] + T0 <= x[0] < starts["idle"][0] + T0]
    check("an open hand moving moves the virtual finger", len(moved) > 5 and abs(moved[-1][1] - moved[0][1]) > 20, len(moved))
    check("THREE + swipe left sends Win+Ctrl+Left exactly once", [k_ for k_ in keys if k_[0] == (0x5B, 0x11, 0x25)] == [((0x5B, 0x11, 0x25), 1)] and delta("three_swipe", "keys") == 1,
          keys)
    ts, te = T0 + starts["three_swipe"][0] + 0.45, T0 + starts["calm2"][0]
    check("... and the pointer did not follow the hand during the pose (no virtual-finger movement while it was held)",
          not [x for x in tc.targets if ts <= x[0] < te], [x for x in tc.targets if ts <= x[0] < te][:3])
    check("THREE held still takes a screenshot (Win+PrtScn) once", delta("three_hold", "keys") == 1 and ((0x5B, 0x2C), 1) in keys)
    check("HORNS held: first the window is NOT closed, it asks for confirmation", delta("horns1", "posted") == 0 and marks["gap"]["pending"] == "window.close", marks["gap"])
    check("... the same gesture again closes it (WM_CLOSE to the focused window, once)", delta("horns2", "posted") == 1 and posted == [(77, 0x10)], posted)
    n_vol = len([k_ for k_ in keys if k_[0] == (0xAF,)])
    check("thumb up held 4 s: volume up repeats (%d steps) and JARVIS stays awake" % n_vol, 3 <= n_vol <= 9 and marks["calm5"]["awake"] is True, n_vol)
    ev_names = [e[0] for e in tc.events]
    check("touch events are always paired (every DOWN has an UP; nothing left held)", ev_names.count("down") == (ev_names.count("up") + ev_names.count("up_forced")) and not tc.contact, ev_names)
    check("tracking lost in the middle of a press: the touch is lifted by the forced safety release", "up_forced" in ev_names, ev_names)
    check("two open palms held: EMERGENCY STOP (asleep + latched)", marks["latched"]["estop"] is True and marks["latched"]["awake"] is False, marks["latched"])
    check("... open palm while latched does NOT wake it", marks["empty"]["estop"] is True and marks["empty"]["awake"] is False, marks["empty"])
    check("... hands away for a while lift the latch, then a held palm wakes it again", marks["end"]["estop"] is False and marks["end"]["awake"] is True, marks["end"])
    check("with working touch injection NO mouse event is ever sent (touch and mouse never double up)", mouse == [], mouse[:5])
    check("nothing was sent to Windows while stopped", delta("estop", "keys") == 0 and delta("latched", "keys") == 0 and delta("empty", "keys") == 0)
    return True
# <<< stage3 tests
def main():
    args = parse_args()
    if args.selftest:
        ok_old = selftest()
        ok_new = selftest_stage3()
        raise SystemExit(0 if (ok_old and ok_new) else 1)
    gesture_path = args.gesture_file or GESTURE_FILE
    if args.init_gestures:
        if os.path.exists(gesture_path):
            print("%s already exists: not overwriting it. Delete or rename it first." % gesture_path)
        else:
            with open(gesture_path, "w", encoding="utf-8") as f:
                json.dump(Bindings().to_dict(), f, indent=2)
            print("Wrote %s - edit it, then press Ctrl+Alt+R in JARVIS (or restart)." % gesture_path)
        return
    S = Settings()
    S.load()
    if args.list_cameras:
        found = probe_cameras()
        print("Cameras found:", found if found else "none")
        return
    mon_spec, mon_desc = select_monitor(args.monitor or S.monitor or MONITOR)      # before any motion object exists
    print("Controlling", mon_desc)

    cam_index, cams = choose_camera(args.camera, S)
    dominant = DOMINANT
    cam = Camera(cam_index, WIDTH, HEIGHT)
    hands = mp_hands.Hands(max_num_hands=MAX_HANDS_DETECTED, model_complexity=MODEL_COMPLEXITY,
                           min_detection_confidence=0.6, min_tracking_confidence=0.6)
    hot = Hotkeys(HOTKEYS)
    cal = Calibrator()
    sound = Sound(not args.no_sound)
    kb_gesture, kb_launcher = KeyboardGesture(), KeyboardLauncher()
    # Stage 3: gesture recognition -> Action Manager -> injection / Windows / app actions
    actions = ActionManager(keyboard=kb_launcher)
    for w_ in actions.reload(gesture_path):
        print("Gesture file:", w_)
    if os.path.exists(gesture_path):
        print("Gestures loaded from", gesture_path)
    cmd = CommandGestures(CmdParams.from_dict(actions.bindings.sensitivity))
    estop_g = KeyboardGesture(hold=ESTOP_HOLD, cooldown=ESTOP_COOLDOWN, release=0.5, grace=0.25, still=1.2,
                              stability=0.85, hint_after=0.5)
    router = PressRouter(actions.win)
    halo = Halo(not args.no_halo)
    motion = RelativeMotion()
    history = History()
    power = Power()
    glider = CursorGlider(*cursor_local())
    cur_x, cur_y = float(glider.x), float(glider.y)

    mouse_down = False
    press_backend = None               # "touch" | "mouse": which injector the current press went to (never both)
    cmd_hold = False
    cmd_pose = None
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
    atexit.register(lambda: inj.up(force=True))       # a touch is never left stuck, even if the program dies in an odd way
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
              ord("p"): "preview", ord("d"): "diag", ord("q"): "quit", 27: "quit", ord("e"): "stop", ord("g"): "profile"}

    def release_mouse():
        """Lifts EVERYTHING we hold (safety path: sleep, tracking lost, camera lost, mode change, quit, emergency stop)."""
        nonlocal mouse_down, scroll_touching, press_backend
        if press_backend == "mouse" or (mouse_down and not touch_mode):
            pyautogui.mouseUp()
        press_backend = None
        mouse_down = False
        if touch_mode:
            inj.up(force=True)           # lifts any touch we are holding (tap, drag, swipe, press-and-hold) at once
        scroll_touching = False

    def press_start(x, y, now_):
        """Start a press at the finger: native touch, or (hybrid fallback) one real mouse press. Never both."""
        nonlocal press_backend
        warn = router.elevation_warning(x, y, now_)
        if warn:
            set_status(warn, 6.0)
        if inj.busy:
            return False                                         # a press-and-hold is still running: do not double up
        if router.route(x, y, now_) == "touch":
            if inj.down(x, y):
                press_backend = "touch"
                return True
            router.touch_failed(now_)
            if not MOUSE_FALLBACK:
                return False
            set_status("Touch injection failed - using the mouse for a while (%s)" % (inj.error or "unknown error"), 4.0)
        pyautogui.moveTo(int(x) + SCREEN_X0, int(y) + SCREEN_Y0, _pause=False)
        pyautogui.mouseDown()
        press_backend = "mouse"
        return True

    def right_click(x, y, now_):
        """Right-click at the finger. Returns how long the halo should flash (0 = nothing was sent)."""
        if inj.busy:
            return 0.0
        if RIGHT_CLICK_METHOD != "mouse" and router.route(x, y, now_) == "touch":
            if inj.long_press(x, y, TOUCH_LONG_PRESS):           # press-and-hold = context menu
                return TOUCH_LONG_PRESS
            router.touch_failed(now_)
            if not MOUSE_FALLBACK:
                return 0.0
        pyautogui.moveTo(int(x) + SCREEN_X0, int(y) + SCREEN_Y0, _pause=False)
        pyautogui.rightClick()
        return 0.28

    def on_estop():
        release_mouse()
        sleep_now()
        set_status("EMERGENCY STOP - everything released. Lower your hands, then hold an open palm to wake.", 8.0)
        sound.play("error")
    actions.on_estop = on_estop

    def set_status(msg, seconds=5.0):
        nonlocal status_msg, status_until
        status_msg, status_until = msg, time.time() + seconds

    def wake_now():
        nonlocal cur_x, cur_y, scroll_ref, scroll_acc, last_wrist, was_active
        power.set(True, time.time())
        glider.jump(*cursor_local())
        cur_x, cur_y = float(glider.x), float(glider.y)
        motion.reset()
        history.clear()
        D.reset()
        M.reset()
        cmd.update(time.time(), None)
        actions.reset_profile()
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
        cmd._reset()
        actions.reset_profile()
        scroll_ref, scroll_acc, last_wrist, was_active = None, 0.0, None, False
        halo.set("off")
        sound.play("sleep")
        set_status("ASLEEP - hold an open palm to wake", 3.0)

    def do_action(name):
        nonlocal dominant, quit_flag, show_preview, cams, touch_mode, diag_on, mon_spec, cur_x, cur_y
        if name == "quit":
            quit_flag = True
        elif name == "toggle":
            if power.awake:
                sleep_now()
            else:
                actions.resume()                 # the hotkey is the deliberate way to lift an emergency stop
                wake_now()
        elif name == "stop":
            actions.emergency_stop("hotkey")
        elif name == "profile":
            actions.execute("profile.next", source="hotkey")
        elif name == "reload":
            warns = actions.reload(gesture_path)
            cmd.p = CmdParams.from_dict(actions.bindings.sensitivity)
            for w_ in warns:
                print("Gesture file:", w_)
            set_status("Gestures reloaded" + (" (%d warning(s), see console)" % len(warns) if warns else ""), 4.0)
        elif name == "monitor":
            mons = list_monitors()
            release_mouse()
            mon_spec, desc = select_monitor(next_monitor_spec(mon_spec, len(mons)), mons)
            S.monitor = mon_spec
            S.save()
            motion.reset()
            R.set_pos(SCREEN_W / 2.0, SCREEN_H / 2.0)
            inj.jump(SCREEN_W / 2.0, SCREEN_H / 2.0)
            history.clear()
            D.reset()
            M.reset()
            glider.jump(*cursor_local())
            cur_x, cur_y = float(glider.x), float(glider.y)
            set_status("SCREEN: " + desc, 4.0)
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

    try:
        while True:
            wait = 1 if (power.awake or cal.active) else 8
            frame, last_n = cam.read(last_n)
            now = time.time()
            inj.heartbeat()                                  # dead-man: tells the injector thread this loop is still alive
            actions.tick(now, now - seen_hand_t < 1.0)
            for kind_, text_ in actions.drain():
                set_status(text_, 4.0 if kind_ in ("confirm", "error") else 2.5)
                sound.play({"ok": "action", "confirm": "confirm", "error": "error"}.get(kind_, ""))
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
                    res = hands.process(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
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
                        if power.feed(now, None if actions.estopped else best) == "wake":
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

                        # ---------- Emergency stop: both palms open, held ----------
                        if ESTOP_GESTURE and not cal.active and power.awake:
                            if len(chosen) >= 2 and is_open_palm(chosen[0]["pts"]) and is_open_palm(chosen[1]["pts"]):
                                ha, hb = chosen[0], chosen[1]
                                mid = ((ha["pts"][9][0] + hb["pts"][9][0]) / 2, (ha["pts"][9][1] + hb["pts"][9][1]) / 2)
                                es_ev = estop_g.update(now, True, mid, (ha["palm"] + hb["palm"]) / 2)
                            else:
                                es_ev = estop_g.update(now, False)
                            if es_ev == "hint":
                                set_status("EMERGENCY STOP: keep both palms up...", 1.0)
                            elif es_ev == "fire":
                                actions.emergency_stop("gesture")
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
                        D.leave_extra = PINCH_DRAG_RELEASE_EXTRA if (mouse_down and not locked) else 0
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
                            glider.jump(*cursor_local())
                            cur_x, cur_y = float(glider.x), float(glider.y)
                            motion.reset()
                            history.clear()
                        glider.enabled = active and not touch_mode
                        frozen = (M.mode == "PAUSED")
                        if was_active and not active:
                            release_mouse()
                            scroll_ref = None

                        # ---------- Keyboard gesture: hold the pose to open the on-screen keyboard ----------
                        if KEYBOARD_GESTURE:
                            if keyboard_gate(active, dom is not None, D.mode, D.cand, mouse_down, scroll_touching,
                                             inj.contact, frozen, M.cand):
                                kb_pts = dom["pts"]
                                kb_ev = kb_gesture.update(now, keyboard_pose(kb_pts, S), kb_pts[9], dom["palm"])
                            else:
                                kb_ev = kb_gesture.update(now, False)
                            if kb_ev == "hint":
                                set_status("KEYBOARD: hold still...", 1.0)
                            elif kb_ev == "fire":
                                actions.on_gesture("shaka.hold")       # default: keyboard.toggle (the Action Manager reports the result)

                        # ---------- Command gestures: pose + swipe / hold -> Action Manager ----------
                        cmd_pose, cmd_hold = None, False
                        if COMMAND_GESTURES:
                            if dom is not None and active and D.mode in ("CURSOR", "PAUSED"):
                                cmd_pose = command_pose(dom["pts"], S, not (KEYBOARD_GESTURE and KEYBOARD_POSE == "ily"))
                            if cmd_pose and command_gate(active, True, D.mode, D.cand, mouse_down, scroll_touching,
                                                         inj.contact, frozen, M.cand, cmd_pose):
                                c_ev = cmd.update(now, cmd_pose, (dom["pts"][9][0], dom["pts"][9][1]), dom["palm"])
                            else:
                                c_ev = cmd.update(now, None)
                            cmd_hold = cmd.holding(now)                # the pointer stays put while a command pose is stable
                            if c_ev is not None:
                                if c_ev[0] == "ready":
                                    set_status("%s ready: swipe, or hold still" % c_ev[1].upper(), 1.5)
                                elif c_ev[0] == "hint":
                                    set_status("keep holding: " + actions.describe_gesture(c_ev[1]), 1.0)
                                else:
                                    actions.on_gesture(c_ev[1], repeat=c_ev[2])

                        # ---------- Physical mouse moved? Re-sync to it instead of fighting it ----------
                        if active and was_active and not mouse_down and takeover_on and not touch_mode:
                            p = cursor_local()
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
                                    move = D.mode == "CURSOR" and D.cand not in PINCH_MODES and not frozen and not cmd_hold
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
                                    move_ok = D.cand not in PINCH_MODES and not frozen and not cmd_hold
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
                            if mouse_down and press_backend == "touch" and not inj.contact:
                                mouse_down, press_backend = False, None          # the injector lifted it (failure / dead-man): forget it
                            if scroll_touching and not inj.contact:
                                scroll_touching = False
                            if d_lost:
                                release_mouse()
                                motion.reset()
                                scroll_ref, scroll_anchor, last_wrist = None, None, None
                            if d_old is not None:
                                scroll_ref, scroll_acc = None, 0.0
                                scroll_anchor = None
                                if d_old == "PINCH" and mouse_down:              # leaving the pinch = lift the finger
                                    if press_backend == "mouse":
                                        pyautogui.mouseUp()
                                    else:
                                        inj.up()                                 # a plain tap is held TOUCH_MIN_HOLD first
                                    press_backend = None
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
                                        if press_start(pos[0], pos[1], now):
                                            mouse_down, locked, press_pos = True, True, pos
                                            press_raw = motion.abs.raw
                                            R.set_pos(pos[0], pos[1])
                                            lock_dx = lock_dy = 0.0
                                            last_tap = (now, pos[0], pos[1])
                                            halo.flash("tap")
                                            if CLICK_SOUND:
                                                sound.play("click")
                                    else:
                                        secs_ = right_click(pos[0], pos[1], now)                 # press-and-hold (or mouse) = context menu
                                        if secs_:
                                            halo.flash("rclick", secs_)

                            if m_old is not None and M.mode in PINCH_MODES and active and px is not None:
                                secs_ = right_click(px, py, now)                                 # optional 2nd hand: right-click
                                if secs_:
                                    halo.flash("rclick", secs_)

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
                                        if press_backend == "mouse" and mouse_down:              # mouse-backed drag: the cursor follows
                                            pyautogui.moveTo(int(inj.x) + SCREEN_X0, int(inj.y) + SCREEN_Y0, _pause=False)
                                elif D.mode == "CURSOR":
                                    if D.cand not in PINCH_MODES and not frozen and not cmd_hold:
                                        inj.set_target(px, py)                                   # hover
                                elif D.mode == "RPINCH" and not inj.contact:
                                    inj.set_target(px, py)
                                history.add(now, px, py)

                        was_active = active

                        # ---------- Cursor halo (feedback where your eyes are) ----------
                        halo.set_pos((inj.x + SCREEN_X0, inj.y + SCREEN_Y0) if touch_mode else None)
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
                                draw_skeleton(frame, dom["pts"], DOM_COL[D.mode],
                                              D.mode + ((" / " + cmd_pose.upper() + (" READY" if cmd.ready else "")) if cmd_pose else ""),
                                              CURSOR_POINTS)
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
                                     (("RELAX TOUCH" if relax else "AIR TOUCH") if touch_mode else "CURSOR MODE")
                                     + "  |  profile: " + actions.profile + ("  |  STOPPED" if actions.estopped else ""))
                            if cal.active:
                                draw_calibration(frame, cal, now)
                            elif diag_on:
                                draw_diag(frame, R if (touch_mode and relax) else None, S)
                            last_view = frame
                            cv2.imshow(WINDOW, frame)
                            window_open = True

            cam_was_ok = cam_ok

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
        halo.stop()
        glider.stop()
        release_mouse()
        inj.stop()
        hands.close()
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
