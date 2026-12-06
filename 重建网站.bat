@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] 抓取原页快照（需要有效会话 out/auth_state.json）...
python capture_snap.py all
if errorlevel 1 goto fail
echo [2/3] 生成站点数据...
python build_site.py
if errorlevel 1 goto fail
echo [3/4] 注入本地答案 / 原文 / 音频 / 导航...
python enrich_snap.py
if errorlevel 1 goto fail
echo [4/4] 生成笔记本题库（骨架 / 索引）...
python build_library.py
if errorlevel 1 goto fail
echo.
echo 完成。双击 启动题库.bat 打开本地站点。
pause
exit /b 0
:fail
echo.
echo 出错了：如果提示会话失效，先运行 python browser_login.py 手机号 密码
pause
exit /b 1
