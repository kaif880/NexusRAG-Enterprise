param(
    [uri]$ApiUrl = 'http://127.0.0.1:8000',
    [uri]$FrontendUrl = 'http://127.0.0.1:5173'
)

$ErrorActionPreference = 'Stop'
$origin = $FrontendUrl.GetLeftPart([UriPartial]::Authority)
$healthUrl = $ApiUrl.AbsoluteUri.TrimEnd('/') + '/health'
$health = Invoke-WebRequest -Uri $healthUrl -Headers @{ Origin = $origin } -UseBasicParsing -TimeoutSec 10
$body = $health.Content | ConvertFrom-Json

if ($health.StatusCode -ne 200 -or $body.status -ne 'ok' -or !$body.service -or !$body.version) {
    throw "Unexpected health response from $healthUrl"
}
if (@($health.Headers['Access-Control-Allow-Origin']) -cnotcontains $origin) {
    throw "The API did not allow the frontend origin $origin"
}
if (@($health.Headers['Cache-Control']) -notcontains 'no-store' -or !$health.Headers['X-Request-ID']) {
    throw 'The health response is missing cache or request ID headers.'
}

$frontend = Invoke-WebRequest -Uri $FrontendUrl -UseBasicParsing -TimeoutSec 10
if ($frontend.StatusCode -ne 200 -or $frontend.Content -notmatch '<title>NexusRAG Enterprise</title>') {
    throw "Unexpected frontend response from $FrontendUrl"
}

Write-Output "API healthy ($($body.service) $($body.version)), frontend reachable, and development CORS permits $origin."
