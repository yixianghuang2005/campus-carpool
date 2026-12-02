from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).parent / "assets"
# Lucide (ISC), https://lucide.dev/license. Paths share the standard 24px grid.
PATHS = {
    "map-pin": '<path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "arrow": '<path d="M5 12h14m-7-7 7 7-7 7"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
}


def icon(name):
    return (
        f'<svg class="line" aria-hidden="true" viewBox="0 0 24 24">{PATHS[name]}</svg>'
    )


@lru_cache
def image_uri(name):
    raw = (ASSETS / name).read_bytes()
    return "data:image/svg+xml;base64," + b64encode(raw).decode()


def styles():
    st.html("<style>" + (ASSETS / "brand.css").read_text() + "</style>")


def card(trip, km=None, selected=False):
    e = {
        k: escape(str(trip[k]))
        for k in ("category", "host", "pickup", "destination", "title")
    }
    left = trip["capacity"] - len(trip["members"])
    status = f"剩 {left} 席" if left else "已額滿"
    when = escape(trip["departure"][:16].replace("T", " · "))
    distance = "" if km is None else f"　·　直線距離 {km:.2f} 公里"
    st.html(
        f"""<article class="route-card {'selected' if selected else ''}">
    <div class="meta">{icon('clock')} {when}<span class="badge">{status}</span></div>
    <h3>{e['title']}</h3><div class="route">{e['pickup']} {icon('arrow')} {e['destination']}</div>
    <div class="meta">{icon('user')} {e['host']}　·　{e['category']}{distance}</div></article>"""
    )
