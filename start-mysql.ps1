# 이미 설치된 로컬 MySQL과 기존 데이터 디렉터리를 사용한다.
$ErrorActionPreference = 'Stop'
# 루프백 포트가 열려 있는지 검사해 MySQL 중복 실행을 방지한다.
function Test-ProjectPort {
    $client = [System.Net.Sockets.TcpClient]::new()
    try {
        $pending = $client.BeginConnect('127.0.0.1', 3306, $null, $null)
        if (-not $pending.AsyncWaitHandle.WaitOne(500)) { return $false }
        $client.EndConnect($pending)
        return $true
    } catch { return $false } finally { $client.Dispose() }
}
if (Test-ProjectPort) {
    Write-Host '127.0.0.1:3306 is already listening. No additional server was started.'
    return
}
# 사용자 폴더와 Codex의 가상화 경로에서 기존 설치를 찾는다.
$candidatePaths = @(
    (Join-Path $env:LOCALAPPDATA 'face-web-tools'),
    (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'face-web-tools'),
    (Join-Path $env:USERPROFILE 'AppData\Local\face-web-tools')
    (Join-Path $env:USERPROFILE 'AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\Local\face-web-tools')
) | Select-Object -Unique
$toolsPath = $null
foreach ($candidate in $candidatePaths) {
    if (Test-Path -LiteralPath (Join-Path $candidate 'mysql-8.0.46-winx64\bin\mysqld.exe')) {
        $toolsPath = $candidate
        break
    }
}
if (-not $toolsPath) {
    throw ('MySQL executable not found. Checked: ' + ($candidatePaths -join ', ') + '. No database was initialized or changed.')
}
$mysqlRoot = Join-Path $toolsPath 'mysql-8.0.46-winx64'
$mysqlData = Join-Path $toolsPath 'face-web-mysql-data'
$mysqlLog = Join-Path $toolsPath 'face-web-mysql-error.log'
if (-not (Test-Path -LiteralPath (Join-Path $mysqlData 'mysql'))) {
    throw "Existing project data directory was not found: $mysqlData. Refusing to initialize a new database."
}
$server = Start-Process -FilePath (Join-Path $mysqlRoot 'bin\mysqld.exe') -WindowStyle Hidden -PassThru -ArgumentList @(
    "--basedir=`"$mysqlRoot`"", "--datadir=`"$mysqlData`"", '--bind-address=127.0.0.1',
    '--port=3306', '--mysqlx=0', "--log-error=`"$mysqlLog`"", '--character-set-server=utf8mb4'
)
# 포트가 요청을 받을 준비가 됐는지 확인한 뒤 종료한다.
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    if (Test-ProjectPort) {
        Write-Host 'Project MySQL is ready at 127.0.0.1:3306.'
        return
    }
    if ($server.HasExited) { throw "MySQL stopped during startup. Check: $mysqlLog" }
    Start-Sleep -Milliseconds 250
}
throw "MySQL startup timed out. Check: $mysqlLog"
