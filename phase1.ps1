param(
    [ValidateSet("ui","test","snapshot")] [string]$Mode="ui",
    [string]$Source, [string]$Study, [string]$Destination
)
$oldPath = $env:PYTHONPATH
$oldBytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:PYTHONDONTWRITEBYTECODE = "1"
    $env:PYTHONPATH = "$PSScriptRoot\clinical-crf-to-cdisc;$PSScriptRoot\.deps;$oldPath"
    switch ($Mode) {
        "ui" { python -B -m streamlit run "$PSScriptRoot\phase1.py" --server.address 127.0.0.1 }
        "test" { python -B -m pytest -v -c "$PSScriptRoot\pytest.ini" "$PSScriptRoot\clinical-crf-to-cdisc\tests" }
        "snapshot" {
            if (!$Source -or !$Study -or !$Destination) { throw "Source, Study and Destination are required" }
            python -B -m crf.snapshot $Source $Study $Destination
        }
    }
    if ($LASTEXITCODE -ne 0) { throw "Phase 1 failed ($LASTEXITCODE)" }
} finally {
    $env:PYTHONPATH = $oldPath
    $env:PYTHONDONTWRITEBYTECODE = $oldBytecode
}
