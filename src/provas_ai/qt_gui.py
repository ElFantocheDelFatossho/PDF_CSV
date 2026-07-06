from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TAXONOMY_DIR = Path(r"D:\PC\ANALISE2\outputs\taxonomias_admin")
ENV_PATH = ROOT / ".env"
APP_ICON = ROOT / "assets" / "brand" / "app_icon.png"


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
        f"AI_PROVIDER={values.get('AI_PROVIDER', 'gemini')}",
        "",
        f"GEMINI_API_KEY={values.get('GEMINI_API_KEY', '')}",
        f"GEMINI_MODEL={values.get('GEMINI_MODEL', 'gemini-3.1-flash-lite')}",
        "",
        f"OPENAI_API_KEY={values.get('OPENAI_API_KEY', '')}",
        f"OPENAI_MODEL={values.get('OPENAI_MODEL', 'gpt-5.4-nano')}",
        "",
        f"CLOUDINARY_CLOUD_NAME={values.get('CLOUDINARY_CLOUD_NAME', '')}",
        f"CLOUDINARY_API_KEY={values.get('CLOUDINARY_API_KEY', '')}",
        f"CLOUDINARY_API_SECRET={values.get('CLOUDINARY_API_SECRET', '')}",
        f"CLOUDINARY_FOLDER={values.get('CLOUDINARY_FOLDER', 'provas-ai')}",
        "",
        f"TESSDATA_PREFIX={values.get('TESSDATA_PREFIX', str(ROOT / 'vendor' / 'tesseract' / 'tessdata'))}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class LogWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Provas AI - Logs")
        self.resize(900, 135)
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QTextEdit.NoWrap)
        self.setCentralWidget(self.text)

    def append(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.text.append(f"[{timestamp}] {message}")
        self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())


class ProvasAiQtApp(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Provas AI")
        if APP_ICON.exists():
            self.setWindowIcon(QIcon(str(APP_ICON)))
        self.python = Path(sys.executable)
        self.process: QProcess | None = None
        self.on_success: Callable[[], None] | None = None
        self.dialogs: list[QDialog] = []
        self.last_result_dir = Path(ROOT / "saida")

        env = read_env_file(ENV_PATH)
        self.input_pdf = QLineEdit(str(ROOT / "provas_brutas" / "UNICAMP_2026_F1_PROVA.pdf"))
        self.input_pdf.setMinimumWidth(0)
        self.input_pdf.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.output_dir = QLineEdit(str(ROOT / "saida" / f"qt_{datetime.now():%Y%m%d_%H%M%S}"))
        self.taxonomy_dir = QLineEdit(str(DEFAULT_TAXONOMY_DIR))
        self.start_page = QLineEdit("1")
        self.limit_pages = QLineEdit("6")

        self.extract_ai = QCheckBox("IA visual")
        self.extract_ai.setChecked(True)
        self.enrich_ai = QCheckBox("Completar CSV com IA")
        self.enrich_ai.setChecked(True)
        self.rasterize_pages = QCheckBox("Rasterizar")
        self.rasterize_pages.setChecked(True)
        self.upload_cloudinary = QCheckBox("Cloudinary")
        self.upload_cloudinary.setChecked(False)
        self.auto_open_output = QCheckBox("Abrir ao terminar")
        self.auto_open_output.setChecked(True)

        self.ai_provider = QComboBox()
        self.ai_provider.addItems(["gemini", "auto", "openai"])
        self.ai_provider.setCurrentText(env.get("AI_PROVIDER", "gemini") or "gemini")

        self.gemini_key = QLineEdit(env.get("GEMINI_API_KEY", ""))
        self.gemini_key.setEchoMode(QLineEdit.Password)
        self.gemini_model = QLineEdit(env.get("GEMINI_MODEL", "gemini-3.1-flash-lite"))
        self.openai_key = QLineEdit(env.get("OPENAI_API_KEY", ""))
        self.openai_key.setEchoMode(QLineEdit.Password)
        self.openai_model = QLineEdit(env.get("OPENAI_MODEL", "gpt-5.4-nano"))
        self.cloud_name = QLineEdit(env.get("CLOUDINARY_CLOUD_NAME", ""))
        self.cloud_key = QLineEdit(env.get("CLOUDINARY_API_KEY", ""))
        self.cloud_key.setEchoMode(QLineEdit.Password)
        self.cloud_secret = QLineEdit(env.get("CLOUDINARY_API_SECRET", ""))
        self.cloud_secret.setEchoMode(QLineEdit.Password)
        self.cloud_folder = QLineEdit(env.get("CLOUDINARY_FOLDER", "provas-ai"))

        self.inventory_root = QLineEdit(str(ROOT / "provas_brutas"))
        self.inventory_output = QLineEdit(str(ROOT / "saida" / "inventory.csv"))
        self.audit_input = QLineEdit("")
        self.audit_output = QLineEdit("")

        self.status_label = QLabel("Nenhum processamento nesta janela.")
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.log_window = LogWindow()
        self._build()
        self._place_windows()
        self.log("Interface Qt pronta.")

    def _build(self) -> None:
        self._build_menu()
        page = QWidget()
        root_layout = QVBoxLayout(page)
        root_layout.setContentsMargins(12, 10, 12, 10)
        root_layout.setSpacing(8)
        root_layout.addWidget(self._header())
        root_layout.addWidget(self._workflow(), 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(page)
        self.setCentralWidget(scroll)
        self.statusBar().addPermanentWidget(self.status_label, 1)
        self.setMinimumSize(760, 390)

    def _build_menu(self) -> None:
        tools = self.menuBar().addMenu("Ferramentas")
        for label, callback in [
            ("Credenciais", self.open_credentials),
            ("Inventario", self.open_inventory),
            ("Auditoria manual", self.open_audit_window),
            ("Checar credenciais", self.check_secrets),
            ("Mostrar logs", self.show_logs),
        ]:
            action = QAction(label, self)
            action.triggered.connect(callback)
            tools.addAction(action)

    def _header(self) -> QWidget:
        box = QFrame()
        box.setObjectName("panel")
        layout = QHBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(14)
        if APP_ICON.exists():
            icon = QLabel()
            icon.setPixmap(QIcon(str(APP_ICON)).pixmap(64, 64))
            layout.addWidget(icon)
        title_box = QVBoxLayout()
        title = QLabel("Duda Farage")
        title.setObjectName("title")
        subtitle = QLabel("PROVAS AI | extracao visual, taxonomia e CSV para plataforma")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box, 1)
        tag = QLabel("ESTUDE COMO A N. 1")
        tag.setObjectName("tag")
        layout.addWidget(tag)
        return box

    def _workflow(self) -> QWidget:
        group = QGroupBox("Fluxo principal")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        row = QGridLayout()
        row.setColumnStretch(2, 1)
        row.addWidget(QLabel("PDF"), 0, 0)
        choose_pdf = self._button("Escolher", self.pick_pdf)
        choose_pdf.setFixedWidth(135)
        row.addWidget(choose_pdf, 0, 1)
        row.addWidget(self.input_pdf, 0, 2)
        layout.addLayout(row)

        middle = QHBoxLayout()
        options = QGroupBox("Configure")
        grid = QGridLayout(options)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(3)
        grid.addWidget(self.extract_ai, 0, 0)
        grid.addWidget(self.enrich_ai, 1, 0)
        grid.addWidget(self.rasterize_pages, 2, 0)
        grid.addWidget(self.upload_cloudinary, 3, 0)
        grid.addWidget(self.auto_open_output, 4, 0)
        provider_row = QHBoxLayout()
        provider_row.addWidget(QLabel("Provedor IA"))
        provider_row.addWidget(self.ai_provider)
        provider_row.addStretch(1)
        grid.addLayout(provider_row, 5, 0)
        pages_row = QHBoxLayout()
        pages_row.addWidget(QLabel("Paginas no teste"))
        self.limit_pages.setMaximumWidth(80)
        pages_row.addWidget(self.limit_pages)
        pages_row.addStretch(1)
        grid.addLayout(pages_row, 6, 0)
        middle.addWidget(options, 1)

        actions = QGroupBox("Execute")
        buttons = QGridLayout(actions)
        buttons.setHorizontalSpacing(8)
        buttons.setVerticalSpacing(6)
        buttons.addWidget(self._button("Teste", lambda: self.quick_extract(self._limit_pages()), True), 0, 0)
        buttons.addWidget(self._button("PDF inteiro", lambda: self.quick_extract(0), True), 0, 1)
        buttons.addWidget(self._button("Completar IA", self.enrich_current), 1, 0)
        buttons.addWidget(self._button("Auditar", self.audit_current), 1, 1)
        buttons.addWidget(self._button("CSV", self.open_csv), 2, 0)
        buttons.addWidget(self._button("Pasta", self.open_output_dir), 2, 1)
        middle.addWidget(actions, 1)
        layout.addLayout(middle)

        return group

    def _button(self, text: str, callback: Callable[[], None], accent: bool = False) -> QPushButton:
        btn = QPushButton(text)
        btn.setProperty("accent", accent)
        btn.setMinimumHeight(32)
        btn.clicked.connect(callback)
        btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        return btn

    def _place_windows(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        width = min(1040, max(780, screen.width() - 20))
        height = min(540, max(500, screen.height() - 45))
        x = screen.x() + max(10, (screen.width() - width) // 2)
        y = screen.y() + 8
        self.setGeometry(x, y, width, height)
        self.log_window.setGeometry(x, screen.y() + screen.height() - 150, width, 135)
        self.show()
        self.log_window.hide()

    def log(self, message: str) -> None:
        self.log_window.append(message)

    def _show_dialog(self, dialog: QDialog) -> None:
        self.dialogs.append(dialog)
        dialog.destroyed.connect(lambda: self.dialogs.remove(dialog) if dialog in self.dialogs else None)
        dialog.show()

    def show_logs(self) -> None:
        self.log_window.show()
        self.log_window.raise_()
        self.log_window.activateWindow()

    def pick_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Escolher PDF", str(ROOT), "PDF (*.pdf);;Todos (*.*)")
        if path:
            self.input_pdf.setText(path)

    def pick_dir_into(self, field: QLineEdit) -> None:
        path = QFileDialog.getExistingDirectory(self, "Escolher pasta", str(ROOT))
        if path:
            field.setText(path)

    def pick_file_into(self, field: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Escolher arquivo", str(ROOT), "Arquivos (*.jsonl *.json *.csv *.pdf);;Todos (*.*)")
        if path:
            field.setText(path)

    def _open_path(self, path: Path) -> None:
        try:
            if path.exists():
                os.startfile(path)  # type: ignore[attr-defined]
            elif path.parent.exists():
                os.startfile(path.parent)  # type: ignore[attr-defined]
            else:
                QMessageBox.warning(self, "Nao encontrado", f"Caminho nao existe:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Erro ao abrir", str(exc))

    def _limit_pages(self) -> int:
        try:
            return max(1, int(self.limit_pages.text().strip() or "6"))
        except ValueError:
            return 6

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
            self.start_page.text().strip() or "1",
            "--limit-pages",
            str(limit_pages),
            "--taxonomy-dir",
            self.taxonomy_dir.text().strip(),
            "--ai-provider",
            self.ai_provider.currentText(),
        ]
        if self.rasterize_pages.isChecked():
            args.append("--rasterize-pages")
        if self.upload_cloudinary.isChecked():
            args.append("--upload-cloudinary")
        if self.extract_ai.isChecked():
            args.append("--extract-ai")
        if self.enrich_ai.isChecked():
            args.append("--enrich-ai")
        provider = self.ai_provider.currentText()
        model = self.openai_model.text().strip() if provider == "openai" else self.gemini_model.text().strip()
        if model:
            args.extend(["--ai-model", model])
        return args

    def run_command(self, args: list[str], on_success: Callable[[], None] | None = None) -> None:
        if self.process and self.process.state() != QProcess.NotRunning:
            QMessageBox.information(self, "Em execucao", "Aguarde o comando atual terminar.")
            return
        self.show_logs()
        self.on_success = on_success
        self.process = QProcess(self)
        self.process.setProcessEnvironment(QProcessEnvironment.systemEnvironment())
        self.process.setWorkingDirectory(str(ROOT))
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_process_output)
        self.process.finished.connect(self._process_finished)
        self.log("Executando: " + " ".join(args))
        self.process.start(args[0], args[1:])

    def _read_process_output(self) -> None:
        if not self.process:
            return
        text = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        for line in text.splitlines():
            self.log(line)

    def _process_finished(self, code: int, _status: QProcess.ExitStatus) -> None:
        self.log(f"Comando finalizado com codigo {code}.")
        if code == 0 and self.on_success:
            self.on_success()
        self.on_success = None

    def quick_extract(self, limit_pages: int) -> None:
        pdf = Path(self.input_pdf.text().strip())
        if not pdf.exists():
            QMessageBox.critical(self, "PDF invalido", f"PDF nao encontrado:\n{pdf}")
            return
        mode = "teste_rapido" if limit_pages else "completo"
        out = self._auto_output_dir(pdf, mode)
        out.mkdir(parents=True, exist_ok=True)
        self.output_dir.setText(str(out))
        self.audit_input.setText(str(out / ("questions_enriched.jsonl" if self.enrich_ai.isChecked() else "questions.jsonl")))
        self.audit_output.setText(str(out / "audit.json"))
        self.last_result_dir = out
        self.status_label.setText(f"Processando em:\n{out}")

        def done() -> None:
            self.status_label.setText(f"Ultimo resultado:\n{out}\nCSV para upload:\n{out / 'questoes_para_banco.csv'}")
            if self.auto_open_output.isChecked():
                self._open_path(out)

        self.run_command(self._extract_command(pdf, out, limit_pages), done)

    def _current_questions_path(self) -> Path:
        out = Path(self.output_dir.text().strip())
        enriched = out / "questions_enriched.jsonl"
        raw = out / "questions.jsonl"
        return enriched if enriched.exists() else raw

    def enrich_current(self) -> None:
        out = Path(self.output_dir.text().strip())
        input_path = self._current_questions_path()
        if not input_path.exists():
            QMessageBox.critical(self, "Sem questions.jsonl", f"Nao encontrei:\n{input_path}")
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
            self.taxonomy_dir.text().strip(),
        ]
        self.run_command(args, lambda: self._open_path(out / "questoes_para_banco.csv"))

    def use_current_audit_paths(self) -> None:
        out = Path(self.output_dir.text().strip())
        self.audit_input.setText(str(self._current_questions_path()))
        self.audit_output.setText(str(out / "audit.json"))
        self.log("Auditoria apontada para o ultimo resultado.")

    def audit_current(self) -> None:
        self.use_current_audit_paths()
        self.audit()

    def audit(self) -> None:
        input_path = Path(self.audit_input.text().strip())
        output_path = self.audit_output.text().strip()
        if not input_path.exists():
            QMessageBox.critical(self, "Entrada ausente", f"Nao encontrei:\n{input_path}\n\nRode uma extracao primeiro.")
            return
        if not output_path:
            output_path = str(input_path.with_name("audit.json"))
            self.audit_output.setText(output_path)
        args = [
            str(self.python),
            "-m",
            "provas_ai",
            "audit",
            "--input",
            str(input_path),
            "--output",
            output_path,
            "--taxonomy-dir",
            self.taxonomy_dir.text().strip(),
        ]
        self.run_command(args)

    def open_csv(self) -> None:
        self._open_path(Path(self.output_dir.text().strip()) / "questoes_para_banco.csv")

    def open_output_dir(self) -> None:
        self._open_path(Path(self.output_dir.text().strip()))

    def values(self) -> dict[str, str]:
        return {
            "AI_PROVIDER": self.ai_provider.currentText(),
            "GEMINI_API_KEY": self.gemini_key.text().strip(),
            "GEMINI_MODEL": self.gemini_model.text().strip() or "gemini-3.1-flash-lite",
            "OPENAI_API_KEY": self.openai_key.text().strip(),
            "OPENAI_MODEL": self.openai_model.text().strip() or "gpt-5.4-nano",
            "CLOUDINARY_CLOUD_NAME": self.cloud_name.text().strip(),
            "CLOUDINARY_API_KEY": self.cloud_key.text().strip(),
            "CLOUDINARY_API_SECRET": self.cloud_secret.text().strip(),
            "CLOUDINARY_FOLDER": self.cloud_folder.text().strip() or "provas-ai",
            "TESSDATA_PREFIX": str(ROOT / "vendor" / "tesseract" / "tessdata"),
        }

    def save_env(self) -> None:
        write_env_file(ENV_PATH, self.values())
        self.log(f".env salvo em {ENV_PATH}")
        QMessageBox.information(self, "Credenciais", ".env salvo. As chaves nao foram impressas no log.")

    def check_secrets(self) -> None:
        self.save_env()
        self.run_command([str(self.python), "-m", "provas_ai", "check-secrets"])

    def open_credentials(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Credenciais")
        form = QFormLayout(dialog)
        provider_combo = QComboBox()
        provider_combo.addItems(["gemini", "auto", "openai"])
        provider_combo.setCurrentText(self.ai_provider.currentText())
        form.addRow("Provedor IA", provider_combo)
        form.addRow("GEMINI_API_KEY", self.gemini_key)
        form.addRow("GEMINI_MODEL", self.gemini_model)
        form.addRow("OPENAI_API_KEY", self.openai_key)
        form.addRow("OPENAI_MODEL", self.openai_model)
        form.addRow("CLOUDINARY_CLOUD_NAME", self.cloud_name)
        form.addRow("CLOUDINARY_API_KEY", self.cloud_key)
        form.addRow("CLOUDINARY_API_SECRET", self.cloud_secret)
        form.addRow("CLOUDINARY_FOLDER", self.cloud_folder)
        row = QHBoxLayout()
        row.addWidget(self._button("Salvar .env", lambda: self._save_credentials_dialog(provider_combo), True))
        row.addWidget(self._button("Checar", lambda: self._check_credentials_dialog(provider_combo)))
        form.addRow(row)
        dialog.resize(760, 360)
        self._show_dialog(dialog)

    def _save_credentials_dialog(self, provider_combo: QComboBox) -> None:
        self.ai_provider.setCurrentText(provider_combo.currentText())
        self.save_env()

    def _check_credentials_dialog(self, provider_combo: QComboBox) -> None:
        self.ai_provider.setCurrentText(provider_combo.currentText())
        self.check_secrets()

    def inventory(self) -> None:
        args = [
            str(self.python),
            "-m",
            "provas_ai",
            "inventory",
            "--root",
            self.inventory_root.text().strip(),
            "--output",
            self.inventory_output.text().strip(),
            "--taxonomy-dir",
            self.taxonomy_dir.text().strip(),
        ]
        self.run_command(args)

    def open_inventory(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Inventario")
        form = QFormLayout(dialog)
        form.addRow("Raiz dos PDFs", self._path_row(self.inventory_root, lambda: self.pick_dir_into(self.inventory_root)))
        form.addRow("CSV de saida", self.inventory_output)
        form.addRow("Taxonomias", self._path_row(self.taxonomy_dir, lambda: self.pick_dir_into(self.taxonomy_dir)))
        row = QHBoxLayout()
        row.addWidget(self._button("Gerar inventario", self.inventory, True))
        row.addWidget(self._button("Abrir CSV", lambda: self._open_path(Path(self.inventory_output.text().strip()))))
        form.addRow(row)
        dialog.resize(780, 240)
        self._show_dialog(dialog)

    def open_audit_window(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Auditoria manual")
        form = QFormLayout(dialog)
        form.addRow("questions.jsonl", self._path_row(self.audit_input, lambda: self.pick_file_into(self.audit_input)))
        form.addRow("audit.json", self.audit_output)
        form.addRow("Taxonomias", self._path_row(self.taxonomy_dir, lambda: self.pick_dir_into(self.taxonomy_dir)))
        row = QHBoxLayout()
        row.addWidget(self._button("Usar ultimo resultado", self.use_current_audit_paths))
        row.addWidget(self._button("Auditar", self.audit, True))
        row.addWidget(self._button("Abrir audit.json", lambda: self._open_path(Path(self.audit_output.text().strip()))))
        form.addRow(row)
        dialog.resize(820, 260)
        self._show_dialog(dialog)

    def _path_row(self, field: QLineEdit, callback: Callable[[], None]) -> QWidget:
        box = QWidget()
        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(field, 1)
        layout.addWidget(self._button("Escolher", callback))
        return box

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.log_window.close()
        super().closeEvent(event)


STYLE = """
QMainWindow, QDialog, QWidget { background: #0B1117; color: #F6F4F0; font-family: Segoe UI; font-size: 10pt; }
QMenuBar, QMenu { background: #F6F4F0; color: #0B1117; }
QFrame#panel, QGroupBox { background: #101923; border: 1px solid #4D3F19; border-radius: 3px; }
QGroupBox { margin-top: 12px; padding: 10px; font-weight: 700; color: #D4AF37; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QLabel#title { color: #D4AF37; font-family: Georgia; font-size: 24px; font-weight: 700; }
QLabel#subtitle { color: #16C6B3; font-weight: 700; }
QLabel#tag { color: #F6F4F0; font-weight: 700; }
QLineEdit, QComboBox, QTextEdit { background: #F6F4F0; color: #0B1117; border: 1px solid #807247; border-radius: 2px; padding: 5px; }
QTextEdit { background: #050A0F; color: #F6F4F0; font-family: Consolas; }
QCheckBox { color: #F6F4F0; spacing: 7px; }
QPushButton { background: #0F2E2D; color: #F6F4F0; border: 0; border-radius: 3px; padding: 7px 12px; font-weight: 700; }
QPushButton:hover { background: #164542; }
QPushButton[accent="true"] { background: #D4AF37; color: #0B1117; }
QPushButton[accent="true"]:hover { background: #E5C45C; }
"""


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = ProvasAiQtApp()
    window.show()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
