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
- Some anti-bot sites may return HTTP 403 to direct requests. The app now retries the initial HTML with Playwright when that happens.
- For logged-in pages, paste your browser `Cookie` header into the `Cookie` field. The app will reuse it for both HTTP and Playwright requests.
- You can also click `Load Browser Cookies` to auto-import cookies for the current URL from Edge, Chrome, or Firefox.
- If browser cookie import is blocked by Windows/browser protection, keep `Interactive browser fallback` enabled. The app will open a visible browser window so you can close login prompts manually before capture.
- Asset failures are logged and skipped; task can still succeed.
- Existing `index.html` is auto-renamed to `index_1.html`, `index_2.html`, etc.
