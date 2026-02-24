#!/usr/bin/env python3
"""
独立的 WebSocket 服务器：接收手机控制命令，转发给本地 HTTP API。
用法: python ws_server.py --port 8765
"""

import argparse
import asyncio
import json
import os
import sys

import aiohttp
import websockets

# 本地 API 地址（番茄钟程序监听的端口）
LOCAL_API_URL = "http://127.0.0.1:8766"


async def handle_client(websocket):
    """处理手机端的 WebSocket 连接。"""
    print(f"[WS] 客户端连接")

    try:
        async for message in websocket:
            print(f"[WS] 收到: {message}")

            try:
                data = json.loads(message)
                action = data.get("action", "")

                # 转发给本地 HTTP API
                async with aiohttp.ClientSession() as session:
                    if action in ("start", "pause", "reset"):
                        async with session.post(f"{LOCAL_API_URL}/{action}") as resp:
                            result = await resp.text()
                    elif action == "status":
                        async with session.get(f"{LOCAL_API_URL}/status") as resp:
                            result = await resp.json()

                    # 返回结果给手机端
                    await websocket.send(json.dumps({"type": "success", "action": action, "result": result}))

            except json.JSONDecodeError:
                await websocket.send(json.dumps({"type": "error", "message": "无效 JSON"}))
            except Exception as e:
                await websocket.send(json.dumps({"type": "error", "message": str(e)}))

    except websockets.exceptions.ConnectionClosed:
        print("[WS] 客户端断开")


async def main(port):
    """启动 WebSocket 服务器。"""
    print(f"[WS] 启动服务器 ws://0.0.0.0:{port}")
    print(f"[WS] 转发目标: {LOCAL_API_URL}")

    async with websockets.serve(handle_client, "0.0.0.0", port):
        print(f"[WS] 已启动，监听端口 {port}")
        await asyncio.Future()  # 一直运行


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pomodoro WebSocket 服务器")
    parser.add_argument("--port", type=int, default=8765, help="WebSocket 端口号")
    args = parser.parse_args()

    try:
        asyncio.run(main(args.port))
    except KeyboardInterrupt:
        print("\n[WS] 服务器已停止")
