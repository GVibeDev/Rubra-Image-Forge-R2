from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk, UnidentifiedImageError

from .converter import (
    ConversionConfigurationError,
    convert_images,
    find_cwebp,
    validate_conversion,
)
from .filters import FilterConfigurationError
from .gegl_backend import GeglBackendError, find_gegl, probe_gegl
from .models import ConversionConfig, ConversionReport, FileRecord, ScanConfig, ScanReport, TokenConfig
from .reports import (
    export_conversion_csv,
    export_conversion_json,
    export_scan_csv,
    export_scan_json,
)
from .scanner import ScanConfigurationError, scan_images
from .token_pipeline import TokenPipelineError, checkerboard_preview, process_token_image
from .utils import human_bytes


class RubraImageForgeApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Rubra Image Forge — R3a Portable GEGL & Lanczos Fallback")
        self.geometry("1540x900")
        self.minsize(1180, 740)

        self.report: ScanReport | None = None
        self.conversion_report: ConversionReport | None = None
        self._messages: queue.Queue[tuple[str, object]] = queue.Queue()
        self._scan_thread: threading.Thread | None = None
        self._conversion_thread: threading.Thread | None = None
        self._cancel_event = threading.Event()

        # Preflight settings.
        self.output_var = tk.StringVar()
        self.extensions_var = tk.StringVar(value="png;jpg;jpeg;webp;bmp;tif;tiff")
        self.include_substrings_var = tk.StringVar()
        self.exclude_substrings_var = tk.StringVar()
        self.include_globs_var = tk.StringVar()
        self.exclude_globs_var = tk.StringVar()
        self.regex_var = tk.StringVar()
        self.recursive_var = tk.BooleanVar(value=True)
        self.preserve_var = tk.BooleanVar(value=True)
        self.include_root_var = tk.BooleanVar(value=True)
        self.collision_var = tk.StringVar(value="version")

        # Conversion settings.
        self.backend_var = tk.StringVar(value="pillow")
        self.cwebp_path_var = tk.StringVar()
        self.cwebp_status_var = tk.StringVar(value="cwebp non verificato")
        self.quality_var = tk.IntVar(value=82)
        self.lossless_var = tk.BooleanVar(value=False)
        self.alpha_quality_var = tk.IntVar(value=100)
        self.method_var = tk.IntVar(value=4)
        self.metadata_var = tk.StringVar(value="strip")
        self.keep_larger_var = tk.BooleanVar(value=True)
        self.duplicate_policy_var = tk.StringVar(value="all")
        self.preserve_timestamps_var = tk.BooleanVar(value=True)
        self.verify_source_var = tk.BooleanVar(value=True)
        self.verify_output_var = tk.BooleanVar(value=True)
        self.workers_var = tk.IntVar(value=4)

        # R3 Token pipeline settings.
        self.pipeline_var = tk.StringVar(value="standard")
        self.token_preset_var = tk.StringVar(value="BassAura / Lanczos")
        self.token_resize_backend_var = tk.StringVar(value="auto")
        self.token_size_var = tk.IntVar(value=256)
        self.token_background_mode_var = tk.StringVar(value="auto_border")
        self.token_white_threshold_var = tk.IntVar(value=240)
        self.token_neutral_tolerance_var = tk.IntVar(value=14)
        self.token_background_distance_var = tk.IntVar(value=28)
        self.token_feather_var = tk.DoubleVar(value=0.65)
        self.token_defringe_var = tk.IntVar(value=80)
        self.token_gegl_path_var = tk.StringVar()
        self.token_gegl_status_var = tk.StringVar(
            value="Auto: cerca GEGL compilato; se manca usa Pillow Lanczos."
        )
        self.token_gegl_timeout_var = tk.IntVar(value=120)
        self.token_preserve_alpha_var = tk.BooleanVar(value=True)
        self.token_require_alpha_var = tk.BooleanVar(value=True)
        self._record_by_item: dict[str, FileRecord] = {}
        self._preview_source_photo: ImageTk.PhotoImage | None = None
        self._preview_token_photo: ImageTk.PhotoImage | None = None

        self.status_var = tk.StringVar(value="Seleziona uno o più file o cartelle sorgente e avvia il preflight.")
        self._build_ui()
        self.after(100, self._poll_messages)

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header = ttk.Frame(self, padding=(12, 10))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(header, text="Rubra Image Forge", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            header,
            text="R3a · Token 256×256: GEGL LoHalo opzionale, runtime portatile e fallback Lanczos",
        ).grid(row=0, column=1, sticky="w", padx=(14, 0))

        main = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        main.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 8))
        left = ttk.Frame(main, padding=8)
        right = ttk.Frame(main, padding=4)
        main.add(left, weight=0)
        main.add(right, weight=1)
        left.configure(width=440)

        self._build_controls(left)
        self._build_results(right)

        footer = ttk.Frame(self, padding=(12, 4, 12, 10))
        footer.grid(row=2, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status_var).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(footer, mode="determinate", length=380)
        self.progress.grid(row=0, column=1, sticky="e")

    def _build_controls(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        mode_box = ttk.LabelFrame(parent, text="Modalità pipeline", padding=8)
        mode_box.grid(row=0, column=0, sticky="ew")
        mode_box.columnconfigure((0, 1), weight=1)
        ttk.Radiobutton(
            mode_box, text="Conversione standard", variable=self.pipeline_var,
            value="standard", command=self._on_pipeline_change,
        ).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(
            mode_box, text="Token 256×256", variable=self.pipeline_var,
            value="token", command=self._on_pipeline_change,
        ).grid(row=0, column=1, sticky="w")

        notebook = ttk.Notebook(parent)
        notebook.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        source_tab = ttk.Frame(notebook, padding=8)
        filter_tab = ttk.Frame(notebook, padding=8)
        webp_tab = ttk.Frame(notebook, padding=8)
        token_tab = ttk.Frame(notebook, padding=8)
        notebook.add(source_tab, text="Sorgenti")
        notebook.add(filter_tab, text="Filtri")
        notebook.add(webp_tab, text="WebP")
        notebook.add(token_tab, text="Token R3a")
        self.controls_notebook = notebook
        self.token_tab = token_tab

        self._build_source_tab(source_tab)
        self._build_filter_tab(filter_tab)
        self._build_webp_tab(webp_tab)
        self._build_token_tab(token_tab)

        action_box = ttk.LabelFrame(parent, text="Azioni", padding=8)
        action_box.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        action_box.columnconfigure(0, weight=1)
        action_box.columnconfigure(1, weight=1)

        self.scan_button = ttk.Button(action_box, text="1. Analizza", command=self._start_scan)
        self.scan_button.grid(row=0, column=0, sticky="ew")
        self.convert_button = ttk.Button(
            action_box, text="2. Conferma e converti", command=self._start_conversion, state=tk.DISABLED
        )
        self.convert_button.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.cancel_button = ttk.Button(
            action_box, text="Annulla conversione", command=self._cancel_conversion, state=tk.DISABLED
        )
        self.cancel_button.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        self.export_scan_json_button = ttk.Button(
            action_box, text="Preflight JSON", command=self._export_scan_json, state=tk.DISABLED
        )
        self.export_scan_json_button.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.export_scan_csv_button = ttk.Button(
            action_box, text="Preflight CSV", command=self._export_scan_csv, state=tk.DISABLED
        )
        self.export_scan_csv_button.grid(row=2, column=1, sticky="ew", padx=(6, 0), pady=(8, 0))
        self.export_conversion_json_button = ttk.Button(
            action_box, text="Conversione JSON", command=self._export_conversion_json, state=tk.DISABLED
        )
        self.export_conversion_json_button.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        self.export_conversion_csv_button = ttk.Button(
            action_box, text="Conversione CSV", command=self._export_conversion_csv, state=tk.DISABLED
        )
        self.export_conversion_csv_button.grid(row=3, column=1, sticky="ew", padx=(6, 0), pady=(6, 0))

        ttk.Label(
            parent,
            text=(
                "Gli output vengono prodotti in file temporanei univoci e pubblicati atomicamente. "
                "La modalità Token ridimensiona, rimuove lo sfondo collegato al bordo e scrive WebP con alpha reale."
            ),
            wraplength=420,
            foreground="#2F5D50",
        ).grid(row=3, column=0, sticky="ew", pady=(9, 0))

    def _build_source_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        source_box = ttk.LabelFrame(parent, text="File e cartelle sorgente", padding=8)
        source_box.grid(row=0, column=0, sticky="ew")
        source_box.columnconfigure((0, 1, 2, 3), weight=1)
        self.source_list = tk.Listbox(source_box, height=8, selectmode=tk.EXTENDED)
        self.source_list.grid(row=0, column=0, columnspan=4, sticky="ew")
        ttk.Button(source_box, text="Aggiungi file", command=self._add_files).grid(
            row=1, column=0, sticky="ew", pady=(6, 0)
        )
        ttk.Button(source_box, text="Aggiungi cartella", command=self._add_folder).grid(
            row=1, column=1, sticky="ew", padx=(6, 0), pady=(6, 0)
        )
        ttk.Button(source_box, text="Rimuovi", command=self._remove_source).grid(
            row=1, column=2, sticky="ew", padx=(6, 0), pady=(6, 0)
        )
        ttk.Button(source_box, text="Svuota", command=self._clear_sources).grid(
            row=1, column=3, sticky="ew", padx=(6, 0), pady=(6, 0)
        )

        output_box = ttk.LabelFrame(parent, text="Destinazione e collisioni", padding=8)
        output_box.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        output_box.columnconfigure(0, weight=1)
        ttk.Entry(output_box, textvariable=self.output_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(output_box, text="Sfoglia", command=self._choose_output).grid(row=0, column=1, padx=(6, 0))
        ttk.Checkbutton(output_box, text="Mantieni sottocartelle", variable=self.preserve_var).grid(
            row=1, column=0, sticky="w", pady=(6, 0)
        )
        ttk.Checkbutton(
            output_box, text="Includi nome cartella sorgente", variable=self.include_root_var
        ).grid(row=2, column=0, sticky="w")
        ttk.Label(output_box, text="Collisioni:").grid(row=3, column=0, sticky="w", pady=(5, 0))
        ttk.Combobox(
            output_box,
            textvariable=self.collision_var,
            state="readonly",
            values=("version", "skip", "overwrite"),
            width=14,
        ).grid(row=3, column=1, sticky="ew", pady=(5, 0))
        ttk.Label(
            output_box,
            text="version = crea __v2; skip = salta; overwrite = sovrascrive solo file preesistenti.",
            wraplength=370,
            foreground="#666666",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(5, 0))

    def _build_filter_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(1, weight=1)
        self._labeled_entry(parent, 0, "Estensioni", self.extensions_var)
        self._labeled_entry(parent, 1, "Nome contiene", self.include_substrings_var)
        self._labeled_entry(parent, 2, "Escludi testo", self.exclude_substrings_var)
        self._labeled_entry(parent, 3, "Glob inclusivi", self.include_globs_var)
        self._labeled_entry(parent, 4, "Glob esclusivi", self.exclude_globs_var)
        self._labeled_entry(parent, 5, "Regex sul percorso", self.regex_var)
        ttk.Checkbutton(parent, text="Scansiona sottocartelle", variable=self.recursive_var).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
        ttk.Label(
            parent,
            text=(
                "Separare più valori con punto e virgola. I filtri lavorano sia sul nome sia sul percorso relativo. "
                "La cartella output viene esclusa automaticamente quando si trova dentro una sorgente."
            ),
            wraplength=380,
            foreground="#666666",
        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=(10, 0))

    def _build_webp_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(1, weight=1)
        self._labeled_combo(parent, 0, "Backend", self.backend_var, ("pillow", "auto", "cwebp"))

        ttk.Label(parent, text="Percorso cwebp:").grid(row=1, column=0, sticky="w", pady=2)
        path_frame = ttk.Frame(parent)
        path_frame.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=2)
        path_frame.columnconfigure(0, weight=1)
        ttk.Entry(path_frame, textvariable=self.cwebp_path_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(path_frame, text="…", width=3, command=self._choose_cwebp).grid(row=0, column=1, padx=(4, 0))
        ttk.Button(path_frame, text="Rileva", command=self._detect_cwebp).grid(row=0, column=2, padx=(4, 0))
        ttk.Label(parent, textvariable=self.cwebp_status_var, foreground="#666666").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(0, 5)
        )

        self._labeled_spin(parent, 3, "Qualità", self.quality_var, 1, 100)
        ttk.Checkbutton(parent, text="Lossless", variable=self.lossless_var).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=3
        )
        self._labeled_spin(parent, 5, "Qualità alpha", self.alpha_quality_var, 0, 100)
        self._labeled_spin(parent, 6, "Metodo 0–6", self.method_var, 0, 6)
        self._labeled_combo(parent, 7, "Metadati", self.metadata_var, ("strip", "preserve"))
        self._labeled_combo(parent, 8, "Duplicati", self.duplicate_policy_var, ("all", "first"))
        self._labeled_spin(parent, 9, "Worker", self.workers_var, 1, 16)

        ttk.Checkbutton(
            parent, text="Mantieni WebP anche se più grande", variable=self.keep_larger_var
        ).grid(row=10, column=0, columnspan=2, sticky="w", pady=(7, 0))
        ttk.Checkbutton(
            parent, text="Conserva data/ora del sorgente", variable=self.preserve_timestamps_var
        ).grid(row=11, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(
            parent, text="Verifica SHA-256 prima di convertire", variable=self.verify_source_var
        ).grid(row=12, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(
            parent, text="Verifica integrità, dimensioni e alpha output", variable=self.verify_output_var
        ).grid(row=13, column=0, columnspan=2, sticky="w")
        ttk.Label(
            parent,
            text=(
                "Pillow è integrato. cwebp è opzionale e non viene distribuito nel pacchetto. "
                "Auto preferisce cwebp quando disponibile e usa Pillow come fallback per il singolo file."
            ),
            wraplength=380,
            foreground="#666666",
        ).grid(row=14, column=0, columnspan=2, sticky="w", pady=(10, 0))

    def _build_token_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(1, weight=1)
        self._labeled_combo(
            parent,
            0,
            "Motore resize",
            self.token_resize_backend_var,
            ("auto", "gegl", "lanczos"),
        )
        ttk.Label(
            parent,
            text=(
                "auto = GEGL LoHalo quando disponibile, altrimenti Pillow Lanczos; "
                "gegl = modalità rigorosa; lanczos = nessun tentativo GEGL."
            ),
            wraplength=390,
            foreground="#2F5D50",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 7))

        ttk.Label(parent, text="Runtime GEGL opzionale:").grid(row=2, column=0, sticky="w", pady=3)
        path_frame = ttk.Frame(parent)
        path_frame.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=3)
        path_frame.columnconfigure(0, weight=1)
        ttk.Entry(path_frame, textvariable=self.token_gegl_path_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(path_frame, text="…", width=3, command=self._choose_gegl).grid(
            row=0, column=1, padx=(4, 0)
        )
        ttk.Button(path_frame, text="Rileva e testa", command=self._detect_gegl).grid(
            row=0, column=2, padx=(4, 0)
        )
        ttk.Label(
            parent,
            textvariable=self.token_gegl_status_var,
            wraplength=390,
            foreground="#666666",
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(0, 5))

        ttk.Label(parent, text="Output:").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Label(parent, text="256×256 WebP", font=("Segoe UI", 10, "bold")).grid(
            row=4, column=1, sticky="w", padx=(8, 0), pady=3
        )
        self._labeled_combo(
            parent, 5, "Rimozione sfondo", self.token_background_mode_var,
            ("auto_border", "auto_white", "preserve_alpha"),
        )
        self._labeled_spin(parent, 6, "Soglia bianco", self.token_white_threshold_var, 180, 255)
        self._labeled_spin(parent, 7, "Tolleranza neutra", self.token_neutral_tolerance_var, 0, 80)
        self._labeled_spin(parent, 8, "Distanza colore bordo", self.token_background_distance_var, 1, 100)
        ttk.Label(parent, text="Feather bordo:").grid(row=9, column=0, sticky="w", pady=3)
        ttk.Spinbox(
            parent, textvariable=self.token_feather_var, from_=0.0, to=4.0, increment=0.05
        ).grid(row=9, column=1, sticky="ew", padx=(8, 0), pady=3)
        self._labeled_spin(parent, 10, "Decontaminazione %", self.token_defringe_var, 0, 100)
        self._labeled_spin(parent, 11, "Timeout GEGL (s)", self.token_gegl_timeout_var, 5, 600)
        ttk.Checkbutton(
            parent, text="Preserva alpha già presente", variable=self.token_preserve_alpha_var
        ).grid(row=12, column=0, columnspan=2, sticky="w", pady=(7, 0))
        ttk.Checkbutton(
            parent, text="Richiedi almeno un pixel alpha 0", variable=self.token_require_alpha_var
        ).grid(row=13, column=0, columnspan=2, sticky="w")
        ttk.Label(
            parent,
            text=(
                "Il file GEGL .tar.xz è codice sorgente e non può essere eseguito direttamente su Windows. "
                "Per un runtime portatile va copiata l'intera build compilata dentro runtime/gegl, "
                "incluse DLL, babl e operations. Il fallback Lanczos permette di testare subito la pipeline."
            ),
            wraplength=390,
            foreground="#7A4E00",
        ).grid(row=14, column=0, columnspan=2, sticky="w", pady=(10, 0))

    def _build_results(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        summary = ttk.Frame(parent)
        summary.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        for index in range(5):
            summary.columnconfigure(index, weight=1)
        self.summary_vars = {
            "files": tk.StringVar(value="File: 0"),
            "size": tk.StringVar(value="Sorgenti: 0 B"),
            "errors": tk.StringVar(value="Errori preflight: 0"),
            "alpha": tk.StringVar(value="Trasparenti: 0"),
            "planned": tk.StringVar(value="Pianificati: 0"),
            "duplicates": tk.StringVar(value="Duplicati: 0"),
            "collisions": tk.StringVar(value="Collisioni: 0"),
            "converted": tk.StringVar(value="Convertiti: 0"),
            "saved": tk.StringVar(value="Risparmio: —"),
            "failed": tk.StringVar(value="Falliti: 0"),
        }
        for index, variable in enumerate(self.summary_vars.values()):
            row, column = divmod(index, 5)
            ttk.Label(summary, textvariable=variable, anchor="center", relief="groove", padding=5).grid(
                row=row, column=column, sticky="ew",
                padx=(0 if column == 0 else 4, 0), pady=(0 if row == 0 else 4, 0),
            )

        notebook = ttk.Notebook(parent)
        notebook.grid(row=1, column=0, sticky="nsew")
        self.results_notebook = notebook
        files_tab = ttk.Frame(notebook)
        preview_tab = ttk.Frame(notebook, padding=8)
        dup_tab = ttk.Frame(notebook)
        issues_tab = ttk.Frame(notebook)
        conversion_tab = ttk.Frame(notebook)
        notebook.add(files_tab, text="Preflight")
        notebook.add(preview_tab, text="Anteprima Token")
        notebook.add(dup_tab, text="Duplicati")
        notebook.add(issues_tab, text="Problemi e avvisi")
        notebook.add(conversion_tab, text="Conversione")

        self.file_tree = self._make_tree(
            files_tab,
            columns=("state", "source", "type", "size", "dimensions", "alpha", "token", "confidence", "hash", "duplicate", "collision", "output"),
            headings={
                "state": "Stato", "source": "Sorgente", "type": "Tipo", "size": "Peso",
                "dimensions": "Dimensioni", "alpha": "Alpha", "token": "Sfondo token",
                "confidence": "Conf.", "hash": "SHA-256", "duplicate": "Duplicato",
                "collision": "Collisione", "output": "Destinazione",
            },
            widths={
                "state": 90, "source": 310, "type": 65, "size": 85, "dimensions": 95,
                "alpha": 60, "token": 135, "confidence": 65, "hash": 110, "duplicate": 80,
                "collision": 80, "output": 330,
            },
        )
        self.file_tree.bind("<<TreeviewSelect>>", self._on_file_selected)

        preview_tab.columnconfigure((0, 1), weight=1)
        preview_tab.rowconfigure(1, weight=1)
        ttk.Label(preview_tab, text="Sorgente", font=("Segoe UI", 11, "bold")).grid(row=0, column=0)
        ttk.Label(preview_tab, text="Token risultante", font=("Segoe UI", 11, "bold")).grid(row=0, column=1)
        self.preview_source_label = ttk.Label(preview_tab, anchor="center", relief="groove")
        self.preview_source_label.grid(row=1, column=0, sticky="nsew", padx=(0, 4), pady=(6, 0))
        self.preview_token_label = ttk.Label(preview_tab, anchor="center", relief="groove")
        self.preview_token_label.grid(row=1, column=1, sticky="nsew", padx=(4, 0), pady=(6, 0))
        self.preview_info_var = tk.StringVar(value="Seleziona un file dal preflight.")
        ttk.Label(preview_tab, textvariable=self.preview_info_var, wraplength=850).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
        ttk.Button(preview_tab, text="Aggiorna anteprima", command=self._refresh_selected_preview).grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )

        dup_tab.columnconfigure(0, weight=1)
        dup_tab.rowconfigure(0, weight=1)
        self.duplicate_text = tk.Text(dup_tab, wrap="word", state=tk.DISABLED)
        self.duplicate_text.grid(row=0, column=0, sticky="nsew")

        issues_tab.columnconfigure(0, weight=1)
        issues_tab.rowconfigure(0, weight=1)
        self.issues_text = tk.Text(issues_tab, wrap="word", state=tk.DISABLED)
        self.issues_text.grid(row=0, column=0, sticky="nsew")

        self.conversion_tree = self._make_tree(
            conversion_tab,
            columns=("status", "source", "output", "dimensions", "transparent", "source_size", "output_size", "saved", "ratio", "backend", "duration", "warning", "error"),
            headings={
                "status": "Stato", "source": "Sorgente", "output": "Output",
                "dimensions": "Dimensioni", "transparent": "Alpha 0 %",
                "source_size": "Prima", "output_size": "Dopo", "saved": "Risparmio",
                "ratio": "%", "backend": "Backend", "duration": "Tempo",
                "warning": "Avviso token", "error": "Errore",
            },
            widths={
                "status": 110, "source": 260, "output": 280, "dimensions": 100,
                "transparent": 80, "source_size": 80, "output_size": 80, "saved": 85,
                "ratio": 65, "backend": 130, "duration": 75, "warning": 260, "error": 320,
            },
        )

    @staticmethod
    def _make_tree(
        parent: ttk.Frame,
        columns: tuple[str, ...],
        headings: dict[str, str],
        widths: dict[str, int],
    ) -> ttk.Treeview:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        tree = ttk.Treeview(parent, columns=columns, show="headings")
        y_scroll = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=tree.yview)
        x_scroll = ttk.Scrollbar(parent, orient=tk.HORIZONTAL, command=tree.xview)
        tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        for column in columns:
            tree.heading(column, text=headings[column])
            tree.column(column, width=widths.get(column, 100), minwidth=50, stretch=column in {"source", "output", "error"})
        return tree

    @staticmethod
    def _labeled_entry(parent: ttk.Frame, row: int, label: str, variable: tk.Variable) -> None:
        ttk.Label(parent, text=f"{label}:").grid(row=row, column=0, sticky="w", pady=3)
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=(8, 0), pady=3)

    @staticmethod
    def _labeled_combo(
        parent: ttk.Frame,
        row: int,
        label: str,
        variable: tk.Variable,
        values: tuple[str, ...],
    ) -> None:
        ttk.Label(parent, text=f"{label}:").grid(row=row, column=0, sticky="w", pady=3)
        ttk.Combobox(parent, textvariable=variable, values=values, state="readonly").grid(
            row=row, column=1, sticky="ew", padx=(8, 0), pady=3
        )

    @staticmethod
    def _labeled_spin(
        parent: ttk.Frame,
        row: int,
        label: str,
        variable: tk.Variable,
        minimum: int,
        maximum: int,
    ) -> None:
        ttk.Label(parent, text=f"{label}:").grid(row=row, column=0, sticky="w", pady=3)
        ttk.Spinbox(parent, textvariable=variable, from_=minimum, to=maximum, increment=1).grid(
            row=row, column=1, sticky="ew", padx=(8, 0), pady=3
        )

    def _add_files(self) -> None:
        files = filedialog.askopenfilenames(
            title="Seleziona immagini sorgente",
            filetypes=(
                ("Immagini", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"),
                ("Tutti i file", "*.*"),
            ),
        )
        self._append_sources(files)

    def _add_folder(self) -> None:
        directory = filedialog.askdirectory(title="Seleziona cartella sorgente")
        if directory:
            self._append_sources((directory,))

    def _add_source(self) -> None:
        self._add_folder()

    def _append_sources(self, values: tuple[str, ...] | list[str]) -> None:
        current = {self.source_list.get(index).casefold() for index in range(self.source_list.size())}
        first_path: Path | None = None
        for raw in values:
            resolved = str(Path(raw).resolve())
            if resolved.casefold() not in current:
                self.source_list.insert(tk.END, resolved)
                current.add(resolved.casefold())
                first_path = first_path or Path(resolved)
        if first_path and not self.output_var.get():
            base = first_path.parent if first_path.is_file() else first_path.parent
            self.output_var.set(str(base / "webp-output"))
        self._invalidate_preflight("Le sorgenti sono cambiate.")

    def _remove_source(self) -> None:
        changed = bool(self.source_list.curselection())
        for index in reversed(self.source_list.curselection()):
            self.source_list.delete(index)
        if changed:
            self._invalidate_preflight("Le sorgenti sono cambiate.")

    def _clear_sources(self) -> None:
        if self.source_list.size():
            self.source_list.delete(0, tk.END)
            self._invalidate_preflight("Le sorgenti sono state svuotate.")

    def _on_pipeline_change(self) -> None:
        if self.pipeline_var.get() == "token":
            self.backend_var.set("pillow")
            self.quality_var.set(88)
            self.alpha_quality_var.set(100)
            self.method_var.set(6)
            self.keep_larger_var.set(True)
            self.controls_notebook.select(self.token_tab)
            configured = Path(self.token_gegl_path_var.get()) if self.token_gegl_path_var.get().strip() else None
            found = find_gegl(configured)
            if found:
                self.token_gegl_path_var.set(str(found))
                self.token_gegl_status_var.set(
                    f"GEGL rilevato: {found}. Usa ‘Rileva e testa’ per verificare LoHalo."
                )
            else:
                self.token_gegl_status_var.set(
                    "GEGL non trovato: in modalità auto verrà usato Pillow Lanczos. "
                    "Puoi già eseguire preflight, preview e conversione."
                )
            self.status_var.set("Modalità Token R3a: esegui un nuovo preflight.")
        else:
            self.status_var.set("Conversione standard: esegui un nuovo preflight.")
        self._invalidate_preflight("La modalità pipeline è cambiata.")

    def _invalidate_preflight(self, reason: str) -> None:
        if not hasattr(self, "scan_button"):
            return
        self.report = None
        self.conversion_report = None
        self.convert_button.configure(state=tk.DISABLED)
        self.export_scan_json_button.configure(state=tk.DISABLED)
        self.export_scan_csv_button.configure(state=tk.DISABLED)
        self.export_conversion_json_button.configure(state=tk.DISABLED)
        self.export_conversion_csv_button.configure(state=tk.DISABLED)
        if hasattr(self, "file_tree"):
            self.file_tree.delete(*self.file_tree.get_children())
            self.conversion_tree.delete(*self.conversion_tree.get_children())
            self._record_by_item.clear()
        self.status_var.set(reason + " Esegui Analizza.")

    def _choose_output(self) -> None:
        directory = filedialog.askdirectory(title="Seleziona cartella di destinazione")
        if directory:
            self.output_var.set(directory)

    def _choose_cwebp(self) -> None:
        path = filedialog.askopenfilename(
            title="Seleziona eseguibile cwebp",
            filetypes=(("Eseguibile", "*.exe"), ("Tutti i file", "*.*")),
        )
        if path:
            self.cwebp_path_var.set(path)
            self._detect_cwebp()

    def _detect_cwebp(self) -> None:
        configured = Path(self.cwebp_path_var.get()) if self.cwebp_path_var.get().strip() else None
        found = find_cwebp(configured)
        if found:
            self.cwebp_path_var.set(str(found))
            self.cwebp_status_var.set(f"cwebp rilevato: {found}")
        else:
            self.cwebp_status_var.set("cwebp non trovato; Pillow resta disponibile")

    def _choose_gegl(self) -> None:
        path = filedialog.askopenfilename(
            title="Seleziona GEGL incluso in GIMP",
            filetypes=(
                ("GEGL", "gegl.exe gegl-0.4.exe gegl gegl-0.4"),
                ("Eseguibili", "*.exe"),
                ("Tutti i file", "*.*"),
            ),
        )
        if path:
            self.token_gegl_path_var.set(path)
            self._detect_gegl()

    def _detect_gegl(self) -> None:
        configured = Path(self.token_gegl_path_var.get()) if self.token_gegl_path_var.get().strip() else None
        try:
            probe = probe_gegl(configured, timeout_seconds=30, use_cache=False)
        except GeglBackendError as exc:
            self.token_gegl_status_var.set(
                f"GEGL non disponibile: {exc} · fallback Lanczos disponibile."
            )
            messagebox.showwarning(
                "GEGL non disponibile",
                f"{exc}\n\nLa modalità auto continuerà con Pillow Lanczos.",
            )
            return
        self.token_gegl_path_var.set(str(probe.executable))
        self.token_gegl_status_var.set(
            f"GEGL verificato: {probe.label} · {probe.executable}"
        )
        self._invalidate_preflight("Il runtime GEGL è stato configurato.")

    def _start_scan(self) -> None:
        if self._scan_thread and self._scan_thread.is_alive():
            return
        if self._conversion_thread and self._conversion_thread.is_alive():
            return
        try:
            config = self._build_scan_config()
        except ValueError as exc:
            messagebox.showerror("Configurazione incompleta", str(exc))
            return

        self.report = None
        self.conversion_report = None
        self._clear_conversion_results()
        self._set_busy("scan")
        self.progress.configure(value=0, maximum=1)
        self.status_var.set("Preparazione preflight…")
        self._scan_thread = threading.Thread(target=self._scan_worker, args=(config,), daemon=True)
        self._scan_thread.start()

    def _scan_worker(self, config: ScanConfig) -> None:
        try:
            report = scan_images(config, progress=lambda c, t, m: self._messages.put(("scan_progress", (c, t, m))))
            self._messages.put(("scan_complete", report))
        except (ScanConfigurationError, FilterConfigurationError, ValueError) as exc:
            self._messages.put(("scan_error", str(exc)))
        except Exception as exc:
            self._messages.put(("scan_error", f"Errore inatteso durante il preflight: {exc}"))

    def _start_conversion(self) -> None:
        if self.report is None:
            return
        if self._conversion_thread and self._conversion_thread.is_alive():
            return
        try:
            current_scan = self._build_scan_config().normalized()
            if current_scan != self.report.config.normalized():
                raise ValueError("Le impostazioni di scansione sono cambiate. Esegui nuovamente Analizza.")
            config = self._build_conversion_config()
            validate_conversion(self.report, config)
        except (ValueError, ConversionConfigurationError) as exc:
            messagebox.showerror("Conversione non avviata", str(exc))
            return

        duplicate_skips = 0
        if config.duplicate_policy == "first":
            duplicate_skips = sum(max(0, len(group.files) - 1) for group in self.report.duplicate_groups)
        overwrite_count = sum(1 for record in self.report.records if record.destination_status == "overwrite")
        pipeline_text = (
            f"Token {config.token_config.output_size}×{config.token_config.output_size} · "
            f"sfondo {config.token_config.background_mode}"
            if config.pipeline_mode == "token"
            else "Conversione standard"
        )
        if config.pipeline_mode == "token":
            backend_text = {
                "auto": "Auto: GEGL LoHalo → Pillow Lanczos fallback",
                "gegl": "Solo GEGL LoHalo",
                "lanczos": "Solo Pillow Lanczos",
            }.get(config.token_config.resize_backend, config.token_config.resize_backend)
            backend_text += " + Pillow alpha/WebP"
        else:
            backend_text = config.backend
        text = (
            f"File pianificati: {self.report.planned_count}\n"
            f"Peso sorgenti pianificate: {human_bytes(self.report.planned_bytes)}\n"
            f"Pipeline: {pipeline_text}\n"
            f"Backend: {backend_text}\n"
            f"Modalità WebP: {'lossless' if config.lossless else f'lossy qualità {config.quality}'}\n"
            f"Alpha: {config.alpha_quality} · Metodo: {config.method}\n"
            f"Sovrascritture previste: {overwrite_count}\n"
            f"Duplicati da saltare: {duplicate_skips}\n\n"
            "Gli originali non verranno modificati. Confermi la conversione?"
        )
        if not messagebox.askyesno("Conferma conversione", text, icon="warning"):
            return

        self.conversion_report = None
        self._clear_conversion_results()
        self._cancel_event.clear()
        self._set_busy("conversion")
        self.progress.configure(value=0, maximum=max(1, len(self.report.records)))
        self.status_var.set("Conversione avviata…")
        self._conversion_thread = threading.Thread(
            target=self._conversion_worker,
            args=(self.report, config),
            daemon=True,
        )
        self._conversion_thread.start()

    def _conversion_worker(self, report: ScanReport, config: ConversionConfig) -> None:
        try:
            result = convert_images(
                report,
                config,
                progress=lambda c, t, m: self._messages.put(("conversion_progress", (c, t, m))),
                cancel_event=self._cancel_event,
            )
            self._messages.put(("conversion_complete", result))
        except (ConversionConfigurationError, ValueError) as exc:
            self._messages.put(("conversion_error", str(exc)))
        except Exception as exc:
            self._messages.put(("conversion_error", f"Errore inatteso durante la conversione: {exc}"))

    def _cancel_conversion(self) -> None:
        self._cancel_event.set()
        self.cancel_button.configure(state=tk.DISABLED)
        self.status_var.set("Annullamento richiesto: attendo la chiusura sicura dei file in corso…")

    def _poll_messages(self) -> None:
        try:
            while True:
                kind, payload = self._messages.get_nowait()
                if kind == "scan_progress":
                    current, total, message = payload  # type: ignore[misc]
                    self.progress.configure(maximum=max(total, 1), value=current)
                    self.status_var.set(f"Preflight {current}/{total}: {message}")
                elif kind == "scan_complete":
                    self.report = payload  # type: ignore[assignment]
                    self._render_scan_report(self.report)
                    self._set_idle_after_scan()
                elif kind == "scan_error":
                    self._set_idle_no_report()
                    self.status_var.set("Preflight non completato.")
                    messagebox.showerror("Errore di preflight", str(payload))
                elif kind == "conversion_progress":
                    current, total, message = payload  # type: ignore[misc]
                    self.progress.configure(maximum=max(total, 1), value=current)
                    self.status_var.set(f"Conversione {current}/{total}: {message}")
                elif kind == "conversion_complete":
                    self.conversion_report = payload  # type: ignore[assignment]
                    self._render_conversion_report(self.conversion_report)
                    self._set_idle_after_conversion()
                elif kind == "conversion_error":
                    self._set_idle_after_scan()
                    self.status_var.set("Conversione non completata.")
                    messagebox.showerror("Errore di conversione", str(payload))
        except queue.Empty:
            pass
        self.after(100, self._poll_messages)

    def _build_scan_config(self) -> ScanConfig:
        sources = tuple(Path(v) for v in self.source_list.get(0, tk.END))
        if not sources:
            raise ValueError("Seleziona almeno un file o una cartella sorgente.")
        if not self.output_var.get().strip():
            raise ValueError("Seleziona la cartella di destinazione.")
        extensions = frozenset(self._split_values(self.extensions_var.get()))
        return ScanConfig(
            source_roots=sources,
            output_root=Path(self.output_var.get()),
            extensions=extensions,
            recursive=self.recursive_var.get(),
            preserve_structure=self.preserve_var.get(),
            include_root_name=self.include_root_var.get(),
            include_substrings=tuple(self._split_values(self.include_substrings_var.get())),
            exclude_substrings=tuple(self._split_values(self.exclude_substrings_var.get())),
            include_globs=tuple(self._split_values(self.include_globs_var.get())),
            exclude_globs=tuple(self._split_values(self.exclude_globs_var.get())),
            regex_pattern=self.regex_var.get(),
            collision_policy=self.collision_var.get(),
            pipeline_mode=self.pipeline_var.get(),
            token_config=self._build_token_config(),
        )

    def _build_conversion_config(self) -> ConversionConfig:
        try:
            return ConversionConfig(
                backend=self.backend_var.get(),
                quality=int(self.quality_var.get()),
                lossless=self.lossless_var.get(),
                alpha_quality=int(self.alpha_quality_var.get()),
                method=int(self.method_var.get()),
                metadata_policy=self.metadata_var.get(),
                keep_larger=self.keep_larger_var.get(),
                duplicate_policy=self.duplicate_policy_var.get(),
                preserve_timestamps=self.preserve_timestamps_var.get(),
                verify_source_hash=self.verify_source_var.get(),
                verify_output=self.verify_output_var.get(),
                workers=int(self.workers_var.get()),
                cwebp_path=Path(self.cwebp_path_var.get()) if self.cwebp_path_var.get().strip() else None,
                pipeline_mode=self.pipeline_var.get(),
                token_config=self._build_token_config(),
            )
        except (TypeError, ValueError, tk.TclError) as exc:
            raise ValueError(f"Impostazioni WebP non valide: {exc}") from exc

    def _build_token_config(self) -> TokenConfig:
        try:
            return TokenConfig(
                preset="bassaura",
                resize_backend=self.token_resize_backend_var.get(),
                output_size=int(self.token_size_var.get()),
                background_mode=self.token_background_mode_var.get(),
                white_threshold=int(self.token_white_threshold_var.get()),
                neutral_tolerance=int(self.token_neutral_tolerance_var.get()),
                background_distance=int(self.token_background_distance_var.get()),
                feather_radius=float(self.token_feather_var.get()),
                defringe_strength=int(self.token_defringe_var.get()),
                preserve_existing_alpha=self.token_preserve_alpha_var.get(),
                require_transparency=self.token_require_alpha_var.get(),
                gegl_path=(
                    Path(self.token_gegl_path_var.get())
                    if self.token_gegl_path_var.get().strip()
                    else None
                ),
                gegl_timeout_seconds=int(self.token_gegl_timeout_var.get()),
            )
        except (TypeError, ValueError, tk.TclError) as exc:
            raise ValueError(f"Impostazioni Token non valide: {exc}") from exc

    @staticmethod
    def _split_values(value: str) -> list[str]:
        return [item.strip() for item in value.split(";") if item.strip()]

    def _on_file_selected(self, _event: tk.Event | None = None) -> None:
        self._refresh_selected_preview()

    def _refresh_selected_preview(self) -> None:
        selection = self.file_tree.selection()
        if not selection:
            return
        record = self._record_by_item.get(selection[0])
        if record is None or not record.readable:
            return
        try:
            with Image.open(record.source_path) as source:
                source.load()
                source_rgba = source.convert("RGBA")
            source_preview = checkerboard_preview(source_rgba, (360, 360))
            self._preview_source_photo = ImageTk.PhotoImage(source_preview)
            self.preview_source_label.configure(image=self._preview_source_photo)

            if self.pipeline_var.get() == "token":
                token_result = process_token_image(record.source_path, self._build_token_config())
                token_preview = checkerboard_preview(token_result.image, (360, 360))
                self._preview_token_photo = ImageTk.PhotoImage(token_preview)
                self.preview_token_label.configure(image=self._preview_token_photo)
                warning = f" · {token_result.warning}" if token_result.warning else ""
                self.preview_info_var.set(
                    f"{record.source_path.name} · {record.dimensions} → "
                    f"{token_result.output_dimensions[0]}×{token_result.output_dimensions[1]} · "
                    f"alpha 0: {token_result.transparent_percent:.2f}% · "
                    f"resize: {token_result.resize_engine} {token_result.resize_engine_version} · "
                    f"sfondo: {token_result.background_mode_used}{warning}"
                )
            else:
                self._preview_token_photo = None
                self.preview_token_label.configure(image="", text="Attiva la modalità Token")
                self.preview_info_var.set(f"{record.source_path.name} · modalità standard")
        except (OSError, ValueError, UnidentifiedImageError, TokenPipelineError) as exc:
            self._preview_token_photo = None
            self.preview_token_label.configure(image="", text="Anteprima non disponibile")
            self.preview_info_var.set(f"Errore anteprima: {exc}")

    def _render_scan_report(self, report: ScanReport) -> None:
        self.summary_vars["files"].set(f"File: {report.compatible_count}")
        self.summary_vars["size"].set(f"Sorgenti: {human_bytes(report.total_bytes)}")
        self.summary_vars["errors"].set(f"Errori preflight: {report.error_count}")
        alpha_label = (
            f"Token pronti: {report.token_ready_count}"
            if report.config.pipeline_mode == "token"
            else f"Trasparenti: {report.transparent_count}"
        )
        self.summary_vars["alpha"].set(alpha_label)
        self.summary_vars["planned"].set(f"Pianificati: {report.planned_count}")
        self.summary_vars["duplicates"].set(f"Duplicati: {len(report.duplicate_groups)}")
        self.summary_vars["collisions"].set(f"Collisioni: {len(report.collision_groups)}")
        self.summary_vars["converted"].set("Convertiti: 0")
        self.summary_vars["saved"].set("Risparmio: —")
        self.summary_vars["failed"].set("Falliti: 0")

        self.file_tree.delete(*self.file_tree.get_children())
        self._record_by_item.clear()
        for record in report.records:
            state = "ERRORE" if not record.readable else record.destination_status.upper()
            item = self.file_tree.insert(
                "", tk.END,
                values=(
                    state, str(record.source_path), record.extension, human_bytes(record.size_bytes),
                    record.dimensions,
                    "Sì" if record.has_transparency else "No" if record.has_transparency is False else "—",
                    record.token_assessment or "—",
                    f"{record.token_confidence:.0%}" if record.token_confidence is not None else "—",
                    record.short_hash or "—", record.duplicate_group or "—",
                    record.collision_group or "—",
                    str(record.planned_output) if record.planned_output else "—",
                ),
            )
            self._record_by_item[item] = record

        self._set_text(self.duplicate_text, self._format_duplicates(report))
        self._set_text(self.issues_text, self._format_issues(report))
        block_text = "BLOCCATO" if report.blocked else "PRONTO"
        token_text = (
            f", {report.token_ambiguous_count} sfondi ambigui"
            if report.config.pipeline_mode == "token"
            else ""
        )
        self.status_var.set(
            f"Preflight {block_text}: {report.compatible_count} file, {report.planned_count} pianificati, "
            f"{report.error_count} errori{token_text}."
        )
        self.progress.configure(value=self.progress.cget("maximum"))
        if report.records:
            first = self.file_tree.get_children()[0]
            self.file_tree.selection_set(first)
            self.file_tree.focus(first)
            self._refresh_selected_preview()

    def _render_conversion_report(self, report: ConversionReport) -> None:
        self.conversion_tree.delete(*self.conversion_tree.get_children())
        for result in report.results:
            saved = result.saved_bytes
            ratio = result.compression_percent
            self.conversion_tree.insert(
                "", tk.END,
                values=(
                    result.status, str(result.source_path),
                    str(result.output_path) if result.output_path else "—",
                    result.output_dimensions or result.input_dimensions or "—",
                    f"{result.transparent_percent:.2f}%" if result.transparent_percent is not None else "—",
                    human_bytes(result.source_size_bytes),
                    human_bytes(result.output_size_bytes) if result.output_size_bytes is not None else "—",
                    human_bytes(saved) if saved is not None and saved >= 0 else f"-{human_bytes(abs(saved))}" if saved is not None else "—",
                    f"{ratio:.1f}%" if ratio is not None else "—",
                    result.backend_used or "—", f"{result.duration_ms} ms",
                    result.token_warning or "—", result.error or "—",
                ),
            )

        self.summary_vars["converted"].set(f"Convertiti: {report.converted_count}")
        ratio = report.compression_percent
        saved = report.saved_bytes
        if ratio is None:
            saved_text = "—"
        elif saved >= 0:
            saved_text = f"{human_bytes(saved)} ({ratio:.1f}%)"
        else:
            saved_text = f"-{human_bytes(abs(saved))} ({ratio:.1f}%)"
        self.summary_vars["saved"].set(f"Risparmio: {saved_text}")
        self.summary_vars["failed"].set(f"Falliti: {report.failed_count}")
        state = "ANNULLATA" if report.cancelled else "COMPLETATA"
        self.status_var.set(
            f"Conversione {state}: {report.converted_count} convertiti, {report.skipped_count} saltati, "
            f"{report.failed_count} falliti. Output {human_bytes(report.output_bytes)}."
        )
        self.progress.configure(value=self.progress.cget("maximum"))

        issues = self._format_issues(report.scan_report)
        if report.warnings:
            issues += "\n\nESITO CONVERSIONE\n" + "\n".join(f"- {warning}" for warning in report.warnings)
        token_warnings = [result for result in report.results if result.token_warning]
        if token_warnings:
            issues += "\n\nAVVISI TOKEN\n" + "\n".join(
                f"- {result.source_path}: {result.token_warning}" for result in token_warnings
            )
        failures = [result for result in report.results if result.status == "failed"]
        if failures:
            issues += "\n\nERRORI CONVERSIONE\n" + "\n".join(
                f"- {result.source_path}: {result.error}" for result in failures
            )
        self._set_text(self.issues_text, issues)

    def _clear_conversion_results(self) -> None:
        self.conversion_tree.delete(*self.conversion_tree.get_children())
        self.summary_vars["converted"].set("Convertiti: 0")
        self.summary_vars["saved"].set("Risparmio: —")
        self.summary_vars["failed"].set("Falliti: 0")

    def _set_busy(self, mode: str) -> None:
        self.scan_button.configure(state=tk.DISABLED)
        self.convert_button.configure(state=tk.DISABLED)
        self.cancel_button.configure(state=tk.NORMAL if mode == "conversion" else tk.DISABLED)
        self.export_scan_json_button.configure(state=tk.DISABLED)
        self.export_scan_csv_button.configure(state=tk.DISABLED)
        self.export_conversion_json_button.configure(state=tk.DISABLED)
        self.export_conversion_csv_button.configure(state=tk.DISABLED)

    def _set_idle_no_report(self) -> None:
        self.scan_button.configure(state=tk.NORMAL)
        self.convert_button.configure(state=tk.DISABLED)
        self.cancel_button.configure(state=tk.DISABLED)

    def _set_idle_after_scan(self) -> None:
        self.scan_button.configure(state=tk.NORMAL)
        self.convert_button.configure(state=tk.NORMAL if self.report and not self.report.blocked and self.report.planned_count else tk.DISABLED)
        self.cancel_button.configure(state=tk.DISABLED)
        state = tk.NORMAL if self.report else tk.DISABLED
        self.export_scan_json_button.configure(state=state)
        self.export_scan_csv_button.configure(state=state)
        conversion_state = tk.NORMAL if self.conversion_report else tk.DISABLED
        self.export_conversion_json_button.configure(state=conversion_state)
        self.export_conversion_csv_button.configure(state=conversion_state)

    def _set_idle_after_conversion(self) -> None:
        self._set_idle_after_scan()
        if self.conversion_report:
            self.export_conversion_json_button.configure(state=tk.NORMAL)
            self.export_conversion_csv_button.configure(state=tk.NORMAL)

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        widget.insert("1.0", value)
        widget.configure(state=tk.DISABLED)

    @staticmethod
    def _format_duplicates(report: ScanReport) -> str:
        if not report.duplicate_groups:
            return "Nessun duplicato identico rilevato.\n"
        lines: list[str] = []
        for group in report.duplicate_groups:
            lines.append(
                f"{group.group_id} · SHA-256 {group.sha256}\n"
                f"File: {len(group.files)} · Peso recuperabile teorico: {human_bytes(group.reclaimable_bytes)}"
            )
            lines.extend(f"  - {path}" for path in group.files)
            lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _format_issues(report: ScanReport) -> str:
        lines: list[str] = []
        if report.warnings:
            lines.append("AVVISI PREFLIGHT")
            lines.extend(f"- {warning}" for warning in report.warnings)
            lines.append("")
        errors = [record for record in report.records if not record.readable]
        if errors:
            lines.append("FILE NON LEGGIBILI")
            lines.extend(f"- {record.source_path}: {record.error}" for record in errors)
            lines.append("")
        if report.collision_groups:
            lines.append("COLLISIONI")
            for group in report.collision_groups:
                lines.append(f"- {group.group_id}: {group.requested_output} ({group.reason})")
                lines.extend(f"    {path}" for path in group.files)
            lines.append("")
        token_records = [record for record in report.records if record.token_assessment]
        if token_records:
            lines.append("PREFLIGHT TOKEN")
            for record in token_records:
                confidence = (
                    f"{record.token_confidence:.0%}" if record.token_confidence is not None else "—"
                )
                lines.append(
                    f"- {record.source_path}: {record.token_assessment} · confidenza {confidence}"
                )
                if record.token_warning:
                    lines.append(f"    {record.token_warning}")
            lines.append("")
        if not lines:
            lines.append("Nessun problema rilevato. Il piano di conversione è coerente.")
        return "\n".join(lines)

    def _export_scan_json(self) -> None:
        if self.report is None:
            return
        destination = filedialog.asksaveasfilename(
            title="Esporta preflight JSON",
            defaultextension=".json",
            filetypes=(("JSON", "*.json"),),
            initialfile="rubra-image-forge-preflight.json",
        )
        if destination:
            export_scan_json(self.report, Path(destination))
            self.status_var.set(f"Preflight JSON salvato: {destination}")

    def _export_scan_csv(self) -> None:
        if self.report is None:
            return
        destination = filedialog.asksaveasfilename(
            title="Esporta preflight CSV",
            defaultextension=".csv",
            filetypes=(("CSV", "*.csv"),),
            initialfile="rubra-image-forge-preflight.csv",
        )
        if destination:
            export_scan_csv(self.report, Path(destination))
            self.status_var.set(f"Preflight CSV salvato: {destination}")

    def _export_conversion_json(self) -> None:
        if self.conversion_report is None:
            return
        destination = filedialog.asksaveasfilename(
            title="Esporta rapporto conversione JSON",
            defaultextension=".json",
            filetypes=(("JSON", "*.json"),),
            initialfile="rubra-image-forge-conversion.json",
        )
        if destination:
            export_conversion_json(self.conversion_report, Path(destination))
            self.status_var.set(f"Rapporto conversione JSON salvato: {destination}")

    def _export_conversion_csv(self) -> None:
        if self.conversion_report is None:
            return
        destination = filedialog.asksaveasfilename(
            title="Esporta rapporto conversione CSV",
            defaultextension=".csv",
            filetypes=(("CSV", "*.csv"),),
            initialfile="rubra-image-forge-conversion.csv",
        )
        if destination:
            export_conversion_csv(self.conversion_report, Path(destination))
            self.status_var.set(f"Rapporto conversione CSV salvato: {destination}")


def run() -> None:
    app = RubraImageForgeApp()
    app.mainloop()
