import os
import time
from flask import (
    Flask,
    Response,
    jsonify,
    render_template_string,
    request,
    send_file,
    stream_with_context,
)
import requests

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOADS_DIR = os.path.join(BASE_DIR, "downloads")

GITHUB_RELEASE_EXE_URL = (
    "https://github.com/kiratripathi1011-ui/Focus-Mater/releases/download/v1.0.0/FocusMaster.exe"
)
DOWNLOAD_URL = os.environ.get("WINDOWS_DOWNLOAD_URL", GITHUB_RELEASE_EXE_URL)
LINUX_DEB_URL = os.environ.get("LINUX_DEB_DOWNLOAD_URL", "/download/focus-master.deb")
LINUX_TAR_URL = os.environ.get("LINUX_TAR_DOWNLOAD_URL", "/download/FocusMaster-Linux.tar.gz")

GITHUB_RELEASE_DEB_URL = os.environ.get(
    "GITHUB_RELEASE_DEB_URL",
    "https://github.com/kiratripathi1011-ui/Focus-Mater/raw/main/downloads/focus-master.deb",
)
GITHUB_RELEASE_LINUX_TAR_URL = os.environ.get(
    "GITHUB_RELEASE_LINUX_TAR_URL",
    "https://github.com/kiratripathi1011-ui/Focus-Mater/raw/main/downloads/FocusMaster-Linux.tar.gz",
)

users_db = {}


def get_client_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "0.0.0.0"


def ensure_user(ip):
    if ip not in users_db:
        users_db[ip] = {
            "ip": ip,
            "status": "PAUSED",
            "study_seconds": 0,
            "break_seconds": 0,
            "last_seen": time.time(),
            "allowed_sites": ["pw.live", "penpencil.co", "cloudfront.net"],
            "allowed_apps": [
                "chrome.exe",
                "msedge.exe",
                "code.exe",
                "firefox",
                "google-chrome",
                "chrome",
            ],
            "cooked_sites": [],
            "remote_command": None,
        }
    users_db[ip]["last_seen"] = time.time()
    return users_db[ip]


def stream_upstream_binary(upstream_url, filename, mimetype="application/octet-stream"):
    try:
        upstream = requests.get(upstream_url, stream=True, timeout=60)
        upstream.raise_for_status()

        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": mimetype,
        }
        if "Content-Length" in upstream.headers:
            headers["Content-Length"] = upstream.headers["Content-Length"]

        return Response(
            stream_with_context(upstream.iter_content(chunk_size=65536)),
            status=200,
            headers=headers,
        )
    except requests.RequestException as exc:
        return jsonify({"error": "Failed to fetch release binary", "details": str(exc)}), 502


def serve_local_or_upstream(filename, upstream_url="", mimetype="application/octet-stream"):
    local_path = os.path.join(DOWNLOADS_DIR, filename)
    if os.path.isfile(local_path):
        return send_file(
            local_path,
            mimetype=mimetype,
            as_attachment=True,
            download_name=filename,
        )
    if upstream_url:
        return stream_upstream_binary(upstream_url, filename, mimetype=mimetype)
    return jsonify({"error": f"{filename} not found on server"}), 404


@app.route("/download/FocusMaster.exe")
def download_exe():
    return stream_upstream_binary(GITHUB_RELEASE_EXE_URL, "FocusMaster.exe")


@app.route("/download/focus-master.deb")
def download_linux_deb():
    return serve_local_or_upstream(
        "focus-master.deb",
        upstream_url=GITHUB_RELEASE_DEB_URL,
        mimetype="application/vnd.debian.binary-package",
    )


@app.route("/download/FocusMaster-Linux.tar.gz")
def download_linux_tar():
    return serve_local_or_upstream(
        "FocusMaster-Linux.tar.gz",
        upstream_url=GITHUB_RELEASE_LINUX_TAR_URL,
        mimetype="application/gzip",
    )


@app.route("/google088ad576209b6a72.html")
def google_verification():
    return (
        "google-site-verification: google088ad576209b6a72.html",
        200,
        {"Content-Type": "text/html; charset=UTF-8"},
    )


@app.route("/robots.txt")
def robots_txt():
    base_url = request.url_root.rstrip("/")
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/\n"
        f"Sitemap: {base_url}/sitemap.xml\n"
    )
    return Response(content, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    base_url = request.url_root.rstrip("/")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url>\n"
        f"    <loc>{base_url}/</loc>\n"
        "    <priority>1.0</priority>\n"
        "  </url>\n"
        "</urlset>\n"
    )
    return Response(xml, mimetype="application/xml")


@app.route("/api/heartbeat", methods=["POST"])
def heartbeat():
    data = request.get_json(force=True, silent=True) or {}
    ip = data.get("ip") or get_client_ip()
    user = ensure_user(ip)

    if "status" in data:
        user["status"] = data["status"]
    if "study_seconds" in data:
        user["study_seconds"] = max(user["study_seconds"], int(data["study_seconds"]))
    if "break_seconds" in data:
        user["break_seconds"] = max(user["break_seconds"], int(data["break_seconds"]))
    if "allowed_sites" in data and isinstance(data["allowed_sites"], list):
        user["allowed_sites"] = data["allowed_sites"]
    if "allowed_apps" in data and isinstance(data["allowed_apps"], list):
        user["allowed_apps"] = data["allowed_apps"]

    cmd = user.get("remote_command")
    user["remote_command"] = None

    return jsonify(
        {
            "ok": True,
            "ip": ip,
            "command": cmd,
            "allowed_sites": user["allowed_sites"],
            "allowed_apps": user["allowed_apps"],
        }
    )


@app.route("/api/cooked", methods=["POST"])
def report_cooked_site():
    data = request.get_json(force=True, silent=True) or {}
    ip = data.get("ip") or get_client_ip()
    domain = (data.get("domain") or "").strip().lower()
    user = ensure_user(ip)

    if domain:
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        existing = next((x for x in user["cooked_sites"] if x["domain"] == domain), None)
        if existing:
            existing["count"] += 1
            existing["last_time"] = now_str
        else:
            user["cooked_sites"].append({"domain": domain, "count": 1, "last_time": now_str})

    return jsonify({"ok": True})


PRIVACY_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Privacy Policy — Focus Master</title>
  <style>
    body { font-family: Arial, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 32px; line-height: 1.6; }
    .box { max-width: 720px; margin: 0 auto; background: #1e293b; padding: 28px; border-radius: 12px; }
    h1, h2 { color: #38bdf8; }
    a { color: #38bdf8; }
  </style>
</head>
<body>
  <div class="box">
    <h1>Privacy Policy — Focus Master</h1>
    <p><b>Last updated:</b> December 15, 2026</p>
    <p>Focus Master is a study focus and distraction-blocking app for Windows and Ubuntu Linux.</p>
    <h2>1. Information We Collect</h2>
    <ul>
      <li><b>Session &amp; Focus Telemetry:</b> Study time, break time, current state, and allowlists.</li>
      <li><b>Blocked Site Logs:</b> Distracting domains blocked during sessions and attempt counts.</li>
      <li><b>Network Info:</b> IP address used for session sync and focus telemetry.</li>
    </ul>
    <h2>2. How We Use Information</h2>
    <p>Used only to run focus timers, enforce distraction limits, and show live session telemetry.</p>
    <h2>3. Data Sharing</h2>
    <p>We do not sell user data to third parties.</p>
    <h2>4. Contact</h2>
    <p>GitHub: <a href="https://github.com/kiratripathi1011-ui/Focus-Mater">github.com/kiratripathi1011-ui/Focus-Mater</a></p>
    <p><a href="/">← Back to Home</a></p>
  </div>
</body>
</html>
"""


@app.route("/privacy")
def privacy_page():
    return render_template_string(PRIVACY_HTML)


HOME_HTML = f"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="description" content="Focus Master PC — Study lockdown app for Windows and Ubuntu Linux that blocks distracting websites and apps while tracking real study hours." />
  <title>Focus Master — Study Lockdown &amp; Focus Tracker (Windows &amp; Ubuntu Linux)</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      font-family: 'Segoe UI', Ubuntu, Arial, sans-serif;
      background: #0f172a;
      color: #f1f5f9;
      margin: 0;
      padding: 24px 16px;
      display: flex;
      justify-content: center;
      align-items: center;
      min-height: 100vh;
    }}
    .card {{
      background: #1e293b;
      max-width: 780px;
      width: 100%;
      padding: 36px;
      border-radius: 14px;
      box-shadow: 0 20px 40px rgba(0,0,0,0.4);
      text-align: center;
    }}
    h1 {{ color: #38bdf8; margin: 0 0 8px; font-size: 2.1rem; }}
    p.sub {{ color: #94a3b8; margin: 0 0 22px; line-height: 1.5; }}
    .features {{
      text-align: left;
      background: #0f172a;
      padding: 16px 20px;
      border-radius: 10px;
      margin-bottom: 24px;
      font-size: 0.95rem;
      line-height: 1.7;
    }}
    .downloads-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 16px;
      text-align: left;
    }}
    .os-box {{
      background: #0f172a;
      border: 1px solid #334155;
      border-radius: 12px;
      padding: 20px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      transition: border-color 0.2s, box-shadow 0.2s;
    }}
    .os-box.recommended {{
      border-color: #38bdf8;
      box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.35);
    }}
    .os-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 10px;
    }}
    .os-title {{
      font-size: 1.15rem;
      font-weight: 700;
      color: #f8fafc;
    }}
    .badge {{
      display: none;
      background: rgba(56, 189, 248, 0.16);
      color: #38bdf8;
      border: 1px solid rgba(56, 189, 248, 0.4);
      font-size: 0.72rem;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 999px;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }}
    .os-box.recommended .badge {{
      display: inline-block;
    }}
    .os-desc {{
      color: #94a3b8;
      font-size: 0.88rem;
      margin: 0 0 16px;
      line-height: 1.45;
    }}
    .btn {{
      display: block;
      width: 100%;
      text-align: center;
      background: #16a34a;
      color: white;
      text-decoration: none;
      font-weight: 700;
      font-size: 1rem;
      padding: 13px 18px;
      border-radius: 8px;
      transition: background 0.2s;
    }}
    .btn:hover {{ background: #15803d; }}
    .btn-linux {{
      background: #0284c7;
    }}
    .btn-linux:hover {{
      background: #0369a1;
    }}
    .btn-secondary {{
      display: block;
      width: 100%;
      text-align: center;
      margin-top: 8px;
      padding: 9px 14px;
      border-radius: 8px;
      background: #1e293b;
      border: 1px solid #334155;
      color: #cbd5e1;
      text-decoration: none;
      font-size: 0.88rem;
      font-weight: 600;
      transition: background 0.2s, color 0.2s;
    }}
    .btn-secondary:hover {{
      background: #334155;
      color: #ffffff;
    }}
    .note {{
      margin-top: 12px;
      font-size: 0.8rem;
      color: #94a3b8;
      line-height: 1.45;
    }}
    code {{
      background: #1e293b;
      color: #a5f3fc;
      padding: 2px 6px;
      border-radius: 4px;
      font-size: 0.78rem;
    }}
    .links {{
      margin-top: 24px;
      font-size: 0.9rem;
    }}
    .links a {{
      color: #38bdf8;
      text-decoration: none;
      margin: 0 10px;
    }}
  </style>
</head>
<body>
  <div class="card">
    <h1>Focus Master PC</h1>
    <p class="sub">Block distracting sites and apps automatically while tracking your real study hours on Windows and Ubuntu Linux.</p>
    <div class="features">
      ✅ <b>Strict Allowlist Mode:</b> Only approved websites (like pw.live) and study apps stay open.<br/>
      ⏱ <b>Live Stopwatch &amp; Pause:</b> Tracks study hours from 00:00:00 with an urgent-task Pause button.<br/>
      📊 <b>Real-Time Sync:</b> Automatically logs study time, break time, and blocked attempts.<br/>
      🐧 <b>Cross-Platform:</b> Native desktop support for both <b>Windows</b> and <b>Ubuntu Linux</b>.
    </div>

    <div class="downloads-grid">
      <div class="os-box" id="win-card">
        <div>
          <div class="os-header">
            <span class="os-title">🪟 Windows</span>
            <span class="badge">Your OS</span>
          </div>
          <p class="os-desc">Standalone Windows desktop executable (Windows 10 / 11).</p>
        </div>
        <div>
          <a class="btn" href="{DOWNLOAD_URL}">⬇ Download FocusMaster.exe</a>
          <div class="note">
            <b>First-time Windows tip:</b> If SmartScreen appears, click <i>More info → Run anyway</i>.
          </div>
        </div>
      </div>

      <div class="os-box" id="linux-card">
        <div>
          <div class="os-header">
            <span class="os-title">🐧 Ubuntu Linux</span>
            <span class="badge">Your OS</span>
          </div>
          <p class="os-desc">Native GTK3 app for Ubuntu Desktop (20.04 / 22.04 / 24.04 / 26.04+).</p>
        </div>
        <div>
          <a class="btn btn-linux" href="{LINUX_DEB_URL}">⬇ Download focus-master.deb</a>
          <a class="btn-secondary" href="{LINUX_TAR_URL}">⬇ Download Portable (.tar.gz)</a>
          <div class="note">
            <b>Install .deb:</b> <code>sudo apt install ./focus-master.deb</code><br/>
            Then open <b>Focus Master</b> from Applications or run <code>focus-master</code>.
          </div>
        </div>
      </div>
    </div>

    <div class="links">
      <a href="/privacy">Privacy Policy</a>
      <a href="https://github.com/kiratripathi1011-ui/Focus-Mater">GitHub</a>
    </div>
  </div>

  <script>
    (function () {{
      var ua = (navigator.userAgent || "").toLowerCase();
      if (ua.indexOf("linux") !== -1 && ua.indexOf("android") === -1) {{
        document.getElementById("linux-card").classList.add("recommended");
      }} else if (ua.indexOf("win") !== -1) {{
        document.getElementById("win-card").classList.add("recommended");
      }}
    }})();
  </script>
</body>
</html>
"""


@app.route("/")
def home_page():
    return render_template_string(HOME_HTML)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
