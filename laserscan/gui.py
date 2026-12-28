"""Giao diện LaserScan (PySide6 + matplotlib), song ngữ Việt/Anh.

Chạy:  python run_gui.py          (với phần cứng)
       python run_gui.py --sim    (mô phỏng, không cần phần cứng)
"""
from __future__ import annotations

import sys
import threading
from dataclasses import fields

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGridLayout,
    QTabWidget, QPushButton, QLabel, QLineEdit, QComboBox, QCheckBox, QSpinBox, QDoubleSpinBox,
    QPlainTextEdit, QFileDialog, QMessageBox, QProgressBar, QGroupBox, QTableWidget,
    QTableWidgetItem, QScrollArea, QSplitter,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from .config import AppConfig
from .i18n import tr, set_language
from . import paths, calib, timing
from .executor import Executor
from .laser import LaserGate, SimLaserSerial
from .moc import MocController, SimMocSerial
from .planner import Planner, MoveStep, BurnStep, DwellStep, dose_summary
from .ports import autodetect
from .recipe import Recipe, PATTERN_DEFAULTS

PATTERN_TYPES = ["raster", "line", "matrix", "dots", "bidi_test", "file"]
AXIS_CHOICES = {"scan_axis": ["X", "Y"], "axis": ["X", "Y"]}


# ----------------------------------------------------------------------
class DictForm(QWidget):
    """Form tự sinh từ dict {tên: giá trị mặc định}; nhãn lấy từ tr(prefix + tên)."""

    def __init__(self, data: dict, prefix: str = "f_", choices: dict | None = None):
        super().__init__()
        lay = QFormLayout(self)
        self.widgets, self.types = {}, {}
        choices = choices or {}
        for k, v in data.items():
            if k in choices:
                w = QComboBox(); w.addItems(choices[k]); w.setCurrentText(str(v))
            elif isinstance(v, bool):
                w = QCheckBox(); w.setChecked(v)
            elif isinstance(v, int):
                w = QSpinBox(); w.setRange(-10**9, 10**9); w.setValue(v)
            elif isinstance(v, float):
                w = QDoubleSpinBox(); w.setDecimals(5); w.setRange(-1e9, 1e9); w.setValue(v)
                w.setSingleStep(0.1)
            elif isinstance(v, (list, tuple)):
                w = QLineEdit(", ".join(f"{x:g}" if isinstance(x, (int, float)) else str(x) for x in v))
            else:
                w = QLineEdit("" if v is None else str(v))
            self.types[k] = type(v)
            self.widgets[k] = w
            label = tr(prefix + k)
            lay.addRow(k if label == prefix + k else label, w)

    def values(self) -> dict:
        out = {}
        for k, w in self.widgets.items():
            t = self.types[k]
            if isinstance(w, QComboBox):
                out[k] = w.currentText()
            elif isinstance(w, QCheckBox):
                out[k] = w.isChecked()
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                out[k] = w.value()
            elif t in (list, tuple):
                txt = w.text().strip()
                out[k] = [float(x) for x in txt.replace(";", ",").split(",") if x.strip()]
            elif t is type(None):
                txt = w.text().strip()
                out[k] = float(txt) if txt else None
            else:
                out[k] = w.text()
        return out


class Bridge(QObject):
    """Chuyển tin từ luồng nền sang luồng giao diện."""
    message = Signal(str)
    progress = Signal(int, int, str)
    position = Signal(float, float)
    finished = Signal(str, object)


def _dspin(lo, hi, dec, val=0.0):
    s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(val); return s


def _opt_float(txt: str):
    txt = txt.strip()
    return float(txt) if txt else None


# ----------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self, sim: bool = False):
        super().__init__()
        self.cfg = AppConfig.load(paths.config_path())
        set_language(self.cfg.ui_language)
        self.setWindowTitle(tr("title") + (tr("sim_tag") if sim else ""))
        self.resize(1400, 900)
        self.sim = sim
        self.moc: MocController | None = None
        self.laser: LaserGate | None = None
        self.executor: Executor | None = None
        self.hw_lock = threading.Lock()
        self.pos = (0.0, 0.0)
        self.plan = None
        self._pending_pattern = None
        self._last_speed_cal = None
        self.bridge = Bridge()
        self.bridge.message.connect(self.log)
        self.bridge.progress.connect(self._on_progress)
        self.bridge.position.connect(self._on_position)
        self.bridge.finished.connect(self._on_finished)
        timing.enable_high_res_timer()

        split = QSplitter()
        self.setCentralWidget(split)
        self.tabs = QTabWidget()
        split.addWidget(self.tabs)
        split.addWidget(self._build_right())
        split.setSizes([540, 860])
        self.hw_widgets = []
        self.tabs.addTab(self._build_connect_tab(), tr("tab_connect"))
        self.tabs.addTab(self._build_control_tab(), tr("tab_control"))
        self.tabs.addTab(self._scroll(self._build_recipe_tab()), tr("tab_recipe"))
        self.tabs.addTab(self._scroll(self._build_calib_tab()), tr("tab_calib"))
        self.tabs.addTab(self._scroll(self._build_config_tab()), tr("tab_config"))
        lr = paths.last_recipe_path()
        try:
            self._load_recipe_into_form(Recipe.load(lr) if lr.exists() else Recipe())
        except Exception:
            self._load_recipe_into_form(Recipe())
        self._set_hw_enabled(False)
        self.log(tr("data_dir_fmt", p=paths.data_dir()))

    @staticmethod
    def _scroll(w):
        s = QScrollArea(); s.setWidgetResizable(True); s.setWidget(w); return s

    def log(self, s: str):
        self.logbox.appendPlainText(s)

    # ================= khung bên phải =================
    def _build_right(self):
        w = QWidget(); v = QVBoxLayout(w)
        self.fig = Figure(figsize=(7, 6))
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasQTAgg(self.fig)
        v.addWidget(self.canvas, 3)
        self.summary = QPlainTextEdit(); self.summary.setReadOnly(True)
        self.summary.setFont(QFont("Consolas", 9))
        v.addWidget(self.summary, 1)
        row = QHBoxLayout()
        self.btn_plan = QPushButton(tr("plan_btn")); self.btn_plan.clicked.connect(self.make_plan)
        self.btn_frame = QPushButton(tr("frame_btn")); self.btn_frame.clicked.connect(self.run_frame)
        self.btn_run = QPushButton(tr("run_btn")); self.btn_run.clicked.connect(self.run_job)
        self.btn_run.setStyleSheet("font-weight:bold; background:#2e7d32; color:white; padding:6px")
        self.btn_pause = QPushButton(tr("pause_btn")); self.btn_pause.setCheckable(True)
        self.btn_pause.toggled.connect(self._pause)
        self.btn_stop = QPushButton(tr("stop_btn")); self.btn_stop.clicked.connect(self.emergency_stop)
        self.btn_stop.setStyleSheet("font-weight:bold; background:#c62828; color:white; padding:6px")
        for b in (self.btn_plan, self.btn_frame, self.btn_run, self.btn_pause, self.btn_stop):
            row.addWidget(b)
        v.addLayout(row)
        self.progress = QProgressBar(); v.addWidget(self.progress)
        self.status = QLabel(tr("ready")); v.addWidget(self.status)
        self.logbox = QPlainTextEdit(); self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(3000)
        v.addWidget(self.logbox, 1)
        return w

    # ================= tab kết nối =================
    def _build_connect_tab(self):
        w = QWidget(); f = QFormLayout(w)
        self.ed_moc_port = QLineEdit(self.cfg.moc.port)
        self.ed_ard_port = QLineEdit(self.cfg.laser.port)
        f.addRow(tr("moc_port"), self.ed_moc_port)
        f.addRow(tr("ard_port"), self.ed_ard_port)
        b_scan = QPushButton(tr("scan")); b_scan.clicked.connect(self.scan_ports)
        b_conn = QPushButton(tr("connect")); b_conn.clicked.connect(self.connect_hw)
        b_disc = QPushButton(tr("disconnect")); b_disc.clicked.connect(self.disconnect_hw)
        f.addRow(b_scan); f.addRow(b_conn); f.addRow(b_disc)
        self.lbl_conn = QLabel(tr("not_connected") + (tr("sim_note") if self.sim else ""))
        self.lbl_conn.setWordWrap(True)
        f.addRow(self.lbl_conn)
        return w

    def scan_ports(self):
        if self.sim:
            self.log(tr("sim_no_scan")); return
        self._async("scan", lambda: autodetect(log=self.bridge.message.emit))

    def connect_hw(self):
        self.cfg.moc.port = self.ed_moc_port.text().strip()
        self.cfg.laser.port = self.ed_ard_port.text().strip()

        def job():
            if self.sim:
                moc = MocController(self.cfg, "SIM", ser=SimMocSerial(self.cfg))
                laser = LaserGate(self.cfg, "SIM", ser=SimLaserSerial())
            else:
                if not self.cfg.moc.port or not self.cfg.laser.port:
                    r = autodetect(log=self.bridge.message.emit)
                    self.cfg.moc.port = self.cfg.moc.port or (r["moc"] or "")
                    self.cfg.laser.port = self.cfg.laser.port or (r["arduino"] or "")
                if not self.cfg.moc.port or not self.cfg.laser.port:
                    raise RuntimeError(tr("missing_ports"))
                moc = MocController(self.cfg, self.cfg.moc.port)
                laser = LaserGate(self.cfg, self.cfg.laser.port)
            moc.open()
            laser.open()
            laser.event_cb = lambda e: self.bridge.message.emit(tr("ard_event_fmt", e=e))
            return moc, laser
        self._async("connect", job)

    def disconnect_hw(self):
        for dev in (self.laser, self.moc):
            try:
                if dev:
                    dev.close()
            except Exception:
                pass
        self.moc = self.laser = self.executor = None
        self.lbl_conn.setText(tr("not_connected"))
        self._set_hw_enabled(False)

    # ================= tab điều khiển =================
    def _build_control_tab(self):
        w = QWidget(); v = QVBoxLayout(w)
        g = QGroupBox(tr("pos_group")); gl = QFormLayout(g)
        self.lbl_pos = QLabel("X = ?   Y = ?"); self.lbl_pos.setFont(QFont("Consolas", 14))
        self.lbl_homed = QLabel("")
        gl.addRow(self.lbl_pos); gl.addRow(self.lbl_homed)
        b_read = QPushButton(tr("read_pos")); b_read.clicked.connect(self.read_position)
        b_hx = QPushButton(tr("home_x")); b_hx.clicked.connect(lambda: self.home("X"))
        b_hy = QPushButton(tr("home_y")); b_hy.clicked.connect(lambda: self.home("Y"))
        r = QHBoxLayout(); r.addWidget(b_read); r.addWidget(b_hx); r.addWidget(b_hy); gl.addRow(r)
        v.addWidget(g)

        g2 = QGroupBox(tr("jog")); grid = QGridLayout(g2)
        self.sp_jog = _dspin(0.0025, 50, 3, 1.0)
        self.sp_jogv = _dspin(0.02, 11, 3, self.cfg.timing.travel_speed_mm_s)
        grid.addWidget(QLabel(tr("jog_step")), 0, 0); grid.addWidget(self.sp_jog, 0, 1)
        grid.addWidget(QLabel(tr("jog_speed")), 1, 0); grid.addWidget(self.sp_jogv, 1, 1)
        jogs = []
        for (txt, ax, sgn, rr, cc) in (("Y+", "Y", 1, 2, 1), ("X-", "X", -1, 3, 0),
                                       ("X+", "X", 1, 3, 2), ("Y-", "Y", -1, 4, 1)):
            b = QPushButton(txt); b.clicked.connect(lambda _=False, a=ax, s=sgn: self.jog(a, s))
            grid.addWidget(b, rr, cc); jogs.append(b)
        v.addWidget(g2)

        g3 = QGroupBox(tr("origin_group")); f3 = QFormLayout(g3)
        b_org = QPushButton(tr("set_origin")); b_org.clicked.connect(self.set_origin_here)
        b_goorg = QPushButton(tr("goto_origin")); b_goorg.clicked.connect(self.goto_origin)
        f3.addRow(b_org); f3.addRow(b_goorg)
        v.addWidget(g3)

        g4 = QGroupBox(tr("laser_group")); f4 = QFormLayout(g4)
        self.sp_pulse = _dspin(0.01, 10, 2, 0.2)
        b_fire = QPushButton(tr("test_fire")); b_fire.clicked.connect(self.test_fire)
        b_off = QPushButton(tr("laser_off")); b_off.clicked.connect(self.laser_off)
        b_off.setStyleSheet("font-weight:bold; background:#c62828; color:white")
        f4.addRow(tr("fire_time"), self.sp_pulse); f4.addRow(b_fire); f4.addRow(b_off)
        v.addWidget(g4)
        v.addStretch(1)
        self.hw_widgets += [b_read, b_hx, b_hy, b_org, b_goorg, b_fire, *jogs]
        return w

    # ================= tab mẫu quét =================
    def _build_recipe_tab(self):
        w = QWidget(); v = QVBoxLayout(w)
        r = QHBoxLayout()
        b_load = QPushButton(tr("open_recipe")); b_load.clicked.connect(self.load_recipe)
        b_save = QPushButton(tr("save_recipe")); b_save.clicked.connect(self.save_recipe)
        r.addWidget(b_load); r.addWidget(b_save); v.addLayout(r)
        f = QFormLayout()
        self.ed_name = QLineEdit()
        self.cb_type = QComboBox()
        for k in PATTERN_TYPES:
            self.cb_type.addItem(tr("pt_" + k), k)
        self.cb_type.currentIndexChanged.connect(self._on_type_changed)
        f.addRow(tr("name"), self.ed_name); f.addRow(tr("pattern_type"), self.cb_type)
        v.addLayout(f)
        self.pattern_box = QGroupBox(tr("pattern_params"))
        self.pattern_lay = QVBoxLayout(self.pattern_box)
        v.addWidget(self.pattern_box)
        self.pattern_form: DictForm | None = None
        self.btn_browse = QPushButton(tr("choose_file")); self.btn_browse.clicked.connect(self.browse_pattern_file)
        v.addWidget(self.btn_browse)

        g = QGroupBox(tr("pos_laser_sample")); f2 = QFormLayout(g)
        self.sp_ox = _dspin(0, 50, 3); self.sp_oy = _dspin(0, 50, 3)
        self.ed_os = QLineEdit(); self.ed_os.setPlaceholderText(tr("overscan_ph_fmt", v=self.cfg.timing.overscan_mm))
        self.sp_I = _dspin(0, 100, 3)
        self.ed_Pover = QLineEdit(); self.ed_Pover.setPlaceholderText(tr("power_ph"))
        self.sp_weff = _dspin(0.001, 10, 4, 0.2)
        self.lbl_P = QLabel("")
        self.sp_I.valueChanged.connect(self._update_power_label)
        self.ed_sample = QLineEdit(); self.ed_notes = QPlainTextEdit(); self.ed_notes.setMaximumHeight(60)
        f2.addRow(tr("origin_x"), self.sp_ox); f2.addRow(tr("origin_y"), self.sp_oy)
        f2.addRow(tr("overscan"), self.ed_os)
        f2.addRow(tr("current"), self.sp_I); f2.addRow("", self.lbl_P)
        f2.addRow(tr("power_direct"), self.ed_Pover)
        f2.addRow(tr("weff"), self.sp_weff)
        f2.addRow(tr("sample_id"), self.ed_sample); f2.addRow(tr("notes"), self.ed_notes)
        v.addWidget(g)
        v.addStretch(1)
        return w

    def _update_power_label(self):
        p = self.cfg.laser.power_of_current(self.sp_I.value())
        self.lbl_P.setText(tr("power_from_table_fmt", p=p) if p is not None else tr("power_out_of_table"))

    def _on_type_changed(self, *_):
        t = self.cb_type.currentData()
        data = dict(PATTERN_DEFAULTS[t])
        if self._pending_pattern and self._pending_pattern[0] == t:
            data.update(self._pending_pattern[1])
        if self.pattern_form:
            self.pattern_form.setParent(None)
        self.pattern_form = DictForm(data, "f_", AXIS_CHOICES)
        self.pattern_lay.addWidget(self.pattern_form)
        self.btn_browse.setVisible(t == "file")

    def browse_pattern_file(self):
        fn, _ = QFileDialog.getOpenFileName(self, tr("choose_file"), str(paths.data_dir()), tr("file_filter"))
        if fn and self.pattern_form:
            self.pattern_form.widgets["path"].setText(fn)

    def recipe_from_form(self) -> Recipe:
        return Recipe(
            name=self.ed_name.text() or "recipe",
            pattern_type=self.cb_type.currentData(),
            pattern=self.pattern_form.values(),
            origin_x_mm=self.sp_ox.value(), origin_y_mm=self.sp_oy.value(),
            overscan_mm=_opt_float(self.ed_os.text()),
            laser_current_A=self.sp_I.value(),
            power_override_W=_opt_float(self.ed_Pover.text()),
            w_eff_mm=self.sp_weff.value(),
            sample_id=self.ed_sample.text(), notes=self.ed_notes.toPlainText(),
        )

    def _load_recipe_into_form(self, r: Recipe):
        self.ed_name.setText(r.name)
        self._pending_pattern = (r.pattern_type, r.pattern)
        i = max(self.cb_type.findData(r.pattern_type), 0)
        if i == self.cb_type.currentIndex():
            self._on_type_changed()
        else:
            self.cb_type.setCurrentIndex(i)
        self._pending_pattern = None
        self.sp_ox.setValue(r.origin_x_mm); self.sp_oy.setValue(r.origin_y_mm)
        self.ed_os.setText("" if r.overscan_mm is None else f"{r.overscan_mm:g}")
        self.sp_I.setValue(r.laser_current_A)
        self.ed_Pover.setText("" if r.power_override_W is None else f"{r.power_override_W:g}")
        self.sp_weff.setValue(r.w_eff_mm)
        self.ed_sample.setText(r.sample_id); self.ed_notes.setPlainText(r.notes)
        self._update_power_label()

    def load_recipe(self):
        fn, _ = QFileDialog.getOpenFileName(self, tr("open_recipe"), str(paths.recipes_dir()), "Recipe (*.json)")
        if fn:
            try:
                self._load_recipe_into_form(Recipe.load(fn))
            except Exception as e:
                QMessageBox.warning(self, tr("error"), str(e))

    def save_recipe(self):
        fn, _ = QFileDialog.getSaveFileName(self, tr("save_recipe"), str(paths.recipes_dir()), "Recipe (*.json)")
        if fn:
            try:
                self.recipe_from_form().save(fn)
            except Exception as e:
                QMessageBox.warning(self, tr("error"), str(e))

    # ================= tab hiệu chuẩn =================
    def _build_calib_tab(self):
        w = QWidget(); v = QVBoxLayout(w)
        # 1. tốc độ
        g = QGroupBox(tr("cal_speed_group")); f = QFormLayout(g)
        h = QLabel(tr("cal_speed_help")); h.setWordWrap(True); f.addRow(h)
        self.cb_cal_axis = QComboBox(); self.cb_cal_axis.addItems(["X", "Y"])
        self.ed_cal_codes = QLineEdit("20, 60, 100, 140")
        self.ed_cal_dist = QLineEdit("2, 6")
        b = QPushButton(tr("cal_run_speed")); b.clicked.connect(self.run_speed_cal)
        f.addRow(tr("cal_axis"), self.cb_cal_axis); f.addRow(tr("cal_codes"), self.ed_cal_codes)
        f.addRow(tr("cal_dist"), self.ed_cal_dist); f.addRow(b)
        self.hw_widgets.append(b)
        v.addWidget(g)
        # 2. đi–về
        g = QGroupBox(tr("cal_bidi_group")); f = QFormLayout(g)
        h = QLabel(tr("cal_bidi_help")); h.setWordWrap(True); f.addRow(h)
        self.cb_bidi_axis = QComboBox(); self.cb_bidi_axis.addItems(["X", "Y"])
        self.sp_v1 = _dspin(0.02, 11, 3, 1.0); self.sp_v2 = _dspin(0.02, 11, 3, 4.0)
        self.sp_blen = _dspin(0.5, 40, 2, 3.0); self.sp_bpitch = _dspin(0.01, 5, 3, 0.3)
        b_load = QPushButton(tr("cal_load_bidi")); b_load.clicked.connect(self.load_bidi_pattern)
        self.sp_d1 = _dspin(-5000, 5000, 1); self.sp_d2 = _dspin(-5000, 5000, 1)
        b_comp = QPushButton(tr("cal_compute")); b_comp.clicked.connect(self.compute_bidi)
        self.lbl_bidi = QLabel(""); self.lbl_bidi.setWordWrap(True)
        for lab, wd in ((tr("cal_axis"), self.cb_bidi_axis), (tr("cal_v1"), self.sp_v1),
                        (tr("cal_v2"), self.sp_v2), (tr("cal_len"), self.sp_blen),
                        (tr("cal_pitch"), self.sp_bpitch)):
            f.addRow(lab, wd)
        f.addRow(b_load)
        f.addRow(tr("cal_d1"), self.sp_d1); f.addRow(tr("cal_d2"), self.sp_d2)
        f.addRow(b_comp); f.addRow(self.lbl_bidi)
        v.addWidget(g)
        # 3. chẩn đoán
        g = QGroupBox(tr("cal_misc_group")); f = QFormLayout(g)
        b_rtt = QPushButton(tr("rtt_btn")); b_rtt.clicked.connect(self.measure_rtt)
        b_both = QPushButton(tr("both_btn")); b_both.clicked.connect(self.run_both_test)
        f.addRow(b_rtt); f.addRow(b_both)
        self.hw_widgets += [b_rtt, b_both]
        v.addWidget(g)
        v.addStretch(1)
        return w

    def run_speed_cal(self):
        ax = self.cb_cal_axis.currentText()
        try:
            codes = [int(float(x)) for x in self.ed_cal_codes.text().split(",") if x.strip()]
            dists = [float(x) for x in self.ed_cal_dist.text().split(",") if x.strip()]
            assert len(dists) >= 2
        except Exception:
            QMessageBox.warning(self, tr("error"), tr("cal_codes") + " / " + tr("cal_dist")); return
        self._async("speedcal", lambda: calib.speed_calibration(
            self.cfg, self.moc, ax, codes, dists, log=self.bridge.message.emit))

    def load_bidi_pattern(self):
        axis = self.cb_bidi_axis.currentText()
        r = self.recipe_from_form()
        r.name = "bidi_calibration"
        r.pattern_type = "bidi_test"
        r.pattern = dict(PATTERN_DEFAULTS["bidi_test"], length=self.sp_blen.value(),
                         pitch=self.sp_bpitch.value(), speeds=[self.sp_v1.value(), self.sp_v2.value()],
                         scan_axis=axis)
        self._load_recipe_into_form(r)
        self.tabs.setCurrentIndex(2)
        self.make_plan()
        self.log(tr("cal_loaded"))

    def compute_bidi(self):
        try:
            eps, b = calib.solve_bidi(self.sp_v1.value(), self.sp_d1.value() / 1000.0,
                                      self.sp_v2.value(), self.sp_d2.value() / 1000.0)
        except ValueError as e:
            QMessageBox.warning(self, tr("error"), str(e)); return
        axis = self.cb_bidi_axis.currentText()
        calib.apply_bidi(self.cfg, axis, eps, b)
        self._refresh_config_forms()
        self.cfg.save(paths.config_path())
        txt = tr("cal_bidi_res_fmt", eps_ms=eps * 1e3, b_um=b * 1e3,
                 corr_ms=self.cfg.timing.laser_on_correction_s * 1e3,
                 bl_um=self.cfg.axis(axis).backlash_mm * 1e3)
        if self.cfg.axis(axis).backlash_mm == 0.0 and b < 0:
            txt += "\n" + tr("cal_neg_backlash")
        self.lbl_bidi.setText(txt); self.log(txt)

    def run_both_test(self):
        self._async("both", lambda: calib.dual_axis_test(self.cfg, self.moc))

    # ================= tab cấu hình =================
    def _build_config_tab(self):
        w = QWidget(); v = QVBoxLayout(w)
        f0 = QFormLayout()
        self.cb_lang = QComboBox(); self.cb_lang.addItem("Tiếng Việt", "vi"); self.cb_lang.addItem("English", "en")
        self.cb_lang.setCurrentIndex(0 if self.cfg.ui_language != "en" else 1)
        f0.addRow(tr("language"), self.cb_lang)
        v.addLayout(f0)
        self.cfg_box = QVBoxLayout(); v.addLayout(self.cfg_box)
        self.cfg_forms = {}
        self._refresh_config_forms()
        g = QGroupBox(tr("cfg_table")); gl = QVBoxLayout(g)
        self.tbl_IP = QTableWidget(0, 2); self.tbl_IP.setHorizontalHeaderLabels(["I (A)", "P (W)"])
        for i_a, p_w in self.cfg.laser.current_power_table:
            self._tbl_add_row(i_a, p_w)
        r = QHBoxLayout()
        b_add = QPushButton(tr("add_row")); b_add.clicked.connect(lambda: self._tbl_add_row(0.0, 0.0))
        b_del = QPushButton(tr("del_row"))
        b_del.clicked.connect(lambda: self.tbl_IP.removeRow(max(self.tbl_IP.currentRow(), 0))
                              if self.tbl_IP.rowCount() else None)
        r.addWidget(b_add); r.addWidget(b_del)
        gl.addWidget(self.tbl_IP); gl.addLayout(r); v.addWidget(g)
        b_save = QPushButton(tr("save_cfg")); b_save.clicked.connect(self.save_config)
        v.addWidget(b_save)
        v.addStretch(1)
        return w

    def _refresh_config_forms(self):
        """(Tạo lại) các form cấu hình từ self.cfg, dùng sau khi hiệu chuẩn ghi giá trị mới."""
        while self.cfg_box.count():
            it = self.cfg_box.takeAt(0)
            if it.widget():
                it.widget().setParent(None)
        self.cfg_forms = {}
        for key in ("x", "y", "timing", "moc", "laser"):
            obj = getattr(self.cfg, key)
            data = {f.name: getattr(obj, f.name) for f in fields(obj)
                    if f.name not in ("current_power_table", "name")}
            g = QGroupBox(tr("cfg_" + key)); gl = QVBoxLayout(g)
            form = DictForm(data, "c_")
            gl.addWidget(form); self.cfg_box.addWidget(g)
            self.cfg_forms[key] = form

    def _tbl_add_row(self, a, b):
        r = self.tbl_IP.rowCount(); self.tbl_IP.insertRow(r)
        self.tbl_IP.setItem(r, 0, QTableWidgetItem(f"{a:g}"))
        self.tbl_IP.setItem(r, 1, QTableWidgetItem(f"{b:g}"))

    def apply_config_forms(self):
        for key, form in self.cfg_forms.items():
            obj = getattr(self.cfg, key)
            for k, val in form.values().items():
                setattr(obj, k, val)
        table = []
        for r in range(self.tbl_IP.rowCount()):
            try:
                table.append([float(self.tbl_IP.item(r, 0).text()), float(self.tbl_IP.item(r, 1).text())])
            except (AttributeError, ValueError):
                pass
        self.cfg.laser.current_power_table = sorted(table)

    def save_config(self):
        try:
            self.apply_config_forms()
            new_lang = self.cb_lang.currentData()
            lang_changed = new_lang != self.cfg.ui_language
            self.cfg.ui_language = new_lang
            self.cfg.save(paths.config_path())
            self._update_power_label()
            self.log(tr("cfg_saved_fmt", p=paths.config_path()))
            if lang_changed:
                QMessageBox.information(self, tr("language"), tr("lang_restart"))
        except Exception as e:
            QMessageBox.warning(self, tr("error"), str(e))

    # ================= tác vụ phần cứng (luồng nền) =================
    def _async(self, name, fn):
        if not self.hw_lock.acquire(blocking=False):
            self.log(tr("busy_wait")); return

        def runner():
            try:
                res = fn()
                self.bridge.finished.emit(name, res)
            except Exception as e:                      # noqa: BLE001
                self.bridge.finished.emit(name, e)
            finally:
                self.hw_lock.release()
        self.status.setText(tr("busy_fmt", name=name))
        threading.Thread(target=runner, daemon=True).start()

    def _on_finished(self, name, res):
        self.status.setText(tr("ready"))
        if isinstance(res, Exception):
            self.log(tr("task_err_fmt", name=name, err=res))
            if name == "connect":
                QMessageBox.warning(self, tr("connect"), str(res))
            if name == "run":
                self.btn_run.setEnabled(True)
            return
        if name == "scan":
            if res["moc"]:
                self.ed_moc_port.setText(res["moc"])
            if res["arduino"]:
                self.ed_ard_port.setText(res["arduino"])
        elif name == "connect":
            self.moc, self.laser = res
            self.executor = Executor(self.cfg, self.moc, self.laser, paths.runs_dir())
            self.executor.on_message = self.bridge.message.emit
            self.executor.on_progress = self.bridge.progress.emit
            self.executor.on_position = self.bridge.position.emit
            self.lbl_conn.setText(tr("connected_fmt", moc=self.moc.port, ard=self.laser.port,
                                     fw=self.laser.fw_id))
            self.cfg.save(paths.config_path())
            self._set_hw_enabled(True)
            self.read_position()
        elif name in ("read", "jog", "home", "goto", "frame"):
            (x, y), h = res
            self._on_position(x, y)
            self.lbl_homed.setText(tr("homed_fmt", x=tr("yes") if h["X"] else tr("no"),
                                      y=tr("yes") if h["Y"] else tr("no")))
        elif name == "run":
            self._run_done(res)
        elif name == "rtt":
            self.log(tr("rtt_fmt", med=res["median_ms"], p95=res["p95_ms"], mx=res["max_ms"]))
            self.cfg.timing.laser_cmd_latency_s = res["median_ms"] / 2e3
            self._refresh_config_forms()
        elif name == "fire":
            self.log(tr("fire_done"))
        elif name == "speedcal":
            if QMessageBox.question(self, tr("cal_speed_group"),
                                    tr("cal_apply_q_fmt", k=res["hz_per_code"], ax=res["axis"])) \
                    == QMessageBox.Yes:
                calib.apply_speed_calibration(self.cfg, res)
                self.cfg.save(paths.config_path())
                self._refresh_config_forms()
                self.log(tr("cfg_saved_fmt", p=paths.config_path()))
            self.read_position()
        elif name == "both":
            self.log(tr("both_res_fmt", r=res["replies"], x=res["dx_steps"], y=res["dy_steps"]))
            self.read_position()

    def _pos_and_homed(self):
        return (self.moc.position_mm("X"), self.moc.position_mm("Y")), self.moc.homed()

    def read_position(self):
        self._async("read", self._pos_and_homed)

    def home(self, axis):
        def job():
            self.moc.home(axis, 0); return self._pos_and_homed()
        self._async("home", job)

    def jog(self, axis, sign):
        d, v = sign * self.sp_jog.value(), self.sp_jogv.value()

        def job():
            self.moc.move_rel_mm(axis, d, v); return self._pos_and_homed()
        self._async("jog", job)

    def set_origin_here(self):
        self.sp_ox.setValue(self.pos[0]); self.sp_oy.setValue(self.pos[1])
        self.log(tr("origin_set_fmt", x=self.pos[0], y=self.pos[1]))

    def goto_origin(self):
        x, y, v = self.sp_ox.value(), self.sp_oy.value(), self.cfg.timing.travel_speed_mm_s

        def job():
            self.moc.move_abs_mm("Y", y, v); self.moc.move_abs_mm("X", x, v)
            return self._pos_and_homed()
        self._async("goto", job)

    def test_fire(self):
        if QMessageBox.question(self, tr("fire_title"), tr("fire_q")) != QMessageBox.Yes:
            return
        t = self.sp_pulse.value()

        def job():
            t0 = self.laser.on()
            try:
                timing.sleep_until(t0 + t)
            finally:
                self.laser.off()
        self._async("fire", job)

    def laser_off(self):
        # không qua hw_lock: phải chạy được ngay cả khi đang bận
        try:
            if self.laser:
                self.laser.off(); self.log(tr("laser_off_log"))
        except Exception as e:
            self.log(tr("laser_off_err_fmt", e=e))

    def measure_rtt(self):
        self._async("rtt", lambda: self.laser.measure_rtt(200))

    def _on_position(self, x, y):
        self.pos = (x, y)
        self.lbl_pos.setText(f"X = {x:8.4f}   Y = {y:8.4f}")

    def _set_hw_enabled(self, on):
        for w in self.hw_widgets + [self.btn_run, self.btn_frame]:
            w.setEnabled(on)

    # ================= kế hoạch / chạy =================
    def _power(self, r: Recipe):
        return r.power_override_W if r.power_override_W is not None \
            else self.cfg.laser.power_of_current(r.laser_current_A)

    def make_plan(self):
        try:
            self.apply_config_forms()
            r = self.recipe_from_form()
            r.save(paths.last_recipe_path())
            els = r.build_elements()
            self.plan = Planner(self.cfg).plan(els, r.origin_x_mm, r.origin_y_mm, r.overscan_mm,
                                               start_pos=self.pos)
        except Exception as e:                       # noqa: BLE001
            QMessageBox.warning(self, tr("err_pattern_title"), str(e)); return None
        P = self._power(r)
        pl = self.plan
        self._draw_plan(pl)
        lines = [tr("sum_counts_fmt", n=len(els), b=pl.n_burn, d=pl.n_dots, s=len(pl.steps)),
                 tr("sum_time_fmt", t=pl.est_time_s / 60, tb=pl.burn_time_s / 60),
                 tr("sum_power_fmt", p=tr("sum_power_unknown") if P is None else f"{P:.3f} W", w=r.w_eff_mm)]
        if pl.machine_bounds:
            x0, y0, x1, y1 = pl.machine_bounds
            lines.append(tr("sum_bounds_fmt", x0=x0, x1=x1, y0=y0, y1=y1))
        lines += [tr("sum_err") + e for e in pl.errors]
        lines += [tr("sum_warn") + w for w in pl.warnings]
        lines.append("")
        lines.append(f"{tr('sum_header'):>15} {'S':>4} {'p (mm)':>7} {'n':>4} {'tau (s)':>8} "
                     f"{'overlap':>8} {'E_lin (J/mm)':>12} {'D (J/cm2)':>10}")
        for g in dose_summary(pl, P, r.w_eff_mm):
            ov = f"{100*g['overlap']:.0f}%" if g.get("overlap") is not None else "-"
            el = f"{g['E_lin_J_per_mm']:.3f}" if g.get("E_lin_J_per_mm") is not None else "-"
            da = f"{g['D_area_J_per_cm2']:.1f}" if g.get("D_area_J_per_cm2") else "-"
            lines.append(f"{g['v_mm_s']:15.4f} {g['S']:4d} {g['pitch_mm']:7.3f} {g['n_lines']:4d} "
                         f"{g['tau_s']:8.3f} {ov:>8} {el:>12} {da:>10}")
        self.summary.setPlainText("\n".join(lines))
        return pl

    def _draw_plan(self, plan):
        ax = self.ax; ax.clear()
        cx, cy = self.pos
        for s in plan.steps:
            if isinstance(s, MoveStep):
                nx, ny = (s.target_mm, cy) if s.axis == "X" else (cx, s.target_mm)
                ax.plot([cx, nx], [cy, ny], color="0.8", lw=0.5)
                cx, cy = nx, ny
            elif isinstance(s, BurnStep):
                o = [s.other_axis_mm] * 2
                full, las = [s.start_mm, s.end_mm], [s.laser_from_mm, s.laser_to_mm]
                if s.axis == "X":
                    ax.plot(full, o, color="0.6", lw=0.6); ax.plot(las, o, color="tab:green", lw=1.5)
                    cx, cy = s.end_mm, s.other_axis_mm
                else:
                    ax.plot(o, full, color="0.6", lw=0.6); ax.plot(o, las, color="tab:green", lw=1.5)
                    cx, cy = s.other_axis_mm, s.end_mm
            elif isinstance(s, DwellStep):
                ax.plot(s.x_mm, s.y_mm, "o", color="tab:green", ms=4)
                cx, cy = s.x_mm, s.y_mm
        xl, yl = self.cfg.x, self.cfg.y
        ax.add_patch(Rectangle((xl.soft_min_mm, yl.soft_min_mm), xl.soft_max_mm - xl.soft_min_mm,
                               yl.soft_max_mm - yl.soft_min_mm, fill=False, ls=":", color="tab:red", lw=0.8))
        ax.plot([self.pos[0]], [self.pos[1]], "r+", ms=12)
        if plan.machine_bounds:
            x0, y0, x1, y1 = plan.machine_bounds
            m = max(x1 - x0, y1 - y0) * 0.1 + 0.5
            ax.set_xlim(min(x0, self.pos[0]) - m, max(x1, self.pos[0]) + m)
            ax.set_ylim(min(y0, self.pos[1]) - m, max(y1, self.pos[1]) + m)
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel(tr("ax_x")); ax.set_ylabel(tr("ax_y")); ax.grid(alpha=0.3)
        self.canvas.draw_idle()

    def run_frame(self):
        """Chạy theo hình chữ nhật bao vùng laser, laser tắt, để kiểm tra vị trí mẫu."""
        plan = self.make_plan()
        if not plan or not plan.machine_bounds:
            return
        xs, ys = [], []
        for s in plan.steps:
            if isinstance(s, BurnStep):
                (xs if s.axis == "X" else ys).extend([s.laser_from_mm, s.laser_to_mm])
                (ys if s.axis == "X" else xs).append(s.other_axis_mm)
            elif isinstance(s, DwellStep):
                xs.append(s.x_mm); ys.append(s.y_mm)
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        v = self.cfg.timing.travel_speed_mm_s

        def job():
            self.laser.off()
            for ax_, val in (("Y", y0), ("X", x0), ("X", x1), ("Y", y1), ("X", x0), ("Y", y0)):
                self.moc.move_abs_mm(ax_, val, v)
            return self._pos_and_homed()
        self._async("frame", job)

    def run_job(self):
        plan = self.make_plan()
        if not plan:
            return
        if not plan.ok:
            QMessageBox.warning(self, tr("cannot_run"), "\n".join(plan.errors)); return
        r = self.recipe_from_form()
        if not r.sample_id:
            QMessageBox.warning(self, tr("need_sample_title"), tr("need_sample")); return
        msg = tr("run_confirm_fmt", b=plan.n_burn, d=plan.n_dots, t=plan.est_time_s / 60, i=r.laser_current_A)
        if QMessageBox.question(self, tr("run_confirm_title"), msg) != QMessageBox.Yes:
            return
        self.progress.setValue(0)
        self.btn_run.setEnabled(False)
        self._async("run", lambda: self.executor.run(r))

    def _pause(self, on):
        if self.executor:
            self.executor.pause(on)
        self.btn_pause.setText(tr("resume_btn") if on else tr("pause_btn"))

    def emergency_stop(self):
        try:
            if self.executor and self.executor.running:
                self.executor.abort()
            else:
                self.laser_off()
                if self.moc:
                    self.moc.stop()
        except Exception as e:
            self.log(tr("estop_err_fmt", e=e))
        self.log(tr("estop_log"))

    def _on_progress(self, i, n, text):
        self.progress.setMaximum(n); self.progress.setValue(i)
        self.status.setText(f"[{i}/{n}] {text}")

    def _run_done(self, res):
        self.btn_run.setEnabled(True)
        self.btn_pause.setChecked(False)
        self.log(tr("run_done_fmt", st=res["status"], e=res.get("elapsed_s", 0),
                    est=res.get("est_time_s", 0), dir=res["run_dir"]))
        for e in res.get("errors", []):
            self.log("  " + e)
        self.read_position()

    def closeEvent(self, ev):
        if self.executor and self.executor.running:
            if QMessageBox.question(self, tr("quit_title"), tr("quit_q")) != QMessageBox.Yes:
                ev.ignore(); return
            self.executor.abort()
        try:
            self.recipe_from_form().save(paths.last_recipe_path())
        except Exception:
            pass
        self.disconnect_hw()
        timing.disable_high_res_timer()
        ev.accept()


def main():
    sim = "--sim" in sys.argv
    app = QApplication(sys.argv)
    w = MainWindow(sim=sim)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
