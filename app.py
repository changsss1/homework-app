import datetime
import random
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

GACHA_PRICE = 500
SHOW_GARAGE = False  # True로 바꾸면 '🏬 차고' 탭이 다시 보입니다
SUPERCAR_POOL = [
    {
        "name": "현대 아반떼 N",
        "grade": "일반",
        "speed": "250 km/h",
        "weight": 45,
        "width": 200,
    },
    {
        "name": "미니 쿠퍼 JCW",
        "grade": "일반",
        "speed": "233 km/h",
        "weight": 15,
        "width": 200,
    },
    {
        "name": "포르쉐 911 GT3",
        "grade": "레어",
        "speed": "318 km/h",
        "weight": 18,
        "width": 270,
    },
    {
        "name": "BMW M4 컴페티션",
        "grade": "레어",
        "speed": "290 km/h",
        "weight": 12,
        "width": 270,
    },
    {
        "name": "맥라렌 P1",
        "grade": "전설",
        "speed": "350 km/h",
        "weight": 6,
        "width": 360,
    },
    {
        "name": "부가티 볼리드",
        "grade": "전설",
        "speed": "500 km/h",
        "weight": 4,
        "width": 380,
    },
    {
        "name": "코닉세그 제스코",
        "grade": "전설",
        "speed": "480 km/h+",
        "weight": 4,
        "width": 380,
    },
]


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

    # 내 차고 불러오기
    garage_rows = sh.worksheet("내 차고").get_all_records()
    ss.garage = [
        {
            "date": str(r.get("날짜", "")),
            "name": str(r.get("차량명", "")).strip(),
            "grade": str(r.get("등급", "")).strip(),
            "speed": str(r.get("최고속도", "")).strip(),
            "price": to_int(r.get("뽑기비용"), GACHA_PRICE),
        }
        for r in garage_rows
        if str(r.get("차량명", "")).strip()
    ]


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
    sh = get_spreadsheet()
    base_now = int(float(sh.worksheet("포인트요약").acell("C2").value))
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


def pull_supercar():
    sh = get_spreadsheet()
    base_now = int(float(sh.worksheet("포인트요약").acell("C2").value))
    weekly = task_points() + count_new_books() * BOOK_POINT
    if base_now + weekly < GACHA_PRICE:
        ss.garage_msg = ("error", f"포인트가 부족해요! ({GACHA_PRICE}P 필요) 😿")
        return

    car = random.choices(
        SUPERCAR_POOL, weights=[c["weight"] for c in SUPERCAR_POOL], k=1
    )[0]
    new_base = base_now - GACHA_PRICE
    today = datetime.datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d")

    sh.worksheet("포인트요약").update_acell("C2", new_base)
    sh.worksheet("내 차고").append_row(
        [today, car["name"], car["grade"], car["speed"], GACHA_PRICE],
        value_input_option="USER_ENTERED",
    )

    ss.base_points = new_base
    car_entry = {
        "date": today,
        "name": car["name"],
        "grade": car["grade"],
        "speed": car["speed"],
        "price": GACHA_PRICE,
    }
    ss.garage.append(car_entry)
    ss.last_pulled_car = car
    ss.garage_msg = (
        "success",
        f"🏎️ '{car['name']}' ({car['grade']} / {car['speed']}) 획득! -{GACHA_PRICE}P",
    )


def refresh():
    ss.pop("loaded", None)


# ---------- 화면 ----------
st.title("🐾 냐옹이와 함께하는 승리의 일정! 🐱")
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

tab_titles = ["🐱 오늘의 낚시터", "📚 독서인증", "🛍️ 상점"]
if SHOW_GARAGE:
    tab_titles.append("🏬 차고")
tabs = st.tabs(tab_titles)

with tabs[0]:
    # 기존 tab1 내용 그대로
    ...

with tabs[1]:
    # 기존 tab2 내용 그대로
    ...

with tabs[2]:
    # 기존 tab3 내용 그대로
    ...

if SHOW_GARAGE and len(tabs) > 3:
    with tabs[3]:
        # 기존 tab4 내용 그대로
        ...

with tab1:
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

with tab2:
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

with tab3:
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

with tab4:
    st.subheader("🎁 슈퍼카 미스터리 컨테이너")
    st.write(f"🐟 보유 포인트: **{total} P** (1회 뽑기: **{GACHA_PRICE} P**)")

    if "garage_msg" in ss:
        kind, text = ss.pop("garage_msg")
        if kind == "success":
            st.success(text)
        else:
            st.error(text)

    st.button(
        f"🏎️ 슈퍼카 뽑기 ({GACHA_PRICE} P)",
        key="pull_car_btn",
        on_click=pull_supercar,
        disabled=total < GACHA_PRICE,
    )

    last_car = ss.get("last_pulled_car")
    if last_car:
        badge = (
            "👑 전설"
            if last_car["grade"] == "전설"
            else ("✨ 레어" if last_car["grade"] == "레어" else "🚗 일반")
        )
        st.info(
            f"**방금 뽑은 차:** {badge} **{last_car['name']}** · ⚡ {last_car['speed']}"
        )
        if last_car["grade"] == "전설":
            st.balloons()

    st.divider()

    # 차량별 보유 수 집계
    owned_counts = {}
    for entry in ss.get("garage", []):
        cname = entry.get("name", "")
        if cname:
            owned_counts[cname] = owned_counts.get(cname, 0) + 1

    unique_collected = sum(
        1 for car in SUPERCAR_POOL if owned_counts.get(car["name"], 0) > 0
    )
    total_cars = sum(owned_counts.values())

    st.subheader(
        f"🧩 슈퍼카 바둑판 도감 ({unique_collected}/{len(SUPERCAR_POOL)}종 · 총 {total_cars}대)"
    )
    st.progress(unique_collected / len(SUPERCAR_POOL))

    # 3열 바둑판 그리드 렌더링
    cols_per_row = 3
    for start in range(0, len(SUPERCAR_POOL), cols_per_row):
        row_cars = SUPERCAR_POOL[start : start + cols_per_row]
        cols = st.columns(cols_per_row)
        for col, car in zip(cols, row_cars):
            cnt = owned_counts.get(car["name"], 0)
            is_new = bool(last_car and last_car["name"] == car["name"])
            with col:
                if cnt > 0:
                    grade_icon = (
                        "👑"
                        if car["grade"] == "전설"
                        else ("✨" if car["grade"] == "레어" else "🏎️")
                    )
                    border_color = (
                        "#f1c40f"
                        if car["grade"] == "전설"
                        else ("#3498db" if car["grade"] == "레어" else "#e67e22")
                    )
                    bg_color = "#fff9db" if is_new else "#ffffff"
                    new_tag = (
                        "<span style='background:#e74c3c;color:#fff;padding:1px 6px;"
                        "border-radius:8px;font-size:11px;margin-left:4px;'>NEW</span>"
                        if is_new
                        else ""
                    )
                    st.markdown(
                        f"""
                        <div style="
                            border: 2px solid {border_color};
                            background-color: {bg_color};
                            border-radius: 14px;
                            padding: 12px 10px;
                            margin-bottom: 10px;
                            text-align: center;
                            box-shadow: 0 2px 6px rgba(0,0,0,0.06);
                        ">
                            <div style="font-size: 28px; line-height: 1.2;">{grade_icon}</div>
                            <div style="font-weight: 700; font-size: 14px; margin-top: 4px;">
                                {car['name']}{new_tag}
                            </div>
                            <div style="font-size: 12px; color: #666; margin-top: 2px;">
                                {car['grade']} · ⚡ {car['speed']}
                            </div>
                            <div style="
                                margin-top: 6px;
                                font-size: 12px;
                                font-weight: 700;
                                color: #d35400;
                            ">보유 {cnt}대</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        f"""
                        <div style="
                            border: 2px dashed #d0d7de;
                            background-color: #f6f8fa;
                            border-radius: 14px;
                            padding: 12px 10px;
                            margin-bottom: 10px;
                            text-align: center;
                            color: #8c959f;
                        ">
                            <div style="font-size: 26px; line-height: 1.2;">🔒</div>
                            <div style="font-weight: 600; font-size: 13px; margin-top: 4px;">
                                {car['name']}
                            </div>
                            <div style="font-size: 11px; margin-top: 2px;">
                                {car['grade']} · 미보유
                            </div>
                            <div style="font-size: 11px; margin-top: 6px;">빈 칸</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
