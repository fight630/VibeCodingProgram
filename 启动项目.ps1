# 反诈电话风险提示系统 (RAG增强版) - 启动脚本 (PowerShell)
$env:PYTHONIOENCODING = "utf-8"
Set-Location $PSScriptRoot

Write-Host "============================================================"
Write-Host "  反诈电话风险提示系统 (RAG增强版) v2.0"
Write-Host "============================================================"

# 自动查找 Python
$python = $null
$paths = @(
    "C:\Users\$env:USERNAME\AppData\Local\Programs\Python\Python313\python.exe",
    "C:\Users\$env:USERNAME\AppData\Local\Programs\Python\Python312\python.exe",
    "C:\Users\$env:USERNAME\AppData\Local\Programs\Python\Python311\python.exe",
    "C:\Users\$env:USERNAME\AppData\Local\Programs\Python\Python310\python.exe",
    "python", "python3"
)
foreach ($p in $paths) {
    $result = & { try { & $p --version 2>$null } catch {} }
    if ($result -match "Python 3") { $python = $p; break }
}

if (-not $python) {
    Write-Host "[ERROR] 未找到 Python 3，请先安装 Python" -ForegroundColor Red
    pause; exit 1
}
Write-Host "[INFO] 使用: $python" -ForegroundColor Green

# 检查依赖
Write-Host "[CHECK] 检查依赖..."
& $python -c "import fastapi, chromadb, sentence_transformers, whisper, soundfile, zhconv" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[INSTALL] 正在安装依赖..." -ForegroundColor Yellow
    & $python -m pip install -r requirements.txt -q
}

# 首次运行自动构建索引
if (-not (Test-Path "chroma_db")) {
    Write-Host "[INIT] 首次运行，构建知识库索引..." -ForegroundColor Yellow
    & $python build_index.py
}

# 启动
Write-Host "[START] 启动服务..." -ForegroundColor Green
Write-Host "  访问: http://localhost:5000"
Write-Host "  API文档: http://localhost:5000/docs"
Write-Host "  对比实验: python eval_experiment.py"
Write-Host "  按 Ctrl+C 停止"
Write-Host ""
& $python main.py
pause
