# Desktop Packaging Guide (Electron + React UI)

This project can be packaged as a desktop application, using Electron as the desktop shell and the React UI from `apps/dsa-web` as the interface.

## Architecture Overview

- React UI (Vite build) is served by the local FastAPI service
- Electron automatically starts the backend service on launch, waits for `/api/health` to be ready, then loads the UI
- User configuration file `.env` and database are stored in the same directory as the exe (portable mode)

## Local Development

One-click start (development mode):

```bash
powershell -ExecutionPolicy Bypass -File scripts\run-desktop.ps1
```

Or run manually:

1) Build React UI (output to `static/`)

```bash
cd apps/dsa-web
npm install
npm run build
```

2) Start Electron app (automatically starts backend)

```bash
cd apps/dsa-desktop
npm install
npm run dev
```

On first run, `.env` is automatically copied from `.env.example`.

## Packaging (Windows)

### Prerequisites

- Node.js 18+
- Python 3.10+
- Enable Windows Developer Mode (electron-builder requires creating symbolic links)
  - Settings -> Privacy & Security -> Developer Options -> Developer Mode

### One-Click Package

```bash
powershell -ExecutionPolicy Bypass -File scripts\build-all.ps1
```

This script executes the following steps sequentially:
1. Build React UI
2. Install Python dependencies
3. PyInstaller packages the backend
4. electron-builder packages the desktop application

## GitHub CI Auto-Package and Release

The repository supports automatic desktop builds and uploads to GitHub Releases via GitHub Actions:

- Workflow: `.github/workflows/desktop-release.yml`
- Triggers:
  - Auto-triggered when pushing semantic tags (e.g., `v3.2.12`)
  - Manually triggered from the Actions page with a specified `release_tag`
- Artifacts:
  - Windows installer: `daily-stock-analysis-windows-installer-<tag>.exe`
  - Windows portable: `daily-stock-analysis-windows-noinstall-<tag>.zip`
  - macOS Intel: `daily-stock-analysis-macos-x64-<tag>.dmg`
  - macOS Apple Silicon: `daily-stock-analysis-macos-arm64-<tag>.dmg`

Recommended release process:

1. Merge code to `main`
2. Let the auto-tag workflow generate the version (or manually create a tag)
3. The `desktop-release` workflow automatically builds and attaches both platform installers to the corresponding GitHub Release

### Step-by-Step Packaging

1) Build React UI

```bash
cd apps/dsa-web
npm install
npm run build
```

2) Package Python backend

```bash
pip install pyinstaller
pip install -r requirements.txt
python -m PyInstaller --name stock_analysis --onefile --noconsole --add-data "static;static" --hidden-import=multipart --hidden-import=multipart.multipart main.py
```

Copy the generated exe to `dist/backend/`:

```bash
mkdir dist\backend
copy dist\stock_analysis.exe dist\backend\stock_analysis.exe
```

3) Package Electron desktop application

```bash
cd apps/dsa-desktop
npm install
npm run build
```

Packaged output is located in `apps/dsa-desktop/dist/`.

## Directory Structure

Directory structure after packaging (portable mode):

```
win-unpacked/
  Daily Stock Analysis.exe    <- Double-click to start
  .env                        <- User configuration file (auto-generated on first launch)
  data/
    stock_analysis.db         <- Database
  logs/
    desktop.log               <- Runtime logs
  resources/
    .env.example              <- Configuration template
    backend/
      stock_analysis.exe      <- Backend service
```

## Configuration File Notes

- `.env` is placed in the same directory as the exe
- Automatically copied from `.env.example` on first launch
- Users need to edit `.env` to configure:
  - `GEMINI_API_KEY` or `OPENAI_API_KEY`: Required for AI analysis
  - `STOCK_LIST`: Watchlist (comma-separated)
  - Other optional configurations, refer to `.env.example`

## FAQ

### Shows "Preparing backend..." indefinitely after launch

1. Check `logs/desktop.log` for error messages
2. Confirm `.env` file exists and is configured correctly
3. Confirm ports 8000-8100 are not in use

### Backend startup reports ModuleNotFoundError

PyInstaller missed a module during packaging; add `--hidden-import` in `scripts/build-backend.ps1`.

### UI loads blank

Confirm `static/index.html` exists; if not, rebuild the React UI.

## Distribution to Users

Package the entire `apps/dsa-desktop/dist/win-unpacked/` folder and send it to users. Users only need to:

1. Extract the folder
2. Edit `.env` to configure API Key and stock list
3. Double-click `Daily Stock Analysis.exe` to start
