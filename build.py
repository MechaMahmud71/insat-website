#!/usr/bin/env python3
"""Builds the Insat website from the app's own Quran database.

    python3 build.py            # dist/ (to host) and preview/ (Artifact preview)
    python3 build.py --og       # also renders the social preview images with Chrome
    python3 build.py --ping     # after deploying: tells Bing (IndexNow) every page changed

dist/ is the site to deploy, with clean URLs (/surah/al-kahf). Any static host
works: Cloudflare Pages, Netlify and GitHub Pages serve al-kahf.html at
/surah/al-kahf by themselves; vercel.json turns that on for Vercel.
preview/ is the same site with .html links, for viewing it as files.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

# ---- settings -----------------------------------------------------------------
SITE_URL = "https://insat.app"  # the live address, no trailing slash
# For your own domain: set SITE_URL = "https://insat.app" and CUSTOM_DOMAIN = "insat.app", then point the DNS at GitHub Pages.
CUSTOM_DOMAIN = "insat.app"
CONTACT_EMAIL = "info@insat.app"      # shown in the privacy policy
PLAY_URL = ""                            # Google Play link, once the app is live
APP_STORE_URL = ""                       # App Store link, once the app is live
GOOGLE_SITE_VERIFICATION = ""            # from Google Search Console, if you verify with a meta tag
BING_SITE_VERIFICATION = ""              # from Bing Webmaster Tools
UPDATED = date(2026, 12, 5)              # the privacy policy's date
ACCURACY_TESTED = date(2026, 12, 5)      # when the accuracy figures on the home page were measured
INDEXNOW_KEY = "4a03a9a3410c0f70fe489e72ab031caf"  # proves to IndexNow (Bing, Yandex…) that pings come from this site

HERE = Path(__file__).resolve().parent
BASE = urlparse(SITE_URL).path.rstrip("/")  # "/insat-website" on github.io, "" on a domain of its own
APP = HERE.parent / "ayat_listener_app" / "app"   # the Insat app: Quran data and fonts
DB = APP / "assets/quran/quran.db"
FONTS = APP / "assets/google_fonts"
SRC = HERE / "src"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# The names people search for. English names and meanings follow Quran.com;
# the second list holds other spellings and well-known names of a surah.
SURAHS = [
    ("Al-Fatihah", "The Opening"), ("Al-Baqarah", "The Cow"), ("Ali 'Imran", "Family of Imran"),
    ("An-Nisa", "The Women"), ("Al-Ma'idah", "The Table Spread"), ("Al-An'am", "The Cattle"),
    ("Al-A'raf", "The Heights"), ("Al-Anfal", "The Spoils of War"), ("At-Tawbah", "The Repentance"),
    ("Yunus", "Jonah"), ("Hud", "Hud"), ("Yusuf", "Joseph"), ("Ar-Ra'd", "The Thunder"),
    ("Ibrahim", "Abraham"), ("Al-Hijr", "The Rocky Tract"), ("An-Nahl", "The Bee"),
    ("Al-Isra", "The Night Journey"), ("Al-Kahf", "The Cave"), ("Maryam", "Mary"),
    ("Taha", "Ta-Ha"), ("Al-Anbya", "The Prophets"), ("Al-Hajj", "The Pilgrimage"),
    ("Al-Mu'minun", "The Believers"), ("An-Nur", "The Light"), ("Al-Furqan", "The Criterion"),
    ("Ash-Shu'ara", "The Poets"), ("An-Naml", "The Ant"), ("Al-Qasas", "The Stories"),
    ("Al-'Ankabut", "The Spider"), ("Ar-Rum", "The Romans"), ("Luqman", "Luqman"),
    ("As-Sajdah", "The Prostration"), ("Al-Ahzab", "The Combined Forces"), ("Saba", "Sheba"),
    ("Fatir", "Originator"), ("Ya-Sin", "Ya Sin"), ("As-Saffat", "Those Who Set the Ranks"),
    ("Sad", "The Letter Sad"), ("Az-Zumar", "The Troops"), ("Ghafir", "The Forgiver"),
    ("Fussilat", "Explained in Detail"), ("Ash-Shuraa", "The Consultation"),
    ("Az-Zukhruf", "The Ornaments of Gold"), ("Ad-Dukhan", "The Smoke"), ("Al-Jathiyah", "The Crouching"),
    ("Al-Ahqaf", "The Wind-Curved Sandhills"), ("Muhammad", "Muhammad"), ("Al-Fath", "The Victory"),
    ("Al-Hujurat", "The Rooms"), ("Qaf", "The Letter Qaf"), ("Adh-Dhariyat", "The Winnowing Winds"),
    ("At-Tur", "The Mount"), ("An-Najm", "The Star"), ("Al-Qamar", "The Moon"),
    ("Ar-Rahman", "The Beneficent"), ("Al-Waqi'ah", "The Inevitable"), ("Al-Hadid", "The Iron"),
    ("Al-Mujadila", "The Pleading Woman"), ("Al-Hashr", "The Exile"),
    ("Al-Mumtahanah", "She That Is to Be Examined"), ("As-Saf", "The Ranks"),
    ("Al-Jumu'ah", "The Congregation, Friday"), ("Al-Munafiqun", "The Hypocrites"),
    ("At-Taghabun", "The Mutual Disillusion"), ("At-Talaq", "The Divorce"), ("At-Tahrim", "The Prohibition"),
    ("Al-Mulk", "The Sovereignty"), ("Al-Qalam", "The Pen"), ("Al-Haqqah", "The Reality"),
    ("Al-Ma'arij", "The Ascending Stairways"), ("Nuh", "Noah"), ("Al-Jinn", "The Jinn"),
    ("Al-Muzzammil", "The Enshrouded One"), ("Al-Muddaththir", "The Cloaked One"),
    ("Al-Qiyamah", "The Resurrection"), ("Al-Insan", "The Man"), ("Al-Mursalat", "The Emissaries"),
    ("An-Naba", "The Tidings"), ("An-Nazi'at", "Those Who Drag Forth"), ("'Abasa", "He Frowned"),
    ("At-Takwir", "The Overthrowing"), ("Al-Infitar", "The Cleaving"), ("Al-Mutaffifin", "The Defrauding"),
    ("Al-Inshiqaq", "The Sundering"), ("Al-Buruj", "The Mansions of the Stars"), ("At-Tariq", "The Nightcomer"),
    ("Al-A'la", "The Most High"), ("Al-Ghashiyah", "The Overwhelming"), ("Al-Fajr", "The Dawn"),
    ("Al-Balad", "The City"), ("Ash-Shams", "The Sun"), ("Al-Layl", "The Night"),
    ("Ad-Duhaa", "The Morning Hours"), ("Ash-Sharh", "The Relief"), ("At-Tin", "The Fig"),
    ("Al-'Alaq", "The Clot"), ("Al-Qadr", "The Power"), ("Al-Bayyinah", "The Clear Proof"),
    ("Az-Zalzalah", "The Earthquake"), ("Al-'Adiyat", "The Courser"), ("Al-Qari'ah", "The Calamity"),
    ("At-Takathur", "The Rivalry in World Increase"), ("Al-'Asr", "The Declining Day"),
    ("Al-Humazah", "The Traducer"), ("Al-Fil", "The Elephant"), ("Quraysh", "Quraysh"),
    ("Al-Ma'un", "The Small Kindnesses"), ("Al-Kawthar", "The Abundance"), ("Al-Kafirun", "The Disbelievers"),
    ("An-Nasr", "The Divine Support"), ("Al-Masad", "The Palm Fiber"), ("Al-Ikhlas", "The Sincerity"),
    ("Al-Falaq", "The Daybreak"), ("An-Nas", "Mankind"),
]
assert len(SURAHS) == 114

ALIASES = {
    1: ["Fatiha", "Surah Fatiha", "Alhamdu", "Umm al-Kitab"], 2: ["Baqarah", "Baqara"],
    3: ["Al-Imran", "Aal-e-Imran"], 4: ["Nisa"], 5: ["Maidah"], 6: ["Anam"], 7: ["Araf"],
    9: ["Tawba", "Bara'ah"], 12: ["Yusuf"], 17: ["Bani Isra'il", "Isra"], 18: ["Kahf", "Surah Kahf"],
    19: ["Mariam"], 20: ["Ta Ha"], 23: ["Muminun"], 32: ["Sajda", "Alif Lam Mim Sajdah"],
    36: ["Yasin", "Yaseen", "Ya Seen", "Surah Yasin"], 40: ["Al-Mu'min"], 41: ["Ha-Mim Sajdah"],
    47: ["Al-Qital"], 55: ["Rahman", "Surah Rahman"], 56: ["Waqiah", "Waqia", "Surah Waqiah"],
    62: ["Jumuah", "Juma"], 67: ["Mulk", "Tabarak", "Surah Mulk"], 73: ["Muzammil"],
    74: ["Muddassir"], 76: ["Ad-Dahr"], 78: ["Naba", "Amma"], 93: ["Duha", "Ad-Duha"],
    94: ["Alam Nashrah", "Al-Inshirah"], 96: ["Iqra"], 97: ["Laylat al-Qadr", "Qadr"],
    99: ["Zilzal"], 103: ["Asr"], 105: ["Fil"], 108: ["Kausar", "Kawsar"], 109: ["Kafiroon"],
    110: ["Nasr"], 111: ["Al-Lahab", "Lahab", "Tabbat"], 112: ["Qul Huwallahu Ahad", "Ikhlas"],
    113: ["Falaq", "Qul A'udhu bi Rabbil Falaq"], 114: ["Nas", "Qul A'udhu bi Rabbin Nas"],
}

POPULAR = [1, 18, 36, 55, 56, 67, 2, 12, 19, 112, 113, 114]


# ---- data -------------------------------------------------------------------------
def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def bn_digits(n) -> str:
    return str(n).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


def ar_digits(n) -> str:
    return str(n).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))


def load():
    bn_src = (APP / "lib/core/surah_names_bn.dart").read_text(encoding="utf-8")
    bn_names = re.findall(r"^\s+'(.+?)',$", bn_src, re.M)
    assert len(bn_names) == 114, len(bn_names)
    db = sqlite3.connect(DB)
    surahs = []
    for number, ar, latin, revelation, count in db.execute(
        "select number, name_arabic, name_transliterated, revelation, ayah_count from surahs order by number"
    ):
        en, meaning = SURAHS[number - 1]
        juz0, juz1, page0, page1 = db.execute(
            "select min(juz), max(juz), min(page), max(page) from ayahs where surah = ?", (number,)
        ).fetchone()
        tr = {}
        for ayah, lang, text in db.execute(
            "select ayah, language, text from translations where surah = ?", (number,)
        ):
            tr[(ayah, lang)] = text
        ayahs = []
        for ayah, text in db.execute(
            "select ayah, text_uthmani from ayahs where surah = ? order by ayah", (number,)
        ):
            if ayah == 1 and number not in (1, 9) and text.startswith("بِسْمِ"):
                text = " ".join(text.split(" ")[4:])  # the basmala is shown once, above the surah
            ayahs.append({"n": ayah, "ar": text, "en": tr.get((ayah, "en"), ""), "bn": tr.get((ayah, "bn"), "")})
        surahs.append({
            "n": number, "en": en, "meaning": meaning, "ar": ar, "bn": bn_names[number - 1],
            "latin": latin, "place": "Makkah" if revelation == "makki" else "Madinah",
            "type": "Makki" if revelation == "makki" else "Madani", "count": count,
            "juz": (juz0, juz1), "pages": (page0, page1), "ayahs": ayahs,
            "slug": slug(en), "aliases": ALIASES.get(number, []),
        })
    return surahs


# ---- links -------------------------------------------------------------------------
# A page key is its file path without .html: "index", "privacy", "surah/index", "surah/al-kahf".
def clean_path(key: str) -> str:
    if key == "index":
        return "/"
    if key.endswith("/index"):
        return "/" + key[: -len("index")]
    return "/" + key


def absolute(key: str) -> str:
    return SITE_URL + clean_path(key)


class Linker:
    def __init__(self, mode: str, current: str):
        self.mode, self.current = mode, current

    def __call__(self, key: str, frag: str = "") -> str:
        if self.mode == "dist":
            return BASE + clean_path(key) + frag
        here = self.current.split("/")[:-1]
        there = key.split("/")
        common = 0
        while common < min(len(here), len(there) - 1) and here[common] == there[common]:
            common += 1
        rel = "../" * (len(here) - common) + "/".join(there[common:]) + ".html"
        if key == self.current and frag:
            return frag
        return rel + frag

    def asset(self, path: str) -> str:
        if self.mode == "dist":
            return BASE + "/" + path
        return "../" * self.current.count("/") + path


def fill_links(text: str, link: Linker) -> str:
    return re.sub(r"\{\{link:([a-z0-9/-]+)\}\}", lambda m: link(m.group(1)), text)


# ---- page shell ----------------------------------------------------------------------
CSS = (SRC / "site.css").read_text(encoding="utf-8") + (SRC / "pages.css").read_text(encoding="utf-8")
FONT_LINK = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Amiri+Quran&family=El+Messiri:wght@500;600;700'
    '&family=Inter:wght@400;500;600&family=Noto+Sans+Bengali:wght@400;600&display=swap">'
)
MARK_PATHS = """<path fill="#D9B45F" d="M6.27,47.73 L14.87,39.13 L14.87,60.87 L6.27,52.27 Z"/>
<path fill="#D9B45F" d="M19.41,17.47 L28.01,17.47 L28.01,82.53 L19.41,82.53 Z"/>
<path fill="#D9B45F" d="M32.56,17.47 L36.53,17.47 L41.16,12.84 L41.16,87.16 L36.53,82.53 L32.56,82.53 Z"/>
<path fill="#F3EFE4" d="M45.7,8.3 L50,4 L54.3,8.3 L54.3,91.7 L50,96 L45.7,91.7 Z"/>
<path fill="#D9B45F" d="M58.84,12.84 L63.47,17.47 L67.44,17.47 L67.44,82.53 L63.47,82.53 L58.84,87.16 Z"/>
<path fill="#D9B45F" d="M71.99,17.47 L80.59,17.47 L80.59,82.53 L71.99,82.53 Z"/>
<path fill="#D9B45F" d="M85.13,39.13 L93.73,47.73 L93.73,52.27 L85.13,60.87 Z"/>"""
SPRITE = f"""<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<symbol id="mark" viewBox="0 0 100 100">{MARK_PATHS}</symbol>
<symbol id="tick" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" d="M5 12.5l4.5 4.5L19 7.5"/></symbol>
</defs></svg>"""
FAVICON = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="22" fill="#0A1411"/><g transform="translate(14 14) scale(.72)">{MARK_PATHS}</g></svg>"""


def header(link: Linker) -> str:
    return f"""<header class="top">
  <div class="wrap">
    <a class="brand" href="{link('index')}"><svg aria-hidden="true"><use href="#mark"/></svg>Insat</a>
    <nav class="links" aria-label="Main">
      <a href="{link('index', '#how')}">How it works</a>
      <a href="{link('surah/index')}">Quran</a>
      <a href="{link('privacy')}">Privacy</a>
      <a class="pillbtn" href="{link('index', '#get')}">Get Insat</a>
    </nav>
  </div>
</header>"""


def footer(link: Linker) -> str:
    return f"""<footer>
  <div class="wrap">
    <nav aria-label="Footer">
      <a href="{link('index')}">Insat app</a>
      <a href="{link('surah/index')}">Read the Quran</a>
      <a href="{link('ayatul-kursi')}">Ayatul Kursi</a>
      <a href="{link('privacy')}">Privacy policy</a>
    </nav>
    <p>© {UPDATED.year} Insat</p>
    <p class="credits">Quran text from the <a href="https://tanzil.net" rel="noopener">Tanzil Project</a> (CC BY 3.0). Translations: Saheeh International (English) and Muhiuddin Khan (Bangla), from Tanzil.</p>
  </div>
</footer>"""


def head(page: dict, link: Linker) -> str:
    e = html.escape
    url = absolute(page["key"])
    image = SITE_URL + "/" + page.get("image", "og/home.png")
    tags = [
        f"<title>{e(page['title'])}</title>",
        f'<meta name="description" content="{e(page["description"])}">',
        f'<link rel="canonical" href="{url}">',
        '<meta name="robots" content="index, follow, max-image-preview:large">',
        '<meta name="theme-color" content="#0A1411">',
        f'<link rel="icon" href="{link.asset("favicon.svg")}" type="image/svg+xml">',
        f'<link rel="apple-touch-icon" href="{link.asset("apple-touch-icon.png")}">',
        '<meta property="og:site_name" content="Insat">',
        f'<meta property="og:type" content="{page.get("og_type", "website")}">',
        f'<meta property="og:title" content="{e(page.get("og_title", page["title"]))}">',
        f'<meta property="og:description" content="{e(page["description"])}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{image}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{e(page.get("og_title", page["title"]))}">',
        '<meta property="og:locale" content="en_US">',
        '<meta property="og:locale:alternate" content="bn_BD">',
        '<meta property="og:locale:alternate" content="ar_AR">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(page.get("og_title", page["title"]))}">',
        f'<meta name="twitter:description" content="{e(page["description"])}">',
        f'<meta name="twitter:image" content="{image}">',
    ]
    if page.get("keywords"):
        tags.append(f'<meta name="keywords" content="{e(", ".join(page["keywords"]))}">')
    if GOOGLE_SITE_VERIFICATION:
        tags.append(f'<meta name="google-site-verification" content="{GOOGLE_SITE_VERIFICATION}">')
    if BING_SITE_VERIFICATION:
        tags.append(f'<meta name="msvalidate.01" content="{BING_SITE_VERIFICATION}">')
    for block in page.get("jsonld", []):
        tags.append('<script type="application/ld+json">' + json.dumps(block, ensure_ascii=False) + "</script>")
    return "\n".join(tags)


def render(page: dict, mode: str) -> str:
    link = Linker(mode, page["key"])
    body = fill_links(page["body"], link) if "{{" in page["body"] else page["body"]
    body = body if callable(page["body"]) else body
    head_html = head(page, link)
    if mode == "preview" and page["key"] == "index":
        # The Artifact preview wraps its main page in its own document.
        return (f'{head_html}\n<meta name="claude:viewport-fit-sides" content="cover">\n{FONT_LINK}\n'
                f"<style>{CSS}</style>\n{SPRITE}\n{header(link)}\n{body}\n{footer(link)}\n")
    return f"""<!doctype html>
<html lang="{page.get('lang', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
{head_html}
{FONT_LINK}
<style>{CSS}</style>
</head>
<body>
{SPRITE}
{header(link)}
{body}
{footer(link)}
</body>
</html>
"""


# ---- pages ---------------------------------------------------------------------------
def breadcrumb_ld(items):
    return {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": absolute(key)}
            for i, (name, key) in enumerate(items)
        ],
    }


def faq_ld(pairs):
    return {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q,
                            "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in pairs]}


def strip_tags(t: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", t)).strip()


ORG_LD = {"@context": "https://schema.org", "@type": "Organization", "name": "Insat", "url": SITE_URL + "/",
          "logo": SITE_URL + "/apple-touch-icon.png", "email": CONTACT_EMAIL}


def home_page(surahs) -> dict:
    by_n = {s["n"]: s for s in surahs}
    chips = ['<div class="chips">']
    for n in POPULAR[:6]:
        s = by_n[n]
        chips.append(f'<a href="{{{{link:surah/{s["slug"]}}}}}">Surah {html.escape(s["en"])} <span class="ar" lang="ar">{s["ar"]}</span></a>')
    chips.append('<a href="{{link:ayatul-kursi}}">Ayatul Kursi <span class="ar" lang="ar">آية الكرسي</span></a>')
    for n in POPULAR[6:]:
        s = by_n[n]
        chips.append(f'<a href="{{{{link:surah/{s["slug"]}}}}}">Surah {html.escape(s["en"])} <span class="ar" lang="ar">{s["ar"]}</span></a>')
    chips.append("</div>")
    body = ((SRC / "home.html").read_text(encoding="utf-8").replace("{{popular}}", "\n".join(chips))
            .replace("{{tested}}", ACCURACY_TESTED.strftime("%-d %B %Y")))
    faqs = [(strip_tags(q), strip_tags(a)) for q, a in
            re.findall(r"<details><summary>(.*?)</summary><p>(.*?)</p></details>", body, re.S)]
    description = ("Insat names the surah and ayah being recited, in a Reel, a Short, a mosque or on TV. "
                   "Free for Android and iPhone, with no ads. Audio never leaves your phone.")
    return {
        "key": "index",
        "title": "Insat: Find Any Ayah of the Quran by Listening",
        "og_title": "Insat: hear a recitation, know the ayah",
        "description": description,
        "keywords": ["Quran ayah finder", "identify Quran recitation", "which surah is this", "Quran recognition app",
                     "find ayah by audio", "Shazam for Quran", "Quran app Android", "Quran app iPhone", "কুরআন আয়াত খুঁজুন"],
        "body": body,
        "jsonld": [
            {"@context": "https://schema.org", "@type": "MobileApplication", "name": "Insat",
             "alternateName": "Insat Ayah Finder", "url": SITE_URL + "/", "description": description,
             "operatingSystem": "Android 10+, iOS 16.1+", "applicationCategory": "ReferenceApplication",
             "inLanguage": ["en", "bn", "ar"], "image": SITE_URL + "/og/home.png",
             "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
             "publisher": {"@type": "Organization", "name": "Insat", "url": SITE_URL + "/"},
             **({"installUrl": PLAY_URL} if PLAY_URL else {})},
            {"@context": "https://schema.org", "@type": "WebSite", "name": "Insat", "url": SITE_URL + "/",
             "inLanguage": ["en", "bn", "ar"], "dateModified": date.today().isoformat()},
            ORG_LD,
            faq_ld(faqs),
        ],
    }


def privacy_page() -> dict:
    body = (SRC / "privacy.html").read_text(encoding="utf-8")
    body = (body.replace("{{updated}}", UPDATED.strftime("%-d %B %Y"))
                .replace("{{contact}}", html.escape(CONTACT_EMAIL))
                .replace("{{site_host}}", SITE_URL.split("://", 1)[1]))
    return {
        "key": "privacy", "title": "Privacy Policy | Insat",
        "description": "How the Insat app handles audio, listening history, and usage and error reports. Audio is processed on your phone and never recorded or sent.",
        "body": body,
        "jsonld": [breadcrumb_ld([("Insat", "index"), ("Privacy policy", "privacy")])],
    }


def ayah_html(s, a, id_prefix="") -> str:
    ref = f'{s["n"]}:{a["n"]}'
    anchor = f'{id_prefix}{s["n"]}-{a["n"]}'
    return (f'<li class="ayah" id="{anchor}">'
            f'<a class="ref" href="#{anchor}" aria-label="Ayah {ref}">{ref}</a>'
            f'<p class="ar" lang="ar" dir="rtl">{a["ar"]} ۝{ar_digits(a["n"])}</p>'
            f'<p class="en">{html.escape(a["en"])}</p>'
            f'<p class="bn" lang="bn">{html.escape(a["bn"])}</p></li>')


READER_BAR = """<div class="reader-bar">
  <div class="seg" role="group" aria-label="Translations shown">
    <button type="button" data-show="both" aria-pressed="true">English + বাংলা</button>
    <button type="button" data-show="en" aria-pressed="false">English</button>
    <button type="button" data-show="bn" aria-pressed="false">বাংলা</button>
  </div>
  <small>{note}</small>
</div>"""

READER_JS = """<script>
(function () {
  var buttons = document.querySelectorAll(".seg button");
  function show(which) {
    document.body.classList.toggle("hide-en", which === "bn");
    document.body.classList.toggle("hide-bn", which === "en");
    buttons.forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.show === which)); });
    try { localStorage.setItem("insat.show", which); } catch (e) {}
  }
  buttons.forEach(function (b) { b.addEventListener("click", function () { show(b.dataset.show); }); });
  try { var saved = localStorage.getItem("insat.show"); if (saved) show(saved); } catch (e) {}
})();
</script>"""

APP_CTA = """<aside class="app-cta">
  <svg aria-hidden="true"><use href="#mark"/></svg>
  <div><h2>Heard {what} in a Reel?</h2><p>Insat names the surah and ayah while the recitation plays, then lets you read along. Free on Android and iPhone.</p></div>
  <a class="pillbtn" href="{{{{link:index}}}}">Get Insat</a>
</aside>"""


def surah_page(s, prev, nxt) -> dict:
    e = html.escape
    juz = f'Juz {s["juz"][0]}' + (f'–{s["juz"][1]}' if s["juz"][1] != s["juz"][0] else "")
    pages = f'Page {s["pages"][0]}' + (f'–{s["pages"][1]}' if s["pages"][1] != s["pages"][0] else "")
    aka = ", ".join(s["aliases"])
    lst = []
    for i, a in enumerate(s["ayahs"]):
        lst.append(ayah_html(s, a))
    cta = APP_CTA.format(what=f"Surah {e(s['en'])}")
    first = "\n".join(lst[:7])
    rest = "\n".join(lst[7:])
    basmala = "" if s["n"] in (1, 9) else '<p class="basmala" lang="ar" dir="rtl">بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ</p>'
    if s["n"] == 2:
        extra = ' It contains <a href="{{link:ayatul-kursi}}">Ayatul Kursi</a> (2:255).'
    else:
        extra = ""
    intro_en = (f'<p><b>Surah {e(s["en"])}</b> ({e(s["meaning"])}, <span lang="ar">{s["ar"]}</span>) is surah {s["n"]} of the Quran. '
                f'It has {s["count"]} ayahs and was revealed in {s["place"]}.{extra} Below is the full surah in Arabic (Uthmani script) '
                f'with the English translation by Saheeh International and the Bangla translation by Muhiuddin Khan.'
                + (f' Also known as {e(aka)}.' if aka else "") + "</p>")
    intro_bn = (f'<p class="bn" lang="bn">সূরা {s["bn"]} কুরআনের {bn_digits(s["n"])} নম্বর সূরা। এতে {bn_digits(s["count"])}টি আয়াত আছে, '
                f'{"মক্কায়" if s["type"] == "Makki" else "মদিনায়"} অবতীর্ণ। নিচে আরবি, ইংরেজি ও বাংলা অনুবাদসহ পুরো সূরা।</p>')
    named = re.sub(r"[^a-z]", "", s["meaning"].lower()) != re.sub(r"[^a-z]", "", s["en"].lower())
    juz_words = (f'juz {s["juz"][0]}' if s["juz"][0] == s["juz"][1] else f'juz {s["juz"][0]} to {s["juz"][1]}')
    page_words = (f'page {s["pages"][0]}' if s["pages"][0] == s["pages"][1] else f'pages {s["pages"][0]} to {s["pages"][1]}')
    faqs = [
        (f'How many ayahs are in Surah {s["en"]}?',
         f'Surah {s["en"]} has {s["count"]} ayahs (verses). It is surah {s["n"]} of the 114 surahs of the Quran.'),
        (f'Was Surah {s["en"]} revealed in Makkah or Madinah?',
         f'Surah {s["en"]} is a {s["type"]} surah: it was revealed in {s["place"]}.'),
        (f'Which juz is Surah {s["en"]} in?',
         f'Surah {s["en"]} is in {juz_words} of the Quran, on {page_words} of the standard 604-page Madani mushaf.'),
    ]
    if named:
        faqs.append((f'What does {s["en"]} mean?',
                     f'{s["en"]} ({s["ar"]}) means “{s["meaning"]}”. In Bangla it is called সূরা {s["bn"]}.'))
    quick = (f'<dl class="quick"><div><dt>Surah</dt><dd>{s["n"]} of 114</dd></div>'
             f'<div><dt>Ayahs</dt><dd>{s["count"]}</dd></div>'
             f'<div><dt>Revealed in</dt><dd>{s["place"]} ({s["type"]})</dd></div>'
             f'<div><dt>Juz</dt><dd>{juz.replace("Juz ", "")}</dd></div>'
             f'<div><dt>Mushaf pages</dt><dd>{pages.replace("Page ", "")}</dd></div>'
             + (f'<div><dt>Meaning</dt><dd>{e(s["meaning"])}</dd></div>' if named else "") + '</dl>')
    faq_html = ('<section class="surah-faq faq" aria-labelledby="faq-h"><h2 id="faq-h">About Surah ' + e(s["en"]) + '</h2>'
                + "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faqs) + "</section>")
    pager = ['<nav class="pager" aria-label="Other surahs">']
    if prev:
        pager.append(f'<a class="prev" href="{{{{link:surah/{prev["slug"]}}}}}"><small>Previous · {prev["n"]}</small><b>{e(prev["en"])}</b></a>')
    if nxt:
        pager.append(f'<a class="next" href="{{{{link:surah/{nxt["slug"]}}}}}"><small>Next · {nxt["n"]}</small><b>{e(nxt["en"])}</b></a>')
    pager.append("</nav>")
    body = f"""<main id="top">
<div class="wrap">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="{{{{link:index}}}}">Insat</a><span aria-hidden="true">›</span><a href="{{{{link:surah/index}}}}">Quran</a><span aria-hidden="true">›</span><span>{e(s["en"])}</span></nav>
  <header class="surah-head">
    <div>
      <span class="eyebrow">Surah {s["n"]} of 114</span>
      <h1>Surah {e(s["en"])}</h1>
      <p class="meaning">{e(s["meaning"])}</p>
      <p class="bn-name" lang="bn">সূরা {s["bn"]}</p>
    </div>
    <p class="ar-name" lang="ar" dir="rtl">{s["ar"]}</p>
  </header>
  <div class="intro">{intro_en}{intro_bn}<p class="updated-line">Updated {date.today().strftime("%-d %B %Y")}</p></div>
  {quick}
  {READER_BAR.format(note=f"{s['count']} ayahs")}
  {basmala}
  <ol class="ayahs">
{first}
  </ol>
  {cta if rest else ""}
  <ol class="ayahs" start="8">
{rest}
  </ol>
  {cta if not rest else ""}
  {faq_html}
  {"".join(pager)}
</div>
</main>
{READER_JS}"""
    title = f'Surah {s["en"]} ({s["meaning"]}) in Arabic, English & Bangla | Insat'
    same = re.sub(r"[^a-z]", "", s["meaning"].lower()) == re.sub(r"[^a-z]", "", s["en"].lower())
    if len(title) > 70 or same:
        title = f'Surah {s["en"]} in Arabic, English & Bangla | Insat'
    description = (f'Read Surah {s["en"]} ({s["ar"]}, সূরা {s["bn"]}), surah {s["n"]} of the Quran: all {s["count"]} ayahs '
                   f'in Arabic with English and Bangla translation. {s["type"]}, {juz}.')
    keywords = [f'Surah {s["en"]}', f'{s["en"]} translation', f'Surah {s["en"]} English', f'Surah {s["en"]} Bangla',
                f'{s["ar"]}', f'سورة {s["ar"]}', f'সূরা {s["bn"]}', f'{s["latin"]}'] + [f"Surah {a}" for a in s["aliases"]]
    return {
        "key": f'surah/{s["slug"]}', "title": title, "og_title": f'Surah {s["en"]} · {s["ar"]}',
        "description": description, "keywords": keywords, "og_type": "article",
        "image": f'og/surah-{s["n"]}.png', "body": body,
        "jsonld": [
            breadcrumb_ld([("Insat", "index"), ("Quran", "surah/index"), (f'Surah {s["en"]}', f'surah/{s["slug"]}')]),
            {"@context": "https://schema.org", "@type": "Chapter", "name": f'Surah {s["en"]}',
             "alternateName": [s["ar"], f'সূরা {s["bn"]}', s["meaning"], *s["aliases"]],
             "position": s["n"], "url": absolute(f'surah/{s["slug"]}'), "inLanguage": ["ar", "en", "bn"],
             "isPartOf": {"@type": "Book", "name": "The Quran", "alternateName": "القرآن الكريم"},
             "description": description, "dateModified": date.today().isoformat(),
             "publisher": {"@type": "Organization", "name": "Insat", "url": SITE_URL + "/"}},
            faq_ld(faqs),
        ],
    }


def ayatul_kursi_page(surahs) -> dict:
    s = surahs[1]
    a = s["ayahs"][254]
    body = f"""<main id="top">
<div class="wrap">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="{{{{link:index}}}}">Insat</a><span aria-hidden="true">›</span><a href="{{{{link:surah/index}}}}">Quran</a><span aria-hidden="true">›</span><a href="{{{{link:surah/al-baqarah}}}}">Al-Baqarah</a><span aria-hidden="true">›</span><span>Ayatul Kursi</span></nav>
  <header class="surah-head">
    <div>
      <span class="eyebrow">Al-Baqarah 2:255</span>
      <h1>Ayatul Kursi</h1>
      <p class="meaning">The Verse of the Throne</p>
      <p class="bn-name" lang="bn">আয়াতুল কুরসি</p>
      <div class="meta"><span>Surah Al-Baqarah</span><span>Ayah 255</span><span>Juz 3</span></div>
    </div>
    <p class="ar-name" lang="ar" dir="rtl">آية الكرسي</p>
  </header>
  <div class="intro">
    <p><b>Ayatul Kursi</b> (Ayat al-Kursi, the Verse of the Throne) is ayah 255 of <a href="{{{{link:surah/al-baqarah}}}}">Surah Al-Baqarah</a>, the second surah of the Quran. Below it is in Arabic (Uthmani script) with the English translation by Saheeh International and the Bangla translation by Muhiuddin Khan.</p>
    <p class="bn" lang="bn">আয়াতুল কুরসি সূরা আল-বাকারার ২৫৫ নম্বর আয়াত। নিচে আরবি, ইংরেজি ও বাংলা অনুবাদসহ।</p>
  </div>
  {READER_BAR.format(note="Al-Baqarah 2:255")}
  <ol class="ayahs">{ayah_html(s, a)}</ol>
  {APP_CTA.format(what="Ayatul Kursi")}
  <nav class="pager" aria-label="Read more"><a class="prev" href="{{{{link:surah/al-baqarah}}}}"><small>Whole surah · 2</small><b>Al-Baqarah</b></a><a class="next" href="{{{{link:surah/index}}}}"><small>All surahs</small><b>Read the Quran</b></a></nav>
</div>
</main>
{READER_JS}"""
    description = ("Read Ayatul Kursi (آية الكرسي, আয়াতুল কুরসি), Al-Baqarah 2:255, in Arabic with English and Bangla translation.")
    return {
        "key": "ayatul-kursi", "title": "Ayatul Kursi (2:255) in Arabic, English & Bangla | Insat",
        "og_title": "Ayatul Kursi · آية الكرسي", "description": description, "og_type": "article",
        "image": "og/ayatul-kursi.png",
        "keywords": ["Ayatul Kursi", "Ayat al-Kursi", "Ayatul Kursi English", "Ayatul Kursi Bangla", "আয়াতুল কুরসি",
                     "آية الكرسي", "Al-Baqarah 255", "Verse of the Throne"],
        "body": body,
        "jsonld": [breadcrumb_ld([("Insat", "index"), ("Quran", "surah/index"), ("Surah Al-Baqarah", "surah/al-baqarah"),
                                  ("Ayatul Kursi", "ayatul-kursi")])],
    }


def index_page(surahs) -> dict:
    e = html.escape
    items = []
    for s in surahs:
        q = " ".join([str(s["n"]), s["en"], s["meaning"], s["ar"], s["bn"], s["latin"], *s["aliases"]]).lower()
        items.append(
            f'<li data-q="{e(q)}"><a href="{{{{link:surah/{s["slug"]}}}}}"><span class="n">{s["n"]}</span>'
            f'<b>{e(s["en"])}</b><span class="ar" lang="ar">{s["ar"]}</span>'
            f'<small>{e(s["meaning"])} · {s["count"]} ayahs · <span class="bn" lang="bn">{s["bn"]}</span></small></a></li>')
    body = f"""<main id="top">
<div class="wrap">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="{{{{link:index}}}}">Insat</a><span aria-hidden="true">›</span><span>Quran</span></nav>
  <header class="index-head">
    <span class="eyebrow">The Quran · القرآن الكريم · কুরআন</span>
    <h1>Read the Quran</h1>
    <p class="lede">All 114 surahs in Arabic, with English and Bangla translations. Search by name, meaning or number, in English, Arabic or Bangla.</p>
    <label class="eyebrow" for="q" style="margin-top:8px">Find a surah</label>
    <input class="search" id="q" type="search" placeholder="Yasin, الكهف, রহমান, 67…" autocomplete="off">
  </header>
  <ol class="grid" id="list">
{chr(10).join(items)}
  </ol>
  <p class="empty" id="none" hidden>No surah matches that. Try another spelling or the surah's number.</p>
</div>
</main>
<script>
(function () {{
  var input = document.getElementById("q"), rows = document.querySelectorAll("#list li"), none = document.getElementById("none");
  function norm(t) {{ return t.toLowerCase().replace(/['’`-]/g, "").replace(/\\s+/g, " ").trim(); }}
  input.addEventListener("input", function () {{
    var q = norm(input.value), shown = 0;
    rows.forEach(function (li) {{
      var hit = !q || norm(li.dataset.q).indexOf(q) !== -1 || li.querySelector(".n").textContent === q;
      li.hidden = !hit; if (hit) shown++;
    }});
    none.hidden = shown !== 0;
  }});
}})();
</script>"""
    return {
        "key": "surah/index", "title": "Read the Quran: All 114 Surahs in Arabic, English & Bangla | Insat",
        "og_title": "Read the Quran · All 114 surahs",
        "description": "Read all 114 surahs of the Quran in Arabic (Uthmani script) with English and Bangla translations. Search by name in English, Arabic or Bangla.",
        "keywords": ["Read Quran online", "Quran with English translation", "Quran Bangla translation", "114 surahs",
                     "surah list", "কুরআন বাংলা অনুবাদ", "القرآن الكريم"],
        "body": body,
        "jsonld": [
            breadcrumb_ld([("Insat", "index"), ("Quran", "surah/index")]),
            {"@context": "https://schema.org", "@type": "ItemList", "name": "Surahs of the Quran",
             "itemListElement": [{"@type": "ListItem", "position": s["n"], "url": absolute(f'surah/{s["slug"]}'),
                                  "name": f'Surah {s["en"]}'} for s in surahs]},
        ],
    }


# ---- social preview images ------------------------------------------------------------
def og_html(big: str, ar: str, line: str, bn: str, foot: str = "Arabic with English &amp; Bangla") -> str:
    f = FONTS.as_uri()
    return f"""<!doctype html><meta charset="utf-8"><style>
@font-face {{ font-family: Messiri; src: url({f}/ElMessiri-Variable.ttf); }}
@font-face {{ font-family: AmiriQ; src: url({f}/AmiriQuran-Regular.ttf); }}
@font-face {{ font-family: Bn; src: url({f}/NotoSansBengali-SemiBold.ttf); }}
@font-face {{ font-family: In; src: url({f}/Inter-Medium.ttf); }}
html, body {{ margin: 0; width: 1200px; height: 630px; overflow: hidden; }}
body {{ background: radial-gradient(70% 90% at 85% 50%, rgba(217,180,95,.20), transparent 70%), #0A1411; color: #F3EFE4;
  display: grid; grid-template-columns: 1fr auto; align-items: center; padding: 0 80px; box-sizing: border-box; font-family: In; }}
.brand {{ position: absolute; top: 56px; left: 80px; display: flex; align-items: center; gap: 14px; font: 700 34px Messiri; }}
.brand svg {{ width: 48px; height: 48px; }}
h1 {{ font: 600 {84 if len(big) < 16 else 68}px/1.1 Messiri; margin: 40px 0 14px; max-width: 640px; }}
.line {{ font-size: 28px; color: #A9B8B1; }}
.bn {{ font: 30px Bn; margin-top: 14px; }}
.ar {{ font: {150 if len(ar) < 8 else 110}px/1.3 AmiriQ; color: #D9B45F; direction: rtl; }}
.foot {{ position: absolute; bottom: 52px; left: 80px; font-size: 22px; color: #A9B8B1; letter-spacing: .04em; }}
</style>
<div class="brand"><svg viewBox="0 0 100 100">{MARK_PATHS}</svg>Insat</div>
<div><h1>{html.escape(big)}</h1><div class="line">{html.escape(line)}</div><div class="bn">{bn}</div></div>
<div class="ar">{ar or f'<svg width="300" height="300" viewBox="0 0 100 100">{MARK_PATHS}</svg>'}</div>
<div class="foot">{SITE_URL.split("://")[1]} · {foot}</div>"""


def render_images(surahs, out: Path, work: Path):
    work.mkdir(parents=True, exist_ok=True)
    (out / "og").mkdir(parents=True, exist_ok=True)
    jobs = [("home", og_html("Hear a recitation. Know the ayah.", "", "Free for Android and iPhone · no ads", "যেকোনো তিলাওয়াত শুনে আয়াত চিনুন", "Find any ayah by listening"), (1200, 630)),
            ("ayatul-kursi", og_html("Ayatul Kursi", "آية الكرسي", "Al-Baqarah 2:255 · The Verse of the Throne", "আয়াতুল কুরসি"), (1200, 630))]
    for s in surahs:
        jobs.append((f'surah-{s["n"]}', og_html(f'Surah {s["en"]}', s["ar"], f'{s["n"]} · {s["meaning"]} · {s["count"]} ayahs', f'সূরা {s["bn"]}'), (1200, 630)))
    icon = f"""<!doctype html><style>html,body{{margin:0;width:180px;height:180px;background:#0A1411;display:grid;place-items:center}}</style><svg width="130" height="130" viewBox="0 0 100 100">{MARK_PATHS}</svg>"""
    jobs.append(("apple-touch-icon", icon, (180, 180)))

    def shot(job):
        name, doc, (w, h) = job
        src = work / f"{name}.html"
        src.write_text(doc, encoding="utf-8")
        target = out / ("apple-touch-icon.png" if name == "apple-touch-icon" else f"og/{name}.png")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        f"--window-size={w},{h}", "--allow-file-access-from-files", "--virtual-time-budget=3000",
                        f"--screenshot={target}", src.as_uri()], check=True, capture_output=True, timeout=60)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(shot, jobs))
    print(f"rendered {len(jobs)} images")


# ---- for AI search and indexing ---------------------------------------------------------
def llms_txt(surahs) -> str:
    lines = [
        "# Insat",
        "",
        "> Insat is a free app for Android and iPhone that names the surah and ayah of the Quran being recited, "
        "in a Reel, a Short, a mosque or on TV, and follows the recitation. No ads, no subscription. "
        "This site also has every surah of the Quran in Arabic with English and Bangla translations.",
        "",
        "Key facts:",
        "- Platforms: Android 10+ and iOS 16.1+",
        "- Price: free; no ads, no subscription, no in-app purchases",
        "- Android hears sound from other apps (Reels, Shorts) and the microphone; iPhone uses the microphone",
        "- Recognition runs on the phone; audio is never recorded or uploaded; works offline",
        f"- Accuracy (tested {ACCURACY_TESTED.isoformat()}, 150 short clips from 7 professional reciters): "
        "named the right ayah in 131/150 (87%) clean and 129/150 (86%) with Reel-like noise; 0 wrong ayahs named",
        "- Interface languages: English, Bangla, Arabic",
        "- Translations: Saheeh International (English), Muhiuddin Khan (Bangla)",
        f"- Contact: {CONTACT_EMAIL}",
        "",
        "## The app",
        f"- [Insat home]({SITE_URL}/): what the app does, how it listens, FAQ",
        f"- [Privacy policy]({SITE_URL}/privacy): what the app sends (usage and error reports to Firebase) and what stays on the phone",
        "",
        "## The Quran",
        f"- [All 114 surahs]({SITE_URL}/surah/): list with names in English, Arabic and Bangla",
        f"- [Ayatul Kursi]({SITE_URL}/ayatul-kursi): Al-Baqarah 2:255 in Arabic, English and Bangla",
    ]
    for s in surahs:
        lines.append(f'- [Surah {s["en"]}]({absolute("surah/" + s["slug"])}): surah {s["n"]}, {s["ar"]}, '
                     f'"{s["meaning"]}", {s["count"]} ayahs, {s["type"]}')
    lines += ["", "## Sources",
              "- Quran text: Tanzil Project (https://tanzil.net), CC BY 3.0",
              "- Translations: Saheeh International (English), Muhiuddin Khan (Bangla), via Tanzil"]
    return "\n".join(lines) + "\n"


def ping_indexnow(urls):
    import urllib.request
    host = urlparse(SITE_URL).netloc
    body = json.dumps({"host": host, "key": INDEXNOW_KEY, "keyLocation": f"{SITE_URL}/{INDEXNOW_KEY}.txt",
                       "urlList": urls}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"IndexNow: {r.status} for {len(urls)} URLs")
    except Exception as ex:
        print(f"IndexNow failed: {ex}")


# ---- main -------------------------------------------------------------------------------
def main():
    surahs = load()
    pages = [home_page(surahs), privacy_page(), index_page(surahs), ayatul_kursi_page(surahs)]
    for i, s in enumerate(surahs):
        pages.append(surah_page(s, surahs[i - 1] if i else None, surahs[i + 1] if i < 113 else None))

    for mode in ("dist", "preview"):
        out = HERE / mode
        keep = out / "og"
        saved = None
        if mode == "dist" and keep.exists():  # keep rendered images between builds
            saved = HERE / ".og-keep"
            shutil.rmtree(saved, ignore_errors=True)
            shutil.move(str(keep), saved)
            icon = out / "apple-touch-icon.png"
            if icon.exists():
                shutil.move(str(icon), saved / "apple-touch-icon.png")
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        if saved:
            if (saved / "apple-touch-icon.png").exists():
                shutil.move(str(saved / "apple-touch-icon.png"), out / "apple-touch-icon.png")
            shutil.move(str(saved), keep)
        for page in pages:
            path = out / f'{page["key"]}.html'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(render(page, mode), encoding="utf-8")
        (out / "favicon.svg").write_text(FAVICON, encoding="utf-8")

    dist = HERE / "dist"
    today = date.today().isoformat()
    urls = [absolute(p["key"]) for p in pages]
    (dist / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n" for u in urls)
        + "</urlset>\n", encoding="utf-8")
    (dist / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    (dist / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY, encoding="utf-8")
    (dist / "llms.txt").write_text(llms_txt(surahs), encoding="utf-8")
    (dist / "vercel.json").write_text(json.dumps({"cleanUrls": True, "trailingSlash": False}, indent=2) + "\n")
    (dist / ".nojekyll").write_text("")
    if CUSTOM_DOMAIN:
        (dist / "CNAME").write_text(CUSTOM_DOMAIN + "\n")

    if "--og" in sys.argv or not (dist / "og/home.png").exists():
        if Path(CHROME).exists():
            render_images(surahs, dist, HERE / ".og-src")
        else:
            print("Chrome not found: social preview images not rendered")
    print(f"built {len(pages)} pages into dist/ and preview/")
    if "--ping" in sys.argv:
        ping_indexnow(urls)


if __name__ == "__main__":
    main()
