from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QThreadPool, Qt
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

from app.models import DownloadMode, DownloadStatus, DownloadTask
from app.utils import load_browser_cookie_header, normalize_url
from app.workers import DownloadWorker


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Webpage Downloader")
        self.resize(1000, 700)

        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(4)

        self.tasks: dict[str, tuple[DownloadTask, int]] = {}
        self.total = 0
        self.success = 0
        self.failed = 0

        self._build_ui()

    def _build_ui(self) -> None:
        container = QWidget()
        root = QVBoxLayout(container)
        self.setCentralWidget(container)

        top = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Enter URL, e.g. https://example.com")
        self.dir_input = QLineEdit()
        self.dir_input.setPlaceholderText("Select output directory")
        default_download_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        if default_download_dir:
            self.dir_input.setText(default_download_dir)

        self.browse_btn = QPushButton("Browse")
        self.browse_btn.clicked.connect(self._choose_directory)

        self.mode_combo = QComboBox()
        for mode in DownloadMode:
            self.mode_combo.addItem(mode.value, mode)

        self.start_btn = QPushButton("Start")
        self.start_btn.clicked.connect(self._start_task)

        top.addWidget(QLabel("URL"))
        top.addWidget(self.url_input, 3)
        top.addWidget(QLabel("Directory"))
        top.addWidget(self.dir_input, 2)
        top.addWidget(self.browse_btn)
        top.addWidget(self.mode_combo)
        top.addWidget(self.start_btn)
        root.addLayout(top)

        cookie_row = QHBoxLayout()
        self.cookie_input = QLineEdit()
        self.cookie_input.setPlaceholderText(
            "Optional Cookie header, e.g. z_c0=...; d_c0=..."
        )
        self.load_cookie_btn = QPushButton("Load Browser Cookies")
        self.load_cookie_btn.clicked.connect(self._load_browser_cookies)
        self.interactive_fallback_checkbox = QCheckBox("Interactive browser fallback")
        self.interactive_fallback_checkbox.setChecked(True)
        cookie_row.addWidget(QLabel("Cookie"))
        cookie_row.addWidget(self.cookie_input)
        cookie_row.addWidget(self.load_cookie_btn)
        cookie_row.addWidget(self.interactive_fallback_checkbox)
        root.addLayout(cookie_row)

        splitter = QSplitter(Qt.Orientation.Vertical)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                "Task ID",
                "URL",
                "Output Dir",
                "Mode",
                "Status",
                "Progress",
                "Created At",
                "Error",
            ]
        )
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
        self.status_label = QLabel("Idle")
        self.stats_label = QLabel("Tasks: 0 | Success: 0 | Failed: 0")
        status_bar.addWidget(self.status_label)
        status_bar.addPermanentWidget(self.stats_label)

    def _choose_directory(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Choose output directory")
        if selected:
            self.dir_input.setText(selected)

    def _load_browser_cookies(self) -> None:
        raw_url = self.url_input.text()

        try:
            url = normalize_url(raw_url)
        except ValueError as exc:
            QMessageBox.warning(self, "URL Error", str(exc))
            return

        try:
            cookie_header, browser_name = load_browser_cookie_header(url)
        except Exception as exc:
            QMessageBox.warning(self, "Cookie Error", str(exc))
            return

        self.cookie_input.setText(cookie_header)
        self.status_label.setText(f"Loaded cookies from {browser_name}")

    def _start_task(self) -> None:
        raw_url = self.url_input.text()
        raw_dir = self.dir_input.text().strip()
        raw_cookie = self.cookie_input.text().strip()

        try:
            url = normalize_url(raw_url)
        except ValueError as exc:
            QMessageBox.warning(self, "URL Error", str(exc))
            return

        if not raw_dir:
            QMessageBox.warning(self, "Directory Error", "Output directory cannot be empty")
            return

        try:
            Path(raw_dir).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, "Directory Error", f"Cannot create directory: {exc}")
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
            task.mode.value,
            task.status.value,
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

        self.table.item(row, 4).setText(status)
        self.table.item(row, 7).setText(error)

        if status == DownloadStatus.SUCCESS.value:
            self.success += 1
            self.status_label.setText("Completed")
        elif status == DownloadStatus.FAILED.value:
            self.failed += 1
            self.status_label.setText("Failed")
        elif status == DownloadStatus.RUNNING.value:
            self.status_label.setText("Running")

        self._refresh_stats()

    def _on_log(self, task_id: str, message: str) -> None:
        now = datetime.now().strftime("%H:%M:%S")
        self.log.append(f"[{now}] [{task_id}] {message}")

    def _refresh_stats(self) -> None:
        self.stats_label.setText(
            f"Tasks: {self.total} | Success: {self.success} | Failed: {self.failed}"
        )
