import atexit
import json
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlparse

import psutil
import requests

SERVER_URL = os.environ.get("FOCUS_MASTER_SERVER", "http://127.0.0.1:5000")
PROXY_HOST = "127.0.0.1"
PROXY_PORT = 8899

ADMIN_ID = "Kira"
ADMIN_PASS = "Kali"

IS_LINUX = platform.system() == "Linux"
IS_WINDOWS = platform.system() == "Windows"


def get_storage_paths():
    """Return writable config and stats file paths for the current OS."""
    if IS_LINUX:
        cfg_dir = os.path.join(
            os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
            "focus-master",
        )
        data_dir = os.path.join(
            os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")),
            "focus-master",
        )
        os.makedirs(cfg_dir, exist_ok=True)
        os.makedirs(data_dir, exist_ok=True)
        cfg_file = os.path.join(cfg_dir, "focus_master_config.json")
        stats_file = os.path.join(data_dir, "focus_master_stats.json")
        # Migrate legacy CWD config once if present and XDG config doesn't exist yet
        legacy_cfg = os.path.abspath("focus_master_config.json")
        if not os.path.exists(cfg_file) and os.path.exists(legacy_cfg):
            try:
                shutil.copy2(legacy_cfg, cfg_file)
            except Exception:
                pass
        return cfg_file, stats_file
    return "focus_master_config.json", "focus_master_stats.json"


CONFIG_FILE, STATS_FILE = get_storage_paths()

API_SESSION = requests.Session()
API_SESSION.trust_env = False

SYSTEM_SAFE_PROCESSES = {
    # Windows system processes
    "system", "idle", "smss.exe", "csrss.exe", "wininit.exe", "services.exe",
    "lsass.exe", "svchost.exe", "winlogon.exe", "explorer.exe", "dwm.exe",
    "taskhostw.exe", "runtimebroker.exe", "shellexperiencehost.exe",
    "searchhost.exe", "startmenuexperiencehost.exe", "ctfmon.exe",
    "conhost.exe", "python.exe", "pythonw.exe", "windowsterminal.exe",
    # Linux / Ubuntu core & desktop processes (includes 15-char comm names)
    "python", "python3", "systemd", "(sd-pam)", "dbus-daemon", "dbus-broker",
    "gnome-shell", "xorg", "xwayland", "wayland", "mutter", "pulseaudio",
    "pipewire", "pipewire-pulse", "wireplumber", "bash", "zsh", "sh", "dash",
    "fish", "gjs", "dconf-service", "mpris-proxy", "obexd", "bluetoothd",
    "ssh-agent", "gpg-agent", "update-notifier", "bwrap", "flatpak-session",
    "xdg-desktop-por", "xdg-document-po", "xdg-permission-", "xdg-dbus-proxy",
    "gnome-keyring-d", "gnome-session-i", "gnome-session-c", "gnome-session-s",
    "gnome-session-b", "gnome-shell-cal", "gdm-wayland-ses", "gdm-x-session",
    "at-spi-bus-laun", "at-spi2-registr", "ibus-daemon", "ibus-memconf",
    "ibus-extension-", "ibus-portal", "ibus-engine-sim", "gvfsd", "gvfsd-fuse",
    "gvfs-udisks2-vo", "gvfs-afc-volume", "gvfs-gphoto2-vo", "gvfs-mtp-volume",
    "gvfs-goa-volume", "evolution-sourc", "evolution-calen", "evolution-addre",
    "goa-daemon", "goa-identity-se", "localsearch-3", "tracker-miner-f",
    "polkit-gnome-au", "kwin_wayland", "kwin_x11", "plasmashell", "kded5",
    "kded6", "xfwm4", "xfce4-session", "xfce4-panel", "xfdesktop",
    "user-session-he", "user-session-helper",
}

LINUX_SAFE_PREFIXES = (
    "systemd", "dbus-", "pipewire", "wireplumber", "pulseaudio",
    "gnome-", "gsd-", "gdm-", "mutter", "xwayland", "kwin", "plasma",
    "kde", "xfce", "xfwm", "xfdesktop", "mate-", "cinnamon", "lxqt",
    "xdg-", "gvfs", "ibus", "fcitx", "at-spi", "gcr-", "evolution-",
    "goa-", "localsearch", "tracker-", "snapd", "polkit", "ubuntu-",
    "update-", "nm-", "ayatana-", "indicator-", "python3",
)

LINUX_SAFE_EXE_PREFIXES = (
    "/usr/libexec/",
    "/usr/lib/systemd/",
    "/usr/lib/x86_64-linux-gnu/",
    "/usr/lib/aarch64-linux-gnu/",
    "/usr/lib/gnome-",
    "/usr/lib/gvfs/",
    "/usr/lib/ibus/",
    "/usr/lib/xdg-",
    "/usr/lib/evolution",
    "/usr/lib/at-spi",
    "/usr/lib/polkit",
    "/usr/lib/dconf",
    "/usr/lib/bluetooth",
    "/usr/lib/upower",
    "/usr/lib/udisks2",
    "/usr/lib/flatpak",
    "/snap/snapd-desktop-integration/",
    "/usr/sbin/",
    "/sbin/",
    "/lib/",
)

LINUX_APP_ALIASES = {
    "chrome": {"chrome", "google-chrome", "chrome-sandbox", "chrome_crashpad_handler"},
    "google-chrome": {"chrome", "google-chrome", "chrome-sandbox", "chrome_crashpad_handler"},
    "chromium": {"chromium", "chromium-browser", "chrome-sandbox"},
    "firefox": {"firefox", "firefox-bin", "firefox-esr"},
    "brave": {"brave", "brave-browser", "brave-sandbox"},
    "brave-browser": {"brave", "brave-browser", "brave-sandbox"},
    "msedge": {"msedge", "microsoft-edge"},
    "microsoft-edge": {"msedge", "microsoft-edge"},
    "code": {"code", "code-oss", "codium"},
    "libreoffice": {"libreoffice", "soffice.bin", "oosplash"},
    "soffice.bin": {"libreoffice", "soffice.bin", "oosplash"},
}

DEFAULT_CONFIG = {
    "allowed_sites": [
        "pw.live",
        "penpencil.co",
        "cloudfront.net",
        "youtube-nocookie.com",
        "googlevideo.com",
    ],
    "allowed_apps": [
        "chrome.exe",
        "msedge.exe",
        "brave.exe",
        "firefox.exe",
        "firefox",
        "firefox-bin",
        "google-chrome",
        "chrome",
        "chromium",
        "brave",
        "brave-browser",
        "msedge",
        "microsoft-edge",
        "code",
        "code.exe",
        "acrobat.exe",
        "sumatrapdf.exe",
        "notepad.exe",
        "evince",
        "papers",
        "okular",
        "gnome-text-editor",
        "gedit",
        "libreoffice",
        "soffice.bin",
    ],
}


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def expand_allowed_app_names(apps):
    """Normalize allowed app names so Windows/Linux entries match cleanly."""
    expanded = set()
    for raw in apps:
        name = raw.lower().strip()
        if not name:
            continue
        expanded.add(name)
        if name.endswith(".exe"):
            stem = name[:-4]
            expanded.add(stem)
        else:
            stem = name
        if stem in LINUX_APP_ALIASES:
            expanded.update(LINUX_APP_ALIASES[stem])
    return expanded


class LocalEnforcer:
    def __init__(self, on_cooked_callback, on_error_callback=None):
        self.enforcing = False
        self.allowed_sites = []
        self.allowed_apps = set()
        self.expanded_allowed_apps = set()
        self.on_cooked_callback = on_cooked_callback
        self.on_error_callback = on_error_callback
        self.server_socket = None
        self._prev_gnome_proxy_mode = None
        self._server_host = (urlparse(SERVER_URL).hostname or "").lower()

    def set_rules(self, sites, apps):
        self.allowed_sites = [s.lower().strip() for s in sites if s.strip()]
        self.allowed_apps = {a.lower().strip() for a in apps if a.strip()}
        self.expanded_allowed_apps = expand_allowed_app_names(self.allowed_apps)

    def is_site_allowed(self, host: str) -> bool:
        host = host.split(":")[0].lower().strip()
        if not host or host in ("127.0.0.1", "localhost", "::1"):
            return True
        if self._server_host and host == self._server_host:
            return True
        return any(host == d or host.endswith("." + d) for d in self.allowed_sites)

    def _pipe(self, src, dst):
        try:
            while self.enforcing:
                data = src.recv(4096)
                if not data:
                    break
                dst.sendall(data)
        except Exception:
            pass
        finally:
            for sock in (src, dst):
                try:
                    sock.close()
                except Exception:
                    pass

    def _extract_host_port(self, req: bytes):
        lines = req.split(b"\r\n")
        first_line = lines[0].decode("utf-8", errors="ignore")
        parts = first_line.split(" ")
        if len(parts) < 2:
            return None, None, None
        method, target = parts[0], parts[1]
        if method == "CONNECT":
            host, _, port_str = target.partition(":")
            port = int(port_str) if port_str.isdigit() else 443
            return method, host, port

        if target.startswith("http://") or target.startswith("https://"):
            parsed = urlparse(target)
            host = parsed.hostname or ""
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            return method, host, port

        for line in lines[1:]:
            if line.lower().startswith(b"host:"):
                host_val = line.split(b":", 1)[1].decode("utf-8", errors="ignore").strip()
                host, _, port_str = host_val.partition(":")
                port = int(port_str) if port_str.isdigit() else 80
                return method, host, port
        return method, "", 80

    def _handle_client(self, client_sock):
        try:
            req = client_sock.recv(8192)
            if not req:
                client_sock.close()
                return

            method, host, port = self._extract_host_port(req)
            if not method or not host:
                client_sock.close()
                return

            clean_host = host.split(":")[0].lower().strip()
            if not self.is_site_allowed(clean_host):
                if clean_host and self.on_cooked_callback:
                    self.on_cooked_callback(clean_host)
                client_sock.sendall(
                    b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n"
                    b"<h1>Cooked / Blocked Site</h1><p>This website is not allowed during study.</p>"
                )
                client_sock.close()
                return

            remote_sock = socket.create_connection((host, port), timeout=10)
            if method == "CONNECT":
                client_sock.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            else:
                remote_sock.sendall(req)

            threading.Thread(target=self._pipe, args=(client_sock, remote_sock), daemon=True).start()
            threading.Thread(target=self._pipe, args=(remote_sock, client_sock), daemon=True).start()
        except Exception:
            try:
                client_sock.close()
            except Exception:
                pass

    def _proxy_loop(self):
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((PROXY_HOST, PROXY_PORT))
            self.server_socket.listen(120)
            self.server_socket.settimeout(1.0)
        except OSError as exc:
            if self.on_error_callback:
                self.on_error_callback(f"Proxy port {PROXY_PORT} unavailable: {exc}")
            return

        while self.enforcing:
            try:
                client_sock, _ = self.server_socket.accept()
                threading.Thread(target=self._handle_client, args=(client_sock,), daemon=True).start()
            except socket.timeout:
                continue
            except Exception:
                break
        try:
            self.server_socket.close()
        except Exception:
            pass

    def _get_protected_ancestors(self, my_pid):
        protected = {my_pid}
        try:
            proc = psutil.Process(my_pid)
            for _ in range(16):
                parent = proc.parent()
                if not parent or parent.pid <= 1 or parent.pid in protected:
                    break
                protected.add(parent.pid)
                proc = parent
        except Exception:
            pass
        return protected

    def _is_linux_safe_process(self, pname, exe_path):
        if pname in SYSTEM_SAFE_PROCESSES:
            return True
        if any(pname.startswith(prefix) for prefix in LINUX_SAFE_PREFIXES):
            return True
        if exe_path:
            exe_base = os.path.basename(exe_path).lower()
            if exe_base in SYSTEM_SAFE_PROCESSES:
                return True
            if any(exe_base.startswith(prefix) for prefix in LINUX_SAFE_PREFIXES):
                return True
            if exe_path.startswith(LINUX_SAFE_EXE_PREFIXES):
                return True
        return False

    def _is_process_allowed(self, proc, protected_pids):
        pid = proc.info["pid"]
        if pid in protected_pids or pid <= 2:
            return True

        pname = (proc.info["name"] or "").lower()
        exe_path = (proc.info["exe"] or "").lower()
        exe_base = os.path.basename(exe_path).lower() if exe_path else ""

        if not pname:
            return True

        if IS_WINDOWS:
            if pname in SYSTEM_SAFE_PROCESSES or "\\windows\\system32" in exe_path:
                return True
            return pname in self.expanded_allowed_apps

        # Linux safety & app matching
        if self._is_linux_safe_process(pname, exe_path):
            return True

        if pname in self.expanded_allowed_apps or (exe_base and exe_base in self.expanded_allowed_apps):
            return True

        # Allow helper/renderer child processes whose parent is an allowed app (e.g. Firefox/Chrome/Electron)
        try:
            cur = proc
            for _ in range(4):
                parent = cur.parent()
                if not parent or parent.pid <= 1 or parent.pid in protected_pids:
                    break
                parent_name = (parent.name() or "").lower()
                if parent_name in SYSTEM_SAFE_PROCESSES or any(
                    parent_name.startswith(p) for p in ("systemd", "bash", "zsh", "sh", "gnome-shell")
                ):
                    break
                try:
                    parent_exe = os.path.basename(parent.exe() or "").lower()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    parent_exe = ""
                if parent_name in self.expanded_allowed_apps or (
                    parent_exe and parent_exe in self.expanded_allowed_apps
                ):
                    return True
                cur = parent
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            return True

        return False

    def _watchdog_loop(self):
        my_pid = os.getpid()
        protected_pids = self._get_protected_ancestors(my_pid)
        try:
            current_user = psutil.Process(my_pid).username()
        except Exception:
            current_user = None

        while self.enforcing:
            if not self.expanded_allowed_apps:
                time.sleep(1.5)
                continue
            for proc in psutil.process_iter(["pid", "name", "username", "exe"]):
                try:
                    if current_user and proc.info["username"] != current_user:
                        continue
                    if not self._is_process_allowed(proc, protected_pids):
                        proc.kill()
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue
            time.sleep(1.5)

    def set_system_proxy(self, enable: bool):
        if IS_WINDOWS:
            reg = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
            if enable:
                subprocess.run(["reg", "add", reg, "/v", "ProxyEnable", "/t", "REG_DWORD", "/d", "1", "/f"], check=False)
                subprocess.run(["reg", "add", reg, "/v", "ProxyServer", "/t", "REG_SZ", "/d", f"{PROXY_HOST}:{PROXY_PORT}", "/f"], check=False)
            else:
                subprocess.run(["reg", "add", reg, "/v", "ProxyEnable", "/t", "REG_DWORD", "/d", "0", "/f"], check=False)
        elif IS_LINUX:
            gsettings = shutil.which("gsettings")
            if gsettings:
                if enable:
                    if self._prev_gnome_proxy_mode is None:
                        try:
                            out = subprocess.check_output(
                                [gsettings, "get", "org.gnome.system.proxy", "mode"],
                                stderr=subprocess.DEVNULL,
                                text=True,
                            ).strip().strip("'")
                            self._prev_gnome_proxy_mode = out or "none"
                        except Exception:
                            self._prev_gnome_proxy_mode = "none"
                    subprocess.run([gsettings, "set", "org.gnome.system.proxy", "mode", "manual"], check=False)
                    subprocess.run([gsettings, "set", "org.gnome.system.proxy.http", "host", PROXY_HOST], check=False)
                    subprocess.run([gsettings, "set", "org.gnome.system.proxy.http", "port", str(PROXY_PORT)], check=False)
                    subprocess.run([gsettings, "set", "org.gnome.system.proxy.https", "host", PROXY_HOST], check=False)
                    subprocess.run([gsettings, "set", "org.gnome.system.proxy.https", "port", str(PROXY_PORT)], check=False)
                    subprocess.run([gsettings, "set", "org.gnome.system.proxy.ftp", "host", PROXY_HOST], check=False)
                    subprocess.run([gsettings, "set", "org.gnome.system.proxy.ftp", "port", str(PROXY_PORT)], check=False)
                else:
                    restore_mode = self._prev_gnome_proxy_mode or "none"
                    if restore_mode == "manual":
                        restore_mode = "none"
                    subprocess.run([gsettings, "set", "org.gnome.system.proxy", "mode", restore_mode], check=False)
                    self._prev_gnome_proxy_mode = None

            kwrite = shutil.which("kwriteconfig6") or shutil.which("kwriteconfig5")
            if kwrite:
                if enable:
                    subprocess.run([kwrite, "--file", "kioslaverc", "--group", "Proxy Settings", "--key", "ProxyType", "1"], check=False)
                    subprocess.run([kwrite, "--file", "kioslaverc", "--group", "Proxy Settings", "--key", "httpProxy", f"http://{PROXY_HOST} {PROXY_PORT}"], check=False)
                    subprocess.run([kwrite, "--file", "kioslaverc", "--group", "Proxy Settings", "--key", "httpsProxy", f"http://{PROXY_HOST} {PROXY_PORT}"], check=False)
                else:
                    subprocess.run([kwrite, "--file", "kioslaverc", "--group", "Proxy Settings", "--key", "ProxyType", "0"], check=False)

    def start(self):
        if self.enforcing:
            return
        self.enforcing = True
        self.set_system_proxy(True)
        threading.Thread(target=self._proxy_loop, daemon=True).start()
        threading.Thread(target=self._watchdog_loop, daemon=True).start()

    def stop(self):
        if not self.enforcing and self._prev_gnome_proxy_mode is None:
            return
        self.enforcing = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except Exception:
                pass
            self.server_socket = None
        self.set_system_proxy(False)


class FocusMasterController:
    """Shared application state, persistence, enforcement, and sync logic."""

    def __init__(self, role, admin_creds=None, ui_dispatch=None):
        self.role = role  # "USER" or "ADMIN"
        self.admin_creds = admin_creds
        self.ip = get_local_ip()
        self.ui_dispatch = ui_dispatch or (lambda fn, *a: fn(*a))
        self._lock = threading.Lock()

        self.config = self.load_json(CONFIG_FILE, DEFAULT_CONFIG)
        self.stats = self.load_json(
            STATS_FILE,
            {"study_seconds": 0, "break_seconds": 0, "cooked_sites": []},
        )

        # state: "IDLE" | "STUDYING" | "PAUSED"
        self.state = "IDLE"
        self.session_study_secs = 0
        self.session_break_secs = 0
        self.last_error = ""

        self.enforcer = LocalEnforcer(
            on_cooked_callback=self.record_cooked_site,
            on_error_callback=self._on_enforcer_error,
        )
        self.enforcer.set_rules(self.config["allowed_sites"], self.config["allowed_apps"])
        atexit.register(self.enforcer.stop)

        self.on_state_updated = None
        self.on_rules_updated = None

    def load_json(self, path, default):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for k, v in default.items():
                        data.setdefault(k, v)
                    return data
            except Exception:
                pass
        return json.loads(json.dumps(default))

    def save_json(self, path, data):
        try:
            parent = os.path.dirname(path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    @staticmethod
    def fmt_hms(secs):
        h, rem = divmod(int(secs), 3600)
        m, s = divmod(rem, 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

    @staticmethod
    def fmt_hm(secs):
        h, rem = divmod(int(secs), 3600)
        m, _ = divmod(rem, 60)
        return f"{h}h {m}m"

    def _on_enforcer_error(self, msg):
        self.last_error = msg
        if self.on_state_updated:
            self.ui_dispatch(self.on_state_updated)

    def add_site(self, raw_site):
        s = raw_site.strip().lower().replace("https://", "").replace("http://", "").split("/")[0]
        if s and s not in self.config["allowed_sites"]:
            self.config["allowed_sites"].append(s)
            self.save_json(CONFIG_FILE, self.config)
            self.enforcer.set_rules(self.config["allowed_sites"], self.config["allowed_apps"])
            if self.on_rules_updated:
                self.on_rules_updated()
            return True
        return False

    def del_site(self, site):
        if site in self.config["allowed_sites"]:
            self.config["allowed_sites"].remove(site)
            self.save_json(CONFIG_FILE, self.config)
            self.enforcer.set_rules(self.config["allowed_sites"], self.config["allowed_apps"])
            if self.on_rules_updated:
                self.on_rules_updated()

    def add_app(self, raw_app):
        a = raw_app.strip().lower()
        if a and a not in self.config["allowed_apps"]:
            self.config["allowed_apps"].append(a)
            self.save_json(CONFIG_FILE, self.config)
            self.enforcer.set_rules(self.config["allowed_sites"], self.config["allowed_apps"])
            if self.on_rules_updated:
                self.on_rules_updated()
            return True
        return False

    def del_app(self, app_name):
        if app_name in self.config["allowed_apps"]:
            self.config["allowed_apps"].remove(app_name)
            self.save_json(CONFIG_FILE, self.config)
            self.enforcer.set_rules(self.config["allowed_sites"], self.config["allowed_apps"])
            if self.on_rules_updated:
                self.on_rules_updated()

    def record_cooked_site(self, domain):
        with self._lock:
            if domain not in self.stats["cooked_sites"]:
                self.stats["cooked_sites"].append(domain)
                self.save_json(STATS_FILE, self.stats)
        if self.on_state_updated:
            self.ui_dispatch(self.on_state_updated)
        try:
            API_SESSION.post(f"{SERVER_URL}/api/cooked", json={"ip": self.ip, "domain": domain}, timeout=2)
        except Exception:
            pass

    def start_work(self):
        self.last_error = ""
        self.state = "STUDYING"
        self.enforcer.set_rules(self.config["allowed_sites"], self.config["allowed_apps"])
        self.enforcer.start()
        if self.on_state_updated:
            self.on_state_updated()

    def pause_work(self):
        self.state = "PAUSED"
        self.enforcer.stop()
        if self.on_state_updated:
            self.on_state_updated()

    def stop_session(self):
        self.state = "IDLE"
        self.enforcer.stop()
        with self._lock:
            self.save_json(STATS_FILE, self.stats)
        if self.on_state_updated:
            self.on_state_updated()

    def tick(self):
        with self._lock:
            if self.state == "STUDYING":
                self.session_study_secs += 1
                self.stats["study_seconds"] += 1
            elif self.state == "PAUSED":
                self.session_break_secs += 1
                self.stats["break_seconds"] += 1
        if self.on_state_updated:
            self.on_state_updated()

    def start_heartbeat(self):
        threading.Thread(target=self._heartbeat_loop, daemon=True).start()

    def _heartbeat_loop(self):
        while True:
            try:
                with self._lock:
                    study_secs = self.stats["study_seconds"]
                    break_secs = self.stats["break_seconds"]
                res = API_SESSION.post(
                    f"{SERVER_URL}/api/heartbeat",
                    json={
                        "ip": self.ip,
                        "status": self.state,
                        "study_seconds": study_secs,
                        "break_seconds": break_secs,
                        "allowed_sites": self.config["allowed_sites"],
                        "allowed_apps": self.config["allowed_apps"],
                    },
                    timeout=3,
                )
                if res.ok:
                    cmd = res.json().get("command")
                    if cmd == "PAUSE":
                        self.ui_dispatch(self.pause_work)
                    elif cmd == "RESUME":
                        self.ui_dispatch(self.start_work)
            except Exception:
                pass
            time.sleep(3)

    def fetch_admin_users(self):
        if self.role != "ADMIN" or not self.admin_creds:
            return []
        try:
            res = API_SESSION.post(f"{SERVER_URL}/api/admin/users", json=self.admin_creds, timeout=3)
            if res.ok:
                return res.json().get("users", [])
        except Exception:
            pass
        return []

    def send_admin_command(self, target_ip, action):
        if self.role != "ADMIN" or not self.admin_creds:
            return
        try:
            API_SESSION.post(
                f"{SERVER_URL}/api/admin/control",
                json={**self.admin_creds, "ip": target_ip, "action": action},
                timeout=3,
            )
        except Exception:
            pass

    def shutdown(self):
        self.enforcer.stop()
        with self._lock:
            self.save_json(STATS_FILE, self.stats)


def verify_admin_credentials(uid, pwd):
    if uid != ADMIN_ID or pwd != ADMIN_PASS:
        return False
    try:
        r = API_SESSION.post(f"{SERVER_URL}/api/auth/admin", json={"username": uid, "password": pwd}, timeout=2)
        if r.status_code == 401:
            return False
    except Exception:
        pass
    return True


def run_gtk_app():
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    css = b"""
    window, .fm-bg { background-color: #0f172a; color: #f1f5f9; }
    .fm-header { background-color: #1e293b; padding: 12px 16px; }
    .fm-title { color: #38bdf8; font-size: 18px; font-weight: bold; }
    .fm-meta { color: #a5f3fc; font-size: 12px; font-weight: bold; }
    .fm-status-idle { color: #94a3b8; font-size: 15px; font-weight: bold; }
    .fm-status-study { color: #4ade80; font-size: 15px; font-weight: bold; }
    .fm-status-pause { color: #facc15; font-size: 15px; font-weight: bold; }
    .fm-clock { color: #4ade80; font-family: monospace; font-size: 46px; font-weight: bold; }
    .fm-break { color: #facc15; font-family: monospace; font-size: 16px; font-weight: bold; }
    .fm-muted { color: #94a3b8; font-size: 12px; }
    .fm-totals { color: #e2e8f0; font-size: 13px; font-weight: bold; }
    .fm-cooked { color: #f87171; font-size: 12px; }
    .fm-card { background-color: #1e293b; border-radius: 8px; padding: 12px; }
    .fm-card-title-blue { color: #38bdf8; font-weight: bold; font-size: 14px; }
    .fm-card-title-amber { color: #fbbf24; font-weight: bold; font-size: 14px; }
    .fm-list { background-color: #0f172a; color: #ffffff; font-family: monospace; }
    .fm-btn-start { background: #16a34a; color: #ffffff; font-weight: bold; padding: 10px 18px; border-radius: 6px; border: none; }
    .fm-btn-pause { background: #d97706; color: #ffffff; font-weight: bold; padding: 10px 18px; border-radius: 6px; border: none; }
    .fm-btn-stop { background: #dc2626; color: #ffffff; font-weight: bold; padding: 10px 18px; border-radius: 6px; border: none; }
    .fm-btn-add { background: #0284c7; color: #ffffff; font-weight: bold; padding: 6px 12px; border-radius: 4px; border: none; }
    .fm-btn-del { background: #dc2626; color: #ffffff; font-weight: bold; padding: 6px 12px; border-radius: 4px; border: none; }
    notebook header { background-color: #1e293b; }
    notebook tab { padding: 8px 14px; color: #cbd5e1; }
    notebook tab:checked { color: #38bdf8; }
    """
    provider = Gtk.CssProvider()
    provider.load_from_data(css)
    screen = Gdk.Screen.get_default()
    if screen:
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    # Role selection dialog
    role_dlg = Gtk.MessageDialog(
        transient_for=None,
        flags=0,
        message_type=Gtk.MessageType.QUESTION,
        buttons=Gtk.ButtonsType.YES_NO,
        text="Focus Master — Select Mode",
    )
    role_dlg.format_secondary_text(
        "Are you logging in as ADMIN?\n\nClick 'Yes' for Admin (ID: Kira)\nClick 'No' for Normal User"
    )
    resp = role_dlg.run()
    role_dlg.destroy()

    role = "USER"
    admin_creds = None

    if resp == Gtk.ResponseType.YES:
        login_dlg = Gtk.Dialog(title="Admin Login", flags=0)
        login_dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OK, Gtk.ResponseType.OK)
        box = login_dlg.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)

        box.add(Gtk.Label(label="Admin ID:", xalign=0))
        uid_entry = Gtk.Entry()
        uid_entry.set_text("Kira")
        box.add(uid_entry)

        box.add(Gtk.Label(label="Admin Password:", xalign=0))
        pwd_entry = Gtk.Entry()
        pwd_entry.set_visibility(False)
        pwd_entry.set_activates_default(True)
        box.add(pwd_entry)
        login_dlg.set_default_response(Gtk.ResponseType.OK)
        login_dlg.show_all()

        login_resp = login_dlg.run()
        uid = uid_entry.get_text()
        pwd = pwd_entry.get_text()
        login_dlg.destroy()

        if login_resp != Gtk.ResponseType.OK or not verify_admin_credentials(uid, pwd):
            err = Gtk.MessageDialog(
                flags=0,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.OK,
                text="Access Denied",
            )
            err.format_secondary_text("Invalid Admin ID or Password.")
            err.run()
            err.destroy()
            return
        role = "ADMIN"
        admin_creds = {"username": uid, "password": pwd}

    def dispatch_ui(fn, *args):
        GLib.idle_add(lambda: (fn(*args), False)[1])

    ctrl = FocusMasterController(role=role, admin_creds=admin_creds, ui_dispatch=dispatch_ui)

    win = Gtk.Window(title=f"Focus Master ({role}) — IP: {ctrl.ip}")
    win.set_default_size(780, 600)
    win.get_style_context().add_class("fm-bg")

    root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    win.add(root_box)

    header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    header.get_style_context().add_class("fm-header")
    title_lbl = Gtk.Label(label="FOCUS MASTER")
    title_lbl.get_style_context().add_class("fm-title")
    meta_lbl = Gtk.Label(label=f"Role: {role}  |  Your IP: {ctrl.ip}  |  Ubuntu Linux")
    meta_lbl.get_style_context().add_class("fm-meta")
    header.pack_start(title_lbl, False, False, 0)
    header.pack_end(meta_lbl, False, False, 0)
    root_box.pack_start(header, False, False, 0)

    nb = Gtk.Notebook()
    nb.set_border_width(10)
    root_box.pack_start(nb, True, True, 0)

    # Tab 1: Work & Pause
    work_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    work_box.set_border_width(20)
    work_box.get_style_context().add_class("fm-bg")

    status_lbl = Gtk.Label(label="STATUS: IDLE")
    status_lbl.get_style_context().add_class("fm-status-idle")
    work_box.pack_start(status_lbl, False, False, 4)

    study_clock_lbl = Gtk.Label(label="00:00:00")
    study_clock_lbl.get_style_context().add_class("fm-clock")
    work_box.pack_start(study_clock_lbl, False, False, 2)

    sub_lbl = Gtk.Label(label="Study Stopwatch (Starts from 0)")
    sub_lbl.get_style_context().add_class("fm-muted")
    work_box.pack_start(sub_lbl, False, False, 0)

    break_clock_lbl = Gtk.Label(label="Break / Pause Time: 00:00:00")
    break_clock_lbl.get_style_context().add_class("fm-break")
    work_box.pack_start(break_clock_lbl, False, False, 6)

    btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    btn_row.set_halign(Gtk.Align.CENTER)
    btn_start = Gtk.Button(label="▶ START / WORK")
    btn_start.get_style_context().add_class("fm-btn-start")
    btn_start.connect("clicked", lambda *_: ctrl.start_work())
    btn_pause = Gtk.Button(label="⏸ PAUSE (URGENT TASK)")
    btn_pause.get_style_context().add_class("fm-btn-pause")
    btn_pause.connect("clicked", lambda *_: ctrl.pause_work())
    btn_stop = Gtk.Button(label="⏹ STOP & UNLOCK")
    btn_stop.get_style_context().add_class("fm-btn-stop")
    btn_stop.connect("clicked", lambda *_: ctrl.stop_session())
    btn_row.pack_start(btn_start, False, False, 0)
    btn_row.pack_start(btn_pause, False, False, 0)
    btn_row.pack_start(btn_stop, False, False, 0)
    work_box.pack_start(btn_row, False, False, 10)

    totals_lbl = Gtk.Label(label="")
    totals_lbl.get_style_context().add_class("fm-totals")
    work_box.pack_start(totals_lbl, False, False, 6)

    cooked_lbl = Gtk.Label(label="Cooked (Blocked) Sites: None")
    cooked_lbl.set_line_wrap(True)
    cooked_lbl.get_style_context().add_class("fm-cooked")
    work_box.pack_start(cooked_lbl, False, False, 4)

    nb.append_page(work_box, Gtk.Label(label="⏱ Work & Pause"))

    # Tab 2: Sites & Apps
    rules_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    rules_grid.set_border_width(12)
    rules_grid.get_style_context().add_class("fm-bg")

    def build_rule_column(title, title_class, on_add, on_del):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("fm-card")
        lbl = Gtk.Label(label=title, xalign=0)
        lbl.get_style_context().add_class(title_class)
        card.pack_start(lbl, False, False, 0)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        lb = Gtk.ListBox()
        lb.get_style_context().add_class("fm-list")
        scrolled.add(lb)
        card.pack_start(scrolled, True, True, 0)

        entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        entry = Gtk.Entry()
        add_btn = Gtk.Button(label="Add")
        add_btn.get_style_context().add_class("fm-btn-add")
        del_btn = Gtk.Button(label="Del")
        del_btn.get_style_context().add_class("fm-btn-del")
        add_btn.connect("clicked", lambda *_: on_add(entry))
        entry.connect("activate", lambda *_: on_add(entry))
        del_btn.connect("clicked", lambda *_: on_del(lb))
        entry_row.pack_start(entry, True, True, 0)
        entry_row.pack_start(add_btn, False, False, 0)
        entry_row.pack_start(del_btn, False, False, 0)
        card.pack_start(entry_row, False, False, 0)
        return card, lb

    def handle_add_site(entry):
        if ctrl.add_site(entry.get_text()):
            entry.set_text("")

    def handle_del_site(lb):
        row = lb.get_selected_row()
        if row:
            ctrl.del_site(row.get_child().get_text())

    def handle_add_app(entry):
        if ctrl.add_app(entry.get_text()):
            entry.set_text("")

    def handle_del_app(lb):
        row = lb.get_selected_row()
        if row:
            ctrl.del_app(row.get_child().get_text())

    site_card, site_lb = build_rule_column("Allowed Websites", "fm-card-title-blue", handle_add_site, handle_del_site)
    app_card, app_lb = build_rule_column("Allowed Linux / PC Apps", "fm-card-title-amber", handle_add_app, handle_del_app)
    rules_grid.pack_start(site_card, True, True, 0)
    rules_grid.pack_start(app_card, True, True, 0)
    nb.append_page(rules_grid, Gtk.Label(label="🛡 Sites & Apps"))

    # Tab 3: Admin Console (if ADMIN)
    admin_lb = None
    admin_detail_buf = None
    if role == "ADMIN":
        admin_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        admin_box.set_border_width(12)
        admin_box.get_style_context().add_class("fm-bg")

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_ref = Gtk.Button(label="🔄 Refresh Connected Users")
        btn_ref.get_style_context().add_class("fm-btn-add")
        btn_apause = Gtk.Button(label="⏸ Pause Selected IP")
        btn_apause.get_style_context().add_class("fm-btn-pause")
        btn_aresume = Gtk.Button(label="▶ Resume Selected IP")
        btn_aresume.get_style_context().add_class("fm-btn-start")
        bar.pack_start(btn_ref, False, False, 0)
        bar.pack_start(btn_apause, False, False, 0)
        bar.pack_start(btn_aresume, False, False, 0)
        admin_box.pack_start(bar, False, False, 0)

        sc1 = Gtk.ScrolledWindow()
        admin_lb = Gtk.ListBox()
        admin_lb.get_style_context().add_class("fm-list")
        sc1.add(admin_lb)
        admin_box.pack_start(sc1, True, True, 0)

        sc2 = Gtk.ScrolledWindow()
        sc2.set_min_content_height(120)
        detail_tv = Gtk.TextView()
        detail_tv.set_editable(False)
        detail_tv.get_style_context().add_class("fm-list")
        admin_detail_buf = detail_tv.get_buffer()
        sc2.add(detail_tv)
        admin_box.pack_start(sc2, False, False, 0)

        def refresh_admin(*_):
            for child in admin_lb.get_children():
                admin_lb.remove(child)
            details = []
            for u in ctrl.fetch_admin_users():
                line = f"{u['ip']} | {u['status']} | Study: {ctrl.fmt_hm(u['study_seconds'])} | Break: {ctrl.fmt_hm(u['break_seconds'])}"
                lbl = Gtk.Label(label=line, xalign=0)
                admin_lb.add(lbl)
                cooked_list = [f"{c['domain']} (x{c['count']})" for c in u.get("cooked_sites", [])]
                details.append(
                    f"IP {u['ip']} -> Allowed: {', '.join(u.get('allowed_sites', []))} | Cooked: {', '.join(cooked_list) or 'None'}"
                )
            admin_lb.show_all()
            admin_detail_buf.set_text("\n".join(details))

        def send_cmd(action):
            row = admin_lb.get_selected_row()
            if row:
                target_ip = row.get_child().get_text().split("|")[0].strip()
                ctrl.send_admin_command(target_ip, action)
                refresh_admin()

        btn_ref.connect("clicked", refresh_admin)
        btn_apause.connect("clicked", lambda *_: send_cmd("PAUSE"))
        btn_aresume.connect("clicked", lambda *_: send_cmd("RESUME"))
        nb.append_page(admin_box, Gtk.Label(label="👑 Admin Console"))
        refresh_admin()

    def refresh_rules():
        for lb, items in ((site_lb, ctrl.config["allowed_sites"]), (app_lb, ctrl.config["allowed_apps"])):
            for child in lb.get_children():
                lb.remove(child)
            for item in items:
                lbl = Gtk.Label(label=item, xalign=0)
                lbl.set_margin_start(6)
                lbl.set_margin_top(2)
                lbl.set_margin_bottom(2)
                lb.add(lbl)
            lb.show_all()

    def refresh_state():
        ctx = status_lbl.get_style_context()
        for cls in ("fm-status-idle", "fm-status-study", "fm-status-pause"):
            ctx.remove_class(cls)
        if ctrl.state == "STUDYING":
            status_lbl.set_text("STATUS: STUDYING (STRICT LOCK ACTIVE)")
            ctx.add_class("fm-status-study")
        elif ctrl.state == "PAUSED":
            status_lbl.set_text("STATUS: PAUSED (URGENT TASK / BREAK TRACKING)")
            ctx.add_class("fm-status-pause")
        else:
            status_lbl.set_text("STATUS: IDLE (UNLOCKED)")
            ctx.add_class("fm-status-idle")

        study_clock_lbl.set_text(ctrl.fmt_hms(ctrl.session_study_secs))
        break_clock_lbl.set_text(f"Break / Pause Time: {ctrl.fmt_hms(ctrl.session_break_secs)}")
        totals_lbl.set_text(
            f"Total Tracked Study: {ctrl.fmt_hm(ctrl.stats['study_seconds'])}  |  "
            f"Total Break/Pause: {ctrl.fmt_hm(ctrl.stats['break_seconds'])}"
        )
        cooked = ", ".join(ctrl.stats["cooked_sites"]) if ctrl.stats["cooked_sites"] else "None"
        if ctrl.last_error:
            cooked_lbl.set_text(f"Notice: {ctrl.last_error}  |  Cooked Sites: {cooked}")
        else:
            cooked_lbl.set_text(f"Cooked (Blocked) Sites: {cooked}")

    ctrl.on_rules_updated = refresh_rules
    ctrl.on_state_updated = refresh_state
    refresh_rules()
    refresh_state()

    def on_tick():
        ctrl.tick()
        return True

    def on_destroy(*_):
        ctrl.shutdown()
        Gtk.main_quit()

    win.connect("destroy", on_destroy)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: GLib.idle_add(on_destroy))

    ctrl.start_heartbeat()
    GLib.timeout_add(1000, on_tick)
    win.show_all()
    Gtk.main()


def run_tk_app():
    import tkinter as tk
    from tkinter import messagebox, simpledialog, ttk

    ui_font = "Ubuntu" if IS_LINUX else "Segoe UI"
    mono_font = "Ubuntu Mono" if IS_LINUX else "Consolas"

    root = tk.Tk()
    root.withdraw()

    choice = messagebox.askquestion(
        "Focus Master — Select Mode",
        "Are you logging in as ADMIN?\n\nClick 'Yes' for Admin (ID: Kira)\nClick 'No' for Normal User",
    )

    role = "USER"
    admin_creds = None
    if choice == "yes":
        uid = simpledialog.askstring("Admin Login", "Enter Admin ID:", initialvalue="Kira", parent=root)
        pwd = simpledialog.askstring("Admin Login", "Enter Admin Password:", show="*", parent=root)
        if not verify_admin_credentials(uid, pwd):
            messagebox.showerror("Access Denied", "Invalid Admin ID or Password.")
            root.destroy()
            return
        role = "ADMIN"
        admin_creds = {"username": uid, "password": pwd}

    root.deiconify()
    ctrl = FocusMasterController(
        role=role,
        admin_creds=admin_creds,
        ui_dispatch=lambda fn, *a: root.after(0, lambda: fn(*a)),
    )

    root.title(f"Focus Master ({role}) — IP: {ctrl.ip}")
    root.geometry("760x580")
    root.configure(bg="#0f172a")

    top = tk.Frame(root, bg="#1e293b", pady=10, padx=14)
    top.pack(fill=tk.X)
    tk.Label(top, text="FOCUS MASTER", font=(ui_font, 15, "bold"), bg="#1e293b", fg="#38bdf8").pack(side=tk.LEFT)
    tk.Label(top, text=f"Role: {role}  |  Your IP: {ctrl.ip}", font=(ui_font, 10, "bold"), bg="#1e293b", fg="#a5f3fc").pack(side=tk.RIGHT)

    nb = ttk.Notebook(root)
    nb.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    tab_work = tk.Frame(nb, bg="#0f172a")
    tab_rules = tk.Frame(nb, bg="#0f172a")
    nb.add(tab_work, text="⏱ Work & Pause")
    nb.add(tab_rules, text="🛡 Sites & Apps")

    status_lbl = tk.Label(tab_work, text="STATUS: IDLE", font=(ui_font, 13, "bold"), bg="#0f172a", fg="#94a3b8")
    status_lbl.pack(pady=(16, 4))
    study_clock_lbl = tk.Label(tab_work, text="00:00:00", font=(mono_font, 42, "bold"), bg="#0f172a", fg="#4ade80")
    study_clock_lbl.pack(pady=6)
    tk.Label(tab_work, text="Study Stopwatch (Starts from 0)", font=(ui_font, 9), bg="#0f172a", fg="#94a3b8").pack()
    break_clock_lbl = tk.Label(tab_work, text="Break / Pause Time: 00:00:00", font=(mono_font, 14, "bold"), bg="#0f172a", fg="#facc15")
    break_clock_lbl.pack(pady=10)

    btns = tk.Frame(tab_work, bg="#0f172a")
    btns.pack(pady=10)
    tk.Button(btns, text="▶ START / WORK", font=(ui_font, 11, "bold"), bg="#16a34a", fg="white", padx=18, pady=8, borderwidth=0, command=ctrl.start_work).grid(row=0, column=0, padx=6)
    tk.Button(btns, text="⏸ PAUSE (URGENT TASK)", font=(ui_font, 11, "bold"), bg="#d97706", fg="white", padx=18, pady=8, borderwidth=0, command=ctrl.pause_work).grid(row=0, column=1, padx=6)
    tk.Button(btns, text="⏹ STOP & UNLOCK", font=(ui_font, 11, "bold"), bg="#dc2626", fg="white", padx=18, pady=8, borderwidth=0, command=ctrl.stop_session).grid(row=0, column=2, padx=6)

    totals_lbl = tk.Label(tab_work, text="", font=(ui_font, 11, "bold"), bg="#0f172a", fg="#e2e8f0")
    totals_lbl.pack(pady=12)
    cooked_box_lbl = tk.Label(tab_work, text="Cooked (Blocked) Sites: None", font=(ui_font, 10), bg="#0f172a", fg="#f87171", wraplength=700)
    cooked_box_lbl.pack(pady=4)

    cols = tk.Frame(tab_rules, bg="#0f172a")
    cols.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    left = tk.Frame(cols, bg="#1e293b", padx=10, pady=10)
    left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
    tk.Label(left, text="Allowed Websites", font=(ui_font, 11, "bold"), bg="#1e293b", fg="#38bdf8").pack(anchor="w")
    site_lb = tk.Listbox(left, bg="#0f172a", fg="white", font=(mono_font, 10), borderwidth=0)
    site_lb.pack(fill=tk.BOTH, expand=True, pady=6)
    sf = tk.Frame(left, bg="#1e293b")
    sf.pack(fill=tk.X)
    site_entry = tk.Entry(sf)
    site_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
    tk.Button(sf, text="Add", bg="#0284c7", fg="white", borderwidth=0, padx=8, command=lambda: ctrl.add_site(site_entry.get()) and site_entry.delete(0, tk.END)).pack(side=tk.LEFT)
    tk.Button(sf, text="Del", bg="#dc2626", fg="white", borderwidth=0, padx=8, command=lambda: site_lb.curselection() and ctrl.del_site(site_lb.get(site_lb.curselection()[0]))).pack(side=tk.LEFT, padx=(4, 0))

    right = tk.Frame(cols, bg="#1e293b", padx=10, pady=10)
    right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 0))
    tk.Label(right, text="Allowed PC Apps", font=(ui_font, 11, "bold"), bg="#1e293b", fg="#fbbf24").pack(anchor="w")
    app_lb = tk.Listbox(right, bg="#0f172a", fg="white", font=(mono_font, 10), borderwidth=0)
    app_lb.pack(fill=tk.BOTH, expand=True, pady=6)
    af = tk.Frame(right, bg="#1e293b")
    af.pack(fill=tk.X)
    app_entry = tk.Entry(af)
    app_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
    tk.Button(af, text="Add", bg="#0284c7", fg="white", borderwidth=0, padx=8, command=lambda: ctrl.add_app(app_entry.get()) and app_entry.delete(0, tk.END)).pack(side=tk.LEFT)
    tk.Button(af, text="Del", bg="#dc2626", fg="white", borderwidth=0, padx=8, command=lambda: app_lb.curselection() and ctrl.del_app(app_lb.get(app_lb.curselection()[0]))).pack(side=tk.LEFT, padx=(4, 0))

    if role == "ADMIN":
        tab_admin = tk.Frame(nb, bg="#0f172a")
        nb.add(tab_admin, text="👑 Admin Console")
        bar = tk.Frame(tab_admin, bg="#0f172a")
        bar.pack(fill=tk.X, padx=10, pady=8)
        admin_lb = tk.Listbox(tab_admin, bg="#1e293b", fg="#e2e8f0", font=(mono_font, 9), borderwidth=0)
        admin_detail = tk.Text(tab_admin, height=7, bg="#1e293b", fg="#f87171", font=(mono_font, 9), borderwidth=0)

        def refresh_admin():
            admin_lb.delete(0, tk.END)
            admin_detail.delete("1.0", tk.END)
            for u in ctrl.fetch_admin_users():
                admin_lb.insert(tk.END, f"{u['ip']} | {u['status']} | Study: {ctrl.fmt_hm(u['study_seconds'])} | Break: {ctrl.fmt_hm(u['break_seconds'])}")
                cooked_list = [f"{c['domain']} (x{c['count']})" for c in u.get("cooked_sites", [])]
                admin_detail.insert(tk.END, f"IP {u['ip']} -> Allowed: {', '.join(u.get('allowed_sites', []))} | Cooked: {', '.join(cooked_list) or 'None'}\n")

        def admin_cmd(action):
            sel = admin_lb.curselection()
            if sel:
                target_ip = admin_lb.get(sel[0]).split("|")[0].strip()
                ctrl.send_admin_command(target_ip, action)
                refresh_admin()

        tk.Button(bar, text="🔄 Refresh Connected Users", bg="#0284c7", fg="white", borderwidth=0, padx=12, pady=5, command=refresh_admin).pack(side=tk.LEFT)
        tk.Button(bar, text="⏸ Pause Selected IP", bg="#d97706", fg="white", borderwidth=0, padx=12, pady=5, command=lambda: admin_cmd("PAUSE")).pack(side=tk.LEFT, padx=6)
        tk.Button(bar, text="▶ Resume Selected IP", bg="#16a34a", fg="white", borderwidth=0, padx=12, pady=5, command=lambda: admin_cmd("RESUME")).pack(side=tk.LEFT)
        admin_lb.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 6))
        admin_detail.pack(fill=tk.X, padx=10, pady=(0, 10))
        refresh_admin()

    def refresh_lists():
        site_lb.delete(0, tk.END)
        for s in ctrl.config["allowed_sites"]:
            site_lb.insert(tk.END, s)
        app_lb.delete(0, tk.END)
        for a in ctrl.config["allowed_apps"]:
            app_lb.insert(tk.END, a)

    def update_labels():
        if ctrl.state == "STUDYING":
            status_lbl.config(text="STATUS: STUDYING (STRICT LOCK ACTIVE)", fg="#4ade80")
        elif ctrl.state == "PAUSED":
            status_lbl.config(text="STATUS: PAUSED (URGENT TASK / BREAK TRACKING)", fg="#facc15")
        else:
            status_lbl.config(text="STATUS: IDLE (UNLOCKED)", fg="#94a3b8")
        study_clock_lbl.config(text=ctrl.fmt_hms(ctrl.session_study_secs))
        break_clock_lbl.config(text=f"Break / Pause Time: {ctrl.fmt_hms(ctrl.session_break_secs)}")
        totals_lbl.config(
            text=f"Total Tracked Study: {ctrl.fmt_hm(ctrl.stats['study_seconds'])}  |  Total Break/Pause: {ctrl.fmt_hm(ctrl.stats['break_seconds'])}"
        )
        cooked = ", ".join(ctrl.stats["cooked_sites"]) if ctrl.stats["cooked_sites"] else "None"
        cooked_box_lbl.config(text=f"Cooked (Blocked) Sites: {cooked}")

    ctrl.on_rules_updated = refresh_lists
    ctrl.on_state_updated = update_labels
    refresh_lists()
    update_labels()

    def on_close():
        ctrl.shutdown()
        root.destroy()

    def ticker():
        ctrl.tick()
        root.after(1000, ticker)

    root.protocol("WM_DELETE_WINDOW", on_close)
    ctrl.start_heartbeat()
    root.after(1000, ticker)
    root.mainloop()


def prompt_role_and_launch():
    if IS_LINUX and "--tk" not in sys.argv:
        try:
            run_gtk_app()
            return
        except ImportError:
            pass
    run_tk_app()


if __name__ == "__main__":
    prompt_role_and_launch()
