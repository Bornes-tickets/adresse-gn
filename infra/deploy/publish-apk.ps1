<#
 Publie un APK Viago sur le serveur : il devient telechargeable sur la page /telecharger.
 Usage :
     .\infra\deploy\publish-apk.ps1 -Apk C:\chemin\app-release.apk -Version 0.2.0
 Le fichier est verifie (taille, empreinte SHA-256 identique des deux cotes) avant de remplacer l'ancien.
 Rien n'est ecrit dans Git : un APK ne doit jamais etre commite.
#>
param(
  [Parameter(Mandatory = $true)][string]$Apk,
  [Parameter(Mandatory = $true)][string]$Version,
  [string]$Server = "root@100.84.218.20"
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $Apk)) { throw "Fichier introuvable : $Apk" }
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Version attendue au format 1.2.3 (recu : $Version)" }
$file = Get-Item $Apk
if ($file.Extension -ne ".apk") { throw "Ce n'est pas un .apk : $($file.Name). Un .aab ne s'installe pas directement." }
if ($file.Length -lt 1000000) { throw "Fichier trop petit pour etre une application ($($file.Length) octets)." }
if ($file.Name -match "debug") {
  Write-Warning "Ce fichier ressemble a un build 'debug'. Pour des testeurs, utilisez un APK 'release' signe (voir mobile/viago-android/BUILD-APK.md)."
  $answer = Read-Host "Publier quand meme ? (oui/non)"
  if ($answer -ne "oui") { throw "Publication annulee." }
}

$sha = (Get-FileHash -Algorithm SHA256 -Path $Apk).Hash.ToLower()
$date = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd")
$meta = '{"version":"' + $Version + '","sha256":"' + $sha + '","sizeBytes":' + $file.Length + ',"date":"' + $date + '"}'
$metaFile = Join-Path $env:TEMP "viago-latest.json"
[System.IO.File]::WriteAllText($metaFile, $meta, (New-Object System.Text.UTF8Encoding($false)))

$dir = "/var/lib/viago-downloads"
Write-Host "Version $Version  -  $([math]::Round($file.Length / 1MB, 1)) Mo  -  SHA-256 $sha" -ForegroundColor Cyan
ssh $Server "mkdir -p $dir && chmod 755 $dir"
if ($LASTEXITCODE -ne 0) { throw "Connexion au serveur impossible." }
scp $Apk "${Server}:${dir}/viago-${Version}.apk.new"
if ($LASTEXITCODE -ne 0) { throw "Envoi de l'APK echoue." }
scp $metaFile "${Server}:${dir}/latest.json.new"
if ($LASTEXITCODE -ne 0) { throw "Envoi des informations echoue." }

$remote = (ssh $Server "sha256sum ${dir}/viago-${Version}.apk.new" | Out-String).Trim().Split(" ")[0]
if ($remote -ne $sha) {
  ssh $Server "rm -f ${dir}/viago-${Version}.apk.new ${dir}/latest.json.new"
  throw "Empreinte differente apres l'envoi (local $sha, serveur $remote). Rien n'a ete publie."
}

# Remplacement en une etape : le telechargement en cours ne voit jamais un fichier a moitie ecrit.
ssh $Server "cd $dir && mv -f viago-${Version}.apk.new viago-${Version}.apk && cp -f viago-${Version}.apk viago.apk.tmp && mv -f viago.apk.tmp viago.apk && mv -f latest.json.new latest.json && chmod 644 viago-${Version}.apk viago.apk latest.json"
if ($LASTEXITCODE -ne 0) { throw "Mise en ligne echouee." }

Write-Host "APK_PUBLISHED  version=$Version  sha256=$sha" -ForegroundColor Green
Write-Host "Page de telechargement : https://viago-vps.tail2e1adc.ts.net/telecharger" -ForegroundColor Green
