  # Focus Master

**Focus Master** is a study lockdown and distraction-blocking desktop app with a web dashboard for **Windows** and **Ubuntu Linux**.

It enforces strict website and application allowlists during study sessions, tracks real study and break/pause hours, and syncs live telemetry with the Focus Master server.

---

## Downloads

### Windows (Windows 10 / 11)
- **Download:** [FocusMaster.exe (Windows)](https://github.com/kiratripathi1011-ui/Focus-Mater/releases/download/v1.0.0/FocusMaster.exe)
- **First-time tip:** If Windows SmartScreen appears, click **More info → Run anyway**.

### Ubuntu Linux (20.04 / 22.04 / 24.04 / 26.04+)
- **Recommended (.deb installer):** [focus-master.deb (Ubuntu Linux)](https://github.com/kiratripathi1011-ui/Focus-Mater/raw/main/downloads/focus-master.deb)
  ```bash
  sudo apt install ./focus-master.deb
  ```
  Then launch **Focus Master** from your Applications menu or run:
  ```bash
  focus-master
  ```
- **Portable Bundle (.tar.gz):** [FocusMaster-Linux.tar.gz](https://github.com/kiratripathi1011-ui/Focus-Mater/raw/main/downloads/FocusMaster-Linux.tar.gz)
  ```bash
  tar -xzf FocusMaster-Linux.tar.gz
  cd FocusMaster-Linux
  ./run.sh
  ```

---

## Website & Server (`app.py`)

The Flask server hosts both the download page (for Windows and Ubuntu Linux) and the focus telemetry API:

- `/` — Homepage with Windows (`.exe`) and Ubuntu Linux (`.deb` / `.tar.gz`) downloads
- `/download/FocusMaster.exe` — Windows executable download
- `/download/focus-master.deb` — Ubuntu `.deb` package download
- `/download/FocusMaster-Linux.tar.gz` — Portable Linux bundle download
- `/api/heartbeat` — Client status and timer sync
- `/api/cooked` — Blocked site logging
- `/privacy` — Privacy Policy

### Run the Website Locally

```bash
pip install -r requirements.txt
python3 app.py
```

---

## Rebuild Ubuntu Packages

```bash
chmod +x build_linux.sh
./build_linux.sh
```

This generates:
- `downloads/focus-master.deb`
- `downloads/FocusMaster-Linux.tar.gz`
