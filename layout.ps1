$oldPath = $env:PYTHONPATH
$oldBytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:PYTHONPATH = "$PSScriptRoot\clinical-crf-to-cdisc;$PSScriptRoot\.deps;$oldPath"
    python -B -m streamlit run "$PSScriptRoot\review_layout.py" --server.address 127.0.0.1 --server.headless true --global.developmentMode false --browser.gatherUsageStats false
    if ($LASTEXITCODE -ne 0) { throw "Streamlit failed ($LASTEXITCODE)" }
} finally {
    $env:PYTHONPATH = $oldPath
    $env:PYTHONDONTWRITEBYTECODE = $oldBytecode
}

