# -*- coding: utf-8 -*-
"""
Midnight Studio - DApp Platform Hak Cipta & Royalti Musik
=========================================================
Streamlit + Web3.py + MetaMask + Hardhat (http://127.0.0.1:8545, Chain ID 31337)

Cara menjalankan:
    1. npx hardhat node
    2. npx hardhat run scripts/deploy.js --network localhost   (menghasilkan deployment.json)
    3. pip install streamlit web3
    4. streamlit run app.py

Berkas yang dibaca:
    - deployment.json (root)  -> alamat kontrak
    - artifacts/contracts/BlockchainHakCipta_Royalti.sol/BlockchainHakCipta.json -> ABI

Berkas yang dibuat otomatis:
    - media_uploads/            -> audio_<idLagu>.<ext>, cover_<idLagu>.<ext>
    - media_metadata.json       -> metadata lokal (nama berkas, SHA-256, dll.)
    - metamask_component/       -> frontend komponen MetaMask (HTML/JS murni)
    - .streamlit/config.toml    -> tema gelap (berlaku pada peluncuran berikutnya)
"""

import base64
import hashlib
import html
import json
import math
import re
import textwrap
import uuid
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

def _favicon():
    """Ikon tab browser berupa gelombang suara (digambar dengan PIL bila tersedia)."""
    try:
        from PIL import Image, ImageDraw

        im = Image.new("RGBA", (64, 64), (9, 11, 10, 255))
        d = ImageDraw.Draw(im)
        for i, (y0, y1) in enumerate([(26, 38), (18, 46), (8, 56), (20, 44), (14, 50)]):
            x = 10 + i * 10
            d.rounded_rectangle([x, y0, x + 5, y1], radius=2, fill=(63, 191, 147, 255))
        return im
    except Exception:
        return None


st.set_page_config(
    page_title="Midnight Studio",
    page_icon=_favicon(),
    layout="wide",
    initial_sidebar_state="expanded",
)

try:
    from web3 import Web3

    WEB3_ERR = None
except Exception as _exc:  # pragma: no cover
    Web3 = None
    WEB3_ERR = _exc

# ----------------------------------------------------------------------------
# KONFIGURASI
# ----------------------------------------------------------------------------
RPC_URL = "http://127.0.0.1:8545"
CHAIN_ID = 31337
BASE_DIR = Path(__file__).resolve().parent
DEPLOY_FILE = BASE_DIR / "deployment.json"
ABI_PATH = (
    BASE_DIR
    / "artifacts"
    / "contracts"
    / "BlockchainHakCipta_Royalti.sol"
    / "BlockchainHakCipta.json"
)
MEDIA_DIR = BASE_DIR / "media_uploads"
META_FILE = BASE_DIR / "media_metadata.json"
COMP_DIR = BASE_DIR / "metamask_component"

JENIS = ["HakCipta", "Spotify", "YouTube", "Pembayaran"]
KONSENSUS = ["PoA", "PBFT"]
STATUS_PROPOSAL = ["Menunggu", "Disepakati", "Ditolak"]
PAGES = [
    "Dashboard",
    "Music Catalog",
    "Register & Vote",
    "Music Detail",
    "Royalty Distribution",
    "Royalty History",
    "Wallet & Transaction",
]

AUDIO_EXT = (".mp3", ".wav", ".ogg")
COVER_EXT = (".jpg", ".jpeg", ".png")
AUDIO_MIME = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg"}
SATUAN = "ETH"

C_BG = "#0D100F"
C_CARD = "#131716"
C_EM = "#3FBF93"
C_EM2 = "#10B981"
C_CREAM = "#F5E6C8"
C_CREAM2 = "#E8D8B5"

ADDR_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")

# ----------------------------------------------------------------------------
# UTILITAS UMUM
# ----------------------------------------------------------------------------


def esc(x):
    return html.escape(str(x), quote=True)


def h(s):
    """Gabungkan HTML multi-baris menjadi satu baris (menghindari code-block Markdown)."""
    return "".join(line.strip() for line in str(s).strip().splitlines())


def to_hex(b):
    if b is None:
        return ""
    if isinstance(b, str):
        return b if b.startswith("0x") else "0x" + b
    try:
        return "0x" + bytes(b).hex()
    except Exception:
        return str(b)


def short_addr(a):
    a = str(a or "")
    return a[:5] + "..." + a[-5:] if len(a) > 12 else a


def short_hash(x, n=9):
    x = str(x or "")
    if not x:
        return "—"
    return x[:n] + "..." if len(x) > n + 3 else x


def g(obj, idx, name):
    """Ambil field dari tuple/list/dict hasil pemanggilan kontrak."""
    if isinstance(obj, Mapping):
        if name in obj:
            return obj[name]
        vals = list(obj.values())
        return vals[idx] if idx < len(vals) else None
    try:
        return obj[idx]
    except Exception:
        return getattr(obj, name, None)


def enum_label(lst, v):
    try:
        v = int(v)
        return lst[v] if 0 <= v < len(lst) else str(v)
    except Exception:
        return str(v)


def fmt_num(v):
    try:
        return f"{int(v):,}"
    except Exception:
        return str(v)


def fmt_royalti(v, with_unit=True):
    try:
        v = int(v)
    except Exception:
        return str(v)
    if v >= 10 ** 15:  # kemungkinan satuan wei
        s = f"{v / 1e18:,.4f}".rstrip("0").rstrip(".")
    else:
        s = f"{v:,}"
    return f"{s} {SATUAN}" if with_unit else s


def fmt_time(ts):
    try:
        return datetime.fromtimestamp(int(ts)).strftime("%d %b %Y %H:%M")
    except Exception:
        return "—"


def rerun():
    fn = getattr(st, "rerun", None) or getattr(st, "experimental_rerun", None)
    fn()


def nice_top(v):
    if v <= 0:
        return 4.0
    e = math.floor(math.log10(v))
    cands = sorted(m * (10 ** p) for p in range(e - 2, e + 2) for m in (4, 8, 12, 16, 20, 40, 80))
    for c in cands:
        if c >= v:
            return float(c)
    return float(v)


def fmt_axis(v):
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


# ----------------------------------------------------------------------------
# METADATA MEDIA LOKAL
# ----------------------------------------------------------------------------


def load_meta():
    try:
        if META_FILE.exists():
            return json.loads(META_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def save_meta(meta):
    try:
        META_FILE.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        st.warning(f"Gagal menyimpan media_metadata.json: {exc}")


def find_media(idl, kind, meta):
    fn = (meta.get(str(idl)) or {}).get(kind)
    if fn:
        p = MEDIA_DIR / fn
        if p.exists():
            return p
    for ext in (AUDIO_EXT if kind == "audio" else COVER_EXT):
        p = MEDIA_DIR / f"{kind}_{idl}{ext}"
        if p.exists():
            return p
    return None


def save_media(idl, audio_file, cover_file, digest):
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    meta = load_meta()
    entry = {
        "audio": None,
        "cover": None,
        "sha256": digest,
        "audio_name": None,
        "size": None,
        "uploaded_at": datetime.now().isoformat(timespec="seconds"),
        "status": "pending",
    }
    if audio_file is not None:
        ext = Path(audio_file.name).suffix.lower()
        for old in MEDIA_DIR.glob(f"audio_{idl}.*"):
            old.unlink(missing_ok=True)
        fn = f"audio_{idl}{ext}"
        data = audio_file.getvalue()
        (MEDIA_DIR / fn).write_bytes(data)
        entry.update({"audio": fn, "audio_name": audio_file.name, "size": len(data)})
    if cover_file is not None:
        ext = Path(cover_file.name).suffix.lower()
        for old in MEDIA_DIR.glob(f"cover_{idl}.*"):
            old.unlink(missing_ok=True)
        fn = f"cover_{idl}{ext}"
        (MEDIA_DIR / fn).write_bytes(cover_file.getvalue())
        entry["cover"] = fn
    meta[str(idl)] = entry
    save_meta(meta)


def remove_media(idl):
    meta = load_meta()
    for p in MEDIA_DIR.glob(f"audio_{idl}.*"):
        p.unlink(missing_ok=True)
    for p in MEDIA_DIR.glob(f"cover_{idl}.*"):
        p.unlink(missing_ok=True)
    if str(idl) in meta:
        meta.pop(str(idl))
        save_meta(meta)


def mark_media_registered(idl):
    meta = load_meta()
    if str(idl) in meta:
        meta[str(idl)]["status"] = "registered"
        save_meta(meta)


@st.cache_data(show_spinner=False, max_entries=48)
def read_bytes_cached(path_str, mtime):
    return Path(path_str).read_bytes()


@st.cache_data(show_spinner=False, max_entries=48)
def sha256_file_cached(path_str, mtime):
    return hashlib.sha256(Path(path_str).read_bytes()).hexdigest()


@st.cache_data(show_spinner=False, max_entries=64)
def cover_data_uri(path_str, mtime):
    raw = Path(path_str).read_bytes()
    try:
        from io import BytesIO

        from PIL import Image  # opsional

        im = Image.open(BytesIO(raw)).convert("RGB")
        im.thumbnail((640, 640))
        buf = BytesIO()
        im.save(buf, format="JPEG", quality=86)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        ext = Path(path_str).suffix.lower()
        mime = "image/png" if ext == ".png" else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode(raw).decode()


def art_svg(seed, title):
    """Artwork bawaan (gelombang suara / vinyl) bila cover belum diunggah."""
    d = hashlib.sha256(f"{seed}|{title}".encode("utf-8")).digest()
    palettes = [
        ("#0f766e", "#0b2a3a", "#25B883"),
        ("#3b2d1c", "#12100d", "#F5E6C8"),
        ("#115e59", "#0a1d33", "#7ee0b8"),
        ("#4a3b22", "#17120d", "#E8D8B5"),
    ]
    c1, c2, accent = palettes[d[0] % len(palettes)]
    vinyl = d[1] % 2 == 1
    parts = []
    n = 33
    if not vinyl:
        for i in range(n):
            env = 0.3 + 0.7 * math.sin(math.pi * i / (n - 1))
            hh = 16 + (d[i % 32] / 255.0) * 130 * env
            x = 46 + i * 9.6
            col = accent if i % 3 else "#F5E6C8"
            parts.append(
                f'<rect x="{x:.1f}" y="{200 - hh / 2:.1f}" width="5" height="{hh:.1f}" rx="2.5" fill="{col}" opacity="0.92"/>'
            )
    else:
        parts.append('<circle cx="235" cy="205" r="140" fill="#0c0c0e"/>')
        for r in (120, 100, 80, 60):
            parts.append(f'<circle cx="235" cy="205" r="{r}" fill="none" stroke="#2a2a2e" stroke-width="1.5"/>')
        parts.append(f'<circle cx="235" cy="205" r="44" fill="{accent}"/>')
        parts.append('<circle cx="235" cy="205" r="6" fill="#0c0c0e"/>')
        for i in range(0, 18):
            hh = 20 + (d[i] / 255.0) * 90
            parts.append(
                f'<rect x="{40 + i * 7}" y="{200 - hh / 2:.1f}" width="4" height="{hh:.1f}" rx="2" fill="{accent}" opacity="0.55"/>'
            )
    lines = textwrap.wrap(str(title) or "Untitled", width=14)[:2] or ["Untitled"]
    texts = ""
    y0 = 62 if not vinyl else 56
    for k, line in enumerate(lines):
        texts += (
            f'<text x="200" y="{y0 + k * 34}" text-anchor="middle" font-family="Arial, sans-serif" '
            f'font-weight="700" font-size="30" fill="#ffffff">{esc(line)}</text>'
        )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400">'
        f'<rect width="400" height="400" fill="{c2}"/>'
        + "".join(parts)
        + texts
        + f'<text x="200" y="372" text-anchor="middle" font-family="Arial, sans-serif" font-size="16" fill="{accent}" opacity="0.9">Midnight Studio</text>'
        "</svg>"
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()



# ----------------------------------------------------------------------------
# CSS  (sistem desain: sidebar kiri permanen, permukaan datar, garis tipis)
# ----------------------------------------------------------------------------
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap');
:root{
  --bg:#0D100F; --side:#090B0A; --surf:#131716; --line:#212825; --line2:#2E3732;
  --txt:#E4E8E3; --mut:#8B968F; --acc:#3FBF93; --acc-ink:#06150F; --cream:#E6D9B8;
  --warn:#D8A64B; --bad:#E36A60; --sb:236px;
  --sans:'IBM Plex Sans','Segoe UI',system-ui,-apple-system,sans-serif;
  --mono:'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:var(--bg)!important;color:var(--txt);font-family:var(--sans)}
.stApp, .stApp [data-testid="stMarkdownContainer"], .stApp label, .stApp p{font-family:var(--sans)}
.stApp [data-testid="stMarkdownContainer"], .stApp label{color:var(--txt)}
.stApp [data-testid="stCaptionContainer"], .stApp small{color:var(--mut)}
#MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"], .stDeployButton,
[data-testid="stSidebarCollapseButton"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"], [data-testid="stSidebarHeader"]{display:none!important}
.block-container{max-width:1240px;padding:2.4rem 2.8rem 3rem!important}

/* ---------- Sidebar permanen ---------- */
section[data-testid="stSidebar"]{width:var(--sb)!important;min-width:var(--sb)!important;max-width:var(--sb)!important;background:var(--side)!important;border-right:1px solid var(--line);transform:none!important;margin-left:0!important;visibility:visible!important}
section[data-testid="stSidebar"] > div{width:var(--sb)!important;background:var(--side)!important}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding:1.5rem 1rem 1.2rem}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div[data-testid="stVerticalBlock"]{min-height:calc(100vh - 3rem);gap:0}
section[data-testid="stSidebar"] [data-testid="stElementContainer"]:has(iframe){margin-top:auto}
section[data-testid="stSidebar"] iframe{border:0;width:100%;background:transparent;color-scheme:normal}
.brand{display:flex;align-items:center;gap:11px;padding:2px 6px 22px}
.brand svg{flex:none}
.brand .bn{font-size:15.5px;font-weight:600;letter-spacing:-.005em;line-height:1.2;color:var(--txt)}
.brand .bs{font-size:12px;color:var(--mut);line-height:1.3;margin-top:2px}
section[data-testid="stSidebar"] [class*="st-key-nav_"]{margin:0 0 2px;width:100%}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button{display:flex;justify-content:flex-start;align-items:center;gap:11px;width:100%;min-height:0;margin:0;padding:9px 10px;border:0;border-radius:4px;background:transparent;box-shadow:none;text-align:left}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button > div{justify-content:flex-start;margin:0;width:auto}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button::before{content:"";flex:none;width:17px;height:17px;background:var(--mut);-webkit-mask-size:contain;mask-size:contain;-webkit-mask-repeat:no-repeat;mask-repeat:no-repeat;-webkit-mask-position:center;mask-position:center}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button p{margin:0;font-size:14px;font-weight:400;color:var(--mut);white-space:nowrap;text-align:left}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button:hover{background:rgba(255,255,255,.04);border:0;color:var(--txt)}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button:hover p{color:var(--txt)}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"], section[data-testid="stSidebar"] [class*="st-key-nav_"] button[data-testid="stBaseButton-primary"]{background:rgba(255,255,255,.06);border:0;box-shadow:inset 2px 0 0 var(--acc)}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"]::before, section[data-testid="stSidebar"] [class*="st-key-nav_"] button[data-testid="stBaseButton-primary"]::before{background:var(--acc)}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"] p, section[data-testid="stSidebar"] [class*="st-key-nav_"] button[data-testid="stBaseButton-primary"] p{color:var(--txt);font-weight:500}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button:focus-visible{outline:2px solid var(--acc);outline-offset:-2px}

/* ---------- Header halaman & seksi ---------- */
.ph{display:flex;justify-content:space-between;align-items:flex-end;gap:12px 32px;flex-wrap:wrap;padding-bottom:18px;border-bottom:1px solid var(--line);margin-bottom:26px}
.ph .t{font-size:27px;font-weight:600;letter-spacing:-.015em;line-height:1.15;color:var(--txt)}
.ph .d{color:var(--mut);font-size:14px;margin-top:6px;max-width:64ch;line-height:1.5}
.ph .meta{display:flex;gap:20px;flex-wrap:wrap;font-size:13px;color:var(--txt)}
.ph .meta i{font-style:normal;color:var(--mut);margin-right:6px}
.sec{display:flex;justify-content:space-between;align-items:baseline;gap:16px;margin:34px 0 12px}
.sec .t{font-size:15px;font-weight:600;color:var(--txt)}
.sec .n{font-size:12.5px;color:var(--mut)}
.ic{display:inline-block;vertical-align:-3px;flex:none}
.dot{width:8px;height:8px;border-radius:50%;background:var(--acc);display:inline-block;margin-right:7px}
.dot.off{background:var(--bad)}
.empty{display:flex;gap:12px;align-items:flex-start;padding:18px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);color:var(--mut);font-size:14px;line-height:1.5}
.empty b{display:block;color:var(--txt);font-weight:500}
.empty .ic{margin-top:2px}
.notice{border-left:2px solid var(--warn);background:rgba(216,166,75,.07);padding:9px 14px;margin:0 0 18px;font-size:13.5px;color:var(--txt)}
.notice .ic{color:var(--warn);margin-right:8px}

/* ---------- Pita angka (dashboard & ringkasan) ---------- */
.ledger{display:grid;border-top:1px solid var(--line2);border-bottom:1px solid var(--line)}
.ledger.c4{grid-template-columns:1.5fr 1fr 1fr 1fr}
.ledger.c3{grid-template-columns:repeat(3,1fr)}
.ledger > div{padding:20px 24px 20px 0}
.ledger > div + div{padding-left:24px;border-left:1px solid var(--line)}
.ledger .l{font-size:13px;color:var(--mut)}
.ledger .v{font-size:28px;font-weight:600;letter-spacing:-.02em;margin-top:6px;font-variant-numeric:tabular-nums;line-height:1.15}
.ledger .big .v{font-size:38px;color:var(--cream)}
.ledger .s{font-size:12.5px;color:var(--mut);margin-top:5px}

/* ---------- Tabel ---------- */
.tbl-wrap{overflow-x:auto}
.stApp table.tbl{width:100%;border-collapse:collapse;font-size:13.5px;margin:0}
.stApp table.tbl th{text-align:left;font-weight:500;font-size:12.5px;color:var(--mut);padding:9px 14px 9px 0;background:transparent!important;border:0!important;border-bottom:1px solid var(--line2)!important;white-space:nowrap}
.stApp table.tbl td{padding:11px 14px 11px 0;background:transparent!important;border:0!important;border-bottom:1px solid var(--line)!important;vertical-align:middle;color:var(--txt)}
.stApp table.tbl tr:last-child td{border-bottom:0!important}
.stApp table.tbl th:last-child, .stApp table.tbl td:last-child{padding-right:0}
.tbl .num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.tbl th.num{text-align:right}
.tbl .nw{white-space:nowrap}
.tbl .main{display:block;color:var(--txt)}
.tbl .sub{display:block;color:var(--mut);font-size:12px;margin-top:1px}
.mono{font-family:var(--mono);font-size:12.5px}
.tbl .mono{color:#C9D1CB}
.cellflex{display:flex;align-items:center;gap:12px}
.thumb{width:38px;height:38px;object-fit:cover;border-radius:2px;display:block;flex:none;background:var(--surf)}
.stt{display:inline-flex;align-items:center;gap:6px;font-size:13px;white-space:nowrap}
.stt.ok{color:var(--acc)} .stt.wait{color:var(--warn)} .stt.bad{color:var(--bad)} .stt.info{color:var(--mut)}
.vote{display:inline-flex;align-items:center;gap:4px;margin-right:12px;white-space:nowrap}

/* ---------- Daftar peringkat & pembagian ---------- */
.rank{display:grid;grid-template-columns:minmax(80px,190px) 1fr 112px;gap:16px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line);font-size:13.5px}
.rank:first-child{border-top:1px solid var(--line2)}
.rank .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rank .track{height:6px;background:var(--line);border-radius:1px}
.rank .fill{height:100%;background:var(--acc);border-radius:1px}
.rank .val{text-align:right;font-variant-numeric:tabular-nums}
.split{display:flex;height:8px;min-width:90px;background:var(--line);border-radius:1px;overflow:hidden}
.split .a{background:var(--acc)} .split .b{background:#BFB08A}
.legend{display:flex;gap:18px;font-size:12.5px;color:var(--mut);margin:0 0 10px;flex-wrap:wrap}
.legend span::before{content:"";display:inline-block;width:9px;height:9px;margin-right:7px;background:var(--acc)}
.legend span.b::before{background:#BFB08A}

/* ---------- Daftar properti ---------- */
.kv{display:grid;grid-template-columns:190px 1fr;gap:16px;padding:10px 0;border-bottom:1px solid var(--line);font-size:13.5px}
.kv:first-child{border-top:1px solid var(--line2)}
.kv .k{color:var(--mut)}
.kv .v{color:var(--txt);word-break:break-all}
.kv .v.mono{color:#C9D1CB}
.hashbox{border-left:2px solid var(--acc);padding:4px 0 4px 14px;margin:10px 0 16px}
.hashbox .t{color:var(--mut);font-size:12.5px}
.hashbox .hv{font-family:var(--mono);font-size:12.5px;color:var(--cream);word-break:break-all;margin-top:3px}
.hashbox .hm{color:var(--mut);font-size:12.5px;margin-top:5px}

/* ---------- Sampul & lagu ---------- */
.tile .art{aspect-ratio:1/1;background:var(--surf);border-radius:2px;overflow:hidden}
.tile .art img{width:100%;height:100%;object-fit:cover;display:block}
.tile .ttl{font-size:14.5px;font-weight:500;margin-top:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tile .artist{color:var(--mut);font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tile .roy{color:var(--cream);font-size:13px;margin-top:3px;font-variant-numeric:tabular-nums}
.tile{margin-bottom:8px}
.noaudio{display:flex;align-items:center;gap:8px;color:var(--mut);font-size:13px;padding:8px 0 16px}
.song-title{font-size:26px;font-weight:600;letter-spacing:-.015em;line-height:1.2}
.song-sub{color:var(--mut);font-size:14px;margin-top:4px}
.facts{display:flex;gap:8px 24px;flex-wrap:wrap;margin:16px 0 4px;font-size:13px}
.facts i{font-style:normal;color:var(--mut);margin-right:6px}
.prop{padding:14px 0 8px;border-top:1px solid var(--line)}
.prop .pt{font-size:15px;font-weight:500}
.prop .ps{color:var(--mut);font-size:12.5px;margin:2px 0 8px}
.prop .pm{font-size:13px;color:var(--txt)}
.prop .pm i{font-style:normal;color:var(--mut);margin-right:5px}
.foot{color:var(--mut);font-size:12.5px;margin:44px 0 0;padding-top:14px;border-top:1px solid var(--line)}

/* ---------- Widget Streamlit ---------- */
.stApp [data-testid="stWidgetLabel"] p, .stApp [data-testid="stWidgetLabel"] label{font-size:13px;color:var(--mut)}
.stApp input, .stApp textarea{color:var(--txt)!important}
.stApp div[data-baseweb="input"], .stApp div[data-baseweb="base-input"], .stApp div[data-baseweb="textarea"], .stApp div[data-baseweb="select"] > div{background:var(--surf)!important;border-color:var(--line2)!important;border-radius:4px!important}
.stApp div[data-baseweb="input"] input, .stApp div[data-baseweb="select"] div{color:var(--txt)!important}
.stApp .stButton > button, .stApp .stDownloadButton > button{width:100%;border-radius:4px;border:1px solid var(--line2);background:transparent;color:var(--txt);font-weight:500;padding:.5rem 1rem;box-shadow:none}
.stApp .stButton > button p{color:inherit;font-family:var(--sans)}
.stApp .stButton > button:hover{border-color:var(--acc);background:rgba(63,191,147,.08);color:var(--txt)}
.stApp .stButton > button[kind="primary"], .stApp .stButton > button[data-testid="stBaseButton-primary"]{background:var(--acc);color:var(--acc-ink);border:1px solid var(--acc)}
.stApp .stButton > button[kind="primary"] p, .stApp .stButton > button[data-testid="stBaseButton-primary"] p{color:var(--acc-ink)}
.stApp .stButton > button[kind="primary"]:hover, .stApp .stButton > button[data-testid="stBaseButton-primary"]:hover{background:#56CFA6;border-color:#56CFA6}
.stApp .stButton > button:disabled{opacity:.4}
.stApp .stButton > button:focus-visible, .stApp input:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.stApp [data-testid="stFileUploaderDropzone"]{background:var(--surf);border:1px dashed var(--line2);border-radius:4px}
.stApp [data-testid="stFileUploaderDropzone"] *{color:var(--txt)}
.stApp [data-testid="stFileUploaderDropzone"] button{border-color:var(--line2);color:var(--txt);border-radius:4px}
.stApp audio{width:100%;height:38px;color-scheme:dark}
.stApp [data-testid="stAudio"]{margin-bottom:10px}
.stApp button[data-baseweb="tab"]{padding:10px 2px;margin-right:22px;background:transparent}
.stApp button[data-baseweb="tab"] p{color:var(--mut);font-size:14px;font-family:var(--sans)}
.stApp button[data-baseweb="tab"][aria-selected="true"] p{color:var(--txt);font-weight:500}
.stApp [data-baseweb="tab-highlight"]{background-color:var(--acc)!important;height:2px}
.stApp [data-baseweb="tab-border"]{background-color:var(--line)!important}
.stApp details{border:0!important;border-top:1px solid var(--line)!important;border-radius:0!important;background:transparent}
.stApp [data-testid="stAlert"]{border-radius:4px;background:var(--surf)!important;border:1px solid var(--line)}
.stApp [data-testid="stImage"] img{border-radius:2px}
.stApp hr{border-color:var(--line)}

/* ---------- Responsif ---------- */
@media (max-width:1100px){
  .block-container{padding:1.8rem 1.6rem 2.4rem!important}
  .ledger.c4{grid-template-columns:1fr 1fr}
  .ledger.c4 > div:nth-child(3){border-left:0;padding-left:0}
  .ledger.c4 > div:nth-child(n+3){border-top:1px solid var(--line)}
}
@media (max-width:900px){
  :root{--sb:64px}
  section[data-testid="stSidebar"]{position:fixed!important;left:0;top:0;height:100vh;z-index:99}
  [data-testid="stMain"]{margin-left:var(--sb)}
  section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding:1.2rem .55rem}
  .brand{justify-content:center;padding:2px 0 18px}
  .brand .bt{display:none}
  section[data-testid="stSidebar"] [class*="st-key-nav_"] button{justify-content:center;padding:11px 0}
  section[data-testid="stSidebar"] [class*="st-key-nav_"] button p{display:none}
  .ph .t{font-size:23px}
  .kv{grid-template-columns:1fr;gap:2px}
  .ledger.c3{grid-template-columns:1fr}
  .ledger.c3 > div + div{border-left:0;padding-left:0;border-top:1px solid var(--line)}
  .rank{grid-template-columns:minmax(70px,120px) 1fr 92px;gap:10px}
}
@media (max-width:560px){
  .block-container{padding:1.4rem 1rem 2rem!important}
  .ledger.c4{grid-template-columns:1fr}
  .ledger.c4 > div + div{border-left:0;padding-left:0;border-top:1px solid var(--line)}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
</style>
"""


# ----------------------------------------------------------------------------
# KOMPONEN METAMASK (HTML/JS murni, protokol komponen dua arah Streamlit)
# ----------------------------------------------------------------------------
# ----------------------------------------------------------------------------
# KOMPONEN METAMASK (HTML/JS murni, protokol komponen dua arah Streamlit)
# ----------------------------------------------------------------------------
COMPONENT_HTML = r"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  html, body { margin:0; padding:0; background:transparent; font-family:'IBM Plex Sans','Segoe UI',system-ui,sans-serif; color:#E4E8E3; overflow:hidden; }
  #root { width:100%; }
  .btn { display:flex; align-items:center; justify-content:center; gap:9px; width:100%; height:38px; border-radius:4px; box-sizing:border-box; font-size:14px; font-weight:500; cursor:pointer; white-space:nowrap; background:#3FBF93; color:#06150F; border:1px solid #3FBF93; font-family:inherit; }
  .btn:hover { background:#56CFA6; border-color:#56CFA6; }
  .btn.warn { background:transparent; color:#D8A64B; border:1px solid #D8A64B; }
  .btn.busy { background:transparent; color:#D8A64B; border:1px solid #2E3732; cursor:default; }
  .acct { border-top:1px solid #212825; padding:12px 6px 0; box-sizing:border-box; }
  .acct .st { display:flex; align-items:center; gap:8px; font-size:13px; color:#E4E8E3; }
  .acct .ad { font-family:'IBM Plex Mono',ui-monospace,Menlo,monospace; font-size:12.5px; color:#C9D1CB; margin-top:6px; }
  .acct .bl { font-size:12.5px; color:#8B968F; margin-top:3px; }
  .dot { width:8px; height:8px; border-radius:50%; background:#3FBF93; flex:0 0 auto; }
  .dot.warn { background:#D8A64B; }
  svg { flex:none; }
</style>
</head>
<body>
<div id="root"></div>
<script>
(function () {
  'use strict';
  var TARGET_CHAIN = 31337;
  var RPC = 'http://127.0.0.1:8545';
  var state = { account: null, chainId: null, balance: null, hasProvider: false, lastTx: null, error: null };
  var handledTx = null, busy = false, initialized = false, listening = false, lastPublished = '';
  var root = document.getElementById('root');

  function post(type, payload) {
    var m = { isStreamlitMessage: true, type: type };
    for (var k in payload) { m[k] = payload[k]; }
    window.parent.postMessage(m, '*');
  }
  function setHeight(h) { post('streamlit:setFrameHeight', { height: h }); }
  function getEth() {
    try { if (window.ethereum) { return window.ethereum; } } catch (e) {}
    try { if (window.parent && window.parent.ethereum) { return window.parent.ethereum; } } catch (e) {}
    return null;
  }
  function shortAddr(a) { return a ? a.slice(0, 5) + '...' + a.slice(-5) : ''; }
  function hexChain() { return '0x' + TARGET_CHAIN.toString(16); }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function errMsg(e) {
    if (!e) { return 'Kesalahan tidak diketahui'; }
    if (e.code === 4001) { return 'Transaksi ditolak oleh pengguna di MetaMask.'; }
    var m = (e.data && e.data.message) || (e.error && e.error.message) || e.message || String(e);
    return String(m).slice(0, 400);
  }
  function publish() {
    var s = JSON.stringify(state);
    if (s === lastPublished) { return; }
    lastPublished = s;
    post('streamlit:setComponentValue', { value: JSON.parse(s), dataType: 'json' });
  }

  async function ensureChain(p) {
    var cur = await p.request({ method: 'eth_chainId' });
    if (cur && cur.toLowerCase() === hexChain()) { return; }
    try {
      await p.request({ method: 'wallet_switchEthereumChain', params: [{ chainId: hexChain() }] });
    } catch (err) {
      if (err && (err.code === 4902 || err.code === -32603)) {
        await p.request({
          method: 'wallet_addEthereumChain',
          params: [{
            chainId: hexChain(),
            chainName: 'Hardhat Local',
            nativeCurrency: { name: 'Ether', symbol: 'ETH', decimals: 18 },
            rpcUrls: [RPC]
          }]
        });
      } else { throw err; }
    }
  }

  var WALLET_ICON = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/></svg>';

  function render() {
    var p = getEth();
    var compact = window.innerWidth < 130;
    var out = '', h = 40;
    function lbl(t) { return compact ? '' : '<span>' + t + '</span>'; }
    if (busy) {
      out = '<div class="btn busy" title="Menunggu konfirmasi MetaMask">' + WALLET_ICON + lbl('Menunggu MetaMask') + '</div>';
    } else if (!p) {
      out = '<div class="btn" id="install" title="Install MetaMask">' + WALLET_ICON + lbl('Install MetaMask') + '</div>';
    } else if (!state.account) {
      out = '<div class="btn" id="connect" title="Connect MetaMask">' + WALLET_ICON + lbl('Connect MetaMask') + '</div>';
    } else if (state.chainId !== TARGET_CHAIN) {
      out = '<div class="btn warn" id="switch" title="Ganti ke Hardhat (31337)">' + WALLET_ICON + lbl('Ganti ke Hardhat') + '</div>';
    } else if (compact) {
      out = '<div class="btn busy" title="' + state.account + '" style="color:#3FBF93">' + WALLET_ICON + '</div>';
    } else {
      var bal = state.balance ? (parseInt(state.balance, 16) / 1e18).toFixed(4) + ' ETH' : '';
      out = '<div class="acct"><div class="st"><span class="dot"></span>Terhubung</div>' +
            '<div class="ad">' + shortAddr(state.account) + '</div>' +
            (bal ? '<div class="bl">' + bal + '</div>' : '') + '</div>';
      h = 78;
    }
    root.innerHTML = out;
    var a = document.getElementById('connect'); if (a) { a.onclick = connect; }
    var b = document.getElementById('install'); if (b) { b.onclick = function () { window.open('https://metamask.io/download/', '_blank'); }; }
    var c = document.getElementById('switch'); if (c) { c.onclick = switchChain; }
    setHeight(h);
  }

  async function refresh() {
    var p = getEth();
    state.hasProvider = !!p;
    if (p) {
      try {
        var accs = await p.request({ method: 'eth_accounts' });
        state.account = (accs && accs.length) ? accs[0] : null;
        state.chainId = parseInt(await p.request({ method: 'eth_chainId' }), 16);
        state.balance = state.account ? await p.request({ method: 'eth_getBalance', params: [state.account, 'latest'] }) : null;
        state.error = null;
        if (!listening && p.on) {
          listening = true;
          p.on('accountsChanged', function () { refresh(); });
          p.on('chainChanged', function () { refresh(); });
        }
      } catch (e) { state.error = errMsg(e); }
    }
    render();
    publish();
  }

  async function connect() {
    var p = getEth();
    if (!p) { window.open('https://metamask.io/download/', '_blank'); return; }
    busy = true; render();
    try {
      await p.request({ method: 'eth_requestAccounts' });
      try { await ensureChain(p); } catch (e2) { state.error = errMsg(e2); }
    } catch (e) { state.error = errMsg(e); }
    busy = false;
    await refresh();
  }

  async function switchChain() {
    var p = getEth();
    if (!p) { return; }
    try { await ensureChain(p); } catch (e) { state.error = errMsg(e); }
    await refresh();
  }

  async function handleTx(tx) {
    if (!tx || !tx.id || tx.id === handledTx) { return; }
    handledTx = tx.id;
    var res = { id: tx.id, label: tx.label || '', status: 'gagal', hash: null, error: null, block: null, gasUsed: null, time: Date.now() };
    var p = getEth();
    if (!p) {
      res.error = 'MetaMask tidak terdeteksi di browser ini.';
      state.lastTx = res; render(); publish(); return;
    }
    busy = true; render();
    try {
      var accs = await p.request({ method: 'eth_requestAccounts' });
      await ensureChain(p);
      var params = { from: accs[0], to: tx.to, data: tx.data, value: tx.value || '0x0', gas: '0x7A1200' };
      var hash = await p.request({ method: 'eth_sendTransaction', params: [params] });
      res.hash = hash;
      var receipt = null;
      for (var i = 0; i < 60; i++) {
        receipt = await p.request({ method: 'eth_getTransactionReceipt', params: [hash] });
        if (receipt) { break; }
        await sleep(1000);
      }
      if (receipt) {
        res.status = (receipt.status === '0x1') ? 'berhasil' : 'gagal';
        res.block = parseInt(receipt.blockNumber, 16);
        res.gasUsed = parseInt(receipt.gasUsed, 16);
        if (res.status === 'gagal') {
          res.error = 'Transaksi di-revert oleh smart contract (cek peran validator, ID duplikat, atau vote ganda).';
        }
      } else {
        res.status = 'pending';
        res.error = 'Receipt belum diterima setelah 60 detik.';
      }
    } catch (err) {
      res.status = 'gagal';
      res.error = errMsg(err);
    }
    busy = false;
    state.lastTx = res;
    try {
      var accs2 = await p.request({ method: 'eth_accounts' });
      state.account = (accs2 && accs2.length) ? accs2[0] : state.account;
      if (state.account) { state.balance = await p.request({ method: 'eth_getBalance', params: [state.account, 'latest'] }); }
      state.chainId = parseInt(await p.request({ method: 'eth_chainId' }), 16);
    } catch (e3) {}
    render();
    publish();
  }

  window.addEventListener('message', function (ev) {
    var d = ev.data;
    if (!d || d.type !== 'streamlit:render') { return; }
    var args = d.args || {};
    if (args.chain_id) { TARGET_CHAIN = args.chain_id; }
    if (args.rpc_url) { RPC = args.rpc_url; }
    if (!initialized) { initialized = true; refresh(); }
    if (args.tx_request) { handleTx(args.tx_request); }
  });

  post('streamlit:componentReady', { apiVersion: 1 });
  setHeight(40);
  render();
  window.addEventListener('resize', render);
})();
</script>
</body>
</html>
"""

def ensure_component_files():
    try:
        COMP_DIR.mkdir(parents=True, exist_ok=True)
        f = COMP_DIR / "index.html"
        if (not f.exists()) or f.read_text(encoding="utf-8") != COMPONENT_HTML:
            f.write_text(COMPONENT_HTML, encoding="utf-8")
    except Exception as exc:
        st.error(f"Gagal membuat komponen MetaMask: {exc}")


def ensure_streamlit_config():
    try:
        cfg_dir = BASE_DIR / ".streamlit"
        cfg = cfg_dir / "config.toml"
        if not cfg.exists():
            cfg_dir.mkdir(exist_ok=True)
            cfg.write_text(
                "[theme]\n"
                'base = "dark"\n'
                f'primaryColor = "{C_EM}"\n'
                f'backgroundColor = "{C_BG}"\n'
                f'secondaryBackgroundColor = "{C_CARD}"\n'
                'textColor = "#E8EEF2"\n\n'
                "[browser]\n"
                "gatherUsageStats = false\n",
                encoding="utf-8",
            )
    except Exception:
        pass


ensure_streamlit_config()
ensure_component_files()
WALLET_COMPONENT = components.declare_component("midnight_wallet", path=str(COMP_DIR))

# ----------------------------------------------------------------------------
# KONEKSI BLOCKCHAIN
# ----------------------------------------------------------------------------


def find_address(data):
    pref = [
        "address", "contractAddress", "contract_address", "BlockchainHakCipta",
        "blockchainHakCipta", "contract", "kontrak",
    ]
    if isinstance(data, str):
        return data if ADDR_RE.match(data) else None
    if isinstance(data, Mapping):
        for k in pref:
            if k in data:
                r = find_address(data[k])
                if r:
                    return r
        for v in data.values():
            r = find_address(v)
            if r:
                return r
    if isinstance(data, (list, tuple)):
        for v in data:
            r = find_address(v)
            if r:
                return r
    return None


def read_deployment():
    if not DEPLOY_FILE.exists():
        raise FileNotFoundError(f"deployment.json tidak ditemukan di {DEPLOY_FILE}")
    data = json.loads(DEPLOY_FILE.read_text(encoding="utf-8"))
    addr = find_address(data)
    if not addr:
        raise ValueError("Alamat kontrak tidak ditemukan di deployment.json")
    return addr


def read_abi():
    path = ABI_PATH
    if not path.exists():
        found = list((BASE_DIR / "artifacts" / "contracts").glob("**/BlockchainHakCipta.json"))
        found = [f for f in found if "dbg" not in f.name]
        if not found:
            raise FileNotFoundError(f"ABI tidak ditemukan di {ABI_PATH}")
        path = found[0]
    data = json.loads(path.read_text(encoding="utf-8"))
    abi = data["abi"] if isinstance(data, Mapping) and "abi" in data else data
    return abi


@st.cache_resource(show_spinner=False)
def _make_clients(rpc, address, abi_text):
    w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 12}))
    if not w3.is_connected():
        raise ConnectionError(f"Tidak dapat terhubung ke Hardhat Node di {rpc}")
    contract = w3.eth.contract(address=Web3.to_checksum_address(address), abi=json.loads(abi_text))
    return w3, contract


def get_ctx():
    try:
        address = read_deployment()
        abi = read_abi()
        w3, contract = _make_clients(RPC_URL, address, json.dumps(abi))
        if not w3.is_connected():
            raise ConnectionError(f"Hardhat Node di {RPC_URL} tidak merespons")
        code = w3.eth.get_code(contract.address)
        if not code or len(code) == 0:
            raise RuntimeError(
                "Tidak ada kontrak di alamat deployment.json. Node Hardhat mungkin di-restart - jalankan ulang script deploy."
            )
        funcs = {x["name"]: x for x in abi if x.get("type") == "function"}
        return {
            "w3": w3,
            "contract": contract,
            "address": contract.address,
            "abi": abi,
            "funcs": funcs,
            "chain_id": w3.eth.chain_id,
        }, None
    except Exception as exc:
        return None, str(exc)


def sc(contract, name, *args, default=None):
    """Panggil fungsi view kontrak, kembalikan default bila gagal."""
    try:
        return getattr(contract.functions, name)(*args).call()
    except Exception:
        return default


def encode_call(contract, fn_name, args):
    fn = getattr(contract.functions, fn_name)(*args)
    try:
        data = fn._encode_transaction_data()
    except Exception:
        try:
            data = contract.encodeABI(fn_name=fn_name, args=list(args))
        except Exception:
            data = contract.encode_abi(fn_name, args=list(args))
    data = str(data)
    return data if data.startswith("0x") else "0x" + data


# ----------------------------------------------------------------------------
# PARSING DATA KONTRAK
# ----------------------------------------------------------------------------


def parse_data(d):
    return {
        "jenis": int(g(d, 0, "jenis") or 0),
        "id": int(g(d, 1, "idLagu") or 0),
        "judul": str(g(d, 2, "judulLagu") or ""),
        "aktor": str(g(d, 3, "aktor") or ""),
        "pemegang": str(g(d, 4, "pemegangHakCipta") or ""),
        "tahun": int(g(d, 5, "tahun") or 0),
        "royalti": int(g(d, 6, "jumlahRoyalti") or 0),
        "pengaju": str(g(d, 7, "pengaju") or ""),
    }


def parse_block(raw, pos):
    return {
        "pos": pos,
        "index": int(g(raw, 0, "index") or 0),
        "timestamp": int(g(raw, 1, "timestamp") or 0),
        "data": parse_data(g(raw, 2, "data")),
        "prev": to_hex(g(raw, 3, "previousHash")),
        "hash": to_hex(g(raw, 4, "hash")),
        "validator": str(g(raw, 5, "validator") or ""),
        "konsensus": int(g(raw, 6, "konsensus") or 0),
    }


def parse_proposal(raw, pid):
    return {
        "pid": pid,
        "data": parse_data(g(raw, 0, "data")),
        "konsensus": int(g(raw, 1, "konsensus") or 0),
        "status": int(g(raw, 2, "status") or 0),
        "setuju": int(g(raw, 3, "setuju") or 0),
        "tolak": int(g(raw, 4, "tolak") or 0),
    }


def find_tarif_fn(funcs):
    for name, f in funcs.items():
        if "tarif" in name.lower() and name != "setTarif":
            if f.get("stateMutability") in ("view", "pure") and len(f.get("inputs", [])) == 1:
                return name
    return None


def tx_summary(fn, vals):
    try:
        if fn == "tambahData":
            return f"Ajukan lagu #{vals[1]} “{vals[2]}”"
        if fn == "vote":
            return f"Vote proposal #{vals[0]}: {'Setuju' if vals[1] else 'Tolak'}"
        if fn == "setTarif":
            return f"Set tarif {enum_label(JENIS, vals[0])} = {vals[1]}"
        if fn == "setPersenPencipta":
            return f"Set persen pencipta = {vals[0]}%"
        if fn == "catatPemutaran":
            return f"Catat pemutaran lagu #{vals[0]} ({enum_label(JENIS, vals[1])}) x {fmt_num(vals[2])}"
    except Exception:
        pass
    return fn or "transaksi"


def scan_txs(ctx, latest_n, limit=600):
    w3, c = ctx["w3"], ctx["contract"]
    stt = st.session_state.get("tx_scan")
    if (not stt) or stt.get("addr") != ctx["address"] or stt.get("last", -1) > latest_n:
        stt = {"addr": ctx["address"], "last": max(-1, latest_n - limit), "txs": []}
    addr_l = ctx["address"].lower()
    for n in range(stt["last"] + 1, latest_n + 1):
        try:
            blk = w3.eth.get_block(n, full_transactions=True)
        except Exception:
            break
        for tx in blk["transactions"]:
            try:
                to = tx["to"]
            except Exception:
                to = None
            if not to or str(to).lower() != addr_l:
                continue
            fn_name, vals = "?", []
            try:
                fobj, args = c.decode_function_input(tx["input"])
                fn_name = getattr(fobj, "fn_name", None) or getattr(fobj, "abi_element_identifier", None) or "?"
                fn_name = str(fn_name).split("(")[0]
                vals = list(args.values())
            except Exception:
                pass
            status, gas = None, None
            try:
                rc = w3.eth.get_transaction_receipt(tx["hash"])
                status = int(rc["status"])
                gas = int(rc["gasUsed"])
            except Exception:
                pass
            stt["txs"].append(
                {
                    "hash": to_hex(tx["hash"]),
                    "block": int(blk["number"]),
                    "time": int(blk["timestamp"]),
                    "from": str(tx["from"]),
                    "fn": fn_name,
                    "vals": [str(v) if not isinstance(v, (int, bool)) else v for v in vals],
                    "status": status,
                    "gas": gas,
                }
            )
    stt["last"] = latest_n
    stt["txs"] = stt["txs"][-300:]
    st.session_state["tx_scan"] = stt
    return list(stt["txs"])


def build_snapshot(ctx):
    c = ctx["contract"]
    snap = {}
    snap["n_blok"] = int(sc(c, "jumlahBlok", default=0) or 0)
    snap["n_prop"] = int(sc(c, "jumlahProposal", default=0) or 0)
    snap["n_val"] = int(sc(c, "jumlahValidator", default=0) or 0)
    persen = sc(c, "persenPencipta", default=None)
    snap["persen"] = int(persen) if persen is not None else 70
    snap["konsensus"] = enum_label(KONSENSUS, sc(c, "konsensusAktif", default=0))
    snap["chain_ok"] = bool(sc(c, "verifikasiChain", default=False))
    snap["owner"] = str(sc(c, "owner", default="") or "")

    blocks = []
    for i in range(snap["n_blok"]):
        raw = sc(c, "getBlock", i)
        if raw is None:
            continue
        try:
            blocks.append(parse_block(raw, i))
        except Exception:
            continue
    snap["blocks"] = blocks

    proposals = []
    for i in range(snap["n_prop"]):
        raw = sc(c, "getProposal", i)
        if raw is None:
            continue
        try:
            proposals.append(parse_proposal(raw, i))
        except Exception:
            continue
    if snap["n_prop"] > 0 and not proposals:  # coba indeks berbasis 1
        for i in range(1, snap["n_prop"] + 1):
            raw = sc(c, "getProposal", i)
            if raw is None:
                continue
            try:
                proposals.append(parse_proposal(raw, i))
            except Exception:
                continue
    snap["proposals"] = proposals

    tarif_fn = find_tarif_fn(ctx["funcs"])
    tarifs = {}
    if tarif_fn:
        for j in range(len(JENIS)):
            v = sc(c, tarif_fn, j)
            if v is not None:
                tarifs[j] = int(v)
    snap["tarifs"] = tarifs

    songs = {}
    for b in blocks:
        if b["pos"] < 1:
            continue
        d = b["data"]
        idl = d["id"]
        if idl in songs:
            songs[idl]["blocks"].append(b)
            continue
        token = sc(c, "idLaguToToken", idl, default=0)
        token = int(token) if token is not None else 0
        owner = None
        if token:
            owner = sc(c, "getOwner", token) or sc(c, "ownerOf", token)
        if not owner:
            owner = sc(c, "getOwner", idl)
        total = sc(c, "totalRoyalti", idl, default=None)
        songs[idl] = {
            "id": idl,
            "judul": d["judul"],
            "aktor": d["aktor"],
            "pemegang": d["pemegang"],
            "tahun": d["tahun"],
            "jenis": d["jenis"],
            "royalti": d["royalti"],
            "pengaju": d["pengaju"],
            "token": token,
            "nft_owner": str(owner) if owner else "",
            "total": int(total) if total is not None else d["royalti"],
            "block": b,
            "blocks": [b],
        }
    snap["songs"] = songs
    snap["total_royalti"] = sum(s["total"] for s in songs.values())
    return snap


def get_snapshot(ctx):
    w3 = ctx["w3"]
    latest = w3.eth.get_block("latest")
    key = (ctx["address"], int(latest["number"]), to_hex(latest["hash"]))
    cached = st.session_state.get("snap")
    if cached and cached.get("key") == key:
        return cached
    snap = build_snapshot(ctx)
    snap["key"] = key
    snap["block_number"] = int(latest["number"])
    try:
        snap["txs"] = scan_txs(ctx, int(latest["number"]))
    except Exception:
        snap["txs"] = []
    tx_by_id = {}
    for t in snap["txs"]:
        if t["fn"] == "tambahData" and len(t["vals"]) > 1 and t.get("status") == 1:
            try:
                tx_by_id[int(t["vals"][1])] = t["hash"]
            except Exception:
                pass
    snap["tx_by_id"] = tx_by_id
    st.session_state["snap"] = snap
    return snap


# ----------------------------------------------------------------------------
# WALLET & TRANSAKSI
# ----------------------------------------------------------------------------


def parse_wallet(raw):
    raw = raw if isinstance(raw, dict) else {}
    acct = raw.get("account")
    if acct and Web3 is not None:
        try:
            acct = Web3.to_checksum_address(acct)
        except Exception:
            pass
    bal = None
    try:
        if raw.get("balance"):
            bal = int(raw["balance"], 16) / 1e18
    except Exception:
        bal = None
    cid = raw.get("chainId")
    return {
        "account": acct,
        "chain_id": cid,
        "balance": bal,
        "has_provider": bool(raw.get("hasProvider")),
        "connected": bool(acct),
        "right_chain": cid == CHAIN_ID,
        "error": raw.get("error"),
    }


def process_wallet_result(raw):
    res = (raw or {}).get("lastTx") if isinstance(raw, dict) else None
    if not res or not isinstance(res, dict):
        return
    rid = res.get("id")
    if not rid or rid == st.session_state.get("last_tx_id_done"):
        return
    if res.get("status") not in ("berhasil", "gagal", "pending"):
        return
    st.session_state["last_tx_id_done"] = rid
    pend = st.session_state.get("pending_tx") or {}
    kind = pend.get("kind")
    extra = pend.get("extra") or {}
    ok = res.get("status") == "berhasil"
    st.session_state["tx_history"].insert(
        0,
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "label": res.get("label") or pend.get("req", {}).get("label", "Transaksi"),
            "status": res.get("status"),
            "hash": res.get("hash") or "",
            "block": res.get("block"),
            "gas": res.get("gasUsed"),
            "error": res.get("error"),
        },
    )
    st.session_state["pending_tx"] = None
    if kind == "tambahData":
        mid = extra.get("media_id")
        if ok:
            if mid is not None:
                mark_media_registered(mid)
            st.session_state["form_nonce"] = st.session_state.get("form_nonce", 0) + 1
        elif mid is not None and extra.get("media_saved"):
            remove_media(mid)
    if ok:
        msg = f"{res.get('label')} berhasil. Tx Hash: {res.get('hash')}"
        st.session_state["flash"] = {"type": "success", "msg": msg}
    elif res.get("status") == "pending":
        st.session_state["flash"] = {
            "type": "warning",
            "msg": f"{res.get('label')} belum terkonfirmasi. Tx Hash: {res.get('hash')}",
        }
    else:
        err = res.get("error") or "Transaksi gagal."
        extra_hash = f" (Tx Hash: {res.get('hash')})" if res.get("hash") else ""
        st.session_state["flash"] = {"type": "error", "msg": f"{res.get('label')} gagal: {err}{extra_hash}"}
    rerun()


def show_flash():
    f = st.session_state.pop("flash", None)
    if not f:
        return
    fn = {"success": st.success, "error": st.error, "warning": st.warning}.get(f["type"], st.info)
    fn(f["msg"])
    if hasattr(st, "toast"):
        try:
            st.toast(f["msg"][:140])
        except Exception:
            pass


def submit_tx(ctx, wallet, label, fn_name, args, kind, extra=None, value_wei=0):
    if not wallet["connected"]:
        st.warning("Hubungkan MetaMask terlebih dahulu (tombol Connect MetaMask di sidebar).")
        return
    try:
        data = encode_call(ctx["contract"], fn_name, args)
    except Exception as exc:
        st.error(f"Gagal meng-encode transaksi {fn_name}: {exc}")
        return

    req = {
        "id": uuid.uuid4().hex,
        "label": label,
        "to": ctx["address"],
        "data": data,
        "value": hex(int(value_wei)),
    }

    st.session_state["pending_tx"] = {
        "req": req,
        "kind": kind,
        "extra": extra or {},
    }
    rerun()


# ----------------------------------------------------------------------------
# IKON (Lucide, SVG inline - tanpa emoji)
# ----------------------------------------------------------------------------
ICONS = {
    "layout-dashboard": '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
    "library": '<path d="m16 6 4 14"/><path d="M12 6v14"/><path d="M8 8v12"/><path d="M4 4v16"/>',
    "file-check": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="m9 15 2 2 4-4"/>',
    "music": '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    "chart-pie": '<path d="M21 12c.552 0 1.005-.449.95-.998a10 10 0 0 0-8.953-8.951c-.55-.055-.998.398-.998.95v8a1 1 0 0 0 1 1z"/><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/>',
    "history": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    "wallet": '<path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "circle-check": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    "circle-x": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "triangle-alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    "shield-check": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
    "shield-alert": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
    "volume-x": '<path d="M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z"/><line x1="22" x2="16" y1="9" y2="15"/><line x1="16" x2="22" y1="9" y2="15"/>',
    "inbox": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
}

NAV_ICONS = [
    ("Dashboard", "layout-dashboard"),
    ("Music Catalog", "library"),
    ("Register & Vote", "file-check"),
    ("Music Detail", "music"),
    ("Royalty Distribution", "chart-pie"),
    ("Royalty History", "history"),
    ("Wallet & Transaction", "wallet"),
]


def ic(name, size=16):
    return (
        f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>'
    )


def nav_icon_css():
    """Ikon menu sidebar: Lucide dipasang sebagai mask CSS di sebelah kiri teks tombol."""
    out = ""
    for i, (_, icon) in enumerate(NAV_ICONS):
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.75" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[icon]}</svg>'
        )
        uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()
        out += (
            f'section[data-testid="stSidebar"] .st-key-nav_{i} button::before'
            f'{{-webkit-mask-image:url({uri});mask-image:url({uri})}}'
        )
    return "<style>" + out + "</style>"


# ----------------------------------------------------------------------------
# KOMPONEN HTML
# ----------------------------------------------------------------------------


def md(html_str):
    st.markdown(html_str, unsafe_allow_html=True)


def badge(kind, text):
    icon = {"ok": "circle-check", "wait": "clock", "bad": "circle-x", "info": None}.get(kind)
    return f'<span class="stt {kind}">{ic(icon, 15) if icon else ""}{esc(text)}</span>'


def page_head(title, sub, ctx=None, snap=None):
    meta = ""
    if ctx and snap:
        meta = (
            '<div class="meta">'
            '<span><span class="dot"></span>Node online</span>'
            f'<span><i>Chain</i>{ctx["chain_id"]}</span>'
            f'<span><i>Blok</i>{snap["block_number"]}</span>'
            f'<span><i>Konsensus</i>{esc(snap["konsensus"])}</span>'
            "</div>"
        )
    md(h(f'<div class="ph"><div><div class="t">{esc(title)}</div><div class="d">{esc(sub)}</div></div>{meta}</div>'))


def sec(title, note=""):
    n = f'<div class="n">{esc(note)}</div>' if note else ""
    md(h(f'<div class="sec"><div class="t">{esc(title)}</div>{n}</div>'))


def empty(title, hint="", icon="inbox"):
    hint_html = f"<span>{esc(hint)}</span>" if hint else ""
    return h(f'<div class="empty">{ic(icon, 18)}<div><b>{esc(title)}</b>{hint_html}</div></div>')


def notice(text):
    md(h(f'<div class="notice">{ic("clock", 15)}{esc(text)}</div>'))


def ledger(items):
    """items: [(label, value_html, sub)] - elemen pertama ditonjolkan bila ada 4 item."""
    n = len(items)
    cells = ""
    for i, (label, value, sub) in enumerate(items):
        big = " big" if (n == 4 and i == 0) else ""
        s = f'<div class="s">{esc(sub)}</div>' if sub else ""
        cells += f'<div class="{big.strip()}"><div class="l">{esc(label)}</div><div class="v">{value}</div>{s}</div>'
    return h(f'<div class="ledger c{n}">{cells}</div>')


def table(cols, rows):
    """cols: [(label, css_class)]; rows: [[html_sel, ...]] (sel sudah di-escape)."""
    head = "".join(f'<th class="{c}">{esc(label)}</th>' for label, c in cols)
    body = ""
    for row in rows:
        body += "<tr>" + "".join(f'<td class="{c}">{cell}</td>' for (_, c), cell in zip(cols, row)) + "</tr>"
    return h(f'<div class="tbl-wrap"><table class="tbl"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def kv(k, v, mono=False):
    cls = "v mono" if mono else "v"
    return f'<div class="kv"><div class="k">{esc(k)}</div><div class="{cls}">{v}</div></div>'


def cover_uri(idl, judul, meta):
    p = find_media(idl, "cover", meta)
    if p:
        try:
            return cover_data_uri(str(p), p.stat().st_mtime)
        except Exception:
            pass
    return art_svg(idl, judul)


def song_cell(s, meta):
    uri = cover_uri(s["id"], s["judul"], meta)
    return (
        f'<div class="cellflex"><img class="thumb" src="{uri}" alt=""/>'
        f'<div><span class="main">{esc(s["judul"])}</span><span class="sub">{esc(s["aktor"] or "—")} · ID #{s["id"]}</span></div></div>'
    )


def tile(s, meta, extra=""):
    uri = cover_uri(s["id"], s["judul"], meta)
    return h(
        f'<div class="tile"><div class="art"><img src="{uri}" alt="Sampul {esc(s["judul"])}"/></div>'
        f'<div class="ttl" title="{esc(s["judul"])}">{esc(s["judul"])}</div>'
        f'<div class="artist">{esc(s["aktor"] or "—")}</div>'
        f'<div class="roy">{esc(fmt_royalti(s["total"]))}</div>{extra}</div>'
    )


def render_audio(idl, meta):
    p = find_media(idl, "audio", meta)
    if p:
        try:
            st.audio(read_bytes_cached(str(p), p.stat().st_mtime), format=AUDIO_MIME.get(p.suffix.lower(), "audio/mpeg"))
            return
        except Exception as exc:
            st.warning(f"Gagal memutar audio lagu #{idl}: {exc}")
    md(h(f'<div class="noaudio">{ic("volume-x", 16)}Audio belum diunggah</div>'))


def rank_html(items):
    if not items:
        return empty("Belum ada data royalti", "Royalti muncul setelah lagu disetujui validator.")
    vmax = max(v for _, v in items) or 1
    rows = ""
    for name, val in items:
        w = max(val / vmax * 100, 1.5)
        rows += (
            f'<div class="rank"><div class="nm" title="{esc(name)}">{esc(name)}</div>'
            f'<div class="track"><div class="fill" style="width:{w:.1f}%"></div></div>'
            f'<div class="val">{esc(fmt_royalti(val))}</div></div>'
        )
    return h(rows)


def split_bar(pct_a):
    pct_a = max(0, min(100, pct_a))
    return f'<div class="split"><div class="a" style="width:{pct_a}%"></div><div class="b" style="width:{100 - pct_a}%"></div></div>'


def tx_status(status):
    if status == 1:
        return badge("ok", "Berhasil")
    if status == 0:
        return badge("bad", "Revert")
    return badge("info", "Tidak diketahui")


def build_activities(snap):
    rows = []
    for p in reversed(snap["proposals"]):
        d = p["data"]
        if p["status"] == 0:
            rows.append((d["id"], d["judul"], d["jenis"], "wait", "Menunggu vote", "—"))
        elif p["status"] == 2:
            rows.append((d["id"], d["judul"], d["jenis"], "bad", "Ditolak", "—"))
    for b in reversed(snap["blocks"]):
        if b["pos"] == 0:
            continue
        d = b["data"]
        kind, txt = ("ok", "Valid") if d["jenis"] == 0 else ("info", "Tercatat")
        hs = snap.get("tx_by_id", {}).get(d["id"]) or b["hash"]
        rows.append((d["id"], d["judul"], d["jenis"], kind, txt, hs))
    return rows


# ----------------------------------------------------------------------------
# SIDEBAR (navigasi vertikal permanen + dompet)
# ----------------------------------------------------------------------------
LOGO_SVG = (
    '<svg width="28" height="28" viewBox="0 0 26 26" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
    '<rect x="2" y="10" width="2.4" height="6" rx="1.2" fill="#3FBF93"/>'
    '<rect x="6.2" y="6" width="2.4" height="14" rx="1.2" fill="#E6D9B8"/>'
    '<rect x="10.4" y="2.5" width="2.4" height="21" rx="1.2" fill="#3FBF93"/>'
    '<rect x="14.6" y="7" width="2.4" height="12" rx="1.2" fill="#E6D9B8"/>'
    '<rect x="18.8" y="4" width="2.4" height="18" rx="1.2" fill="#3FBF93"/>'
    '<rect x="23" y="10" width="2" height="6" rx="1" fill="#E6D9B8"/></svg>'
)


def go_page(name):
    st.session_state["page"] = name


def render_sidebar(pending):
    with st.sidebar:
        md(
            h(
                f'<div class="brand">{LOGO_SVG}<div class="bt"><div class="bn">Midnight Studio</div>'
                '<div class="bs">Hak cipta &amp; royalti musik</div></div></div>'
            )
        )
        cur = st.session_state.get("page", PAGES[0])
        for i, name in enumerate(PAGES):
            st.button(name, key=f"nav_{i}", type="primary" if name == cur else "secondary", on_click=go_page, args=(name,))
        raw = WALLET_COMPONENT(
            tx_request=(pending or {}).get("req") if pending else None,
            chain_id=CHAIN_ID,
            rpc_url=RPC_URL,
            key="midnight_wallet",
            default={"account": None, "chainId": None, "balance": None, "hasProvider": False, "lastTx": None},
        )
    return raw


# ----------------------------------------------------------------------------
# HALAMAN 1 - DASHBOARD
# ----------------------------------------------------------------------------


def page_dashboard(ctx, snap, wallet, meta):
    page_head("Dashboard", "Ringkasan karya terdaftar, royalti yang terdistribusi, dan kondisi jaringan.", ctx, snap)
    songs = snap["songs"]
    n_karya = max(snap["n_blok"] - 1, 0)
    menunggu = len([p for p in snap["proposals"] if p["status"] == 0])
    chain_val = (
        f'{ic("shield-check", 24)} Valid' if snap["chain_ok"] else f'<span style="color:var(--bad)">{ic("shield-alert", 24)} Rusak</span>'
    )
    md(
        ledger(
            [
                ("Total royalti terdistribusi", esc(fmt_royalti(snap["total_royalti"])), f"dari {n_karya} karya"),
                ("Karya terdaftar", esc(fmt_num(n_karya)), f"{menunggu} proposal menunggu vote"),
                ("Bagi hasil pencipta", f'{snap["persen"]}%', f'label {100 - snap["persen"]}%'),
                ("Integritas chain", chain_val, f'{snap["konsensus"]}, {snap["n_val"]} validator'),
            ]
        )
    )

    left, right = st.columns([1.75, 1], gap="large")
    with left:
        sec("Royalti per lagu", f"8 teratas, dalam {SATUAN}")
        ranked = sorted(songs.values(), key=lambda s: s["total"], reverse=True)[:8]
        md(rank_html([(s["judul"], s["total"]) for s in ranked]))

        sec("Royalti per pencipta", f"total berdasarkan karya, dalam {SATUAN}")
        creator_totals = {}
        for song in songs.values():
            creator = str(song.get("aktor") or "Tidak diketahui").strip() or "Tidak diketahui"
            creator_totals[creator] = creator_totals.get(creator, 0) + int(song.get("total", 0))
        creator_ranked = sorted(creator_totals.items(), key=lambda item: item[1], reverse=True)[:8]
        md(rank_html(creator_ranked))
    with right:
        sec("Jaringan dan konsensus")
        md(
            h(
                kv("Kontrak", esc(short_addr(ctx["address"])), mono=True)
                + kv("Blok terakhir", f'#{snap["block_number"]}')
                + kv("Total blok / proposal", f'{snap["n_blok"]} / {snap["n_prop"]}')
                + kv("Konsensus aktif", esc(snap["konsensus"]))
                + kv("Validator", str(snap["n_val"]))
            )
        )

    latest = list(songs.values())[-4:][::-1]
    sec("Rilis terbaru", "NFT yang baru disetujui validator")
    if not latest:
        md(empty("Belum ada NFT", "Ajukan lagu lalu setujui di halaman Register & Vote."))
    else:
        cols = st.columns(4, gap="medium")
        for i, s in enumerate(latest):
            with cols[i]:
                md(tile(s, meta))
                render_audio(s["id"], meta)

    sec("Aktivitas terbaru", "klaim hak cipta, proposal, dan pembayaran")
    acts = build_activities(snap)
    if not acts:
        md(empty("Belum ada aktivitas", "Klaim hak cipta dan transaksi akan tampil di sini."))
    else:
        rows = []
        for idl, judul, jenis, kind, txt, hs in acts[:8]:
            uri = cover_uri(idl, judul, meta)
            rows.append(
                [
                    f'<div class="cellflex"><img class="thumb" src="{uri}" alt=""/><div><span class="main">{esc(judul)}</span><span class="sub">ID #{idl}</span></div></div>',
                    esc(enum_label(JENIS, jenis)),
                    badge(kind, txt),
                    f'<span class="mono" title="{esc(hs)}">{esc(short_hash(hs, 14))}</span>',
                ]
            )
        md(table([("Lagu", ""), ("Jenis", "nw"), ("Status", "nw"), ("Hash", "nw")], rows))


# ----------------------------------------------------------------------------
# HALAMAN 2 - MUSIC CATALOG
# ----------------------------------------------------------------------------


def page_catalog(ctx, snap, wallet, meta):
    page_head("Music Catalog", "Semua lagu yang sudah disetujui validator, lengkap dengan pemegang hak, token NFT, dan audio asli.", ctx, snap)
    c1, c2, c3, c4 = st.columns([2.6, 1, 1, 1])
    q = c1.text_input("Cari", placeholder="Cari judul, pencipta, pemegang hak cipta, atau ID lagu", label_visibility="collapsed", key="cat_q")
    f_aud = c2.selectbox("Filter audio", ["Semua lagu", "Ada audio", "Belum ada audio"], label_visibility="collapsed", key="cat_aud")
    sort = c3.selectbox("Urutkan", ["Terbaru", "Judul A-Z", "Royalti tertinggi", "Tahun terbaru"], label_visibility="collapsed", key="cat_sort")
    view = c4.selectbox("Tampilan", ["Tabel", "Galeri"], label_visibility="collapsed", key="cat_view")

    songs = list(snap["songs"].values())
    ql = (q or "").strip().lower()
    if ql:
        songs = [
            s for s in songs
            if ql in s["judul"].lower() or ql in s["aktor"].lower() or ql in s["pemegang"].lower() or ql == str(s["id"])
        ]
    if f_aud == "Ada audio":
        songs = [s for s in songs if find_media(s["id"], "audio", meta)]
    elif f_aud == "Belum ada audio":
        songs = [s for s in songs if not find_media(s["id"], "audio", meta)]
    if sort == "Terbaru":
        songs = songs[::-1]
    elif sort == "Judul A-Z":
        songs = sorted(songs, key=lambda s: s["judul"].lower())
    elif sort == "Royalti tertinggi":
        songs = sorted(songs, key=lambda s: s["total"], reverse=True)
    else:
        songs = sorted(songs, key=lambda s: s["tahun"], reverse=True)

    props = snap["proposals"]
    tab1, tab2 = st.tabs([f"Lagu disetujui ({len(songs)})", f"Antrean proposal ({len(props)})"])
    with tab1:
        if not songs:
            md(empty("Tidak ada lagu yang cocok", "Ubah kata kunci atau filter, atau ajukan lagu baru di Register & Vote."))
        elif view == "Tabel":
            rows = []
            for s in songs:
                has_audio = bool(find_media(s["id"], "audio", meta))
                owner = short_addr(s["nft_owner"]) if s["nft_owner"] else "—"
                rows.append(
                    [
                        song_cell(s, meta),
                        esc(s["pemegang"] or "—"),
                        esc(enum_label(JENIS, s["jenis"])),
                        str(s["tahun"]),
                        f'#{s["token"]}',
                        f'<span class="mono">{esc(owner)}</span>',
                        esc(fmt_royalti(s["total"])),
                        badge("ok", "Tersedia") if has_audio else badge("info", "Belum ada"),
                    ]
                )
            md(
                table(
                    [("Lagu", ""), ("Pemegang hak cipta", ""), ("Jenis", "nw"), ("Tahun", "nw"), ("Token", "nw"),
                     ("Pemilik NFT", "nw"), ("Total royalti", "num"), ("Audio", "nw")],
                    rows,
                )
            )
            sec("Putar lagu", "pilih lagu untuk mendengarkan audio aslinya")
            ids = [s["id"] for s in songs]
            byid = {s["id"]: s for s in songs}
            pick = st.selectbox("Lagu", ids, format_func=lambda i: f"#{i}  {byid[i]['judul']}", key="cat_play", label_visibility="collapsed")
            pc1, pc2 = st.columns([1, 3], gap="medium")
            with pc1:
                md(tile(byid[pick], meta))
            with pc2:
                render_audio(pick, meta)
        else:
            for row in range(0, len(songs), 4):
                cols = st.columns(4, gap="medium")
                for j, s in enumerate(songs[row:row + 4]):
                    with cols[j]:
                        md(tile(s, meta, f'<div class="artist" style="margin-top:2px">Token #{s["token"]}, {s["tahun"]}</div>'))
                        render_audio(s["id"], meta)
    with tab2:
        flt = st.selectbox("Status proposal", ["Semua", "Menunggu", "Disepakati", "Ditolak"], key="cat_pstat")
        rows_p = props if flt == "Semua" else [p for p in props if STATUS_PROPOSAL[p["status"]] == flt]
        if not rows_p:
            md(empty("Tidak ada proposal", "Proposal baru muncul setelah lagu diajukan lewat MetaMask."))
        else:
            rows = []
            for p in reversed(rows_p):
                d = p["data"]
                kind = {0: "wait", 1: "ok", 2: "bad"}.get(p["status"], "info")
                rows.append(
                    [
                        f'#{p["pid"]}',
                        f'<span class="main">{esc(d["judul"])}</span><span class="sub">ID lagu #{d["id"]}</span>',
                        esc(d["aktor"]),
                        esc(enum_label(JENIS, d["jenis"])),
                        str(d["tahun"]),
                        esc(fmt_royalti(d["royalti"])),
                        f'<span class="vote">{ic("check", 14)}{p["setuju"]}</span><span class="vote">{ic("x", 14)}{p["tolak"]}</span>',
                        esc(enum_label(KONSENSUS, p["konsensus"])),
                        badge(kind, STATUS_PROPOSAL[p["status"]]),
                    ]
                )
            md(
                table(
                    [("Proposal", "nw"), ("Lagu", ""), ("Pencipta", ""), ("Jenis", "nw"), ("Tahun", "nw"),
                     ("Royalti", "num"), ("Suara", "nw"), ("Konsensus", "nw"), ("Status", "nw")],
                    rows,
                )
            )


# ----------------------------------------------------------------------------
# HALAMAN 3 - REGISTER & VOTE
# ----------------------------------------------------------------------------


def page_register(ctx, snap, wallet, meta, pending):
    page_head("Register & Vote", "Ajukan karya baru, lalu validator memberi suara. Karya yang disepakati dicetak sebagai NFT ERC-721.", ctx, snap)
    c = ctx["contract"]
    n = st.session_state.get("form_nonce", 0)
    busy = pending is not None
    all_ids = [s for s in snap["songs"].keys()] + [p["data"]["id"] for p in snap["proposals"]]
    next_id = (max(all_ids) + 1) if all_ids else 1

    left, right = st.columns([1.3, 1], gap="large")

    # ---------------- FORM PENGAJUAN ----------------
    with left:
        sec("Data karya", "dicatat permanen di blockchain")
        jenis_label = st.selectbox("Jenis data", JENIS, key=f"f_jenis_{n}")
        a1, a2 = st.columns(2)
        id_lagu = int(a1.number_input("ID lagu", min_value=1, value=int(next_id), step=1, key=f"f_id_{n}"))
        tahun = int(a2.number_input("Tahun", min_value=1900, max_value=2100, value=datetime.now().year, step=1, key=f"f_th_{n}"))
        judul = st.text_input("Judul lagu", key=f"f_judul_{n}", placeholder="mis. Bunyi Hujan")
        b1, b2 = st.columns(2)
        aktor = b1.text_input("Aktor / pencipta", key=f"f_aktor_{n}", placeholder="Nama pencipta atau artis")
        pemegang = b2.text_input("Pemegang hak cipta", key=f"f_pemegang_{n}", placeholder="Nama pemegang hak cipta")
        royalti = int(st.number_input(f"Jumlah royalti ({SATUAN})", min_value=0, value=0, step=1, key=f"f_roy_{n}"))

        dipakai = bool(sc(c, "idLaguDipakai", id_lagu, default=False))
        dalam_antrean = any(p["data"]["id"] == id_lagu and p["status"] == 0 for p in snap["proposals"])
        if dipakai:
            st.error(f"ID lagu #{id_lagu} sudah dipakai di blockchain. Gunakan ID lain.")
        elif dalam_antrean:
            st.warning(f"ID lagu #{id_lagu} sedang menunggu voting di antrean proposal.")
        else:
            st.success(f"ID lagu #{id_lagu} tersedia.")

        sec("Berkas media", "audio wajib, sampul opsional")
        audio = st.file_uploader("File lagu asli (.mp3 / .wav / .ogg)", type=["mp3", "wav", "ogg"], key=f"f_audio_{n}")
        cover = st.file_uploader("Sampul album (.jpg / .png)", type=["jpg", "jpeg", "png"], key=f"f_cover_{n}")

        digest = None
        if audio is not None:
            audio_bytes = audio.getvalue()
            digest = hashlib.sha256(audio_bytes).hexdigest()
            ext = Path(audio.name).suffix.lower()
            st.audio(audio_bytes, format=AUDIO_MIME.get(ext, "audio/mpeg"))
            md(
                h(
                    '<div class="hashbox"><div class="t">SHA-256 file audio, sidik jari digital keaslian karya</div>'
                    f'<div class="hv">{digest}</div>'
                    f'<div class="hm">{esc(audio.name)}, {len(audio_bytes) / 1024 / 1024:.2f} MB</div></div>'
                )
            )
        if cover is not None:
            st.image(cover.getvalue(), width=160, caption="Pratinjau sampul")

        if busy:
            notice("Ada transaksi yang sedang menunggu konfirmasi MetaMask.")
        if wallet["connected"]:
            isv = sc(c, "isValidator", wallet["account"], default=None)
            if isv is False:
                st.caption("Akun aktif bukan validator. Pengajuan tetap bisa dikirim jika kontrak mengizinkan.")

        if st.button("Ajukan via MetaMask", type="primary", key=f"f_submit_{n}", disabled=busy):
            errs = []
            if dipakai:
                errs.append(f"ID lagu #{id_lagu} sudah dipakai.")
            if dalam_antrean:
                errs.append(f"ID lagu #{id_lagu} sudah ada di antrean proposal.")
            if not judul.strip():
                errs.append("Judul lagu wajib diisi.")
            if not aktor.strip():
                errs.append("Aktor / pencipta wajib diisi.")
            if not pemegang.strip():
                errs.append("Pemegang hak cipta wajib diisi.")
            if audio is None:
                errs.append("File lagu asli (.mp3 / .wav / .ogg) wajib diunggah.")
            if not wallet["connected"]:
                errs.append("MetaMask belum terhubung. Klik Connect MetaMask di sidebar.")
            if errs:
                for e in errs:
                    st.error(e)
            else:
                media_saved = False
                try:
                    save_media(id_lagu, audio, cover, digest)
                    media_saved = True
                except Exception as exc:
                    st.error(f"Gagal menyimpan berkas media: {exc}")
                if media_saved:
                    submit_tx(
                        ctx,
                        wallet,
                        f"Ajukan lagu #{id_lagu} “{judul.strip()}”",
                        "tambahData",
                        [JENIS.index(jenis_label), id_lagu, judul.strip(), aktor.strip(), pemegang.strip(), tahun, royalti],
                        "tambahData",
                        {"media_id": id_lagu, "media_saved": True},
                    )
                    remove_media(id_lagu)  # hanya tercapai bila submit_tx gagal sebelum rerun
        st.caption(
            "SHA-256 dihitung dari file audio dan disimpan bersama berkas di media_metadata.json. "
            "Struct DataLagu pada kontrak tidak memiliki field hash, sehingga hash dicatat secara lokal."
        )

    # ---------------- PANEL VOTING ----------------
    with right:
        sec("Voting validator", f'konsensus {snap["konsensus"]}, {snap["n_val"]} validator')
        menunggu = [p for p in snap["proposals"] if p["status"] == 0]
        is_validator = False
        if wallet["connected"]:
            isv = sc(c, "isValidator", wallet["account"], default=None)
            is_validator = bool(isv)
            if isv:
                role = badge("ok", "Validator")
            elif isv is False:
                role = badge("wait", "Bukan validator")
            else:
                role = badge("info", "Peran tidak diketahui")
            md(h(kv("Akun aktif", esc(short_addr(wallet["account"])), mono=True) + kv("Peran", role)))
            st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
        else:
            st.info("Hubungkan MetaMask di sidebar untuk memberikan suara.")
        if not menunggu:
            md(empty("Antrean kosong", "Tidak ada proposal yang menunggu suara."))
        for p in reversed(menunggu):
            d = p["data"]
            md(
                h(
                    f'<div class="prop"><div class="pt">{esc(d["judul"])}</div>'
                    f'<div class="ps">Proposal #{p["pid"]}, ID lagu #{d["id"]}, {esc(d["aktor"])}, {d["tahun"]}, {esc(enum_label(JENIS, d["jenis"]))}</div>'
                    f'<div class="pm"><span class="vote">{ic("check", 14)}{p["setuju"]} setuju</span>'
                    f'<span class="vote">{ic("x", 14)}{p["tolak"]} tolak</span>'
                    f'<span class="vote"><i>Royalti</i>{esc(fmt_royalti(d["royalti"]))}</span>'
                    f'<span class="vote"><i>Konsensus</i>{esc(enum_label(KONSENSUS, p["konsensus"]))}</span></div></div>'
                )
            )
            v1, v2 = st.columns(2)
            if v1.button("Setuju", key=f"vote_y_{p['pid']}", type="primary", disabled=(busy or not wallet["connected"] or not is_validator)):
                submit_tx(ctx, wallet, f"Vote SETUJU proposal #{p['pid']} ({d['judul']})", "vote", [p["pid"], True], "vote")
            if v2.button("Tolak", key=f"vote_n_{p['pid']}", disabled=(busy or not wallet["connected"] or not is_validator)):
                submit_tx(ctx, wallet, f"Vote TOLAK proposal #{p['pid']} ({d['judul']})", "vote", [p["pid"], False], "vote")
        done = [p for p in snap["proposals"] if p["status"] != 0]
        if done:
            with st.expander(f"Proposal selesai ({len(done)})"):
                rows = []
                for p in reversed(done):
                    d = p["data"]
                    kind = "ok" if p["status"] == 1 else "bad"
                    rows.append(
                        [
                            f'<span class="main">{esc(d["judul"])}</span><span class="sub">Proposal #{p["pid"]}</span>',
                            f'<span class="vote">{ic("check", 14)}{p["setuju"]}</span><span class="vote">{ic("x", 14)}{p["tolak"]}</span>',
                            badge(kind, STATUS_PROPOSAL[p["status"]]),
                        ]
                    )
                md(table([("Lagu", ""), ("Suara", "nw"), ("Status", "nw")], rows))


# ----------------------------------------------------------------------------
# HALAMAN 4 - MUSIC DETAIL
# ----------------------------------------------------------------------------


def parse_ringkasan(rs, total, persen):
    p = total * persen // 100
    fallback = (total, p, total - p, "dihitung lokal")
    try:
        nums = [int(x) for x in rs if isinstance(x, int) and not isinstance(x, bool)]
    except Exception:
        return fallback
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            for k in range(j + 1, len(nums)):
                if nums[i] == nums[j] + nums[k]:
                    return (nums[i], nums[j], nums[k], "ringkasanRoyalti()")
    return fallback


def page_detail(ctx, snap, wallet, meta):
    page_head("Music Detail", "Sertifikat hak cipta NFT, pemilik, hash blok dan audio, serta pembagian royalti per lagu.", ctx, snap)
    songs = snap["songs"]
    if not songs:
        md(empty("Belum ada lagu", "Detail tampil setelah ada lagu yang disetujui validator."))
        return
    c = ctx["contract"]
    ids = list(songs.keys())
    sc1, _ = st.columns([1.2, 2])
    sel = sc1.selectbox("Pilih lagu", ids, index=len(ids) - 1, format_func=lambda i: f"#{i}  {songs[i]['judul']}", key="detail_id")
    s = songs[sel]
    b = s["block"]

    audio_p = find_media(s["id"], "audio", meta)
    m = meta.get(str(s["id"]), {})
    hash_html = '<span style="color:var(--mut)">Audio belum diunggah</span>'
    integ = ""
    if audio_p:
        try:
            comp = sha256_file_cached(str(audio_p), audio_p.stat().st_mtime)
            stored = m.get("sha256")
            hash_html = esc(comp)
            if stored and stored == comp:
                integ = badge("ok", "Cocok")
            elif stored:
                integ = badge("bad", "Tidak cocok")
            else:
                integ = badge("info", "Dihitung dari file")
        except Exception:
            hash_html = "—"
    nft_owner = esc(s["nft_owner"]) if s["nft_owner"] else "—"

    st.markdown('<div style="height:6px"></div>', unsafe_allow_html=True)
    left, right = st.columns([1, 2.4], gap="large")
    with left:
        md(h(f'<div class="tile"><div class="art"><img src="{cover_uri(s["id"], s["judul"], meta)}" alt="Sampul {esc(s["judul"])}"/></div></div>'))
        render_audio(s["id"], meta)
    with right:
        md(
            h(
                f'<div class="song-title">{esc(s["judul"])}</div>'
                f'<div class="song-sub">{esc(s["aktor"] or "—")}, pemegang hak cipta {esc(s["pemegang"] or "—")}</div>'
                '<div class="facts">'
                f'<span><i>Token NFT</i>#{s["token"]}</span>'
                f'<span><i>ID lagu</i>#{s["id"]}</span>'
                f'<span><i>Tahun</i>{s["tahun"]}</span>'
                f'<span><i>Jenis</i>{esc(enum_label(JENIS, s["jenis"]))}</span>'
                f'<span><i>Blok</i>#{b["index"]}</span></div>'
            )
        )
        st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
        total = s["total"]
        persen = snap["persen"]
        rs = sc(c, "ringkasanRoyalti", s["id"])
        if rs is not None:
            t_val, pencipta, label, src = parse_ringkasan(rs, total, persen)
        else:
            t_val, pencipta, label, src = total, total * persen // 100, total - total * persen // 100, "dihitung lokal"
        md(
            ledger(
                [
                    ("Total royalti", esc(fmt_royalti(t_val)), ""),
                    (f"Bagian pencipta ({persen}%)", esc(fmt_royalti(pencipta)), ""),
                    (f"Bagian label ({100 - persen}%)", esc(fmt_royalti(label)), ""),
                ]
            )
        )

    t_cert, t_sim, t_ver = st.tabs(["Sertifikat NFT", "Simulasi royalti", "Verifikasi integritas"])

    with t_cert:
        md(
            h(
                kv("ID lagu", f"#{s['id']}")
                + kv("Judul", esc(s["judul"]))
                + kv("Pencipta (aktor)", esc(s["aktor"]))
                + kv("Pemegang hak cipta", esc(s["pemegang"]))
                + kv("Tahun", s["tahun"])
                + kv("Jenis data", esc(enum_label(JENIS, s["jenis"])))
                + kv("Token ID NFT", f"#{s['token']}")
                + kv("Pemilik NFT (getOwner)", nft_owner, mono=True)
                + kv("Pengaju", esc(s["pengaju"]), mono=True)
                + kv("Blok / waktu", f"#{b['index']}, {esc(fmt_time(b['timestamp']))}")
                + kv("Validator / konsensus", f"{esc(short_addr(b['validator']))}, {esc(enum_label(KONSENSUS, b['konsensus']))}")
                + kv("Hash blok", esc(b["hash"]), mono=True)
                + kv("Previous hash", esc(b["prev"]), mono=True)
                + kv("SHA-256 file audio", f"{hash_html} {integ}", mono=True)
            )
        )
        st.caption("ERC-721, dicetak otomatis setelah proposal disepakati validator.")

    with t_sim:
        pct_pen = persen
        md(h(f'<div class="legend"><span>Pencipta {pct_pen}%</span><span class="b">Label {100 - pct_pen}%</span></div>{split_bar(pct_pen)}'))
        st.caption(f"Pembagian aktual bersumber dari {src}.")
        s1, s2, s3 = st.columns(3)
        sim_jenis = s1.selectbox("Platform", JENIS[1:] + [JENIS[0]], key=f"sim_j_{sel}")
        sim_n = int(s2.number_input("Jumlah pemutaran", min_value=0, value=1000, step=100, key=f"sim_n_{sel}"))
        default_tarif = snap["tarifs"].get(JENIS.index(sim_jenis), 1)
        sim_t = int(s3.number_input(f"Tarif per pemutaran ({SATUAN})", min_value=0, value=int(default_tarif), step=1, key=f"sim_t_{sel}_{sim_jenis}"))
        sim_total = sim_n * sim_t
        p_sim, l_sim = sim_total * persen // 100, sim_total - sim_total * persen // 100
        if "hitungBagiHasil" in ctx["funcs"]:
            hb = sc(c, "hitungBagiHasil", sim_total)
            try:
                nums = [int(x) for x in hb if isinstance(x, int) and not isinstance(x, bool)]
                if len(nums) >= 2 and nums[0] + nums[1] == sim_total:
                    p_sim, l_sim = nums[0], nums[1]
            except Exception:
                pass
        st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)
        md(
            ledger(
                [
                    ("Pendapatan simulasi", esc(fmt_royalti(sim_total)), "tidak mengirim transaksi"),
                    ("Untuk pencipta", esc(fmt_royalti(p_sim)), ""),
                    ("Untuk label", esc(fmt_royalti(l_sim)), ""),
                ]
            )
        )

    with t_ver:
        prev_ok = None
        blocks = snap["blocks"]
        if b["pos"] >= 1 and b["pos"] - 1 < len(blocks):
            prev_ok = blocks[b["pos"] - 1]["hash"] == b["prev"]
        link = (badge("ok", "Cocok") if prev_ok else badge("bad", "Tidak cocok")) if prev_ok is not None else "—"
        md(
            h(
                kv("verifikasiChain()", badge("ok", "Chain valid") if snap["chain_ok"] else badge("bad", "Chain rusak"))
                + kv("Tautan ke blok sebelumnya", link)
                + kv("Total blok / proposal", f"{snap['n_blok']} blok, {snap['n_prop']} proposal")
                + kv("Konsensus aktif", f"{esc(snap['konsensus'])}, {snap['n_val']} validator")
            )
        )


# ----------------------------------------------------------------------------
# HALAMAN 5 - ROYALTY DISTRIBUTION
# ----------------------------------------------------------------------------


def page_distribution(ctx, snap, wallet, meta, pending):
    page_head("Royalty Distribution", "Pembagian royalti antara pencipta dan label, tarif per platform, dan pencatatan pemutaran baru.", ctx, snap)
    c = ctx["contract"]
    busy = pending is not None
    acct = wallet["account"]
    is_owner = bool(acct and snap["owner"] and acct.lower() == snap["owner"].lower())
    persen = snap["persen"]
    songs = sorted(snap["songs"].values(), key=lambda s: s["total"], reverse=True)
    total = snap["total_royalti"]
    pencipta = sum(s["total"] * persen // 100 for s in songs)

    md(
        ledger(
            [
                ("Total royalti", esc(fmt_royalti(total)), f"{len(songs)} lagu"),
                (f"Untuk pencipta ({persen}%)", esc(fmt_royalti(pencipta)), "dihitung dari rasio aktif"),
                (f"Untuk label ({100 - persen}%)", esc(fmt_royalti(total - pencipta)), ""),
            ]
        )
    )

    sec("Distribusi per lagu", "pencipta dan label menurut rasio aktif")
    if not songs:
        md(empty("Belum ada royalti", "Distribusi muncul setelah lagu disetujui dan pemutarannya dicatat."))
    else:
        md(h(f'<div class="legdef pageend"><span>Pencipta</span><span class="b">Label</span></div>'))
        rows = []
        for s in songs:
            p_amt = s["total"] * persen // 100
            rows.append(
                [
                    song_cell(s, meta),
                    esc(enum_label(JENIS, s["jenis"])),
                    esc(fmt_royalti(s["total"])),
                    esc(fmt_royalti(p_amt)),
                    esc(fmt_royalti(s["total"] - p_amt)),
                    split_bar(persen),
                ]
            )
        md(table([("Lagu", ""), ("Jenis", "nw"), ("Total", "num"), ("Pencipta", "num"), ("Label", "num"), ("Rasio", "")], rows))

    if busy:
        st.markdown('<div style="height:20px"></div>', unsafe_allow_html=True)
        notice(f'Menunggu konfirmasi MetaMask: {pending["req"]["label"]}')
        if st.button("Batalkan antrean transaksi (reset tampilan)", key="cancel_pending"):
            st.session_state["pending_tx"] = None
            rerun()

    left, right = st.columns([1, 1], gap="large")
    with left:
        sec("Tarif per platform", f"{SATUAN} per pemutaran")
        rows = [[esc(j), esc(fmt_num(snap["tarifs"].get(i))) if i in snap["tarifs"] else "—"] for i, j in enumerate(JENIS)]
        md(table([("Platform", ""), ("Tarif saat ini", "num")], rows))
        st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
        tj = st.selectbox("Jenis data", JENIS, key="tarif_j")
        cur = snap["tarifs"].get(JENIS.index(tj))
        tv = int(st.number_input("Tarif baru per pemutaran", min_value=0, value=int(cur) if cur is not None else 1, step=1, key=f"tarif_v_{tj}"))
        if not is_owner and wallet["connected"]:
            st.caption("Biasanya hanya owner kontrak yang boleh mengubah tarif.")
        if st.button("Simpan tarif", key="btn_tarif", disabled=(busy or not wallet["connected"] or not is_owner)):
            submit_tx(ctx, wallet, f"Set tarif {tj} = {tv}", "setTarif", [JENIS.index(tj), tv], "setTarif")

        sec("Rasio pencipta", f"saat ini pencipta {persen}%, label {100 - persen}%")
        pv = int(st.number_input("Persen pencipta (%)", min_value=0, max_value=100, value=int(persen), step=1, key="persen_v"))
        if st.button("Simpan rasio", key="btn_persen", disabled=(busy or not wallet["connected"] or not is_owner)):
            submit_tx(ctx, wallet, f"Set persen pencipta = {pv}", "setPersenPencipta", [pv], "setPersenPencipta")

        sec("Pengaturan label", "Alamat wallet penerima bagian label")

        alamat_label = st.text_input(
            "Alamat wallet label",
            key="alamat_label_v"
        )

        if st.button(
            "Simpan alamat label",
            key="btn_label",
            disabled=(busy or not wallet["connected"] or not is_owner)
        ):
            submit_tx(
                ctx, wallet, "Mengatur alamat label",
                "setPenerimaLabel", [alamat_label], "setPenerimaLabel"
            )

        sec("Deposit dana royalti", "Mengisi saldo kontrak menggunakan ETH")

        jumlah_deposit = st.number_input(
            "Jumlah deposit ETH",
            min_value=0.0,
            value=0.01,
            step=0.01,
            key="deposit_v"
        )

        if st.button(
            "Deposit ETH",
            key="btn_deposit",
            disabled=(busy or not wallet["connected"] or not is_owner)
        ):
            submit_tx(
                ctx, wallet, f"Deposit {jumlah_deposit} ETH",
                "depositRoyalti", [], "depositRoyalti",
                value_wei=int(jumlah_deposit * 10**18)
            )

    
    with right:
        sec("Catat pemutaran", "dikirim sebagai transaksi MetaMask")
        ids = list(snap["songs"].keys())
        if not ids:
            md(empty("Belum ada lagu yang disetujui", "Pemutaran hanya bisa dicatat untuk lagu yang sudah menjadi NFT."))
        else:
            lid = st.selectbox("Lagu", ids, format_func=lambda i: f"#{i}  {snap['songs'][i]['judul']}", key="cp_lagu")
            lj = st.selectbox("Platform / jenis", JENIS[1:] + [JENIS[0]], key="cp_jenis")
            ln = int(st.number_input("Jumlah pemutaran", min_value=1, value=1000, step=100, key="cp_n"))
            tr = snap["tarifs"].get(JENIS.index(lj))
            if tr is not None:
                est = ln * tr
                md(
                    h(
                        kv("Estimasi royalti", esc(fmt_royalti(est)))
                        + kv("Bagian pencipta", esc(fmt_royalti(est * persen // 100)))
                        + kv("Bagian label", esc(fmt_royalti(est - est * persen // 100)))
                    )
                )
                st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
            if st.button("Catat pemutaran", key="btn_catat", type="primary", disabled=busy):
                submit_tx(
                    ctx, wallet, f"Catat pemutaran lagu #{lid} ({lj}) x {fmt_num(ln)}", "catatPemutaran",
                    [int(lid), JENIS.index(lj), ln], "catatPemutaran",
                )
        sec("Pembayaran royalti", "Pembayaran bagian pencipta dan label melalui smart contract")

        ids_bayar = list(snap["songs"].keys())

        if not ids_bayar:
            md(empty("Belum ada lagu", "Lagu harus terdaftar terlebih dahulu."))
        else:
            id_bayar = st.selectbox(
                "Pilih lagu untuk dibayar",
                ids_bayar,
                format_func=lambda i: f"#{i} {snap['songs'][i]['judul']}",
                key="bayar_lagu"
            )

            if st.button(
                "Bayar Royalti",
                key="btn_bayar_royalti",
                disabled=(busy or not wallet["connected"] or not is_owner)
            ):
                submit_tx(
                    ctx, wallet,
                    f"Bayar royalti lagu #{id_bayar}",
                    "bayarRoyalti", [int(id_bayar)],
                    "bayarRoyalti"
                )


# ----------------------------------------------------------------------------
# HALAMAN 6 - ROYALTY HISTORY
# ----------------------------------------------------------------------------

ROYALTY_FNS = {
    "Catat pemutaran": "catatPemutaran",
    "Ubah tarif": "setTarif",
    "Ubah rasio": "setPersenPencipta",
}


def page_history(ctx, snap, wallet, meta):
    page_head("Royalty History", "Riwayat pencatatan pemutaran, perubahan tarif dan rasio, serta catatan royalti di setiap blok.", ctx, snap)
    all_txs = list(reversed(snap.get("txs", [])))
    roy_txs = [t for t in all_txs if t["fn"] in ROYALTY_FNS.values()]
    ok_play = [t for t in roy_txs if t["fn"] == "catatPemutaran" and t.get("status") == 1]
    total_play = 0
    for t in ok_play:
        try:
            total_play += int(t["vals"][2])
        except Exception:
            pass
    changes = len([t for t in roy_txs if t["fn"] in ("setTarif", "setPersenPencipta") and t.get("status") == 1])
    failed = len([t for t in roy_txs if t.get("status") == 0])
    md(
        ledger(
            [
                ("Pencatatan pemutaran", esc(fmt_num(len(ok_play))), "transaksi berhasil"),
                ("Total pemutaran tercatat", esc(fmt_num(total_play)), ""),
                ("Perubahan tarif dan rasio", esc(fmt_num(changes)), ""),
                ("Transaksi gagal", esc(fmt_num(failed)), "di-revert kontrak"),
            ]
        )
    )

    by_jenis = {}
    for b in snap["blocks"]:
        if b["pos"] < 1:
            continue
        by_jenis[b["data"]["jenis"]] = by_jenis.get(b["data"]["jenis"], 0) + b["data"]["royalti"]
    sec("Royalti per jenis", f"dari catatan blok, dalam {SATUAN}")
    md(rank_html([(JENIS[k], v) for k, v in sorted(by_jenis.items(), key=lambda kv_: kv_[1], reverse=True)]))

    sec("Transaksi royalti", f"{len(roy_txs)} transaksi ke kontrak")
    f1, f2, _ = st.columns([1, 1, 2])
    f_fn = f1.selectbox("Jenis aksi", ["Semua"] + list(ROYALTY_FNS.keys()), key="rh_fn")
    f_st = f2.selectbox("Status", ["Semua", "Berhasil", "Revert"], key="rh_st")
    rows_t = roy_txs
    if f_fn != "Semua":
        rows_t = [t for t in rows_t if t["fn"] == ROYALTY_FNS[f_fn]]
    if f_st == "Berhasil":
        rows_t = [t for t in rows_t if t.get("status") == 1]
    elif f_st == "Revert":
        rows_t = [t for t in rows_t if t.get("status") == 0]
    if not rows_t:
        md(empty("Belum ada transaksi royalti", "Catat pemutaran atau ubah tarif di halaman Royalty Distribution."))
    else:
        rows = []
        for t in rows_t[:80]:
            rows.append(
                [
                    str(t["block"]),
                    esc(fmt_time(t["time"])),
                    esc(tx_summary(t["fn"], t["vals"])),
                    f'<span class="mono">{esc(short_addr(t["from"]))}</span>',
                    tx_status(t.get("status")),
                    f'<span class="mono" title="{esc(t["hash"])}">{esc(short_hash(t["hash"], 18))}</span>',
                ]
            )
        md(table([("Blok", "nw"), ("Waktu", "nw"), ("Aksi", ""), ("Dari", "nw"), ("Status", "nw"), ("Tx hash", "nw")], rows))

    sec("Catatan royalti di blockchain", "setiap blok yang membawa data lagu")
    blocks = [b for b in snap["blocks"] if b["pos"] >= 1]
    if not blocks:
        md(empty("Belum ada blok data", "Blok terbentuk setelah proposal disetujui."))
    else:
        rows = []
        for b in reversed(blocks[-60:]):
            d = b["data"]
            rows.append(
                [
                    f'#{b["index"]}',
                    esc(fmt_time(b["timestamp"])),
                    f'<span class="main">{esc(d["judul"])}</span><span class="sub">ID #{d["id"]}</span>',
                    esc(enum_label(JENIS, d["jenis"])),
                    esc(fmt_royalti(d["royalti"])),
                    f'<span class="mono">{esc(short_addr(b["validator"]))}</span>',
                    esc(enum_label(KONSENSUS, b["konsensus"])),
                    f'<span class="mono" title="{esc(b["hash"])}">{esc(short_hash(b["hash"], 14))}</span>',
                ]
            )
        md(
            table(
                [("Blok", "nw"), ("Waktu", "nw"), ("Lagu", ""), ("Jenis", "nw"), ("Royalti", "num"),
                 ("Validator", "nw"), ("Konsensus", "nw"), ("Hash blok", "nw")],
                rows,
            )
        )


# ----------------------------------------------------------------------------
# HALAMAN 7 - WALLET & TRANSACTION
# ----------------------------------------------------------------------------


def page_wallet(ctx, snap, wallet, meta, pending):
    page_head("Wallet & Transaction", "Status akun MetaMask, peran di kontrak, dan semua transaksi yang dikirim ke blockchain.", ctx, snap)
    c = ctx["contract"]
    busy = pending is not None
    acct = wallet["account"]
    is_val = sc(c, "isValidator", acct, default=None) if acct else None
    is_owner = bool(acct and snap["owner"] and acct.lower() == snap["owner"].lower())

    left, right = st.columns([1.4, 1], gap="large")
    with left:
        sec("Akun MetaMask")
        if wallet["connected"]:
            net = (
                badge("ok", f"Hardhat ({wallet['chain_id']})")
                if wallet["right_chain"]
                else badge("bad", f"Jaringan salah ({wallet['chain_id']})")
            )
            bal = f"{wallet['balance']:,.4f} ETH" if wallet["balance"] is not None else "—"
            role_v = badge("ok", "Validator") if is_val else badge("info", "Bukan validator")
            role_o = badge("ok", "Owner") if is_owner else badge("info", "Bukan owner")
            md(
                h(
                    kv("Akun aktif", esc(acct), mono=True)
                    + kv("Jaringan", net)
                    + kv("Saldo", esc(bal))
                    + kv("Peran", f'{role_v}&nbsp;&nbsp;&nbsp;{role_o}')
                    + kv("Owner kontrak", esc(snap["owner"]), mono=True)
                    + kv("Alamat kontrak", esc(ctx["address"]), mono=True)
                    + kv("RPC", f"{esc(RPC_URL)}, Chain ID {CHAIN_ID}")
                )
            )
        else:
            msg = (
                "MetaMask tidak terdeteksi. Pasang ekstensi MetaMask terlebih dahulu."
                if not wallet["has_provider"]
                else "Klik Connect MetaMask di sidebar untuk menghubungkan akun."
            )
            md(
                h(
                    '<div class="empty">' + ic("wallet", 18)
                    + f'<div><b>{esc(msg)}</b><span>Impor akun Hardhat #0 ke MetaMask dengan private key bawaan Hardhat '
                    f'(lihat output <code>npx hardhat node</code>). Jaringan Hardhat Local ditambahkan otomatis: RPC {esc(RPC_URL)}, Chain ID {CHAIN_ID}.</span></div></div>'
                )
            )
            if wallet.get("error"):
                st.caption(f"Detail: {wallet['error']}")
    with right:
        sec("Kontrak")
        md(
            h(
                kv("Alamat", esc(short_addr(ctx["address"])), mono=True)
                + kv("Konsensus", esc(snap["konsensus"]))
                + kv("Validator", str(snap["n_val"]))
                + kv("Blok terakhir", f'#{snap["block_number"]}')
            )
        )

    if busy:
        st.markdown('<div style="height:20px"></div>', unsafe_allow_html=True)
        notice(f'Menunggu konfirmasi MetaMask: {pending["req"]["label"]}')
        if st.button("Batalkan antrean transaksi (reset tampilan)", key="cancel_pending_w"):
            st.session_state["pending_tx"] = None
            rerun()

    # ---------- Riwayat sesi ----------
    hist = st.session_state.get("tx_history", [])
    sec("Transaksi sesi ini", "dikirim lewat MetaMask sejak halaman dibuka")
    if not hist:
        md(empty("Belum ada transaksi di sesi ini", "Ajukan lagu, beri suara, atau catat pemutaran untuk membuat transaksi."))
    else:
        rows = []
        for t in hist:
            kind = {"berhasil": "ok", "gagal": "bad", "pending": "wait"}.get(t["status"], "info")
            label = {"berhasil": "Berhasil", "gagal": "Gagal", "pending": "Menunggu"}.get(t["status"], str(t["status"]))
            err = f'<span class="sub" style="color:var(--bad)">{esc(t["error"])}</span>' if (t["status"] != "berhasil" and t.get("error")) else ""
            rows.append(
                [
                    esc(t["time"]),
                    f'<span class="main">{esc(t["label"])}</span>{err}',
                    badge(kind, label),
                    f'<span class="mono" title="{esc(t["hash"])}">{esc(short_hash(t["hash"], 18))}</span>',
                    esc(t["block"] if t["block"] is not None else "—"),
                    esc(fmt_num(t["gas"]) if t["gas"] else "—"),
                ]
            )
        md(table([("Waktu", "nw"), ("Aksi", ""), ("Status", "nw"), ("Tx hash", "nw"), ("Blok", "nw"), ("Gas", "num")], rows))
        with st.expander("Tx hash lengkap sesi ini"):
            for t in hist:
                if t["hash"]:
                    st.code(f"{t['time']}  {t['label']}\n{t['hash']}", language=None)

    # ---------- Riwayat on-chain ----------
    txs = list(reversed(snap.get("txs", [])))
    sec("Transaksi on-chain ke kontrak", f"{len(txs)} transaksi terbaca dari blockchain")
    if not txs:
        md(empty("Belum ada transaksi ke kontrak", "Transaksi tampil setelah ada pengajuan, voting, atau pencatatan."))
    else:
        rows = []
        for t in txs[:60]:
            rows.append(
                [
                    str(t["block"]),
                    esc(fmt_time(t["time"])),
                    esc(tx_summary(t["fn"], t["vals"])),
                    f'<span class="mono">{esc(short_addr(t["from"]))}</span>',
                    tx_status(t.get("status")),
                    f'<span class="mono" title="{esc(t["hash"])}">{esc(short_hash(t["hash"], 18))}</span>',
                ]
            )
        md(table([("Blok", "nw"), ("Waktu", "nw"), ("Aksi", ""), ("Dari", "nw"), ("Status", "nw"), ("Tx hash", "nw")], rows))


# ----------------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------------
st.markdown(CSS + nav_icon_css(), unsafe_allow_html=True)

if st.session_state.get("page") not in PAGES:
    st.session_state["page"] = PAGES[0]
st.session_state.setdefault("tx_history", [])
st.session_state.setdefault("pending_tx", None)
st.session_state.setdefault("form_nonce", 0)

PENDING = st.session_state.get("pending_tx")
RAW_WALLET = render_sidebar(PENDING)
WALLET = parse_wallet(RAW_WALLET)
process_wallet_result(RAW_WALLET)
PENDING = st.session_state.get("pending_tx")
show_flash()

if WEB3_ERR is not None or Web3 is None:
    st.error(f"Library web3 belum terpasang: {WEB3_ERR}. Jalankan: pip install web3")
    st.stop()

CTX, CTX_ERR = get_ctx()
if CTX is None:
    page_head("Tidak dapat terhubung ke blockchain", "Aplikasi membutuhkan node Hardhat dan kontrak yang sudah di-deploy.")
    md(
        h(
            f'<div class="notice" style="border-left-color:var(--bad);background:rgba(227,106,96,.07)">{esc(CTX_ERR)}</div>'
            + kv("Langkah 1", "Jalankan <code>npx hardhat node</code> (RPC http://127.0.0.1:8545, Chain ID 31337)")
            + kv("Langkah 2", "Deploy kontrak <code>BlockchainHakCipta</code> sampai <code>deployment.json</code> terbentuk di root proyek")
            + kv("Langkah 3", "Compile kontrak agar ABI tersedia di <code>artifacts/contracts/BlockchainHakCipta_Royalti.sol/BlockchainHakCipta.json</code>")
            + kv("Langkah 4", "Muat ulang halaman ini")
        )
    )
    st.stop()

if CTX["chain_id"] != CHAIN_ID:
    st.warning(f"Node RPC melaporkan Chain ID {CTX['chain_id']} (diharapkan {CHAIN_ID}).")

try:
    SNAP = get_snapshot(CTX)
except Exception as _exc:
    st.error(f"Gagal membaca data dari smart contract: {_exc}")
    st.stop()

META = load_meta()

PAGE = st.session_state.get("page", PAGES[0])
if PENDING and PAGE not in ("Wallet & Transaction", "Royalty Distribution", "Register & Vote"):
    notice(f'Menunggu konfirmasi MetaMask: {PENDING["req"]["label"]}. Setujui atau tolak pada pop-up MetaMask.')

if PAGE == "Dashboard":
    page_dashboard(CTX, SNAP, WALLET, META)
elif PAGE == "Music Catalog":
    page_catalog(CTX, SNAP, WALLET, META)
elif PAGE == "Register & Vote":
    page_register(CTX, SNAP, WALLET, META, PENDING)
elif PAGE == "Music Detail":
    page_detail(CTX, SNAP, WALLET, META)
elif PAGE == "Royalty Distribution":
    page_distribution(CTX, SNAP, WALLET, META, PENDING)
elif PAGE == "Royalty History":
    page_history(CTX, SNAP, WALLET, META)
else:
    page_wallet(CTX, SNAP, WALLET, META, PENDING)

md('<div class="foot">Midnight Studio. Data dibaca langsung dari smart contract melalui Web3.py dan node Hardhat.</div>')
