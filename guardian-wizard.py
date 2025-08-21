#!/usr/bin/env python3
"""
Guardian‑Workstation Setup Wizard

Three front‑ends are provided:
  * CLI  – simple question/answer flow
  * TUI  – curses‑style menu (rich + prompt_toolkit)
  * WEB  – tiny FastAPI UI (runs on localhost:8001)

All front‑ends call the same core functions that:
  1️⃣  Create / clone the repository
  2️⃣  Ask for secrets (GitHub PAT, Tail‑Scale auth‑key, optional GPG passphrase)
  3️⃣  Store the secrets in the OS keyring (secret‑tool on Linux, security on macOS)
  4️⃣  Download the signed release tarball, verify the GPG signature
  5️⃣  Install binaries, systemd unit files and enable them
  6️⃣  Deploy the configuration file (`/etc/guardian.d/guardian.yaml`)
  7️⃣  Run `guardian apply` once to bring the system to the desired state
"""

import os
import sys
import subprocess
import shutil
import json
import getpass
import pathlib
import platform
from typing import Tuple

# ----------------------------------------------------------------------
# Helper utilities (shared by all front‑ends)
# ----------------------------------------------------------------------
HOME = pathlib.Path.home()
REPO_URL = "https://github.com/mrpongalfer/guardian-workstation.git"
RELEASE_BASE = "https://github.com/mrpongalfer/guardian-workstation/releases/latest/download"

def run_cmd(cmd: list[str], check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    """Run a command, print it for debugging, raise on error if check=True."""
    print(f"▶️  {' '.join(cmd)}")
    return subprocess.run(
        cmd,
        check=check,
        capture_output=capture,
        text=True,
    )

def ask_secret(prompt: str) -> str:
    """Prompt for a secret without echo."""
    return getpass.getpass(prompt + ": ")

def ask_value(prompt: str, default: str = "") -> str:
    """Prompt for a normal value (shows default)."""
    resp = input(f"{prompt} [{default}]: ").strip()
    return resp if resp else default

def store_secret_linux(key: str, value: str) -> None:
    """Store a secret in libsecret via `secret-tool`."""
    subprocess.run(
        ["secret-tool", "store", "guardian", key],
        input=value.encode(),
        check=True,
    )

def store_secret_macos(key: str, value: str) -> None:
    """Store a secret in the macOS keychain via `security`."""
    subprocess.run(
        ["security", "add-generic-password", "-a", os.getlogin(),
         "-s", f"guardian-{key}", "-w", value],
        check=True,
    )

def store_secret(key: str, value: str) -> None:
    if shutil.which("secret-tool"):
        store_secret_linux(key, value)
    elif shutil.which("security"):
        store_secret_macos(key, value)
    else:
        # Fallback – plain file (warn the user)
        warn_dir = pathlib.Path("/etc/guardian/secret")
        warn_dir.mkdir(parents=True, exist_ok=True)
        (warn_dir / key).write_text(value + "\n", encoding="utf-8")
        os.chmod(warn_dir / key, 0o600)
        print(f"⚠️  No OS keyring found – stored secret in {warn_dir / key} (chmod 600)")

def detect_os_arch() -> Tuple[str, str]:
    """Return (os, arch) strings used in the release filenames."""
    os_name = "linux" if sys.platform.startswith("linux") else "darwin"
    arch_raw = platform.machine()
    if arch_raw in ("x86_64", "amd64"):
        arch = "amd64"
    elif arch_raw in ("aarch64", "arm64"):
        arch = "arm64"
    else:
        raise RuntimeError(f"Unsupported architecture: {arch_raw}")
    return os_name, arch

def download_and_verify(os_name: str, arch: str) -> pathlib.Path:
    """Download the signed tarball, verify with the embedded public key, and extract."""
    tmp = pathlib.Path("/tmp/guardian-wizard")
    tmp.mkdir(parents=True, exist_ok=True)

    tarball = tmp / f"guardian-{os_name}-{arch}.tar.gz"
    sigfile = tmp / f"{tarball.name}.sig"

    print("⬇️  Downloading release tarball …")
    run_cmd(["curl", "-fsSL", f"{RELEASE_BASE}/guardian-{os_name}-{arch}.tar.gz", "-o", str(tarball)])
    run_cmd(["curl", "-fsSL", f"{RELEASE_BASE}/guardian-{os_name}-{arch}.tar.gz.sig", "-o", str(sigfile)])

    # Import the public key that ships with the repo (hard‑coded for demo)
    pubkey = tmp / "guardian.pub"
    pubkey.write_text("""-----BEGIN PGP PUBLIC KEY BLOCK-----
... (insert the project's public key here) ...
-----END PGP PUBLIC KEY BLOCK-----""")
    run_cmd(["gpg", "--import", str(pubkey)])

    print("🔐  Verifying signature …")
    run_cmd(["gpg", "--verify", str(sigfile), str(tarball)])

    # Extract to /usr/local/bin
    print("📦  Extracting binaries …")
    run_cmd(["sudo", "tar", "-xzf", str(tarball), "-C", "/usr/local/bin"])
    run_cmd(["sudo", "chmod", "+x", "/usr/local/bin/guardian",
                               "/usr/local/bin/guardianctl",
                               "/usr/local/bin/guardian_tui",
                               "/usr/local/bin/guardian_web"])
    return pathlib.Path("/usr/local/bin")

def install_faculties(bin_dir: pathlib.Path) -> None:
    """Copy faculty python scripts into /usr/local/bin and make them executable."""
    faculty_src = pathlib.Path(__file__).parent.parent / "faculties"
    for faculty in ("sca", "shell_setup", "vscode_bridge", "scribe"):
        src = faculty_src / faculty / f"{faculty}_faculty.py"
        dst = bin_dir / f"{faculty}_faculty"
        run_cmd(["sudo", "cp", str(src), str(dst)])
        run_cmd(["sudo", "chmod", "+x", str(dst)])

def install_systemd_units() -> None:
    """Copy the pre‑written unit files into /etc/systemd/system and enable them."""
    unit_src = pathlib.Path(__file__).parent.parent / "systemd"
    for unit in ("guardian.service", "sca.service", "shell_setup.service",
                 "vscode_bridge.service", "scribe.service"):
        src = unit_src / unit
        dst = pathlib.Path("/etc/systemd/system") / unit
        run_cmd(["sudo", "cp", str(src), str(dst)])
    run_cmd(["sudo", "systemctl", "daemon-reload"])
    # Enable and start everything
    for svc in ("guardian", "sca", "shell_setup", "vscode_bridge", "scribe"):
        run_cmd(["sudo", "systemctl", "enable", "--now", f"{svc}.service"])

def deploy_config() -> None:
    """Copy the default guardian.yaml into /etc/guardian.d/."""
    conf_src = pathlib.Path(__file__).parent.parent / "etc" / "guardian.d" / "guardian.yaml"
    conf_dst_dir = pathlib.Path("/etc/guardian.d")
    run_cmd(["sudo", "mkdir", "-p", str(conf_dst_dir)])
    run_cmd(["sudo", "cp", str(conf_src), str(conf_dst_dir / "guardian.yaml")])
    run_cmd(["sudo", "chmod", "600", str(conf_dst_dir / "guardian.yaml")])

def final_apply() -> None:
    """Run `guardian apply` once to bring the system to the desired state."""
    run_cmd(["sudo", "guardian", "apply"])

# ----------------------------------------------------------------------
# Front‑end implementations
# ----------------------------------------------------------------------
def cli_wizard() -> None:
    """Simple linear CLI wizard (questions & answers)."""
    print("\n=== Guardian‑Workstation CLI Wizard ===\n")

    # 1️⃣  GitHub token
    gh_token = ask_secret("Enter a GitHub Personal Access Token (repo, workflow, read:org)")

    # 2️⃣  Tail‑Scale auth‑key
    ts_key = ask_secret("Enter a Tail‑Scale auth‑key (create one at https://login.tailscale.com/admin/authkeys)")

    # 3️⃣  Optional GPG passphrase (press Enter to skip)
    gpg_pass = ask_secret("Optional: GPG signing key passphrase (leave blank if you don’t have one)")

    # Store secrets securely
    store_secret("github-token", gh_token)
    store_secret("tailscale-authkey", ts_key)
    if gpg_pass:
        store_secret("gpg-passphrase", gpg_pass)

    # 4️⃣  Detect OS/arch and download binaries
    os_name, arch = detect_os_arch()
    download_and_verify(os_name, arch)

    # 5️⃣  Install faculties & systemd units
    install_faculties(pathlib.Path("/usr/local/bin"))
    install_systemd_units()

    # 6️⃣  Deploy the declarative config
    deploy_config()

    # 7️⃣  Final reconciliation
    final_apply()

    print("\n✅  All done!  You can now use any of the following:")
    print("   • guardianctl  – CLI wizard / management")
    print("   • guardian_tui – full‑screen TUI dashboard")
    print("   • guardian_web – web UI at http://localhost:8080")
    print("\nHappy hacking! 🚀\n")

# ----------------------------------------------------------------------
# TUI (rich + prompt_toolkit)
# ----------------------------------------------------------------------
def tui_wizard() -> None:
    """Menu‑driven TUI using rich + prompt_toolkit."""
    try:
        from rich.console import Console
        from rich.panel import Panel
        from rich.table import Table
        from prompt_toolkit import prompt
    except ImportError:
        print("📦  Installing TUI dependencies …")
        run_cmd([sys.executable, "-m", "pip", "install", "rich", "prompt_toolkit"], check=True)
        from rich.console import Console
        from rich.panel import Panel
        from rich.table import Table
        from prompt_toolkit import prompt

    console = Console()
    while True:
        console.clear()
        console.print(Panel("[bold cyan]Guardian‑Workstation TUI Wizard[/bold cyan]\nSelect an action:", expand=False))

        table = Table(show_header=False, box=None)
        table.add_row("[1]  Run full installation")
        table.add_row("[2]  Show current status (systemd)")
        table.add_row("[3]  Open web UI")
        table.add_row("[4]  Exit")
        console.print(table)

        choice = prompt("Your choice: ").strip()
        if choice == "1":
            console.print("\n🛠️  Running full installation …\n")
            # Re‑use the same logic as the CLI wizard
            # (We just call the same functions; the only difference is the input method)
            gh_token = prompt("GitHub PAT (hidden): ", is_password=True)
            ts_key = prompt("Tail‑Scale auth‑key (hidden): ", is_password=True)
            gpg_pass = prompt("GPG passphrase (hidden, optional): ", is_password=True)

            store_secret("github-token", gh_token)
            store_secret("tailscale-authkey", ts_key)
            if gpg_pass:
                store_secret("gpg-passphrase", gpg_pass)

            os_name, arch = detect_os_arch()
            download_and_verify(os_name, arch)
            install_faculties(pathlib.Path("/usr/local/bin"))
            install_systemd_units()
            deploy_config()
            final_apply()

            console.print("\n✅  Installation finished!  Press ENTER to continue …")
            prompt("")
        elif choice == "2":
            console.print("\n📊  Systemd status …\n")
            subprocess.run(["systemctl", "status", "guardian.service"], check=False)
            subprocess.run(["systemctl", "status", "sca.service"], check=False)
            subprocess.run(["systemctl", "status", "shell_setup.service"], check=False)
            subprocess.run(["systemctl", "status", "vscode_bridge.service"], check=False)
            subprocess.run(["systemctl", "status", "scribe.service"], check=False)
            input("\nPress ENTER to return to the menu …")
        elif choice == "3":
            console.print("\n🌐  Opening web UI at http://localhost:8080 …")
            if shutil.which("xdg-open"):
                run_cmd(["xdg-open", "http://localhost:8080"], check=False)
            elif shutil.which("open"):
                run_cmd(["open", "http://localhost:8080"], check=False)
            else:
                console.print("⚠️  No known URL opener – open the link manually.")
            input("\nPress ENTER to return to the menu …")
        elif choice == "4":
            console.print("\n👋  Bye!")
            break
        else:
            console.print("\n❓  Invalid choice – try again.")
            input("Press ENTER …")

# ----------------------------------------------------------------------
# Web UI (FastAPI + HTMX – one‑page wizard)
# ----------------------------------------------------------------------
def web_wizard() -> None:
    """Start a tiny FastAPI server on localhost:8001 that shows a web wizard."""
    try:
        from fastapi import FastAPI, Request, Form
        from fastapi.responses import HTMLResponse, RedirectResponse
        from fastapi.staticfiles import StaticFiles
        import uvicorn
    except ImportError:
        print("📦  Installing web‑wizard dependencies …")
        run_cmd([sys.executable, "-m", "pip", "install", "fastapi", "uvicorn", "htmx"], check=True)
        from fastapi import FastAPI, Request, Form
        from fastapi.responses import HTMLResponse, RedirectResponse
        from fastapi.staticfiles import StaticFiles
        import uvicorn

    app = FastAPI()
    static_dir = pathlib.Path(__file__).parent.parent / "wizard" / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def index():
        html = f"""
        <!doctype html>
        <html lang="en">
        <head>
          <meta charset="utf-8">
          <title>Guardian‑Workstation Web Wizard</title>
          <script src="https://unpkg.com/htmx.org@1.9.9"></script>
          <link rel="stylesheet" href="/static/style.css">
        </head>
        <body>
          <h1>Guardian‑Workstation Setup Wizard</h1>
          <form hx-post="/install" hx-target="#msg" hx-swap="innerHTML">
            <label>GitHub PAT (repo, workflow, read:org):
              <input type="password" name="gh_token" required>
            </label><br>
            <label>Tail‑Scale auth‑key:
              <input type="password" name="ts_key" required>
            </label><br>
            <label>GPG passphrase (optional):
              <input type="password" name="gpg_pass">
            </label><br>
            <button type="submit">Start Installation</button>
          </form>
          <div id="msg" style="margin-top:1rem;"></div>
        </body>
        </html>
        """
        return HTMLResponse(html)

    @app.post("/install")
    async def install(gh_token: str = Form(...), ts_key: str = Form(...), gpg_pass: str = Form("")):
        # Store secrets
        store_secret("github-token", gh_token)
        store_secret("tailscale-authkey", ts_key)
        if gpg_pass:
            store_secret("gpg-passphrase", gpg_pass)

        # Run the core steps (blocking – fine for a one‑off wizard)
        os_name, arch = detect_os_arch()
        download_and_verify(os_name, arch)
        install_faculties(pathlib.Path("/usr/local/bin"))
        install_systemd_units()
        deploy_config()
        final_apply()

        return """
        <div style="color:green;">
          ✅  Installation complete!<br>
          You can now open the web UI at <a href="http://localhost:8080" target="_blank">http://localhost:8080</a> or use the CLI/TUI.
        </div>
        """

    print("🚀  Starting web wizard on http://127.0.0.1:8001 …")
    uvicorn.run(app, host="127.0.0.1", port=8001)

# ----------------------------------------------------------------------
# Main entry point – choose which front‑end you want
# ----------------------------------------------------------------------
def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in ("cli", "tui", "web"):
        print("Usage: guardian-wizard.py [cli|tui|web]")
        sys.exit(1)

    mode = sys.argv[1]
    if mode == "cli":
        cli_wizard()
    elif mode == "tui":
        tui_wizard()
    elif mode == "web":
        web_wizard()

if __name__ == "__main__":
    main()
