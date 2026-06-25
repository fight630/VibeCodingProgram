@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8

echo ============================================================
echo   反诈电话风险提示系统 (RAG增强版) v2.0
echo ============================================================
echo.

REM 自动检测 Python
set PYTHON_CMD=
for %%p in (python python3) do (
    %%p --version >nul 2>nul
    if !errorlevel! equ 0 set PYTHON_CMD=%%p
)

REM 如果系统PATH没有，尝试常见安装位置
if "%PYTHON_CMD%"=="" (
    for /d %%d in ("C:\Users\%USERNAME%\AppData\Local\Programs\Python\Python3*") do (
        if exist "%%d\python.exe" set PYTHON_CMD="%%d\python.exe"
    )
)

if "%PYTHON_CMD%"=="" (
    echo [ERROR] 未找到 Python，请先安装 Python 3.10+
    echo 下载地址: https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [INFO] 使用 Python: %PYTHON_CMD%

REM 安装依赖（首次运行）
echo [CHECK] 检查依赖...
%PYTHON_CMD% -c "import fastapi, chromadb, sentence_transformers" >nul 2>nul
if %errorlevel% neq 0 (
    echo [INSTALL] 正在安装依赖，请稍候...
    %PYTHON_CMD% -m pip install -r requirements.txt -q
    echo [DONE] 依赖安装完成
)

REM 首次运行自动构建知识库索引
echo [CHECK] 检查向量数据库...
if not exist "chroma_db\" (
    echo [INIT] 首次运行，正在构建知识库索引（下载Embedding模型约118MB）...
    %PYTHON_CMD% build_index.py
    echo [DONE] 索引构建完成
)

REM 启动
echo [START] 启动服务...
echo.
echo   访问地址: http://localhost:5000
echo   API文档: http://localhost:5000/docs
echo   对比实验: python eval_experiment.py
echo   按 Ctrl+C 停止
echo.
%PYTHON_CMD% main.py
pause
