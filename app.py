# 우리들의 추억 상자 - Streamlit 버전
# 실행: pip install -r requirements.txt  →  streamlit run app.py
import base64
import html
import io
import json
import uuid
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
from PIL import Image, ImageOps

# ───────────────────────── 저장 위치 ─────────────────────────
BASE = Path(__file__).parent
DATA = BASE / "data"
PHOTOS = DATA / "photos"
THUMBS = DATA / "thumbs"
DB_FILE = DATA / "memories.json"
for _d in (DATA, PHOTOS, THUMBS):
    _d.mkdir(parents=True, exist_ok=True)

# ───────────────────────── 분류 정보 ─────────────────────────
BIRTH, LAST = 2006, 2026
STAGES = [
    {"name": "초등학교 전", "c": "#e3a58e", "from": 2006, "to": 2012},
    {"name": "초등학교", "c": "#d9a441", "from": 2013, "to": 2018},
    {"name": "중학교", "c": "#6f8f72", "from": 2019, "to": 2021},
    {"name": "고등학교", "c": "#5e7896", "from": 2022, "to": 2024},
    {"name": "성인 이후", "c": "#b5654a", "from": 2025, "to": LAST},
]
AGES = [
    {"id": "age-kid", "name": "1~9살", "from": 2006, "to": 2014, "c": "#e3a58e"},
    {"id": "age-teen", "name": "10대", "from": 2015, "to": 2024, "c": "#7fa9c4"},
    {"id": "age-20s", "name": "20대", "from": 2025, "to": LAST, "c": "#b5654a"},
]
SCHOOLS = [
    {"id": "sch-elem", "name": "초등학교", "from": 2013, "to": 2018, "c": "#d9a441"},
    {"id": "sch-mid", "name": "중학교", "from": 2019, "to": 2021, "c": "#6f8f72"},
    {"id": "sch-high", "name": "고등학교", "from": 2022, "to": 2024, "c": "#5e7896"},
    {"id": "sch-adult", "name": "성인 이후", "from": 2025, "to": LAST, "c": "#b5654a"},
]
GROUPS = [
    {"id": "g-family", "name": "가족", "c1": "#f2b8a0", "c2": "#f7e3c6", "r": -2},
    {"id": "g-azit", "name": "아지트", "c1": "#b7cba8", "c2": "#efe6cf", "r": 1.5},
    {"id": "g-jinguk", "name": "종암의 진국", "c1": "#d9a441", "c2": "#f6e4bc", "r": -1},
    {"id": "g-basket", "name": "농구팸", "c1": "#e59a6b", "c2": "#f5dcc4", "r": 2},
    {"id": "g-japan", "name": "일본팟", "c1": "#8fc1d4", "c2": "#f3ddb0", "r": -1.5},
]
EVENTS = [
    {"id": "e-grad-elem", "name": "초등학교 졸업식", "kind": "졸업식", "c": "#d9a441"},
    {"id": "e-grad-mid", "name": "중학교 졸업식", "kind": "졸업식", "c": "#6f8f72"},
    {"id": "e-grad-high", "name": "고등학교 졸업식", "kind": "졸업식", "c": "#5e7896"},
    {"id": "e-trip-family", "name": "가족 여행", "kind": "여행", "c": "#e3a58e"},
    {"id": "e-trip-azit", "name": "아지트 여행", "kind": "여행", "c": "#8bae7e"},
    {"id": "e-trip-japan", "name": "일본팟 일본 여행", "kind": "여행", "c": "#7fa9c4"},
    {"id": "e-march", "name": "미니 국토대장정", "kind": "여행", "c": "#c0533f"},
]
TONES = [("#8fc1d4", "#f3ddb0"), ("#f2b8a0", "#f7e3c6"), ("#b7cba8", "#efe6cf"),
         ("#d9a441", "#f6e4bc"), ("#e59a6b", "#f5dcc4")]


def by_id(items, key):
    return next((x for x in items if x["id"] == key), None)


def stage_of(y):
    return next((s for s in STAGES if s["from"] <= y <= s["to"]), STAGES[-1])


def tone(key):
    return TONES[sum(map(ord, str(key))) % len(TONES)]


def esc(s):
    return html.escape(str(s or ""))


def year_of(m):
    try:
        return int(str(m.get("date", ""))[:4])
    except ValueError:
        return 0


KST = ZoneInfo("Asia/Seoul")


def now_kst():
    return datetime.now(KST)


def fmt_date(d):
    return str(d or "").replace("-", ".")


# ───────────────────────── 데이터 읽기·쓰기 ─────────────────────────
# Supabase 키가 secrets에 있으면 Supabase에, 없으면 이 컴퓨터의 data 폴더에 저장한다.
def _secret(key):
    try:
        return st.secrets.get(key)
    except Exception:
        return None


SB_URL = (_secret("SUPABASE_URL") or "").rstrip("/")
SB_KEY = _secret("SUPABASE_KEY") or ""
EDIT_PASSWORD = _secret("EDIT_PASSWORD") or ""
USE_SB = bool(SB_URL and SB_KEY)
BUCKET = "photos"


@st.cache_resource(show_spinner=False)
def sb():
    from supabase import create_client
    return create_client(SB_URL, SB_KEY)


@st.cache_data(ttl=30, show_spinner=False)
def load_memories():
    if USE_SB:
        rows = sb().table("memories").select("id,data").execute().data or []
        return [{**(r.get("data") or {}), "id": r["id"]} for r in rows]
    if not DB_FILE.exists():
        return []
    try:
        return json.loads(DB_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def _save_local(items):
    tmp = DB_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DB_FILE)


def upsert_memory(body):
    if USE_SB:
        data = {k: v for k, v in body.items() if k != "id"}
        sb().table("memories").upsert({"id": body["id"], "data": data}).execute()
    else:
        _save_local([x for x in load_memories() if x["id"] != body["id"]] + [body])
    load_memories.clear()


def delete_memory(mid):
    if USE_SB:
        sb().table("memories").delete().eq("id", mid).execute()
    else:
        _save_local([x for x in load_memories() if x["id"] != mid])
    load_memories.clear()


def _jpeg(img, size, quality):
    im = img.copy()
    im.thumbnail((size, size))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def store_photo(upload):
    """사진을 1800px 이하 JPEG로 줄여 저장하고, 600px 썸네일도 만든다."""
    name = uuid.uuid4().hex[:12] + ".jpg"
    img = ImageOps.exif_transpose(Image.open(upload)).convert("RGB")
    big, small = _jpeg(img, 1800, 86), _jpeg(img, 600, 80)
    if USE_SB:
        opts = {"content-type": "image/jpeg", "upsert": "true"}
        sb().storage.from_(BUCKET).upload(f"full/{name}", big, opts)
        sb().storage.from_(BUCKET).upload(f"thumbs/{name}", small, opts)
    else:
        (PHOTOS / name).write_bytes(big)
        (THUMBS / name).write_bytes(small)
    return name


def remove_photo(name):
    if USE_SB:
        try:
            sb().storage.from_(BUCKET).remove([f"full/{name}", f"thumbs/{name}"])
        except Exception:
            pass
        return
    for folder in (PHOTOS, THUMBS):
        try:
            (folder / name).unlink()
        except FileNotFoundError:
            pass


@st.cache_data(show_spinner=False)
def _thumb_uri(name, mtime):
    return "data:image/jpeg;base64," + base64.b64encode((THUMBS / name).read_bytes()).decode()


def thumb(name):
    """카드에 넣을 작은 사진 주소"""
    if USE_SB:
        return f"{SB_URL}/storage/v1/object/public/{BUCKET}/thumbs/{name}"
    f = THUMBS / name
    return _thumb_uri(name, f.stat().st_mtime) if f.exists() else ""


def full_src(name, small=False):
    """st.image에 넘길 사진 (Supabase 주소 또는 파일 경로)"""
    if USE_SB:
        return f"{SB_URL}/storage/v1/object/public/{BUCKET}/{'thumbs' if small else 'full'}/{name}"
    return str((THUMBS if small else PHOTOS) / name)


def has_photo(name):
    return USE_SB or (PHOTOS / name).exists()


def password_ok(entered):
    return not EDIT_PASSWORD or entered == EDIT_PASSWORD


# ───────────────────────── 화면 이동 (주소 기반) ─────────────────────────
def link(page, **kw):
    q = {"page": page, **kw}
    return "?" + "&".join(f"{k}={v}" for k, v in q.items())


def go(page, **kw):
    st.query_params.clear()
    st.query_params.update({"page": page, **{k: str(v) for k, v in kw.items()}})
    st.rerun()


# ───────────────────────── 스타일 ─────────────────────────
CSS = """
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Nanum+Gothic+Coding&family=Nanum+Pen+Script&family=Noto+Sans+KR:wght@400;500;700&display=swap">
<style>
:root{--bg:#f6f0e4;--paper:#fffdf8;--ink:#3b2f26;--soft:#6b5a4a;--mute:#9a8670;--line:#d8c8ad;--tape:rgba(239,221,174,.85);--accent:#b5654a;--shadow:rgba(77,56,31,.16)}
.stApp{background:var(--bg);color:var(--ink);font-family:"Noto Sans KR",sans-serif}
[data-testid="stHeader"]{background:transparent}
.block-container{max-width:1240px;padding-top:1.2rem}
.hand{font-family:"Nanum Pen Script",cursive!important;font-weight:400!important;line-height:1.05}
.mono{font-family:"Nanum Gothic Coding",monospace}
a{color:inherit!important}
.stMarkdown a{text-decoration:none!important}
.meta a{border-bottom:1px solid var(--line)}
.topbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;border-bottom:1.5px dashed var(--line);padding-bottom:10px;margin-bottom:6px}
.topbar .logo{font-size:34px;text-decoration:none;margin-right:auto}
.topbar a.n{text-decoration:none;padding:7px 13px;border-radius:20px;color:var(--soft)!important;font-size:15px}
.topbar a.n.on,.topbar a.n:hover{background:var(--paper);color:var(--ink)!important}
.topbar a.add{background:var(--ink);color:var(--bg)!important;border-radius:22px;padding:9px 18px;text-decoration:none;font-size:15px}
.ph h1{font-size:clamp(56px,9vw,92px);margin:4px 0 0;display:inline-block;padding:0;background:linear-gradient(transparent 62%,rgba(244,201,139,.6) 62% 88%,transparent 88%);color:var(--ink)}
.ph p{color:var(--soft);margin:6px 0 0}
.back{font-size:14px;color:var(--soft)!important;text-decoration:none}
.sec h2{font-size:40px;margin:36px 0 2px;color:var(--ink);padding:0}
.sec hr{border:0;border-top:1.5px dashed var(--line);margin:4px 0 24px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,240px),1fr));gap:36px 28px;padding:14px 4px 20px}
.pol{position:relative;display:block;background:var(--paper);padding:12px 12px 14px;box-shadow:0 8px 20px var(--shadow);text-decoration:none;transform:rotate(var(--r,0deg));transition:transform .2s}
.pol:hover{transform:rotate(0) translateY(-4px)}
.pol::before{content:"";position:absolute;top:-12px;left:50%;width:84px;height:26px;margin-left:-42px;background:var(--tape)}
.img{aspect-ratio:4/3;overflow:hidden;position:relative;background:linear-gradient(170deg,var(--c1,#8fc1d4),var(--c2,#f3ddb0))}
.img img{width:100%;height:100%;object-fit:cover;display:block}
.img.e::after{content:"";position:absolute;width:18%;aspect-ratio:1;border-radius:50%;background:rgba(255,248,222,.85);top:16%;right:14%}
.img.e::before{content:"";position:absolute;left:-20%;right:-20%;bottom:-30%;height:60%;border-radius:50%;background:rgba(255,255,255,.35)}
.pol .t{font-size:30px;margin-top:10px;color:var(--ink)}
.pol .m{display:flex;justify-content:space-between;gap:8px;font-size:12px;color:var(--mute);font-family:"Nanum Gothic Coding",monospace}
.go{font-size:13px;color:var(--accent);font-family:"Nanum Gothic Coding",monospace}
.hero{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);gap:32px;align-items:center;padding:24px 0}
.hero h1{font-size:clamp(56px,6.4vw,92px);line-height:1.05!important;margin:0;padding:0;color:var(--ink);display:inline;background:linear-gradient(transparent 64%,rgba(244,201,139,.6) 64% 88%,transparent 88%)}
.lead{color:var(--soft);font-size:17px;margin:20px 0}
.stats{display:flex;gap:24px;flex-wrap:wrap}
.stats b{display:block;font-size:48px!important;font-family:"Nanum Pen Script",cursive;font-weight:400;line-height:1}
.stats span{font-size:13px;color:var(--mute)}
.collage{position:relative;height:440px}
.collage .pol{position:absolute;width:52%}
.collage .pol:nth-child(1){left:0;top:4%;--r:-6deg}
.collage .pol:nth-child(2){right:0;top:0;--r:5deg}
.collage .pol:nth-child(3){left:24%;top:34%;--r:-1.5deg;z-index:2}
.entries{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:36px;padding:10px 4px}
.art{aspect-ratio:6/5;display:grid;place-items:center;overflow:hidden;position:relative}
.books{display:flex;align-items:flex-end;gap:6px;height:72%;border-bottom:14px solid #9c7a54;padding:0 12%;width:100%}
.books i{flex:1;border-radius:3px 3px 0 0}
.stamp{width:58%;aspect-ratio:1;border:4px solid #c0533f;border-radius:50%;display:grid;place-items:center;color:#c0533f;transform:rotate(12deg);outline:2px dashed #c0533f;outline-offset:-14px;font-size:34px}
.minis{position:relative;width:80%;height:70%}
.minis span{position:absolute;width:42%;aspect-ratio:4/5;background:#fffdf8;padding:6%;box-shadow:0 6px 14px rgba(0,0,0,.18)}
.minis span i{display:block;width:100%;aspect-ratio:1}
.cards{display:grid;gap:30px 24px;grid-template-columns:repeat(auto-fill,minmax(min(100%,230px),1fr));padding:10px 4px}
.band{height:84px;background:linear-gradient(170deg,var(--c1),#f6ebd6)}
.shelf{display:flex;align-items:flex-end;gap:6px;overflow-x:auto;padding:24px 4px 0;border-bottom:18px solid #9c7a54}
.book{flex:1 0 42px;height:var(--h);background:var(--c);border-radius:4px 4px 0 0;color:#fff!important;text-decoration:none;display:flex;flex-direction:column;align-items:center;justify-content:space-between;padding:12px 0 8px;box-shadow:inset -4px 0 0 rgba(0,0,0,.12);transition:transform .15s}
.book:hover{transform:translateY(-8px)}
.book .y{writing-mode:vertical-rl;font-family:"Nanum Gothic Coding",monospace;letter-spacing:.12em;font-size:15px}
.book .k{font-size:11px;background:rgba(0,0,0,.18);border-radius:8px;padding:0 6px}
.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:13px;color:var(--soft);margin-top:14px}
.legend i{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:6px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}
.chip{border:1.5px solid var(--line);border-radius:18px;padding:5px 14px;text-decoration:none;font-size:14px;background:var(--paper)}
.chip.on{background:var(--ink);color:var(--bg)!important;border-color:var(--ink)}
.tickets{display:grid;gap:24px;grid-template-columns:repeat(auto-fill,minmax(min(100%,270px),1fr));padding:10px 4px}
.tk{display:flex;background:var(--paper);border-radius:10px;box-shadow:0 8px 20px var(--shadow);text-decoration:none;min-height:150px;transform:rotate(var(--r,0deg));transition:transform .2s}
.tk:hover{transform:translateY(-4px)}
.tk .stub{flex:0 0 62px;background:var(--c);border-radius:10px 0 0 10px;display:grid;place-items:center;color:#fff;border-right:2px dashed var(--paper)}
.tk .stub span{writing-mode:vertical-rl;font-family:"Nanum Gothic Coding",monospace;font-size:13px;letter-spacing:.15em}
.tk .body{padding:20px 22px;display:flex;flex-direction:column;justify-content:space-between}
.tk .kk{font-size:12px;color:var(--mute);font-family:"Nanum Gothic Coding",monospace}
.tk .t{font-size:38px;margin:4px 0;color:var(--ink)}
.empty{background:var(--paper);border:1.5px dashed var(--line);padding:32px 24px;text-align:center;color:var(--soft);margin:14px 0}
.empty .hand{font-size:34px;color:var(--ink)}
.story{white-space:pre-wrap;background:var(--paper);padding:22px 24px;border-left:4px solid var(--tape);line-height:1.85}
.meta{display:grid;grid-template-columns:auto 1fr;gap:6px 16px;margin:14px 0;font-size:15px}
.meta dt{color:var(--mute);font-size:13px}
.meta dd{margin:0}
.foot{border-top:1.5px dashed var(--line);margin-top:56px;padding-top:20px;color:var(--mute);font-size:13px;display:flex;justify-content:space-between;flex-wrap:wrap}
.foot .hand{font-size:26px;color:var(--soft)}
.stButton>button,.stFormSubmitButton>button{border-radius:22px;min-height:44px}
@media(max-width:820px){.hero,.entries{grid-template-columns:1fr}.collage{height:360px}}
</style>
"""


def md(s):
    st.markdown(s, unsafe_allow_html=True)


# ───────────────────────── 조각 ─────────────────────────
def photo_box(m):
    c1, c2 = tone(m["id"])
    photos = m.get("photos") or []
    src = thumb(photos[0]) if photos else ""
    if src:
        return f'<div class="img" style="--c1:{c1};--c2:{c2}"><img src="{src}" alt=""></div>'
    return f'<div class="img e" style="--c1:{c1};--c2:{c2}"></div>'


def mem_card(m, i):
    r = [-2, 1.5, -1, 2, -1.5, 1][i % 6]
    return (f'<a class="pol" target="_self" style="--r:{r}deg" href="{link("memory", id=m["id"])}">'
            f'{photo_box(m)}<div class="t hand">{esc(m["title"])}</div>'
            f'<div class="m"><span>{esc(m.get("place"))}</span><span>{fmt_date(m.get("date"))}</span></div></a>')


def mem_grid(items, preset=None):
    if not items:
        md('<div class="empty"><p class="hand">아직 이 칸에 담긴 추억이 없어요</p>'
           '<p style="margin:0">아래 버튼으로 첫 번째 추억을 올려 보세요.</p></div>')
        if st.button("＋ 이 칸에 추억 올리기", key="empty_add"):
            go("new", **(preset or {}))
        return
    md('<div class="grid">' + "".join(mem_card(m, i) for i, m in enumerate(items)) + "</div>")


def head(title, sub, back_href, back_label):
    md(f'<div class="ph"><a class="back" target="_self" href="{back_href}">← {back_label}</a><br>'
       f'<h1 class="hand">{title}</h1>{f"<p>{sub}</p>" if sub else ""}</div>')


def sort_desc(items):
    return sorted(items, key=lambda m: str(m.get("date", "")), reverse=True)


def in_range(items, a, b):
    return [m for m in items if a <= year_of(m) <= b]


# ───────────────────────── 페이지 ─────────────────────────
def page_home(mems):
    with_photo = [m for m in sort_desc(mems) if m.get("photos")][:3]
    if with_photo:
        col = "".join(
            f'<a class="pol" target="_self" href="{link("memory", id=m["id"])}">{photo_box(m)}'
            f'<div class="t hand">{esc(m["title"])}</div><div class="m"><span>{esc(m.get("place"))}</span>'
            f'<span>{fmt_date(m.get("date"))}</span></div></a>' for m in with_photo)
        note = ""
    else:
        col = "".join(
            f'<div class="pol"><div class="img e" style="--c1:{TONES[i][0]};--c2:{TONES[i][1]}"></div>'
            f'<div class="t hand">{t}</div><div class="m"><span></span><span>{d}</span></div></div>'
            for i, (t, d) in enumerate([("바다 여행", "2025.07.21"), ("생일 파티", "2025.11.03"), ("졸업식", "2025.02.14")]))
        note = '<p style="text-align:center;font-size:13px;color:var(--mute);margin-top:8px">예시 사진 자리예요. 추억을 올리면 최근 사진으로 바뀌어요.</p>'
    groups_n = len({m.get("group") for m in mems if m.get("group")})
    events_n = sum(1 for m in mems if m.get("event"))
    books = "".join(f'<i style="height:{h}%;background:{s["c"]}"></i>' for h, s in zip([70, 88, 62, 80, 74], STAGES))
    minis = "".join(
        f'<span style="left:{l}%;top:{t}%;transform:rotate({r}deg)"><i style="background:{g["c1"]}"></i></span>'
        for (l, t, r), g in zip([(4, 18, -12), (54, 22, 11), (29, 4, 2)], GROUPS))
    md(f"""
<div class="hero">
  <div>
    <p class="mono" style="font-size:13px;color:var(--mute);margin:0 0 10px">OUR MEMORY BOX · since 2006</p>
    <h1 class="hand">우리들의 추억 상자</h1>
    <p class="lead">함께 웃고 떠들던 날들을 한곳에 모아 두었어요.<br>사진 한 장, 글 한 줄로 그날로 돌아가 볼까요?</p>
    <div class="stats"><div><b>{len(mems)}</b><span>담긴 추억</span></div><div><b>{groups_n}</b><span>추억이 있는 모임</span></div><div><b>{events_n}</b><span>특별한 행사 추억</span></div></div>
  </div>
  <div><div class="collage">{col}</div>{note}</div>
</div>
<div class="sec"><h2 class="hand" style="text-align:center">어디서부터 돌아볼까요?</h2><hr></div>
<div class="entries">
  <a class="pol" target="_self" style="--r:2deg" href="{link('years')}"><div class="art" style="background:#e7d5b5"><div class="books">{books}</div></div><div class="t hand" style="font-size:42px">연도별</div><div style="font-size:14px;color:var(--soft)">1~9살, 10대, 20대 · 학교별 · 2006~2026 한 해씩</div><span class="go">들어가기 →</span></a>
  <a class="pol" target="_self" style="--r:-1.5deg" href="{link('groups')}"><div class="art" style="background:#d6e2d0"><div class="minis">{minis}</div></div><div class="t hand" style="font-size:42px">모임별</div><div style="font-size:14px;color:var(--soft)">가족, 아지트, 종암의 진국, 농구팸, 일본팟</div><span class="go">들어가기 →</span></a>
  <a class="pol" target="_self" style="--r:-2.5deg" href="{link('events')}"><div class="art" style="background:#f1d2c8"><div class="stamp hand">특별한 날</div></div><div class="t hand" style="font-size:42px">특별한 행사</div><div style="font-size:14px;color:var(--soft)">졸업식과 여행, 꼭 기억하고 싶은 날들</div><span class="go">들어가기 →</span></a>
</div>""")


def range_card(g, i, mems):
    n = len(in_range(mems, g["from"], g["to"]))
    end = "" if g["id"] == "sch-adult" else g["to"]
    r = [-1.5, 1, -1, 1.5][i % 4]
    return (f'<a class="pol" target="_self" style="--r:{r}deg" href="{link("range", id=g["id"])}">'
            f'<div class="band" style="--c1:{g["c"]}"></div><div class="t hand" style="font-size:40px">{g["name"]}</div>'
            f'<div class="m"><span>{g["from"]} — {end}</span><span>추억 {n}개 →</span></div></a>')


def page_years(mems):
    head("연도별", "나이로, 학교로 크게 묶어 보거나 한 해씩 골라 돌아봐요.", link("home"), "처음으로")
    md('<div class="sec"><h2 class="hand">나이로 묶어 보기</h2><hr></div><div class="cards">'
       + "".join(range_card(g, i, mems) for i, g in enumerate(AGES)) + "</div>")
    md('<div class="sec"><h2 class="hand">학교로 묶어 보기</h2><hr></div><div class="cards">'
       + "".join(range_card(g, i, mems) for i, g in enumerate(SCHOOLS)) + "</div>")
    books = []
    for y in range(BIRTH, LAST + 1):
        n = sum(1 for m in mems if year_of(m) == y)
        h = [220, 240, 210, 236, 226][y % 5]
        books.append(f'<a class="book" target="_self" style="--c:{stage_of(y)["c"]};--h:{h}px" href="{link("year", y=y)}" '
                     f'title="{y}년 · {y - BIRTH + 1}살"><span class="y">{y}</span><span class="k">{n}</span></a>')
    legend = "".join(f'<span><i style="background:{s["c"]}"></i>{s["name"]}</span>' for s in STAGES)
    md('<div class="sec"><h2 class="hand">한 해씩 보기</h2><hr></div><div class="shelf">' + "".join(books)
       + f'</div><div class="legend">{legend}<span>책 아래 숫자는 그해 추억 개수예요</span></div>')


def page_range(mems, gid):
    g = by_id(AGES, gid) or by_id(SCHOOLS, gid)
    if not g:
        return go("years")
    items = sort_desc(in_range(mems, g["from"], g["to"]))
    head(g["name"], f'{g["from"]}년부터 {g["to"]}년까지의 추억 {len(items)}개', link("years"), "연도별")
    md('<div class="chips">' + "".join(
        f'<a class="chip" target="_self" href="{link("year", y=y)}">{y}</a>' for y in range(g["from"], g["to"] + 1)) + "</div>")
    mem_grid(items, {"date": f'{g["from"]}-01-01'})


def page_year(mems, y):
    if not BIRTH <= y <= LAST:
        return go("years")
    items = sort_desc([m for m in mems if year_of(m) == y])
    head(f"{y}년", f'{y - BIRTH + 1}살 · {stage_of(y)["name"]} · 추억 {len(items)}개', link("years"), "연도별")
    md('<div class="chips">' + "".join(
        f'<a class="chip {"on" if k == y else ""}" target="_self" href="{link("year", y=k)}">{k}</a>'
        for k in range(BIRTH, LAST + 1)) + "</div>")
    mem_grid(items, {"date": f"{y}-01-01"})


def page_groups(mems):
    head("모임별", "함께한 사람들끼리 모아 둔 추억이에요. 모임을 눌러 들어가 보세요.", link("home"), "처음으로")
    cards = []
    for g in GROUPS:
        items = sort_desc([m for m in mems if m.get("group") == g["id"]])
        p = next((m for m in items if m.get("photos")), None)
        src = thumb(p["photos"][0]) if p else ""
        img = (f'<div class="img" style="--c1:{g["c1"]};--c2:{g["c2"]}"><img src="{src}" alt=""></div>' if src
               else f'<div class="img e" style="--c1:{g["c1"]};--c2:{g["c2"]}"></div>')
        cards.append(f'<a class="pol" target="_self" style="--r:{g["r"]}deg" href="{link("group", id=g["id"])}">{img}'
                     f'<div class="t hand" style="font-size:40px">{g["name"]}</div>'
                     f'<div class="m"><span>추억 {len(items)}개</span><span class="go">보러 가기 →</span></div></a>')
    md('<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr))">' + "".join(cards) + "</div>")


def page_group(mems, gid):
    g = by_id(GROUPS, gid)
    if not g:
        return go("groups")
    items = sort_desc([m for m in mems if m.get("group") == gid])
    head(g["name"], f'{g["name"]}과 함께한 추억 {len(items)}개', link("groups"), "모임별")
    md('<div class="chips">' + "".join(
        f'<a class="chip {"on" if x["id"] == gid else ""}" target="_self" href="{link("group", id=x["id"])}">{x["name"]}</a>'
        for x in GROUPS) + "</div>")
    mem_grid(items, {"group": gid})


def ticket(e, i, mems):
    n = sum(1 for m in mems if m.get("event") == e["id"])
    no = EVENTS.index(e) + 1
    return (f'<a class="tk" target="_self" style="--c:{e["c"]};--r:{1 if i % 2 else -1}deg" href="{link("event", id=e["id"])}">'
            f'<div class="stub"><span>No.{no:02d}</span></div><div class="body"><span class="kk">{e["kind"]} · 추억 {n}개</span>'
            f'<span class="t hand">{e["name"]}</span><span class="go">들어가기 →</span></div></a>')


def page_events(mems):
    head("특별한 행사", "꼭 기억하고 싶은 날들을 티켓처럼 모아 두었어요.", link("home"), "처음으로")
    for kind in ("졸업식", "여행"):
        es = [e for e in EVENTS if e["kind"] == kind]
        md(f'<div class="sec"><h2 class="hand">{kind}</h2><hr></div><div class="tickets">'
           + "".join(ticket(e, i, mems) for i, e in enumerate(es)) + "</div>")


def page_event(mems, eid):
    e = by_id(EVENTS, eid)
    if not e:
        return go("events")
    items = sort_desc([m for m in mems if m.get("event") == eid])
    head(e["name"], f'{e["kind"]} · 추억 {len(items)}개', link("events"), "특별한 행사")
    md('<div class="chips">' + "".join(
        f'<a class="chip {"on" if x["id"] == eid else ""}" target="_self" href="{link("event", id=x["id"])}">{x["name"]}</a>'
        for x in EVENTS) + "</div>")
    mem_grid(items, {"event": eid})


def page_memory(mems, mid):
    m = next((x for x in mems if x["id"] == mid), None)
    if not m:
        head("추억을 찾을 수 없어요", "지워졌거나 주소가 잘못됐어요.", link("home"), "처음으로")
        return
    y = year_of(m)
    md(f'<a class="back" target="_self" href="{link("year", y=y)}">← {y}년 추억</a>')
    left, right = st.columns([1.3, 1], gap="large")
    with left:
        photos = [p for p in m.get("photos") or [] if has_photo(p)]
        if photos:
            if len(photos) > 1:
                idx = st.slider("사진", 1, len(photos), 1, key=f"ph_{mid}", label_visibility="collapsed")
                st.image(full_src(photos[idx - 1]), width="stretch", caption=f"{idx} / {len(photos)}")
                st.image([full_src(p, small=True) for p in photos], width=90)
            else:
                st.image(full_src(photos[0]), width="stretch")
        else:
            c1, c2 = tone(m["id"])
            md(f'<div class="pol"><div class="img e" style="--c1:{c1};--c2:{c2}"></div></div>'
               '<p style="font-size:13px;color:var(--mute)">사진이 아직 없어요.</p>')
    with right:
        g, e = by_id(GROUPS, m.get("group")), by_id(EVENTS, m.get("event"))
        rows = [("날짜", f'{fmt_date(m.get("date"))} · <a target="_self" href="{link("year", y=y)}">{y}년</a> ({y - BIRTH + 1}살, {stage_of(y)["name"]})'),
                ("장소", esc(m.get("place")) or "적지 않았어요")]
        if g:
            rows.append(("모임", f'<a target="_self" href="{link("group", id=g["id"])}">{g["name"]}</a>'))
        if e:
            rows.append(("행사", f'<a target="_self" href="{link("event", id=e["id"])}">{e["name"]}</a>'))
        md(f'<h1 class="hand" style="font-size:clamp(52px,7vw,76px);margin:0;padding:0;color:var(--ink)">{esc(m["title"])}</h1>'
           '<dl class="meta">' + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>")
        if m.get("text"):
            md(f'<p class="story">{esc(m["text"])}</p>')
        else:
            st.caption("아직 적힌 글이 없어요.")
        c1, c2 = st.columns(2)
        if c1.button("고치기", width="stretch"):
            go("edit", id=mid)
        if c2.button("지우기", width="stretch"):
            st.session_state["confirm_del"] = mid
        if st.session_state.get("confirm_del") == mid:
            st.warning("이 추억을 지울까요? 지운 추억과 사진은 되돌릴 수 없어요.")
            a, b = st.columns(2)
            pw = st.text_input("편집 비밀번호", type="password", key="del_pw") if EDIT_PASSWORD else ""
            if a.button("지우기", type="primary", width="stretch", key="del_yes"):
                if not password_ok(pw):
                    st.error("비밀번호가 맞지 않아요.")
                    return
                try:
                    delete_memory(mid)
                except Exception:
                    st.error("지우지 못했어요. 잠시 뒤 다시 눌러 주세요.")
                    return
                for p in m.get("photos") or []:
                    remove_photo(p)
                st.session_state.pop("confirm_del", None)
                go("year", y=y)
            if b.button("그대로 두기", width="stretch", key="del_no"):
                st.session_state.pop("confirm_del", None)
                st.rerun()


def page_form(mems, mid=None, preset=None):
    m = next((x for x in mems if x["id"] == mid), None) if mid else None
    preset = preset or {}
    back = link("memory", id=mid) if m else link("home")
    head("추억 고치기" if m else "새 추억 올리기", "제목과 날짜는 꼭 적어 주세요.", back, "돌아가기")

    g_opts = [""] + [g["id"] for g in GROUPS]
    e_opts = [""] + [e["id"] for e in EVENTS]
    names = {"": "고르지 않음", **{g["id"]: g["name"] for g in GROUPS}, **{e["id"]: e["name"] for e in EVENTS}}

    def default_date():
        raw = (m or {}).get("date") or preset.get("date")
        try:
            return date.fromisoformat(raw) if raw else now_kst().date()
        except ValueError:
            return now_kst().date()

    keep = list((m or {}).get("photos") or [])
    if keep:
        st.write("올라가 있는 사진 (체크를 풀면 빠져요)")
        cols = st.columns(min(6, len(keep)))
        for i, p in enumerate(keep):
            with cols[i % len(cols)]:
                if has_photo(p):
                    st.image(full_src(p, small=True), width="stretch")
                st.checkbox("남기기", value=True, key=f"keep_{i}_{p}")

    with st.form("memory_form", clear_on_submit=False):
        title = st.text_input("제목 *", value=(m or {}).get("title", ""), max_chars=60, placeholder="예: 바다 보러 간 날")
        c1, c2 = st.columns(2)
        d = c1.date_input("날짜 *", value=default_date(), min_value=date(2006, 1, 1), max_value=now_kst().date(), format="YYYY.MM.DD")
        place = c2.text_input("장소", value=(m or {}).get("place", ""), max_chars=60, placeholder="예: 강릉 안목해변")
        c3, c4 = st.columns(2)
        gsel = (m or {}).get("group") or preset.get("group", "")
        esel = (m or {}).get("event") or preset.get("event", "")
        group = c3.selectbox("모임", g_opts, index=g_opts.index(gsel) if gsel in g_opts else 0, format_func=names.get)
        event = c4.selectbox("특별한 행사", e_opts, index=e_opts.index(esel) if esel in e_opts else 0, format_func=names.get)
        text = st.text_area("글", value=(m or {}).get("text", ""), height=180, max_chars=5000, placeholder="그날 있었던 일을 적어 두세요")
        files = st.file_uploader("사진 (여러 장 고를 수 있어요)", type=["jpg", "jpeg", "png", "webp", "gif"], accept_multiple_files=True)
        pw = st.text_input("편집 비밀번호", type="password", help="추억을 올리거나 고칠 때 필요한 비밀번호예요.") if EDIT_PASSWORD else ""
        ok = st.form_submit_button("저장하기", type="primary")

    if ok:
        if not title.strip():
            st.error("제목을 적어 주세요.")
            return
        if not password_ok(pw):
            st.error("비밀번호가 맞지 않아요.")
            return
        kept = [p for i, p in enumerate(keep) if st.session_state.get(f"keep_{i}_{p}", True)]
        new = []
        with st.spinner("사진을 저장하는 중…"):
            for f in files or []:
                try:
                    new.append(store_photo(f))
                except Exception:
                    st.warning(f"{f.name} 은(는) 열 수 없는 사진이라 건너뛰었어요.")
        now = now_kst().isoformat(timespec="seconds")
        new_id = mid or uuid.uuid4().hex[:10]
        body = {"id": new_id, "title": title.strip(), "date": d.isoformat(), "place": place.strip(),
                "group": group, "event": event, "text": text, "photos": kept + new,
                "createdAt": (m or {}).get("createdAt", now), "updatedAt": now}
        try:
            upsert_memory(body)
        except Exception:
            for p in new:
                remove_photo(p)
            st.error("저장하지 못했어요. 잠시 뒤 다시 눌러 주세요.")
            return
        for p in set(keep) - set(kept):
            remove_photo(p)
        go("memory", id=new_id)


# ───────────────────────── 시작 ─────────────────────────
st.set_page_config(page_title="우리들의 추억 상자", page_icon="📮", layout="wide")
md(CSS)

q = st.query_params
page = q.get("page", "home")
section = {"years": "years", "range": "years", "year": "years", "groups": "groups", "group": "groups",
           "events": "events", "event": "events"}.get(page, "")
nav = "".join(f'<a class="n {"on" if section == k else ""}" target="_self" href="{link(k)}">{v}</a>'
              for k, v in [("years", "연도별"), ("groups", "모임별"), ("events", "특별한 행사")])
md(f'<div class="topbar"><a class="logo hand" target="_self" href="{link("home")}">우리들의 추억 상자</a>{nav}'
   f'<a class="add" target="_self" href="{link("new")}">＋ 추억 올리기</a></div>')

mems = load_memories()
if page == "years":
    page_years(mems)
elif page == "range":
    page_range(mems, q.get("id", ""))
elif page == "year":
    try:
        page_year(mems, int(q.get("y", "0")))
    except ValueError:
        go("years")
elif page == "groups":
    page_groups(mems)
elif page == "group":
    page_group(mems, q.get("id", ""))
elif page == "events":
    page_events(mems)
elif page == "event":
    page_event(mems, q.get("id", ""))
elif page == "memory":
    page_memory(mems, q.get("id", ""))
elif page == "new":
    page_form(mems, preset={k: q.get(k) for k in ("date", "group", "event") if q.get(k)})
elif page == "edit":
    page_form(mems, mid=q.get("id"))
else:
    page_home(mems)

md('<div class="foot"><span class="hand">우리들의 추억 상자</span><span>우리끼리만 보는 공간 · 2006 — 2026</span></div>')
