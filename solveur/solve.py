#!/usr/bin/env python3
"""Solveur de Sons Drôles : résout les niveaux à l'oreille, comme un joueur.

Le solveur ne lit ni le code ni les fichiers du jeu. Il lance le jeu avec le
pilote audio « disk » de SDL, qui écrit tout ce que le jeu joue dans un tube
nommé lu en direct par le solveur, clique dans la fenêtre avec la souris, et :
  1. écoute la séquence cible jouée au début du niveau ;
  2. clique chaque case (puis la reclique pour annuler) pour entendre son son ;
  3. associe chaque son de la séquence à une case en comparant les enregistrements ;
  4. clique les cases dans cet ordre et vérifie à l'écran que la manche est gagnée.

Windows uniquement (clics et capture via l'API Win32), Python 3 sans dépendance.
Fonctionne avec la version SDL 3 (SDL3.dll) et la version SDL 1.2 (SDL.dll).
Pendant la partie, le curseur de la souris est déplacé par le solveur.

Exemple :
    python solveur/solve.py "C:/.../sons-droles.exe" --levels 1 2 3 4 5
"""
import argparse
import cmath
import ctypes
import ctypes.wintypes as wt
import itertools
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time

VIRTUAL_W, VIRTUAL_H = 840, 680
LEVEL_POS = {1: (200, 210), 2: (620, 210), 3: (200, 480), 4: (620, 480), 5: (420, 345)}
TILE_POS = [(c * 210 + 105, r * 340 + 170) for r in range(2) for c in range(4)]
OUI_BTN, NON_BTN = (280, 375), (560, 375)

SEQUENCE_WAIT = 6.5      # s : 8 sons espacés de 600 ms + marge
PROBE_GAP = 0.8          # s : entre le clic sur une case et son annulation
FINGERPRINT_S = 0.35     # s de son analysées après le début de chaque son
VERBOSE = False


# --------------------------------------------------------------------------
# Win32 : fenêtre, clics, capture
# --------------------------------------------------------------------------
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")

WM_CLOSE = 0x0010
PW_CLIENTONLY, PW_RENDERFULLCONTENT = 0x1, 0x2

EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wt.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
user32.GetWindowDpiAwarenessContext.argtypes = [wt.HWND]
user32.GetWindowDpiAwarenessContext.restype = ctypes.c_void_p
user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p

VK_ESCAPE = 0x1B
VK_MENU, KEYEVENTF_KEYUP = 0x12, 0x2
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x2, 0x4
HWND_TOPMOST = ctypes.c_void_p(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_SHOWWINDOW = 0x1, 0x2, 0x40
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.SetWindowPos.argtypes = [wt.HWND, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.GetForegroundWindow.restype = wt.HWND
user32.mouse_event.argtypes = [wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_void_p]
user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ctypes.c_void_p]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


def find_window(pid, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        found = []

        def cb(hwnd, _):
            p = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value == pid and user32.IsWindowVisible(hwnd):
                r = wt.RECT()
                user32.GetClientRect(hwnd, ctypes.byref(r))
                if r.right > 200 and r.bottom > 200:
                    found.append(hwnd)
            return True

        user32.EnumWindows(EnumWindowsProc(cb), 0)
        if found:
            return found[0]
        time.sleep(0.2)
    raise RuntimeError("fenêtre du jeu introuvable")


class GameWindow:
    """Fenêtre du jeu, pilotée avec la vraie souris (SDL 3 ignore les clics
    simulés par messages Windows). La fenêtre est mise au premier plan et
    au-dessus des autres pendant la partie.

    Toutes les mesures se font dans le mode DPI de la fenêtre (le jeu SDL 3 gère
    le DPI, le jeu SDL 1.2 non) : sinon, avec une mise à l'échelle Windows de
    125 %, les clics tomberaient à côté."""

    def __init__(self, hwnd):
        self.hwnd = hwnd
        user32.SetThreadDpiAwarenessContext(user32.GetWindowDpiAwarenessContext(hwnd))
        self.saved_cursor = wt.POINT()
        user32.GetCursorPos(ctypes.byref(self.saved_cursor))
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
        self.focus()

    def focus(self):
        if user32.GetForegroundWindow() != self.hwnd:
            # Un appui sur Alt autorise SetForegroundWindow depuis un autre processus
            user32.keybd_event(VK_MENU, 0, 0, None)
            user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, None)
            user32.SetForegroundWindow(self.hwnd)
            time.sleep(0.1)

    def restore_cursor(self):
        user32.SetCursorPos(self.saved_cursor.x, self.saved_cursor.y)

    def _client_size(self):
        r = wt.RECT()
        user32.GetClientRect(self.hwnd, ctypes.byref(r))
        return r.right, r.bottom

    def to_client(self, lx, ly):
        """Coordonnées logiques 840x680 -> pixels de la fenêtre (letterbox)."""
        cw, ch = self._client_size()
        s = min(cw / VIRTUAL_W, ch / VIRTUAL_H)
        ox, oy = (cw - VIRTUAL_W * s) / 2, (ch - VIRTUAL_H * s) / 2
        return int(ox + lx * s), int(oy + ly * s)

    def click(self, pos):
        self.focus()
        pt = wt.POINT(*self.to_client(*pos))
        user32.ClientToScreen(self.hwnd, ctypes.byref(pt))
        user32.SetCursorPos(pt.x, pt.y)
        time.sleep(0.05)
        user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, None)
        time.sleep(0.05)
        user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, None)

    def capture(self):
        """Capture de la zone client : (largeur, hauteur, pixels BGRA de haut en bas)."""
        w, h = self._client_size()
        hdc_win = user32.GetDC(self.hwnd)
        hdc = gdi32.CreateCompatibleDC(hdc_win)
        bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        old = gdi32.SelectObject(hdc, hbmp)
        user32.PrintWindow(self.hwnd, hdc, PW_CLIENTONLY | PW_RENDERFULLCONTENT)
        data = ctypes.string_at(bits, w * h * 4)
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc)
        user32.ReleaseDC(self.hwnd, hdc_win)
        return w, h, data

    def pixel(self, shot, pos):
        w, h, data = shot
        x, y = self.to_client(*pos)
        i = (y * w + x) * 4
        b, g, r = data[i], data[i + 1], data[i + 2]
        return r, g, b

    def press_escape(self):
        self.focus()
        user32.keybd_event(VK_ESCAPE, 0x01, 0, None)
        time.sleep(0.05)
        user32.keybd_event(VK_ESCAPE, 0x01, KEYEVENTF_KEYUP, None)

    def close(self):
        user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)


def save_bmp(path, shot):
    w, h, data = shot
    header = struct.pack("<2sIHHI", b"BM", 54 + len(data), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, len(data), 2835, 2835, 0, 0)
    with open(path, "wb") as f:
        f.write(header + info + data)


# --------------------------------------------------------------------------
# Audio : lecture de l'enregistrement, détection des sons, empreintes
# --------------------------------------------------------------------------
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateNamedPipeW.restype = wt.HANDLE
kernel32.CreateNamedPipeW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD,
                                      wt.DWORD, wt.DWORD, ctypes.c_void_p]
kernel32.ConnectNamedPipe.argtypes = [wt.HANDLE, ctypes.c_void_p]
kernel32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD,
                              ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
kernel32.CloseHandle.argtypes = [wt.HANDLE]


class Recording:
    """Flux audio du jeu, reçu par un tube nommé Windows.

    Le pilote « disk » de SDL écrit dans ce tube comme dans un fichier (un vrai
    fichier resterait verrouillé par SDL 3 pendant l'écriture). Toute la sortie
    est gardée en mémoire ; sa longueur sert d'horloge pour repérer chaque clic.
    """
    PIPE_ACCESS_INBOUND = 0x1

    def __init__(self):
        self.pipe_name = r"\\.\pipe\sons-droles-solveur-%d" % os.getpid()
        self.handle = kernel32.CreateNamedPipeW(self.pipe_name, self.PIPE_ACCESS_INBOUND,
                                                0, 1, 0, 1 << 20, 0, None)
        if self.handle in (None, wt.HANDLE(-1).value):
            raise RuntimeError("impossible de créer le tube audio")
        self.data = bytearray()
        self.lock = threading.Lock()
        self.rate, self.channels, self.fmt = 44100, 1, "s16"
        self.bytes_per_frame = 2
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        kernel32.ConnectNamedPipe(self.handle, None)
        buf = ctypes.create_string_buffer(65536)
        n = wt.DWORD()
        while kernel32.ReadFile(self.handle, buf, len(buf), ctypes.byref(n), None) and n.value:
            with self.lock:
                self.data += buf.raw[:n.value]

    def set_format(self, rate, channels, sample_format):
        self.rate, self.channels, self.fmt = rate, channels, sample_format
        self.bytes_per_frame = channels * (2 if sample_format == "s16" else 4)

    def position(self):
        """Position actuelle de l'enregistrement, en trames audio."""
        with self.lock:
            return len(self.data) // self.bytes_per_frame

    def save(self, path):
        with self.lock, open(path, "wb") as f:
            f.write(self.data)

    def read(self, start, count):
        """Échantillons mono (moyenne des canaux) de [start, start + count)."""
        bpf = self.bytes_per_frame
        with self.lock:
            raw = bytes(self.data[start * bpf:(start + count) * bpf])
        n = len(raw) // self.bytes_per_frame
        code = "h" if self.fmt == "s16" else "f"
        vals = struct.unpack("<%d%s" % (n * self.channels, code), raw[:n * self.bytes_per_frame])
        scale = 32768.0 if self.fmt == "s16" else 1.0
        ch = self.channels
        return [sum(vals[i * ch:(i + 1) * ch]) / (ch * scale) for i in range(n)]


def rms_frames(samples, hop):
    out = []
    for i in range(0, len(samples) - hop + 1, hop):
        seg = samples[i:i + hop]
        out.append(math.sqrt(sum(v * v for v in seg) / hop))
    return out


def sound_start(samples, rate, start, end):
    """Début du premier son dans [start, end) : première trame de 5 ms dont
    l'énergie dépasse 20 % du maximum de la fenêtre."""
    hop = max(1, rate // 200)
    start, end = max(0, start), min(len(samples), end)
    env = rms_frames(samples[start:end], hop)
    if not env or max(env) < 1e-3:
        return None
    thr = 0.2 * max(env)
    for i, e in enumerate(env):
        if e > thr:
            return start + i * hop
    return None


def find_sequence(samples, rate, count=8, min_period=0.35, max_period=2.5):
    """Débuts des `count` sons d'une séquence régulière (intervalle fixe).

    Cherche la période et le décalage d'une grille de `count` instants qui
    coïncident le mieux avec des attaques (hausses brusques d'énergie), puis
    recale chaque instant sur le vrai début du son. Plus robuste que de prendre
    les attaques les plus fortes : certains sons ont une deuxième attaque."""
    hop = max(1, rate // 200)                      # trames de 5 ms
    env = rms_frames(samples, hop)
    look = 12                                       # 60 ms en arrière
    flux = [0.0] * len(env)
    for i in range(look, len(env)):
        flux[i] = max(0.0, env[i] - min(env[i - look:i]))
    # max glissant sur ±2 trames : tolère le petit flottement de la cadence
    mf = [max(flux[max(0, i - 2):i + 3]) for i in range(len(flux))]
    n = len(mf)
    best = (0.0, None, None)
    for period in range(int(min_period * 200), int(max_period * 200) + 1, 2):
        last_offset = n - 1 - (count - 1) * period
        for offset in range(0, last_offset):
            score = 0.0
            for k in range(count):
                score += mf[offset + k * period]
            if score > best[0]:
                best = (score, period, offset)
    _, period, offset = best
    if period is None:
        return []
    starts = []
    for k in range(count):
        center = offset + k * period
        # attaque la plus nette près de l'instant de la grille, puis vrai début du son
        lo, hi = max(0, center - 8), min(n, center + 9)
        peak = max(range(lo, hi), key=lambda i: flux[i])
        s = sound_start(samples, rate, (peak - 10) * hop, (peak + period // 2) * hop)
        starts.append(s if s is not None else peak * hop)
    return starts


_FFT_N = 2048
_rev = [int(format(i, "011b")[::-1], 2) for i in range(_FFT_N)]
_tw = [cmath.exp(-2j * math.pi * k / _FFT_N) for k in range(_FFT_N // 2)]
_win = [0.5 - 0.5 * math.cos(2 * math.pi * i / (_FFT_N - 1)) for i in range(_FFT_N)]


def fft_mag2(frame):
    a = [complex(frame[_rev[i]] * _win[_rev[i]]) for i in range(_FFT_N)]
    size = 2
    while size <= _FFT_N:
        half, step = size // 2, _FFT_N // size
        for start in range(0, _FFT_N, size):
            for k in range(half):
                t = _tw[k * step] * a[start + k + half]
                u = a[start + k]
                a[start + k], a[start + k + half] = u + t, u - t
        size *= 2
    return [abs(c) ** 2 for c in a[:_FFT_N // 2]]


def fingerprint(samples, rate, bands=84, parts=3):
    """Énergie par bande (échelle log) dans `parts` tranches successives du son.

    84 bandes de 80 Hz à 10 kHz, soit environ un demi-ton chacune ; le plancher à
    -40 dB sous le pic empêche les bandes presque vides de dominer la comparaison."""
    edges = [80 * (10000 / 80) ** (b / bands) for b in range(bands + 1)]
    bins = [min(_FFT_N // 2 - 1, int(f * _FFT_N / rate)) for f in edges]
    hop = _FFT_N // 2
    frames = [samples[i:i + _FFT_N] for i in range(0, len(samples) - _FFT_N + 1, hop)]
    if not frames:
        frames = [samples + [0.0] * (_FFT_N - len(samples))]
    spectra = [fft_mag2(f) for f in frames]
    energies = []
    per = max(1, math.ceil(len(spectra) / parts))
    for p in range(parts):
        group = spectra[p * per:(p + 1) * per] or spectra[-1:]
        for b in range(bands):
            lo, hi = bins[b], max(bins[b] + 1, bins[b + 1])
            energies.append(sum(sum(s[lo:hi]) for s in group) / len(group))
    floor = max(energies) * 1e-4 + 1e-12
    return [math.log10(e + floor) for e in energies]


def similarity(a, b):
    """Corrélation de Pearson entre deux empreintes (1 = identiques)."""
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    da, db = [x - ma for x in a], [x - mb for x in b]
    den = math.sqrt(sum(x * x for x in da) * sum(x * x for x in db)) or 1.0
    return sum(x * y for x, y in zip(da, db)) / den


def best_assignment(sim):
    """Permutation case <- son de la séquence qui maximise la ressemblance totale."""
    n = len(sim)
    best, best_score = None, -1e9
    for perm in itertools.permutations(range(n)):
        score = sum(sim[i][perm[i]] for i in range(n))
        if score > best_score:
            best, best_score = perm, score
    return best


# --------------------------------------------------------------------------
# Partie
# --------------------------------------------------------------------------
def progression_file():
    return os.path.join(os.environ.get("APPDATA", ""), "FromTheRags", "sons-droles", "log.data")


def launch(exe, rec):
    """Lance le jeu, audio redirigé vers le tube. Renvoie (processus, sortie d'erreur).

    Les réglages du pilote « disk » sont passés pour les deux versions de SDL :
    chacune ne lit que les siens (on ne se fie pas aux DLL présentes dans le
    dossier, qui peut contenir celles d'une autre version)."""
    exe_dir = os.path.dirname(os.path.abspath(exe))
    env = dict(os.environ)
    env["SDL_AUDIO_DRIVER"] = "disk"                    # SDL 3
    env["SDL_AUDIO_DISK_OUTPUT_FILE"] = rec.pipe_name
    env["SDL_AUDIODRIVER"] = "disk"                     # SDL 1.2
    env["SDL_DISKAUDIOFILE"] = rec.pipe_name
    env["SDL_DISKAUDIODELAY"] = "10"                    # pause entre deux tampons audio (ms)
    proc = subprocess.Popen([os.path.abspath(exe)], cwd=exe_dir, env=env,
                            stderr=subprocess.PIPE, stdout=subprocess.DEVNULL)
    stderr_lines = []

    def drain():
        for line in proc.stderr:
            stderr_lines.append(line.decode("utf-8", "replace").rstrip())

    threading.Thread(target=drain, daemon=True).start()
    return proc, stderr_lines


def detect_format(rec, stderr_lines):
    """(version, fréquence, canaux, format) de l'audio reçu.

    SDL 3 annonce le format de son pilote « disk » sur sa sortie d'erreur ; le
    jeu SDL 1.2 n'affiche rien et ouvre l'audio en mono 16 bits 44,1 kHz."""
    m = None
    for _ in range(30):                      # SDL 3 l'écrit dès l'ouverture de l'audio
        for line in list(stderr_lines):
            m = m or re.search(r"format=(\w+) channels=(\d+) freq=(\d+)", line)
        if m:
            break
        time.sleep(0.1)
    if rec.position() == 0:
        raise RuntimeError("aucun audio reçu : le pilote « disk » de SDL n'est pas actif")
    if not m:
        return "SDL 1.2", 44100, 1, "s16"
    fmt = "s16" if m.group(1).upper().startswith("S16") else "f32"
    return "SDL 3", int(m.group(3)), int(m.group(2)), fmt


def solve_level(level, win, rec, outdir, log):
    rate = rec.rate
    # 1. Écoute de la séquence cible
    seq_start = rec.position()
    win.click(LEVEL_POS[level])
    time.sleep(SEQUENCE_WAIT)
    seq_end = rec.position()
    seq_audio = rec.read(seq_start, seq_end - seq_start)
    skip = int(0.25 * rate)                 # fin éventuelle de la musique du menu
    onsets = [o + skip for o in find_sequence(seq_audio[skip:], rate, 8)]
    if len(onsets) != 8:
        raise RuntimeError(f"niveau {level} : {len(onsets)} sons entendus dans la séquence au lieu de 8")
    n_fp = int(FINGERPRINT_S * rate)
    seq_fp = [fingerprint(seq_audio[o:o + n_fp], rate) for o in onsets]

    # 2. Écoute de chaque case (clic, puis reclic pour annuler)
    tile_fp = []
    for t, pos in enumerate(TILE_POS):
        start = rec.position()
        win.click(pos)
        time.sleep(PROBE_GAP)
        audio = rec.read(start, rec.position() - start)
        o = sound_start(audio, rate, 0, len(audio))
        if o is None:
            raise RuntimeError(f"niveau {level} : aucun son entendu pour la case {t + 1}")
        tile_fp.append(fingerprint(audio[o:o + n_fp], rate))
        win.click(pos)                       # annule la sélection
        time.sleep(0.5)

    # 3. Association séquence -> cases
    sim = [[similarity(s, c) for c in tile_fp] for s in seq_fp]
    order = best_assignment(sim)
    margins = []
    for i in range(8):
        row = sorted(sim[i], reverse=True)
        margins.append(row[0] - row[1])
    tiles_sim = [similarity(tile_fp[a], tile_fp[b]) for a in range(8) for b in range(a + 1, 8)]
    log(f"  séquence -> cases : {' '.join(str(t + 1) for t in order)}")
    log(f"  ressemblance avec la case choisie : min {min(sim[i][order[i]] for i in range(8)):.3f}"
        f" | écart avec la 2e case la plus proche : min {min(margins):.3f}")
    log(f"  ressemblance maximale entre deux cases différentes : {max(tiles_sim):.3f}")
    if VERBOSE:
        log("  débuts des sons de la séquence (s) : "
            + " ".join(f"{o / rate:.2f}" for o in onsets))
        log("  ressemblance son de la séquence (ligne) / case (colonne) :")
        for i in range(8):
            log("    " + " ".join(f"{v:6.2f}" for v in sim[i]))

    # 4. Saisie de la réponse
    for t in order:
        win.click(TILE_POS[t])
        time.sleep(0.45)
    time.sleep(1.2)

    # 5. Vérification : la fenêtre de fin de manche (OUI vert / NON rouge) apparaît
    #    dès le premier essai, ce qui n'arrive qu'en cas de victoire.
    shot = win.capture()
    save_bmp(os.path.join(outdir, f"niveau_{level}.bmp"), shot)
    r, g, b = win.pixel(shot, OUI_BTN)
    r2, g2, b2 = win.pixel(shot, NON_BTN)
    won = g > 180 and r < 200 and b < 120 and r2 > 180 and g2 < 120
    win.click(NON_BTN)                       # retour au menu
    time.sleep(1.0)
    return won


def main():
    ap = argparse.ArgumentParser(description="Résout les niveaux de Sons Drôles à l'oreille.")
    ap.add_argument("exe", help="chemin de sons-droles.exe")
    ap.add_argument("--levels", type=int, nargs="+", default=[1, 2, 3, 4, 5],
                    help="niveaux à résoudre, dans l'ordre (5 = Mode Extrême, débloqué après 1 à 4)")
    ap.add_argument("--out", default=None, help="dossier des captures d'écran (par défaut : temporaire)")
    ap.add_argument("--verbose", action="store_true", help="affiche le détail de l'analyse audio")
    args = ap.parse_args()
    global VERBOSE
    VERBOSE = args.verbose

    outdir = args.out or tempfile.mkdtemp(prefix="sons-droles-solveur-")
    os.makedirs(outdir, exist_ok=True)

    def log(msg):
        print(msg, flush=True)

    # Sauvegarde de la progression du joueur (restaurée à la fin)
    prog = progression_file()
    saved = open(prog, "rb").read() if os.path.exists(prog) else None

    rec = Recording()
    proc, stderr_lines = launch(args.exe, rec)
    results = {}
    win = None
    try:
        win = GameWindow(find_window(proc.pid))
        time.sleep(1.5)
        flavor, rate, ch, fmt = detect_format(rec, stderr_lines)
        rec.set_format(rate, ch, fmt)
        log(f"Jeu {flavor} lancé, audio reçu en {fmt}, {ch} canal(aux), {rate} Hz")
        for level in args.levels:
            log(f"Niveau {level} :")
            try:
                won = solve_level(level, win, rec, outdir, log)
            except RuntimeError as e:
                log(f"  ERREUR : {e}")
                won = False
            if not won:
                win.press_escape()               # retour au menu pour le niveau suivant
                time.sleep(1.0)
            results[level] = won
            log(f"  => {'VICTOIRE' if won else 'ÉCHEC'} (capture : niveau_{level}.bmp)")
        win.close()
        proc.wait(timeout=10)
        rec.save(os.path.join(outdir, "audio.raw"))
    finally:
        if win is not None:
            win.restore_cursor()
        if proc.poll() is None:
            proc.kill()
        if saved is not None:
            with open(prog, "wb") as f:
                f.write(saved)
        elif os.path.exists(prog):
            os.remove(prog)

    ok = all(results.values()) and len(results) == len(args.levels)
    log(f"Résultat : {sum(results.values())}/{len(args.levels)} niveaux résolus. Captures : {outdir}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
