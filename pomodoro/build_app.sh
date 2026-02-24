#!/bin/bash
# 构建可双击启动的 Pomodoro.app（指向当前项目）
set -euo pipefail

APP_NAME="Pomodoro"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
DIST_DIR="${PROJECT_ROOT}/dist"
APP_PATH="${DIST_DIR}/${APP_NAME}.app"
CONTENTS_PATH="${APP_PATH}/Contents"
MACOS_PATH="${CONTENTS_PATH}/MacOS"
RESOURCES_PATH="${CONTENTS_PATH}/Resources"
ICONSET_DIR="${DIST_DIR}/icon.iconset"
ICON_ICNS="${RESOURCES_PATH}/pomodoro.icns"

# 可选参数：图标 PNG 路径
USER_ICON_PATH="${1:-}"
DEFAULT_ICON_PATH="/Users/zhangshuo/.cursor/projects/Users-zhangshuo-personalOS/assets/___________1_-1fadf8e0-c35b-4ed4-9159-0c78715e0dc3.png"
ICON_PNG=""
if [[ -n "${USER_ICON_PATH}" && -f "${USER_ICON_PATH}" ]]; then
  ICON_PNG="${USER_ICON_PATH}"
elif [[ -f "${DEFAULT_ICON_PATH}" ]]; then
  ICON_PNG="${DEFAULT_ICON_PATH}"
fi

# 默认显示在 Dock（可通过第二参数 hidden 切为仅菜单栏）
DOCK_MODE="${2:-dock}"
LSUI_VALUE="<false/>"
APP_BUNDLE_ID="com.personalos.pomodoro.dock"
if [[ "${DOCK_MODE}" == "hidden" ]]; then
  LSUI_VALUE="<true/>"
  APP_BUNDLE_ID="com.personalos.pomodoro.menubar"
fi

rm -rf "${APP_PATH}" "${ICONSET_DIR}"
mkdir -p "${MACOS_PATH}" "${RESOURCES_PATH}" "${ICONSET_DIR}"

if [[ -n "${ICON_PNG}" ]]; then
  # 生成 .icns（macOS App 图标格式）
  sips -s format png -z 16 16     "${ICON_PNG}" --out "${ICONSET_DIR}/icon_16x16.png" >/dev/null
  sips -s format png -z 32 32     "${ICON_PNG}" --out "${ICONSET_DIR}/icon_16x16@2x.png" >/dev/null
  sips -s format png -z 32 32     "${ICON_PNG}" --out "${ICONSET_DIR}/icon_32x32.png" >/dev/null
  sips -s format png -z 64 64     "${ICON_PNG}" --out "${ICONSET_DIR}/icon_32x32@2x.png" >/dev/null
  sips -s format png -z 128 128   "${ICON_PNG}" --out "${ICONSET_DIR}/icon_128x128.png" >/dev/null
  sips -s format png -z 256 256   "${ICON_PNG}" --out "${ICONSET_DIR}/icon_128x128@2x.png" >/dev/null
  sips -s format png -z 256 256   "${ICON_PNG}" --out "${ICONSET_DIR}/icon_256x256.png" >/dev/null
  sips -s format png -z 512 512   "${ICON_PNG}" --out "${ICONSET_DIR}/icon_256x256@2x.png" >/dev/null
  sips -s format png -z 512 512   "${ICON_PNG}" --out "${ICONSET_DIR}/icon_512x512.png" >/dev/null
  sips -s format png -z 1024 1024 "${ICON_PNG}" --out "${ICONSET_DIR}/icon_512x512@2x.png" >/dev/null
  iconutil -c icns "${ICONSET_DIR}" -o "${ICON_ICNS}"
fi

cat > "${CONTENTS_PATH}/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>run</string>
    <key>CFBundleIdentifier</key>
    <string>${APP_BUNDLE_ID}</string>
    <key>CFBundleName</key>
    <string>Pomodoro</string>
    <key>CFBundleDisplayName</key>
    <string>Pomodoro</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0.0</string>
    <key>CFBundleVersion</key>
    <string>1.0.0</string>
    <key>LSUIElement</key>
    ${LSUI_VALUE}
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>CFBundleIconFile</key>
    <string>pomodoro</string>
</dict>
</plist>
EOF

cat > "${MACOS_PATH}/run" <<EOF
#!/bin/bash
set -euo pipefail
LOG_FILE="\$HOME/Library/Logs/PomodoroApp.log"
mkdir -p "\$(dirname "\$LOG_FILE")"
exec >>"\$LOG_FILE" 2>&1
echo "========== \$(date '+%Y-%m-%d %H:%M:%S') launch =========="
cd "${PROJECT_ROOT}"
# 避免单实例静默退出：每次点击 App 时先清理旧进程再拉起
"${PROJECT_ROOT}/pomodoro/kill_pomodoro.sh" >/dev/null 2>&1 || true
export POMODORO_OPEN_SCHEDULE_ON_START=1
if [[ ! -x "${PROJECT_ROOT}/run_pomodoro.sh" ]]; then
  osascript -e 'display alert "Pomodoro 启动失败" message "缺少 run_pomodoro.sh 或无执行权限" as critical'
  exit 1
fi
exec "${PROJECT_ROOT}/run_pomodoro.sh"
EOF

chmod +x "${MACOS_PATH}/run"

# 本地 ad-hoc 签名，提升 Finder 启动稳定性
codesign --force --deep --sign - "${APP_PATH}" >/dev/null 2>&1 || true

if [[ -n "${ICON_PNG}" ]]; then
  echo "✓ 图标已注入: ${ICON_PNG}"
else
  echo "⚠️ 未提供图标，使用默认系统图标"
fi
echo "✓ ${APP_NAME}.app 构建完成"
echo "  位置: ${APP_PATH}"
if [[ "${DOCK_MODE}" == "hidden" ]]; then
  echo "  模式: 仅菜单栏（不显示 Dock）"
else
  echo "  模式: 显示 Dock 图标"
fi
echo "  双击: open \"${APP_PATH}\""
