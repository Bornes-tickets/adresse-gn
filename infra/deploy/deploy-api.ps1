<#
 Déploie l'API Django en production à partir de ce qui est COMMITÉ dans Git.
 Usage (depuis n'importe où dans le dépôt) :
     .\infra\deploy\deploy-api.ps1
 Options :
     -Server  root@viago-vps.tail2e1adc.ts.net   (par défaut)
     -Force   déployer même si apps/api contient des modifications non commitées
              (elles ne sont PAS envoyées : seul le dernier commit part)
#>
param(
  [string]$Server = "root@viago-vps.tail2e1adc.ts.net",
  [switch]$Force
)

$ErrorActionPreference = "Stop"
Set-Location (git rev-parse --show-toplevel)

$dirty = git status --porcelain -- apps/api
if ($dirty -and -not $Force) {
  Write-Host "apps/api contient des modifications non commitées :" -ForegroundColor Yellow
  $dirty | ForEach-Object { Write-Host "  $_" }
  Write-Host "Commitez-les d'abord (le déploiement envoie uniquement le dernier commit), ou relancez avec -Force." -ForegroundColor Yellow
  exit 1
}

$sha = (git rev-parse --short HEAD).Trim()
$branch = (git rev-parse --abbrev-ref HEAD).Trim()
$archive = Join-Path $env:TEMP "adresse-gn-api-$sha.tar.gz"

Write-Host "Version à déployer : $sha ($branch)" -ForegroundColor Cyan
git archive --format=tar.gz --prefix=api/ -o $archive "HEAD:apps/api"
if ($LASTEXITCODE -ne 0) { throw "git archive a échoué" }

ssh $Server "mkdir -p /root/releases"
scp $archive "${Server}:/root/releases/adresse-gn-api-$sha.tar.gz"
scp "infra/deploy/remote-deploy.sh" "${Server}:/root/remote-deploy.sh"
scp "infra/deploy/rollback-api.sh" "${Server}:/root/rollback-api.sh"
ssh $Server "sed -i 's/\r$//' /root/remote-deploy.sh /root/rollback-api.sh && bash /root/remote-deploy.sh $sha $branch"
if ($LASTEXITCODE -ne 0) { Write-Host "Déploiement en échec (retour arrière automatique effectué)." -ForegroundColor Red; exit 1 }
Remove-Item $archive -ErrorAction SilentlyContinue
