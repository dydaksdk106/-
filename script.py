"""
매일 장 마감 후 KRX '연기금등' 투자자 구분의 순매수/순매도 상위 종목을 정리해
이메일로 보내는 스크립트. GitHub Actions에서 매일 18:30(KST)에 실행된다.

주의: 국민연금 단독의 실시간 매매 내역은 공개되지 않는다. 여기서 쓰는
'연기금등' 구분은 국민연금·공무원연금·사학연금 등 공적 연기금을 합산한
KRX 공식 투자자 분류로, 국민연금만의 수치가 아닌 근사치다.
"""
import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText

from pykrx import stock

KST = timezone(timedelta(hours=9))
TOP_N = 10
INVESTOR = "연기금등"
DISCLAIMER = (
    "※ 국민연금 단독의 실시간 매매 데이터는 공개되지 않습니다. 이 리포트는 KRX 투자자별 "
    "매매동향의 '연기금등' 구분(국민연금·공무원연금·사학연금 등 공적 연기금 합산치) 기준이며, "
    "국민연금만의 수치가 아닌 근사치입니다."
)


def get_trading_date():
    now = datetime.now(KST)
    return now.strftime("%Y%m%d"), now.strftime("%Y-%m-%d (%a)")


def fetch_report(date_str):
    net = stock.get_market_net_purchases_of_equities_by_ticker(
        date_str, date_str, market="ALL", investor=INVESTOR
    )
    if net is None or net.empty:
        return None

    try:
        change = stock.get_market_price_change_by_ticker(date_str, date_str, market="ALL")
        if "등락률" in change.columns:
            net = net.join(change[["등락률"]], how="left")
    except Exception:
        pass

    if "등락률" not in net.columns:
        net["등락률"] = None

    return net


def fmt_rows(df):
    lines = []
    for _, row in df.iterrows():
        name = row.get("종목명", "?")
        amount_eok = row["순매수거래대금"] / 100_000_000
        change = row.get("등락률")
        change_str = f"{change:+.2f}%" if change is not None else "N/A"
        lines.append(f"  - {name}: {amount_eok:,.1f}억원 (등락률 {change_str})")
    return "\n".join(lines) if lines else "  (해당 없음)"


def build_email_body(date_display, df):
    if df is None:
        return (
            f"[{date_display}] 오늘은 휴장일이거나 거래 데이터가 없습니다.\n\n{DISCLAIMER}"
        )

    df = df.sort_values("순매수거래대금", ascending=False)
    buys = df.head(TOP_N)
    sells = df.sort_values("순매수거래대금", ascending=True).head(TOP_N)

    body = (
        f"[{date_display}] 연기금등 순매수 상위 {TOP_N}종목\n"
        f"{fmt_rows(buys)}\n\n"
        f"[{date_display}] 연기금등 순매도 상위 {TOP_N}종목\n"
        f"{fmt_rows(sells)}\n\n"
        f"{DISCLAIMER}"
    )
    return body


def send_email(subject, body):
    sender = os.environ["NAVER_EMAIL"]
    password = os.environ["NAVER_APP_PASSWORD"]
    receiver = os.environ.get("TO_EMAIL", sender)

    msg = MIMEText(body, _charset="utf-8")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = receiver

    with smtplib.SMTP_SSL("smtp.naver.com", 465) as server:
        server.login(sender, password)
        server.sendmail(sender, [receiver], msg.as_string())


def main():
    date_str, date_display = get_trading_date()
    df = fetch_report(date_str)
    body = build_email_body(date_display, df)
    subject = f"[연기금 매매동향] {date_display}"
    send_email(subject, body)
    print(body)


if __name__ == "__main__":
    main()
