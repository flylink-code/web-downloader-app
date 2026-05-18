# Webpage Downloader

A Python desktop app for downloading webpages.

## Features
- HTML only mode
- HTML + assets mode (`css/js/images/fonts/media/other`)
- Rendered HTML mode via Playwright
- Task table with status/progress/error
- Real-time logs
- Background workers (`QThreadPool + QRunnable`)

## Install
```bash
pip install -r requirements.txt
```

## Playwright
```bash
playwright install chromium
```

## Run
```bash
python main.py
```

## FAQ
- Chromium launch fails: run `playwright install chromium`.
- Asset failures are logged and skipped; task can still succeed.
- Existing `index.html` is auto-renamed to `index_1.html`, `index_2.html`, etc.
