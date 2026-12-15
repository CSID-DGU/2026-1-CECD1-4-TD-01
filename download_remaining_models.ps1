$remoteUser = "iot"
$remoteHost = "10.138.134.134"
$remoteBase = "/home/iot/onmom_mergeVer"
$localBase = "C:\Users\baak_jun\Documents\OnMOM\JetsonModels\2026-08-03\onmom_mergeVer"

Write-Host "===== OnMOM 모델 백업 스크립트 ====="
Write-Host "원격 호스트: $remoteUser@$remoteHost"
Write-Host "로컬 백업 경로: $localBase"
Write-Host "===================================="

# 백업 루트 폴더 생성
if (!(Test-Path -Path $localBase)) {
    New-Item -ItemType Directory -Path $localBase | Out-Null
}

# 다운로드할 원격 폴더 목록
$directories = @(
    "models/whisper",
    "models/voice_emotion",
    "models/supertonic3",
    "models/supertonic_int8",
    "models/piper",
    "models/vad",
    "models/backups",
    "room_vision/models",
    "rPPG/models"
)

foreach ($dir in $directories) {
    Write-Host "`n[$dir] 다운로드 시작..."
    
    $localParent = Join-Path -Path $localBase -ChildPath (Split-Path -Path $dir -Parent)
    $remotePath = "$remoteBase/$dir"
    
    # 로컬 부모 폴더가 없으면 생성
    if (!(Test-Path -Path $localParent)) {
        New-Item -ItemType Directory -Path $localParent -Force | Out-Null
    }

    # scp를 사용하여 재귀적으로 폴더 다운로드
    # (비밀번호를 요구하는 프롬프트가 터미널에 뜰 수 있습니다)
    $scpCmd = "scp -r ${remoteUser}@${remoteHost}:${remotePath} `"${localParent}`""
    Write-Host "> $scpCmd"
    Invoke-Expression $scpCmd
}

# supertonic3의 .cache 폴더 제거 (백업 제외 항목)
$cachePath = Join-Path -Path $localBase -ChildPath "models\supertonic3\.cache"
if (Test-Path -Path $cachePath) {
    Write-Host "`n[정리] supertonic3의 .cache 폴더를 삭제합니다."
    Remove-Item -Recurse -Force -Path $cachePath
}

Write-Host "`n===== 모든 다운로드 완료 ====="
Write-Host "이제 SHA-256 검증을 시작합니다..."

# SHA-256 해시 생성 및 MODEL_FILES.md 업데이트
$hashFile = Join-Path -Path $localBase -ChildPath "MODEL_FILES.md"
"## 모델 파일 SHA-256 검증 목록`n" | Out-File -FilePath $hashFile -Encoding utf8
"| File Path | SHA-256 Hash |" | Out-File -FilePath $hashFile -Append -Encoding utf8
"|---|---|" | Out-File -FilePath $hashFile -Append -Encoding utf8

Get-ChildItem -Path $localBase -Recurse -File | ForEach-Object {
    $relativePath = $_.FullName.Substring($localBase.Length + 1).Replace("\", "/")
    if ($relativePath -ne "MODEL_FILES.md") {
        Write-Host "해시 계산 중: $relativePath"
        $hash = (Get-FileHash -Path $_.FullName -Algorithm SHA256).Hash
        "| $relativePath | $hash |" | Out-File -FilePath $hashFile -Append -Encoding utf8
    }
}

Write-Host "`n[완료] 검증 결과가 '$hashFile'에 저장되었습니다."
Write-Host "이제 private GitHub main 브랜치에 MODEL_FILES.md를 커밋하고 푸시해 주세요!"
