"""一键启动两个独立的 HTTP 服务；Ctrl+C 同时停止。"""
import subprocess
import sys
import time
import urllib.request
import uvicorn

if __name__ == "__main__":
    mock = subprocess.Popen([sys.executable, "-m", "uvicorn", "src.mock.main:app", "--host", "127.0.0.1", "--port", "8001"])
    try:
        # 确保业务 API 就绪，再启动监管服务，首次打开即有数据。
        # 本机健康检查也不经过代理，否则代理可能阻止一键启动。
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(60):
            if mock.poll() is not None:
                raise RuntimeError('模拟业务服务启动失败，请检查 8001 端口')
            try:
                with opener.open('http://127.0.0.1:8001/daily-metrics', timeout=1):
                    break
            except OSError:
                time.sleep(.2)
        else:
            raise RuntimeError('模拟业务服务未就绪')
        uvicorn.run("src.main:app", host="127.0.0.1", port=8000)
    finally:
        mock.terminate()
        try:
            mock.wait(timeout=5)
        except subprocess.TimeoutExpired:
            mock.kill()
            mock.wait()
