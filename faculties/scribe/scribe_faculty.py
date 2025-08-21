#!/usr/bin/env python3
import os, sys, json, subprocess, pathlib, hmac, hashlib, datetime
from pathlib import Path

SECRET = Path("/var/lib/guardian/secret.key").read_bytes()

def verify(msg: dict) -> bool:
    mac = msg.pop("hmac")
    payload = json.dumps(msg, sort_keys=True).encode()
    return hmac.compare_digest(mac, hashlib.sha256(SECRET + payload).hexdigest())

def run_cmd(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)

def lint(target):
    return run_cmd(["ruff", "check", "--fix", target], cwd=".")

def type_check(target):
    return run_cmd(["mypy", target], cwd=".")

def test(target):
    return run_cmd(["pytest", target, "-v"], cwd=".")

def ai_review(file_path):
    import requests
    prompt = f"Review this Python file for bugs, security issues and style problems:\n{Path(file_path).read_text()}"
    r = requests.post("http://localhost:11434/api/generate",
                      json={"model":"gemma:2b","prompt":prompt,"stream":False},
                      timeout=30)
    r.raise_for_status()
    return r.json().get("response","")

def main():
    line = sys.stdin.readline()
    msg = json.loads(line)
    if not verify(msg):
        print(json.dumps({"error":"bad hmac"}))
        sys.exit(1)
    src = msg["source"]
    tgt = msg["target"]
    # 1️⃣ lint
    lint_res = lint(tgt)
    # 2️⃣ type‑check
    type_res = type_check(tgt)
    # 3️⃣ tests
    test_res = test(tgt)
    # 4️⃣ AI review
    review = ai_review(tgt)
    # 5️⃣ optional commit
    commit_msg = f"chore: automated scribe run {datetime.datetime.utcnow().isoformat()}"

    if msg.get("commit", False):
        subprocess.run(["git", "add", tgt])
        subprocess.run(["git", "commit", "-m", commit_msg])

    result = {
        "lint": {"rc": lint_res.returncode, "out": lint_res.stdout, "err": lint_res.stderr},
        "type": {"rc": type_res.returncode, "out": type_res.stdout, "err": type_res.stderr},
        "test": {"rc": test_res.returncode, "out": test_res.stdout, "err": test_res.stderr},
        "review": review,
    }
    print(json.dumps(result))

if __name__ == "__main__":
    main()
