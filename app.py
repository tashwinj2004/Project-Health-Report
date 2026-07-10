"""
Zycus Project Health Reporting Agent — Single Entry Point
Run: python app.py
Starts both FastAPI backend (port 8080) and Streamlit frontend (port 8501).
Press Ctrl+C to stop.
"""

import subprocess
import sys
import time
import os
import socket
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON   = sys.executable


def is_port_in_use(port: int) -> bool:
    """Check if a port is already bound."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def kill_port(port: int):
    """Kill any process currently listening on the given port (Windows)."""
    try:
        result = subprocess.run(
            f'netstat -ano | findstr ":{port} "',
            shell=True, capture_output=True, text=True
        )
        for line in result.stdout.splitlines():
            if "LISTENING" in line:
                pid = line.strip().split()[-1]
                if pid.isdigit():
                    subprocess.run(f"taskkill /PID {pid} /F",
                                   shell=True, capture_output=True)
    except Exception:
        pass


def stream_output(proc, label):
    """Print process output with a label prefix in a background thread."""
    try:
        for line in iter(proc.stdout.readline, b""):
            text = line.decode(errors="ignore").rstrip()
            if text:
                print(f"[{label}] {text}")
    except Exception:
        pass


def start_backend():
    kill_port(8080)
    time.sleep(1)
    proc = subprocess.Popen(
        [PYTHON, "-m", "uvicorn", "backend.main:app",
         "--host", "0.0.0.0", "--port", "8080"],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    threading.Thread(target=stream_output, args=(proc, "BACKEND"), daemon=True).start()
    return proc


def start_frontend():
    kill_port(8501)
    time.sleep(1)
    proc = subprocess.Popen(
        [PYTHON, "-m", "streamlit", "run", "frontend/main.py",
         "--server.port", "8501",
         "--server.headless", "true"],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    threading.Thread(target=stream_output, args=(proc, "FRONTEND"), daemon=True).start()
    return proc


def main():
    print("=" * 52)
    print("  Zycus Project Health Reporting Agent")
    print("=" * 52)

    # Start backend
    print("\n[1/2] Starting Backend  →  http://localhost:8080 ...")
    backend = start_backend()

    # Wait for backend to be ready
    for _ in range(20):
        if is_port_in_use(8080):
            print("      Backend is ready.")
            break
        time.sleep(1)

    # Start frontend
    print("[2/2] Starting Frontend →  http://localhost:8501 ...")
    frontend = start_frontend()

    # Wait for frontend to be ready
    for _ in range(20):
        if is_port_in_use(8501):
            print("      Frontend is ready.")
            break
        time.sleep(1)

    print()
    print("=" * 52)
    print("  ✅  Both servers are running!")
    print()
    print("  Dashboard : http://localhost:8501")
    print("  API Docs  : http://localhost:8080/docs")
    print("  Login     : admin / Admin@123")
    print()
    print("  Press Ctrl+C to stop.")
    print("=" * 52)

    # Keep alive — only restart if process actually dies AND port is gone
    try:
        while True:
            time.sleep(5)

            if backend.poll() is not None and not is_port_in_use(8080):
                print("\n[BACKEND] Stopped — restarting...")
                backend = start_backend()

            if frontend.poll() is not None and not is_port_in_use(8501):
                print("\n[FRONTEND] Stopped — restarting...")
                frontend = start_frontend()

    except KeyboardInterrupt:
        print("\n\nShutting down both servers...")
        backend.terminate()
        frontend.terminate()
        try:
            backend.wait(timeout=5)
            frontend.wait(timeout=5)
        except Exception:
            pass
        print("Done. Goodbye!")


if __name__ == "__main__":
    main()
