-- 用法: osascript click_menu_item.scpt "开始"
-- 或: osascript click_menu_item.scpt "专注 45 分钟" "Pomodoro"  （第二个参数为进程名，可选）
-- 需要: 番茄钟已运行，且系统已授权「辅助功能」给终端/Script Editor
-- 进程名: 用 python app.py 时为 "Python"；若打成 .app 可能是 "Pomodoro"

on run argv
	if (count of argv) < 1 then
		return 1
	end if
	set itemName to item 1 of argv
	set processName to "Python"
	if (count of argv) ≥ 2 then
		set processName to item 2 of argv
	end if
	if processName is "" then
		set processName to "Python"
	end if

	try
		tell application "System Events"
			tell process processName
				set mb to menu bar 1
				set mbItems to menu bar items of mb
				set n to count of mbItems
				-- 从右往左找第一个标题含 ":" 的（番茄钟显示 25:00 等）
				repeat with i from n to 1 by -1
					set mbi to item i of mbItems
					try
						set t to name of mbi
						if t contains ":" then
							click mbi
							delay 0.4
							click menu item itemName of menu 1 of mbi
							delay 0.2
							return 0
						end if
					end try
				end repeat
				-- 若没找到带 ":" 的，就点最后一个（多数情况是状态栏最右）
				if n ≥ 1 then
					set mbi to item n of mbItems
					click mbi
					delay 0.4
					click menu item itemName of menu 1 of mbi
					delay 0.2
					return 0
				end if
			end tell
		end tell
		return 0
	on error errMsg
		log errMsg
		return 1
	end try
end run
