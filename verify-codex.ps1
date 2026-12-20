$ErrorActionPreference = 'Stop'
$pattern = '^C:\\Program Files\\WindowsApps\\OpenAI\.Codex_[0-9.]+_x64__2p2nqsd0c76g0\\app\\resources\\codex\.exe$'
# Explorer usually starts without the desktop app's private CLI directory on PATH.
$exe = Get-Command codex.exe -CommandType Application -All -ErrorAction SilentlyContinue |
    Where-Object { $_.Source -match $pattern } | Select-Object -First 1 -ExpandProperty Source
if (!$exe) {
    $package = Get-AppxPackage -Name OpenAI.Codex | Where-Object PackageFamilyName -eq 'OpenAI.Codex_2p2nqsd0c76g0'
    if (!$package.InstallLocation) { throw 'Codex desktop package not found for this Windows user.' }
    $exe = Join-Path $package.InstallLocation 'app\resources\codex.exe'
}
if ($exe -notmatch $pattern) { throw 'Unexpected Codex package path' }
$trusted = @('S-1-5-18', 'S-1-5-32-544', 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464')
$sid = [System.Security.Principal.SecurityIdentifier]
$path = $exe
for ($i=0; $i -lt 4; $i++) {
    if ((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected link' }
    $acl = Get-Acl -LiteralPath $path
    if ($acl.GetOwner($sid).Value -notin $trusted -or $acl.Sddl -notmatch 'D:' -or $acl.Sddl -match 'NO_ACCESS_CONTROL') {
        throw 'Untrusted owner or missing DACL'
    }
    # Reject write, delete, change permissions and take ownership rights.
    foreach ($rule in $acl.GetAccessRules($true, $true, $sid)) {
        if ($rule.AccessControlType -eq 'Allow' -and ($rule.FileSystemRights.value__ -band 0x500D0156) -and
            $rule.IdentityReference.Value -notin $trusted) { throw 'Untrusted writer on Codex path' }
    }
    $path = Split-Path -Parent $path
}
$sig = Get-AuthenticodeSignature -LiteralPath $exe
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.GetNameInfo('SimpleName',$false) -ne 'OpenAI OpCo, LLC') {
    throw 'Expected a valid OpenAI signature'
}
Write-Output $exe
