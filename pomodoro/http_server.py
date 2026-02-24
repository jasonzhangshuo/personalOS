#!/usr/bin/env python3
"""
简单的 HTTP 服务器：提供 API 控制番茄钟 + 手机控制页面。
用法: python http_server.py --port 8766
"""

import argparse
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# 番茄钟实例（全局）
pomodoro_app = None


def set_app(app):
    """设置全局的番茄钟实例。"""
    global pomodoro_app
    pomodoro_app = app


class PomodoroHandler(BaseHTTPRequestHandler):
    """HTTP 处理器：支持 start/pause/reset/status。"""

    def log_message(self, format, *args):
        """自定义日志格式。"""
        print(f"[HTTP] {self.address_string()} - {format % args}")

    def send_json(self, data, status=200):
        """返回 JSON 响应。"""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")  # 允许手机浏览器跨域
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        """处理 GET 请求。"""
        path = urlparse(self.path).path

        if path == "/":
            self.send_html(HTTP_CONTROL_PAGE)
        elif path == "/status":
            if pomodoro_app:
                self.send_json({
                    "phase": pomodoro_app._phase,
                    "remaining_seconds": pomodoro_app._remaining_seconds,
                    "running": pomodoro_app._running,
                    "focus_minutes": pomodoro_app._focus_minutes,
                    "break_minutes": pomodoro_app._break_minutes,
                })
            else:
                self.send_json({"error": "Pomodoro 未运行"}, 500)

        elif path == "/focus-options":
            # 返回专注时长选项
            self.send_json([15, 20, 25, 30, 45, 60])

        elif path == "/break-options":
            # 返回休息时长选项
            self.send_json([3, 5, 10, 15])

        else:
            self.send_json({"error": "Not Found"}, 404)

    def do_POST(self):
        """处理 POST 请求。"""
        path = urlparse(self.path).path

        if path not in ("/start", "/pause", "/reset", "/set-focus", "/set-break"):
            self.send_json({"error": "Not Found"}, 404)
            return

        if not pomodoro_app:
            self.send_json({"error": "Pomodoro 未运行"}, 500)
            return

        # 读取请求体
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode() if content_length > 0 else "{}"

        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self.send_json({"error": "无效 JSON"}, 400)
            return

        if path == "/start":
            pomodoro_app.start()
            self.send_json({"status": "ok", "action": "start"})
        elif path == "/pause":
            pomodoro_app.pause()
            self.send_json({"status": "ok", "action": "pause"})
        elif path == "/reset":
            pomodoro_app.reset()
            self.send_json({"status": "ok", "action": "reset"})
        elif path == "/set-focus":
            minutes = data.get("minutes", 25)
            pomodoro_app.set_focus(minutes)
            self.send_json({"status": "ok", "action": "set-focus", "minutes": minutes})
        elif path == "/set-break":
            minutes = data.get("minutes", 5)
            pomodoro_app.set_break(minutes)
            self.send_json({"status": "ok", "action": "set-break", "minutes": minutes})


# 手机控制页面（HTML）
HTTP_CONTROL_PAGE = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Pomodoro 控制器</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, sans-serif;
            background: #f5f5f5;
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 20px;
        }
        .timer {
            font-size: 72px;
            font-weight: 300;
            color: #333;
            margin: 40px 0 20px;
        }
        .phase {
            font-size: 18px;
            color: #666;
            margin-bottom: 40px;
        }
        .buttons {
            display: flex;
            gap: 20px;
            margin-bottom: 40px;
        }
        button {
            width: 100px;
            height: 100px;
            border-radius: 50%;
            border: none;
            font-size: 18px;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.2s;
        }
        .btn-start { background: #34c759; color: white; }
        .btn-pause { background: #ff9500; color: white; }
        .btn-reset { background: #ff3b30; color: white; }
        button:active { transform: scale(0.95); }
        .settings {
            background: white;
            padding: 20px;
            border-radius: 12px;
            width: 100%;
            max-width: 320px;
        }
        .settings h3 {
            margin-bottom: 15px;
            color: #333;
        }
        .option-group {
            margin-bottom: 15px;
        }
        .option-group label {
            display: block;
            margin-bottom: 8px;
            color: #666;
        }
        .options {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }
        .option-btn {
            width: auto;
            height: 36px;
            border-radius: 18px;
            background: #e8e8e8;
            color: #333;
            font-size: 14px;
            padding: 0 16px;
        }
        .option-btn.active {
            background: #007aff;
            color: white;
        }
    </style>
</head>
<body>
    <div class="timer" id="timer">--:--</div>
    <div class="phase" id="phase">等待开始</div>

    <div class="buttons">
        <button class="btn-start" onclick="control('start')">开始</button>
        <button class="btn-pause" onclick="control('pause')">暂停</button>
        <button class="btn-reset" onclick="control('reset')">重置</button>
    </div>

    <div class="settings">
        <h3>设置</h3>
        <div class="option-group">
            <label>专注时长</label>
            <div class="options" id="focus-options"></div>
        </div>
        <div class="option-group">
            <label>休息时长</label>
            <div class="options" id="break-options"></div>
        </div>
    </div>

    <script>
        let currentFocus = 25;
        let currentBreak = 5;

        async function api(url, method = 'GET', data = {}) {
            const opts = { method, headers: { 'Content-Type': 'application/json' } };
            if (method === 'POST') opts.body = JSON.stringify(data);
            const resp = await fetch(url, opts);
            return await resp.json();
        }

        async function updateStatus() {
            const status = await api('/status');
            if (status.phase) {
                const mins = Math.floor(status.remaining_seconds / 60);
                const secs = status.remaining_seconds % 60;
                document.getElementById('timer').textContent =
                    `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
                document.getElementById('phase').textContent =
                    (status.phase === 'focus' ? '专注中' : '休息中') +
                    (status.running ? '' : ' (已暂停)');
            }
        }

        async function control(action) {
            await api('/' + action, 'POST');
            updateStatus();
        }

        async function setFocus(minutes) {
            await api('/set-focus', 'POST', { minutes });
            currentFocus = minutes;
            updateOptions();
            updateStatus();
        }

        async function setBreak(minutes) {
            await api('/set-break', 'POST', { minutes });
            currentBreak = minutes;
            updateOptions();
            updateStatus();
        }

        function updateOptions() {
            document.querySelectorAll('#focus-options .option-btn').forEach(btn => {
                btn.classList.toggle('active', parseInt(btn.dataset.value) === currentFocus);
            });
            document.querySelectorAll('#break-options .option-btn').forEach(btn => {
                btn.classList.toggle('active', parseInt(btn.dataset.value) === currentBreak);
            });
        }

        async function init() {
            // 加载选项
            const focusOpts = await api('/focus-options');
            const breakOpts = await api('/break-options');

            document.getElementById('focus-options').innerHTML = focusOpts.map(m =>
                `<button class="option-btn ${m === currentFocus ? 'active' : ''}"
                        data-value="${m}" onclick="setFocus(${m})">${m} 分钟</button>`
            ).join('');

            document.getElementById('break-options').innerHTML = breakOpts.map(m =>
                `<button class="option-btn ${m === currentBreak ? 'active' : ''}"
                        data-value="${m}" onclick="setBreak(${m})">${m} 分钟</button>`
            ).join('');

            // 定时更新状态
            updateStatus();
            setInterval(updateStatus, 1000);
        }

        init();
    </script>
</body>
</html>
"""


def run_server(port):
    """启动 HTTP 服务器。"""
    server = HTTPServer(("0.0.0.0", port), PomodoroHandler)
    print(f"[HTTP] 服务器已启动: http://0.0.0.0:{port}")
    print(f"[HTTP] 电脑局域网 IP 可用: http://<你的IP>:{port}/")
    server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pomodoro HTTP 控制服务器")
    parser.add_argument("--port", type=int, default=8766, help="HTTP 端口号")
    args = parser.parse_args()

    run_server(args.port)
