#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# -------------------------------------------------
# 1️⃣  Install system packages (Linux only)
# -------------------------------------------------
if [[ "$(uname -s)" == "Linux" ]]; then
    if command -v apt-get >/dev/null; then
        sudo apt-get update && sudo apt-get install -y git curl build-essential python3-pip rustc cargo golang docker.io docker-compose ufw fail2ban auditd htop neofetch tmux
    elif command -v dnf >/dev/null; then
        sudo dnf install -y git curl @development-tools python3-pip rust cargo golang docker docker-compose ufw fail2ban auditd htop neofetch tmux
    elif command -v pacman >/dev/null; then
        sudo pacman -Sy --noconfirm git curl base-devel python-pip rust cargo go docker docker-compose ufw fail2ban auditd htop neofetch tmux
    else
        echo "Unsupported Linux distro – install required packages manually."
        exit 1
    fi
fi

# -------------------------------------------------
# 2️⃣  Build Rust binaries (daemon, cli, tui, web)
# -------------------------------------------------
cargo build --release --workspace
sudo install -m 755 target/release/daemon /usr/local/bin/guardian-daemon
sudo install -m 755 target/release/cli /usr/local/bin/guardianctl
sudo install -m 755 target/release/tui /usr/local/bin/guardian-tui
sudo install -m 755 target/release/web /usr/local/bin/guardian-web

# -------------------------------------------------
# 3️⃣  Install Python faculties
# -------------------------------------------------
sudo mkdir -p /opt/sca /opt/shell_setup /opt/vscode_bridge /opt/scribe
sudo cp faculties/sca/sca_faculty.py /opt/sca/sca_faculty.py
sudo cp faculties/shell_setup/shell_setup.py /opt/shell_setup/shell_setup.py
sudo cp faculties/vscode_bridge/bridge.py /opt/vscode_bridge/bridge.py
sudo cp faculties/scribe/scribe_faculty.py /opt/scribe/scribe_faculty.py
sudo chmod +x /opt/sca/sca_faculty.py /opt/shell_setup/shell_setup.py /opt/vscode_bridge/bridge.py /opt/scribe/scribe_faculty.py

# -------------------------------------------------
# 4️⃣  Install systemd units
# -------------------------------------------------
sudo cp guardian.service /etc/systemd/system/guardian.service
sudo systemctl daemon-reload
sudo systemctl enable --now guardian.service

# -------------------------------------------------
# 5️⃣  Deploy faculty manifests (they are already in /etc/guardian.d)
# -------------------------------------------------
sudo mkdir -p /etc/guardian.d/charm-store
sudo cp faculties/*/manifest.yaml /etc/guardian.d/charm-store/
sudo systemctl restart guardian.service

# -------------------------------------------------
# 6️⃣  Generate HMAC secret (used by all faculties)
# -------------------------------------------------
sudo mkdir -p /var/lib/guardian
sudo dd if=/dev/urandom of=/var/lib/guardian/secret.key bs=32 count=1
sudo chmod 600 /var/lib/guardian/secret.key

# -------------------------------------------------
# 7️⃣  Final banner
# -------------------------------------------------
cat <<'EOF'
====================================================================
✅  Guardian Workstation is now installed and running.
🧭  Use the CLI:   guardianctl list
🖥️  Launch the TUI: guardian-tui   (press q to quit)
🌐  Open the web UI: http://localhost:8080
====================================================================
EOF
