#!/usr/bin/env python3
"""
코스피·코스닥 강한 매수 시그널 스크리너 (일봉)

조건 (2026-12-21 확정)
  1) 60일 신고가 : 당일 고가 > 직전 60거래일 최고가 (종가 기준도 함께 계산)
  2) 골든크로스  : 5일 이동평균이 20일 이동평균을 상향 돌파
                   (전일 5MA <= 20MA, 당일 5MA > 20MA)
  시그널 = 최근 5거래일 안에 1)과 2)가 각각 한 번 이상 (같은 날이 아니어도 됨)
           + 두 조건이 처음 다 갖춰진 날 거래량이 직전 20일 평균의 2배 이상
  같은 날 둘 다 나온 경우는 따로 표시, 3거래일 창으로 센 수도 함께 보고

사용법은 README.md 참고.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0"}
ETF_WORDS = ("KODEX", "TIGER", "KBSTAR", "RISE", "ACE", "SOL", "HANARO", "KOSEF",
             "ARIRANG", "PLUS", "KIWOOM", "TIMEFOLIO", "WOORI", "ETN", "레버리지", "인버스",
             "1Q", "BNK", "마이다스", "에셋플러스", "UNICORN", "TRUSTON", "FOCUS", "HK")

# ---------------------------------------------------------------- 조건 계산

def compute_signals(df: pd.DataFrame, nh_window: int = 60, fast: int = 5,
                    slow: int = 20, windows: tuple[int, ...] = (5, 3),
                    vol_mult: float = 2.0) -> dict | None:
    """df: index=날짜 오름차순, columns=Open, High, Low, Close, Volume.
    마지막 행이 기준일(장중 모드면 현재가를 종가로 가정한 미확정 봉).

    창 W(거래일)마다:
      gc_W   : 최근 W거래일 안에 5/20 골든크로스가 한 번 이상
      nh_W   : 최근 W거래일 안에 60일 신고가(고가 기준)가 한 번 이상
      both_W : 둘 다
      sig_W  : both_W 이고, 두 조건이 처음 다 갖춰진 날 거래량 >= 직전 20일 평균 x vol_mult
      same_W : 창 안에 두 조건이 같은 날 함께 나온 날이 있음
    """
    need = max(nh_window, slow) + max(windows) + 22
    if df is None or len(df) < need:
        return None
    d = df.copy()
    d["ma_f"] = d["Close"].rolling(fast).mean()
    d["ma_s"] = d["Close"].rolling(slow).mean()
    d["gc"] = (d["ma_f"].shift(1) <= d["ma_s"].shift(1)) & (d["ma_f"] > d["ma_s"])
    d["nh_high"] = d["High"] > d["High"].shift(1).rolling(nh_window).max()
    d["nh_close"] = d["Close"] > d["Close"].shift(1).rolling(nh_window).max()
    d["vol20"] = d["Volume"].shift(1).rolling(20).mean()
    d["volx"] = d["Volume"] / d["vol20"]

    last, prev = d.iloc[-1], d.iloc[-2]
    high_n = d["High"].iloc[-nh_window:].max()  # 기준일 포함 60거래일 최고가
    out = {
        "date": d.index[-1].strftime("%Y-%m-%d"),
        "close": float(last["Close"]),
        "chg_pct": round((last["Close"] / prev["Close"] - 1) * 100, 2),
        "vol_x20": round(float(last["volx"]), 2),
        "pos_vs_60d_high_pct": round(float(last["Close"] / high_n * 100), 1),
    }
    for w in windows:
        t = d.iloc[-w:]
        gc_days, nh_days = t.index[t["gc"]], t.index[t["nh_high"]]
        nhc_days = t.index[t["nh_close"]]
        both = len(gc_days) > 0 and len(nh_days) > 0
        # 두 조건이 창 안에서 처음 다 갖춰진 날 = 첫 골든크로스와 첫 신고가 중 늦은 날
        first = max(gc_days[0], nh_days[0]) if both else None
        volx_first = float(d.loc[first, "volx"]) if both else None
        both_c = len(gc_days) > 0 and len(nhc_days) > 0
        first_c = max(gc_days[0], nhc_days[0]) if both_c else None
        out.update({
            f"gc_{w}": len(gc_days) > 0,
            f"nh_{w}": len(nh_days) > 0,
            f"both_{w}": both,
            f"sig_{w}": both and volx_first >= vol_mult,
            f"same_{w}": bool((t["gc"] & t["nh_high"]).any()),
            f"sigc_{w}": both_c and float(d.loc[first_c, "volx"]) >= vol_mult,
            f"first_day_{w}": first.strftime("%m-%d") if both else "",
            f"first_volx_{w}": round(volx_first, 2) if both else None,
        })
    w0 = windows[0]
    t = d.iloc[-w0:]
    out["gc_dates"] = ",".join(i.strftime("%m-%d") for i in t.index[t["gc"]])
    out["nh_dates"] = ",".join(i.strftime("%m-%d") for i in t.index[t["nh_high"]])
    return out

# ---------------------------------------------------------------- 데이터 소스

def fetch_naver(code: str, count: int = 120) -> pd.DataFrame:
    """네이버 차트 일봉. 장중에는 마지막 행이 진행 중인 당일 봉(현재가)."""
    url = ("https://fchart.stock.naver.com/sise.nhn"
           f"?symbol={code}&timeframe=day&count={count}&requestType=0")
    r = requests.get(url, headers=UA, timeout=15)
    r.raise_for_status()
    rows = re.findall(r'data="([^"]+)"', r.text)
    recs = []
    for row in rows:
        p = row.split("|")
        recs.append((pd.Timestamp(p[0]), *map(float, p[1:6])))
    df = pd.DataFrame(recs, columns=["Date", "Open", "High", "Low", "Close", "Volume"])
    return df.set_index("Date")


def fetch_pykrx(code: str, start: str, end: str) -> pd.DataFrame:
    from pykrx import stock  # KRX 로그인(KRX_ID/KRX_PW 환경변수)이 필요할 수 있음
    df = stock.get_market_ohlcv(start, end, code)
    df = df.rename(columns={"시가": "Open", "고가": "High", "저가": "Low",
                            "종가": "Close", "거래량": "Volume"})
    df.index = pd.to_datetime(df.index)
    return df[["Open", "High", "Low", "Close", "Volume"]]

# ---------------------------------------------------------------- 대상 종목

def universe_pykrx(date: str, kosdaq_n: int = 100) -> list[tuple[str, str, str]]:
    """코스피200 구성종목 전부 + 코스닥150 중 시가총액 상위 kosdaq_n개."""
    from pykrx import stock
    out = [(c, stock.get_market_ticker_name(c), "KOSPI")
           for c in stock.get_index_portfolio_deposit_file("1028", date)]
    k150 = stock.get_index_portfolio_deposit_file("2203", date)
    cap = stock.get_market_cap(date, market="KOSDAQ")
    k150 = sorted(k150, key=lambda c: -float(cap["시가총액"].get(c, 0)))[:kosdaq_n]
    out += [(c, stock.get_market_ticker_name(c), "KOSDAQ") for c in k150]
    return out


def universe_naver_mcap(kospi_n: int = 200, kosdaq_n: int = 100) -> list[tuple[str, str, str]]:
    """네이버 증권 시가총액 순위에서 일반 주식만(ETF·ETN·리츠 등 제외, 우선주 제외) 상위 N."""
    out = []
    for mkt, n in (("KOSPI", kospi_n), ("KOSDAQ", kosdaq_n)):
        got, page = [], 1
        while len(got) < n and page <= 15:
            url = f"https://m.stock.naver.com/api/stocks/marketValue/{mkt}?page={page}&pageSize=100"
            stocks = requests.get(url, headers=UA, timeout=15).json().get("stocks", [])
            if not stocks:
                break
            for st in stocks:
                code, name = st.get("itemCode", ""), st.get("stockName", "")
                if st.get("stockEndType") != "stock" or len(code) != 6 or code[-1] != "0":
                    continue
                if any(w in name for w in ETF_WORDS):
                    continue
                got.append((code, name, mkt))
            page += 1
            time.sleep(0.2)
        out += got[:n]
    return out


def universe_csv(path: str) -> list[tuple[str, str, str]]:
    u = pd.read_csv(path, dtype=str)
    return list(zip(u["code"].str.zfill(6), u["name"], u["market"]))

# ---------------------------------------------------------------- 실행

def main() -> int:
    ap = argparse.ArgumentParser(description="신고가 + 5/20 골든크로스 스크리너")
    ap.add_argument("--source", choices=["naver", "pykrx"], default="naver")
    ap.add_argument("--universe", default="auto",
                    help="auto | pykrx | naver | CSV 경로(code,name,market)")
    ap.add_argument("--intraday", action="store_true",
                    help="장중 실행: 현재가를 당일 종가로 가정 (결과는 미확정)")
    ap.add_argument("--nh-window", type=int, default=60)
    ap.add_argument("--vol-mult", type=float, default=2.0)
    ap.add_argument("--out", default=str(Path(__file__).parent / "output"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--diag", action="store_true", help="데이터 소스 접속 점검만 하고 종료")
    ap.add_argument("--require-today", action="store_true",
                    help="기준일이 오늘(한국 날짜)이 아니면 휴장일로 보고 파일을 쓰지 않음")
    a = ap.parse_args()

    if a.diag:
        for url in ("https://finance.naver.com/sise/sise_market_sum.naver?sosok=0&page=1",
                    "https://fchart.stock.naver.com/sise.nhn?symbol=005930&timeframe=day&count=3&requestType=0",
                    "https://m.stock.naver.com/api/stocks/marketValue/KOSPI?page=1&pageSize=5",
                    "https://api.stock.naver.com/chart/domestic/item/005930/day?startDateTime=202612010000&endDateTime=202612222359"):
            try:
                r = requests.get(url, headers=UA, timeout=15)
                body = r.content[:400].decode(r.encoding or "utf-8", "ignore").replace("\n", " ")
                print(f"[diag] {r.status_code} {len(r.content)}B {url}\n        {body}")
            except Exception as e:
                print(f"[diag] ERR {url} {e!r}")
        return 0

    today = dt.date.today()
    t0 = time.time()

    # 대상 종목
    if a.universe.endswith(".csv"):
        uni, uni_note = universe_csv(a.universe), f"CSV {a.universe}"
    else:
        uni, uni_note = [], ""
        if a.universe in ("auto", "pykrx"):
            try:
                uni = universe_pykrx(today.strftime("%Y%m%d"))
                uni_note = "코스피200 구성종목 + 코스닥150 중 시총 상위 100 (KRX)"
            except Exception as e:
                print(f"[경고] KRX 지수 구성종목 실패: {e!r}", file=sys.stderr)
        if not uni:
            uni = universe_naver_mcap()
            uni_note = "시총 상위 코스피 200 + 코스닥 100 (네이버, ETF·ETN·우선주 제외)"
    print(f"대상 {len(uni)}종목 · {uni_note}", file=sys.stderr)
    if not uni:
        print("[오류] 대상 종목을 하나도 받지 못했습니다. --diag로 접속을 점검하세요.", file=sys.stderr)
        return 2

    start = (today - dt.timedelta(days=200)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")

    def one(item):
        code, name, mkt = item
        try:
            df = fetch_naver(code) if a.source == "naver" else fetch_pykrx(code, start, end)
            if a.source == "pykrx" and a.intraday:
                print("[경고] pykrx는 장중 현재가를 주지 않습니다", file=sys.stderr)
            res = compute_signals(df, nh_window=a.nh_window, vol_mult=a.vol_mult)
            if res:
                res.update(code=code, name=name, market=mkt)
            return res
        except Exception as e:
            return {"code": code, "name": name, "market": mkt, "error": repr(e)[:120]}

    with cf.ThreadPoolExecutor(a.workers) as ex:
        rows = [r for r in ex.map(one, uni) if r]
    res = pd.DataFrame(rows)
    errs = res[res.get("error").notna()] if "error" in res else res.iloc[0:0]
    ok = res[res.get("error").isna()] if "error" in res else res

    cols = ["name", "code", "market", "close", "chg_pct", "vol_x20", "first_day_5", "first_volx_5",
            "pos_vs_60d_high_pct", "gc_dates", "nh_dates", "same_5"]
    base = ok["date"].mode().iat[0] if len(ok) else "-"
    mode = "장중(현재가=종가 가정, 미확정)" if a.intraday else "종가 확정"

    today_s = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d")
    if a.require_today and base != today_s:
        print(f"[휴장] 최신 일봉이 {base}이고 오늘은 {today_s}라 결과를 쓰지 않습니다.", file=sys.stderr)
        return 3

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    stamp = base.replace("-", "") + ("_intraday" if a.intraday else "")
    ok.to_csv(out / f"all_{stamp}.csv", index=False, encoding="utf-8-sig")

    def funnel(w):
        return (f"- 최근 {w}거래일: 계산 {len(ok)} → 골든크로스 {int(ok[f'gc_{w}'].sum())}"
                f" · 60일 신고가 {int(ok[f'nh_{w}'].sum())} → 둘 다 {int(ok[f'both_{w}'].sum())}"
                f" → 거래량 {a.vol_mult:g}배 이상 {int(ok[f'sig_{w}'].sum())}"
                f" (그중 같은 날 둘 다 {int((ok[f'sig_{w}'] & ok[f'same_{w}']).sum())})"
                f" · 종가 기준 신고가로 세면 {int(ok[f'sigc_{w}'].sum())}")

    sig = ok[ok["sig_5"]].sort_values("first_volx_5", ascending=False)
    body = sig[cols].to_markdown(index=False) if len(sig) else "없음"
    md = [f"# 매수 시그널 스크린 · 기준일 {base} · {mode}",
          f"대상: {uni_note} · 계산 {len(ok)}종목 · 실패 {len(errs)}종목 · {time.time()-t0:.0f}초",
          "", f"## 시그널 (최근 5거래일 안에 60일 신고가[고가] + 5/20 골든크로스, "
          f"처음 갖춰진 날 거래량 {a.vol_mult:g}배 이상)", body,
          "", "same_5 = 같은 날 둘 다 나옴, first_day_5·first_volx_5 = 두 조건이 처음 다 갖춰진 날과 그날 거래량 배수",
          "", "## 단계별 종목 수", funnel(5), funnel(3)]
    text = "\n".join(md)
    (out / f"signals_{stamp}.md").write_text(text, encoding="utf-8")
    print(text)
    if len(errs):
        print("\n실패 예시:", errs.head(3)[["code", "error"]].to_dict("records"), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
