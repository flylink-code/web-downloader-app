from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QThreadPool, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.i18n import I18n, Language, save_language
from app.models import DownloadMode, DownloadStatus, DownloadTask
from app.utils import load_browser_cookie_header, normalize_url
from app.version import __version__
from app.workers import DownloadWorker


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.i18n = I18n()
        self.resize(1000, 700)

        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(4)

        self.tasks: dict[str, tuple[DownloadTask, int]] = {}
        self.total = 0
        self.success = 0
        self.failed = 0
        self._loaded_browser_name = ""

        self._build_ui()
        self._retranslate_ui()

    def _build_ui(self) -> None:
        container = QWidget()
        root = QVBoxLayout(container)
        self.setCentralWidget(container)

        top = QHBoxLayout()
        self.url_label = QLabel()
        self.url_input = QLineEdit()
        self.dir_label = QLabel()
        self.dir_input = QLineEdit()
        default_download_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        if default_download_dir:
            self.dir_input.setText(default_download_dir)

        self.browse_btn = QPushButton()
        self.browse_btn.clicked.connect(self._choose_directory)

        self.mode_combo = QComboBox()
        for mode in DownloadMode:
            self.mode_combo.addItem("", mode)

        self.start_btn = QPushButton()
        self.start_btn.clicked.connect(self._start_task)

        top.addWidget(self.url_label)
        top.addWidget(self.url_input, 3)
        top.addWidget(self.dir_label)
        top.addWidget(self.dir_input, 2)
        top.addWidget(self.browse_btn)
        top.addWidget(self.mode_combo)
        top.addWidget(self.start_btn)
        root.addLayout(top)

        cookie_row = QHBoxLayout()
        self.cookie_label = QLabel()
        self.cookie_input = QLineEdit()
        self.load_cookie_btn = QPushButton()
        self.load_cookie_btn.clicked.connect(self._load_browser_cookies)
        self.interactive_fallback_checkbox = QCheckBox()
        self.interactive_fallback_checkbox.setChecked(True)
        cookie_row.addWidget(self.cookie_label)
        cookie_row.addWidget(self.cookie_input)
        cookie_row.addWidget(self.load_cookie_btn)
        cookie_row.addWidget(self.interactive_fallback_checkbox)
        root.addLayout(cookie_row)

        splitter = QSplitter(Qt.Orientation.Vertical)

        self.table = QTableWidget(0, 8)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        splitter.addWidget(self.table)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        splitter.addWidget(self.log)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter)

        self.total_progress = QProgressBar()
        self.total_progress.setRange(0, 100)
        self.total_progress.setValue(0)
        root.addWidget(self.total_progress)

        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        self.status_label = QLabel()
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("", Language.EN.value)
        self.lang_combo.addItem("", Language.ZH.value)
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
        self.version_label = QLabel()
        self.stats_label = QLabel()
        status_bar.addWidget(self.status_label)
        status_bar.addPermanentWidget(self.lang_combo)
        status_bar.addPermanentWidget(self.version_label)
        status_bar.addPermanentWidget(self.stats_label)

    def _retranslate_ui(self) -> None:
        self.setWindowTitle(f"{self.i18n.t('app_title')} v{__version__}")

        self.url_label.setText(self.i18n.t("url"))
        self.url_input.setPlaceholderText(self.i18n.t("url_placeholder"))
        self.dir_label.setText(self.i18n.t("directory"))
        self.dir_input.setPlaceholderText(self.i18n.t("dir_placeholder"))
        self.browse_btn.setText(self.i18n.t("browse"))
        self.start_btn.setText(self.i18n.t("start"))

        for index, mode in enumerate(DownloadMode):
            self.mode_combo.setItemText(index, self.i18n.mode(mode))

        self.cookie_label.setText(self.i18n.t("cookie"))
        self.cookie_input.setPlaceholderText(self.i18n.t("cookie_placeholder"))
        self.load_cookie_btn.setText(self.i18n.t("load_browser_cookies"))
        self.interactive_fallback_checkbox.setText(self.i18n.t("interactive_fallback"))

        self.table.setHorizontalHeaderLabels(
            [
                self.i18n.t("col_task_id"),
                self.i18n.t("col_url"),
                self.i18n.t("col_output_dir"),
                self.i18n.t("col_mode"),
                self.i18n.t("col_status"),
                self.i18n.t("col_progress"),
                self.i18n.t("col_created_at"),
                self.i18n.t("col_error"),
            ]
        )

        self.lang_combo.blockSignals(True)
        lang_index = self.lang_combo.findData(self.i18n.language.value)
        if lang_index >= 0:
            self.lang_combo.setCurrentIndex(lang_index)
        self.lang_combo.setItemText(0, self.i18n.t("lang_en"))
        self.lang_combo.setItemText(1, self.i18n.t("lang_zh"))
        self.lang_combo.blockSignals(False)

        self.version_label.setText(f"v{__version__}")
        self._refresh_status_label()
        self._refresh_stats()
        self._retranslate_table_rows()

    def _language_from_combo(self) -> Language:
        raw = self.lang_combo.currentData()
        if raw == Language.ZH.value:
            return Language.ZH
        return Language.EN

    def _retranslate_table_rows(self) -> None:
        for task, row in self.tasks.values():
            self.table.item(row, 3).setText(self.i18n.mode(task.mode))
            self.table.item(row, 4).setText(self.i18n.status(task.status))

    def _on_language_changed(self, _index: int = -1) -> None:
        language = self._language_from_combo()
        if language == self.i18n.language:
            return

        self.i18n.language = language
        save_language(language)
        self._retranslate_ui()

    def _refresh_status_label(self) -> None:
        if self._loaded_browser_name:
            self.status_label.setText(
                self.i18n.t("loaded_cookies_from", browser=self._loaded_browser_name)
            )
            return

        latest_status = self.i18n.t("status_idle")
        for task, _row in self.tasks.values():
            if task.status == DownloadStatus.RUNNING:
                latest_status = self.i18n.t("status_running")
                break
            if task.status == DownloadStatus.SUCCESS:
                latest_status = self.i18n.t("status_completed")
            elif task.status == DownloadStatus.FAILED:
                latest_status = self.i18n.t("status_failed")
        self.status_label.setText(latest_status)

    def _ask_yes_no(self, title: str, message: str, *, default_yes: bool = True) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(message)
        yes_btn = box.addButton(self.i18n.t("yes"), QMessageBox.ButtonRole.YesRole)
        no_btn = box.addButton(self.i18n.t("no"), QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(yes_btn if default_yes else no_btn)
        box.exec()
        return box.clickedButton() == yes_btn

    def _choose_directory(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, self.i18n.t("choose_directory"))
        if selected:
            self.dir_input.setText(selected)

    def _load_browser_cookies(self) -> None:
        raw_url = self.url_input.text()

        try:
            url = normalize_url(raw_url)
        except ValueError as exc:
            QMessageBox.warning(self, self.i18n.t("url_error"), str(exc))
            return

        try:
            cookie_header, browser_name = load_browser_cookie_header(url)
        except Exception as exc:
            QMessageBox.warning(self, self.i18n.t("cookie_error"), str(exc))
            return

        self.cookie_input.setText(cookie_header)
        self._loaded_browser_name = browser_name
        self._refresh_status_label()

    def _start_task(self) -> None:
        raw_url = self.url_input.text()
        raw_dir = self.dir_input.text().strip()
        raw_cookie = self.cookie_input.text().strip()

        try:
            url = normalize_url(raw_url)
        except ValueError as exc:
            QMessageBox.warning(self, self.i18n.t("url_error"), str(exc))
            return

        if not raw_dir:
            QMessageBox.warning(self, self.i18n.t("directory_error"), self.i18n.t("directory_empty"))
            return

        try:
            Path(raw_dir).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(
                self,
                self.i18n.t("directory_error"),
                self.i18n.t("directory_create_failed", error=str(exc)),
            )
            return

        mode = self.mode_combo.currentData()
        if not isinstance(mode, DownloadMode):
            mode = DownloadMode(str(mode))
        task = DownloadTask(
            url=url,
            output_dir=raw_dir,
            mode=mode,
            cookie_header=raw_cookie,
            interactive_fallback=self.interactive_fallback_checkbox.isChecked(),
        )
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.tasks[task.id] = (task, row)

        values = [
            task.id,
            task.url,
            task.output_dir,
            self.i18n.mode(task.mode),
            self.i18n.status(task.status),
            "0%",
            task.created_at,
            "",
        ]
        for col, value in enumerate(values):
            self.table.setItem(row, col, QTableWidgetItem(value))

        worker = DownloadWorker(task)
        worker.signals.progress_changed.connect(self._on_progress)
        worker.signals.status_changed.connect(self._on_status)
        worker.signals.log_message.connect(self._on_log)
        self.pool.start(worker)

        self.total += 1
        self._loaded_browser_name = ""
        self._refresh_stats()

    def _on_progress(self, task_id: str, progress: int) -> None:
        info = self.tasks.get(task_id)
        if not info:
            return
        task, row = info
        task.progress = progress
        self.table.item(row, 5).setText(f"{progress}%")

        avg = int(sum(t.progress for t, _ in self.tasks.values()) / max(len(self.tasks), 1))
        self.total_progress.setValue(avg)

    def _on_status(self, task_id: str, status: str, error: str) -> None:
        info = self.tasks.get(task_id)
        if not info:
            return
        task, row = info
        task.status = DownloadStatus(status)
        task.error = error

        self.table.item(row, 4).setText(self.i18n.status(task.status))
        self.table.item(row, 7).setText(error)

        if status == DownloadStatus.SUCCESS.value:
            self.success += 1
            self.status_label.setText(self.i18n.t("status_completed"))
            self._prompt_open_download_dir(task)
        elif status == DownloadStatus.FAILED.value:
            self.failed += 1
            self.status_label.setText(self.i18n.t("status_failed"))
        elif status == DownloadStatus.RUNNING.value:
            self.status_label.setText(self.i18n.t("status_running"))

        self._refresh_stats()

    def _on_log(self, task_id: str, message: str) -> None:
        now = datetime.now().strftime("%H:%M:%S")
        self.log.append(f"[{now}] [{task_id}] {message}")

    def _refresh_stats(self) -> None:
        self.stats_label.setText(
            self.i18n.t(
                "stats",
                total=str(self.total),
                success=str(self.success),
                failed=str(self.failed),
            )
        )

    def _prompt_open_download_dir(self, task: DownloadTask) -> None:
        download_dir = Path(task.saved_dir or task.output_dir)
        if not download_dir.exists():
            return

        if self._ask_yes_no(
            self.i18n.t("download_complete"),
            self.i18n.t("download_complete_message", path=str(download_dir)),
        ):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(download_dir.resolve())))
