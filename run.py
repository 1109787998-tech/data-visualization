"""一键启动两个独立的 HTTP 服务；Ctrl+C 同时停止。"""
import subprocess
import sys
import uvicorn

if __name__ == "__main__":
    mock = subprocess.Popen([sys.executable, "-m", "uvicorn", "src.mock.main:app", "--host", "127.0.0.1", "--port", "8001"])
    try:
        uvicorn.run("src.main:app", host="127.0.0.1", port=8000)
    finally:
        mock.terminate()
        try:
            mock.wait(timeout=5)
        except subprocess.TimeoutExpired:
            mock.kill()
            mock.wait()
