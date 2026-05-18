from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from app.downloader import download_html_only, download_html_with_assets
from app.models import DownloadMode, DownloadStatus, DownloadTask
from app.renderer import download_rendered_html


class WorkerSignals(QObject):
    progress_changed = Signal(str, int)
    status_changed = Signal(str, str, str)
    log_message = Signal(str, str)


class DownloadWorker(QRunnable):
    def __init__(self, task: DownloadTask) -> None:
        super().__init__()
        self.task = task
        self.signals = WorkerSignals()
        self.setAutoDelete(True)

    @Slot()
    def run(self) -> None:
        self.signals.status_changed.emit(self.task.id, DownloadStatus.RUNNING.value, "")

        try:
            if self.task.mode == DownloadMode.HTML_ONLY:
                download_html_only(self.task, self._emit_progress, self._emit_log)
            elif self.task.mode == DownloadMode.HTML_WITH_ASSETS:
                download_html_with_assets(self.task, self._emit_progress, self._emit_log)
            elif self.task.mode == DownloadMode.RENDERED_HTML:
                download_rendered_html(self.task, self._emit_progress, self._emit_log)
            else:
                raise RuntimeError(f"Unsupported mode: {self.task.mode}")

            self.signals.status_changed.emit(
                self.task.id, DownloadStatus.SUCCESS.value, ""
            )
        except Exception as exc:
            self._emit_log(f"Task failed: {exc}")
            self.signals.status_changed.emit(
                self.task.id, DownloadStatus.FAILED.value, str(exc)
            )

    def _emit_progress(self, value: int) -> None:
        self.signals.progress_changed.emit(self.task.id, value)

    def _emit_log(self, message: str) -> None:
        self.signals.log_message.emit(self.task.id, message)
