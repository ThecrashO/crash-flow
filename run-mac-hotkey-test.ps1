param(
    [string]$Ref = 'main',
    [string]$Repo = 'ThecrashO/crash-flow'
)

$ErrorActionPreference = 'Stop'
$gh = (Get-Command gh -ErrorAction Stop).Source
$result = & $gh workflow run mac-hotkey-test.yml --repo $Repo --ref $Ref
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$runUrl = ($result -join [Environment]::NewLine).Trim()
if ($runUrl -notmatch '^https://github\.com/[^/]+/[^/]+/actions/runs/(\d+)$') {
    throw "GitHub did not return a workflow run link. To check the status, open https://github.com/$Repo/actions/workflows/mac-hotkey-test.yml"
}
$runId = $Matches[1]
Write-Host $runUrl
& $gh run watch $runId --repo $Repo --exit-status --compact
exit $LASTEXITCODE
