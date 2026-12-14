[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 5001,

    [ValidateRange(1, 65535)]
    [int]$MongoPort = 27017
)

$ErrorActionPreference = 'Stop'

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

    $env:MONGODB_URI = $mongoUri
    & $pythonExecutable -m flask --app 'app:create_server_app()' run --no-reload --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) {
        throw "Flask가 종료 코드 $LASTEXITCODE 를 반환했습니다."
    }
} finally {
    $env:MONGODB_URI = $previousMongoUri
    Pop-Location
}

