# 강한 매수 시그널 스크리너 (코스피·코스닥, 일봉)

## 조건 (2026-12-21 확정)
- **60일 신고가:** 당일 고가 > 직전 60거래일 최고가. 종가 기준(당일 종가 > 직전 60거래일 최고 종가)도 함께 셉니다.
- **골든크로스:** 5일 이동평균이 20일 이동평균을 상향 돌파 (전일 5MA ≤ 20MA, 당일 5MA > 20MA).
- **시그널:** 최근 5거래일 안에 두 조건이 각각 한 번 이상 나옴 (같은 날이 아니어도 됨, 신고가는 고가 기준).
- **거래량 확인:** 두 조건이 창 안에서 처음 다 갖춰진 날의 거래량이 직전 20일 평균의 2배 이상일 때만 인정 (이후 신고가를 다시 써도 그대로 유지).
- 같은 날 둘 다 나온 경우는 `same_5` 열로 표시하고, 3거래일 창으로 센 수와 단계별 종목 수(골든크로스 → 신고가 → 둘 다 → 거래량)도 함께 보여 줍니다.

## 대상 종목
- 기본: 코스피200 구성종목 전부 + 코스닥150 중 시가총액 상위 100 (KRX에서 받음).
- KRX가 안 되면(지금은 KRX 로그인이 필요해 이쪽으로 감): 네이버 증권 시가총액 순위 기준 코스피 상위 200 + 코스닥 상위 100 (일반 주식만, 우선주 제외).
- 직접 지정: `--universe 종목.csv` (열: code,name,market).

## 설치
```
python3 -m pip install pandas requests tabulate pykrx
```

## 실행
마감 확정 모드 (15:35 이후 권장):
```
python3 screener.py
```
장중 잠정 모드 (15:00, 현재가를 당일 종가로 가정):
```
python3 screener.py --intraday
```
옵션: `--source naver|pykrx` (기본 naver), `--nh-window 60`, `--vol-mult 2`, `--out 폴더`.

## 결과
`output/` 폴더에 저장됩니다.
- `signals_YYYYMMDD[_intraday].md`: 시그널 표 (종목명, 코드, 시장, 종가, 등락률, 당일 거래량 배수, 처음 갖춰진 날과 그날 거래량 배수, 60일 고가 대비 위치 %, 골든크로스·신고가가 나온 날, 같은 날 여부)와 단계별 종목 수
- `all_YYYYMMDD[_intraday].csv`: 계산한 전 종목 값

## 데이터 소스
- **네이버 차트 일봉** (`fchart.stock.naver.com`): 기본 소스. 장중에는 마지막 봉이 진행 중인 당일 봉이라 장중 모드에 씁니다.
- **KRX** (`pykrx`, `data.krx.co.kr`): 지수 구성종목과 시가총액. 지금은 KRX 로그인(KRX_ID/KRX_PW 환경변수)이 필요할 수 있습니다. 장중 현재가는 주지 않습니다.

## 2026-12-21 확인한 접근 상태 (Claude 클라우드 작업 환경)
- 작업 환경 셸: KRX, 네이버 차트, 야후 파이낸스 모두 네트워크 설정에서 막힘 (403).
- 클라우드 브라우저: 네이버 차트 주소는 차단 목록.
- 그래서 이 스크립트는 지금 이 클라우드 환경에서는 실제 시세로 돌지 못했고, 시험 데이터로 계산 로직만 검증했습니다.
- 인터넷이 열린 곳(개인 PC, GitHub Actions 같은 실행 환경)에서는 그대로 돌 것으로 보지만 아직 실제로 돌려 보지는 않았습니다.

## GitHub Actions 자동 실행
`.github/workflows/screener.yml`
- 평일 하루 한 번 오전(10:30 KST, 예비 12:00)에 시작해서 기다렸다가 14:50 KST 장중 잠정, 16:00 KST 마감 확정을 돌립니다. GitHub 예약 시작이 몇 시간 늦어도 실행 시각은 지켜집니다 (15:30 이후에 시작하면 잠정은 건너뜀).
- 휴장일에는 최신 일봉이 오늘 날짜가 아니라서 결과 파일을 만들지 않습니다.
- 결과는 저장소의 `output/` 폴더에 커밋됩니다.
- 수동 실행: `run-now.txt` 내용을 바꿔 올리기 (내용에 intraday가 있으면 잠정, 없으면 확정), 또는 Actions 탭 → Run workflow.

## 결과 읽기 (공개 주소, 로그인 없이)
- 잠정: `https://raw.githubusercontent.com/deansjoh-beep/stockscreener/main/output/signals_YYYYMMDD_intraday.md`
- 확정: `https://raw.githubusercontent.com/deansjoh-beep/stockscreener/main/output/signals_YYYYMMDD.md`
- 파일이 올라간 뒤 공개 주소에 보이기까지 몇 분 걸릴 수 있습니다.
