param(
    [string]$Ref = 'main',
    [string]$Repo = 'ThecrashO/crash-flow'
)

$ErrorActionPreference = 'Stop'
$gh = (Get-Command gh -ErrorAction Stop).Source
$endpoint = "repos/$Repo/actions/workflows/mac-hotkey-test.yml/dispatches"
$result = & $gh api --method POST -H 'X-GitHub-Api-Version: 2026-03-10' $endpoint -f "ref=$Ref"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$run = $result | ConvertFrom-Json
if (-not $run.workflow_run_id) { throw 'GitHub did not return a workflow run ID.' }
Write-Host $run.html_url
& $gh run watch $run.workflow_run_id --repo $Repo --exit-status --compact
exit $LASTEXITCODE
