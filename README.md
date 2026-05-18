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

## Download Modes

### 1. HTML only

Downloads the response body and saves it as a local HTML file.

### 2. HTML + assets

Downloads the HTML document and common linked resources, then rewrites many references to local paths.

### 3. Rendered HTML

Opens the page with Playwright, waits for `networkidle`, captures `page.content()`, and saves the rendered HTML.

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
- Some external resources may remain online by design if they are not converted into local files
- Browser rendering is the best way to judge visual correctness; terminal output can misrepresent text encoding

## Development

The original feature target is documented in [`python_web_downloader_spec.md`](./python_web_downloader_spec.md).

The application-level quick start in [`web_downloader_app/README.md`](./web_downloader_app/README.md) is still available, but this root README should be treated as the main project entry.
