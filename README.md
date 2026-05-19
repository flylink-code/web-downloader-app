# Webpage Download Tool

Python desktop application for saving webpages locally with a simple GUI.

This repository currently contains one runnable app under [`web_downloader_app`](./web_downloader_app).

Chinese documentation: [`README.zh-CN.md`](./README.zh-CN.md)

## Features

- Download a page as raw HTML only
- Download a page together with common assets
  CSS, JavaScript, images, fonts, media, manifest, icons
- Save rendered HTML for JavaScript-heavy pages through Playwright
- Queue multiple download tasks in the desktop UI
- Show task status, progress, error message, and live logs
- Use the system `Downloads` folder as the default output directory
- Avoid filename collisions by generating `index.html`, `index_1.html`, `index_2.html`, and so on

## Current Behavior

The app is designed as a practical page saver, not a full crawler or site mirroring tool.

What it does well:

- Saves a single page quickly
- Rewrites many asset URLs to local files
- Downloads CSS dependencies and common page resources

Current limitations:

- Internal navigation links are not converted into a full offline multi-page site
- Some websites may still depend on remote APIs, analytics, or dynamic runtime behavior
- Rendered mode currently saves rendered HTML only; it does not build a full rendered offline bundle
- Some sites use anti-bot rules. The downloader now retries the initial HTML through Playwright after an HTTP 403, but that fallback still requires `playwright install chromium` on the machine

## Project Structure

```text
web_downloader_app/
  main.py
  requirements.txt
  app/
    downloader.py
    models.py
    parser.py
    renderer.py
    storage.py
    ui_main.py
    utils.py
    workers.py
```

## Requirements

- Python 3.11+ recommended
- Windows is the primary tested environment in this repo

## Installation

Create and activate a virtual environment if you want an isolated setup, then install dependencies:

```bash
pip install -r web_downloader_app/requirements.txt
```

If you want to use rendered mode, install the Playwright browser runtime:

```bash
playwright install chromium
```

## Run

From the repository root:

```bash
python web_downloader_app/main.py
```

Or from inside `web_downloader_app`:

```bash
python main.py
```

## Build Releases

GitHub Releases for Windows and Linux are built through GitHub Actions.

- Workflow file: [`.github/workflows/release.yml`](./.github/workflows/release.yml)
- Trigger: push a tag such as `v0.1.0`
- Output assets:
  `webpage-downloader-windows-x64.zip`
  `webpage-downloader-linux-x64.tar.gz`

Example:

```bash
git tag v0.1.0
git push origin v0.1.0
```

Notes:

- Linux binaries should be built on Linux, so the workflow handles that in `ubuntu-latest`
- Rendered mode depends on Playwright at runtime; the packaged app does not bundle Chromium itself

## Download Modes

### 1. HTML only

Downloads the response body and saves it as a local HTML file.

### 2. HTML + assets

Downloads the HTML document and common linked resources, then rewrites many references to local paths.

### 3. Rendered HTML

Opens the page with Playwright, waits for `networkidle`, captures `page.content()`, and saves the rendered HTML.

## Authenticated Pages

For sites that require a logged-in session, you can paste a browser `Cookie` request header into the UI.

Example:

```text
z_c0=...; d_c0=...; SESSIONID=...
```

The app reuses that cookie string for both:

- direct `httpx` requests
- Playwright browser fallback

You can also click `Load Browser Cookies` in the UI to import cookies for the current URL from local Edge, Chrome, or Firefox profiles on the machine.

## Output Layout

Typical output structure:

```text
<output-dir>/
  example.com/
    index.html
    assets/
      css/
      js/
      images/
      fonts/
      media/
      other/
```

## Notes

- Asset download failures are logged and skipped so that the task can still complete
- If the first HTML request returns HTTP 403, the app automatically retries through a headless browser and reuses browser cookies for later asset requests
- Some external resources may remain online by design if they are not converted into local files
- Browser rendering is the best way to judge visual correctness; terminal output can misrepresent text encoding

## Development

The original feature target is documented in [`python_web_downloader_spec.md`](./python_web_downloader_spec.md).

The application-level quick start in [`web_downloader_app/README.md`](./web_downloader_app/README.md) is still available, but this root README should be treated as the main project entry.
