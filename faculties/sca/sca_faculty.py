#!/usr/bin/env python3
import json, subprocess, hmac, hashlib, os, sys, datetime, pathlib
from pathlib import Path

SECRET = Path("/var/lib/guardian/secret.key").read_bytes()

def verify_hmac(payload: bytes, mac: str) -> bool:
    expected = hmac.new(SECRET, payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, mac)

def run_command(action: dict) -> dict:
    cmd = action["command"]
    cwd = action.get("cwd", ".")
    use_sudo = action.get("sudo", False)
    full_cmd = ["sudo"] + cmd.split() if use_sudo else cmd.split()
    proc = subprocess.run(full_cmd, cwd=cwd, capture_output=True, text=True)
    return {
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "rc": proc.returncode,
    }

def call_llm(action: dict) -> dict:
    import requests
    endpoint = action.get("endpoint", "http://localhost:11434/api/generate")
    model = action.get("model", "gemma:2b")
    payload = {"model": model, "prompt": action["prompt"], "stream": False}
    r = requests.post(endpoint, json=payload, timeout=30)
    r.raise_for_status()
    return {"response": r.json().get("response", "").strip()}

def main():
    line = sys.stdin.readline()
    msg = json.loads(line)
    if not verify_hmac(line.encode(), msg["hmac"]):
        print(json.dumps({"error": "invalid hmac"}))
        sys.exit(1)
    action = msg["action"]
    if action == "run":
        out = run_command(msg["payload"])
    elif action == "llm":
        out = call_llm(msg["payload"])
    else:
        out = {"error": f"unknown action {action}"}
    print(json.dumps(out))

if __name__ == "__main__":
    main()
