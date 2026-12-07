<#
 Déploie sur le serveur (service viago-web) des fichiers de l'application web, à partir de ce qui est COMMITÉ.
 Usage :
     .\infra\deploy\deploy-web.ps1 -Files apps/web/src/app/viago/viago-place-sheet.tsx
     .\infra\deploy\deploy-web.ps1 -Files @("apps/web/src/a.tsx","apps/web/src/b.ts")
     .\infra\deploy\deploy-web.ps1 -All      # tout apps/web du dernier commit (remise a niveau du serveur)
 Seuls les fichiers listés partent (jamais le reste du dépôt). Chaque fichier doit être commité.
 La construction prend quelques minutes ; en cas d'échec, l'ancienne version est restaurée automatiquement.
#>
param(
  [Parameter(ParameterSetName = "Files", Mandatory = $true)][string[]]$Files,
  [Parameter(ParameterSetName = "All", Mandatory = $true)][switch]$All,
  [string]$Server = "root@viago-vps.tail2e1adc.ts.net"
)

$ErrorActionPreference = "Stop"
Set-Location (git rev-parse --show-toplevel)

if ($All) {
  # Mode complet : tout apps/web du DERNIER COMMIT (git archive ignore les modifications non commitees).
  $Files = @("apps/web")
  Write-Host "Mode complet : tout apps/web du dernier commit (vos modifications non commitees ne partent pas)." -ForegroundColor Yellow
} else {
  foreach ($f in $Files) {
    if (-not $f.StartsWith("apps/web/")) { throw "Fichier hors de apps/web : $f" }
    if (-not (Test-Path $f)) { throw "Fichier introuvable : $f" }
    $state = git status --porcelain -- $f
    if ($state) { throw "Modifications non commitées dans $f. Commitez d'abord (seul le dernier commit est envoyé)." }
    if (-not (git ls-files -- $f)) { throw "Fichier non suivi par Git : $f" }
  }
}

$sha = (git rev-parse --short HEAD).Trim()
$archive = Join-Path $env:TEMP "viago-web-$sha.tar.gz"
Write-Host "Version : $sha  -  $($Files.Count) fichier(s)" -ForegroundColor Cyan
$Files | ForEach-Object { Write-Host "  $_" }

git archive --format=tar.gz -o $archive HEAD -- $Files
if ($LASTEXITCODE -ne 0) { throw "git archive a échoué" }

ssh $Server "mkdir -p /root/releases"
scp $archive "${Server}:/root/releases/web-$sha.tar.gz"
scp "infra/deploy/remote-deploy-web.sh" "${Server}:/root/remote-deploy-web.sh"
ssh $Server "sed -i 's/\r$//' /root/remote-deploy-web.sh && bash /root/remote-deploy-web.sh $sha"
if ($LASTEXITCODE -ne 0) { Write-Host "Déploiement web en échec (retour arrière automatique effectué)." -ForegroundColor Red; exit 1 }
Remove-Item $archive -ErrorAction SilentlyContinue
