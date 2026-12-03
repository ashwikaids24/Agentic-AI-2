import os
import subprocess
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
host = "127.0.0.1"
port = int(os.getenv("A2A_PORT", "8100"))
policy_url = "http://{}:{}".format(host, port)
os.environ.setdefault("A2A_POLICY_REVIEWER_URL", policy_url)
os.environ.setdefault("A2A_PUBLIC_URL", policy_url)
service = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "a2a_server:app", "--host", host, "--port", str(port)],
    cwd=str(ROOT),
)
try:
    for _ in range(40):
        if service.poll() is not None:
            raise RuntimeError("The A2A policy reviewer exited before starting.")
        try:
            response = requests.get(policy_url + "/.well-known/agent-card.json", timeout=1)
            if response.ok:
                break
        except requests.RequestException:
            pass
        time.sleep(0.25)
    else:
        raise RuntimeError("The A2A policy reviewer did not become ready.")
    subprocess.run(
        [
            sys.executable, "-m", "streamlit", "run", "app.py",
            "--server.headless=true",
            "--server.port=8501",
            "--browser.gatherUsageStats=false",
        ],
        cwd=str(ROOT),
        check=False,
    )
finally:
    if service.poll() is None:
        service.terminate()
        try:
            service.wait(timeout=5)
        except subprocess.TimeoutExpired:
            service.kill()
