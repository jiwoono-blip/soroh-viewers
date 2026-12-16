"""소로 상세페이지 방문자 플로팅 숫자 갱신 (GitHub Actions에서 매일 실행).

카페24 통계(visitors/unique) 최근 7일(어제까지) 순방문자 일별 합을 data.json에 씁니다.
카페24 토큰은 token.enc(ENC_KEY로 암호화)에 두고, 갱신할 때마다 새 토큰으로 바꿔 저장합니다.
필요한 저장소 비밀값: CAFE24_MALL_ID, CAFE24_CLIENT_ID, CAFE24_CLIENT_SECRET, ENC_KEY
"""
import base64
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN_ENC = os.path.join(HERE, "token.enc")
DATA = os.path.join(HERE, "data.json")


def openssl(args, data):
    return subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-pass", "env:ENC_KEY"] + args,
                          input=data, capture_output=True, check=True).stdout


def http(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    # 하루 여러 번 실행(예약 여러 개 + PC 백업): 어제까지 값이 이미 있으면 토큰도 건드리지 않고 끝냄
    yday = (datetime.now(KST).date() - timedelta(days=1)).isoformat()
    try:
        with open(DATA, encoding="utf-8") as f:
            if json.load(f).get("to") == yday and os.environ.get("FORCE") != "1":
                print(f"이미 {yday}까지 갱신됨, 건너뜀")
                return
    except (OSError, ValueError):
        pass
    mall, cid, secret = os.environ["CAFE24_MALL_ID"], os.environ["CAFE24_CLIENT_ID"], os.environ["CAFE24_CLIENT_SECRET"]
    with open(TOKEN_ENC, "rb") as f:
        tok = json.loads(openssl(["-d", "-a"], f.read()))

    # 1) 토큰 갱신 — 카페24는 갱신할 때마다 refresh token을 새로 주므로 바로 저장
    basic = base64.b64encode(f"{cid}:{secret}".encode()).decode()
    form = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]}).encode()
    new = http(f"https://{mall}.cafe24api.com/api/v2/oauth/token", form,
               {"Authorization": "Basic " + basic, "Content-Type": "application/x-www-form-urlencoded"})
    with open(TOKEN_ENC, "wb") as f:
        f.write(openssl(["-a"], json.dumps(new).encode()))

    # 2) 최근 7일(어제까지) 순방문자 일별 합
    today = datetime.now(KST).date()
    end, start = today - timedelta(days=1), today - timedelta(days=7)
    q = urllib.parse.urlencode({"mall_id": mall, "shop_no": 1, "start_date": start.isoformat(), "end_date": end.isoformat(), "limit": 100})
    res = http("https://ca-api.cafe24data.com/visitors/unique?" + q, None,
               {"Authorization": "Bearer " + new["access_token"], "Content-Type": "application/json"})
    rows = res.get("unique") or []
    count = sum(int(r.get("unique_visit_count") or 0) for r in rows)
    if len(rows) < 7 or count <= 0:
        sys.exit(f"통계 행이 부족해 data.json을 바꾸지 않음 (행 {len(rows)}, 합 {count})")

    out = {"count": count, "from": start.isoformat(), "to": end.isoformat(),
           "updated": datetime.now(KST).isoformat(timespec="seconds"), "source": "cafe24 analytics visitors/unique (daily sum)"}
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
