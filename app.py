import datetime
import hashlib
import hmac
from zoneinfo import ZoneInfo

import gspread
import streamlit as st
from google.oauth2.service_account import Credentials

st.set_page_config(page_title="알찬하루!", page_icon="🐱", layout="centered")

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
    footer { visibility: hidden; }
    #MainMenu { visibility: hidden; }
    [data-testid="stToolbar"] { visibility: hidden; }
    </style>
""",
    unsafe_allow_html=True,
)

TASK_POINT = 10   # 숙제 체크 1개당 점수
BOOK_POINT = 50   # 독서인증 1권당 점수
DAYS = ["월", "화", "수", "목", "금", "주간"]
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
ss = st.session_state

# ---------- 로그인 ----------
USERS = st.secrets["users"]


def make_token(uid):
    key = st.secrets["gcp_service_account"]["private_key"].encode()
    msg = f"{uid}:{USERS[uid]['password']}".encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()[:32]


def set_user(uid):
    ss.user_id = uid
    ss.user_name = USERS[uid]["name"]
    ss.sheet_id = USERS[uid]["sheet_id"]


def do_login():
    uid = ss.get("login_uid")
    pw = ss.get("login_pw", "")
    if uid in USERS and pw == str(USERS[uid]["password"]):
        set_user(uid)
        st.query_params["u"] = uid
        st.query_params["k"] = make_token(uid)
    else:
        ss.login_error = True


def do_logout():
    for k in list(ss.keys()):
        del ss[k]
    st.query_params.clear()


# 주소에 로그인 정보가 있으면 자동 로그인
if "user_id" not in ss:
    _u = st.query_params.get("u")
    _k = st.query_params.get("k")
    if _u in USERS and _k and hmac.compare_digest(str(_k), make_token(_u)):
        set_user(_u)

if "user_id" not in ss:
    st.title("🐾 알찬 하루! 🐱")
    with st.form("login_form"):
        st.selectbox(
            "누구예요?",
            list(USERS.keys()),
            format_func=lambda x: USERS[x]["name"],
            key="login_uid",
        )
        st.text_input("비밀번호", type="password", key="login_pw")
        st.form_submit_button("로그인", on_click=do_login)
    if ss.pop("login_error", False):
        st.error("비밀번호가 틀렸어요 😿")
    st.stop()



# ---------- 구글 시트 연결 ----------
def to_bool(v):
    return v is True or str(v).strip().upper() == "TRUE"


def to_int(v, default):
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return default


@st.cache_resource
def get_spreadsheet(sheet_id):
    creds = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]), scopes=SCOPES
    )
    return gspread.authorize(creds).open_by_key(sheet_id)


def write_ranges(items):
    """items = [(범위, 값들), ...] 를 한 번에 시트에 쓰기"""
    body = {
        "valueInputOption": "USER_ENTERED",
        "data": [{"range": r, "values": v} for r, v in items],
    }
    get_spreadsheet(ss.sheet_id).values_batch_update(body=body)


def load_all():
    sh = get_spreadsheet(ss.sheet_id)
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

    ss.base_points = to_int(summary[0]["지난주까지누적"], 0)

    # 상점 상품 불러오기
    shop_rows = sh.worksheet("상점").get_all_records()
    ss.shop_items = [
        {"name": str(r["상품명"]).strip(), "price": to_int(r["가격"], 0)}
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


def task_points():
    return sum(
        s["point"]
        for s in ss.subjects
        for k in range(1, 7)
        if s["days"][k - 1] and ss.get(f"chk_{s['id']}_{k}", False)
    )


def count_new_books():
    return sum(
        1
        for i in range(len(ss.books))
        if ss[f"book_{i}"] and not ss[f"settled_{i}"]
    )


# ---------- 버튼/체크박스 동작 ----------
def on_task_change(sid, k):
    row = ss.daily_rows[sid]
    col = chr(ord("B") + k)  # k=1 -> C
    write_ranges([(f"'일일숙제1'!{col}{row}", [[ss[f"chk_{sid}_{k}"]]])])


def on_book_change(i):
    row = ss.books[i]["row"]
    done = ss[f"book_{i}"]
    today = datetime.datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d")
    ss[f"bdate_{i}"] = today if done else ""
    write_ranges(
        [
            (f"'독서인증'!B{row}", [[done]]),
            (f"'독서인증'!C{row}", [[today if done else ""]]),
        ]
    )


def weekly_settle():
    add = task_points() + count_new_books() * BOOK_POINT
    new_base = ss.base_points + add

    items = [("'포인트요약'!C2", [[new_base]])]
    for sid, row in ss.daily_rows.items():
        items.append((f"'일일숙제1'!C{row}:H{row}", [[False] * 6]))
        for k in range(1, 7):
            ss[f"chk_{sid}_{k}"] = False
    for i, b in enumerate(ss.books):
        if ss[f"book_{i}"] and not ss[f"settled_{i}"]:
            items.append((f"'독서인증'!D{b['row']}", [[True]]))
            ss[f"settled_{i}"] = True

    write_ranges(items)
    ss.base_points = new_base
    ss.show_reset_msg = add


def buy_item(name, price):
    sh = get_spreadsheet(ss.sheet_id)
    base_now = to_int(sh.worksheet("포인트요약").acell("C2").value, 0)
    weekly = task_points() + count_new_books() * BOOK_POINT
    if base_now + weekly < price:
        ss.shop_msg = ("error", "포인트가 부족해요 😿")
        return

    new_base = base_now - price
    today = datetime.datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d")
    sh.worksheet("포인트요약").update_acell("C2", new_base)
    sh.worksheet("구매기록").append_row(
        [today, name, price], value_input_option="USER_ENTERED"
    )
    ss.base_points = new_base
    ss.purchases.insert(0, {"date": today, "name": name, "price": price})
    ss.purchases = ss.purchases[:10]
    ss.shop_msg = ("success", f"🎉 '{name}' 교환 완료! -{price}P")


def refresh():
    ss.pop("loaded", None)


# ---------- 화면 ----------
st.title(f"🐾 냐옹이와 함께하는 {ss.user_name}의 일정! 🐱")
st.markdown(
    "<p style='text-align: center; color: #7f8c8d;'>숙제를 완료하고 체크하면 고양이 생선 포인트가 쑥쑥! 🐟</p>",
    unsafe_allow_html=True,
)

total = ss.base_points + task_points() + count_new_books() * BOOK_POINT
c1, c2, c3 = st.columns([1, 2, 1])
with c2:
    st.metric(label="🐟 모은 생선 포인트", value=f"{total} P")
    st.caption(f"지난주까지 {ss.base_points}P + 이번 주 {total - ss.base_points}P")

st.divider()

tabs = st.tabs(["🐱 이번 주 할일", "📚 독서인증", "🛍️ 포인트 상점"])

with tabs[0]:
    wd = datetime.datetime.now(ZoneInfo("Asia/Seoul")).weekday()  # 월=0 ... 일=6
    today_idx = wd if wd < 5 else -1
    day_tabs = st.tabs(
        [f"{d} ⭐" if i == today_idx else d for i, d in enumerate(DAYS)]
    )
    for k, dtab in enumerate(day_tabs, start=1):
        with dtab:
            is_week = DAYS[k - 1] == "주간"
            label = DAYS[k - 1] if is_week else f"{DAYS[k - 1]}요일"
            todays = [s for s in ss.subjects if s["days"][k - 1]]
            done = sum(1 for s in todays if ss.get(f"chk_{s['id']}_{k}", False))
            if not todays:
                st.info("여기엔 숙제가 없어요 😺")
                continue
            st.progress(done / len(todays), text=f"{label} {done}/{len(todays)} 완료")
            for s in todays:
                st.checkbox(
                    f"🐾 {s['name']}  (+{s['point']}P)",
                    key=f"chk_{s['id']}_{k}",
                    on_change=on_task_change,
                    args=(s["id"], k),
                )
            if done == len(todays):
                msg = (
                    "🎉 이번 주 숙제 끝! 냥이가 칭찬해요 🐱"
                    if is_week
                    else "🎉 오늘 일과 끝! 냥이가 칭찬해요 🐱"
                )
                st.success(msg)

with tabs[1]:
    st.write("책을 다 읽으면 체크해 주세요! 📖 +50P ")
    for i, b in enumerate(ss.books):
        label = f"📖 {b['name']}"
        if ss[f"bdate_{i}"]:
            label += f"  ({ss[f'bdate_{i}']})"
        st.checkbox(
            label,
            key=f"book_{i}",
            disabled=ss[f"settled_{i}"],
            on_change=on_book_change,
            args=(i,),
        )

with tabs[2]:
    st.write(f"🐟 지금 쓸 수 있는 포인트: **{total} P**")

    if "shop_msg" in ss:
        kind, text = ss.pop("shop_msg")
        if kind == "success":
            st.success(text)
        else:
            st.error(text)

    if not ss.shop_items:
        st.info("상점 탭에 상품이 아직 없어요. 구글 시트의 '상점' 탭에 추가해 주세요!")

    for idx, item in enumerate(ss.shop_items):
        left, right = st.columns([3, 1])
        left.markdown(f"**{item['name']}**  \n🐟 {item['price']} P")
        right.button(
            "교환",
            key=f"buy_{idx}",
            on_click=buy_item,
            args=(item["name"], item["price"]),
            disabled=total < item["price"],
        )

    st.divider()
    st.subheader("🧾 최근 교환 기록")
    if not ss.purchases:
        st.caption("아직 교환 기록이 없어요.")
    else:
        for p in ss.purchases:
            st.markdown(f"- **{p['name']}** (-{p['price']}P) · *{p['date']}*")

st.divider()

if "show_reset_msg" in ss:
    st.balloons()
    st.success(f"🎉 정산 완료! 이번 주 +{ss.pop('show_reset_msg')}P가 누적에 더해졌어요.")

col_r1, col_r2, col_r3 = st.columns(3)
with col_r1:
    st.button("🔄 시트 다시 불러오기", on_click=refresh)
with col_r2:
    st.button("🧹 이번 주 정산하고 초기화", on_click=weekly_settle)
with col_r3:
    st.button("🚪 로그아웃", on_click=do_logout)
