$old = $env:PYTHONPATH
$bytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:PYTHONPATH = "$PSScriptRoot\clinical-crf-to-cdisc;$PSScriptRoot\.deps;$old"
    $env:PYTHONDONTWRITEBYTECODE = '1'
    python -B -m streamlit run "$PSScriptRoot\study_review.py" --server.address 127.0.0.1 --server.headless true --global.developmentMode false --browser.gatherUsageStats false
} finally {
    $env:PYTHONPATH = $old
    $env:PYTHONDONTWRITEBYTECODE = $bytecode
}
