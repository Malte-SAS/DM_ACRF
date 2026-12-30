param([ValidateSet("ui","test")] [string]$Mode="ui")
$old = $env:PYTHONPATH
$bytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:PYTHONPATH = "$PSScriptRoot;$PSScriptRoot\clinical-crf-to-cdisc;$PSScriptRoot\.deps;$old"
    $env:PYTHONDONTWRITEBYTECODE = '1'
    if ($Mode -eq 'test') {
        python -B -m pytest -v -c "$PSScriptRoot\pytest.ini" "$PSScriptRoot\clinical-crf-to-cdisc\tests"
    } else {
        python -B -m streamlit run "$PSScriptRoot\exceptions_app.py" --server.address 127.0.0.1 --server.port 8502 --server.headless true --global.developmentMode false --browser.gatherUsageStats false
    }
    if ($LASTEXITCODE -ne 0) { throw "Phase 1 failed ($LASTEXITCODE)" }
} finally {
    $env:PYTHONPATH = $old
    $env:PYTHONDONTWRITEBYTECODE = $bytecode
}

