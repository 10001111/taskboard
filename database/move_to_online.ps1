# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
<#
Copies Taskboard's data from the database on this computer (DATABASE_URL in ..\.env) to an EMPTY online database,
such as Neon. Run it yourself in PowerShell, from the example-website folder:

    .\database\move_to_online.ps1 -Target "postgresql://neondb_owner@ep-....aws.neon.tech/neondb"

Give the online address WITHOUT its password: the script asks for the password itself, keeps it only in memory
for the copy, and never prints or saves it.

What it does:
  1. Checks the online database is empty (it stops if Taskboard's tables are already there: nothing is overwritten).
  2. Builds the tables there from this folder's SQL: 00, 01, 04, 05, 06, 07, 08, 10 and 11
     (not 02_seed.sql: the rows come from your computer instead; chat messages stay behind).
  3. Copies the rows of auth.users, public.announcements, public.lists, public.tasks and public.profiles with
     pg_dump --data-only, so the accounts, passwords (as bcrypt hashes), lists, tasks, names and pictures all move.
  4. Counts the rows on both sides.
Your computer's database is only read, never changed.
#>
param(
    [Parameter(Mandatory = $true)][string]$Target,
    [string]$PgBin = "C:\Program Files\PostgreSQL\18\bin"
)
$ErrorActionPreference = "Stop"
$site = Split-Path -Parent $PSScriptRoot
$psql = Join-Path $PgBin "psql.exe"
$pgDump = Join-Path $PgBin "pg_dump.exe"
$tables = "auth.users", "public.announcements", "public.lists", "public.tasks", "public.profiles"

function Split-Url([string]$url) {
    if ($url -notmatch '^postgres(ql)?://([^:@/]+)(:([^@]*))?@([^:/?]+)(:(\d+))?/([^?]+)') {
        throw "That doesn't look like postgresql://user@host/database"
    }
    [pscustomobject]@{ User = [uri]::UnescapeDataString($Matches[2]); Password = [uri]::UnescapeDataString("$($Matches[4])")
                       Host = $Matches[5]; Port = $(if ($Matches[7]) { $Matches[7] } else { "5432" }); Db = $Matches[8] }
}

# The source: this computer's database, from .env
$envLine = Get-Content (Join-Path $site ".env") | Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } | Select-Object -First 1
if (-not $envLine) { throw ".env has no DATABASE_URL line" }
$src = Split-Url (($envLine -split '=', 2)[1].Trim())

# The target: the online database. Neon's "-pooler" address is swapped for the direct one, which suits a copy.
$dst = Split-Url $Target
if ($dst.Password -and $dst.Password -ne "YOUR_PASSWORD") { Write-Warning "Next time leave the password out of the address." }
$dst.Host = $dst.Host -replace '-pooler\.', '.'
if ($env:TASKBOARD_TARGET_PASSWORD) {
    $dstPassword = $env:TASKBOARD_TARGET_PASSWORD   # only for automated checks
} else {
    $secure = Read-Host "Password for $($dst.User) on $($dst.Host)" -AsSecureString
    $dstPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
}

function Invoke-Target([string[]]$psqlArgs) {
    $env:PGPASSWORD = $dstPassword; $env:PGSSLMODE = $(if ($dst.Host -match '^(127\.0\.0\.1|localhost)$') { "prefer" } else { "require" })
    $env:PGOPTIONS = "-c client_min_messages=warning"   # hide the harmless "does not exist, skipping" notices
    $ErrorActionPreference = "Continue"                 # psql's warnings on stderr aren't failures; its exit code is checked below
    try { & $psql -X -q -v ON_ERROR_STOP=1 -h $dst.Host -p $dst.Port -U $dst.User -d $dst.Db @psqlArgs }
    finally { Remove-Item Env:PGPASSWORD, Env:PGSSLMODE, Env:PGOPTIONS -ErrorAction SilentlyContinue }
    if ($LASTEXITCODE -ne 0) { throw "psql stopped (exit $LASTEXITCODE). Nothing after this step ran." }
}
function Invoke-Source([string]$exe, [string[]]$exeArgs) {
    $env:PGPASSWORD = $src.Password
    $ErrorActionPreference = "Continue"
    try { & $exe -h $src.Host -p $src.Port -U $src.User -d $src.Db @exeArgs }
    finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
    if ($LASTEXITCODE -ne 0) { throw "$([IO.Path]::GetFileName($exe)) stopped (exit $LASTEXITCODE)." }
}

Write-Host "From: $($src.User)@$($src.Host):$($src.Port)/$($src.Db)"
Write-Host "To:   $($dst.User)@$($dst.Host):$($dst.Port)/$($dst.Db)"

# 1. The target must be empty
$version = (Invoke-Target @("-tAc", "SELECT current_setting('server_version_num')")) | Select-Object -First 1
$existing = (Invoke-Target @("-tAc", "SELECT count(*) FROM pg_tables WHERE schemaname IN ('public','auth') AND tablename IN ('tasks','lists','users','profiles')")) | Select-Object -First 1
if ([int]$existing -gt 0) { throw "The online database already has Taskboard tables. Nothing was changed." }
Write-Host "1/4 The online database is empty (PostgreSQL $version)."

# 2. The tables, from this folder's SQL
foreach ($file in "00_setup.sql", "01_schema.sql", "04_kanban_upgrade.sql", "05_profiles.sql", "06_avatar_presets.sql", "07_chat.sql", "08_chat_presence.sql", "10_chat_name_suffixes.sql", "11_member_chat.sql") {
    Invoke-Target @("-f", (Join-Path $site "database\$file"))
}
Write-Host "2/4 Tables built (00, 01, 04, 05, 06)."

# 3. The rows
$dump = Join-Path ([IO.Path]::GetTempPath()) ("taskboard-move-" + [guid]::NewGuid().ToString("N") + ".sql")
try {
    $dumpArgs = @("--data-only", "--no-owner", "--no-privileges", "--file", $dump) + ($tables | ForEach-Object { "--table=$_" })
    Invoke-Source $pgDump $dumpArgs
    if ([int]$version -lt 170000) {  # transaction_timeout only exists from PostgreSQL 17
        (Get-Content $dump) | Where-Object { $_ -notmatch '^SET transaction_timeout' } | Set-Content $dump -Encoding utf8
    }
    Invoke-Target @("-f", $dump) | Out-Null   # hide pg_dump's set_config and setval answers
} finally {
    Remove-Item $dump -ErrorAction SilentlyContinue   # the copy held password hashes; don't leave it in Temp
}
Write-Host "3/4 Rows copied."

# 4. Compare
$count = ($tables | ForEach-Object { "(SELECT count(*) FROM $_)" }) -join " || ' ' || "
$here = (Invoke-Source $psql @("-X", "-tAc", "SELECT $count")) | Select-Object -First 1
$there = (Invoke-Target @("-tAc", "SELECT $count")) | Select-Object -First 1
Write-Host "4/4 Rows ($($tables -join ', ')):"
Write-Host "    this computer: $here"
Write-Host "    online:        $there"
if ($here.Trim() -ne $there.Trim()) { throw "The counts differ. Check the online database before using it." }
Write-Host "Done. The online database holds the same accounts, lists, tasks and profiles as this computer."
$dstPassword = $null
