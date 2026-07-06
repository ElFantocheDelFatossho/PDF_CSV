from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from tkinter import BooleanVar, Button, Checkbutton, Entry, Frame, Label, Menu, PhotoImage, StringVar, Tk, Toplevel
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from typing import Callable


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TAXONOMY_DIR = Path(r"D:\PC\ANALISE2\outputs\taxonomias_admin")
ENV_PATH = ROOT / ".env"
BRAND_DIR = ROOT / "assets" / "brand"
APP_ICON = BRAND_DIR / "app_icon.png"

COLORS = {
    "bg": "#0B1117",
    "panel": "#101923",
    "panel_2": "#0E1822",
    "field": "#F6F4F0",
    "field_fg": "#0B1117",
    "line": "#4D3F19",
    "gold": "#D4AF37",
    "teal": "#16C6B3",
    "teal_dark": "#0F2E2D",
    "text": "#F6F4F0",
    "muted": "#B9B0A4",
    "danger": "#F08A8A",
}


def read_env_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key.strip()] = value
    return data


def write_env_file(path: Path, values: dict[str, str]) -> None:
    lines = [
        "# Arquivo local. Nao commitar.",
        f"GEMINI_API_KEY={values.get('GEMINI_API_KEY', '')}",
        f"GEMINI_MODEL={values.get('GEMINI_MODEL', 'gemini-3.1-flash-lite')}",
        "",
        f"CLOUDINARY_CLOUD_NAME={values.get('CLOUDINARY_CLOUD_NAME', '')}",
        f"CLOUDINARY_API_KEY={values.get('CLOUDINARY_API_KEY', '')}",
        f"CLOUDINARY_API_SECRET={values.get('CLOUDINARY_API_SECRET', '')}",
        f"CLOUDINARY_FOLDER={values.get('CLOUDINARY_FOLDER', 'provas-ai')}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class ProvasAiApp(Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Provas AI")
        self.configure(bg=COLORS["bg"])
        self.minsize(780, 390)

        self.python = Path(sys.executable)
        self.running = False
        self.brand_images: list[PhotoImage] = []

        self.input_pdf = StringVar(value=str(ROOT / "provas_brutas" / "UNICAMP_2026_F1_PROVA.pdf"))
        self.output_dir = StringVar(value=str(ROOT / "saida" / f"gui_{datetime.now():%Y%m%d_%H%M%S}"))
        self.taxonomy_dir = StringVar(value=str(DEFAULT_TAXONOMY_DIR))
        self.start_page = StringVar(value="1")
        self.limit_pages = StringVar(value="6")

        self.rasterize_pages = BooleanVar(value=True)
        self.extract_ai = BooleanVar(value=True)
        self.enrich_ai = BooleanVar(value=True)
        self.upload_cloudinary = BooleanVar(value=False)
        self.auto_open_output = BooleanVar(value=True)

        self.inventory_root = StringVar(value=str(ROOT / "provas_brutas"))
        self.inventory_output = StringVar(value=str(ROOT / "saida" / "inventory.csv"))
        self.audit_input = StringVar(value="")
        self.audit_output = StringVar(value="")

        env = read_env_file(ENV_PATH)
        self.gemini_key = StringVar(value=env.get("GEMINI_API_KEY", ""))
        self.gemini_model = StringVar(value=env.get("GEMINI_MODEL", "gemini-3.1-flash-lite"))
        self.cloud_name = StringVar(value=env.get("CLOUDINARY_CLOUD_NAME", ""))
        self.cloud_key = StringVar(value=env.get("CLOUDINARY_API_KEY", ""))
        self.cloud_secret = StringVar(value=env.get("CLOUDINARY_API_SECRET", ""))
        self.cloud_folder = StringVar(value=env.get("CLOUDINARY_FOLDER", "provas-ai"))

        self.logo_image = self._load_logo()
        self.log_window: Toplevel | None = None
        self._build()
        self._build_log_window()
        self._place_on_screen()

    def _load_logo(self) -> PhotoImage | None:
        if not APP_ICON.exists():
            return None
        icon = PhotoImage(file=str(APP_ICON))
        self.iconphoto(True, icon)
        self.brand_images.append(icon)
        logo = icon.subsample(22, 22)
        self.brand_images.append(logo)
        return logo

    def _place_on_screen(self) -> None:
        self.update_idletasks()
        width = min(960, max(820, self.winfo_screenwidth() - 70))
        height = min(410, max(390, self.winfo_screenheight() - 190))
        x = max(20, (self.winfo_screenwidth() - width) // 2)
        y = 20
        self.geometry(f"{width}x{height}+{x}+{y}")
        if self.log_window is not None:
            log_height = 145
            log_y = y + height + 8
            if log_y + log_height > self.winfo_screenheight() - 45:
                log_y = max(20, self.winfo_screenheight() - log_height - 60)
            self.log_window.geometry(f"{width}x{log_height}+{x}+{log_y}")

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_menu()

        body = Frame(self, bg=COLORS["bg"])
        body.grid(row=1, column=0, sticky="nsew", padx=12, pady=8)
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self._build_workflow(body)
        self.protocol("WM_DELETE_WINDOW", self._close_all)

    def _build_menu(self) -> None:
        menu = Menu(self)
        tools = Menu(menu, tearoff=False)
        tools.add_command(label="Credenciais", command=self.open_credentials)
        tools.add_command(label="Inventario", command=self.open_inventory)
        tools.add_command(label="Auditoria manual", command=self.open_audit_window)
        tools.add_separator()
        tools.add_command(label="Checar credenciais", command=self.check_secrets)
        tools.add_command(label="Mostrar logs", command=self.show_log_window)
        menu.add_cascade(label="Ferramentas", menu=tools)
        self.config(menu=menu)

    def _close_all(self) -> None:
        if self.log_window is not None and self.log_window.winfo_exists():
            self.log_window.destroy()
        self.destroy()

    def _build_header(self) -> None:
        header = Frame(self, bg=COLORS["panel"], highlightbackground=COLORS["line"], highlightthickness=1)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 0))
        header.grid_columnconfigure(1, weight=1)

        if self.logo_image is not None:
            Label(header, image=self.logo_image, bg=COLORS["panel"]).grid(row=0, column=0, rowspan=2, padx=14, pady=8)

        Label(
            header,
            text="Duda Farage",
            bg=COLORS["panel"],
            fg=COLORS["gold"],
            font=("Georgia", 18, "bold"),
        ).grid(row=0, column=1, sticky="sw", pady=(6, 0))
        Label(
            header,
            text="PROVAS AI | extracao visual, taxonomia e CSV para plataforma",
            bg=COLORS["panel"],
            fg=COLORS["teal"],
            font=("Segoe UI", 9, "bold"),
        ).grid(row=1, column=1, sticky="nw", pady=(0, 6))
        Label(
            header,
            text="ESTUDE COMO A N. 1",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).grid(row=0, column=2, rowspan=2, padx=16)

    def _card(self, parent: Frame, title: str) -> Frame:
        outer = Frame(parent, bg=COLORS["panel"], highlightbackground=COLORS["line"], highlightthickness=1)
        outer.grid_columnconfigure(0, weight=1)
        Label(
            outer,
            text=title,
            bg=COLORS["panel"],
            fg=COLORS["gold"],
            font=("Segoe UI", 10, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 4))
        inner = Frame(outer, bg=COLORS["panel"])
        inner.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        inner.grid_columnconfigure(1, weight=1)
        return outer

    def _label(self, parent: Frame, text: str, row: int, column: int = 0) -> None:
        Label(parent, text=text, bg=COLORS["panel"], fg=COLORS["text"], font=("Segoe UI", 10)).grid(
            row=row, column=column, sticky="w", padx=(0, 8), pady=5
        )

    def _entry(self, parent: Frame, variable: StringVar, row: int, show: str | None = None) -> Entry:
        entry = Entry(
            parent,
            textvariable=variable,
            show=show,
            bg=COLORS["field"],
            fg=COLORS["field_fg"],
            insertbackground=COLORS["field_fg"],
            relief="flat",
            font=("Segoe UI", 10),
        )
        entry.grid(row=row, column=1, sticky="ew", pady=5, ipady=5)
        return entry

    def _button(self, parent: Frame, text: str, command: Callable[[], None], row: int | None = None, column: int | None = None, accent: bool = False) -> Button:
        button = Button(
            parent,
            text=text,
            command=command,
            bg=COLORS["gold"] if accent else COLORS["teal_dark"],
            fg=COLORS["bg"] if accent else COLORS["text"],
            activebackground=COLORS["teal"],
            activeforeground=COLORS["bg"],
            relief="flat",
            borderwidth=0,
            padx=10,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        if row is not None and column is not None:
            button.grid(row=row, column=column, sticky="ew", padx=(8, 0), pady=5)
        return button

    def _checkbox(
        self,
        parent: Frame,
        text: str,
        variable: BooleanVar,
        row: int,
        column: int,
        columnspan: int = 1,
    ) -> None:
        Checkbutton(
            parent,
            text=text,
            variable=variable,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            selectcolor=COLORS["bg"],
            activebackground=COLORS["panel"],
            activeforeground=COLORS["gold"],
            font=("Segoe UI", 10),
        ).grid(row=row, column=column, columnspan=columnspan, sticky="w", padx=(0, 16), pady=4)

    def _build_workflow(self, parent: Frame) -> None:
        flow = self._card(parent, "Fluxo principal")
        flow.grid(row=0, column=0, sticky="nsew")
        parent.grid_rowconfigure(0, weight=1)
        inner = flow.grid_slaves(row=1, column=0)[0]
        inner.grid_columnconfigure(1, weight=1)

        Label(inner, text="1. Escolha a prova", bg=COLORS["panel"], fg=COLORS["gold"], font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 6)
        )
        self._label(inner, "PDF", 1)
        self._entry(inner, self.input_pdf, 1)
        self._button(inner, "Escolher", lambda: self._pick_file(self.input_pdf), 1, 2)

        options = Frame(inner, bg=COLORS["panel"])
        options.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        options.grid_columnconfigure(0, weight=1)
        options.grid_columnconfigure(1, weight=1)
        options.grid_columnconfigure(2, weight=0)
        Label(options, text="2. Configure", bg=COLORS["panel"], fg=COLORS["gold"], font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        self._checkbox(options, "Extrair questoes com IA visual", self.extract_ai, 1, 0)
        self._checkbox(options, "Completar campos com IA", self.enrich_ai, 1, 1)
        self._checkbox(options, "Rasterizar paginas", self.rasterize_pages, 2, 0)
        self._checkbox(options, "Enviar imagens ao Cloudinary", self.upload_cloudinary, 2, 1)
        self._checkbox(options, "Abrir resultado ao terminar", self.auto_open_output, 3, 0)
        Label(options, text="Paginas no teste", bg=COLORS["panel"], fg=COLORS["text"], font=("Segoe UI", 9)).grid(
            row=3, column=1, sticky="e", padx=(0, 8), pady=3
        )
        Entry(
            options,
            textvariable=self.limit_pages,
            width=7,
            bg=COLORS["field"],
            fg=COLORS["field_fg"],
            relief="flat",
            font=("Segoe UI", 9),
        ).grid(row=3, column=2, sticky="w", pady=3, ipady=3)

        actions = Frame(inner, bg=COLORS["panel"])
        actions.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        for col in range(3):
            actions.grid_columnconfigure(col, weight=1)
        Label(actions, text="3. Execute", bg=COLORS["panel"], fg=COLORS["gold"], font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        self._button(actions, "Teste rapido", lambda: self.quick_extract(int(self.limit_pages.get() or "6")), 1, 0, accent=True)
        self._button(actions, "PDF inteiro", lambda: self.quick_extract(0), 1, 1, accent=True)
        self._button(actions, "Completar com IA", self.enrich_current, 1, 2)
        self._button(actions, "Abrir CSV", lambda: self._open_path(Path(self.output_dir.get()) / "questoes_para_banco.csv"), 2, 0)
        self._button(actions, "Abrir pasta", lambda: self._open_path(Path(self.output_dir.get())), 2, 1)
        self._button(actions, "Auditar", self.audit_current, 2, 2)

        Label(inner, text="Saida", bg=COLORS["panel"], fg=COLORS["gold"], font=("Segoe UI", 10, "bold")).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(8, 2)
        )
        self.last_result = StringVar(value="Nenhum processamento nesta janela.")
        Label(
            inner,
            textvariable=self.last_result,
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            anchor="w",
            justify="left",
            wraplength=720,
            font=("Segoe UI", 9),
        ).grid(row=5, column=0, columnspan=3, sticky="ew")

    def _build_log_window(self) -> None:
        self.log_window = Toplevel(self)
        self.log_window.title("Provas AI - Log")
        self.log_window.configure(bg=COLORS["bg"])
        self.log_window.protocol("WM_DELETE_WINDOW", self._hide_log_window)

        log_frame = Frame(self.log_window, bg=COLORS["panel"], highlightbackground=COLORS["line"], highlightthickness=1)
        log_frame.pack(fill="both", expand=True, padx=10, pady=10)
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)
        Label(log_frame, text="Log", bg=COLORS["panel"], fg=COLORS["gold"], font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(8, 0)
        )
        self.log_text = ScrolledText(log_frame, height=4, wrap="word")
        self.log_text.grid(row=1, column=0, sticky="nsew", padx=12, pady=8)
        self.log_text.configure(
            bg=COLORS["bg"],
            fg=COLORS["text"],
            insertbackground=COLORS["teal"],
            selectbackground=COLORS["teal_dark"],
            selectforeground=COLORS["text"],
            relief="flat",
            borderwidth=0,
            font=("Consolas", 9),
        )
        self.log("Interface pronta.")

    def _hide_log_window(self) -> None:
        if self.log_window is not None and self.log_window.winfo_exists():
            self.log_window.withdraw()

    def show_log_window(self) -> None:
        if self.log_window is not None and self.log_window.winfo_exists():
            self.log_window.deiconify()
            self.log_window.lift()
            self.log_window.focus_force()

    def _pick_file(self, variable: StringVar) -> None:
        filename = filedialog.askopenfilename(
            initialdir=str(ROOT),
            filetypes=[("Arquivos suportados", "*.pdf *.jsonl *.json *.csv"), ("Todos", "*.*")],
        )
        if filename:
            variable.set(filename)
            if variable is self.audit_input:
                self.audit_output.set(str(Path(filename).with_name("audit.json")))

    def _pick_dir(self, variable: StringVar) -> None:
        dirname = filedialog.askdirectory(initialdir=str(ROOT))
        if dirname:
            variable.set(dirname)

    def _open_path(self, path: Path) -> None:
        try:
            if path.exists():
                os.startfile(path)  # type: ignore[attr-defined]
            elif path.parent.exists():
                os.startfile(path.parent)  # type: ignore[attr-defined]
            else:
                messagebox.showwarning("Nao encontrado", f"Caminho nao existe:\n{path}")
        except Exception as exc:
            messagebox.showerror("Erro ao abrir", str(exc))

    def log(self, message: str) -> None:
        if not hasattr(self, "log_text"):
            return
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{timestamp}] {message}\n")
        self.log_text.see("end")
        self.update_idletasks()

    def run_command(self, args: list[str], on_success: Callable[[], None] | None = None) -> None:
        if self.running:
            messagebox.showinfo("Em execucao", "Aguarde o comando atual terminar.")
            return
        self.show_log_window()

        def worker() -> None:
            self.running = True
            self.log("Executando: " + " ".join(args))
            try:
                process = subprocess.Popen(
                    args,
                    cwd=str(ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=os.environ.copy(),
                )
                assert process.stdout is not None
                for line in process.stdout:
                    self.after(0, self.log, line.rstrip())
                code = process.wait()
                self.after(0, self.log, f"Comando finalizado com codigo {code}.")
                if code == 0 and on_success:
                    self.after(0, on_success)
            except Exception as exc:
                self.after(0, self.log, f"Erro: {exc}")
            finally:
                self.running = False

        threading.Thread(target=worker, daemon=True).start()

    def _auto_output_dir(self, pdf: Path, mode: str) -> Path:
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", pdf.stem).strip("_").lower() or "pdf"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return ROOT / "saida" / f"{name}_{mode}_{timestamp}"

    def _extract_command(self, pdf: Path, out: Path, limit_pages: int) -> list[str]:
        args = [
            str(self.python),
            "-m",
            "provas_ai",
            "extract",
            "--input",
            str(pdf),
            "--output-dir",
            str(out),
            "--start-page",
            self.start_page.get().strip() or "1",
            "--limit-pages",
            str(limit_pages),
            "--taxonomy-dir",
            self.taxonomy_dir.get().strip(),
        ]
        if self.rasterize_pages.get():
            args.append("--rasterize-pages")
        if self.upload_cloudinary.get():
            args.append("--upload-cloudinary")
        if self.extract_ai.get():
            args.append("--extract-ai")
        if self.enrich_ai.get():
            args.append("--enrich-ai")
        return args

    def quick_extract(self, limit_pages: int) -> None:
        pdf = Path(self.input_pdf.get())
        if not pdf.exists():
            messagebox.showerror("PDF invalido", f"PDF nao encontrado:\n{pdf}")
            return

        mode = "teste_rapido" if limit_pages else "completo"
        out = self._auto_output_dir(pdf, mode)
        self.output_dir.set(str(out))
        self.audit_input.set(str(out / ("questions_enriched.jsonl" if self.enrich_ai.get() else "questions.jsonl")))
        self.audit_output.set(str(out / "audit.json"))
        self.last_result.set(f"Processando em:\n{out}")
        out.mkdir(parents=True, exist_ok=True)

        def done() -> None:
            self.last_result.set(f"Ultimo resultado:\n{out}\n\nCSV para upload:\n{out / 'questoes_para_banco.csv'}")
            if self.auto_open_output.get():
                self._open_path(out)

        self.run_command(self._extract_command(pdf, out, limit_pages), on_success=done)

    def _current_questions_path(self) -> Path:
        out = Path(self.output_dir.get())
        enriched = out / "questions_enriched.jsonl"
        raw = out / "questions.jsonl"
        return enriched if enriched.exists() else raw

    def use_current_audit_paths(self) -> None:
        out = Path(self.output_dir.get())
        self.audit_input.set(str(self._current_questions_path()))
        self.audit_output.set(str(out / "audit.json"))
        self.log("Auditoria apontada para o ultimo resultado.")

    def audit_current(self) -> None:
        self.use_current_audit_paths()
        self.audit()

    def enrich_current(self) -> None:
        out = Path(self.output_dir.get())
        input_path = self._current_questions_path()
        if not input_path.exists():
            messagebox.showerror("Sem questions.jsonl", f"Nao encontrei:\n{input_path}")
            return
        args = [
            str(self.python),
            "-m",
            "provas_ai",
            "enrich",
            "--input",
            str(input_path),
            "--output-dir",
            str(out),
            "--taxonomy-dir",
            self.taxonomy_dir.get().strip(),
        ]

        def done() -> None:
            self._open_path(out / "questoes_para_banco.csv")

        self.run_command(args, on_success=done)

    def save_env(self) -> None:
        values = {
            "GEMINI_API_KEY": self.gemini_key.get().strip(),
            "GEMINI_MODEL": self.gemini_model.get().strip() or "gemini-3.1-flash-lite",
            "CLOUDINARY_CLOUD_NAME": self.cloud_name.get().strip(),
            "CLOUDINARY_API_KEY": self.cloud_key.get().strip(),
            "CLOUDINARY_API_SECRET": self.cloud_secret.get().strip(),
            "CLOUDINARY_FOLDER": self.cloud_folder.get().strip() or "provas-ai",
        }
        write_env_file(ENV_PATH, values)
        self.log(f".env salvo em {ENV_PATH}")
        messagebox.showinfo("Credenciais", ".env salvo. As chaves nao foram impressas no log.")

    def check_secrets(self) -> None:
        self.run_command([str(self.python), "-m", "provas_ai", "check-secrets"])

    def inventory(self) -> None:
        args = [
            str(self.python),
            "-m",
            "provas_ai",
            "inventory",
            "--root",
            self.inventory_root.get().strip(),
            "--output",
            self.inventory_output.get().strip(),
            "--taxonomy-dir",
            self.taxonomy_dir.get().strip(),
        ]
        self.run_command(args)

    def audit(self) -> None:
        input_path = self.audit_input.get().strip()
        output_path = self.audit_output.get().strip()
        if not input_path:
            self.use_current_audit_paths()
            input_path = self.audit_input.get().strip()
            output_path = self.audit_output.get().strip()
        if not Path(input_path).exists():
            messagebox.showerror("Entrada ausente", f"Nao encontrei:\n{input_path}\n\nRode uma extracao primeiro.")
            return
        if not output_path:
            output_path = str(Path(input_path).with_name("audit.json"))
            self.audit_output.set(output_path)
        args = [
            str(self.python),
            "-m",
            "provas_ai",
            "audit",
            "--input",
            input_path,
            "--output",
            output_path,
            "--taxonomy-dir",
            self.taxonomy_dir.get().strip(),
        ]
        self.run_command(args)

    def open_credentials(self) -> None:
        win = self._window("Credenciais", 760, 340)
        form = Frame(win, bg=COLORS["panel"])
        form.pack(fill="both", expand=True, padx=14, pady=14)
        form.grid_columnconfigure(1, weight=1)
        fields = [
            ("GEMINI_API_KEY", self.gemini_key, "*"),
            ("GEMINI_MODEL", self.gemini_model, None),
            ("CLOUDINARY_CLOUD_NAME", self.cloud_name, "*"),
            ("CLOUDINARY_API_KEY", self.cloud_key, "*"),
            ("CLOUDINARY_API_SECRET", self.cloud_secret, "*"),
            ("CLOUDINARY_FOLDER", self.cloud_folder, None),
        ]
        for row, (label, variable, show) in enumerate(fields):
            self._label(form, label, row)
            self._entry(form, variable, row, show=show)
        buttons = Frame(form, bg=COLORS["panel"])
        buttons.grid(row=len(fields), column=0, columnspan=2, sticky="ew", pady=(12, 0))
        self._button(buttons, "Salvar .env", self.save_env, 0, 0, accent=True)
        self._button(buttons, "Checar", self.check_secrets, 0, 1)

    def open_inventory(self) -> None:
        win = self._window("Inventario", 780, 240)
        form = Frame(win, bg=COLORS["panel"])
        form.pack(fill="both", expand=True, padx=14, pady=14)
        form.grid_columnconfigure(1, weight=1)
        self._label(form, "Raiz dos PDFs", 0)
        self._entry(form, self.inventory_root, 0)
        self._button(form, "Escolher", lambda: self._pick_dir(self.inventory_root), 0, 2)
        self._label(form, "CSV de saida", 1)
        self._entry(form, self.inventory_output, 1)
        self._label(form, "Taxonomias", 2)
        self._entry(form, self.taxonomy_dir, 2)
        self._button(form, "Gerar inventario", self.inventory, 3, 1, accent=True)
        self._button(form, "Abrir CSV", lambda: self._open_path(Path(self.inventory_output.get())), 3, 2)

    def open_audit_window(self) -> None:
        win = self._window("Auditoria manual", 820, 260)
        form = Frame(win, bg=COLORS["panel"])
        form.pack(fill="both", expand=True, padx=14, pady=14)
        form.grid_columnconfigure(1, weight=1)
        self._label(form, "questions.jsonl", 0)
        self._entry(form, self.audit_input, 0)
        self._button(form, "Escolher", lambda: self._pick_file(self.audit_input), 0, 2)
        self._label(form, "audit.json", 1)
        self._entry(form, self.audit_output, 1)
        self._label(form, "Taxonomias", 2)
        self._entry(form, self.taxonomy_dir, 2)
        self._button(form, "Usar ultimo resultado", self.use_current_audit_paths, 3, 0)
        self._button(form, "Auditar", self.audit, 3, 1, accent=True)
        self._button(form, "Abrir audit.json", lambda: self._open_path(Path(self.audit_output.get())), 3, 2)

    def _window(self, title: str, width: int, height: int) -> Toplevel:
        win = Toplevel(self)
        win.title(title)
        win.configure(bg=COLORS["panel"])
        x = self.winfo_x() + 60
        y = self.winfo_y() + 60
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.transient(self)
        return win


def main() -> None:
    from .qt_gui import main as qt_main

    qt_main()


if __name__ == "__main__":
    main()
