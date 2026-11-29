# snapmaker_manual_leveling.py — Snapmaker 2.0 Manual Leveling Tool (PC-Oberfläche)
"""
Snapmaker 2.0 – Manuelle Bettkalibrierung vom PC aus
=====================================================
Version: 1.2.6

Änderungen:
  1.2.6  Antworten werden nicht mehr versetzt zugeordnet: liegen gebliebene Zeilen
         (z. B. nach Zeitüberschreitung oder Meldungen vom Touchscreen) werden vor
         jedem Befehl abgeholt und als „(alt)“ im Log gezeigt
  1.2.5  Z-Fahren (Pfeiltasten/Tasten) jederzeit bei bestehender Verbindung, nicht nur
         während einer Messung; neue X/Y-Fahrtasten mit eigener Schrittweite;
         Anzeige der Position X/Y/Z
  1.2.4  Konsole oben unter den Tastenzeilen (nicht mehr unter einer automatisch
         eingeblendeten Taskleiste); Fenster unter Windows nicht maximiert, sondern
         Arbeitsbereich mit freiem Rand unten
  1.2.3  Fensterlayout: Fenster füllt den Arbeitsbereich (unter Windows maximiert,
         nicht unter der Taskleiste), Aktions-Tasten in zweiter Zeile, rechte
         Spalte scrollbar (Mausrad), Log und Konsole bleiben immer sichtbar
  1.2.2  G-Code-Konsole unter dem Log: beliebige Befehle senden, Antwort im Log,
         Verlauf mit Pfeil hoch/runter; mehrere Befehle mit „|“ trennen
  1.2.1  Sensortest: Zustand des Z-Sensors (M119) laufend anzeigen, Düse per
         Pfeiltasten absenken; Enter bei Papierkontakt misst den Schaltabstand
         des Sensors über dem Düsenkontakt
  1.2.0  AutoCal mit Sensor: alle Rasterpunkte werden per G1029 A angetastet, danach
         Düsenhöhe in der Mitte mit Karte einstellen; Verrechnung wie Firmware
         (G1029 S), aber ohne automatisches Speichern – M500 bleibt eigener Schritt
  1.1.3  Rechtsklick auf ein Rasterquadrat: Eingabefeld im Statusbereich für einen
         neuen Zielwert (absolut oder relativ), Übernahme mit Enter / „Setzen“
  1.1.2  Aktuell angefahrener Rasterpunkt (Düse steht darüber) wird eigens violett
         eingefärbt und markiert – bei Messung und bei Nachmessung im Editor
  1.1.1  Gitter-Offset bezieht sich auf das angezeigte Originalgitter (nicht mehr
         kumulativ); Einzelkorrekturen bleiben erhalten; aktueller Offset im Titel
  1.1.0  Editor: gesamtes Gitter um einen Offset anheben/absenken (alle Punkte),
         Anzeige der Änderung vor dem Schreiben
  1.0.9  Nachmessen auch mit CSV als Editor-Grundlage; Rastergröße im Drucker wird
         beim Anfahren selbst geprüft (M420 V), Hinweise zusätzlich im Log
  1.0.8  Klick ins angezeigte Drucker-/CSV-Gitter öffnet den Editor direkt;
         unvollständige alte Messung blockiert Editor/Anzeige nicht mehr
  1.0.7  Editor: einzelnen Punkt mit Unterlegkarte nachmessen (G1029 W fährt den
         Punkt aus dem gespeicherten Raster an – das Mesh bleibt dabei erhalten)
  1.0.6  Workspace-Offset robust lesen: M503 mit Wiederholung, Ersatz über M2000;
         Ausgaben vom Touchscreen (z. B. „SC req STOP“) stören nicht mehr
  1.0.5  Gitter-Editor: angezeigtes Mesh (Drucker oder CSV) übernehmen, jeden Punkt
         per Klick absolut oder relativ korrigieren, geändertes Gitter schreiben
  1.0.4  CSV-Messung im Raster anzeigen (auch ohne Verbindung); beim Schreiben
         aus CSV wird das Raster vor der Bestätigung angezeigt
  1.0.3  Verbindungsabbruch (z. B. Drucker neu gestartet) wird erkannt und klar
         gemeldet; gespeicherte Messung (CSV) kann ohne Neumessung geschrieben werden
  1.0.2  Mesh aus dem Drucker (M420 V) wird im Raster-Fenster grafisch angezeigt,
         inkl. Status Leveling ON/OFF; Auswertung von M420 V zentral (parse_m420v)
  1.0.1  Temperaturberichte während Heizwartezeit (M109/M190) werden als
         Lebenszeichen gewertet statt zu Zeitüberschreitung zu führen
  1.0.0  Erstversion

Bildet die manuelle Kalibrierung der Snapmaker-Firmware (BedLevelService::
DoManualLeveling / SetManualLevelingPoint / SaveAndExitLeveling) über die
USB-Schnittstelle nach – mit Tastatur/Maus statt Touchscreen.

Ablauf (entspricht der Firmware, Snapmaker2-Controller):
  1. G28                 – Referenzfahrt (aktiviert Leveling + wendet Live-Z an)
  2. G1029 P<n>          – Rastergröße setzen; Firmware meldet Startpunkt und
                           Rasterabstand ("X:<start> - <abstand>", Rohkoordinaten)
  3. M420 S0             – Leveling aus, damit Z die echte Düsenhöhe ist
  4. je Rasterpunkt      – Düse fährt direkt auf den Punkt (wie Firmware-
                           Handkalibrierung, ohne Sensor-Versatz), Benutzer senkt
                           bis die Karte leicht schleift, Z wird übernommen
  5. M421 I<i> J<j> Z<z> – Mesh-Punkte schreiben (G29 W lehnt Z>10 ab!)
  6. M420 S1             – Leveling ein
  7. M500                – dauerhaft speichern (separater, bewusster Schritt)

Voraussetzungen:
  - Python 3.8+, pyserial  (pip install pyserial)
  - USB-Kabel PC <-> Snapmaker-Controller, Luban-Verbindung vorher TRENNEN
    (der Port kann nur von einem Programm geöffnet sein)
  - Ein-Düsen-3D-Druckmodul

Tastatur:
  Pfeil hoch / runter   Z um die gewählte Schrittweite
  Bild hoch / runter    Z um 1,0 mm
  Enter                 Punkt übernehmen, nächsten Punkt anfahren
  Klick ins Raster      Punkt anfahren (zum Nachmessen)
  Rechtsklick ins Raster  Zielwert für den Punkt im Statusbereich eingeben (v1.1.3)
"""

import csv
import datetime
import queue
import re
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    import serial
    import serial.tools.list_ports
except ImportError:  # pyserial fehlt -> klare Meldung statt Traceback
    print("pyserial fehlt. Installation:  pip install pyserial")
    sys.exit(1)

APP_VERSION = "1.2.6"
BAUDRATE = 115200                   # Marlin/Configuration.h: #define BAUDRATE 115200
GRID_MIN, GRID_MAX = 2, 11          # GRID_MAX_NUM 11 in Configuration.h
OUTPUT_DIR = Path(__file__).resolve().parent   # Backups/CSV neben dem Skript

# Fallback nur falls die Firmware den Raster-Echo nicht liefert.
# Werte aus Snapmaker2-Controller, linear.cpp, MACHINE_SIZE_A250, Ein-Düse:
#   X_DEF_SIZE 230, MAGNET_X_SPAN 184, Y_DEF_SIZE 250, MAGNET_Y_SPAN 204
#   -> logischer Rasterbereich X 23..207, Y 23..227
A250_FALLBACK = {"x0": 23.0, "x1": 207.0, "y0": 23.0, "y1": 227.0}

RE_POS = re.compile(r"X:\s*(-?\d+\.?\d*)\s+Y:\s*(-?\d+\.?\d*)\s+Z:\s*(-?\d+\.?\d*)")
RE_M206 = re.compile(r"M206\s+X(-?\d+\.?\d*)\s+Y(-?\d+\.?\d*)\s+Z(-?\d+\.?\d*)")
# v1.0.6: M2000-Ausgabe, Zeile nach "workspace_offset:" -> "X: -15.50, Y: -7.00, Z: 0.00, B: 0.00"
RE_WS_M2000 = re.compile(r"X:\s*(-?\d+\.?\d*),\s*Y:\s*(-?\d+\.?\d*),\s*Z:\s*(-?\d+\.?\d*)")
# bilinear_grid_manual(): SERIAL_ECHOLNPAIR("X:", start, " - ", abstand) – nur ganze Zeile
RE_GRID_X = re.compile(r"^(?:echo:)?\s*X:\s*(-?\d+\.?\d*)\s+-\s+(-?\d+\.?\d*)\s*$")
RE_GRID_Y = re.compile(r"^(?:echo:)?\s*Y:\s*(-?\d+\.?\d*)\s+-\s+(-?\d+\.?\d*)\s*$")
# v1.2.1: M119-Zeile des Z-Sensors, z. B. "z_probe_proximity_switch: TRIGGERED"
RE_PROBE = re.compile(r"z_probe_proximity_switch:\s*(\w+)", re.IGNORECASE)
# v1.0.1: Temperatur-Statuszeile während Heizwartezeit, z. B. "T:209.90 /210.00 B:49.98 /95.00 …"
RE_TEMP = re.compile(r"^(?:ok\s+)?T:\s*-?\d+\.?\d*\s*/")


def parse_m420v(lines):
    """v1.0.2: M420-V-Antwort auswerten.

    Rückgabe: (mesh {(i, j): z}, n, leveling_an oder None)
    Zeile = J (y-Index), Spalten = I (x-Index) – siehe print_2d_array() in bedlevel.cpp.
    """
    mesh, enabled, in_grid = {}, None, False
    for t in lines:
        low = t.lower()
        if "leveling on" in low:
            enabled = True
        elif "leveling off" in low:
            enabled = False
        if t.startswith("Bilinear Leveling Grid"):
            in_grid = True
            continue
        if in_grid:
            if not t or t.startswith("Subdivided"):
                in_grid = False
                continue
            parts = t.split()
            # Kopfzeile "0 1 2 3 4" überspringen: Datenwerte haben Dezimalpunkt oder "nan"
            if (parts and parts[0].isdigit() and len(parts) > 1
                    and all("." in v or "nan" in v.lower() for v in parts[1:])):
                j = int(parts[0])
                for i, v in enumerate(parts[1:]):
                    try:
                        mesh[(i, j)] = float(v)
                    except ValueError:      # "nan" o. Ä. überspringen
                        pass
    n = (max(i for i, _ in mesh) + 1) if mesh else 0
    return mesh, n, enabled


class PrinterError(Exception):
    """Fehler in der Kommunikation mit dem Controller."""


class Printer:
    """Serielle Verbindung zum Snapmaker-Controller (Marlin-Protokoll: Zeile -> ... -> ok)."""

    def __init__(self, port, log_fn):
        self.port = port
        self.log = log_fn
        self.ser = None
        self.lock = threading.Lock()

    def open(self):
        self.ser = serial.Serial(self.port, BAUDRATE, timeout=0.2)
        time.sleep(1.5)                       # Controller nach Portöffnung kurz Zeit geben
        self.ser.reset_input_buffer()
        self.cmd("M114", timeout=5)           # Lebenszeichen

    def close(self):
        if self.ser and self.ser.is_open:
            self.ser.close()
        self.ser = None

    def _drop(self):
        """v1.0.3: ungültigen Port schließen, ohne weitere Fehler zu werfen."""
        try:
            if self.ser:
                self.ser.close()
        except Exception:
            pass
        self.ser = None

    def _drain(self, log, quiet_time=0.05, max_time=2.0):
        """v1.2.6: Eingangspuffer leeren, bis die Leitung quiet_time lang still ist."""
        try:
            end = time.time() + max_time
            buf = b""
            while time.time() < end:
                n = self.ser.in_waiting
                if n:
                    buf += self.ser.read(n)
                    continue
                time.sleep(quiet_time)
                if not self.ser.in_waiting:
                    break
            for raw in buf.splitlines():
                text = raw.decode("utf-8", errors="replace").strip()
                if text:
                    log(f"  (alt) {text}")
        except (serial.SerialException, OSError):
            pass                                # Fehler zeigt sich beim Schreiben

    @property
    def connected(self):
        return self.ser is not None and self.ser.is_open

    def cmd(self, line, timeout=15.0, quiet=False):
        """Befehl senden, alle Antwortzeilen bis 'ok' sammeln.

        v1.2.1: quiet=True schreibt Befehl und Antwort nicht ins Log (Dauerabfragen).
        """
        if not self.connected:
            raise PrinterError("Nicht verbunden")
        log = (lambda t: None) if quiet else self.log
        with self.lock:
            # v1.2.6: Liegengebliebenes abholen, bevor der neue Befehl rausgeht – sonst
            # würde die alte Antwort (samt „ok“) dem neuen Befehl zugeordnet und jede
            # weitere Anzeige wäre um einen Befehl versetzt (z. B. falsches Z aus M114)
            self._drain(log)
            log(f"> {line}")
            try:
                self.ser.write((line.strip() + "\n").encode("ascii"))
            except (serial.SerialException, OSError) as exc:
                # v1.0.3: Port nicht mehr gültig (Neustart, USB ab, anderes Programm)
                self._drop()
                raise PrinterError(
                    "Verbindung zum Drucker verloren – Drucker neu gestartet, USB getrennt "
                    "oder Port von Luban belegt? Bitte neu verbinden.") from exc
            lines = []
            deadline = time.time() + timeout
            while time.time() < deadline:
                try:
                    raw = self.ser.readline()
                except (serial.SerialException, OSError) as exc:
                    self._drop()                    # v1.0.3
                    raise PrinterError("Verbindung zum Drucker verloren – bitte neu verbinden.") from exc
                if not raw:
                    continue
                text = raw.decode("utf-8", errors="replace").strip()
                if not text:
                    continue
                log(f"  {text}")
                if text.startswith("ok"):
                    return lines
                if "busy" in text.lower():          # "echo:busy: processing" -> weiter warten
                    deadline = time.time() + timeout
                # v1.0.1: Temperaturberichte ("T:… B:… W:?") kommen, solange der Controller
                # in M109/M190 auf Temperatur wartet – Befehle stehen dann in der Warteschlange.
                # Als Lebenszeichen werten (Timeout verlängern), nicht als Antwort sammeln.
                if RE_TEMP.match(text):
                    deadline = time.time() + timeout
                    continue
                lines.append(text)
                if text.lower().startswith("error"):
                    raise PrinterError(f"{line}: {text}")
            raise PrinterError(f"Zeitüberschreitung bei '{line}'")

    def workspace_offset(self):
        """v1.0.6: Workspace-Offset (X, Y, Z) lesen.

        1. M503 (Zeile "M206 X… Y… Z…"), bis zu zweimal
        2. Ersatz: M2000 (Zeile nach "workspace_offset:")
        Hintergrund: Läuft/endet gerade ein Job am Touchscreen, kann M503 leer
        antworten, während der Controller Statusmeldungen ausgibt.
        """
        for attempt in range(2):
            for t in self.cmd("M503", timeout=10):
                m = RE_M206.search(t)
                if m:
                    return tuple(float(v) for v in m.groups())
            time.sleep(1.0)
            self.log("M206 nicht erhalten – neuer Versuch")
        lines = self.cmd("M2000", timeout=10)
        for k, t in enumerate(lines):
            if t.strip().startswith("workspace_offset") and k + 1 < len(lines):
                m = RE_WS_M2000.search(lines[k + 1])
                if m:
                    self.log("Workspace-Offset aus M2000 gelesen")
                    return tuple(float(v) for v in m.groups())
        raise PrinterError("Workspace-Offset weder über M503 noch M2000 lesbar – "
                           "läuft am Touchscreen noch ein Job? Abbruch, nichts geschrieben.")

    def position(self):
        """Logische Position (X, Y, Z) nach Abschluss aller Bewegungen."""
        self.cmd("M400", timeout=120)
        for text in self.cmd("M114"):
            m = RE_POS.search(text)
            if m:
                return tuple(float(v) for v in m.groups())
        raise PrinterError("M114 ohne Positionsangabe")


class LevelingApp:
    def __init__(self, root):
        self.root = root
        root.title(f"Snapmaker 2.0 – Manuelle Kalibrierung  v{APP_VERSION}")
        self.printer = None
        self.busy = False
        self.log_queue = queue.Queue()

        # Kalibrierzustand
        self.n = 5
        self.xs, self.ys = [], []           # logische Koordinaten der Rasterpunkte
        self.mesh = {}                      # (i, j) -> gemessenes Z (logisch)
        self.order = []                     # Messreihenfolge (Schlangenlinie)
        self.current = None                 # aktuell angefahrener Punkt (i, j)
        self.pos_point = None               # v1.1.2: Punkt, über dem die Düse gerade steht
        self.last_contact = None
        self.z_now = None
        self.xy_now = None                  # v1.2.5: (X, Y) der letzten Positionsabfrage
        self.ws_offset = (0.0, 0.0, 0.0)    # M206 = Workspace-Offset
        self.leveling_started = False
        # v1.0.2: zuletzt aus dem Drucker gelesenes Mesh (Anzeige außerhalb einer Messung)
        self.printer_mesh = {}
        self.printer_n = 0
        self.printer_leveling = None
        # v1.0.4: aus CSV geladene Messung und zuletzt gewählte Ansicht
        self.csv_mesh = {}
        self.csv_n = 0
        self.csv_name = ""
        self.view = None                    # "printer" | "csv" | "edit" | None
        # v1.0.5: Gitter-Editor (Werte als Rohkoordinaten wie z_values)
        self.edit_mesh = {}
        self.edit_orig = {}
        self.edit_n = 0
        self.edit_src = ""
        self.edit_logical = False
        self.edit_shift = 0.0               # v1.1.1: Gitter-Offset gegenüber Original
        # v1.0.7: Einzelpunkt-Nachmessung im Editor
        self.remeasure = None               # (i, j) während der Nachmessung
        self.remeasure_homed = False        # G28 in dieser Verbindung schon erfolgt
        # v1.1.3: per Rechtsklick gewählter Punkt für die Zielwert-Eingabe
        self.target_cell = None
        # v1.2.0: AutoCal – wartet nach dem Antasten auf die Düsenhöhe in der Mitte
        self.autocal = None                 # dict(mesh, n, center, backup, backup_n) oder None
        # v1.2.1: Sensortest
        self.sensor_test = False
        self.sensor_state = None            # True = ausgelöst, False = offen, None = unbekannt
        self.sensor_trigger_z = None        # Z beim ersten Auslösen während des Absenkens

        self._build_ui()
        self._refresh_ports()
        self.root.after(100, self._drain_log)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        top = ttk.Frame(self.root, padding=6)
        top.pack(fill="x")

        ttk.Label(top, text="Port:").grid(row=0, column=0, sticky="w")
        self.port_var = tk.StringVar()
        self.port_box = ttk.Combobox(top, textvariable=self.port_var, width=14, state="readonly")
        self.port_box.grid(row=0, column=1, padx=2)
        ttk.Button(top, text="↻", width=3, command=self._refresh_ports).grid(row=0, column=2)
        self.conn_btn = ttk.Button(top, text="Verbinden", command=self._toggle_connect)
        self.conn_btn.grid(row=0, column=3, padx=6)

        ttk.Label(top, text="Raster:").grid(row=0, column=4, sticky="e")
        self.grid_var = tk.IntVar(value=5)
        ttk.Spinbox(top, from_=GRID_MIN, to=GRID_MAX, textvariable=self.grid_var, width=4).grid(row=0, column=5)

        ttk.Label(top, text="Start-Z:").grid(row=0, column=6, sticky="e")
        self.startz_var = tk.DoubleVar(value=30.0)
        ttk.Spinbox(top, from_=5, to=100, increment=1, textvariable=self.startz_var, width=6).grid(row=0, column=7)

        ttk.Label(top, text="Vorpos. über letztem Kontakt:").grid(row=0, column=8, sticky="e")
        self.prepos_var = tk.DoubleVar(value=1.0)
        ttk.Spinbox(top, from_=0.3, to=5, increment=0.1, textvariable=self.prepos_var, width=5).grid(row=0, column=9)

        ttk.Label(top, text="Bett °C (0=aus):").grid(row=0, column=10, sticky="e")
        self.bed_var = tk.IntVar(value=0)
        ttk.Spinbox(top, from_=0, to=100, increment=5, textvariable=self.bed_var, width=5).grid(row=0, column=11)

        self.start_btn = ttk.Button(top, text="Start: G28 + Raster", command=self._start)
        # v1.2.3: Aktions-Tasten in eigener Zeile, damit das Fenster schmal bleiben kann
        actions = ttk.Frame(top)
        actions.grid(row=1, column=0, columnspan=12, sticky="w", pady=(6, 0))
        # v1.2.3: zweite Tastenzeile für Mesh-/Editor-Aktionen (vorher rechte Spalte)
        actions2 = ttk.Frame(top)
        actions2.grid(row=2, column=0, columnspan=12, sticky="w", pady=(4, 0))
        self._actions, self._actions2 = actions, actions2
        self.start_btn.grid(in_=actions, row=0, column=0, padx=(0, 8))
        # v1.2.0: Sensor-Kalibrierung über alle Rasterpunkte
        self.autocal_btn = ttk.Button(top, text="AutoCal (Sensor)", command=self._autocal_start)
        self.autocal_btn.grid(in_=actions, row=0, column=1, padx=(0, 8))
        # v1.2.1: Sensortest
        self.sensor_btn = ttk.Button(top, text="Sensortest", command=self._sensor_toggle)
        self.sensor_btn.grid(in_=actions, row=0, column=2, padx=(0, 8))
        for b in (self.start_btn, self.autocal_btn, self.sensor_btn):
            b.lift(actions)                     # v1.2.3: vor dem (später erzeugten) Rahmen zeichnen

        mid = ttk.Frame(self.root, padding=6)
        mid.pack(fill="both", expand=True)
        self._mid = mid                         # v1.2.3: Bezug für Log/Konsole (pack before=)

        self.canvas = tk.Canvas(mid, width=420, height=380, bg="#1e1e1e", highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        # v1.1.3: Rechtsklick -> Zielwert-Eingabe (Button-2 für macOS-Trackpads)
        self.canvas.bind("<Button-3>", self._on_canvas_right_click)
        if sys.platform == "darwin":
            self.canvas.bind("<Button-2>", self._on_canvas_right_click)
        self.canvas.bind("<Configure>", lambda e: self._draw_grid())

        # v1.2.3: rechte Spalte scrollbar, damit sie auch auf kleinen Bildschirmen bedienbar bleibt
        side_outer = ttk.Frame(mid)
        side_outer.pack(side="left", fill="y")
        bg = ttk.Style().lookup("TFrame", "background") or self.root.cget("bg")
        side_canvas = tk.Canvas(side_outer, highlightthickness=0, bg=bg, width=330)
        side_sb = ttk.Scrollbar(side_outer, orient="vertical", command=side_canvas.yview)
        side_canvas.configure(yscrollcommand=side_sb.set)
        side_sb.pack(side="right", fill="y")
        side_canvas.pack(side="left", fill="y", expand=True)
        side = ttk.Frame(side_canvas, padding=(10, 0))
        side_canvas.create_window((0, 0), window=side, anchor="nw")
        side.bind("<Configure>", lambda e: side_canvas.configure(
            scrollregion=side_canvas.bbox("all"), width=side.winfo_reqwidth()))

        def _wheel(ev):
            delta = ev.delta if ev.delta else (120 if getattr(ev, "num", 0) == 4 else -120)
            side_canvas.yview_scroll(int(-delta / 120) or (-1 if delta > 0 else 1), "units")

        def _wheel_on(_):
            side_canvas.bind_all("<MouseWheel>", _wheel)
            side_canvas.bind_all("<Button-4>", _wheel)
            side_canvas.bind_all("<Button-5>", _wheel)

        def _wheel_off(_):
            side_canvas.unbind_all("<MouseWheel>")
            side_canvas.unbind_all("<Button-4>")
            side_canvas.unbind_all("<Button-5>")

        side_outer.bind("<Enter>", _wheel_on)
        side_outer.bind("<Leave>", _wheel_off)

        self.point_lbl = ttk.Label(side, text="Punkt: –", font=("Segoe UI", 11))
        self.point_lbl.pack(anchor="w")
        self.z_lbl = ttk.Label(side, text="Z = –", font=("Consolas", 22, "bold"))
        self.z_lbl.pack(anchor="w", pady=(4, 10))

        ttk.Label(side, text="Schrittweite (Pfeiltasten):").pack(anchor="w")
        self.step_var = tk.DoubleVar(value=0.05)
        steps = ttk.Frame(side)
        steps.pack(anchor="w")
        for s in (0.01, 0.02, 0.05, 0.1, 0.5, 1.0):
            ttk.Radiobutton(steps, text=f"{s:g}", value=s, variable=self.step_var).pack(side="left")

        jog = ttk.Frame(side)
        jog.pack(anchor="w", pady=8)
        ttk.Button(jog, text="▲  Z +", width=10, command=lambda: self._jog(+1)).grid(row=0, column=0, padx=2, pady=2)
        ttk.Button(jog, text="▼  Z −", width=10, command=lambda: self._jog(-1)).grid(row=1, column=0, padx=2, pady=2)
        ttk.Button(jog, text="Düse +5 mm", width=12, command=lambda: self._jog_abs(5.0)).grid(row=0, column=1, padx=2)
        ttk.Button(jog, text="Position lesen", width=12, command=self._read_pos).grid(row=1, column=1, padx=2)

        # v1.2.5: X/Y-Fahrtasten (Düse fährt in der aktuellen Höhe!)
        self.xy_lbl = ttk.Label(side, text="X = –   Y = –", font=("Consolas", 11))
        self.xy_lbl.pack(anchor="w")
        xyf = ttk.LabelFrame(side, text="X/Y fahren (auf aktueller Höhe)", padding=4)
        xyf.pack(anchor="w", fill="x", pady=(4, 8))
        self.xystep_var = tk.DoubleVar(value=1.0)
        stp = ttk.Frame(xyf)
        stp.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(stp, text="Schritt mm:").pack(side="left")
        for s in (0.1, 1.0, 10.0):
            ttk.Radiobutton(stp, text=f"{s:g}", value=s, variable=self.xystep_var).pack(side="left")
        ttk.Button(xyf, text="▲ Y+ hinten", width=11, command=lambda: self._jog_xy(0, +1)).grid(row=1, column=1, pady=2)
        ttk.Button(xyf, text="◀ X−", width=8, command=lambda: self._jog_xy(-1, 0)).grid(row=2, column=0, padx=2)
        ttk.Button(xyf, text="X+ ▶", width=8, command=lambda: self._jog_xy(+1, 0)).grid(row=2, column=2, padx=2)
        ttk.Button(xyf, text="▼ Y− vorne", width=11, command=lambda: self._jog_xy(0, -1)).grid(row=3, column=1, pady=2)

        self.accept_btn = ttk.Button(side, text="✔ Übernehmen + weiter  [Enter]", command=self._accept)
        # v1.2.5: vor den X/Y-Tasten einordnen, damit „Übernehmen“ ohne Scrollen sichtbar bleibt
        self.accept_btn.pack(anchor="w", fill="x", pady=(6, 10), before=self.xy_lbl)

        # v1.2.1: Anzeige Sensortest (tk.Label wegen Hintergrundfarbe)
        self.sensor_lbl = tk.Label(side, text="", font=("Segoe UI", 12, "bold"), anchor="w", justify="left")
        self.sensor_lbl.pack(anchor="w", fill="x", pady=(0, 8))

        # v1.1.3: Zielwert-Eingabe für den per Rechtsklick gewählten Punkt
        self.target_frame = ttk.LabelFrame(side, text="Zielwert (Rechtsklick auf Quadrat)", padding=6)
        self.target_frame.pack(anchor="w", fill="x", pady=(0, 10))
        self.target_lbl = ttk.Label(self.target_frame, text="kein Punkt gewählt", justify="left")
        self.target_lbl.pack(anchor="w")
        row = ttk.Frame(self.target_frame)
        row.pack(anchor="w", fill="x", pady=(4, 0))
        self.target_var = tk.StringVar()
        self.target_entry = ttk.Entry(row, textvariable=self.target_var, width=12, state="disabled")
        self.target_entry.pack(side="left")
        self.target_btn = ttk.Button(row, text="Setzen", command=self._target_apply, state="disabled")
        self.target_btn.pack(side="left", padx=4)
        ttk.Button(row, text="✕", width=3, command=self._target_clear).pack(side="left")
        ttk.Label(self.target_frame, text="absolut (18.65) oder relativ (+0.05 / -0.03)",
                  foreground="#666").pack(anchor="w", pady=(2, 0))
        # Enter/Pfeiltasten im Feld nicht an das Hauptfenster weitergeben
        # (dort würden sie Punkte übernehmen bzw. die Düse bewegen)
        self.target_entry.bind("<Return>", lambda e: (self._target_apply(), "break")[1])
        self.target_entry.bind("<KP_Enter>", lambda e: (self._target_apply(), "break")[1])
        self.target_entry.bind("<Escape>", lambda e: (self._target_clear(), "break")[1])
        for key in ("<Up>", "<Down>", "<Prior>", "<Next>"):
            self.target_entry.bind(key, lambda e: "break")

        ttk.Separator(side).pack(fill="x", pady=4)
        self.stats_lbl = ttk.Label(side, text="", justify="left")
        self.stats_lbl.pack(anchor="w", pady=4)
        # v1.2.3: Mesh-/Editor-Tasten in die Tastenzeilen oben verlegt (gleiche Funktionen),
        # damit die rechte Spalte auch auf kleinen Bildschirmen ohne Scrollen passt
        a1, a2 = self._actions, self._actions2
        ttk.Separator(a1, orient="vertical").grid(row=0, column=3, sticky="ns", padx=6)
        ttk.Button(a1, text="Mesh anzeigen (M420 V)", command=self._show_mesh).grid(row=0, column=4, padx=(0, 8))
        ttk.Button(a1, text="Mesh schreiben (M421 + M420 S1)", command=self._write_mesh).grid(row=0, column=5, padx=(0, 8))
        # v1.0.4: nur ansehen, ohne Drucker
        ttk.Button(a1, text="CSV anzeigen…", command=self._view_csv).grid(row=0, column=6, padx=(0, 8))
        # v1.0.3: früher gespeicherte Messung schreiben, ohne neu zu messen
        ttk.Button(a1, text="Messung aus CSV schreiben…", command=self._write_from_csv).grid(row=0, column=7, padx=(0, 8))
        # v1.0.5: Gitter-Editor
        ttk.Button(a2, text="Angezeigtes Gitter bearbeiten", command=self._edit_start).grid(row=0, column=0, padx=(0, 8))
        # v1.1.0: ganze Ebene verschieben
        ttk.Button(a2, text="Ganzes Gitter verschieben…", command=self._edit_shift_all).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(a2, text="Bearbeitetes Gitter schreiben", command=self._edit_write).grid(row=0, column=2, padx=(0, 8))
        ttk.Separator(a2, orient="vertical").grid(row=0, column=3, sticky="ns", padx=6)
        ttk.Button(a2, text="Dauerhaft speichern (M500)", command=self._save_eeprom).grid(row=0, column=4, padx=(0, 8))

        ttk.Label(side, text=(
            "Karte unter die Düse, absenken bis sie\n"
            "LEICHT schleift – nicht tiefer.\n"
            "Bei Gefahr: Netzschalter / Not-Aus."),
            foreground="#b05000").pack(anchor="w", pady=(14, 0))

        logf = ttk.Frame(self.root, padding=6)
        # v1.2.3: vor dem Mittelteil packen -> behält seinen Platz, wenn das Fenster klein ist
        logf.pack(side="bottom", fill="x", before=self._mid)
        self.log_txt = tk.Text(logf, height=5, font=("Consolas", 9), state="disabled")   # v1.2.5: 5 statt 7 Zeilen
        self.log_txt.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(logf, command=self.log_txt.yview)
        sb.pack(side="right", fill="y")
        self.log_txt["yscrollcommand"] = sb.set

        # v1.2.2: G-Code-Konsole
        conf = ttk.Frame(self.root, padding=(6, 0, 6, 6))
        # v1.2.4: Konsole direkt unter den Tastenzeilen – eine (automatisch eingeblendete)
        # Taskleiste unten kann sie so nicht verdecken
        conf.pack(side="top", fill="x", before=self._mid)
        ttk.Label(conf, text="Konsole:").pack(side="left")
        self.console_var = tk.StringVar()
        self.console_entry = ttk.Entry(conf, textvariable=self.console_var, font=("Consolas", 10))
        self.console_entry.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(conf, text="Senden", command=self._console_send).pack(side="left")
        ttk.Label(conf, text="mehrere mit |", foreground="#666").pack(side="left", padx=(6, 0))
        self.console_hist = []
        self.console_pos = 0
        # Enter/Pfeiltasten im Feld nicht ans Hauptfenster (Punkt übernehmen / Düse bewegen)
        self.console_entry.bind("<Return>", lambda e: (self._console_send(), "break")[1])
        self.console_entry.bind("<KP_Enter>", lambda e: (self._console_send(), "break")[1])
        self.console_entry.bind("<Up>", lambda e: (self._console_hist(-1), "break")[1])
        self.console_entry.bind("<Down>", lambda e: (self._console_hist(+1), "break")[1])
        self.console_entry.bind("<Prior>", lambda e: "break")
        self.console_entry.bind("<Next>", lambda e: "break")
        self.console_entry.bind("<Escape>", lambda e: (self.root.focus_set(), "break")[1])

        self.root.bind("<Up>", lambda e: self._jog(+1))
        self.root.bind("<Down>", lambda e: self._jog(-1))
        self.root.bind("<Prior>", lambda e: self._jog_abs(+1.0))
        self.root.bind("<Next>", lambda e: self._jog_abs(-1.0))
        self.root.bind("<Return>", lambda e: self._accept())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------- Hilfsfunktionen
    def log(self, text):
        self.log_queue.put(text)

    def _drain_log(self):
        lines = []
        while not self.log_queue.empty():
            lines.append(self.log_queue.get_nowait())
        if lines:
            self.log_txt.configure(state="normal")
            self.log_txt.insert("end", "\n".join(lines) + "\n")
            # Log auf ~3000 Zeilen begrenzen
            if int(self.log_txt.index("end-1c").split(".")[0]) > 3000:
                self.log_txt.delete("1.0", "500.0")
            self.log_txt.see("end")
            self.log_txt.configure(state="disabled")
        self.root.after(100, self._drain_log)

    def _run(self, func, done=None):
        """Aufgabe im Hintergrund ausführen; GUI bleibt bedienbar, keine Parallelbefehle."""
        if self.busy:
            return
        if not (self.printer and self.printer.connected):
            messagebox.showwarning("Nicht verbunden", "Bitte zuerst verbinden.")
            return
        self.busy = True
        self.root.config(cursor="watch")

        def worker():
            err, result = None, None
            try:
                result = func()
            except Exception as exc:            # Fehler an die GUI melden
                err = exc
                # Sicherheitsnetz: absolute Positionierung wiederherstellen
                try:
                    self.printer.cmd("G90", timeout=5)
                except Exception:
                    pass
            self.root.after(0, lambda: self._finish(err, result, done))

        threading.Thread(target=worker, daemon=True).start()

    def _finish(self, err, result, done):
        self.busy = False
        self.root.config(cursor="")
        if not (self.printer and self.printer.connected):
            self.conn_btn.config(text="Verbinden")   # v1.0.3: Zustand nach Abbruch anzeigen
        if err:
            self.log(f"FEHLER: {err}")
            messagebox.showerror("Fehler", str(err))
        elif done:
            done(result)
        self._update_labels()
        self._draw_grid()

    def _refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.port_box["values"] = ports
        if ports and not self.port_var.get():
            self.port_var.set(ports[0])

    def _toggle_connect(self):
        if self.printer and self.printer.connected:
            self.printer.close()
            self.printer = None
            self.pos_point = None               # v1.1.2: Position nicht mehr bekannt
            self.conn_btn.config(text="Verbinden")
            self.log("Verbindung getrennt.")
            self._draw_grid()
            return
        port = self.port_var.get()
        if not port:
            messagebox.showwarning("Port", "Kein serieller Port gewählt.")
            return
        try:
            self.printer = Printer(port, self.log)
            self.printer.open()
        except Exception as exc:
            self.printer = None
            messagebox.showerror("Verbindung", f"{exc}\n\nLuban-Verbindung getrennt? USB-Kabel am Controller?")
            return
        self.conn_btn.config(text="Trennen")
        self.remeasure_homed = False        # v1.0.7: nach (Neu-)Verbindung neu referenzieren
        self.log(f"Verbunden mit {port} @ {BAUDRATE}")

    # ------------------------------------------------------------- Ablauf
    def _start(self):
        if self.sensor_test:                    # v1.2.1
            messagebox.showinfo("Start", "Erst den Sensortest beenden.")
            return
        if self.autocal is not None:            # v1.2.0
            messagebox.showinfo("Start", "Erst AutoCal abschließen: Düsenhöhe einstellen, dann Enter.")
            return
        n = int(self.grid_var.get())
        if not GRID_MIN <= n <= GRID_MAX:
            messagebox.showwarning("Raster", f"Rastergröße {GRID_MIN}…{GRID_MAX}")
            return
        if not messagebox.askokcancel(
                "Start",
                "Der Drucker fährt jetzt eine Referenzfahrt (G28) und setzt das Raster neu.\n"
                "Das bisherige Mesh wird dabei im Speicher überschrieben (EEPROM erst bei M500).\n\n"
                "Vorher wird das aktuelle Mesh als Backup gesichert.\n"
                "Druckplatte aufgelegt, Bereich frei?"):
            return
        start_z = float(self.startz_var.get())
        bed = int(self.bed_var.get())
        p = self.printer

        def task():
            # Backup des aktuellen Mesh (vor jeder Änderung)
            self._backup_mesh()

            # Workspace-Offset (M206) lesen – für Umrechnung roh <-> logisch
            ws = p.workspace_offset()           # v1.0.6: robust (M503 / M2000)

            if bed > 0:
                p.cmd(f"M190 S{bed}", timeout=900)  # warten bis Bett warm

            p.cmd("G28", timeout=240)
            grid_lines = p.cmd(f"G1029 P{n}", timeout=15)
            p.cmd("M420 S0")                       # Leveling aus: Z = reale Düsenhöhe
            p.cmd("G90")

            gx = gy = None
            for t in grid_lines:
                mx, my = RE_GRID_X.match(t), RE_GRID_Y.match(t)
                if mx:
                    gx = (float(mx.group(1)), float(mx.group(2)))
                if my:
                    gy = (float(my.group(1)), float(my.group(2)))

            p.cmd(f"G0 Z{start_z:.2f} F600", timeout=60)
            return ws, gx, gy

        def done(res):
            ws, gx, gy = res
            self.ws_offset = ws
            self.n = n
            if gx and gy:
                # Firmware meldet Rohkoordinaten: logisch = roh + Workspace-Offset
                self.xs = [gx[0] + ws[0] + i * gx[1] for i in range(n)]
                self.ys = [gy[0] + ws[1] + j * gy[1] for j in range(n)]
                src = "von der Firmware gemeldet"
            else:
                if not messagebox.askyesno(
                        "Raster-Koordinaten",
                        "Die Firmware hat Startpunkt/Abstand nicht gemeldet.\n"
                        "Werte aus dem Firmware-Quellcode für A250 (Ein-Düse) verwenden?\n"
                        f"X {A250_FALLBACK['x0']}…{A250_FALLBACK['x1']}, "
                        f"Y {A250_FALLBACK['y0']}…{A250_FALLBACK['y1']}"):
                    self.log("Abgebrochen – keine Raster-Koordinaten.")
                    return
                f = A250_FALLBACK
                self.xs = [f["x0"] + i * (f["x1"] - f["x0"]) / (n - 1) for i in range(n)]
                self.ys = [f["y0"] + j * (f["y1"] - f["y0"]) / (n - 1) for j in range(n)]
                src = "A250-Werte aus Quellcode"
            self.mesh = {}
            self.order = [(i if j % 2 == 0 else n - 1 - i, j) for j in range(n) for i in range(n)]
            self.current = None
            self.pos_point = None               # v1.1.2: nach G28 über keinem Punkt
            self.last_contact = None
            self.leveling_started = True
            self.log(f"Raster {n}×{n} ({src}): X {self.xs[0]:.1f}…{self.xs[-1]:.1f}, "
                     f"Y {self.ys[0]:.1f}…{self.ys[-1]:.1f}, Workspace-Offset {ws}")
            self._goto(self.order[0])

        self._run(task, done)

    def _goto(self, ij):
        i, j = ij
        x, y = self.xs[i], self.ys[j]
        prepos = float(self.prepos_var.get())
        start_z = float(self.startz_var.get())
        last = self.last_contact
        p = self.printer
        self.pos_point = None                   # v1.1.2: während der Fahrt keine Markierung
        self._draw_grid()

        def task():
            _, _, z = p.position()
            # wie Firmware: vor dem Wechsel Z anheben (+3 mm über letztem Kontakt)
            travel = (last + 3.0) if last is not None else start_z
            if z < travel:
                p.cmd(f"G0 Z{travel:.2f} F600", timeout=60)
            p.cmd(f"G0 X{x:.2f} Y{y:.2f} F3000", timeout=60)
            if last is not None:
                p.cmd(f"G0 Z{last + prepos:.2f} F300", timeout=60)
            return p.position()

        def done(pos):
            self.current = (i, j)
            self.pos_point = (i, j)             # v1.1.2
            self.z_now = pos[2]

        self._run(task, done)

    def _jog(self, sign):
        self._jog_abs(sign * float(self.step_var.get()))

    def _jog_abs(self, dz):
        # v1.2.5: Z-Fahren jederzeit bei bestehender Verbindung (vorher nur während
        # Messung, Nachmessung, AutoCal oder Sensortest – sonst reagierten die Tasten nicht)
        if not (self.printer and self.printer.connected):
            self.log("Z fahren: nicht verbunden")
            return
        p = self.printer

        def task():
            p.cmd("G91")
            p.cmd(f"G0 Z{dz:.3f} F300", timeout=60)
            p.cmd("G90")
            return p.position()

        self._run(task, self._set_pos)

    def _jog_xy(self, sx, sy):
        """v1.2.5: X/Y relativ fahren, Schrittweite aus der X/Y-Auswahl."""
        if not (self.printer and self.printer.connected):
            self.log("X/Y fahren: nicht verbunden")
            return
        step = float(self.xystep_var.get())
        p = self.printer
        self.pos_point = None                   # Düse verlässt den Rasterpunkt

        def task():
            p.cmd("G91")
            p.cmd(f"G0 X{sx * step:.3f} Y{sy * step:.3f} F1500", timeout=60)
            p.cmd("G90")
            return p.position()

        self._run(task, self._set_pos)

    def _set_pos(self, pos):
        """v1.2.5: Positionsanzeige X/Y/Z nachführen."""
        if pos:
            self.xy_now = (pos[0], pos[1])
            self.z_now = pos[2]

    def _read_pos(self):
        self._run(lambda: self.printer.position(), self._set_pos)   # v1.2.5: auch X/Y

    def _accept(self):
        if self.sensor_test:                    # v1.2.1: Papierkontakt beim Sensortest
            self._sensor_contact()
            return
        if self.autocal is not None:            # v1.2.0: AutoCal-Düsenhöhe übernehmen
            self._autocal_accept()
            return
        if self.remeasure is not None:          # v1.0.7: Nachmessung abschließen
            self._remeasure_accept()
            return
        if self.busy or not self.leveling_started or self.current is None or self.z_now is None:
            return
        self.mesh[self.current] = self.z_now
        self.last_contact = self.z_now
        self.log(f"Punkt I{self.current[0]} J{self.current[1]}: Z = {self.z_now:.3f}")
        missing = [ij for ij in self.order if ij not in self.mesh]
        if missing:
            # nächster Punkt in Schlangenreihenfolge nach dem aktuellen, sonst erster fehlender
            idx = self.order.index(self.current)
            nxt = next((ij for ij in self.order[idx + 1:] if ij not in self.mesh), missing[0])
            self._goto(nxt)
        else:
            self._update_labels()
            self._draw_grid()
            self._jog_abs(3.0)
            messagebox.showinfo("Fertig", "Alle Punkte gemessen.\nPrüfen, dann „Mesh schreiben“.")

    def _on_canvas_click(self, ev):
        if self.busy:
            self.log("Klick ignoriert – Drucker arbeitet noch")
            return
        if self.autocal is not None:            # v1.2.0
            self.log("Erst AutoCal abschließen: Düsenhöhe einstellen, dann Enter")
            return
        if self.sensor_test:                    # v1.2.1
            self.log("Sensortest läuft – erst beenden")
            return
        # v1.0.8: Klick in Drucker-/CSV-Ansicht startet den Editor automatisch
        if self.view in ("printer", "csv") and not self._measuring():
            n = self.printer_n if self.view == "printer" else self.csv_n
            cell = self._cell_at(ev.x, ev.y, n, require_measuring=False)
            if cell:
                self._edit_start()
                if self.view == "edit":
                    self._edit_cell(cell)
            return
        # v1.0.5: im Editor Punkt korrigieren statt anfahren
        if self.view == "edit" and not self._measuring():
            cell = self._cell_at(ev.x, ev.y, self.edit_n, require_measuring=False)
            if cell:
                self._edit_cell(cell)
            return
        if not self.leveling_started:
            return
        cell = self._cell_at(ev.x, ev.y)
        if cell:
            self._goto(cell)

    # ---------------------------------------------------- Konsole (v1.2.2)
    def _console_send(self):
        """Befehl(e) aus der Konsole senden; Antworten erscheinen im Log."""
        text = self.console_var.get().strip()
        if not text:
            return
        if self.busy:
            self.log("Konsole: Drucker arbeitet noch – Befehl nicht gesendet")
            return
        if not (self.printer and self.printer.connected):
            messagebox.showwarning("Nicht verbunden", "Bitte zuerst verbinden.")
            return
        cmds = [c.strip() for c in text.split("|") if c.strip()]
        if not self.console_hist or self.console_hist[-1] != text:
            self.console_hist.append(text)
        self.console_pos = len(self.console_hist)
        self.console_var.set("")
        p = self.printer

        def task():
            for c in cmds:
                # lange Befehle (Referenzfahrt, AutoCal, Heizen) großzügig abwarten
                up = c.upper()
                t = (900 if up.startswith(("M109", "M190")) else
                     2400 if up.startswith("G1029 A") else
                     240 if up.startswith(("G28", "M400")) else 30)
                p.cmd(c, timeout=t)
            # Position nachführen, falls sich etwas bewegt hat
            try:
                return p.position()
            except PrinterError:
                return None

        def done(pos):
            self._set_pos(pos)                  # v1.2.5: auch X/Y

        self._run(task, done)

    def _console_hist(self, step):
        if not self.console_hist:
            return
        self.console_pos = max(0, min(len(self.console_hist), self.console_pos + step))
        self.console_var.set(self.console_hist[self.console_pos] if self.console_pos < len(self.console_hist) else "")
        self.console_entry.icursor("end")

    # -------------------------------------------------- Sensortest (v1.2.1)
    def _sensor_toggle(self):
        """Sensortest starten/beenden.

        Start: G28, Düse über Bettmitte auf Z 50 (sicher über der Platte), dann
        alle 0,7 s M119. Mit Bild runter / Pfeil runter absenken; der Sensor muss
        AUSLÖSEN, bevor die Düse die Karte berührt. Enter bei Papierkontakt
        misst den Abstand Schaltpunkt – Düsenkontakt.
        """
        if self.sensor_test:
            self.sensor_test = False
            self.sensor_btn.config(text="Sensortest")
            self.sensor_lbl.config(text="", bg=self.root.cget("bg"))
            self.log("Sensortest beendet")
            self._jog_abs_force(5.0)
            return
        if self.busy or not (self.printer and self.printer.connected):
            if not self.busy:
                messagebox.showwarning("Nicht verbunden", "Bitte zuerst verbinden.")
            return
        if self._measuring() or self.remeasure is not None or self.autocal is not None:
            messagebox.showinfo("Sensortest", "Erst den laufenden Vorgang abschließen.")
            return
        if not messagebox.askokcancel(
                "Sensortest",
                "Referenzfahrt (G28), danach fährt die Düse über die Bettmitte auf Z 50.\n\n"
                "Dann mit Bild runter (1 mm) bzw. Pfeil runter absenken, Karte unter der Düse.\n"
                "Die Anzeige rechts muss auf AUSGELÖST springen, BEVOR die Karte klemmt.\n"
                "Bei Papierkontakt Enter drücken – das Tool misst den Schaltabstand.\n\n"
                "Ohne Metall unter dem Sensor (z. B. Schraubenschlüssel) kann vorher\n"
                "auch in der Luft getestet werden."):
            return
        p = self.printer
        self.pos_point = None

        def task():
            p.cmd("G28", timeout=240)
            p.cmd("G90")
            p.cmd("G0 Z50 F600", timeout=60)
            p.cmd("G0 X115 Y125 F3000", timeout=60)
            return p.position()

        def done(pos):
            self.z_now = pos[2]
            self.sensor_test = True
            self.sensor_trigger_z = None
            self.sensor_state = None
            self.sensor_btn.config(text="Sensortest beenden")
            self.point_lbl.config(text="SENSORTEST – absenken, Enter bei Papierkontakt")
            self.log("Sensortest läuft – Bild runter = 1 mm, Pfeil runter = Schrittweite")
            self.root.focus_set()
            self.root.after(300, self._sensor_poll)

        self._run(task, done)

    def _sensor_poll(self):
        """M119 abfragen, solange der Sensortest läuft (nicht während Fahrten)."""
        if not self.sensor_test:
            return
        if self.busy or not (self.printer and self.printer.connected):
            self.root.after(300, self._sensor_poll)
            return
        p = self.printer

        def task():
            for t in p.cmd("M119", timeout=5, quiet=True):
                m = RE_PROBE.search(t)
                if m:
                    return m.group(1).upper() == "TRIGGERED"
            return None

        def done(state):
            self._sensor_show(state)
            if self.sensor_test:
                self.root.after(700, self._sensor_poll)

        self._run_quiet(task, done)

    def _sensor_show(self, state):
        self.sensor_state = state
        z = self.z_now
        if state and self.sensor_trigger_z is None and z is not None:
            self.sensor_trigger_z = z           # erster Schaltpunkt beim Absenken
            self.log(f"Sensor AUSGELÖST bei Z {z:.2f}")
        if state is False and self.sensor_trigger_z is not None and z is not None \
                and z > self.sensor_trigger_z + 0.3:
            self.sensor_trigger_z = None        # wieder angehoben -> neu messen
        if state is None:
            self.sensor_lbl.config(text="Sensor: ? (keine M119-Antwort)", bg="#777777", fg="white")
        elif state:
            at = f" (seit Z {self.sensor_trigger_z:.2f})" if self.sensor_trigger_z is not None else ""
            self.sensor_lbl.config(text=f"Sensor: AUSGELÖST{at}", bg="#1f9d3a", fg="white")
        else:
            self.sensor_lbl.config(text="Sensor: offen", bg="#c62828", fg="white")

    def _sensor_contact(self):
        """Enter bei Papierkontakt: Schaltabstand auswerten."""
        if self.busy or self.z_now is None:
            return
        zc = self.z_now
        if self.sensor_trigger_z is None:
            self.log(f"Sensortest: Düsenkontakt bei Z {zc:.2f}, Sensor hat NICHT ausgelöst")
            messagebox.showerror(
                "Sensortest",
                f"Düse berührt die Karte bei Z {zc:.2f}, der Sensor hat aber NICHT ausgelöst.\n\n"
                "→ AutoCal würde in die Platte fahren.\n"
                "Mögliche Ursachen: Sensor sitzt zu hoch, Sensor/Kabel defekt,\n"
                "Platte ohne Stahlblech (Glas, Fremdplatte, Unterlage).\n"
                "Test in der Luft mit Schraubenschlüssel unter dem Sensor grenzt das ein.")
        else:
            d = self.sensor_trigger_z - zc
            verdict = ("in Ordnung" if 0.5 <= d <= 2.0 else
                       "zu knapp – Sensor etwas tiefer setzen" if d < 0.5 else
                       "sehr groß – Sensor sitzt evtl. zu tief")
            self.log(f"Sensortest: Schaltpunkt Z {self.sensor_trigger_z:.2f}, Kontakt Z {zc:.2f}, "
                     f"Abstand {d:.2f} mm ({verdict})")
            messagebox.showinfo(
                "Sensortest",
                f"Sensor schaltet {d:.2f} mm über dem Düsenkontakt – {verdict}.\n"
                "(Richtwert ca. 1 mm)")
        self._jog_abs_force(3.0)

    def _jog_abs_force(self, dz):
        """Z relativ fahren, unabhängig vom Modus (Sensortest-Ende/-Kontakt)."""
        if not (self.printer and self.printer.connected):
            return
        p = self.printer

        def task():
            p.cmd("G91")
            p.cmd(f"G0 Z{dz:.3f} F300", timeout=60)
            p.cmd("G90")
            return p.position()

        self._run(task, lambda pos: setattr(self, "z_now", pos[2]))

    def _run_quiet(self, func, done):
        """Wie _run, aber ohne Fehlerdialog und Sanduhr (für die M119-Abfrage)."""
        if self.busy or not (self.printer and self.printer.connected):
            return
        self.busy = True

        def worker():
            try:
                result = func()
            except Exception as exc:
                result = None
                self.log(f"Sensorabfrage: {exc}")
            self.root.after(0, lambda: self._finish_quiet(result, done))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_quiet(self, result, done):
        self.busy = False
        if not (self.printer and self.printer.connected):
            self.conn_btn.config(text="Verbinden")
            self.sensor_test = False
            self.sensor_btn.config(text="Sensortest")
        done(result)

    # ---------------------------------------------------- AutoCal (v1.2.0)
    def _autocal_start(self):
        """Sensor tastet alle Rasterpunkte an (Firmware G1029 A).

        Ablauf wie die Touchscreen-AutoCal (Snapmaker2-Controller, G1029.cpp):
          G1029 P<n>  Rastergröße setzen
          G1029 A     G28, Sensor tastet alle Punkte an, Düse fährt über die Mitte
          Benutzer senkt die Düse bis die Karte schleift, Enter
          Verrechnung wie compensate_offset(): offset = z_mitte - z_düse,
          alle Punkte -= offset. Anders als G1029 S wird NICHT automatisch
          gespeichert; geschrieben wird per M421, M500 bleibt eigener Schritt.
        """
        if self.busy or not (self.printer and self.printer.connected):
            if not self.busy:
                messagebox.showwarning("Nicht verbunden", "Bitte zuerst verbinden.")
            return
        if self.remeasure is not None or self.autocal is not None or self.sensor_test:   # v1.2.1
            messagebox.showinfo("AutoCal", "Erst den laufenden Vorgang abschließen.")
            return
        n = int(self.grid_var.get())
        if not GRID_MIN <= n <= GRID_MAX:
            messagebox.showwarning("Raster", f"Rastergröße {GRID_MIN}…{GRID_MAX}")
            return
        if self._measuring():
            if not messagebox.askyesno("AutoCal", "Laufende Handmessung verwerfen?"):
                return
            self._discard_session()
        if not messagebox.askokcancel(
                "AutoCal (Sensor)",
                f"Der Sensor tastet jetzt alle {n}×{n} Punkte ab (G28 + G1029 A).\n\n"
                "• Sensor sitzt ca. 1 mm über der Düsenspitze?\n"
                "• Druckplatte aufgelegt, Düse sauber und kalt?\n"
                "• Hand am Netzschalter – Düse darf die Platte nie berühren!\n\n"
                "Das aktuelle Mesh wird vorher gesichert. Dauer je nach Raster einige Minuten."):
            return
        bed = int(self.bed_var.get())
        p = self.printer
        self.pos_point = None
        self._draw_grid()

        def task():
            backup = self._backup_mesh()
            ws = p.workspace_offset()
            if bed > 0:
                p.cmd(f"M190 S{bed}", timeout=900)
            grid_lines = p.cmd(f"G1029 P{n}", timeout=15)
            # G1029 A homt selbst und tastet alle Punkte an – kann lange dauern
            lines = p.cmd("G1029 A", timeout=60 * (5 + n * n // 4))
            if any("fail" in t.lower() or "cannot" in t.lower() for t in lines):
                raise PrinterError("AutoCal fehlgeschlagen: " +
                                   next(t for t in lines if "fail" in t.lower() or "cannot" in t.lower()))
            pos = p.position()                  # Düse über der Mitte, Leveling aus
            mesh, n_pr, _ = parse_m420v(p.cmd("M420 V", timeout=10))
            if n_pr != n or len(mesh) != n * n:
                raise PrinterError(f"Nach AutoCal {len(mesh)} Werte im Raster {n_pr}×{n_pr} – erwartet {n}×{n}.")
            gx = gy = None
            for t in grid_lines:
                mx, my = RE_GRID_X.match(t), RE_GRID_Y.match(t)
                if mx:
                    gx = (float(mx.group(1)), float(mx.group(2)))
                if my:
                    gy = (float(my.group(1)), float(my.group(2)))
            return ws, pos, mesh, gx, gy, backup

        def done(res):
            ws, pos, mesh, gx, gy, backup = res
            self.ws_offset = ws
            self.remeasure_homed = True         # G1029 A hat referenziert
            if gx and gy:
                self.xs = [gx[0] + ws[0] + i * gx[1] for i in range(n)]
                self.ys = [gy[0] + ws[1] + j * gy[1] for j in range(n)]
            c = (n // 2, n // 2)                # wie Firmware: GRID_MAX_POINTS / 2
            self.autocal = {"mesh": mesh, "n": n, "center": c,
                            "backup": backup or {}, "backup_n": int(round(len(backup or {}) ** 0.5))}
            self.printer_mesh, self.printer_n, self.printer_leveling = mesh, n, False
            self.view = "printer"
            self.pos_point = c
            self.z_now = pos[2]
            self.point_lbl.config(
                text=f"AUTOCAL: Düse über Mitte I{c[0]} J{c[1]} – Karte unterlegen,\n"
                     "absenken bis sie leicht schleift, dann Enter")
            zs = list(mesh.values())
            self.log(f"AutoCal: {n}×{n} angetastet, Spanne {max(zs) - min(zs):.3f} mm "
                     f"– jetzt Düsenhöhe in der Mitte einstellen")
            self.root.focus_set()

        self._run(task, done)

    def _autocal_accept(self):
        """Düsenhöhe übernehmen, Mesh verrechnen und schreiben (ohne M500) – oder verwerfen."""
        if self.busy or self.z_now is None or self.autocal is None:
            return
        ac = self.autocal
        mesh, n, c = ac["mesh"], ac["n"], ac["center"]
        z_nozzle_raw = self.z_now - self.ws_offset[2]
        offset = mesh[c] - z_nozzle_raw          # compensate_offset(): z_mitte - z_düse
        new = {ij: round(z - offset, 3) for ij, z in mesh.items()}
        zs = list(new.values())
        choice = messagebox.askyesnocancel(
            "AutoCal abschließen",
            f"Düse in der Mitte bei Z {self.z_now:.3f}\n"
            f"Sensor → Düse: {offset:+.3f} mm auf alle Punkte\n"
            f"Ergebnis: min {min(zs):.3f}  max {max(zs):.3f}  Spanne {max(zs) - min(zs):.3f} mm\n\n"
            "Ja = Mesh schreiben (noch ohne M500)\n"
            "Nein = AutoCal verwerfen, vorheriges Mesh wiederherstellen\n"
            "Abbrechen = weiter Düsenhöhe einstellen")
        if choice is None:
            return
        p = self.printer
        backup, bn = ac["backup"], ac["backup_n"]
        self.autocal = None
        self.pos_point = None

        def task_write():
            for (i, j), z in sorted(new.items()):
                p.cmd(f"M421 I{i} J{j} Z{z:.3f}")
            p.cmd("G91")
            p.cmd("G0 Z3 F300", timeout=60)
            p.cmd("G90")
            p.cmd("M420 S1")
            # Ergebnis als CSV sichern (logische Z = roh + M206 Z)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = OUTPUT_DIR / f"snapmaker_mesh_manual_{stamp}_autocal.csv"
            wz = self.ws_offset[2]
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(["I", "J", "X", "Y", "Z_logisch"])
                for (i, j), z in sorted(new.items()):
                    xs = f"{self.xs[i]:.2f}" if len(self.xs) == n else ""
                    ys = f"{self.ys[j]:.2f}" if len(self.ys) == n else ""
                    w.writerow([i, j, xs, ys, f"{z + wz:.3f}"])
            self.log(f"AutoCal gesichert: {path}")
            return p.cmd("M420 V", timeout=10)

        def task_restore():
            p.cmd("G91")
            p.cmd("G0 Z3 F300", timeout=60)
            p.cmd("G90")
            if backup and bn * bn == len(backup):
                p.cmd(f"G1029 P{bn}", timeout=15)
                p.cmd("M420 S0")
                for (i, j), z in sorted(backup.items()):
                    p.cmd(f"M421 I{i} J{j} Z{z:.3f}")
                p.cmd("M420 S1")
                self.log("AutoCal verworfen – vorheriges Mesh wiederhergestellt")
            else:
                self.log("AutoCal verworfen – kein Backup lesbar: Drucker aus/ein lädt das gespeicherte Mesh")
            return p.cmd("M420 V", timeout=10)

        def done_write(lines):
            self._take_printer_mesh(lines)
            self.point_lbl.config(text="AutoCal geschrieben – prüfen, ggf. Punkte korrigieren, dann M500")
            messagebox.showinfo("AutoCal", "Mesh ist aktiv (noch nicht dauerhaft).\n"
                                           "Prüfen, dann „Dauerhaft speichern (M500)“.")

        def done_restore(lines):
            self._take_printer_mesh(lines)
            self.point_lbl.config(text="AutoCal verworfen")

        if choice:
            self.log(f"AutoCal: Düsenhöhe Z {self.z_now:.3f}, Verrechnung {offset:+.3f} mm")
            self._run(task_write, done_write)
        else:
            self._run(task_restore, done_restore)

    # ------------------------------------------------- Zielwert-Eingabe (v1.1.3)
    def _on_canvas_right_click(self, ev):
        """Rechtsklick auf ein Quadrat: Punkt für die Zielwert-Eingabe wählen."""
        if self.busy:
            self.log("Rechtsklick ignoriert – Drucker arbeitet noch")
            return
        if self.autocal is not None:            # v1.2.0
            self.log("Erst AutoCal abschließen: Düsenhöhe einstellen, dann Enter")
            return
        if self.sensor_test:                    # v1.2.1
            self.log("Sensortest läuft – erst beenden")
            return
        if self._measuring():
            self.log("Zielwert-Eingabe erst nach der Messung (Editor)")
            return
        if self.remeasure is not None:
            messagebox.showinfo("Zielwert", "Erst die laufende Nachmessung mit Enter abschließen.")
            return
        if self.view in ("printer", "csv"):
            n = self.printer_n if self.view == "printer" else self.csv_n
        elif self.view == "edit":
            n = self.edit_n
        else:
            return
        cell = self._cell_at(ev.x, ev.y, n, require_measuring=False)
        if not cell:
            return
        if self.view != "edit":
            self._edit_start()                  # Arbeitskopie aus Drucker-Mesh oder CSV
            if self.view != "edit":
                return
        self.target_cell = cell
        i, j = cell
        cur, orig = self.edit_mesh[cell], self.edit_orig[cell]
        self.target_lbl.config(text=f"Punkt I{i} J{j}\naktuell {cur:.3f}   (Original {orig:.3f})")
        self.target_entry.config(state="normal")
        self.target_btn.config(state="normal")
        self.target_var.set(f"{cur:.3f}")
        self.target_entry.focus_set()
        self.target_entry.select_range(0, "end")
        self._draw_grid()

    def _target_apply(self):
        """Eingegebenen Zielwert auf den gewählten Punkt anwenden (wie Editor-Eingabe)."""
        ij = self.target_cell
        if ij is None or self.view != "edit" or ij not in self.edit_mesh:
            self.log("Zielwert: kein Punkt im Editor gewählt – Rechtsklick auf ein Quadrat")
            return
        s = self.target_var.get().strip().replace(",", ".")
        if not s:
            return
        old, orig = self.edit_mesh[ij], self.edit_orig[ij]
        try:
            new = old + float(s) if s[0] in "+-" else float(s)
        except ValueError:
            messagebox.showerror("Eingabe", f"Ungültiger Wert: {s}")
            return
        if abs(new - orig) > 0.5 and not messagebox.askyesno(
                "Große Änderung",
                f"{new - orig:+.3f} mm gegenüber dem Original – wirklich setzen?"):
            return
        self.edit_mesh[ij] = round(new, 3)
        self.log(f"Zielwert I{ij[0]} J{ij[1]}: {old:.3f} -> {new:.3f}")
        self.target_lbl.config(text=f"Punkt I{ij[0]} J{ij[1]}\naktuell {new:.3f}   (Original {orig:.3f})")
        self.target_var.set(f"{new:.3f}")
        self.target_entry.select_range(0, "end")
        self._update_labels()
        self._draw_grid()

    def _target_clear(self):
        """Zielwert-Eingabe schließen, Fokus zurück ans Hauptfenster (Pfeiltasten = Z)."""
        self.target_cell = None
        self.target_var.set("")
        self.target_lbl.config(text="kein Punkt gewählt")
        self.target_entry.config(state="disabled")
        self.target_btn.config(state="disabled")
        self.root.focus_set()
        self._draw_grid()

    # ------------------------------------------------------ Gitter-Editor (v1.0.5)
    def _edit_start(self):
        """Angezeigtes Gitter (Drucker-Mesh oder CSV) als Arbeitskopie übernehmen."""
        if self.autocal is not None:            # v1.2.0
            messagebox.showinfo("Editor", "Erst AutoCal abschließen: Düsenhöhe einstellen, dann Enter.")
            return
        if self._measuring():
            # v1.0.8: unvollständige Messung verwerfen statt blockieren
            if not messagebox.askyesno(
                    "Editor", f"Laufende Messung ({len(self.mesh)}/{self.n * self.n} Punkte) verwerfen?"):
                return
            self._discard_session()
        if self.view == "csv" and self.csv_mesh:
            # CSV enthält logische Z; Umrechnung erfolgt beim Schreiben (M206 Z)
            src, n, name, logical = self.csv_mesh, self.csv_n, f"CSV {self.csv_name}", True
        elif self.printer_mesh:
            src, n, name, logical = self.printer_mesh, self.printer_n, "Drucker-Mesh", False
        else:
            messagebox.showinfo("Editor", "Zuerst „Mesh anzeigen“ oder „CSV anzeigen…“.")
            return
        self.edit_mesh = dict(src)
        self.edit_orig = dict(src)
        self.edit_n = n
        self.edit_src = name
        self.edit_logical = logical
        self.edit_shift = 0.0                   # v1.1.1: neue Arbeitskopie ohne Offset
        self.target_cell = None                 # v1.1.3: Auswahl gilt nur für diese Kopie
        self.view = "edit"
        self.log(f"Editor: {n}×{n} aus {name} – Punkt anklicken zum Korrigieren")
        self._update_labels()
        self._draw_grid()

    def _edit_cell(self, ij):
        """Wert setzen: absolut (18.65) oder relativ (+0.05 / -0.03).

        v1.0.7: vorher Auswahl – mit Unterlegkarte nachmessen oder Wert eingeben.
        """
        i, j = ij
        if self.remeasure is not None:
            messagebox.showinfo("Nachmessen", "Erst die laufende Nachmessung mit Enter abschließen.")
            return
        choice = messagebox.askyesnocancel(
            f"Punkt I{i} J{j}",
            "Ja  = mit Unterlegkarte nachmessen (Drucker fährt den Punkt an)\n"
            "Nein = Wert eingeben (absolut oder relativ)")
        if choice is None:
            return
        if choice:
            self._remeasure_start(ij)
            return
        old = self.edit_mesh[ij]
        orig = self.edit_orig[ij]
        s = simpledialog.askstring(
            "Punkt korrigieren",
            f"Punkt I{i} J{j}\naktuell {old:.3f}   (ursprünglich {orig:.3f})\n\n"
            "Neuer Wert absolut (z. B. 18.65)\noder relativ (z. B. +0.05 / -0.03).\n"
            "Höherer Wert = Düse druckt dort höher.",
            parent=self.root)
        if not s:
            return
        s = s.strip().replace(",", ".")
        try:
            new = old + float(s) if s[0] in "+-" else float(s)
        except ValueError:
            messagebox.showerror("Eingabe", f"Ungültiger Wert: {s}")
            return
        if abs(new - orig) > 0.5 and not messagebox.askyesno(
                "Große Änderung",
                f"{new - orig:+.3f} mm gegenüber dem Original – wirklich setzen?"):
            return
        self.edit_mesh[ij] = round(new, 3)
        self.log(f"Editor I{i} J{j}: {old:.3f} -> {new:.3f}")
        self._update_labels()
        self._draw_grid()

    def _edit_shift_all(self):
        """v1.1.0: alle Punkte des Editors um denselben Offset verschieben.

        Positiver Offset = ganze Ebene höher = Düse druckt überall höher (mehr Abstand).
        Negativer Offset = ganze Ebene tiefer = Düse näher an der Platte.
        Geschrieben wird erst mit „Bearbeitetes Gitter schreiben“.
        """
        if self.busy:
            return
        if self.remeasure is not None:
            messagebox.showinfo("Verschieben", "Erst die laufende Nachmessung mit Enter abschließen.")
            return
        if self.view != "edit":
            self._edit_start()                  # aus angezeigtem Drucker-Mesh oder CSV
            if self.view != "edit":
                return
        # v1.1.1: Offset gilt gegenüber dem angezeigten Originalgitter, nicht kumulativ.
        # Einzelkorrekturen bleiben erhalten: neu = aktuell + (neuer Offset - alter Offset)
        s = simpledialog.askstring(
            "Ganzes Gitter verschieben",
            f"Offset für alle {self.edit_n * self.edit_n} Punkte in mm,\n"
            "bezogen auf das angezeigte Originalgitter\n"
            f"(aktuell {self.edit_shift:+.3f}; 0 = Offset zurücknehmen)\n\n"
            "z. B. +0.05 = überall höher, -0.03 = überall tiefer:",
            initialvalue=f"{self.edit_shift:+.3f}",
            parent=self.root)
        if not s:
            return
        s = s.strip().replace(",", ".")
        try:
            off = float(s)
        except ValueError:
            messagebox.showerror("Eingabe", f"Ungültiger Wert: {s}")
            return
        delta = off - self.edit_shift           # v1.1.1: nur die Differenz anwenden
        if abs(delta) < 1e-9:
            return
        if abs(off) > 0.5 and not messagebox.askyesno(
                "Großer Offset", f"{off:+.3f} mm gegenüber dem Original – wirklich?"):
            return
        for ij in self.edit_mesh:
            self.edit_mesh[ij] = round(self.edit_mesh[ij] + delta, 3)
        self.edit_shift = off
        self.log(f"Editor: Gitter-Offset {off:+.3f} mm gegenüber Original "
                 "– prüfen, dann „Bearbeitetes Gitter schreiben“")
        self._update_labels()
        self._draw_grid()

    def _remeasure_start(self, ij):
        """v1.0.7: Punkt aus dem gespeicherten Raster anfahren, Leveling aus.

        G1029 W I<i> J<j> fährt (bei aktivem Leveling) auf den Rasterpunkt und
        Z 13 über dem Bett – ohne das Mesh zurückzusetzen (anders als G1029 P).
        Danach M420 S0: Marlin hält die reale Position, Z wird zur Rohhöhe.
        """
        # v1.0.9: CSV als Grundlage erlaubt; Rastergröße wird im Task am Drucker geprüft
        i, j = ij
        n_edit = self.edit_n
        home = not self.remeasure_homed
        if home and not messagebox.askokcancel(
                "Referenzfahrt", "Für das Anfahren ist zuerst eine Referenzfahrt (G28) nötig. Fortfahren?"):
            return
        p = self.printer
        self.pos_point = None                   # v1.1.2: während der Fahrt keine Markierung
        self._draw_grid()

        def task():
            ws = p.workspace_offset()
            # v1.0.9: G1029 W nutzt das im Drucker gespeicherte Raster -> Größe muss passen
            _, n_pr, _ = parse_m420v(p.cmd("M420 V", timeout=10))
            if n_pr != n_edit:
                raise PrinterError(
                    f"Raster im Drucker {n_pr}×{n_pr}, im Editor {n_edit}×{n_edit} – "
                    "Punkt-Koordinaten passen nicht. Erst das Gitter schreiben, dann nachmessen.")
            if home:
                p.cmd("G28", timeout=240)       # aktiviert Leveling (Firmware)
            p.cmd("G90")
            p.cmd("M420 S1")                    # Anfahrt über dem Bett, nicht in Rohhöhe
            p.cmd("G0 Z15 F600", timeout=60)
            p.cmd(f"G1029 W I{i} J{j}", timeout=60)
            p.cmd("M420 S0")                    # ab jetzt Z = reale Düsenhöhe
            return ws, p.position()

        def done(res):
            ws, pos = res
            self.ws_offset = ws
            self.remeasure_homed = True
            self.remeasure = (i, j)
            self.pos_point = (i, j)             # v1.1.2
            self.z_now = pos[2]
            self.point_lbl.config(
                text=f"NACHMESSEN I{i} J{j}  (X {pos[0]:.1f}, Y {pos[1]:.1f}) – "
                     "absenken bis Karte leicht schleift, dann Enter")
            self.log(f"Nachmessen I{i} J{j}: Düse bei X {pos[0]:.2f} Y {pos[1]:.2f}, Z {pos[2]:.2f}")

        self._run(task, done)

    def _remeasure_accept(self):
        """v1.0.7: gemessene Höhe in den Editor übernehmen, Düse heben, Leveling ein."""
        if self.busy or self.z_now is None:
            return
        ij = self.remeasure
        raw = self.z_now - self.ws_offset[2]    # logisch -> roh (z_values)
        # v1.0.9: Editor-Werte aus CSV sind logisch, aus dem Drucker roh
        val = self.z_now if self.edit_logical else raw
        old = self.edit_mesh[ij]
        if abs(val - self.edit_orig[ij]) > 0.5 and not messagebox.askyesno(
                "Große Abweichung",
                f"Gemessen {val:.3f}, Original {self.edit_orig[ij]:.3f} "
                f"({val - self.edit_orig[ij]:+.3f} mm) – übernehmen?"):
            return
        # v1.1.1: Messwert ist die reale Höhe; aktiver Gitter-Offset wird mit angewendet
        if abs(self.edit_shift) > 1e-9:
            self.log(f"Gitter-Offset {self.edit_shift:+.3f} auf Messwert angewendet")
        val += self.edit_shift
        self.edit_mesh[ij] = round(val, 3)
        self.log(f"Nachgemessen I{ij[0]} J{ij[1]}: {old:.3f} -> {val:.3f}")
        self.remeasure = None
        p = self.printer

        def task():
            p.cmd("G91")
            p.cmd("G0 Z3 F300", timeout=60)
            p.cmd("G90")
            p.cmd("M420 S1")
            return p.position()

        def done(pos):
            self.z_now = pos[2]
            self.point_lbl.config(text="Nachmessung übernommen – weiteren Punkt anklicken "
                                       "oder „Bearbeitetes Gitter schreiben“")

        self._run(task, done)

    def _edit_write(self):
        """Arbeitskopie komplett ins Mesh schreiben (G1029 P, M421 je Punkt, M420 S1)."""
        if self.view != "edit" or not self.edit_mesh:
            messagebox.showinfo("Editor", "Zuerst „Angezeigtes Gitter bearbeiten“.")
            return
        if self.remeasure is not None:          # v1.0.7
            messagebox.showinfo("Editor", "Erst die laufende Nachmessung mit Enter abschließen.")
            return
        changed = [ij for ij in self.edit_mesh if abs(self.edit_mesh[ij] - self.edit_orig[ij]) > 1e-9]
        if not messagebox.askokcancel(
                "Gitter schreiben",
                f"{self.edit_n}×{self.edit_n} Punkte schreiben, davon {len(changed)} geändert.\n"
                "(Noch ohne M500 – danach prüfen und dauerhaft speichern.)"):
            return
        mesh, n, logical = dict(self.edit_mesh), self.edit_n, self.edit_logical
        p = self.printer

        def task():
            wz = p.workspace_offset()[2]        # v1.0.6: robust (M503 / M2000)
            p.cmd(f"G1029 P{n}", timeout=15)
            p.cmd("M420 S0")
            for (i, j), z in sorted(mesh.items()):
                raw = z - wz if logical else z
                p.cmd(f"M421 I{i} J{j} Z{raw:.3f}")
            p.cmd("M420 S1")
            # Bearbeitung als CSV sichern (logische Z = roh + M206 Z)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = OUTPUT_DIR / f"snapmaker_mesh_manual_{stamp}_edit.csv"
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(["I", "J", "X", "Y", "Z_logisch"])
                for (i, j), z in sorted(mesh.items()):
                    zl = z if logical else z + wz
                    xs = f"{self.xs[i]:.2f}" if len(self.xs) == n else ""
                    ys = f"{self.ys[j]:.2f}" if len(self.ys) == n else ""
                    w.writerow([i, j, xs, ys, f"{zl:.3f}"])
            self.log(f"Bearbeitung gesichert: {path}")
            return p.cmd("M420 V", timeout=10)

        def done(lines):
            self._take_printer_mesh(lines)
            messagebox.showinfo("Gitter geschrieben",
                                "Mesh ist aktiv (noch nicht dauerhaft).\n"
                                "Prüfen, dann „Dauerhaft speichern (M500)“.")

        self._run(task, done)

    def _write_mesh(self):
        if len(self.mesh) != self.n * self.n or not self.leveling_started:
            messagebox.showwarning("Mesh", "Noch nicht alle Punkte gemessen.")
            return
        zs = list(self.mesh.values())
        span = max(zs) - min(zs)
        if span > 2.0 and not messagebox.askyesno(
                "Große Abweichung",
                f"Spanne {span:.2f} mm ist ungewöhnlich groß – Messfehler?\nTrotzdem schreiben?"):
            return
        wz = self.ws_offset[2]
        p = self.printer

        def task():
            self._save_csv()
            for (i, j), z in sorted(self.mesh.items()):
                raw = z - wz                       # z_values sind Rohkoordinaten
                p.cmd(f"M421 I{i} J{j} Z{raw:.3f}")
            p.cmd("M420 S1")
            return p.cmd("M420 V", timeout=10)

        def done(lines):
            self._take_printer_mesh(lines)      # v1.0.2: geschriebenes Mesh anzeigen
            messagebox.showinfo(
                "Mesh geschrieben",
                "Mesh ist aktiv (noch nicht dauerhaft).\n"
                "Kontrolle: Log prüfen, dann „Dauerhaft speichern (M500)“.")

        self._run(task, done)

    def _load_csv(self):
        """v1.0.4: CSV wählen und laden -> (mesh, n, dateiname) oder None."""
        path = filedialog.askopenfilename(
            title="Messung (CSV) wählen", initialdir=str(OUTPUT_DIR),
            filetypes=[("Messwerte", "snapmaker_mesh_manual_*.csv"), ("CSV", "*.csv")])
        if not path:
            return None
        mesh = {}
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh, delimiter=";"):
                    mesh[(int(row["I"]), int(row["J"]))] = float(row["Z_logisch"])
        except (OSError, KeyError, ValueError) as exc:
            messagebox.showerror("CSV", f"Datei nicht lesbar: {exc}")
            return None
        n = int(round(len(mesh) ** 0.5))
        if n < GRID_MIN or n * n != len(mesh) or any((i, j) not in mesh for i in range(n) for j in range(n)):
            messagebox.showerror("CSV", f"Unvollständiges Raster ({len(mesh)} Punkte).")
            return None
        # im Raster anzeigen
        self.csv_mesh, self.csv_n, self.csv_name = mesh, n, Path(path).name
        self.view = "csv"
        self._update_labels()
        self._draw_grid()
        return mesh, n, Path(path).name

    def _discard_session(self):
        """v1.0.8: laufende (unvollständige) Messung verwerfen."""
        self.leveling_started = False
        self.mesh = {}
        self.current = None
        self.pos_point = None                   # v1.1.2
        self.log("Laufende Messung verworfen.")

    def _view_csv(self):
        """v1.0.4: CSV nur anzeigen – keine Verbindung nötig, nichts wird geschrieben."""
        if self.busy:
            return
        if self._load_csv():
            self.log(f"CSV angezeigt: {self.csv_name}")

    def _write_from_csv(self):
        """v1.0.3: CSV einer früheren Messung laden und ins Mesh schreiben.

        Ablauf: G1029 P<n> (Raster + Koordinaten der Firmware setzen), M420 S0,
        M421 je Punkt, M420 S1, M420 V. Keine Bewegung, keine Referenzfahrt nötig.
        """
        if self.busy:
            return
        if not (self.printer and self.printer.connected):
            messagebox.showwarning("Nicht verbunden", "Bitte zuerst verbinden.")
            return
        loaded = self._load_csv()           # v1.0.4: lädt und zeigt das Raster an
        if not loaded:
            return
        mesh, n, name = loaded
        zs = list(mesh.values())
        if not messagebox.askokcancel(
                "Mesh schreiben",
                f"{n}×{n} Punkte aus\n{name}\n"
                f"min {min(zs):.3f}  max {max(zs):.3f}  Spanne {max(zs) - min(zs):.3f} mm\n\n"
                "Ins Mesh des Druckers schreiben (noch ohne M500)?"):
            return
        p = self.printer

        def task():
            wz = p.workspace_offset()[2]        # v1.0.6: robust (M503 / M2000)
            p.cmd(f"G1029 P{n}", timeout=15)
            p.cmd("M420 S0")
            for (i, j), z in sorted(mesh.items()):
                p.cmd(f"M421 I{i} J{j} Z{z - wz:.3f}")
            p.cmd("M420 S1")
            return p.cmd("M420 V", timeout=10)

        def done(lines):
            self._take_printer_mesh(lines)
            messagebox.showinfo("Mesh geschrieben",
                                "Mesh ist aktiv (noch nicht dauerhaft).\n"
                                "Werte im Raster prüfen, dann „Dauerhaft speichern (M500)“.")

        self._run(task, done)

    def _save_eeprom(self):
        if not messagebox.askokcancel("M500", "Aktuelle Einstellungen inkl. Mesh dauerhaft speichern?"):
            return
        self._run(lambda: self.printer.cmd("M500", timeout=15),
                  lambda _: messagebox.showinfo("Gespeichert", "M500 ausgeführt."))

    def _show_mesh(self):
        # v1.0.2: Ergebnis nicht nur loggen, sondern im Raster anzeigen
        self._run(lambda: self.printer.cmd("M420 V", timeout=10), self._take_printer_mesh)

    def _take_printer_mesh(self, lines):
        """v1.0.2: M420-V-Ergebnis übernehmen; Anzeige wählt _display_source()."""
        mesh, n, enabled = parse_m420v(lines or [])
        if not mesh:
            self.log("M420 V: kein Raster erkannt.")
            return
        self.printer_mesh, self.printer_n, self.printer_leveling = mesh, n, enabled
        self.view = "printer"                   # v1.0.4
        if self._measuring() and not self.busy and messagebox.askyesno(
                "Anzeige", "Unvollständige Messung verwerfen und Drucker-Mesh anzeigen?"):
            self._discard_session()             # v1.0.8
        state = {True: "ON", False: "OFF", None: "?"}[enabled]
        self.log(f"Mesh im Drucker: {n}×{n}, Leveling {state}")

    # -------------------------------------------------------- Dateiausgabe
    def _backup_mesh(self):
        lines = self.printer.cmd("M420 V", timeout=10)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = OUTPUT_DIR / f"snapmaker_mesh_backup_{stamp}.txt"
        # v1.0.2: Auswertung über parse_m420v() (Zeile = J, Spalte = I)
        mesh, _, _ = parse_m420v(lines)
        restore = [f"M421 I{i} J{j} Z{z:.3f}" for (i, j), z in sorted(mesh.items())]
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("; Snapmaker Mesh-Backup (M420 V)\n")
            fh.write("\n".join("; " + t for t in lines) + "\n\n")
            fh.write("; Wiederherstellen (Rastergröße muss gleich sein; danach M420 S1, M500):\n")
            fh.write("\n".join(restore) + "\n")
        self.log(f"Backup: {path}")
        return mesh                             # v1.2.0: für Wiederherstellung bei AutoCal-Abbruch

    def _save_csv(self):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = OUTPUT_DIR / f"snapmaker_mesh_manual_{stamp}.csv"
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["I", "J", "X", "Y", "Z_logisch"])
            for (i, j), z in sorted(self.mesh.items()):
                w.writerow([i, j, f"{self.xs[i]:.2f}", f"{self.ys[j]:.2f}", f"{z:.3f}"])
        self.log(f"Messwerte: {path}")

    # -------------------------------------------------------------- Anzeige
    def _measuring(self):
        """v1.0.2: True, solange eine Messung läuft und noch Punkte fehlen."""
        return self.leveling_started and len(self.mesh) < self.n * self.n

    def _display_source(self):
        """v1.0.2: (mesh, n, titel) für die Anzeige – laufende Messung hat Vorrang."""
        if self._measuring():
            return self.mesh, self.n, "Messung (diese Sitzung)"
        if self.view == "edit" and self.edit_mesh:      # v1.0.5
            shift = f", Offset {self.edit_shift:+.3f}" if abs(self.edit_shift) > 1e-9 else ""   # v1.1.1
            return self.edit_mesh, self.edit_n, f"EDITOR ({self.edit_src}{shift}) – Punkt anklicken"
        if self.view == "csv" and self.csv_mesh:        # v1.0.4
            return self.csv_mesh, self.csv_n, f"CSV: {self.csv_name}"
        if not self.printer_mesh:
            return self.mesh, self.n, "Messung (diese Sitzung)"
        state = {True: "ON", False: "OFF", None: "?"}[self.printer_leveling]
        return self.printer_mesh, self.printer_n, f"Mesh im Drucker (M420 V) – Leveling {state}"

    def _layout(self, n=None):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        size = min(w, h) - 40
        cell = size / max(n or self.n, 1)
        ox, oy = (w - size) / 2, (h - size) / 2
        return ox, oy, cell

    def _cell_at(self, px, py, n=None, require_measuring=True):
        # v1.0.5: Rastergröße und Messzwang als Parameter (für den Editor)
        n = n or self.n
        if require_measuring and (not self.xs or not self._measuring()):
            return None                         # v1.0.2: Klick nur während der Messung
        ox, oy, cell = self._layout(n)
        i = int((px - ox) // cell)
        jr = int((py - oy) // cell)
        if 0 <= i < n and 0 <= jr < n:
            return i, n - 1 - jr               # J=0 unten (vorn) darstellen
        return None

    def _draw_grid(self):
        c = self.canvas
        c.delete("all")
        mesh, n, title = self._display_source()   # v1.0.2: Sitzung oder Drucker-Mesh
        if not n or (not self.xs and not mesh):
            c.create_text(c.winfo_width() / 2, c.winfo_height() / 2, fill="#aaa",
                          text="Verbinden, dann „Start“ oder „Mesh anzeigen“", font=("Segoe UI", 12))
            return
        ox, oy, cell = self._layout(n)
        c.create_text(ox, oy - 12, anchor="w", fill="#ddd", text=title, font=("Segoe UI", 9, "bold"))
        zs = list(mesh.values())
        zmin, zmax = (min(zs), max(zs)) if zs else (0, 0)
        for j in range(n):
            for i in range(n):
                x0 = ox + i * cell
                y0 = oy + (n - 1 - j) * cell
                z = mesh.get((i, j))
                if z is None:
                    fill = "#3a3a3a"
                else:
                    t = 0.5 if zmax == zmin else (z - zmin) / (zmax - zmin)
                    # blau (tief) -> grün -> rot (hoch)
                    r = int(255 * max(0, 2 * t - 1))
                    b = int(255 * max(0, 1 - 2 * t))
                    g = int(255 * (1 - abs(2 * t - 1)))
                    fill = f"#{r:02x}{g:02x}{b:02x}"
                outline = "#ffffff" if self.current == (i, j) else "#111"
                width = 3 if self.current == (i, j) else 1
                # v1.0.5: geänderte Punkte im Editor gelb umranden
                edited = (self.view == "edit" and (i, j) in self.edit_orig and z is not None
                          and abs(z - self.edit_orig[(i, j)]) > 1e-9)
                if edited:
                    outline, width = "#ffd400", 4
                # v1.1.2: Punkt unter der Düse eigens einfärben (violett, nicht in der Farbskala)
                here = self.pos_point == (i, j)
                if here:
                    fill, outline, width = "#a000ff", "#ffffff", 5
                c.create_rectangle(x0 + 2, y0 + 2, x0 + cell - 2, y0 + cell - 2,
                                   fill=fill, outline=outline, width=width)
                # v1.1.3: per Rechtsklick gewählten Punkt türkis gestrichelt umranden
                if self.view == "edit" and self.target_cell == (i, j):
                    c.create_rectangle(x0 + 6, y0 + 6, x0 + cell - 6, y0 + cell - 6,
                                       outline="#00e5ff", width=3, dash=(6, 3))
                fmt = "{:.3f}" if self.view == "edit" else "{:.2f}"   # v1.0.5: Editor 3 Stellen
                label = fmt.format(z) if z is not None else f"{i},{j}"
                if edited:                         # v1.0.5: Änderung mit anzeigen
                    label += f"\n({z - self.edit_orig[(i, j)]:+.2f})"
                if here:                           # v1.1.2
                    label = "▼ Düse\n" + label
                c.create_text(x0 + cell / 2, y0 + cell / 2, text=label,
                              fill="#fff" if here else ("#000" if z is not None else "#bbb"),
                              font=("Consolas", max(7, int(cell / 6)), "bold" if here else "normal"))
        c.create_text(ox, oy + n * cell + 12, anchor="w", fill="#888",
                      text="vorn = unten (J=0)   links = X klein (I=0)", font=("Segoe UI", 8))

    def _update_labels(self):
        if self.current and self.remeasure is None and self.view != "edit" \
                and len(self.xs) > self.current[0] and len(self.ys) > self.current[1]:
            i, j = self.current
            self.point_lbl.config(
                text=f"Punkt I{i} J{j}  (X {self.xs[i]:.1f}, Y {self.ys[j]:.1f})   "
                     f"{len(self.mesh)}/{self.n * self.n} gemessen")
        if self.z_now is not None:
            self.z_lbl.config(text=f"Z = {self.z_now:7.3f}")
        if self.xy_now is not None:             # v1.2.5
            self.xy_lbl.config(text=f"X = {self.xy_now[0]:7.2f}   Y = {self.xy_now[1]:7.2f}")
        mesh, _, _ = self._display_source()     # v1.0.2: Statistik zur angezeigten Quelle
        if mesh:
            zs = list(mesh.values())
            self.stats_lbl.config(text=f"min {min(zs):.3f}   max {max(zs):.3f}\n"
                                       f"Spanne {max(zs) - min(zs):.3f} mm")

    def _on_close(self):
        if self.printer:
            self.printer.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    try:
        ttk.Style().theme_use("vista" if sys.platform == "win32" else "clam")
    except tk.TclError:
        pass
    LevelingApp(root)
    _fit_window(root)                       # v1.2.3
    root.mainloop()


def _fit_window(root):
    """v1.2.3: Fenster in den Arbeitsbereich einpassen (nicht unter die Taskleiste)."""
    root.minsize(820, 560)
    root.update_idletasks()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    x0, y0, x1, y1 = 0, 0, sw, sh
    if sys.platform == "win32":
        # v1.2.4: Arbeitsbereich (ohne fest angezeigte Taskleiste) abfragen und unten
        # zusätzlich Platz lassen – eine automatisch ausgeblendete Taskleiste würde sich
        # sonst bei maximiertem Fenster über den unteren Rand legen
        try:
            import ctypes
            from ctypes import wintypes
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
                x0, y0, x1, y1 = rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    # Fensterrahmen + Titelleiste (~40 px) und ein Rand von ~60 px unten freihalten
    w = max(820, min(x1 - x0 - 20, 1600))
    h = max(560, min(y1 - y0 - 110, 1000))
    root.geometry(f"{w}x{h}+{x0 + 10}+{y0 + 10}")


if __name__ == "__main__":
    main()
