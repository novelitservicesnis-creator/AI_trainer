param(
    [Parameter(Mandatory=$true)][string]$Server,
    [switch]$Apply,
    [switch]$TrustServerCertificate
)
$ErrorActionPreference = 'Stop'
$tool = (Get-Command sqlpackage -ErrorAction SilentlyContinue).Source
if (!$tool) {
    $tool = Get-ChildItem "$env:ProgramFiles\Microsoft Visual Studio\*\*\Common7\IDE\Extensions\Microsoft\SQLDB\DAC\SqlPackage.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty FullName
}
if (!$tool) { throw 'Install SqlPackage using dotnet tool install --global microsoft.sqlpackage' }
$package = Join-Path $PSScriptRoot 'PersonalAI.Database.dacpac'
if (!(Test-Path -LiteralPath $package)) { throw 'Place the Release DACPAC beside this script.' }
$options = @("/SourceFile:$package","/TargetServerName:$Server",'/TargetDatabaseName:PersonalAI',
    '/p:BlockOnPossibleDataLoss=True','/p:DropObjectsNotInSource=False','/p:ScriptDatabaseOptions=False')
if ($TrustServerCertificate) { $options += '/TargetTrustServerCertificate:True' }
if ($Apply) {
    & $tool /Action:Publish @options
} else {
    $report = Join-Path $env:TEMP ("PersonalAI-" + [guid]::NewGuid() + ".xml")
    & $tool /Action:DeployReport "/OutputPath:$report" @options
    if ($LASTEXITCODE -eq 0) { Write-Output "Review $report" }
}
if ($LASTEXITCODE -ne 0) { throw "SqlPackage failed with exit code $LASTEXITCODE" }
