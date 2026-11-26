param(
    [Parameter(Mandatory)][string]$ExePath,
    [Parameter(Mandatory)][ValidatePattern('^[0-9A-Fa-f]{40}$')][string]$CertificateThumbprint,
    [ValidateSet('CurrentUser', 'LocalMachine')][string]$Store = 'CurrentUser'
)

$ErrorActionPreference = 'Stop'
$exe = (Get-Item -LiteralPath $ExePath).FullName
$cert = Get-Item -LiteralPath "Cert:\$Store\My\$CertificateThumbprint"
if (-not $cert.HasPrivateKey) { throw 'The selected certificate has no accessible private key.' }

$tool = Get-Command signtool.exe -ErrorAction SilentlyContinue
if ($tool) {
    $signtool = $tool.Source
} else {
    $bin = "${env:ProgramFiles(x86)}\Windows Kits\10\bin"
    $signtool = Get-ChildItem "$bin\*\x64\signtool.exe" |
        Sort-Object { [version]$_.Directory.Parent.Name } -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $signtool) { throw 'Install SignTool from the Windows SDK.' }

$storeArgs = @('/s', 'My')
if ($Store -eq 'LocalMachine') { $storeArgs += '/sm' }
& $signtool sign @storeArgs /sha1 $CertificateThumbprint /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $exe
if ($LASTEXITCODE -ne 0) { throw 'Signing or timestamping failed.' }
& $signtool verify /pa /tw /v $exe
if ($LASTEXITCODE -ne 0) { throw 'Authenticode verification failed.' }
