<#
 Deploie sur le serveur (service viago-routing, calcul d'itineraires) des fichiers de apps/api, a partir de ce qui est COMMITE.
 Usage :
     .\infra\deploy\deploy-routing.ps1 -Files apps/api/routing/viago_maneuvers.py,apps/api/routing/viago_geometry.py
 Seuls les fichiers listes partent. Sauvegarde automatique, controle Django, retour arriere automatique en cas d'echec.
 Note : ce service est distinct de l'API principale (deploy-api.ps1) ; il vit dans /srv/viago/app.
#>
param(
  [Parameter(Mandatory = $true)][string[]]$Files,
  [string]$Server = "root@viago-vps.tail2e1adc.ts.net"
)

$ErrorActionPreference = "Stop"
Set-Location (git rev-parse --show-toplevel)

foreach ($f in $Files) {
  if (-not $f.StartsWith("apps/api/")) { throw "Fichier hors de apps/api : $f" }
  if (-not (Test-Path $f)) { throw "Fichier introuvable : $f" }
  $state = git status --porcelain -- $f
  if ($state) { throw "Modifications non commitees dans $f. Commitez d'abord (seul le dernier commit est envoye)." }
  if (-not (git ls-files -- $f)) { throw "Fichier non suivi par Git : $f" }
}

$sha = (git rev-parse --short HEAD).Trim()
$archive = Join-Path $env:TEMP "viago-routing-$sha.tar.gz"
Write-Host "Version : $sha  -  $($Files.Count) fichier(s)" -ForegroundColor Cyan
$Files | ForEach-Object { Write-Host "  $_" }

git archive --format=tar.gz -o $archive HEAD -- $Files
if ($LASTEXITCODE -ne 0) { throw "git archive a echoue" }

ssh $Server "mkdir -p /root/releases"
scp $archive "${Server}:/root/releases/routing-$sha.tar.gz"
scp "infra/deploy/remote-deploy-routing.sh" "${Server}:/root/remote-deploy-routing.sh"
ssh $Server "sed -i 's/\r$//' /root/remote-deploy-routing.sh && bash /root/remote-deploy-routing.sh $sha"
if ($LASTEXITCODE -ne 0) { Write-Host "Deploiement routage en echec (retour arriere automatique effectue)." -ForegroundColor Red; exit 1 }
Remove-Item $archive -ErrorAction SilentlyContinue
