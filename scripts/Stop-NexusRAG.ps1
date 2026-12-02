[CmdletBinding()]
param([ValidateRange(1024,65535)][int]$ApiPort = 8000, [ValidateRange(1024,65535)][int]$FrontendPort = 5173)
& (Join-Path $PSScriptRoot 'NexusRAG-Services.ps1') -Action Stop -ApiPort $ApiPort -FrontendPort $FrontendPort
