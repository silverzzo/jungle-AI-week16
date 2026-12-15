[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 5001,

    [ValidateRange(1, 65535)]
    [int]$MongoPort = 27017
)

$ErrorActionPreference = 'Stop'

# MCP 로그 창 자동 실행: $true = ON, $false = OFF
$showMcpLog = $true
$mcpLogProcess = $null

function Start-McpLogWindow {
    $watch = {
        $Host.UI.RawUI.WindowTitle = 'Jungle Board - MCP Log'
        $directory = if ($env:BOARD_LOG_DIR) { $env:BOARD_LOG_DIR } else { '.\logs' }
        $path = Join-Path $directory 'mcp.log'
        Write-Host "MCP log | $path | Waiting for requests..." -ForegroundColor Cyan
        $tail = 0
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            # 파일이 생성되는 순간 기록된 첫 요청도 표시합니다.
            $tail = 10
            while (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
                Start-Sleep -Milliseconds 300
            }
        }
        Get-Content -LiteralPath $path -Encoding UTF8 -Tail $tail -Wait
    }
    $shell = if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh.exe' } else { 'powershell.exe' }
    $command = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($watch.ToString()))
    Start-Process -FilePath (Join-Path $PSHOME $shell) -WorkingDirectory $PSScriptRoot -WindowStyle Normal -ArgumentList '-NoProfile','-EncodedCommand',$command -PassThru
}

if (-not $env:MONGODB_URI -or $PSBoundParameters.ContainsKey('MongoPort')) {
    $useLocalMongo = $true
    $mongoUri = "mongodb://127.0.0.1:$MongoPort"
} else {
    $useLocalMongo = $false
    $mongoUri = $env:MONGODB_URI
}

function Test-MongoConnection {
    & $pythonExecutable -c @'
import sys
from pymongo import MongoClient
from pymongo.errors import PyMongoError

try:
    with MongoClient(sys.argv[1], serverSelectionTimeoutMS=750) as client:
        client.admin.command('ping')
except PyMongoError:
    sys.exit(1)
'@ $mongoUri
    return $LASTEXITCODE -eq 0
}

function Test-ListeningPort([int]$LocalPort) {
    $listeners = Get-NetTCPConnection -State Listen -LocalPort $LocalPort -ErrorAction SilentlyContinue
    return $null -ne $listeners
}

$previousMongoUri = $env:MONGODB_URI
$previousAgentBoardUrl = $env:AGENT_BOARD_URL
Push-Location -LiteralPath $PSScriptRoot
try {
    $venvActivation = Join-Path $PSScriptRoot '.venv\Scripts\Activate.ps1'
    $pythonExecutable = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $venvActivation) -or -not (Test-Path -LiteralPath $pythonExecutable)) {
        throw '가상환경 .venv가 없습니다. 프로젝트 폴더에서 python -m venv .venv를 실행해 주세요.'
    }

    if (Test-ListeningPort $Port) {
        throw "Flask 포트 $Port 가 사용 중입니다. .\start.ps1 -Port 5002처럼 다른 포트를 지정해 주세요."
    }
    if ($useLocalMongo -and $Port -eq $MongoPort) {
        throw 'Flask와 MongoDB에 서로 다른 포트를 지정해 주세요.'
    }

    & $venvActivation
    & $pythonExecutable -c 'import flask, pymongo, openai, tiktoken, kiwipiepy'
    if ($LASTEXITCODE -ne 0) {
        throw '의존성을 불러오지 못했습니다. python -m pip install -r requirements.txt를 실행해 주세요.'
    }

    if (Test-MongoConnection) {
        Write-Host '실행 중인 MongoDB를 사용합니다.'
    } elseif (-not $useLocalMongo) {
        throw 'MONGODB_URI에 설정된 MongoDB에 연결하지 못했습니다.'
    } else {
        if (Test-ListeningPort $MongoPort) {
            throw "MongoDB 포트 $MongoPort 에서 연결을 확인하지 못했습니다. 포트에서 실행 중인 서비스를 확인해 주세요."
        }
        $mongod = Get-Command mongod.exe -CommandType Application -ErrorAction SilentlyContinue
        if (-not $mongod) {
            throw 'mongod.exe를 찾지 못했습니다. MongoDB 설치 경로의 bin 폴더가 PATH에 포함되어 있는지 확인해 주세요.'
        }

        $dataPath = Join-Path $PSScriptRoot '.mongo-data'
        $logPath = Join-Path $dataPath 'mongod.log'
        New-Item -ItemType Directory -Force -Path $dataPath | Out-Null

        $mongoArguments = @(
            '--bind_ip', '127.0.0.1', '--port', $MongoPort,
            '--dbpath', ('"{0}"' -f $dataPath),
            '--logpath', ('"{0}"' -f $logPath), '--logappend'
        )
        $mongoProcess = Start-Process -FilePath $mongod.Source -ArgumentList $mongoArguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
        $mongoReady = $false
        $deadline = (Get-Date).AddSeconds(15)
        do {
            $mongoReady = Test-MongoConnection
            if ($mongoReady -or $mongoProcess.HasExited) { break }
            Start-Sleep -Milliseconds 250
        } while ((Get-Date) -lt $deadline)

        if (-not $mongoReady) {
            throw "MongoDB 시작에 실패했습니다. 로그 파일을 확인해 주세요. $logPath"
        }
        Write-Host "MongoDB를 시작했습니다. 데이터 경로는 $dataPath 입니다."
    }

    if ($showMcpLog) {
        try {
            $mcpLogProcess = Start-McpLogWindow
        } catch {
            Write-Warning "MCP 로그 창을 열지 못했습니다. $_"
        }
    }
    $env:MONGODB_URI = $mongoUri
    if (-not $env:AGENT_BOARD_URL) {
        $env:AGENT_BOARD_URL = "http://127.0.0.1:$Port"
    }
    & $pythonExecutable -m flask --app 'app:create_server_app()' run --no-reload --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) {
        throw "Flask가 종료 코드 $LASTEXITCODE 를 반환했습니다."
    }
} finally {
    $env:MONGODB_URI = $previousMongoUri
    $env:AGENT_BOARD_URL = $previousAgentBoardUrl
    Pop-Location
    if ($mcpLogProcess -and -not $mcpLogProcess.HasExited) {
        $mcpLogProcess.Kill()
    }
}

