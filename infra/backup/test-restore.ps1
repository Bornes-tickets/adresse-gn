<#
 Teste qu'une sauvegarde est réellement restaurable, avec Docker (PostGIS 17), sans toucher à la production.
 Usage :  .\infra\backup\test-restore.ps1 -Dump "$HOME\Sauvegardes\adresse-gn\adresse-gn_XXXX.dump"
 La base temporaire est détruite à la fin.
#>
param([Parameter(Mandatory = $true)][string]$Dump)
# PowerShell 5.1 traite le texte d'erreur des commandes natives (docker) comme fatal : on le gère à la main.
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if (-not (Test-Path $Dump)) { throw "Fichier introuvable : $Dump" }
$name = "adresse-gn-restore-test"
docker rm -f $name *> $null
docker run -d --name $name -e POSTGRES_PASSWORD=test -e POSTGRES_DB=restore postgis/postgis:17-3.5 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Host "Impossible de démarrer la base temporaire (Docker prêt ? image téléchargée ?)." -ForegroundColor Red; exit 1 }
try {
  Write-Host "Démarrage de la base temporaire…"
  for ($i = 0; $i -lt 30; $i++) { Start-Sleep -Seconds 2; docker exec $name pg_isready -U postgres *> $null; if ($LASTEXITCODE -eq 0) { break } }
  Start-Sleep -Seconds 3
  $prep = @'
create schema if not exists extensions;
create extension if not exists postgis;
create extension if not exists pgcrypto schema extensions;
create extension if not exists "uuid-ossp" schema extensions;
create extension if not exists unaccent schema extensions;
do $$ begin
  if not exists (select 1 from pg_roles where rolname='anon') then create role anon nologin; end if;
  if not exists (select 1 from pg_roles where rolname='authenticated') then create role authenticated nologin; end if;
  if not exists (select 1 from pg_roles where rolname='service_role') then create role service_role nologin; end if;
end $$;
create schema if not exists auth;
create schema if not exists private;
create schema if not exists maps;
'@
  $prep | docker exec -i $name psql -U postgres -d restore -v ON_ERROR_STOP=1 -q | Out-Null
  docker cp $Dump "${name}:/tmp/test.dump"
  Write-Host "Restauration (des avertissements sur des rôles Supabase sont normaux)…"
  $out = docker exec $name pg_restore -U postgres -d restore --no-owner --no-privileges /tmp/test.dump 2>&1 | ForEach-Object { "$_" }
  $out | Select-Object -Last 2
  $errs = $out | Where-Object { $_ -match "^pg_restore: error: could not execute query: ERROR:" } |
    ForEach-Object { ($_ -replace "^pg_restore: error: could not execute query: ERROR:\s*", "").Trim() }
  Write-Host "`n=== Erreurs de restauration par type ===" -ForegroundColor Yellow
  $errs | Group-Object | Sort-Object Count -Descending | Select-Object -First 12 | ForEach-Object { Write-Host ("{0,3} x {1}" -f $_.Count, $_.Name) }
  Write-Host "`n=== Lignes restaurées ===" -ForegroundColor Cyan
  docker exec $name psql -U postgres -d restore -At -c "select 'tables: '||count(*) from information_schema.tables where table_schema in ('public','private','maps','auth') and table_type='BASE TABLE';"
  foreach ($t in "public.addresses", "public.beacons", "public.installations", "public.orders", "public.profiles") {
    $n = docker exec $name psql -U postgres -d restore -At -c "select count(*) from $t;" 2> $null
    Write-Host ("{0,-24} {1}" -f $t, $(if ($n) { $n } else { "absente" }))
  }
  Write-Host "`nComparez ces nombres avec la base réelle : adresses 18, balises 211, installations 12, commandes 10 (au 3 déc.)." -ForegroundColor Yellow
}
finally {
  docker rm -f $name *> $null
  Write-Host "Base temporaire supprimée."
}
