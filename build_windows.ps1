param(
    [switch]$SkipDependencies,
    [switch]$SmokeOnly,
    [string]$Executable = "",
    [string]$SmokeDirectory = ""
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Test-ApplicationStartup {
    param([Parameter(Mandatory)][string]$ApplicationPath)

    if (!(Test-Path -LiteralPath $ApplicationPath)) {
        throw "Application introuvable : $ApplicationPath"
    }
    $runtimeDirectory = Join-Path (Split-Path -Parent $ApplicationPath) "_internal"
    $pythonRuntime = @(Get-ChildItem -LiteralPath $runtimeDirectory -Filter "python3*.dll" -File -ErrorAction Stop)
    if ($pythonRuntime.Count -eq 0) {
        throw "Le runtime Python embarqué est absent : $runtimeDirectory"
    }
    Write-Host ("Runtime Python embarqué vérifié : " + (($pythonRuntime | ForEach-Object { $_.Name }) -join ", "))
    $circuitDirectory = Join-Path $runtimeDirectory "circuits_gt7"
    foreach ($resource in @("index.json", "corners.json", "corners_supplement.json", "corners_derived.json", "sectors.json", "sectors_ingame.json", "track_paths.json",
                            "LICENSE-CC0.txt", "LICENSE-MIT-reference-laps.txt")) {
        if (!(Test-Path -LiteralPath (Join-Path $circuitDirectory $resource) -PathType Leaf)) {
            throw "Ressource des circuits absente de l'application : $resource"
        }
    }
    foreach ($notice in @("LICENSE.txt", "THIRD_PARTY_NOTICES.txt")) {
        if (!(Test-Path -LiteralPath (Join-Path (Split-Path -Parent $ApplicationPath) $notice) -PathType Leaf)) {
            throw "Notice de licence absente de l'application : $notice"
        }
    }
    Write-Host "Catalogue, virages, lignes de piste et notices de licence embarqués vérifiés."
    if (!(Test-Path -LiteralPath (Join-Path $runtimeDirectory "racecontrol\assets\race-control.ico") -PathType Leaf)) {
        throw "L'icône du logiciel est absente de l'application."
    }
    $qtPlatform = Join-Path $runtimeDirectory "PySide6\plugins\platforms\qwindows.dll"
    if (!(Test-Path -LiteralPath $qtPlatform -PathType Leaf)) {
        throw "Le module d'affichage Qt pour Windows est absent : $qtPlatform"
    }
    Write-Host "Interface Qt embarquée vérifiée."
    if (!$SmokeDirectory) {
        $SmokeDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("gt7-smoke-" + [guid]::NewGuid().ToString("N"))
    }
    New-Item -ItemType Directory -Path $SmokeDirectory -Force | Out-Null
    $reportPath = Join-Path $SmokeDirectory "startup.json"
    Remove-Item -LiteralPath $reportPath -ErrorAction SilentlyContinue

    # Le smoke exerce les vues pilote et ingénieur avec des données synthétiques.
    # Il ne doit ni lire la configuration d'un pilote ni contacter sa vraie PS5.
    $previousDataDirectory = $env:GT7RC_DATA_DIR
    $previousStartupPath = $env:PATH
    $env:GT7RC_DATA_DIR = Join-Path $SmokeDirectory "profile"
    try {
        # Exclure les interpréteurs installés pour le développement. Ce même
        # contrôle exerce l'EXE portable et celui posé par l'installateur.
        $env:PATH = @((Join-Path $env:SystemRoot "System32"), $env:SystemRoot,
                      (Join-Path $env:SystemRoot "System32\Wbem")) -join ";"
        foreach ($pythonCommand in @("python.exe", "python3.exe")) {
            if (@(Get-Command -Name $pythonCommand -CommandType Application -ErrorAction SilentlyContinue).Count -gt 0) {
                throw "Le test autonome ne doit pas trouver $pythonCommand dans le PATH système."
            }
        }
        $arguments = "--smoke-test --smoke-report `"$reportPath`""
        $process = Start-Process -FilePath $ApplicationPath -ArgumentList $arguments -PassThru
        if (!$process.WaitForExit(45000)) {
            Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
            throw "Le test de démarrage ne s'est pas terminé en 45 secondes."
        }
        $process.Refresh()
        if ($process.ExitCode -ne 0) {
            throw "Le test de démarrage a échoué (code $($process.ExitCode))."
        }
        if (!(Test-Path -LiteralPath $reportPath)) {
            throw "Le test n'a pas produit son rapport : $reportPath"
        }
        $report = Get-Content -LiteralPath $reportPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($report.ok -ne $true -or $report.version -ne "0.21.0") {
            throw "Le rapport ne confirme pas le démarrage de la version 0.21.0."
        }
        Write-Host "Démarrage de l'interface vérifié : $ApplicationPath"
        Write-Host "Démarrage autonome vérifié avec PATH Windows système uniquement, sans Python dans PATH."
        Write-Host "Rapport : $reportPath"
    }
    finally {
        $env:PATH = $previousStartupPath
        $env:GT7RC_DATA_DIR = $previousDataDirectory
    }
}

if ($SmokeOnly) {
    if (!$Executable) { throw "-Executable est nécessaire avec -SmokeOnly." }
    Test-ApplicationStartup -ApplicationPath $Executable
    exit 0
}

if (!$SkipDependencies) {
    python -m pip install -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# Les imports historiques restent disponibles depuis le nouveau lanceur.
# Le catalogue est une ressource embarquée, jamais un fichier de session privée.
python -m PyInstaller --noconfirm --clean --windowed --onedir `
    --name "GT7-Race-Control-Ecurie" --paths . `
    --hidden-import race_control_live_V4_INTERFACE `
    --hidden-import tkinter `
    --hidden-import strategie_carburant_V2 `
    --collect-submodules racecontrol `
    --add-data "circuits_gt7;circuits_gt7" `
    --add-data "racecontrol\assets;racecontrol\assets" `
    --icon "racecontrol\assets\race-control.ico" `
    racecontrol_app.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Licence et notices des composants tiers, à côté de l'exécutable.
foreach ($notice in @("LICENSE.txt", "THIRD_PARTY_NOTICES.txt")) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $notice) -Destination (Join-Path $PSScriptRoot "dist\GT7-Race-Control-Ecurie") -Force
}

$application = Join-Path $PSScriptRoot "dist\GT7-Race-Control-Ecurie\GT7-Race-Control-Ecurie.exe"
Test-ApplicationStartup -ApplicationPath $application
Write-Host "EXE : $application"
