import datetime
from zoneinfo import ZoneInfo

import gspread
import streamlit as st
from google.oauth2.service_account import Credentials

st.set_page_config(page_title="승리의알찬하루!", page_icon="🐱", layout="centered")

st.markdown(
    """
    <style>
    .main { background-color: #fffaf0; }
    h1 { color: #e67e22; text-align: center; font-family: 'Arial', sans-serif; }
    .stButton>button {
        background-color: #f39c12; color: white;
        border-radius: 20px; font-weight: bold; border: none;
    }
    .stButton>button:hover { background-color: #d35400; color: white; }
    </style>
""",
    unsafe_allow_html=True,
)

TASK_POINT = 10   # 숙제 체크 1개당 점수
BOOK_POINT = 50   # 독서인증 1권당 점수
DAYS = ["월", "화", "수", "목", "금", "주간"]
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
ss = st.session_state


# ---------- 구글 시트 연결 ----------
def to_bool(v):
    return v is True or str(v).strip().upper() == "TRUE"


def to_int(v, default):
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return default


@st.cache_resource
def get_spreadsheet():
    creds = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]), scopes=SCOPES
    )
    return gspread.authorize(creds).open_by_key(st.secrets["sheet_id"])


def write_ranges(items):
    """items = [(범위, 값들), ...] 를 한 번에 시트에 쓰기"""
    body = {
        "valueInputOption": "USER_ENTERED",
        "data": [{"range": r, "values": v} for r, v in items],
    }
    get_spreadsheet().values_batch_update(body=body)


def load_all():
    sh = get_spreadsheet()
    subjects = [
        r for r in sh.worksheet("과목설정").get_all_records() if to_bool(r["사용여부"])
    ]
    subjects.sort(key=lambda r: int(r["순서"]))
    daily = sh.worksheet("일일숙제1").get_all_records()
    books = sh.worksheet("독서인증").get_all_records()
    summary = sh.worksheet("포인트요약").get_all_records()

    ss.subjects = [
        {
            "id": r["과목ID"],
            "name": r["과목명"],
            "point": to_int(r.get("체크당포인트"), TASK_POINT),
            "days": [to_bool(r[d]) if d in r else True for d in DAYS],
        }
        for r in subjects
    ]
    ss.daily_rows = {}
    for idx, r in enumerate(daily):
        sid = r["과목ID"]
        ss.daily_rows[sid] = idx + 2
        for k in range(1, 7):
            ss[f"chk_{sid}_{k}"] = to_bool(r.get(f"체크{k}"))

    ss.books = []
    for idx, r in enumerate(books):
        name = str(r.get("독서인증", "")).strip()
        if not name:
            continue
        i = len(ss.books)
        ss.books.append({"row": idx + 2, "name": name})
        ss[f"book_{i}"] = to_bool(r.get("완료"))
        ss[f"bdate_{i}"] = str(r.get("완료날짜", "") or "")
        ss[f"settled_{i}"] = to_bool(r.get("정산"))

    ss.base_points = int(float(summary[0]["지난주까지누적"]))

    # 상점 상품 불러오기
    shop_rows = sh.worksheet("상점").get_all_records()
    ss.shop_items = [
        {"name": str(r["상품명"]).strip(), "price": int(float(r["가격"]))}
        for r in shop_rows
        if str(r.get("상품명", "")).strip() and to_bool(r.get("사용여부", True))
    ]

    # 최근 구매기록 불러오기 (최신 10개)
    buy_rows = sh.worksheet("구매기록").get_all_records()
    history = [
        {"date": str(r.get("날짜", "")), "name": r["상품명"], "price": r["가격"]}
        for r in buy_rows
        if str(r.get("상품명", "")).strip()
    ]
    ss.purchases = history[::-1][:10]


try:
    if "loaded" not in ss:
        load_all()
        ss.loaded = True
except Exception as e:
    st.error("구글 시트를 불러오지 못했어요. 설정을 확인해 주세요.")
    st.exception(e)
    st.stop()


# ---------- 계산 ----------
def count_tasks():
    return sum(
        1
        for s in ss.subjects
        for k in range(1, 7)
        if s["days"][k - 1] and ss.get(f"chk_{s['id']}_{k}", False)
    )


def
