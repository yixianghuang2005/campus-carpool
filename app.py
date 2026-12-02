from datetime import datetime, timedelta
from html import escape
from math import asin, cos, radians, sin, sqrt
from unicodedata import normalize
from uuid import uuid4
from zoneinfo import ZoneInfo

from time import monotonic
from brand import card, image_uri, styles

import folium
import requests
import streamlit as st
from streamlit_folium import st_folium
from streamlit_geolocation import streamlit_geolocation

MAP_START = (24.2267, 120.5784)
CATEGORIES = ("校園通勤", "車站接駁", "返鄉共乘", "假日出遊")
TAIPEI = ZoneInfo("Asia/Taipei")


def distance_km(origin, lat, lng):
    a, b = map(radians, origin)
    c, d = map(radians, (lat, lng))
    h = sin((c-a)/2)**2 + cos(a)*cos(c)*sin((d-b)/2)**2
    return 12742 * asin(sqrt(min(1, h)))


def api(action, **payload):
    try:
        result = requests.post(st.secrets["GAS_WEB_APP_URL"], json={
            "action": action, "token": st.secrets["GAS_API_TOKEN"], **payload
        }, timeout=(8, 25))
        result.raise_for_status()
        body = result.json()
    except (requests.RequestException, ValueError, KeyError, FileNotFoundError):
        st.error("無法連線至雲端試算表。請確認部署權限、Secrets 設定，或稍後重新整理。")
        st.stop()
    if body.get("status") != "ok":
        st.error(body.get("message", "雲端服務未完成操作"))
        st.stop()
    if action != "list":
        st.session_state.pop("catalog", None)
    return body


def create_trip():
    st.subheader("發布共乘")
    st.caption("先在地圖上點選實際上車處，再填寫行程。所有人都看得到集合點與暱稱，請選公共地標。")
    request_id = st.session_state.setdefault("draft", str(uuid4()))
    m = folium.Map(location=MAP_START, zoom_start=15)
    m.add_child(folium.LatLngPopup())
    selected = st_folium(m, key=f"pick-{request_id}", height=315, use_container_width=True,
                         returned_objects=["last_clicked"]).get("last_clicked")
    if selected:
        st.success(f"集合點已選定　{selected['lat']:.5f}, {selected['lng']:.5f}")
    else:
        st.info("點一下地圖，即可設定集合點。")
    with st.form(f"create-{request_id}"):
        title = st.text_input("行程名稱", max_chars=60, placeholder="週五下課・沙鹿車站共乘")
        left, right = st.columns(2)
        host = left.text_input("駕駛暱稱", max_chars=20)
        category = right.selectbox("共乘分類", CATEGORIES)
        pickup = left.text_input("集合地標", max_chars=60)
        destination = right.text_input("目的地", max_chars=60)
        tomorrow = datetime.now(TAIPEI) + timedelta(days=1)
        day = left.date_input("出發日期", tomorrow.date(), min_value=datetime.now(TAIPEI).date())
        hour = right.time_input("出發時間（台灣）", tomorrow.replace(hour=17, minute=0).time())
        capacity = st.number_input("可搭乘人數（不含駕駛）", 1, 8, 3)
        submit = st.form_submit_button("發布行程", disabled=not selected, type="primary")
    if submit:
        departure = datetime.combine(day, hour, TAIPEI).replace(second=0, microsecond=0)
        if not all(v.strip() for v in (title, host, pickup, destination)):
            st.error("請填妥行程名稱、暱稱、集合地標與目的地。")
        elif departure <= datetime.now(TAIPEI):
            st.error("請選擇未來的出發時間。")
        elif selected:
            api("create", id=request_id, title=title, host=host, category=category, pickup=pickup,
                destination=destination, departure=departure.isoformat(), capacity=capacity,
                lat=selected["lat"], lng=selected["lng"])
            del st.session_state["draft"]
            st.session_state["notice"] = "行程已發布，可到「找共乘」查看。"
            st.rerun()


def matches_route(e, filters):
    return (filters.get("pickup", "").strip().casefold() in e["pickup"].casefold()
            and filters.get("dest", "").strip().casefold() in e["destination"].casefold()
            and (not filters.get("day") or str(filters["day"]) == e["departure"][:10]))


def find_trips():
    with st.sidebar:
        st.header("出發位置")
        mode = st.radio("距離計算起點", ["靜宜校園", "瀏覽器目前位置", "手動輸入座標"])
        origin = MAP_START
        if mode == "手動輸入座標":
            origin = (st.number_input("緯度", -90., 90., MAP_START[0], format="%.5f"),
                      st.number_input("經度", -180., 180., MAP_START[1], format="%.5f"))
        elif mode == "瀏覽器目前位置":
            loc = streamlit_geolocation() or {}
            if loc.get("latitude") is None or loc.get("longitude") is None:
                st.info("請點定位按鈕並允許定位，或改用手動座標。")
                origin = None
            else:
                origin = (loc["latitude"], loc["longitude"])
        radius = st.slider("距離上限（公里）", 1, 100, 30, disabled=origin is None)
    events = trips()
    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("附近行程")
        query = st.text_input("搜尋行程名稱、集合地標或目的地").strip().casefold()
        category = st.selectbox("篩選分類", ["全部", *CATEGORIES])
        hide = st.checkbox("隱藏已額滿行程")
        st.button("重新整理行程")
    visible = []
    for e in events:
        if datetime.fromisoformat(e["departure"]) <= datetime.now(TAIPEI):
            continue
        filters = st.session_state.get("filters", {})
        if not matches_route(e, filters):
            continue
        km = distance_km(origin, e["lat"], e["lng"]) if origin else None
        if km is not None and km > radius:
            continue
        if category != "全部" and e["category"] != category:
            continue
        if hide and len(e["members"]) >= e["capacity"]:
            continue
        if query in " ".join(e[k] for k in ("title","pickup","destination")).casefold():
            visible.append((km, e))
    visible.sort(key=lambda row: (row[0] or 0, row[1]["departure"]))
    m = folium.Map(location=origin or MAP_START, zoom_start=14)
    points = []
    if origin:
        folium.CircleMarker(origin, radius=7, color="#126955", fill=True, tooltip="距離計算起點").add_to(m)
        points.append(origin)
    for km, e in visible:
        point = (e["lat"], e["lng"])
        points.append(point)
        folium.Marker(point, tooltip=escape(e["pickup"])).add_to(m)
        with left.container(border=True):
            st.text(e["title"])
            st.write(f"{e['category']} ｜ {e['departure'][:16].replace('T',' ')}")
            st.text(f"{e['pickup']} → {e['destination']}")
            seats = e["capacity"] - len(e["members"])
            dist = f"直線距離 {km:.2f} 公里" if km is not None else "等待定位"
            st.caption(f"{dist}　·　剩餘 {seats} / {e['capacity']} 席")
            st.link_button("導航至集合點", f"https://www.google.com/maps/dir/?api=1&destination={point[0]},{point[1]}")
            with st.expander("報名與乘客名單"):
                st.text("駕駛　" + e["host"])
                st.text("乘客　" + ("、".join(e["members"]) or "目前尚無乘客"))
                with st.form("join-" + e["id"]):
                    name = st.text_input("乘客暱稱", max_chars=20)
                    join = st.form_submit_button("已額滿" if seats <= 0 else "預約一席", disabled=seats <= 0)
                if join:
                    name = normalize("NFKC", name).strip()
                    if not name:
                        st.warning("請輸入暱稱。")
                    elif name.lower() in [n.lower() for n in e["members"]]:
                        st.warning("這個暱稱已經報名。")
                    else:
                        api("join", id=e["id"], nickname=name)
                        st.session_state["notice"] = "報名成功，名單已更新。"
                        st.rerun()
    if not visible:
        left.info("目前沒有符合條件的行程。可放寬搜尋條件，或發布第一班共乘。")
    if len(set(points)) > 1:
        m.fit_bounds(points, padding=(20, 20))
    with right:
        st.subheader("集合點地圖")
        st_folium(m, height=390, use_container_width=True, returned_objects=[], key="browse")


def navigate(page, **state):
    st.session_state.update(state)
    st.session_state.page = page
    st.rerun()


def trips():
    saved = st.session_state.get("catalog")
    if saved is None or monotonic() - saved[0] > 20:
        with st.spinner("讀取共乘行程中…"):
            saved = monotonic(), api("list")["events"]
        st.session_state.catalog = saved
    return [e for e in saved[1] if datetime.fromisoformat(e["departure"]) > datetime.now(TAIPEI)]


def home():
    st.html(f'<section class="hero"><div><h1>共享一程，享受更多。</h1><p>讓移動更簡單，讓旅程更精彩。</p></div><img alt="薄荷綠共乘車與集合點" src="{image_uri("car.svg")}"></section>')
    with st.form("home-search", border=True):
        a,b,c=st.columns(3)
        pickup=a.text_input("出發地", placeholder="輸入集合地標")
        dest=b.text_input("目的地", placeholder="例如：沙鹿車站")
        day=c.date_input("出發日期", value=None)
        if st.form_submit_button("尋找共乘",type="primary"):
            navigate("尋找共乘", filters={"pickup":pickup,"dest":dest,"day":day})
    a,b=st.columns(2)
    if a.button("我要搭車",use_container_width=True):
        navigate("尋找共乘")
    if b.button("我要開車",use_container_width=True):
        navigate("發布行程")
    st.subheader("近期共乘行程")
    latest=sorted(trips(),key=lambda e:e["departure"])[:3]
    if not latest:
        st.info("目前還沒有未出發的行程。你可以發布第一班共乘。")
    for col,e in zip(st.columns(3),latest):
        with col:
            card(e)
            if st.button("查看行程",key="home-"+e["id"]):
                navigate("尋找共乘", selected=e["id"])
    if st.button("查看全部行程"):
        navigate("尋找共乘")


def main():
    st.set_page_config(page_title="享車 ShareRide 共乘平台", page_icon="assets/logo.svg", layout="wide")
    styles()
    page=st.session_state.setdefault("page","首頁")
    with st.container(key="navbar"):
        brand, *links = st.columns([2.4,1,1,1],vertical_alignment="center")
        brand.html(f'<div class="brand"><img alt="享車" src="{image_uri("logo.svg")}"><span>ShareRide</span></div>')
        for col,label in zip(links,("首頁","尋找共乘","發布行程")):
            if col.button(label,key="nav-"+label,type="primary" if page==label else "secondary",use_container_width=True):
                navigate(label)
    if notice := st.session_state.pop("notice", None):
        st.success(notice)
    if page == "首頁":
        home()
    elif page == "尋找共乘":
        find_trips()
    else:
        create_trip()
    st.html('<footer class="footer">享車 ShareRide　·　共享一程，享受更多。　<a href="https://github.com/yixianghuang2005/campus-carpool">GitHub 專案</a></footer>')


if __name__ == "__main__":
    main()
