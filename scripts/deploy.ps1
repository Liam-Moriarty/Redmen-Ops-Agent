<#
.SYNOPSIS
  Runs Redmen Ops for one environment (dev, stage or main) from the image GitHub published.
.EXAMPLE
  scripts\deploy.ps1 -Env dev
  scripts\deploy.ps1 -Env main -Version v0.2.0
  scripts\deploy.ps1 -Env stage -Status
  scripts\deploy.ps1 -Env dev -Down
.NOTES
  -NoPull skips the pull and uses an image already on this PC (for local testing only).
  Windows PowerShell 5.1 compatible.
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('dev', 'stage', 'main', 'all')][string]$Env,
    [string]$Version,
    [switch]$Status,
    [switch]$Down,
    [switch]$NoPull
)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$composeFile = Join-Path $root 'deploy\compose.yml'
$ports = @{ dev = 8050; stage = 8040; main = 8030 }

function Stop-Deploy([string]$Message) {
    Write-Host $Message
    exit 1
}

function Get-ImageName {
    $line = Get-Content (Join-Path $root 'deploy\image.env') | Where-Object { $_ -match '^REDMEN_OPS_IMAGE=' } | Select-Object -First 1
    if (-not $line) { Stop-Deploy 'deploy\image.env has no REDMEN_OPS_IMAGE line.' }
    return ($line -replace '^REDMEN_OPS_IMAGE=', '').Trim()
}

function Get-ContainerName([string]$Name) { return "redmen-ops-$Name-redmen-ops-1" }

function Invoke-Compose([string]$Name, [string[]]$ComposeArgs) {
    & docker compose -p "redmen-ops-$Name" --project-directory $root -f $composeFile @ComposeArgs
}

function Set-ComposeVariables([string]$Name, [string]$Image, [string]$Tag) {
    $env:REDMEN_OPS_IMAGE = $Image
    $env:REDMEN_OPS_TAG = $Tag
    $env:REDMEN_OPS_HOST_PORT = [string]$ports[$Name]
    $env:REDMEN_OPS_ENV_FILE = ".env.$Name"
}

function Show-Status([string]$Name) {
    $container = Get-ContainerName $Name
    $image = & docker inspect --format '{{.Config.Image}}' $container 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $image) {
        Write-Host ("{0,-6} not running (port {1})" -f $Name, $ports[$Name])
        return
    }
    $state = & docker inspect --format '{{.State.Status}} / {{if .State.Health}}{{.State.Health.Status}}{{else}}no healthcheck{{end}}' $container
    $labels = (& docker inspect --format '{{json .Config.Labels}}' $container) | ConvertFrom-Json
    $commit = $labels.'org.opencontainers.image.revision'
    $tag = ($image -split ':')[-1]
    Write-Host ("{0,-6} tag {1}, commit {2}, port {3}, {4}" -f $Name, $tag, $commit, $ports[$Name], $state)
}

if ($Status) {
    $names = @($Env)
    if ($Env -eq 'all') { $names = @('dev', 'stage', 'main') }
    foreach ($n in $names) { Show-Status $n }
    exit 0
}
if ($Env -eq 'all') { Stop-Deploy "'all' only works with -Status." }

$image = Get-ImageName

if ($Down) {
    Set-ComposeVariables $Env $image 'unused'
    Invoke-Compose $Env @('down')
    Write-Host "$Env stopped. Its data (volume redmen-ops-$Env`_ledger) is kept."
    exit $LASTEXITCODE
}

# 1. The settings file must exist; the registry sign-in is checked when the image is pulled.
$envFile = Join-Path $root ".env.$Env"
if (-not (Test-Path $envFile)) {
    Stop-Deploy ".env.$Env is missing. Copy .env.$Env.example to .env.$Env and fill it in (see the runbook)."
}

# 2. Work out the tag.
if ($Version) {
    $tag = $Version
    if ($Env -eq 'main' -and $tag -match '^\d') { $tag = "v$tag" }
}
elseif ($Env -eq 'main') {
    $lines = & git -C $root ls-remote --tags origin 'v*'
    if ($LASTEXITCODE -ne 0) { Stop-Deploy 'Could not read the releases from GitHub (git ls-remote failed). Check your sign-in, or give -Version.' }
    $versions = @()
    foreach ($line in $lines) {
        if ($line -match 'refs/tags/v(\d+)\.(\d+)\.(\d+)$') {
            $versions += [pscustomobject]@{ Tag = "v$($Matches[1]).$($Matches[2]).$($Matches[3])"; Version = [version]"$($Matches[1]).$($Matches[2]).$($Matches[3])" }
        }
    }
    if ($versions.Count -eq 0) { Stop-Deploy 'No release yet: there is no v... tag on GitHub. Merge stage into main first, or give -Version.' }
    $tag = ($versions | Sort-Object Version -Descending | Select-Object -First 1).Tag
}
else {
    $tag = $Env
}
Write-Host "Deploying $Env with $image`:$tag"

# 3. Record the image running now, so it can be started again if the new one fails.
$container = Get-ContainerName $Env
$previousId = & docker inspect --format '{{.Image}}' $container 2>$null
if ($LASTEXITCODE -ne 0) { $previousId = $null }
$previousTag = & docker inspect --format '{{.Config.Image}}' $container 2>$null
if ($LASTEXITCODE -ne 0) { $previousTag = $null }
if ($previousId) {
    # The old tag (dev, stage, latest) is about to move, so keep the old image under its own name.
    & docker tag $previousId "$image`:rollback-$Env" | Out-Null
    Write-Host "Currently running: $previousTag"
}

# 4. Pull and start.
if (-not $NoPull) {
    $errFile = [System.IO.Path]::GetTempFileName()
    & docker pull "$image`:$tag" 2>$errFile
    $pullExit = $LASTEXITCODE
    $pullErr = Get-Content $errFile -ErrorAction SilentlyContinue | Out-String
    Remove-Item $errFile -ErrorAction SilentlyContinue
    if ($pullExit -ne 0) {
        if ($pullErr -match 'unauthorized|denied') { Stop-Deploy 'Sign in once with docker login ghcr.io (see the runbook)' }
        Stop-Deploy "Could not pull $image`:$tag.`n$pullErr"
    }
}
Set-ComposeVariables $Env $image $tag
Invoke-Compose $Env @('up', '-d')
if ($LASTEXITCODE -ne 0) { Stop-Deploy "docker compose could not start $Env." }

# 5. Wait up to 2 minutes for a healthy container.
$healthy = $false
$deadline = (Get-Date).AddSeconds(120)
while ((Get-Date) -lt $deadline) {
    $health = & docker inspect --format '{{.State.Health.Status}}' $container 2>$null
    if ($health -eq 'healthy') { $healthy = $true; break }
    Start-Sleep -Seconds 3
}
if (-not $healthy) {
    Write-Host "$Env did not become healthy within 2 minutes. Last log lines:"
    & docker logs --tail 30 $container
    if ($previousId) {
        Write-Host "Going back to $previousTag."
        Set-ComposeVariables $Env $image "rollback-$Env"
        Invoke-Compose $Env @('up', '-d')
        Stop-Deploy "Rolled back to $previousTag. The new version was not kept."
    }
    Stop-Deploy "This was the first deploy of $Env; nothing to go back to. To bring back the old setup run: docker compose up -d redmen-ops"
}

# 6. Report.
Write-Host 'Running now:'
Show-Status $Env
Write-Host 'In the Hub press Check for changes, then Apply if crews changed.'
