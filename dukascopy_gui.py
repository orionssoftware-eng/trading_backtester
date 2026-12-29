import glob
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

BACKTEST_SCRIPT_NAME = "dukascopy_backtest_3.py"
BACKTEST_SCRIPT_FALLBACKS = ["dukascopy_backtest.py"]

ALL_TF_OPTIONS = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]
DEFAULT_SELECTED_TFS = {"M5", "M15", "H1"}

ASSETS_BY_CATEGORY = {
    "FOREX": ["eurusd", "gbpusd", "usdjpy", "xagusd", "xauusd"],
    "INDICI": ["usa30idxusd", "usa500idxusd", "usatechidxusd", "volidxusd", "deuidxeur", "gbridxgbp", "itaidxeur"],
    "COMMODITIES": ["brentcmdusd", "gascmdusd", "lightcmdusd", "coppercmdusd", "coffeecmdusx", "cottoncmdusx"],
    "CRYPTO": ["btcusd", "ethusd", "ltcusd", "xlmusd"],
}
ALL_ASSETS = [f"[{c}] {t}" for c, ts in ASSETS_BY_CATEGORY.items() for t in ts]
FALLBACK_STRATEGIES = ["PULLBACK_ON_TREND", "LISTENER_EMA50", "STRESS_PULLBACK_DOJI", "TF_TREND_SLTP"]


class DukascopyGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Dukascopy Downloader & Backtester")
        self.geometry("1340x860")
        self.minsize(1160, 700)

        self.strategies = self.load_strategies()
        self.strategy_meta = {}
        self.strat_param_vars = {}
        self._sel_strats = None
        self._sections = {}
        self._active_process = None
        self._active_download_proc = None
        self._stop_event = threading.Event()
        self._progress_start_ts = None
        self._progress_phase = ""
        self._last_eta_txt = "--:--"
        self._cap_prop = None
        self._last_report_path = None

        # ---------------- TOPBAR + PULSANTE MAESTRO ----------------
        topbar = ctk.CTkFrame(self, fg_color="transparent")
        topbar.pack(pady=(10, 4), fill="x", padx=12)
        ctk.CTkLabel(topbar, text="Dukascopy CLI Downloader & Backtester",
                     font=ctk.CTkFont(size=20, weight="bold")).pack(side="left")
        self.master_toggle_btn = ctk.CTkButton(topbar, text="Comprimi tutto", width=130,
                                               command=self._master_toggle)
        self.master_toggle_btn.pack(side="right")

        self.status_var = ctk.StringVar(value="Pronto.")
        ctk.CTkLabel(self, textvariable=self.status_var, anchor="w",
                     font=("Consolas", 11)).pack(side="bottom", fill="x", padx=16, pady=(0, 8))

        self.main_scroll = ctk.CTkScrollableFrame(self)
        self.main_scroll.pack(padx=12, pady=(4, 6), fill="both", expand=True)
        parent = self.main_scroll
        parent.grid_columnconfigure(0, weight=1)

        # =============================================================
        # RIGA 0: DOWNLOADER | BACKTESTER (entrambi collassabili)
        # =============================================================
        top_split = ctk.CTkFrame(parent, fg_color="transparent")
        top_split.grid(row=0, column=0, sticky="nsew", padx=10, pady=4)
        top_split.grid_columnconfigure(0, weight=1, uniform="top")
        top_split.grid_columnconfigure(1, weight=1, uniform="top")
        top_split.grid_rowconfigure(0, weight=1)

        # ---------------- DOWNLOADER ----------------
        dl_wrap = ctk.CTkFrame(top_split)
        dl_wrap.grid(row=0, column=0, padx=(0, 6), pady=2, sticky="new")
        dl_wrap.grid_columnconfigure(0, weight=1)
        dl_head = self._make_head(dl_wrap, "dl", "DOWNLOADER", with_info=False)
        dl_head.grid(row=0, column=0, sticky="ew")
        dl = ctk.CTkFrame(dl_wrap, fg_color="transparent")
        dl.grid(row=1, column=0, sticky="new")
        dl.grid_columnconfigure(1, weight=1)

        # Combo Categoria / Asset DW (usata solo dal download SINGOLO)
        ctk.CTkLabel(dl, text="Categoria / Asset DW:").grid(row=0, column=0, padx=14, pady=3, sticky="w")
        dwr = ctk.CTkFrame(dl, fg_color="transparent")
        dwr.grid(row=0, column=1, padx=14, pady=3, sticky="ew")
        dwr.grid_columnconfigure(1, weight=1)
        self.dl_category_var = ctk.StringVar(value="TUTTI")
        ctk.CTkOptionMenu(dwr, variable=self.dl_category_var,
                          values=["TUTTI"] + list(ASSETS_BY_CATEGORY.keys()),
                          command=self.on_dl_category_change, width=105).grid(row=0, column=0, padx=(0, 6))
        self.dl_instrument_var = ctk.StringVar(value="[INDICI] deuidxeur")
        self.dl_instrument_combo = ctk.CTkComboBox(dwr, variable=self.dl_instrument_var, values=ALL_ASSETS)
        self.dl_instrument_combo.grid(row=0, column=1, sticky="ew")

        ctk.CTkLabel(dl, text="TF Download:").grid(row=1, column=0, padx=14, pady=3, sticky="w")
        self.dl_tf_var = ctk.StringVar(value="tick")
        ctk.CTkOptionMenu(dl, variable=self.dl_tf_var,
                          values=["tick", "s1", "m1", "m5", "m15", "m30", "h1", "h4", "d1", "mn1"]).grid(
            row=1, column=1, padx=14, pady=3, sticky="ew")
        ctk.CTkLabel(dl, text="Range RAW (Da / A):").grid(row=2, column=0, padx=14, pady=3, sticky="w")
        dd = ctk.CTkFrame(dl, fg_color="transparent")
        dd.grid(row=2, column=1, padx=14, pady=3, sticky="ew")
        self.dl_from_var = ctk.StringVar(value="2026-01-01")
        self.dl_to_var = ctk.StringVar(value="2026-12-31")
        ctk.CTkEntry(dd, textvariable=self.dl_from_var, width=110).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(dd, textvariable=self.dl_to_var, width=110).pack(side="left")
        ctk.CTkLabel(dl, text="Formato File:").grid(row=3, column=0, padx=14, pady=3, sticky="w")
        self.format_var = ctk.StringVar(value="csv")
        ctk.CTkOptionMenu(dl, variable=self.format_var, values=["csv", "json", "array"]).grid(
            row=3, column=1, padx=14, pady=3, sticky="ew")
        ctk.CTkLabel(dl, text="Opzioni Extra:").grid(row=4, column=0, padx=14, pady=3, sticky="w")
        ex = ctk.CTkFrame(dl, fg_color="transparent")
        ex.grid(row=4, column=1, padx=14, pady=3, sticky="w")
        self.price_type_var = ctk.StringVar(value="bid")
        ctk.CTkOptionMenu(ex, variable=self.price_type_var, values=["bid", "ask"], width=95).pack(side="left", padx=(0, 12))
        self.volumes_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(ex, text="Volumi", variable=self.volumes_var).pack(side="left")
        ctk.CTkLabel(dl, text="Cartella dati RAW:").grid(row=5, column=0, padx=14, pady=3, sticky="w")
        df_ = ctk.CTkFrame(dl, fg_color="transparent")
        df_.grid(row=5, column=1, padx=14, pady=3, sticky="ew")
        df_.grid_columnconfigure(0, weight=1)
        self.dir_var = ctk.StringVar(value=r"C:\trading\dukascopy\download")
        ctk.CTkEntry(df_, textvariable=self.dir_var).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(df_, text="Sfoglia", width=72, command=self.browse_dir).grid(row=0, column=1)

        # Check "Download Massivo" (riga sopra il selettore)
        self.batch_download_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(dl, text="Download Massivo", variable=self.batch_download_var,
                        command=self._on_batch_toggle).grid(row=6, column=0, columnspan=2,
                                                            padx=14, pady=(4, 2), sticky="w")

        # Selettore asset download massivo (collassato, tra le due check)
        dlm_wrap = ctk.CTkFrame(dl, fg_color="transparent")
        dlm_wrap.grid(row=7, column=0, columnspan=2, padx=14, pady=(0, 2), sticky="ew")
        dlm_wrap.grid_columnconfigure(0, weight=1)
        dlm_head = self._make_head(dlm_wrap, "dlmassive", "ASSET DOWNLOAD MASSIVO")
        dlm_head.grid(row=0, column=0, sticky="ew")
        dlm = ctk.CTkFrame(dlm_wrap, fg_color="transparent")
        dlm.grid(row=1, column=0, sticky="new")
        dlm_top = ctk.CTkFrame(dlm, fg_color="transparent")
        dlm_top.pack(fill="x", padx=6, pady=(6, 2))
        ctk.CTkButton(dlm_top, text="Tutti", width=56,
                      command=lambda: self._set_all_dl_massive_assets(True)).pack(side="right", padx=2)
        ctk.CTkButton(dlm_top, text="Nessuno", width=66,
                      command=lambda: self._set_all_dl_massive_assets(False)).pack(side="right", padx=2)
        ctk.CTkButton(dlm_top, text="Categoria", width=76,
                      command=self._select_dl_category_assets).pack(side="right", padx=2)
        dlm_scroll = ctk.CTkScrollableFrame(dlm, height=120)
        dlm_scroll.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        self.dl_massive_asset_vars = {}
        r = c = 0
        for cat, tks in ASSETS_BY_CATEGORY.items():
            for t in tks:
                sym = t.upper()
                v = ctk.BooleanVar(value=True)
                self.dl_massive_asset_vars[sym] = (cat, v)
                ctk.CTkCheckBox(dlm_scroll, text=sym, variable=v, width=110,
                                command=self._update_dl_massive_counters).grid(row=r, column=c,
                                                                               padx=4, pady=3, sticky="w")
                c += 1
                if c >= 3:
                    c = 0
                    r += 1
        self._register_body("dlmassive", dlm, initially_open=False)

        # Check "Salta se già presente" (riga sotto il selettore)
        self.skip_existing_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(dl, text="Salta se già presente", variable=self.skip_existing_var).grid(
            row=8, column=0, columnspan=2, padx=14, pady=(2, 2), sticky="w")

        self.dl_mini_bar = ctk.CTkProgressBar(dl, height=6)
        self.dl_mini_bar.set(0.0)
        self.dl_mini_bar.grid(row=9, column=0, columnspan=2, padx=14, pady=(4, 2), sticky="ew")
        db = ctk.CTkFrame(dl, fg_color="transparent")
        db.grid(row=10, column=0, columnspan=2, padx=14, pady=(4, 10), sticky="ew")
        db.grid_columnconfigure(0, weight=3)
        db.grid_columnconfigure(1, weight=1)
        self.download_btn = ctk.CTkButton(db, text="Scarica dati", font=ctk.CTkFont(size=13, weight="bold"),
                                          height=36, command=self.start_download)
        self.download_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(db, text="Stop", height=36, fg_color="#7f1d1d", hover_color="#991b1b",
                      command=self.stop_active_job).grid(row=0, column=1, sticky="ew")
        self._register_body("dl", dl, initially_open=False)

        # ---------------- BACKTESTER ----------------
        bt_wrap = ctk.CTkFrame(top_split)
        bt_wrap.grid(row=0, column=1, padx=(6, 0), pady=2, sticky="new")
        bt_wrap.grid_columnconfigure(0, weight=1)
        bt_head = self._make_head(bt_wrap, "bt", "BACKTESTER")
        bt_head.grid(row=0, column=0, sticky="ew")
        bt = ctk.CTkFrame(bt_wrap, fg_color="transparent")
        bt.grid(row=1, column=0, sticky="new")
        bt.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(bt, text="Categoria / Asset BT:").grid(row=0, column=0, padx=14, pady=3, sticky="w")
        ar = ctk.CTkFrame(bt, fg_color="transparent")
        ar.grid(row=0, column=1, padx=14, pady=3, sticky="ew")
        ar.grid_columnconfigure(1, weight=1)
        self.category_var = ctk.StringVar(value="TUTTI")
        ctk.CTkOptionMenu(ar, variable=self.category_var, values=["TUTTI"] + list(ASSETS_BY_CATEGORY.keys()),
                          command=self.on_category_change, width=105).grid(row=0, column=0, padx=(0, 6))
        self.instrument_var = ctk.StringVar(value="[INDICI] deuidxeur")
        self.instrument_combo = ctk.CTkComboBox(ar, variable=self.instrument_var, values=ALL_ASSETS)
        self.instrument_combo.grid(row=0, column=1, sticky="ew")
        ctk.CTkLabel(bt, text="Range BT (Da / A):").grid(row=1, column=0, padx=14, pady=3, sticky="w")
        bd = ctk.CTkFrame(bt, fg_color="transparent")
        bd.grid(row=1, column=1, padx=14, pady=3, sticky="ew")
        self.bt_from_var = ctk.StringVar(value="2026-01-01")
        self.bt_to_var = ctk.StringVar(value="2026-12-31")
        ctk.CTkEntry(bd, textvariable=self.bt_from_var, placeholder_text="inizio (opz.)", width=110).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(bd, textvariable=self.bt_to_var, placeholder_text="fine (opz.)", width=110).pack(side="left")
        ctk.CTkLabel(bt, text="TF Singolo / Cache:").grid(row=2, column=0, padx=14, pady=3, sticky="w")
        self.bt_tf_var = ctk.StringVar(value="H1")
        ctk.CTkOptionMenu(bt, variable=self.bt_tf_var, values=ALL_TF_OPTIONS).grid(row=2, column=1, padx=14, pady=3, sticky="ew")
        ctk.CTkLabel(bt, text="TF Cache / Massivo:").grid(row=3, column=0, padx=14, pady=3, sticky="w")
        tb = ctk.CTkFrame(bt, fg_color="transparent")
        tb.grid(row=3, column=1, padx=14, pady=3, sticky="ew")
        self.tf_vars = {}
        for name in ALL_TF_OPTIONS:
            v = ctk.BooleanVar(value=(name in DEFAULT_SELECTED_TFS))
            self.tf_vars[name] = v
            ctk.CTkCheckBox(tb, text=name, variable=v, width=54).pack(side="left", padx=1)
        ctk.CTkLabel(bt, text="Strategia:").grid(row=4, column=0, padx=14, pady=3, sticky="w")
        sr = ctk.CTkFrame(bt, fg_color="transparent")
        sr.grid(row=4, column=1, padx=14, pady=3, sticky="ew")
        sr.grid_columnconfigure(0, weight=1)
        dstrat = "STRESS_PULLBACK_DOJI" if "STRESS_PULLBACK_DOJI" in self.strategies else self.strategies[0]
        self.strategy_var = ctk.StringVar(value=dstrat)
        self.strategy_menu = ctk.CTkOptionMenu(sr, variable=self.strategy_var, values=self.strategies)
        self.strategy_menu.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(sr, text="Aggiorna", width=72, command=self.refresh_strategies).grid(row=0, column=1)
        self.rebuild_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(bt, text="Forza rebuild da tick", variable=self.rebuild_var).grid(
            row=5, column=0, columnspan=2, padx=14, pady=(2, 2), sticky="w")
        self._build_capital_prop_panel(bt, row=6)
        self.bt_mini_bar = ctk.CTkProgressBar(bt, height=6)
        self.bt_mini_bar.set(0.0)
        self.bt_mini_bar.grid(row=7, column=0, columnspan=2, padx=14, pady=(6, 2), sticky="ew")
        bf = ctk.CTkFrame(bt, fg_color="transparent")
        bf.grid(row=8, column=0, columnspan=2, padx=10, pady=(4, 10), sticky="ew")
        ctk.CTkButton(bf, text="Prepara Cache TF", height=36,
                      command=lambda: self.start_backtest_workflow(True, False)).pack(side="left", expand=True, fill="x", padx=2)
        ctk.CTkButton(bf, text="Test Singolo", height=36,
                      command=lambda: self.start_backtest_workflow(False, False)).pack(side="left", expand=True, fill="x", padx=2)
        ctk.CTkButton(bf, text="Test Massivo", height=36,
                      command=lambda: self.start_backtest_workflow(False, True)).pack(side="left", expand=True, fill="x", padx=2)
        ctk.CTkButton(bf, text="Stop", width=64, height=36, fg_color="#7f1d1d", hover_color="#991b1b",
                      command=self.stop_active_job).pack(side="left", padx=(4, 2))
        self._register_body("bt", bt, initially_open=False)

        # =============================================================
        # RIGA 1: PARAMETRI SINGOLO | SELETTORE TEST MASSIVO
        # =============================================================
        mid_split = ctk.CTkFrame(parent, fg_color="transparent")
        mid_split.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 6))
        mid_split.grid_columnconfigure(0, weight=3, uniform="mid")
        mid_split.grid_columnconfigure(1, weight=2, uniform="mid")
        mid_split.grid_rowconfigure(0, weight=1)
        self._build_single_params_panel(mid_split)
        self._build_massive_selector(mid_split)

        # =============================================================
        # RIGA 2: PARAMETRI STRATEGIA
        # =============================================================
        self._build_strategy_params_panel(parent)

        # =============================================================
        # RIGHE 3-4: OUTPUT
        # =============================================================
        out_head = self._make_head(parent, "output", "OUTPUT / LOG CLI", with_info=False)
        out_head.grid(row=3, column=0, sticky="ew", padx=12, pady=(4, 2))
        out_head.grid_columnconfigure(3, weight=1)
        self.progress_label = ctk.CTkLabel(out_head, text="Fase: IDLE  |  0.0%  |  ETA --:--", font=("Consolas", 11))
        self.progress_label.grid(row=0, column=2, padx=(14, 8), sticky="w")
        self.main_progress_bar = ctk.CTkProgressBar(out_head, height=12)
        self.main_progress_bar.set(0.0)
        self.main_progress_bar.grid(row=0, column=3, padx=(0, 10), sticky="ew")
        ctk.CTkButton(out_head, text="Pulisci Log", width=95, command=self.clear_log_and_table).grid(
            row=0, column=4, padx=(0, 8))
        out_body = ctk.CTkFrame(parent, fg_color="transparent")
        out_body.grid(row=4, column=0, sticky="ew", padx=10)
        self.log_box = ctk.CTkTextbox(out_body, height=180, font=("Consolas", 11))
        self.log_box.pack(fill="x", expand=False, pady=(0, 8))
        self._register_body("output", out_body, initially_open=False)

        # =============================================================
        # RIGHE 5-6: OPERAZIONI
        # =============================================================
        ops_head = self._make_head(parent, "ops", "OPERAZIONI (Aperte / Chiuse)", with_info=False)
        ops_head.grid(row=5, column=0, sticky="ew", padx=12, pady=(4, 2))
        ops_head.grid_columnconfigure(2, weight=1)
        self.summary_label = ctk.CTkLabel(ops_head, text="Tot: 0 | Vol: 0.00 | Profitto: 0.00 | DD: 0.00 | Balance: -",
                                          font=ctk.CTkFont(weight="bold"))
        self.summary_label.grid(row=0, column=2, padx=(0, 8), sticky="e")
        ops_body = ctk.CTkFrame(parent)
        ops_body.grid(row=6, column=0, sticky="ew", padx=10, pady=(0, 14))
        style = ttk.Style(self)
        style.theme_use("default")
        style.configure("Treeview", background="#1e1e1e", foreground="#e6e6e6", fieldbackground="#1e1e1e", rowheight=24)
        style.configure("Treeview.Heading", background="#2b2b2b", foreground="#ffffff")
        cols = ("ticket", "stato", "lato", "volume", "open_time", "close_time",
                "entry", "exit", "reason", "profit", "max_dd")
        heads = {"ticket": "#", "stato": "Stato", "lato": "Lato", "volume": "Volume", "open_time": "Apertura",
                 "close_time": "Chiusura", "entry": "Entry", "exit": "Exit", "reason": "Motivo",
                 "profit": "Profitto", "max_dd": "DD Max"}
        widths = {"ticket": 50, "stato": 72, "lato": 58, "volume": 68, "open_time": 140, "close_time": 140,
                  "entry": 92, "exit": 92, "reason": 125, "profit": 90, "max_dd": 90}
        self.trades_tree = ttk.Treeview(ops_body, columns=cols, show="headings", height=7)
        for c in cols:
            self.trades_tree.heading(c, text=heads[c])
            self.trades_tree.column(c, width=widths[c], anchor="center")
        self.trades_tree.tag_configure("dd_deep", foreground="#fca5a5")
        sb = ttk.Scrollbar(ops_body, orient="vertical", command=self.trades_tree.yview)
        self.trades_tree.configure(yscrollcommand=sb.set)
        self.trades_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._register_body("ops", ops_body, initially_open=False)

        # Trace + rendering iniziale
        self.strategy_var.trace_add("write", lambda *a: self._on_strategy_change())
        self.instrument_var.trace_add("write", lambda *a: self._update_bt_info())
        self.bt_tf_var.trace_add("write", lambda *a: self._update_bt_info())
        self._on_strategy_change()
        self._update_bt_info()
        self._update_single_info()
        self._update_massive_counters()
        self._update_dl_massive_counters()
        self._refresh_master_label()

    # =================================================================
    # SISTEMA COLLASSO / ESPLODO
    # =================================================================
    def _make_head(self, parent, key, title, with_info=True):
        head = ctk.CTkFrame(parent, fg_color="#243044", corner_radius=6)
        if with_info:
            head.grid_columnconfigure(2, weight=1)
        arrow = ctk.CTkLabel(head, text="▼", width=18, font=ctk.CTkFont(size=12))
        arrow.grid(row=0, column=0, padx=(8, 2), sticky="w")
        ttl = ctk.CTkLabel(head, text=title, font=ctk.CTkFont(size=13, weight="bold"))
        ttl.grid(row=0, column=1, sticky="w")
        info = ctk.CTkLabel(head, text="", font=ctk.CTkFont(size=10), text_color="#94a3b8")
        if with_info:
            info.grid(row=0, column=2, sticky="e", padx=(0, 10))
        for w in (head, arrow, ttl):
            w.bind("<Button-1>", lambda e, k=key: self._toggle_section(k))
        self._sections[key] = {"head": head, "body": None, "arrow": arrow, "info": info, "open": True}
        return head

    def _register_body(self, key, body, initially_open=True):
        self._sections[key]["body"] = body
        self._set_section_open(key, initially_open)

    def _set_section_open(self, key, open_state):
        s = self._sections.get(key)
        if not s or s["body"] is None:
            return
        s["open"] = bool(open_state)
        if s["open"]:
            s["body"].grid()
        else:
            s["body"].grid_remove()
        s["arrow"].configure(text="▼" if s["open"] else "►")
        if key == "massive":
            self._update_massive_counters()
        if key == "single":
            self._update_single_info()
        if key == "bt":
            self._update_bt_info()
        if key == "dlmassive":
            self._update_dl_massive_counters()
        self._refresh_master_label()

    def _toggle_section(self, key):
        s = self._sections.get(key)
        if s:
            self._set_section_open(key, not s["open"])

    def _master_toggle(self):
        any_open = any(s["open"] for s in self._sections.values() if s["body"] is not None)
        for key in list(self._sections.keys()):
            if self._sections[key]["body"] is not None:
                self._set_section_open(key, not any_open)
        self._refresh_master_label()

    def _refresh_master_label(self):
        if not hasattr(self, "master_toggle_btn"):
            return
        any_open = any(s["open"] for s in self._sections.values() if s["body"] is not None)
        self.master_toggle_btn.configure(text="Comprimi tutto" if any_open else "Espandi tutto")

    def _update_bt_info(self):
        s = self._sections.get("bt")
        if not s or not hasattr(self, "instrument_var"):
            return
        inst = self.extract_instrument(self.instrument_var.get()).upper()
        s["info"].configure(text=f"{inst} · {self.bt_tf_var.get()} · {self.strategy_var.get()}")

    def _update_single_info(self):
        s = self._sections.get("single")
        if not s or not hasattr(self, "tick_exec_var"):
            return
        mode = "TICK" if self.tick_exec_var.get() else "BAR"
        if self.lot_mode_var.get() == "FIXED":
            lot = f"FIX {self.fixed_lot_var.get()}"
        else:
            lot = f"RISK {self.risk_pct_var.get()}%"
        s["info"].configure(text=f"{mode} · {lot} · TP {self.tp_pct_var.get()}% · "
                                 f"rep {'ON' if self.single_report_var.get() else 'OFF'}")

    def _update_massive_counters(self):
        s = self._sections.get("massive")
        if not s:
            return
        na = sum(1 for _, (_, v) in getattr(self, "massive_asset_vars", {}).items() if v.get())
        ns = sum(1 for v in getattr(self, "massive_strat_vars", {}).values() if v.get())
        s["info"].configure(text=f"ASSET {na} · STRATEGIE {ns}")

    def _update_dl_massive_counters(self):
        s = self._sections.get("dlmassive")
        if not s:
            return
        n = sum(1 for _, (_, v) in getattr(self, "dl_massive_asset_vars", {}).items() if v.get())
        s["info"].configure(text=f"ASSET {n}")

    def _on_batch_toggle(self):
        on = bool(self.batch_download_var.get())
        self._set_section_open("dlmassive", on)
        self._update_dl_massive_counters()

    # =================================================================
    # DOWNLOADER: combo DW + selettore massivo
    # =================================================================
    def on_dl_category_change(self, category):
        vals = ALL_ASSETS if category == "TUTTI" else [f"[{category}] {t}" for t in ASSETS_BY_CATEGORY[category]]
        self.dl_instrument_combo.configure(values=vals)
        if vals:
            self.dl_instrument_var.set(vals[0])

    def _set_all_dl_massive_assets(self, state):
        for _, (_, v) in self.dl_massive_asset_vars.items():
            v.set(state)
        self._update_dl_massive_counters()

    def _select_dl_category_assets(self):
        cat = self.dl_category_var.get()
        for _, (ac, v) in self.dl_massive_asset_vars.items():
            v.set(True if cat == "TUTTI" else ac == cat)
        self._update_dl_massive_counters()

    # =================================================================
    # CAPITALE / PROP
    # =================================================================
    def _build_capital_prop_panel(self, parent, row=6):
        box = ctk.CTkFrame(parent, fg_color="#1b2430", border_width=1, border_color="#334155")
        box.grid(row=row, column=0, columnspan=2, padx=12, pady=(8, 2), sticky="ew")
        box.grid_columnconfigure(1, weight=1)
        box.grid_columnconfigure(3, weight=1)
        self.prop_box = box
        t = ctk.CTkFrame(box, fg_color="transparent")
        t.grid(row=0, column=0, columnspan=4, padx=10, pady=(8, 2), sticky="ew")
        ctk.CTkLabel(t, text="Capitale / Leva / Limiti Prop", font=ctk.CTkFont(size=12, weight="bold")).pack(side="left")
        ctk.CTkLabel(t, text="validi per Singolo e Massivo", font=ctk.CTkFont(size=11), text_color="#94a3b8").pack(side="left", padx=8)
        self.initial_balance_var = ctk.StringVar(value="100000")
        self.leverage_var = ctk.StringVar(value="50")
        self.prop_mode_var = ctk.BooleanVar(value=False)
        self.prop_dd_trailing_var = ctk.BooleanVar(value=True)
        self.prop_daily_dd_var = ctk.StringVar(value="3")
        self.prop_max_dd_var = ctk.StringVar(value="6")
        self.prop_consistency_var = ctk.StringVar(value="25")
        self.prop_target_var = ctk.StringVar(value="")
        self.prop_max_floating_var = ctk.StringVar(value="")
        ctk.CTkLabel(box, text="Deposito iniziale:").grid(row=1, column=0, padx=(10, 4), pady=3, sticky="w")
        ctk.CTkEntry(box, textvariable=self.initial_balance_var, width=95).grid(row=1, column=1, padx=(0, 10), pady=3, sticky="w")
        ctk.CTkLabel(box, text="Leva (intero):").grid(row=1, column=2, padx=(6, 4), pady=3, sticky="w")
        ctk.CTkEntry(box, textvariable=self.leverage_var, width=70).grid(row=1, column=3, padx=(0, 10), pady=3, sticky="w")
        ctk.CTkCheckBox(box, text="Modalità Prop", variable=self.prop_mode_var,
                        command=self._on_prop_mode_toggle).grid(row=2, column=0, columnspan=2, padx=10, pady=4, sticky="w")
        self.prop_trailing_cb = ctk.CTkCheckBox(box, text="Trailing DD (picco equity)", variable=self.prop_dd_trailing_var)
        self.prop_trailing_cb.grid(row=2, column=2, columnspan=2, padx=(6, 10), pady=4, sticky="w")
        self._prop_widgets = [self.prop_trailing_cb]
        for text, var, r, col in (("DD Giornaliero %:", self.prop_daily_dd_var, 3, 0),
                                  ("Max / Trailing DD %:", self.prop_max_dd_var, 3, 2),
                                  ("Consistenza %:", self.prop_consistency_var, 4, 0),
                                  ("Target Profitto %:", self.prop_target_var, 4, 2),
                                  ("Max Floating %:", self.prop_max_floating_var, 5, 0)):
            lbl = ctk.CTkLabel(box, text=text)
            lbl.grid(row=r, column=col, padx=(10 if col == 0 else 6, 4), pady=3, sticky="w")
            ent = ctk.CTkEntry(box, textvariable=var, width=95 if col == 0 else 70, placeholder_text="opz.")
            ent.grid(row=r, column=col + 1, padx=(0, 10), pady=3, sticky="w")
            self._prop_widgets.extend([lbl, ent])
        self.prop_hint = ctk.CTkLabel(box, text="Vuoto (o 0) = limite non attivo · Percentuali 0–100 · Leva 1:N per il margine",
                                      font=ctk.CTkFont(size=10), text_color="#8fa1b5", anchor="w")
        self.prop_hint.grid(row=6, column=0, columnspan=4, padx=10, pady=(2, 8), sticky="ew")
        self._on_prop_mode_toggle()

    def _on_prop_mode_toggle(self):
        active = bool(self.prop_mode_var.get())
        if hasattr(self, "prop_box"):
            self.prop_box.configure(border_color="#3b82f6" if active else "#334155")
        for w in getattr(self, "_prop_widgets", []):
            if isinstance(w, ctk.CTkLabel):
                w.configure(text_color="#e6e6e6" if active else "#6b7280")
            else:
                try:
                    w.configure(state="normal" if active else "disabled")
                except Exception:
                    pass

    def _validate_capital_prop(self):
        try:
            b = self.initial_balance_var.get().strip().replace(",", ".")
            if not b:
                raise ValueError("Il deposito iniziale è obbligatorio (default 100000).")
            balance = float(b)
            if balance <= 0:
                raise ValueError("Il deposito iniziale deve essere maggiore di 0.")
            lv = self.leverage_var.get().strip()
            if not lv:
                raise ValueError("La leva è obbligatoria (default 50).")
            if not lv.lstrip("+").isdigit():
                raise ValueError("La leva deve essere un numero INTERO (es. 50).")
            leverage = int(lv)
            if leverage < 1:
                raise ValueError("La leva deve essere un intero >= 1.")
            cp = {"balance": balance, "leverage": leverage, "enabled": bool(self.prop_mode_var.get()),
                  "trailing": bool(self.prop_dd_trailing_var.get())}
            for k, var, lab in (("daily_dd", self.prop_daily_dd_var, "DD Giornaliero"),
                                ("max_dd", self.prop_max_dd_var, "Max / Trailing DD"),
                                ("consistency", self.prop_consistency_var, "Consistenza"),
                                ("target", self.prop_target_var, "Target Profitto"),
                                ("max_floating", self.prop_max_floating_var, "Max Floating")):
                raw = var.get().strip().replace(",", ".")
                if not raw:
                    cp[k] = None
                    continue
                v = float(raw)
                if not (0.0 <= v <= 100.0):
                    raise ValueError(f"{lab}: valore fuori intervallo (0–100).")
                cp[k] = v
            return cp
        except ValueError as e:
            messagebox.showerror("Errore parametri Capitale / Prop", str(e))
            return None

    def _capital_prop_args(self, cp):
        a = ["--initial-balance", f"{cp['balance']:.2f}", "--leverage", str(cp["leverage"])]
        if not cp.get("enabled"):
            return a + ["--prop-mode", "0"]
        a += ["--prop-mode", "1", "--prop-dd-trailing", "1" if cp.get("trailing") else "0"]
        for flag, k in (("--prop-daily-dd", "daily_dd"), ("--prop-max-dd", "max_dd"),
                        ("--prop-consistency", "consistency"), ("--prop-target", "target"),
                        ("--prop-max-floating", "max_floating")):
            if cp.get(k) is not None:
                a += [flag, f"{cp[k]:g}"]
        return a

    # =================================================================
    # PARAMETRI SINGOLO (collassabile)
    # =================================================================
    def _build_single_params_panel(self, parent):
        box = ctk.CTkFrame(parent)
        box.grid(row=0, column=0, padx=(0, 6), pady=2, sticky="new")
        box.grid_columnconfigure(0, weight=1)
        head = self._make_head(box, "single", "PARAMETRI SINGOLO TEST")
        head.grid(row=0, column=0, sticky="ew")
        b = ctk.CTkFrame(box, fg_color="transparent")
        b.grid(row=1, column=0, sticky="new")

        self.trade_mode_var = ctk.StringVar(value="NORMAL")
        self.lot_mode_var = ctk.StringVar(value="FIXED")
        self.tp_pct_var = ctk.StringVar(value="1.5")
        self.max_spread_var = ctk.StringVar(value="1000.0")
        self.risk_pct_var = ctk.StringVar(value="0.25")
        self.fixed_lot_var = ctk.StringVar(value="0.10")
        self.sl_rev_var = ctk.BooleanVar(value=False)
        self.sl_rev_thr_var = ctk.StringVar(value="0.90")
        self.sl_rev_mult_var = ctk.StringVar(value="2.0")
        self.step5_var = ctk.BooleanVar(value=False)
        self.step5_pct_var = ctk.StringVar(value="0.05")
        self.ncp_var = ctk.BooleanVar(value=False)
        self.ncp_wait_var = ctk.StringVar(value="1")
        self.single_report_var = ctk.BooleanVar(value=True)
        self.tick_exec_var = ctk.BooleanVar(value=False)
        self.slippage_var = ctk.StringVar(value="0")
        self.comm_var = ctk.StringVar(value="0")
        self.swap_long_var = ctk.StringVar(value="0")
        self.swap_short_var = ctk.StringVar(value="0")

        ctk.CTkLabel(b, text="Modo:").grid(row=0, column=0, padx=(10, 4), pady=4, sticky="w")
        ctk.CTkOptionMenu(b, variable=self.trade_mode_var, values=["NORMAL", "INVERSE"], width=105).grid(row=0, column=1, padx=4, pady=4, sticky="w")
        ctk.CTkLabel(b, text="Lotti:").grid(row=0, column=2, padx=(10, 4), pady=4, sticky="w")
        ctk.CTkOptionMenu(b, variable=self.lot_mode_var, values=["FIXED", "RISK"], width=95).grid(row=0, column=3, padx=4, pady=4, sticky="w")
        ctk.CTkLabel(b, text="Lot / Risk%:").grid(row=0, column=4, padx=(10, 4), pady=4, sticky="w")
        lp = ctk.CTkFrame(b, fg_color="transparent")
        lp.grid(row=0, column=5, padx=(4, 10), pady=4, sticky="w")
        ctk.CTkEntry(lp, textvariable=self.fixed_lot_var, width=62).pack(side="left", padx=(0, 4))
        ctk.CTkEntry(lp, textvariable=self.risk_pct_var, width=62).pack(side="left")
        ctk.CTkLabel(b, text="TP %:").grid(row=1, column=0, padx=(10, 4), pady=4, sticky="w")
        ctk.CTkEntry(b, textvariable=self.tp_pct_var, width=105).grid(row=1, column=1, padx=4, pady=4, sticky="w")
        ctk.CTkLabel(b, text="Max Spread:").grid(row=1, column=2, padx=(10, 4), pady=4, sticky="w")
        ctk.CTkEntry(b, textvariable=self.max_spread_var, width=95).grid(row=1, column=3, padx=4, pady=4, sticky="w")
        ctk.CTkCheckBox(b, text="Report CSV operazioni", variable=self.single_report_var).grid(
            row=1, column=4, columnspan=2, padx=(10, 10), pady=4, sticky="w")
        ctk.CTkCheckBox(b, text="Copertura SL", variable=self.sl_rev_var).grid(row=2, column=0, columnspan=2, padx=10, pady=4, sticky="w")
        ctk.CTkLabel(b, text="Soglia / Mult:").grid(row=2, column=2, columnspan=2, padx=(10, 4), pady=4, sticky="w")
        rp = ctk.CTkFrame(b, fg_color="transparent")
        rp.grid(row=2, column=4, columnspan=2, padx=(4, 10), pady=4, sticky="w")
        ctk.CTkEntry(rp, textvariable=self.sl_rev_thr_var, width=62).pack(side="left", padx=(0, 4))
        ctk.CTkEntry(rp, textvariable=self.sl_rev_mult_var, width=62).pack(side="left")
        ctk.CTkCheckBox(b, text="Trailing 5%", variable=self.step5_var).grid(row=3, column=0, columnspan=2, padx=10, pady=4, sticky="w")
        ctk.CTkEntry(b, textvariable=self.step5_pct_var, width=95).grid(row=3, column=2, padx=4, pady=4, sticky="w")
        ctk.CTkCheckBox(b, text="Next Candle", variable=self.ncp_var).grid(row=3, column=3, columnspan=2, padx=6, pady=4, sticky="w")
        ctk.CTkEntry(b, textvariable=self.ncp_wait_var, width=62).grid(row=3, column=5, padx=(4, 10), pady=4, sticky="w")
        ctk.CTkCheckBox(b, text="Esecuzione tick-by-tick (RAW)", variable=self.tick_exec_var).grid(
            row=4, column=0, columnspan=3, padx=10, pady=4, sticky="w")
        ctk.CTkLabel(b, text="Slippage (punti):").grid(row=4, column=3, padx=(10, 4), pady=4, sticky="w")
        ctk.CTkEntry(b, textvariable=self.slippage_var, width=70).grid(row=4, column=4, padx=4, pady=4, sticky="w")
        ctk.CTkLabel(b, text="solo entry", font=ctk.CTkFont(size=10), text_color="#94a3b8").grid(
            row=4, column=5, padx=(4, 10), pady=4, sticky="w")
        ctk.CTkLabel(b, text="Comm €/lotto/lato:").grid(row=5, column=0, padx=(10, 4), pady=(4, 10), sticky="w")
        ctk.CTkEntry(b, textvariable=self.comm_var, width=95).grid(row=5, column=1, padx=4, pady=(4, 10), sticky="w")
        ctk.CTkLabel(b, text="Swap L / S:").grid(row=5, column=2, padx=(10, 4), pady=(4, 10), sticky="w")
        sp = ctk.CTkFrame(b, fg_color="transparent")
        sp.grid(row=5, column=3, columnspan=2, padx=4, pady=(4, 10), sticky="w")
        ctk.CTkEntry(sp, textvariable=self.swap_long_var, width=62).pack(side="left", padx=(0, 4))
        ctk.CTkEntry(sp, textvariable=self.swap_short_var, width=62).pack(side="left")
        ctk.CTkLabel(b, text="per notte @22", font=ctk.CTkFont(size=10), text_color="#94a3b8").grid(
            row=5, column=5, padx=(4, 10), pady=(4, 10), sticky="w")
        self._register_body("single", b, initially_open=False)

    # =================================================================
    # PANNELLO PARAMETRI STRATEGIA (collassabile)
    # =================================================================
    def _build_strategy_params_panel(self, parent):
        box = ctk.CTkFrame(parent)
        box.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 6))
        box.grid_columnconfigure(0, weight=1)
        head = self._make_head(box, "stratparams", "PARAMETRI STRATEGIA (dal file in strategy/)")
        head.grid(row=0, column=0, sticky="ew")
        b = ctk.CTkFrame(box, fg_color="transparent")
        b.grid(row=1, column=0, sticky="ew")
        b.grid_columnconfigure(0, weight=1)
        self.strat_info_label = ctk.CTkLabel(b, text="", font=ctk.CTkFont(size=10),
                                             text_color="#94a3b8", anchor="w", justify="left")
        self.strat_info_label.grid(row=0, column=0, columnspan=8, padx=10, pady=(6, 2), sticky="w")
        self.strat_params_box = b
        self._register_body("stratparams", b, initially_open=False)

    def _on_strategy_change(self):
        name = self.strategy_var.get().strip().upper()
        meta = self.strategy_meta.get(name)
        s = self._sections.get("stratparams")
        if s:
            s["info"].configure(text=f"{name}" + (f" v{meta.get('version', 1)}" if meta else ""))
        for w in getattr(self, "_strat_param_widgets", []):
            w.destroy()
        self._strat_param_widgets = []
        self.strat_param_vars = {}
        box = self.strat_params_box
        if meta is None:
            lbl = ctk.CTkLabel(box, text="(metadati non disponibili: premi Aggiorna)",
                               font=ctk.CTkFont(size=10), text_color="#94a3b8")
            lbl.grid(row=1, column=0, padx=10, pady=(0, 8), sticky="w")
            self._strat_param_widgets.append(lbl)
            self.strat_info_label.configure(text="")
            self._update_bt_info()
            return
        tfs = ", ".join(meta.get("required_tfs", [])) or "nessuno"
        self.strat_info_label.configure(
            text=f"v{meta.get('version', 1)} — {meta.get('description', '')} | TF extra: {tfs}")
        params = meta.get("params", {}) or {}
        if not params:
            lbl = ctk.CTkLabel(box, text="Nessun parametro configurabile.",
                               font=ctk.CTkFont(size=10), text_color="#94a3b8")
            lbl.grid(row=1, column=0, padx=10, pady=(0, 8), sticky="w")
            self._strat_param_widgets.append(lbl)
            self._update_bt_info()
            return
        col = 0
        row = 1
        for key, spec in params.items():
            if not isinstance(spec, dict):
                spec = {"type": type(spec).__name__, "default": spec}
            label = spec.get("label", key)
            ptype = str(spec.get("type", "float")).lower()
            lbl = ctk.CTkLabel(box, text=f"{label}:")
            lbl.grid(row=row, column=col, padx=(10, 4), pady=3, sticky="w")
            self._strat_param_widgets.append(lbl)
            if ptype == "bool":
                var = ctk.BooleanVar(value=bool(spec.get("default", False)))
                w = ctk.CTkCheckBox(box, text="", variable=var)
            else:
                var = ctk.StringVar(value=str(spec.get("default", "")))
                w = ctk.CTkEntry(box, textvariable=var, width=80)
            w.grid(row=row, column=col + 1, padx=(0, 14), pady=3, sticky="w")
            self._strat_param_widgets.append(w)
            self.strat_param_vars[key] = (var, spec, ptype)
            col += 2
            if col >= 8:
                col = 0
                row += 1
        pad = ctk.CTkLabel(box, text="")
        pad.grid(row=row + 1, column=0, pady=(0, 6))
        self._strat_param_widgets.append(pad)
        self._update_bt_info()

    def _strategy_param_args(self):
        out = []
        for key, (var, spec, ptype) in self.strat_param_vars.items():
            if ptype == "bool":
                out += ["--param", f"{key}={'1' if var.get() else '0'}"]
            else:
                raw = var.get().strip()
                if raw == "":
                    raw = str(spec.get("default", ""))
                out += ["--param", f"{key}={raw}"]
        return out

    # =================================================================
    # SELETTORE TEST MASSIVO (collassabile)
    # =================================================================
    def _build_massive_selector(self, parent):
        box = ctk.CTkFrame(parent)
        box.grid(row=0, column=1, padx=(6, 0), pady=2, sticky="new")
        box.grid_columnconfigure(0, weight=1)
        head = self._make_head(box, "massive", "SELETTORE TEST MASSIVO")
        head.grid(row=0, column=0, sticky="ew")
        b = ctk.CTkFrame(box, fg_color="transparent")
        b.grid(row=1, column=0, sticky="new")

        top = ctk.CTkFrame(b, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkLabel(top, text="Asset:", font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkButton(top, text="Tutti", width=56, command=lambda: self._set_all_massive_assets(True)).pack(side="right", padx=2)
        ctk.CTkButton(top, text="Nessuno", width=66, command=lambda: self._set_all_massive_assets(False)).pack(side="right", padx=2)
        ctk.CTkButton(top, text="Categoria", width=76, command=self._select_current_category_assets).pack(side="right", padx=2)
        sc = ctk.CTkScrollableFrame(b, height=130)
        sc.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.massive_asset_vars = {}
        r = c = 0
        for cat, tks in ASSETS_BY_CATEGORY.items():
            for t in tks:
                sym = t.upper()
                v = ctk.BooleanVar(value=True)
                self.massive_asset_vars[sym] = (cat, v)
                ctk.CTkCheckBox(sc, text=sym, variable=v, width=110,
                                command=self._update_massive_counters).grid(row=r, column=c, padx=4, pady=3, sticky="w")
                c += 1
                if c >= 3:
                    c = 0
                    r += 1
        ctk.CTkLabel(b, text="Strategie per Test Massivo:", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=10, pady=(4, 2))
        self.massive_strat_scroll = ctk.CTkScrollableFrame(b, height=70)
        self.massive_strat_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.massive_strat_vars = {}
        self._rebuild_massive_strategy_checks()
        self._register_body("massive", b, initially_open=False)

    def _rebuild_massive_strategy_checks(self):
        if not hasattr(self, "massive_strat_scroll"):
            return
        for w in self.massive_strat_scroll.winfo_children():
            w.destroy()
        keep = {k: v.get() for k, v in getattr(self, "massive_strat_vars", {}).items()}
        self.massive_strat_vars = {}
        names = list(self.strategy_meta.keys()) or list(self.strategies)
        for i, nm in enumerate(names):
            var = ctk.BooleanVar(value=keep.get(nm, True))
            self.massive_strat_vars[nm] = var
            ctk.CTkCheckBox(self.massive_strat_scroll, text=nm, variable=var, width=200,
                            command=self._update_massive_counters).grid(row=i // 2, column=i % 2,
                                                                        padx=6, pady=3, sticky="w")
        self._update_massive_counters()

    def _set_all_massive_assets(self, state):
        for _, (_, v) in self.massive_asset_vars.items():
            v.set(state)
        self._update_massive_counters()

    def _select_current_category_assets(self):
        cat = self.category_var.get()
        for _, (ac, v) in self.massive_asset_vars.items():
            v.set(True if cat == "TUTTI" else ac == cat)
        self._update_massive_counters()

    # =================================================================
    # UTILITY
    # =================================================================
    def _get_backtest_script_path(self):
        base = os.path.dirname(os.path.abspath(__file__))
        cand = os.path.join(base, BACKTEST_SCRIPT_NAME)
        if os.path.isfile(cand):
            return cand
        for n in BACKTEST_SCRIPT_FALLBACKS:
            p = os.path.join(base, n)
            if os.path.isfile(p):
                return p
        m = sorted(glob.glob(os.path.join(base, "dukascopy_backtest*.py")))
        return m[0] if m else cand

    def load_strategy_meta(self):
        script = self._get_backtest_script_path()
        if os.path.isfile(script):
            try:
                r = subprocess.run([sys.executable, script, "--describe-strategies"],
                                   capture_output=True, text=True, timeout=30)
                if r.returncode == 0 and r.stdout.strip():
                    metas = json.loads(r.stdout)
                    if isinstance(metas, list):
                        self.strategy_meta = {m["name"]: m for m in metas}
                        return [m["name"] for m in metas]
            except Exception:
                pass
        return None

    def load_strategies(self):
        names = self.load_strategy_meta()
        if names:
            return names
        script = self._get_backtest_script_path()
        if os.path.isfile(script):
            try:
                r = subprocess.run([sys.executable, script, "--list-strategies"],
                                   capture_output=True, text=True, timeout=25)
                if r.returncode == 0 and r.stdout.strip():
                    f = [x.strip().upper() for x in r.stdout.strip().split(",") if x.strip()]
                    if f:
                        return f
            except Exception:
                pass
        return list(FALLBACK_STRATEGIES)

    def refresh_strategies(self):
        self.strategies = self.load_strategies()
        self.strategy_menu.configure(values=self.strategies)
        if self.strategy_var.get() not in self.strategies:
            self.strategy_var.set(self.strategies[0])
        self._rebuild_massive_strategy_checks()
        self._on_strategy_change()
        self.log(f"[INFO] Strategie caricate: {', '.join(self.strategies)}")

    def on_category_change(self, category):
        vals = ALL_ASSETS if category == "TUTTI" else [f"[{category}] {t}" for t in ASSETS_BY_CATEGORY[category]]
        self.instrument_combo.configure(values=vals)
        if vals:
            self.instrument_var.set(vals[0])

    def extract_instrument(self, raw):
        v = raw.strip().lower()
        return v.split("]", 1)[1].strip() if "]" in v else v

    def browse_dir(self):
        f = filedialog.askdirectory(initialdir=self.dir_var.get())
        if f:
            self.dir_var.set(f)

    def log(self, text):
        c = text.rstrip("\r\n")
        self.log_box.insert("end", c + "\n")
        self.log_box.see("end")
        if c.strip():
            self.status_var.set(c.strip()[-140:])

    def _set_progress(self, phase, pct, detail="", eta="--:--", cur=None, tot=None):
        pct = max(0.0, min(100.0, float(pct)))
        self.main_progress_bar.set(pct / 100.0)
        cnt = f"  |  {int(cur)}/{int(tot)}" if (cur is not None and tot is not None and tot > 0) else ""
        self.progress_label.configure(text=f"Fase: {phase}{cnt}  |  {pct:.1f}%  |  ETA {eta}")
        if phase in ("DOWNLOAD", "PREFLIGHT"):
            self.dl_mini_bar.set(pct / 100.0)
            self.bt_mini_bar.set(0.0)
        elif phase in ("CACHE", "SINGLE", "MASSIVE"):
            self.bt_mini_bar.set(pct / 100.0)
        if detail:
            self.status_var.set(f"[{phase}]{cnt} {detail} ({pct:.1f}%)")

    def _handle_progress_line(self, line):
        if not line.startswith("[PROG] "):
            return False
        parts = dict(i.split("=", 1) for i in line[7:].split("|") if "=" in i)
        phase = parts.get("phase", "RUN")
        cur = float(parts.get("cur", "0"))
        tot = max(1.0, float(parts.get("tot", "1")))
        pct = float(parts.get("pct", "0"))
        detail = parts.get("detail", "")
        now = time.monotonic()
        if phase != self._progress_phase or cur <= 1 or self._progress_start_ts is None:
            self._progress_phase = phase
            self._progress_start_ts = now
            self._last_eta_txt = "--:--"
        elif cur > 0 and pct > 0.5:
            eta = (now - self._progress_start_ts) * (100.0 - pct) / pct
            m, s = divmod(max(0, int(eta)), 60)
            self._last_eta_txt = f"{m:02d}:{s:02d}"
        self.after(0, self._set_progress, phase, pct, detail, self._last_eta_txt, int(cur), int(tot))
        return True

    def stop_active_job(self):
        self._stop_event.set()
        for pr in (self._active_download_proc, self._active_process):
            if pr is not None and pr.poll() is None:
                try:
                    pr.terminate()
                    self.log("[STOP] Interruzione richiesta...")
                except Exception as e:
                    self.log(f"[STOP] Errore: {e}")

    def _run_download_console(self, cmd, out_dir, title="Dukascopy Download"):
        q = " ".join(f'"{c}"' if (" " in c or "&" in c) else c for c in cmd)
        flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
        sc = ["cmd.exe", "/c", f"title {title} && {q}"] if os.name == "nt" else cmd
        pr = subprocess.Popen(sc, cwd=out_dir if os.path.isdir(out_dir) else None, creationflags=flags)
        self._active_download_proc = pr
        try:
            return pr.wait()
        finally:
            self._active_download_proc = None

    def clear_trades_table(self):
        for r in self.trades_tree.get_children():
            self.trades_tree.delete(r)
        self.summary_label.configure(text="Tot: 0 | Vol: 0.00 | Profitto: 0.00 | DD: 0.00 | Balance: -")

    def clear_log_and_table(self):
        self.log_box.delete("1.0", "end")
        self.clear_trades_table()

    def populate_trades_table(self, trades, balance=None, prop=None, dd_summary=None):
        self.clear_trades_table()
        tv = tp = tdd = 0.0
        worst = 0.0
        for t in trades:
            vol = float(t.get("volume", 0.0))
            pnl = float(t.get("pnl", t.get("profit", 0.0)))
            mdd = float(t.get("max_dd_trade", 0.0))
            tv += vol
            tp += pnl
            tdd += mdd
            worst = min(worst, mdd)
            tags = ("dd_deep",) if mdd < 0 and abs(mdd) > abs(pnl) else ()
            self.trades_tree.insert("", "end", tags=tags, values=(
                t.get("ticket", ""), "APERTA" if t.get("is_open") else "CHIUSA", t.get("side", ""),
                f"{vol:.2f}", t.get("open_time", ""), t.get("close_time", t.get("time", "")),
                t.get("entry", t.get("price_open", "")), t.get("exit", ""), t.get("reason", ""),
                f"{pnl:+.2f}", f"{mdd:.2f}"))
        if dd_summary:
            tdd = float(dd_summary.get("total", tdd))
            worst = float(dd_summary.get("worst", worst))
        bal = f"{float(balance):.2f}" if balance is not None else "-"
        pt = ""
        if prop:
            pt = f" | Prop: {prop.get('status', '-')}"
            if prop.get("reason"):
                pt += f" ({prop['reason']})"
        self.summary_label.configure(
            text=f"Tot: {len(trades)} | Vol: {tv:.2f} | Profitto: {tp:+.2f} | "
                 f"DD: {tdd:.2f} (max {worst:.2f}) | Balance: {bal}{pt}")

    @staticmethod
    def _is_anomaly_file(p):
        n = p.name.lower()
        return n.startswith("anomalies_") or n.startswith("anomaly_") or "_anomalies" in n

    def _raw_exists(self, symbol_lower, raw_dir):
        p = Path(raw_dir)
        d = p / f"{symbol_lower}.csv"
        try:
            if d.is_file() and d.stat().st_size > 0 and not self._is_anomaly_file(d):
                return True
        except OSError:
            pass
        if p.is_dir():
            for m in p.rglob("*.csv"):
                try:
                    if self._is_anomaly_file(m) or not m.is_file() or m.stat().st_size == 0:
                        continue
                except OSError:
                    continue
                if symbol_lower in m.name.lower():
                    return True
        return False

    def _build_download_cmd(self, instrument, date_from, date_to, tf, fmt, price_type, out_dir):
        cmd = ["npx", "-y", "dukascopy-node", "-i", instrument, "-from", date_from, "-to", date_to,
               "-t", tf, "-f", fmt, "-p", price_type, "-dir", out_dir, "-df", "iso"]
        if self.volumes_var.get():
            cmd.append("-v")
        return cmd

    def _run_process_stream(self, cmd, use_shell=False):
        pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              shell=use_shell, encoding="utf-8", errors="replace")
        self._active_process = pr
        try:
            for line in pr.stdout:
                c = line.rstrip("\r\n")
                if not self._handle_progress_line(c):
                    self.after(0, self.log, c)
            pr.wait()
            return pr.returncode
        finally:
            self._active_process = None

    # =================================================================
    # DOWNLOAD
    # =================================================================
    def start_download(self):
        dfrom, dto = self.dl_from_var.get().strip(), self.dl_to_var.get().strip()
        tf = self.dl_tf_var.get().strip().lower()
        fmt, ptype = self.format_var.get().strip(), self.price_type_var.get().strip()
        out = self.dir_var.get().strip()
        if not dfrom or not dto or not out:
            messagebox.showerror("Errore", "Compila Range RAW (Da/A) e Cartella di destinazione.")
            return
        if self.batch_download_var.get():
            # Download MASSIVO: usa il selettore asset del downloader (la combo DW è ignorata)
            targets = [s.lower() for s, (_, v) in self.dl_massive_asset_vars.items() if v.get()]
            if not targets:
                messagebox.showwarning("Nessun asset", "Spunta almeno un asset nel selettore Asset Download Massivo.")
                return
        else:
            # Download SINGOLO: usa la combo Categoria / Asset DW
            inst = self.extract_instrument(self.dl_instrument_var.get())
            if not inst:
                messagebox.showerror("Errore", "Compila Categoria / Asset DW.")
                return
            targets = [inst]
        if tf != "tick":
            self.log(f"[WARN] TF Download impostato su '{tf}' (diverso da 'tick').")
        os.makedirs(out, exist_ok=True)
        self._stop_event.clear()
        self.download_btn.configure(state="disabled", text="Download...")
        self.log_box.delete("1.0", "end")
        self._set_section_open("output", True)
        threading.Thread(target=self._download_queue_worker,
                         args=(targets, dfrom, dto, tf, fmt, ptype, out), daemon=True).start()

    def _download_queue_worker(self, targets, dfrom, dto, tf, fmt, ptype, out):
        ok = skip = err = 0
        total = len(targets)
        start = time.monotonic()
        try:
            for i, sym in enumerate(targets, start=1):
                if self._stop_event.is_set():
                    self.after(0, self.log, "[STOP] Coda download interrotta.")
                    break
                sl = sym.lower()
                if self.skip_existing_var.get() and self._raw_exists(sl, out):
                    skip += 1
                    self.after(0, self.log, f"[{i}/{total}] SKIP (già presente): {sl}")
                else:
                    cmd = self._build_download_cmd(sl, dfrom, dto, tf, fmt, ptype, out)
                    self.after(0, self.log, f"[{i}/{total}] Terminale aperto per: {sl}")
                    rc = self._run_download_console(cmd, out, title=f"Dukascopy [{i}/{total}] {sym.upper()}")
                    if rc == 0:
                        ok += 1
                    else:
                        err += 1
                        self.after(0, self.log, f"[{i}/{total}] ERRORE ({rc}): {sl}")
                pct = i / max(1, total) * 100.0
                eta = "--:--"
                if i < total and pct > 0:
                    m, s = divmod(int((time.monotonic() - start) * (100.0 - pct) / pct), 60)
                    eta = f"{m:02d}:{s:02d}"
                elif i == total:
                    eta = "00:00"
                self.after(0, self._set_progress, "DOWNLOAD", pct, f"{i}/{total} {sl}", eta)
            self.after(0, self.log, f"\n[COMPLETATO] Download RAW: {ok} OK, {skip} skip, {err} errori.")
        finally:
            self.after(0, lambda: self.download_btn.configure(state="normal", text="Scarica dati"))

    # =================================================================
    # BACKTEST
    # =================================================================
    def _validate_single_params(self):
        try:
            float(self.fixed_lot_var.get().strip())
            float(self.risk_pct_var.get().strip())
            float(self.tp_pct_var.get().strip())
            float(self.max_spread_var.get().strip())
            float(self.sl_rev_thr_var.get().strip())
            float(self.sl_rev_mult_var.get().strip())
            float(self.step5_pct_var.get().strip())
            int(self.ncp_wait_var.get().strip())
            if float(self.slippage_var.get().strip().replace(",", ".")) < 0:
                raise ValueError
            if float(self.comm_var.get().strip().replace(",", ".")) < 0:
                raise ValueError
            float(self.swap_long_var.get().strip().replace(",", "."))
            float(self.swap_short_var.get().strip().replace(",", "."))
            return True
        except ValueError:
            messagebox.showerror("Errore parametri",
                                 "Controlla i campi numerici: slippage e commissioni devono essere >= 0.")
            return False

    def _ask_missing_raw_action(self, missing, tick_mode=False):
        win = ctk.CTkToplevel(self)
        win.title("Dati RAW mancanti")
        win.geometry("540x240")
        win.grab_set()
        choice = {"val": "cancel"}
        msg = ("Nessun CSV tick per:\n" + ", ".join(missing)
               + "\n\nCartella RAW: " + self.dir_var.get().strip())
        if tick_mode:
            msg += "\n\nEsecuzione TICK: colonne attese timestamp, askPrice, bidPrice."
        msg += "\n\nCome vuoi procedere?"
        ctk.CTkLabel(win, text=msg, justify="left", wraplength=500).pack(padx=18, pady=(18, 12), anchor="w")
        b = ctk.CTkFrame(win, fg_color="transparent")
        b.pack(fill="x", padx=18, pady=(6, 18))

        def pick(v):
            choice["val"] = v
            win.destroy()

        ctk.CTkButton(b, text="Scarica e prosegui", command=lambda: pick("download")).pack(side="left", padx=4)
        ctk.CTkButton(b, text="Salta mancanti", command=lambda: pick("skip")).pack(side="left", padx=4)
        ctk.CTkButton(b, text="Annulla", fg_color="#4b5563", command=lambda: pick("cancel")).pack(side="right", padx=4)
        self.wait_window(win)
        return choice["val"]

    def start_backtest_workflow(self, cache_only, massive):
        symbol = self.extract_instrument(self.instrument_var.get()).upper()
        bt_tf = self.bt_tf_var.get().strip().upper()
        selected = [t for t, v in self.tf_vars.items() if v.get()]
        strategy = self.strategy_var.get().strip().upper()
        raw_dir = self.dir_var.get().strip()

        cp = self._validate_capital_prop()
        if cp is None:
            return
        if massive and cp.get("enabled"):
            answer = messagebox.askyesnocancel(
                "Test Massivo con Prop?",
                "La spunta 'Modalità Prop' è attiva.\n\n"
                "SÌ = lancia il massivo applicando i limiti Prop\n"
                "      (i run che violano DD giornaliero / Max DD / Max Floating\n"
                "       vengono fermati; Target e Consistenza valutati a fine run).\n"
                "NO = lancia il massivo SENZA parametri Prop.\n"
                "ANNULLA = non lanciare il test.\n\n"
                f"Parametri: DDday {cp.get('daily_dd') or '-'}% | DDmax {cp.get('max_dd') or '-'}% | "
                f"Cons {cp.get('consistency') or '-'}% | Target {cp.get('target') or '-'}% | "
                f"Float {cp.get('max_floating') or '-'}%",
            )
            if answer is None:
                return
            if not answer:
                cp = dict(cp)
                cp["enabled"] = False
                cp["massive_off_choice"] = True
        self._cap_prop = cp

        if massive:
            targets = [s for s, (_, v) in self.massive_asset_vars.items() if v.get()]
            if not targets:
                messagebox.showwarning("Nessun asset", "Seleziona almeno un asset per il Test Massivo.")
                return
            if not selected:
                messagebox.showwarning("Nessun TF", "Seleziona almeno un TF nelle checkbox Cache / Massivo.")
                return
            sel_strats = [s for s, v in getattr(self, "massive_strat_vars", {}).items() if v.get()]
            if not sel_strats:
                messagebox.showwarning("Nessuna strategia", "Spunta almeno una strategia per il Test Massivo.")
                return
            self._sel_strats = sel_strats
        else:
            if not symbol:
                messagebox.showerror("Errore", "Seleziona un asset BT.")
                return
            targets = [symbol]
            self._sel_strats = None
            if not cache_only and not self._validate_single_params():
                return

        tick_mode = bool(self.tick_exec_var.get()) and not massive and not cache_only
        missing = [s for s in targets if not self._raw_exists(s.lower(), raw_dir)]
        if missing:
            action = self._ask_missing_raw_action(missing, tick_mode=tick_mode)
            if action == "cancel":
                return
            if action == "skip":
                targets = [s for s in targets if s not in missing]
                if not targets:
                    messagebox.showinfo("Nulla da eseguire", "Nessun asset con CSV tick disponibili.")
                    return
            elif action == "download":
                self._stop_event.clear()
                self.download_btn.configure(state="disabled", text="Download...")
                self.log_box.delete("1.0", "end")
                self._set_section_open("output", True)
                threading.Thread(target=self._download_then_backtest_worker,
                                 args=(missing, targets, cache_only, massive, symbol, bt_tf,
                                       selected, strategy, raw_dir), daemon=True).start()
                return
        self._launch_backtest_thread(cache_only, massive, symbol, bt_tf, selected, targets, strategy)

    def _download_then_backtest_worker(self, missing, targets, cache_only, massive, symbol,
                                       bt_tf, selected, strategy, raw_dir):
        dfrom, dto = self.dl_from_var.get().strip(), self.dl_to_var.get().strip()
        tf = self.dl_tf_var.get().strip().lower()
        fmt, ptype = self.format_var.get().strip(), self.price_type_var.get().strip()
        os.makedirs(raw_dir, exist_ok=True)
        try:
            total = len(missing)
            for i, sym in enumerate(missing, start=1):
                if self._stop_event.is_set():
                    return
                cmd = self._build_download_cmd(sym.lower(), dfrom, dto, tf, fmt, ptype, raw_dir)
                self.after(0, self.log, f"[PREFLIGHT {i}/{total}] Scarico {sym}...")
                rc = self._run_process_stream(cmd, use_shell=True)
                self.after(0, self._set_progress, "PREFLIGHT", i / max(1, total) * 100.0, f"{sym} rc={rc}", "--:--")
        finally:
            self.after(0, lambda: self.download_btn.configure(state="normal", text="Scarica dati"))
        if not self._stop_event.is_set():
            avail = [s for s in targets if self._raw_exists(s.lower(), raw_dir)]
            if avail:
                self.after(0, self._launch_backtest_thread, cache_only, massive, symbol, bt_tf, selected, avail, strategy)

    def _launch_backtest_thread(self, cache_only, massive, symbol, bt_tf, selected, targets, strategy):
        script = self._get_backtest_script_path()
        cmd = [sys.executable, script, "--symbol", symbol, "--tf", bt_tf, "--strategy", strategy,
               "--raw-dir", self.dir_var.get().strip()]
        cp = getattr(self, "_cap_prop", None)
        if cp:
            cmd.extend(self._capital_prop_args(cp))
        if cp and massive and cp.get("massive_off_choice"):
            self.log("[PROP] Limiti Prop disattivati per questo lancio (scelta al dialogo).")
        self._last_report_path = None
        tjson = None
        bf, bt = self.bt_from_var.get().strip(), self.bt_to_var.get().strip()
        if bf:
            cmd += ["--date-from", bf]
        if bt:
            cmd += ["--date-to", bt]

        tick_mode = False
        if massive:
            cmd += ["--massive", "--symbols", ",".join(targets), "--tfs", ",".join(selected)]
            sel = getattr(self, "_sel_strats", None)
            if sel:
                cmd += ["--strategies", ",".join(sel)]
            self.clear_trades_table()
        elif cache_only:
            cmd.append("--cache-only")
            if selected:
                cmd += ["--tfs", ",".join(selected)]
            self.clear_trades_table()
        else:
            tick_mode = bool(self.tick_exec_var.get())
            fd, tjson = tempfile.mkstemp(prefix="dk_trades_", suffix=".json")
            os.close(fd)
            cmd += [
                "--trades-json", tjson,
                "--trade-mode", self.trade_mode_var.get(),
                "--lot-mode", self.lot_mode_var.get(),
                "--fixed-lot", self.fixed_lot_var.get().strip(),
                "--risk-percent", self.risk_pct_var.get().strip(),
                "--tp-percent", self.tp_pct_var.get().strip(),
                "--max-spread-points", self.max_spread_var.get().strip(),
                "--sl-reversal", "1" if self.sl_rev_var.get() else "0",
                "--sl-rev-threshold", self.sl_rev_thr_var.get().strip(),
                "--sl-rev-mult", self.sl_rev_mult_var.get().strip(),
                "--step-5pct", "1" if self.step5_var.get() else "0",
                "--step-5pct-val", self.step5_pct_var.get().strip(),
                "--next-candle-profit", "1" if self.ncp_var.get() else "0",
                "--ncp-wait-bars", self.ncp_wait_var.get().strip(),
                "--single-report", "1" if self.single_report_var.get() else "0",
                "--execution", "TICK" if tick_mode else "BAR",
                "--slippage-points", self.slippage_var.get().strip().replace(",", "."),
                "--commission-per-lot-side", self.comm_var.get().strip().replace(",", "."),
                "--swap-long", self.swap_long_var.get().strip().replace(",", "."),
                "--swap-short", self.swap_short_var.get().strip().replace(",", "."),
            ] + self._strategy_param_args()
        if self.rebuild_var.get():
            cmd.append("--rebuild-cache")

        self._stop_event.clear()
        self.log_box.delete("1.0", "end")
        self._set_section_open("output", True)
        self._update_single_info()
        if cp:
            if cp["enabled"]:
                lim = ", ".join(f"{l}={cp[k]:g}%" for k, l in (("daily_dd", "DDday"), ("max_dd", "DDmax"),
                                ("consistency", "Cons"), ("target", "Target"), ("max_floating", "Float"))
                                if cp.get(k) is not None) or "nessun limite"
                self.log(f"[PROP] Deposito {cp['balance']:.2f} | Leva 1:{cp['leverage']} | "
                         f"{'Trailing' if cp['trailing'] else 'Statico'} | {lim}")
            else:
                self.log(f"[CAP] Deposito {cp['balance']:.2f} | Leva 1:{cp['leverage']} | Prop OFF")
        if not massive and not cache_only:
            meta = self.strategy_meta.get(strategy)
            if meta:
                self.log(f"[STRATEGY] {strategy} v{meta.get('version', 1)} | {meta.get('description', '')}")
            self.log(f"[EXEC] {'TICK-by-TICK su RAW' if tick_mode else 'BARRE'} | "
                     f"slippage {self.slippage_var.get()} punti (solo entry) | "
                     f"comm {self.comm_var.get()}/lotto/lato | swap L {self.swap_long_var.get()} / S {self.swap_short_var.get()}")
            self.log(f"[REPORT] CSV operazioni: {'ON' if self.single_report_var.get() else 'OFF'}")
        self.log(f"[RAW] {self.dir_var.get().strip()} | rebuild={'ON' if self.rebuild_var.get() else 'OFF'}")
        self.log("Eseguo: " + " ".join(cmd) + "\n")
        threading.Thread(target=self._backtest_worker, args=(cmd, tjson), daemon=True).start()

    def _backtest_worker(self, cmd, tjson):
        try:
            rc = self._run_process_stream(cmd, use_shell=False)
            if rc == 0:
                self.after(0, self.log, "\n[COMPLETATO] Processo terminato regolarmente.")
                self.after(0, self._set_progress, "DONE", 100.0, "Completato", "00:00")
                if tjson and os.path.isfile(tjson):
                    if os.path.getsize(tjson) == 0:
                        self.after(0, self.log, "[WARN] Nessun risultato prodotto (JSON vuoto). Verifica i dati RAW.")
                    else:
                        try:
                            with open(tjson, "r", encoding="utf-8") as f:
                                payload = json.load(f)
                        except json.JSONDecodeError as e:
                            self.after(0, self.log, f"[WARN] JSON non leggibile: {e}")
                        else:
                            self._last_report_path = payload.get("report_csv")
                            self.after(0, self._set_section_open, "ops", True)
                            self.after(0, self.populate_trades_table, payload.get("trades", []),
                                       payload.get("balance"), payload.get("prop"), payload.get("dd_summary"))
                            if self._last_report_path:
                                self.after(0, self.status_var.set, f"Report CSV: {self._last_report_path}")
            else:
                hint = "  → CSV tick mancante o nessun tick/barra nell'intervallo." if rc == 2 else ""
                self.after(0, self.log, f"\n[ERRORE] Codice di uscita: {rc}{hint}")
                self.after(0, self._set_progress, "ERROR", 0.0, f"rc={rc}", "--:--")
        except Exception as e:
            self.after(0, self.log, f"\n[ECCEZIONE] {type(e).__name__}: {e}")
        finally:
            if tjson and os.path.isfile(tjson):
                try:
                    os.remove(tjson)
                except OSError:
                    pass


if __name__ == "__main__":
    app = DukascopyGUI()
    app.mainloop()