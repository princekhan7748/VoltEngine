param(
    [switch]$SkipSmokeTest
)

$ErrorActionPreference = "Stop"

$DesktopDir = Split-Path -Parent $PSScriptRoot
$RepoRoot = Split-Path -Parent (Split-Path -Parent $DesktopDir)
$PyInstaller = Join-Path $RepoRoot ".venv\Scripts\pyinstaller.exe"
$EntryScript = Join-Path $DesktopDir "sidecar\entry.py"
$WorkDir = Join-Path $DesktopDir "sidecar\build"
$DistDir = Join-Path $DesktopDir "sidecar\dist"
$BinariesDir = Join-Path $DesktopDir "src-tauri\binaries"

if (-not (Test-Path $PyInstaller)) {
    throw "PyInstaller not found at $PyInstaller. Install it with: .\.venv\Scripts\pip install pyinstaller"
}

$rustcInfo = & rustc -vV
if ($LASTEXITCODE -ne 0) {
    throw "Failed to run 'rustc -vV' to determine target triple."
}
$hostLine = $rustcInfo | Where-Object { $_ -match "^host:\s*(.+)$" } | Select-Object -First 1
if (-not $hostLine) {
    throw "Could not parse host target triple from 'rustc -vV'."
}
$TargetTriple = ($hostLine -replace "^host:\s*", "").Trim()
$ExeExtension = if ($TargetTriple -like "*windows*") { ".exe" } else { "" }
$OutputBinary = Join-Path $BinariesDir "voltengine-api-$TargetTriple$ExeExtension"

New-Item -ItemType Directory -Force -Path $WorkDir, $DistDir, $BinariesDir | Out-Null

$CoreSrc = Join-Path $RepoRoot "core\src"
$PyArgs = @(
    "--noconfirm"
    "--clean"
    "--onefile"
    "--name", "voltengine-api"
    "--distpath", $DistDir
    "--workpath", $WorkDir
    "--specpath", $WorkDir
    "--paths", $CoreSrc
    "--collect-data", "pandapower"
    "--collect-submodules", "voltengine"
    "--collect-submodules", "jinja2"
    "--collect-submodules", "xhtml2pdf"
    "--collect-submodules", "reportlab"
    "--hidden-import", "jinja2.ext"
    "--hidden-import", "markupsafe"
    "--hidden-import", "uvicorn.logging"
    "--hidden-import", "uvicorn.loops"
    "--hidden-import", "uvicorn.loops.auto"
    "--hidden-import", "uvicorn.loops.asyncio"
    "--hidden-import", "uvicorn.protocols"
    "--hidden-import", "uvicorn.protocols.http"
    "--hidden-import", "uvicorn.protocols.http.auto"
    "--hidden-import", "uvicorn.protocols.http.h11_impl"
    "--hidden-import", "uvicorn.protocols.http.httptools_impl"
    "--hidden-import", "uvicorn.protocols.websockets"
    "--hidden-import", "uvicorn.protocols.websockets.auto"
    "--hidden-import", "uvicorn.lifespan"
    "--hidden-import", "uvicorn.lifespan.on"
    "--exclude-module", "matplotlib"
    "--exclude-module", "IPython"
    "--exclude-module", "tkinter"
    "--exclude-module", "_tkinter"
    "--exclude-module", "pytest"
    "--exclude-module", "_pytest"
    "--exclude-module", "pypsa"
    "--exclude-module", "linopy"
    "--exclude-module", "geopandas"
    "--exclude-module", "plotly"
    "--exclude-module", "pydeck"
    "--exclude-module", "seaborn"
    "--collect-binaries", "opendssdirect"
    $EntryScript
)

Write-Host "Building sidecar with PyInstaller for $TargetTriple..."
& $PyInstaller @PyArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE."
}

$BuiltBinary = Join-Path $DistDir "voltengine-api$ExeExtension"
if (-not (Test-Path $BuiltBinary)) {
    throw "Expected PyInstaller output not found: $BuiltBinary"
}

Copy-Item -Path $BuiltBinary -Destination $OutputBinary -Force
$SizeMB = [Math]::Round((Get-Item $OutputBinary).Length / 1MB, 2)
Write-Host "Sidecar binary written to $OutputBinary ($SizeMB MB)"

if ($SkipSmokeTest) {
    exit 0
}

Write-Host "Running sidecar smoke test on port 8799..."
$SmokePort = 8799
$StandardsDir = Join-Path $RepoRoot "standards"
$ExamplePath = Join-Path $RepoRoot "examples\factory_substation.volt.json"
$SmokeOut = Join-Path $WorkDir "smoke-stdout.log"
$SmokeErr = Join-Path $WorkDir "smoke-stderr.log"
Remove-Item -Path $SmokeOut, $SmokeErr -ErrorAction SilentlyContinue

$prevPort = $env:VOLTENGINE_PORT
$prevStandards = $env:VOLTENGINE_STANDARDS
$env:VOLTENGINE_PORT = "$SmokePort"
$env:VOLTENGINE_STANDARDS = $StandardsDir

$proc = $null
try {
    $proc = Start-Process -FilePath $OutputBinary -WorkingDirectory $DesktopDir -WindowStyle Hidden -PassThru -RedirectStandardOutput $SmokeOut -RedirectStandardError $SmokeErr
    $healthUrl = "http://127.0.0.1:$SmokePort/health"
    $healthy = $false
    for ($i = 0; $i -lt 120; $i++) {
        if ($proc.HasExited) {
            $stdout = if (Test-Path $SmokeOut) { Get-Content -Raw $SmokeOut } else { "" }
            $stderr = if (Test-Path $SmokeErr) { Get-Content -Raw $SmokeErr } else { "" }
            throw "Sidecar exited prematurely (code $($proc.ExitCode)).`nSTDOUT:`n$stdout`nSTDERR:`n$stderr"
        }
        try {
            $health = Invoke-RestMethod -Uri $healthUrl -Method Get -TimeoutSec 2
            if ($health.status -eq "ok") {
                $healthy = $true
                Write-Host "Health check OK: version=$($health.version), pandapower=$($health.pandapower)"
                break
            }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }

    if (-not $healthy) {
        $stdout = if (Test-Path $SmokeOut) { Get-Content -Raw $SmokeOut } else { "" }
        $stderr = if (Test-Path $SmokeErr) { Get-Content -Raw $SmokeErr } else { "" }
        throw "Sidecar failed to become healthy within 60s at $healthUrl.`nSTDOUT:`n$stdout`nSTDERR:`n$stderr"
    }

    $gridObj = Get-Content -Raw -Path $ExamplePath | ConvertFrom-Json
    $studyBody = @{
        grid = $gridObj
        pack_id = "pack-iec-global"
    } | ConvertTo-Json -Depth 20

    $studyUrl = "http://127.0.0.1:$SmokePort/studies/load-flow"
    $result = Invoke-RestMethod -Uri $studyUrl -Method Post -ContentType "application/json" -Body $studyBody -TimeoutSec 30
    if (-not $result.converged) {
        throw "Load flow did not converge: $($result | ConvertTo-Json -Depth 5)"
    }
    Write-Host "Load flow smoke test OK: converged=$($result.converged), pack_id=$($result.pack_id), elapsed_ms=$($result.elapsed_ms)"

    foreach ($benchmarkName in @("ieee9", "ieee14", "ieee30", "ieee33bw")) {
        $benchmarkUrl = "http://127.0.0.1:$SmokePort/benchmarks/$benchmarkName"
        $benchmark = Invoke-RestMethod -Uri $benchmarkUrl -Method Get -TimeoutSec 30
        if (-not $benchmark.buses -or $benchmark.buses.Count -eq 0) {
            throw "Benchmark smoke test failed: $benchmarkName returned no buses."
        }
        Write-Host "Benchmark smoke test OK: $benchmarkName ($($benchmark.buses.Count) buses)"
    }
} finally {
    if ($null -eq $prevPort) { Remove-Item Env:VOLTENGINE_PORT -ErrorAction SilentlyContinue } else { $env:VOLTENGINE_PORT = $prevPort }
    if ($null -eq $prevStandards) { Remove-Item Env:VOLTENGINE_STANDARDS -ErrorAction SilentlyContinue } else { $env:VOLTENGINE_STANDARDS = $prevStandards }
    if ($proc -and -not $proc.HasExited) {
        & taskkill /PID $proc.Id /T /F | Out-Null
        $proc.WaitForExit(5000) | Out-Null
    }
}

