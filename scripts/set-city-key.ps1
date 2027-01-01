# Prompts for CITY_KEY (hidden), checks it against the API, then saves it to .env.
# The key is never printed.
$ErrorActionPreference = 'Stop'
$url = 'http://localhost:12027'
$envFile = Join-Path (Split-Path $PSScriptRoot -Parent) '.env'

$secure = Read-Host 'Paste your CITY_KEY (input is hidden)' -AsSecureString
$key = (New-Object System.Net.NetworkCredential('', $secure)).Password.Trim()
if (-not $key) { Write-Host 'No key entered; nothing saved.'; exit 1 }

try {
    $r = Invoke-WebRequest "$url/v1/documents?limit=1" -Headers @{ Authorization = "Bearer $key" } -UseBasicParsing
} catch {
    $status = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 'no response' }
    Write-Host "Key check failed ($status); nothing saved."
    exit 1
}

# Replace only our two settings and keep anything else in .env.
$lines = @()
if (Test-Path $envFile) {
    $lines = @([IO.File]::ReadAllLines($envFile) | Where-Object { $_ -notmatch '^\s*CITY_(URL|KEY)\s*=' })
}
$lines += "CITY_URL=$url", "CITY_KEY=$key"
[IO.File]::WriteAllLines($envFile, [string[]]$lines)  # UTF-8 without BOM
Write-Host "Key accepted (HTTP $($r.StatusCode)) and saved to .env."
