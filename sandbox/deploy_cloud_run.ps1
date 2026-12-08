<#
Deploy the Surya Desk sandbox to Google Cloud Run (asia-south1).

  .\sandbox\deploy_cloud_run.ps1 -Project my-gcp-project [-Service surya-sandbox] [-Passcode demo123]

Reads SIE_API_KEY from the local environment at deploy time (never stored in this file, never printed).
Without SIE_API_KEY the service still deploys and runs in replay mode. Prints the live .run.app URL.
Needs: gcloud CLI, logged in (gcloud auth login), billing + Cloud Run / Cloud Build APIs enabled.
#>
param(
  [Parameter(Mandatory = $true)][string]$Project,
  [string]$Service = "surya-sandbox",
  [string]$Region = "asia-south1",
  [string]$Passcode = $env:SANDBOX_PASSCODE,
  [int]$MaxDailyLiveRuns = 40
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Push-Location $repo
try {
  $image = "$Region-docker.pkg.dev/$Project/cloud-run-source-deploy/${Service}:latest"
  $build = @"
steps:
- name: gcr.io/cloud-builders/docker
  args: ['build', '-f', 'sandbox/Dockerfile', '-t', '$image', '.']
images: ['$image']
"@
  $cfg = Join-Path ([IO.Path]::GetTempPath()) "surya-cloudbuild.yaml"
  Set-Content -Path $cfg -Value $build -Encoding utf8

  gcloud artifacts repositories describe cloud-run-source-deploy --project $Project --location $Region *> $null
  if ($LASTEXITCODE -ne 0) {
    gcloud artifacts repositories create cloud-run-source-deploy --project $Project --location $Region --repository-format docker
  }
  gcloud builds submit . --project $Project --region $Region --config $cfg --ignore-file sandbox/.dockerignore
  if ($LASTEXITCODE -ne 0) { throw "Cloud Build failed" }

  $vars = "SIE_MODE=replay,MAX_DAILY_LIVE_RUNS=$MaxDailyLiveRuns"
  if ($env:SIE_API_KEY) { $vars += ",SIE_API_KEY=$($env:SIE_API_KEY)" } else { Write-Host "SIE_API_KEY not set: deploying replay-only." }
  if ($Passcode) { $vars += ",SANDBOX_PASSCODE=$Passcode" }

  gcloud run deploy $Service --project $Project --region $Region --image $image `
    --min-instances 0 --max-instances 1 --memory 1Gi --cpu 1 --timeout 180 --concurrency 4 `
    --port 8080 --allow-unauthenticated --set-env-vars $vars --quiet *> $null
  if ($LASTEXITCODE -ne 0) { throw "gcloud run deploy failed (output hidden because it echoes env vars)" }

  $url = gcloud run services describe $Service --project $Project --region $Region --format "value(status.url)"
  Write-Host "Live: $url"
} finally {
  if ($cfg -and (Test-Path $cfg)) { Remove-Item $cfg -Force }
  Pop-Location
}
