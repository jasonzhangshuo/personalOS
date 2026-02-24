"""
py2app 打包配置：生成 Pomodoro.app（仅菜单栏，不显示在 Dock）。
构建：python setup.py py2app
产物：dist/Pomodoro.app
"""

from setuptools import setup

APP = ["app.py"]
DATA_FILES = []

OPTIONS = {
    "argv_emulation": False,  # 菜单栏应用不需要拖拽文件
    "plist": {
        "LSUIElement": True,  # 仅菜单栏，不显示在 Dock
        "CFBundleName": "Pomodoro",
        "CFBundleDisplayName": "Pomodoro",
        "CFBundleIdentifier": "com.personalos.pomodoro",
        "CFBundleVersion": "1.0.0",
        "CFBundleShortVersionString": "1.0.0",
        "NSHighResolutionCapable": True,
    },
    "packages": ["rumps"],
    "includes": [
        "config",
        "logger",
        "break_overlay",
        "app_monitor",
        "http_server",
        "ws_server",
    ],
}

setup(
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
