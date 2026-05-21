from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from uuid import uuid4


class DownloadStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELED = "canceled"


class DownloadMode(str, Enum):
    HTML_ONLY = "html_only"
    HTML_WITH_ASSETS = "html_with_assets"
    RENDERED_HTML = "rendered_html"


@dataclass
class DownloadTask:
    url: str
    output_dir: str
    mode: DownloadMode
    cookie_header: str = ""
    interactive_fallback: bool = True
    id: str = field(default_factory=lambda: str(uuid4())[:8])
    status: DownloadStatus = DownloadStatus.PENDING
    progress: int = 0
    created_at: str = field(
        default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )
    error: str = ""
    saved_dir: str = ""

    def __post_init__(self) -> None:
        self.cookie_header = self.cookie_header.strip()

        if not isinstance(self.mode, DownloadMode):
            self.mode = DownloadMode(self.mode)

        if not isinstance(self.status, DownloadStatus):
            self.status = DownloadStatus(self.status)
