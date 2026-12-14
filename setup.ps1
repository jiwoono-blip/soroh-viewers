# 소로 방문자 숫자 자동 갱신 — 처음 연결(또는 다시 연결)할 때 이 PC에서 한 번 실행
#   powershell -ExecutionPolicy Bypass -File C:\Users\highc\tools\soroh-viewers\setup.ps1
# 하는 일: ① 통계 전용 카페24 앱 인증(브라우저 승인) ② 토큰 암호화해 token.enc로 저장
#          ③ 앱 열쇠·암호 키를 GitHub 저장소 비밀값으로 등록 ④ 올리고 첫 갱신 실행
# 열쇠 값은 화면에 출력하지 않습니다.
$ErrorActionPreference = 'Stop'
$repo   = 'jiwoono-blip/soroh-viewers'
$here   = Split-Path -Parent $MyInvocation.MyCommand.Path
$cfgDir = Join-Path $HOME '.config\soroh\viewers'
$cfg    = Join-Path $cfgDir 'cafe24.json'
$auth   = 'C:\Users\highc\OneDrive\Desktop\Marketing_Agent\tools\cafe24_mcp\auth.py'

New-Item -ItemType Directory -Force $cfgDir | Out-Null
if (-not (Test-Path $cfg)) {
  [IO.File]::WriteAllText($cfg, '{ "mall_id": "soroh", "client_id": "REPLACE_CLIENT_ID", "client_secret": "REPLACE_CLIENT_SECRET", "redirect_uri": "https://soroh.kr" }')   # BOM 없이
}
$c = Get-Content $cfg -Raw -Encoding utf8 | ConvertFrom-Json
if ($c.client_id -like 'REPLACE*' -or $c.client_secret -like 'REPLACE*') {
  Write-Host "새 앱의 Client ID·Client Secret을 메모장에 넣고 저장한 뒤 이 스크립트를 다시 실행하세요: $cfg"
  Start-Process notepad.exe $cfg
  exit 0
}

# ① 인증 (통계 읽기 권한만)
$env:SOROH_CONFIG_DIR = $cfgDir
$env:SOROH_SCOPES = 'mall.read_analytics'
python $auth
if ($LASTEXITCODE -ne 0) { throw '카페24 인증 실패' }

# ② 토큰 암호화
$openssl = (Get-Command openssl -ErrorAction SilentlyContinue).Source
if (-not $openssl) { $openssl = 'C:\Program Files\Git\usr\bin\openssl.exe' }
$bytes = New-Object byte[] 48; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$env:ENC_KEY = [Convert]::ToBase64String($bytes)
& $openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -a -pass env:ENC_KEY -in (Join-Path $cfgDir 'cafe24-token.json') -out (Join-Path $here 'token.enc')
if ($LASTEXITCODE -ne 0) { throw '토큰 암호화 실패' }

# ③ 저장소 비밀값
gh secret set CAFE24_MALL_ID       -R $repo --body $c.mall_id
gh secret set CAFE24_CLIENT_ID     -R $repo --body $c.client_id
gh secret set CAFE24_CLIENT_SECRET -R $repo --body $c.client_secret
gh secret set ENC_KEY              -R $repo --body $env:ENC_KEY
Remove-Item Env:ENC_KEY

# ④ 올리고 첫 갱신
Set-Location $here
git pull --rebase --quiet
git add token.enc
git commit -m 'connect cafe24 token' --quiet
git push --quiet
gh workflow run update-viewers -R $repo
Write-Host '완료 — 1~2분 뒤 https://github.com/jiwoono-blip/soroh-viewers/actions 에서 초록 체크를 확인하세요.'
