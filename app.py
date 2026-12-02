from datetime import datetime, timedelta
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
    h = sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2
    return 12742 * asin(sqrt(min(1, h)))


def api(action, **payload):
    try:
        result = requests.post(
            st.secrets["GAS_WEB_APP_URL"],
            json={"action": action, "token": st.secrets["GAS_API_TOKEN"], **payload},
            timeout=(8, 25),
        )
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


ROUTE_STOPS = {
    "point": ("集合點", "起", "#006b69"),
    "end": ("目的地", "終", "#a34412"),
}


def route_marker(m, point, role, label=None, selected=False):
    name, symbol, color = ROUTE_STOPS[role]
    size = 36 if selected else 30
    badge = (
        f'<span style="display:grid;place-items:center;width:{size}px;height:{size}px;'
        f"border:3px solid white;box-shadow:0 2px 7px #0007;background:{color};"
        f'border-radius:{50 if role == "point" else 18}%;color:white;font:bold 16px sans-serif">'
        f"{symbol}</span>"
    )
    folium.Marker(
        point,
        tooltip=label or name,
        icon=folium.DivIcon(
            html=badge, icon_size=(size, size), icon_anchor=(size // 2, size // 2)
        ),
    ).add_to(m)


def destination_point(e):
    lat, lng = e.get("destLat"), e.get("destLng")
    if isinstance(lat, (float, int)) and isinstance(lng, (float, int)):
        return lat, lng
    return None


def map_legend():
    st.caption("起 · 青綠圓標＝集合點（上車）　　終 · 橘色方標＝目的地（下車）")


def create_trip():
    now = datetime.now(TAIPEI)
    d = st.session_state.setdefault(
        "ride_draft",
        {
            "id": str(uuid4()),
            "step": 1,
            "day": now.date() + timedelta(days=1),
            "hour": now.replace(hour=17, minute=0, second=0, microsecond=0).time(),
        },
    )
    step = d["step"]
    st.title("發布行程")
    titles = ("設定路線", "填寫資訊", "確認發布")
    st.progress(step / 3, text=f"步驟 {step} / 3　·　{titles[step-1]}")
    if step == 1:
        a, b = st.columns([1, 1.3])
        with a:
            d["pickup"] = st.text_input("集合地標", d.get("pickup", ""), max_chars=60)
            d["destination"] = st.text_input(
                "目的地", d.get("destination", ""), max_chars=60
            )
            st.caption("兩個地點都要在地圖上選取。點錯可切換地點後重選。")
            if st.checkbox("用我的位置尋找集合點"):
                loc = streamlit_geolocation() or {}
                if loc.get("latitude") is not None and loc.get("longitude") is not None:
                    d["origin"] = (loc["latitude"], loc["longitude"])
                else:
                    st.info("等待定位中。若未授權，可直接拖曳地圖選點。")
        with b:
            role = d.setdefault("target", "point")
            map_legend()
            first, second = st.columns(2)
            for col, key in ((first, "point"), (second, "end")):
                name = ROUTE_STOPS[key][0]
                if col.button(
                    f"選取{name}", type="primary" if role == key else "secondary"
                ):
                    d["target"] = key
                    d["map_version"] = d.get("map_version", 0) + 1
                    st.rerun()
            name = ROUTE_STOPS[role][0]
            st.info(
                f"現在請點地圖，設定{name}（{'上車處' if role=='point' else '下車處'}）。"
            )
            center = d.get(role) or d.get("point") or d.get("origin") or MAP_START
            m = folium.Map(location=center, zoom_start=15)
            for key in ROUTE_STOPS:
                if key in d:
                    route_marker(m, d[key], key)
            event = st_folium(
                m,
                key=f"pick-{d['id']}-{role}-{d.get('map_version',0)}",
                height=350,
                use_container_width=True,
                returned_objects=["last_clicked"],
            ).get("last_clicked")
            if event and (event["lat"], event["lng"]) != d.get(role):
                d[role] = (event["lat"], event["lng"])
                if role == "point" and "end" not in d:
                    d["target"] = "end"
                st.rerun()
            for key, (name, _, _) in ROUTE_STOPS.items():
                if key in d:
                    st.caption(f"{name}已選定　{d[key][0]:.5f}, {d[key][1]:.5f}")
                else:
                    st.caption(f"{name}尚未選取")
            if "origin" in d and "point" in d:
                st.caption(
                    f"距離我的位置 {distance_km(d['origin'],*d['point']):.2f} 公里（直線距離）"
                )
        if st.button(
            "下一步：填寫資訊",
            type="primary",
            disabled=not all(
                (
                    d.get("point"),
                    d.get("end"),
                    d["pickup"].strip(),
                    d["destination"].strip(),
                )
            ),
        ):
            d["step"] = 2
            st.rerun()
    elif step == 2:
        a, b = st.columns(2)
        d["title"] = a.text_input("行程名稱", d.get("title", ""), max_chars=60)
        d["host"] = b.text_input("駕駛暱稱", d.get("host", ""), max_chars=20)
        d["category"] = a.selectbox(
            "分類", CATEGORIES, index=CATEGORIES.index(d.get("category", CATEGORIES[0]))
        )
        d["capacity"] = b.number_input(
            "可搭乘人數（不含駕駛）", 1, 8, d.get("capacity", 3)
        )
        d["day"] = a.date_input(
            "出發日期", max(now.date(), d["day"]), min_value=now.date()
        )
        d["hour"] = b.time_input("出發時間（台灣）", d["hour"])
        departure = datetime.combine(d["day"], d["hour"], TAIPEI).replace(
            second=0, microsecond=0
        )
        d["departure"] = departure.isoformat()
        st.caption("行程預覽")
        card({**d, "members": []})
        if departure <= now:
            st.warning("請選擇未來的出發時間。")
        back, forward = st.columns(2)
        if back.button("返回設定路線"):
            d["step"] = 1
            st.rerun()
        if forward.button(
            "下一步：確認行程",
            type="primary",
            disabled=not d["host"].strip()
            or not d["title"].strip()
            or departure <= now,
        ):
            d["step"] = 3
            st.rerun()
    else:
        card({**d, "members": []})
        st.caption("發布後，駕駛暱稱與集合點會公開顯示。")
        a, b = st.columns(2)
        if a.button("返回修改資訊"):
            d["step"] = 2
            st.rerun()
        if b.button("確認發布", type="primary"):
            payload = {
                k: d[k]
                for k in (
                    "id",
                    "title",
                    "host",
                    "pickup",
                    "destination",
                    "category",
                    "capacity",
                    "departure",
                )
            }
            with st.spinner("正在發布行程…"):
                api(
                    "create",
                    **payload,
                    lat=d["point"][0],
                    lng=d["point"][1],
                    destLat=d["end"][0],
                    destLng=d["end"][1],
                )
            del st.session_state["ride_draft"]
            navigate("完成", result="行程已發布", selected=d["id"])


def matches_route(e, filters):
    return (
        filters.get("pickup", "").strip().casefold() in e["pickup"].casefold()
        and filters.get("dest", "").strip().casefold() in e["destination"].casefold()
        and (not filters.get("day") or str(filters["day"]) == e["departure"][:10])
    )


def location_controls(filters):
    mode = st.radio(
        "距離計算起點",
        ["靜宜校園", "瀏覽器目前位置", "手動輸入座標"],
        index=["靜宜校園", "瀏覽器目前位置", "手動輸入座標"].index(
            filters.get("mode", "靜宜校園")
        ),
        horizontal=True,
    )
    filters["mode"] = mode
    if mode == "手動輸入座標":
        a, b = st.columns(2)
        origin = (
            a.number_input(
                "緯度", -90.0, 90.0, filters.get("lat", MAP_START[0]), format="%.5f"
            ),
            b.number_input(
                "經度", -180.0, 180.0, filters.get("lng", MAP_START[1]), format="%.5f"
            ),
        )
        filters["lat"], filters["lng"] = origin
        return origin
    if mode == "瀏覽器目前位置":
        loc = streamlit_geolocation() or {}
        if loc.get("latitude") is None or loc.get("longitude") is None:
            st.info("請按定位按鈕。若瀏覽器未提供位置，可切換為手動輸入座標。")
            return None
        return loc["latitude"], loc["longitude"]
    return MAP_START


def ride_map(visible, origin, selected):
    ss = st.session_state
    by_id = {e["id"]: e for _, e in visible}
    focus = by_id.get(selected)
    center = ss.get("map_center") or origin or MAP_START
    zoom = ss.get("map_zoom", 14)
    m = folium.Map(location=center, zoom_start=zoom)
    if origin:
        folium.CircleMarker(
            origin, radius=7, color="#197f83", fill=True, tooltip="距離計算起點"
        ).add_to(m)
    labels = {}
    for number, (_, e) in enumerate(visible, 1):
        for role, point in (
            ("point", (e["lat"], e["lng"])),
            ("end", destination_point(e)),
        ):
            if point is not None:
                label = f"{ROUTE_STOPS[role][0]} · 行程 {number}"
                labels[label] = e["id"]
                route_marker(m, point, role, label, e is focus)
    map_legend()
    event = st_folium(
        m,
        key="rides-" + str(ss.get("map_epoch", 0)),
        center=center,
        zoom=zoom,
        use_container_width=True,
        height=510,
        returned_objects=["last_object_clicked_tooltip", "center", "zoom"],
    )
    c = event.get("center")
    if c:
        ss.map_center = (c["lat"], c["lng"])
    if event.get("zoom"):
        ss.map_zoom = event["zoom"]
    clicked = labels.get(event.get("last_object_clicked_tooltip"))
    if clicked in by_id and clicked != ss.get("map_click"):
        ss.map_click = clicked
        ss.selected = clicked
        st.rerun()
    if focus:
        st.text(
            f"已選取：{focus['title']} ｜ 集合點：{focus['pickup']} → 目的地：{focus['destination']}"
        )
        if destination_point(focus) is None:
            st.caption("此行程未記錄目的地座標。")
        if st.button("查看選取的行程"):
            navigate("行程詳情", selected=selected)
    st.caption("若圖磚未載入，可切換清單或從行程詳情開啟導航。")


def reset_map_mode():
    st.session_state.browse_mode = "行程清單"


def find_trips():
    ss = st.session_state
    f = ss.setdefault("filters", {})
    st.title("尋找共乘")
    with st.expander("搜尋與距離條件", expanded=True):
        a, b, c = st.columns(3)
        f["pickup"] = a.text_input("出發地", f.get("pickup", ""))
        f["dest"] = b.text_input("目的地", f.get("dest", ""))
        f["day"] = c.date_input("出發日期", value=f.get("day"))
        origin = location_controls(f)
        f["radius"] = st.slider(
            "直線距離上限（公里）", 1, 100, f.get("radius", 30), disabled=origin is None
        )
    left, right = st.columns([1.25, 1])
    with left:
        f["q"] = st.text_input("搜尋行程名稱、地標或目的地", f.get("q", ""))
        cats = ["全部", *CATEGORIES]
        f["category"] = st.selectbox(
            "共乘分類", cats, index=cats.index(f.get("category", "全部"))
        )
        f["hide"] = st.checkbox("隱藏已額滿行程", value=f.get("hide", False))
        if st.button("重新整理行程"):
            ss.pop("catalog", None)
            st.toast("已重新查詢行程")
    visible = []
    for e in trips():
        km = distance_km(origin, e["lat"], e["lng"]) if origin else None
        if km is not None and km > f["radius"]:
            continue
        if not matches_route(e, f) or f["category"] not in ("全部", e["category"]):
            continue
        if f["hide"] and len(e["members"]) >= e["capacity"]:
            continue
        if (
            f["q"].strip().casefold()
            in " ".join(e[k] for k in ("title", "pickup", "destination")).casefold()
        ):
            visible.append((km, e))
    visible.sort(key=lambda row: (row[0] or 0, row[1]["departure"]))
    if ss.pop("show_map", False):
        ss.browse_mode = "查看地圖"
    with left:
        st.subheader(f"共 {len(visible)} 班行程")
        mode = st.segmented_control(
            "瀏覽方式", ["行程清單", "查看地圖"], default="行程清單", key="browse_mode"
        )
        if not visible:
            st.info("目前沒有符合條件的行程，請放寬距離或修改搜尋條件。")
        if mode != "查看地圖":
            for km, e in visible:
                card(e, km, ss.get("selected") == e["id"])
                a, b = st.columns(2)
                if a.button("查看行程", key="view-" + e["id"]):
                    navigate("行程詳情", selected=e["id"])
                if b.button("地圖定位", key="loc-" + e["id"]):
                    ss.selected = e["id"]
                    ss.map_center = (e["lat"], e["lng"])
                    ss.map_zoom = 16
                    ss.map_epoch = ss.get("map_epoch", 0) + 1
                    ss.map_click = None
                    ss.show_map = True
                    st.rerun()
    panel = st if mode == "查看地圖" else right
    with panel.container(key="fullmap" if mode == "查看地圖" else "sidemap"):
        if mode == "查看地圖" and st.button("返回行程清單", on_click=reset_map_mode):
            st.rerun()
        ride_map(visible, origin, ss.get("selected"))


def details():
    if st.button("返回搜尋結果"):
        navigate("尋找共乘")
    e = next((t for t in trips() if t["id"] == st.session_state.get("selected")), None)
    if e is None:
        st.warning("這班車已出發或已下架，請返回搜尋其他行程。")
        return
    st.title("行程詳情")
    a, b = st.columns([1.25, 1])
    with a:
        card(e)
        st.text("乘客　" + ("、".join(e["members"]) or "目前尚無乘客"))
        map_view = folium.Map(location=[e["lat"], e["lng"]], zoom_start=16)
        pickup = (e["lat"], e["lng"])
        route_marker(map_view, pickup, "point")
        end = destination_point(e)
        if end is not None:
            route_marker(map_view, end, "end")
            map_view.fit_bounds([pickup, end], padding=(35, 35), max_zoom=16)
        else:
            st.caption(
                f"這班車只記錄了目的地名稱「{e['destination']}」，地圖僅顯示集合點。"
            )
        map_legend()
        st_folium(
            map_view,
            height=300,
            returned_objects=[],
            key="detail-" + e["id"],
            use_container_width=True,
        )
    with b:
        st.link_button(
            "導航至集合點",
            f"https://www.google.com/maps/dir/?api=1&destination={e['lat']},{e['lng']}",
        )
        if st.button(
            "加入共乘" if len(e["members"]) < e["capacity"] else "已額滿",
            type="primary",
            disabled=len(e["members"]) >= e["capacity"],
        ):
            confirm_join(e)


@st.dialog("確認加入共乘")
def confirm_join(e):
    card(e)
    name = normalize("NFKC", st.text_input("乘客暱稱", max_chars=20)).strip()
    a, b = st.columns(2)
    if a.button("取消"):
        st.rerun()
    if b.button("確認加入", type="primary"):
        if not name:
            st.warning("請輸入乘客暱稱。")
        elif name.lower() in [n.lower() for n in e["members"]]:
            st.warning("這個暱稱已經報名。")
        else:
            with st.spinner("預約座位中…"):
                api("join", id=e["id"], nickname=name)
            navigate("完成", result="已成功加入共乘", selected=e["id"])


def success():
    st.title(st.session_state.result)
    e = next((t for t in trips() if t["id"] == st.session_state.selected), None)
    if e:
        card(e)
        if st.button("查看行程", type="primary"):
            navigate("行程詳情")
    if st.button("返回首頁"):
        navigate("首頁")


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
    return [
        e
        for e in saved[1]
        if datetime.fromisoformat(e["departure"]) > datetime.now(TAIPEI)
    ]


def home():
    st.html(
        f'<section class="hero"><div><h1>共享一程，享受更多。</h1><p>讓移動更簡單，讓旅程更精彩。</p></div><img alt="薄荷綠共乘車與集合點" src="{image_uri("car.svg")}"></section>'
    )
    with st.form("home-search", border=True):
        a, b, c = st.columns(3)
        pickup = a.text_input("出發地", placeholder="輸入集合地標")
        dest = b.text_input("目的地", placeholder="例如：沙鹿車站")
        day = c.date_input("出發日期", value=None)
        if st.form_submit_button("尋找共乘", type="primary"):
            navigate("尋找共乘", filters={"pickup": pickup, "dest": dest, "day": day})
    a, b = st.columns(2)
    if a.button("我要搭車", use_container_width=True):
        navigate("尋找共乘")
    if b.button("我要開車", use_container_width=True):
        navigate("發布行程")
    st.subheader("近期共乘行程")
    latest = sorted(trips(), key=lambda e: e["departure"])[:3]
    if not latest:
        st.info("目前還沒有未出發的行程。你可以發布第一班共乘。")
    for col, e in zip(st.columns(3), latest):
        with col:
            card(e)
            if st.button("查看行程", key="home-" + e["id"]):
                navigate("行程詳情", selected=e["id"])
    if st.button("查看全部行程"):
        navigate("尋找共乘")


def main():
    st.set_page_config(
        page_title="享車 ShareRide 共乘平台", page_icon="assets/logo.svg", layout="wide"
    )
    styles()
    page = st.session_state.setdefault("page", "首頁")
    with st.container(key="navbar"):
        brand, *links = st.columns([2.4, 1, 1, 1], vertical_alignment="center")
        brand.html(
            f'<div class="brand"><img alt="享車" src="{image_uri("logo.svg")}"><span>ShareRide</span></div>'
        )
        for col, label in zip(links, ("首頁", "尋找共乘", "發布行程")):
            if col.button(
                label,
                key="nav-" + label,
                type="primary" if page == label else "secondary",
                use_container_width=True,
            ):
                navigate(label)
    if page == "首頁":
        home()
    elif page == "尋找共乘":
        find_trips()
    elif page == "行程詳情":
        details()
    elif page == "完成":
        success()
    else:
        create_trip()
    st.html(
        '<footer class="footer">享車 ShareRide　·　共享一程，享受更多。　<a href="https://github.com/yixianghuang2005/campus-carpool">GitHub 專案</a></footer>'
    )


if __name__ == "__main__":
    main()
