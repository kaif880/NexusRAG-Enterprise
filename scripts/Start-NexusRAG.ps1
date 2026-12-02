[CmdletBinding()]
param([switch]$Status, [ValidateRange(1024,65535)][int]$ApiPort = 8000, [ValidateRange(1024,65535)][int]$FrontendPort = 5173)
$action = if ($Status) { 'Status' } else { 'Start' }
& (Join-Path $PSScriptRoot 'NexusRAG-Services.ps1') -Action $action -ApiPort $ApiPort -FrontendPort $FrontendPort
