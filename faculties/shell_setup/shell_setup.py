#!/usr/bin/env python3
import subprocess, os, sys, pathlib, json, hmac, hashlib

SECRET = pathlib.Path("/var/lib/guardian/secret.key").read_bytes()

def verify(msg: dict) -> bool:
    mac = msg.pop("hmac")
    payload = json.dumps(msg, sort_keys=True).encode()
    return hmac.compare_digest(mac, hashlib.sha256(SECRET + payload).hexdigest())

def install_packages():
    pkg_mgr = None
    if pathlib.Path("/etc/debian_version").exists():
        pkg_mgr = ["apt-get", "update"], ["apt-get", "install", "-y"]
    elif pathlib.Path("/etc/redhat-release").exists():
        pkg_mgr = ["dnf", "makecache"], ["dnf", "install", "-y"]
    else:
        return "Unsupported distro"
    subprocess.run(pkg_mgr[0], check=True)
    subprocess.run(pkg_mgr[1] + ["git", "curl", "zsh", "fish", "python3-pip"], check=True)

def write_selector():
    selector = """#!/usr/bin/env bash
echo "Pick your shell:"
options=(bash zsh fish xonsh)
select opt in "${options[@]}"; do
  exec "$opt"
done
"""
    target = pathlib.Path.home() / ".profile"
    with open(target, "a") as f:
        f.write("\n# Guardian shell selector\n" + selector + "\n")
    os.chmod(target, 0o644)

def main():
    line = sys.stdin.readline()
    msg = json.loads(line)
    if not verify(msg):
        print(json.dumps({"error":"bad hmac"}))
        sys.exit(1)
    install_packages()
    write_selector()
    print(json.dumps({"status":"ok"}))

if __name__ == "__main__":
    main()
