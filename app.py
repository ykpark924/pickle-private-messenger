import base64
import io
import json
import os
import re
import sqlite3
import time
import uuid
import zipfile
import zlib
from pathlib import Path

from flask import Flask, Response, jsonify, request

app = Flask(__name__)

DATA_DIR = os.environ.get("DATA_DIR", ".")
DB_PATH = os.path.join(DATA_DIR, "messenger.db")

# --- 미니룸 설정 -----------------------------------------------------------
# 지금은 용쟁호투 5-4 감옥 타일맵만 임시 테마로 쓴다. (명상의 방 테마는 준비 중)
THEME_ID = "prison-5-4"
THEME_LABEL = "임시 테마 · 용쟁호투 5-4 감옥"
THEME_IDS = (THEME_ID,)

# 화면이 새 버전을 알아채는 데 쓰는 버전 문자열. 페이지를 고쳐 배포할 때마다 올린다.
APP_VERSION = "2026.12.15-r22"

# --- 대화방 배경 (내 화면에만 보이는 개인 설정) -----------------------------
# 배경은 사람마다 따로다. 방을 같이 쓰는 다른 사람의 화면은 그대로 두고, 내 화면만 바뀐다.
# 저장 자리는 두 가지다.  scope_key = 방 id → '이 방만',  scope_key = "*" → '전체 방 기본값'.
# 찾는 순서: 그 방에 직접 정한 값 → 전체 방 기본값 → (없으면) 앱 기본 감옥 맵.
BG_ALL = "*"
BG_KINDS = ("preset", "photo", "none")
BG_PRESET_IDS = ("paper", "sky", "dusk", "night", "mint", "graphite")
BG_DIM_MAX = 80
# 사진은 브라우저에서 줄여 보내지만, 서버에서도 한 번 더 막는다.
# (플랫폼은 요청 본문도 192KB까지만 받으므로 base64로 부풀어도 그 안에 들어와야 한다)
BG_MAX_BYTES = 150 * 1024
BG_MIMES = ("image/jpeg", "image/png", "image/webp")

# --- 단체방 (최대 8명) ------------------------------------------------------
# 1:1 방(max_members 2)은 예전 그대로 두고, 새 단체방만 8명까지 들어온다.
GROUP_MAX = 8
# 단체방에 들어온 사람이 서는 자리 (index.html의 GROUP_SPOTS와 같은 값).
# 방 안(걸을 수 있는 구역) 안쪽에서 서로 겹치지 않게 8곳을 나눠 둔다.
GROUP_SPOTS = [
    {"x": 0.50, "y": 0.90},
    {"x": 0.24, "y": 0.87},
    {"x": 0.76, "y": 0.87},
    {"x": 0.34, "y": 0.44},
    {"x": 0.62, "y": 0.44},
    {"x": 0.30, "y": 0.26},
    {"x": 0.66, "y": 0.26},
    {"x": 0.62, "y": 0.64},
]

# --- 하단 고정 링크 ---------------------------------------------------------
# 메인 화면 맨 아래(입력줄 아래)에 늘 보이는 링크. 만든 사람(owner)이 앱 안에서 문구·주소를
# 바꾸고, 바뀐 값은 app_meta 에 남아 함께 쓰는 사람과 보기 전용 화면에도 그대로 보인다.
# 자체 빌드(.zip)를 만들 때는 이 값이 상자 안 페이지·서버 코드에 함께 구워진다.
FOOTER_META_KEY = "footer_link_json"
FOOTER_LABEL_MAX = 80
FOOTER_URL_MAX = 300
FOOTER_URL_RE = re.compile(r"^https://[^\s<>\"']+$")
# 자체 빌드 상자의 기본값. api/bundle 이 배포 시점의 설정값으로 이 줄을 바꿔 넣는다.
DEFAULT_FOOTER_LINK = {"label": "🎮 원심무형이 만든 용호유희도 플레이 해보기", "url": "https://the-way-of-big-fury-prototype.driedgoat8.chatgpt.site/"}  # @footer-link

AVATAR_SIZES = (12, 16)
PALETTE_MAX = 16
AVATAR_MAX_LEN = 16384

# 메시지에 얹는 표정. 아바타 우상단 배지로 보인다. None 이면 이모션 없음.
EMOTIONS = ("happy", "sad", "angry", "surprised", "love")

# --- 하단 개발자 앱 목록 (공용 모듈) ----------------------------------------
# 목록은 mini-apps/_shared/dev_app_list.json 한 곳에만 두고, tools/sync_dev_app_list.py 가
# 각 앱 폴더에 dev_app_list.py 로 내려 준다. 이 앱은 그 모듈을 기본값으로 쓰고,
# 📎 앱 카드 시트의 '빠른 선택'도 이 목록에서 주소를 가져온다.
# 목록을 바꾸려면 json 을 고치고 --sync 를 돌린 뒤 다시 배포한다.
try:
    from dev_app_list import DEFAULT_DEV_APPS as _DEV_MODULE_APPS
except Exception:  # noqa: BLE001  (모듈이 아직 없는 폴더에서도 그대로 돈다)
    _DEV_MODULE_APPS = [
        {"id": "game-yongho-yuhui", "label": "🎮 용호유희",
         "url": "https://the-way-of-big-fury-prototype.driedgoat8.chatgpt.site/",
         "kind": "game", "order": 1},
        {"id": "mini-app-messenger", "label": "💬 전용 메신저",
         "url": "pickle://mini-app?id=fa4b343f-bd39-4d6a-9f53-b5af814faa72",
         "kind": "mini-app", "order": 2},
        {"id": "mini-app-travel-planner", "label": "✈️ 여행 계획 및 비용",
         "url": "pickle://mini-app?id=cb5ad903-4dd3-49af-a761-adb469ee206b",
         "kind": "mini-app", "order": 3},
    ]

DEV_APPS = [dict(x) for x in _DEV_MODULE_APPS]

# --- 앱 카드 (게임·여행·기획을 대화방에 카드 한 장으로 붙인다) -----------------
# 카드는 messages.card_json 에 JSON 문자열로 남는다. 글(text)만 있던 예전 메시지는
# card_json 이 빈 문자열이라 그대로 글 메시지로 보인다.
CARD_CATEGORIES = ("game", "travel", "plan")
CARD_META = {
    "game": {"badge": "🎮 게임", "action": "게임 열기"},
    "travel": {"badge": "✈️ 여행", "action": "계획 열기"},
    "plan": {"badge": "📝 기획", "action": "기획안 열기"},
}
CARD_TITLE_MAX = 60
CARD_SUMMARY_MAX = 240
CARD_LABEL_MAX = 20
CARD_JSON_MAX = 1200
CARD_CODE_RE = re.compile(r"^[A-Z0-9]{6}$")
# 카드가 여는 주소는 https:// 와 pickle://mini-app?id=… 두 가지만 허용한다 (XSS·외부 이동 차단).
CARD_URL_RE = re.compile(
    r"^(https://[^\s<>\"']{1,280}|pickle://mini-app\?id=[0-9a-fA-F-]{8,64})$"
)
# 📎 시트의 '빠른 선택' 기본값. dev_app_list 에 같은 id 가 있으면 그쪽 주소를 먼저 쓴다.
CARD_PRESET_FALLBACK = {
    "game": [
        {"id": "game-yongho-yuhui", "title": "용호유희",
         "url": "https://the-way-of-big-fury-prototype.driedgoat8.chatgpt.site/"},
        {"id": "mini-app-arcade", "title": "게임 공유 플랫폼",
         "url": "pickle://mini-app?id=d69b7610-8dbd-4e99-a4c8-443155802c20"},
    ],
    "travel": [
        {"id": "mini-app-travel-planner", "title": "여행 계획 및 비용",
         "url": "pickle://mini-app?id=cb5ad903-4dd3-49af-a761-adb469ee206b"},
    ],
    "plan": [
        {"id": "mini-app-plan-studio", "title": "기획안 정리소",
         "url": "pickle://mini-app?id=ff4c020e-8b98-4077-a961-9170ee1b75e4"},
    ],
}

PROP_TYPES = ("gate", "torch", "bench", "scroll", "crate", "straw", "bucket")
PROP_LIMIT = 40

# --- 방 코드(초대 코드) ----------------------------------------------------
# 0/O, 1/I 처럼 헷갈리는 글자를 뺀 32자. 6자리면 10억 가지가 넘는다.
INVITE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_LEN = 6
DEFAULT_ROOM_LABEL = "내 대화방"

DEFAULT_PROPS = [
    {"type": "torch", "x": 0.24, "y": 0.735, "s": 1, "f": 0},
    {"type": "bench", "x": 0.62, "y": 0.86, "s": 1, "f": 0},
    {"type": "straw", "x": 0.34, "y": 0.83, "s": 1, "f": 0},
    {"type": "crate", "x": 0.46, "y": 0.905, "s": 1, "f": 1},
    {"type": "scroll", "x": 0.73, "y": 0.8, "s": 1, "f": 0},
]

HEX6 = re.compile(r"^#[0-9a-fA-F]{6}$")

def now_ms():
    return int(time.time() * 1000)

def clamp01(v):
    if v < 0.0:
        return 0.0
    if v > 1.0:
        return 1.0
    return v

def default_props_json():
    return json.dumps(DEFAULT_PROPS, separators=(",", ":"), ensure_ascii=False)

def clean_card(raw):
    """앱 카드 한 장을 저장해도 되는 모양으로 다듬는다. 쓸 수 없으면 None.

    제목과 분류는 반드시 있어야 하고, 주소는 https:// · pickle://mini-app 두 가지만 남긴다.
    공유 코드는 6자리 영문·숫자만, 없으면 빈 값이다.
    """
    if not isinstance(raw, dict):
        return None
    category = str(raw.get("category") or "").strip().lower()
    if category not in CARD_CATEGORIES:
        return None
    title = re.sub(r"\s+", " ", str(raw.get("title") or "")).strip()[:CARD_TITLE_MAX]
    if not title:
        return None
    summary = re.sub(r"[ \t]+\n", "\n", str(raw.get("summary") or "")).strip()
    summary = summary[:CARD_SUMMARY_MAX]
    code = str(raw.get("code") or "").strip().upper().replace(" ", "")
    if not CARD_CODE_RE.match(code):
        code = ""
    label = re.sub(r"\s+", " ", str(raw.get("action_label") or "")).strip()[:CARD_LABEL_MAX]
    if not label:
        label = CARD_META[category]["action"]
    url = str(raw.get("action_url") or "").strip()
    if not CARD_URL_RE.match(url):
        url = ""
    card = {
        "category": category,
        "title": title,
        "summary": summary,
        "code": code,
        "action_label": label,
        "action_url": url,
    }
    if len(json.dumps(card, ensure_ascii=False)) > CARD_JSON_MAX:
        card["summary"] = card["summary"][:80]
    return card

def card_presets():
    """📎 카드 시트의 빠른 선택 목록. 주소는 공용 목록(dev_app_list)을 먼저 본다."""
    by_id = {}
    for item in DEV_APPS:
        if isinstance(item, dict) and item.get("id"):
            by_id[str(item["id"])] = item
    out = {}
    for cat in CARD_CATEGORIES:
        rows = []
        for base in CARD_PRESET_FALLBACK.get(cat, []):
            hit = by_id.get(base["id"]) or {}
            label = str(hit.get("label") or "").strip()
            # 공용 목록의 이름표에서 앞의 그림(🎮 등)만 떼어 카드 제목으로 쓴다
            title = re.sub(r"^[^0-9A-Za-z가-힣]+", "", label).strip()[:CARD_TITLE_MAX]
            url = str(hit.get("url") or "").strip()
            if not CARD_URL_RE.match(url):
                url = base["url"]
            rows.append({
                "id": base["id"],
                "title": (title or base["title"])[:CARD_TITLE_MAX],
                "url": url,
                "badge": CARD_META[cat]["badge"],
                "action_label": CARD_META[cat]["action"],
            })
        out[cat] = rows
    return out

def ensure_column(conn, table, column, decl):
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(%s)" % table).fetchall()]
    if column in cols:
        return
    try:
        conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, decl))
    except sqlite3.OperationalError:
        pass

def get_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS rooms (
            room_id TEXT PRIMARY KEY,
            label TEXT NOT NULL DEFAULT '',
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_prefs (
            user_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id TEXT NOT NULL,
            sender_id TEXT NOT NULL,
            sender_role TEXT NOT NULL,
            sender_name TEXT NOT NULL,
            text TEXT NOT NULL,
            client_msg_id TEXT UNIQUE,
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_room_id ON messages(room_id, id)"
    )
    # --- 함께 쓰는 사람 수 (방장만 본다) ---------------------------------
    # 정상 호출(owner·member)이 올 때마다 사람별로 한 줄씩 남긴다. 익명(viewer)은 넣지 않는다.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_visitors (
            user_id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL DEFAULT '',
            first_seen REAL NOT NULL DEFAULT 0,
            last_seen REAL NOT NULL DEFAULT 0
        )
        """
    )
    # --- 미니룸(방 꾸미기) 저장 -------------------------------------------
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS room_spaces (
            room_id TEXT PRIMARY KEY,
            theme_id TEXT NOT NULL DEFAULT 'prison-5-4',
            room_title TEXT NOT NULL DEFAULT '',
            notice TEXT NOT NULL DEFAULT '',
            props_json TEXT NOT NULL DEFAULT '[]',
            updated_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS room_avatars (
            room_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            x REAL NOT NULL DEFAULT 0.5,
            y REAL NOT NULL DEFAULT 0.86,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (room_id, user_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_meta (
            k TEXT PRIMARY KEY,
            v TEXT NOT NULL DEFAULT ''
        )
        """
    )
    # --- 안 읽은 대화 표시: 사람마다 방별로 마지막으로 읽은 메시지 id ----------
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS room_reads (
            user_id TEXT NOT NULL,
            room_id TEXT NOT NULL,
            last_read_msg_id INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, room_id)
        )
        """
    )
    ensure_column(conn, "user_prefs", "avatar_data", "TEXT NOT NULL DEFAULT ''")
    ensure_column(conn, "user_prefs", "updated_at", "INTEGER NOT NULL DEFAULT 0")
    # 대화를 보낸 시점의 두 사람 위치(말풍선·아바타 위치 복원용). 기존 행은 빈 문자열로 남는다.
    ensure_column(conn, "messages", "positions_json", "TEXT NOT NULL DEFAULT ''")
    # 누가 보냈는지 user_id로도 남긴다. 기존 행은 빈 값이므로 아래에서 sender_id로 한 번 채운다.
    ensure_column(conn, "messages", "sender_user_id", "TEXT NOT NULL DEFAULT ''")
    # 메시지에 얹은 표정(happy/sad/angry/surprised/love). 기존 행은 NULL(이모션 없음).
    ensure_column(conn, "messages", "emotion", "TEXT")
    # 앱 카드(🎮·✈️·📝) 한 장을 담는 칸. 기존 글 메시지는 ''(빈 문자열)이라 그대로 글이다.
    ensure_column(conn, "messages", "card_json", "TEXT NOT NULL DEFAULT ''")

    # --- 방 코드 확장 (기존 방은 host_user_id = '' 로 남아 예전 그대로 동작) ---
    ensure_column(conn, "rooms", "host_user_id", "TEXT NOT NULL DEFAULT ''")
    ensure_column(conn, "rooms", "guest_user_id", "TEXT NOT NULL DEFAULT ''")
    ensure_column(conn, "rooms", "invite_code", "TEXT NOT NULL DEFAULT ''")
    # 단체방 정원. 기존 방은 2(1:1)로 남아 예전 그대로 동작한다.
    ensure_column(conn, "rooms", "max_members", "INTEGER NOT NULL DEFAULT 2")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_rooms_invite_code ON rooms(invite_code)"
    )

    # --- 단체방 구성원 (1:1 방도 방장·참여자를 여기에 함께 남긴다) -------------
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS room_members (
            room_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'member',
            joined_at INTEGER NOT NULL,
            PRIMARY KEY (room_id, user_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_room_members_room ON room_members(room_id, joined_at)"
    )
    # --- 나간 사람의 추억 보관함 ------------------------------------------------
    # 단체방에서 나간 사람은 그 방에 다시 말을 보낼 수 없지만, 나가기 전까지의 대화는
    # 읽기 전용으로 다시 볼 수 있다. left_at_msg_id 가 '떠난 순간의 마지막 메시지'다.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS room_left_archives (
            room_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            left_at_msg_id INTEGER NOT NULL DEFAULT 0,
            left_at INTEGER NOT NULL DEFAULT 0,
            label TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (room_id, user_id)
        )
        """
    )
    # 한 번만: 이미 있는 코드 방(방장·참여자)을 구성원 표에 채워 둔다.
    if meta_value(conn, "migr_room_members") != "1":
        try:
            for r in conn.execute(
                "SELECT room_id, host_user_id, guest_user_id, updated_at FROM rooms"
            ).fetchall():
                host = r["host_user_id"] or ""
                if not host:
                    continue
                joined = int(r["updated_at"] or 0)
                conn.execute(
                    "INSERT OR IGNORE INTO room_members (room_id, user_id, role, joined_at) "
                    "VALUES (?, ?, 'host', ?)",
                    (r["room_id"], host, joined),
                )
                guest = r["guest_user_id"] or ""
                if guest:
                    conn.execute(
                        "INSERT OR IGNORE INTO room_members (room_id, user_id, role, joined_at) "
                        "VALUES (?, ?, 'guest', ?)",
                        (r["room_id"], guest, joined),
                    )
            conn.execute(
                "INSERT INTO app_meta (k, v) VALUES ('migr_room_members', '1') "
                "ON CONFLICT(k) DO UPDATE SET v = excluded.v"
            )
        except sqlite3.OperationalError:
            pass

    # 한 번만: 예전 메시지의 sender_user_id를 sender_id 값으로 채운다.
    if meta_value(conn, "migr_sender_uid") != "1":
        try:
            conn.execute(
                "UPDATE messages SET sender_user_id = sender_id "
                "WHERE COALESCE(sender_user_id, '') = '' AND COALESCE(sender_id, '') != ''"
            )
            conn.execute(
                "INSERT INTO app_meta (k, v) VALUES ('migr_sender_uid', '1') "
                "ON CONFLICT(k) DO UPDATE SET v = excluded.v"
            )
        except sqlite3.OperationalError:
            pass

    # --- 대화방 배경 (사람별·방별 개인 설정) ----------------------------------
    # 사진은 BLOB 으로 여기에 두고, 화면에는 /api/room/background/image 로 따로 내려 준다.
    # (상태 응답에 사진을 실으면 192KB 한도를 넘겨 응답 전체가 버려진다)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_backgrounds (
            user_id TEXT NOT NULL,
            scope_key TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'none',
            preset TEXT NOT NULL DEFAULT '',
            dim INTEGER NOT NULL DEFAULT 0,
            img BLOB,
            img_mime TEXT NOT NULL DEFAULT '',
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (user_id, scope_key)
        )
        """
    )

    # 한 번만: 이미 쌓인 대화는 '읽은 상태'로 시작한다.
    # (이 기능이 없던 때의 대화 19건이 갑자기 전부 안 읽음으로 뜨지 않도록)
    if meta_value(conn, "migr_room_reads") != "1":
        try:
            seed_room_reads(conn)
        except sqlite3.OperationalError:
            pass
    conn.commit()
    return conn

def get_caller():
    """요청한 사람과 역할.

    신원은 앱이 페이지 fetch 에 붙여 주는 X-User / X-User-Role 두 헤더로만 정한다.
    헤더가 없는 호출(보기 전용 링크, 앱 밖에서 부른 api/load 등)은 **신원 없는 viewer**다.
    예전에는 헤더가 없으면 곧바로 방장(local-owner)으로 승격시켰는데, 그 길로
    방장 신원이 비어 있던 예전 방의 대화가 그대로 열렸다. 이제 그 길은 닫혀 있다.
    (로컬 시험에서만 MESSENGER_TEST_OWNER=1 을 켜면 예전처럼 방장으로 본다.)
    """
    user_id = (request.headers.get("X-User") or "").strip()
    role = (request.headers.get("X-User-Role") or "").strip().lower()
    if role not in ("owner", "member"):
        role = "viewer"
    if not user_id:
        if os.environ.get("MESSENGER_TEST_OWNER") == "1" and role == "owner":
            return "local-owner", "owner"
        return "", "viewer"
    return user_id, role

# --- 함께 쓰는 사람 수 (방장만 본다) -----------------------------------------
def record_visitor(conn, user_id, role, name=""):
    """정상 호출(owner·member)을 사람별 한 줄로 남긴다. 익명(viewer)은 기록하지 않는다."""
    user_id = (user_id or "").strip()
    if not user_id or role not in ("owner", "member"):
        return
    now = time.time()
    try:
        conn.execute(
            """
            INSERT INTO app_visitors (user_id, name, role, first_seen, last_seen)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                last_seen = excluded.last_seen,
                role = CASE WHEN app_visitors.role = 'owner' THEN 'owner' ELSE excluded.role END,
                name = CASE WHEN excluded.name != '' THEN excluded.name ELSE app_visitors.name END
            """,
            (user_id, (name or "").strip()[:24], role, now, now),
        )
        conn.commit()
    except sqlite3.OperationalError:
        pass

def owner_stats(conn):
    """방장 화면에만 내려 줄 사용자 수. total_users = 본인 포함, member_users = 본인 외."""
    rows = conn.execute("SELECT user_id, role FROM app_visitors").fetchall()
    owner_id = legacy_owner_id(conn)
    members = 0
    for r in rows:
        if (r["role"] or "") == "owner" or (owner_id and r["user_id"] == owner_id):
            continue
        members += 1
    return {"total_users": len(rows), "member_users": members}

def seed_app_visitors(conn):
    """처음 한 번: 이미 이 앱을 쓰던 사람(방 참여자·이름표)을 사용자 수에 채워 둔다.

    app_visitors 는 이번 버전부터 쌓이므로, 그 전에 들어와 있던 사람을 더하지 않으면
    방장 화면의 숫자가 1명으로 시작한다. 방장 신원을 아는 시점(owner 호출)에만 돌린다.
    """
    if meta_value(conn, "migr_app_visitors") == "1":
        return
    owner_id = legacy_owner_id(conn)
    if not owner_id:
        return
    people = {}

    def add(uid, name=""):
        uid = (uid or "").strip()
        if not uid or uid in ("local-owner", "anonymous"):
            return
        if name and not people.get(uid):
            people[uid] = (name or "").strip()[:24]
        else:
            people.setdefault(uid, "")

    for r in conn.execute("SELECT user_id, display_name FROM user_prefs").fetchall():
        add(r["user_id"], r["display_name"] or "")
    for r in conn.execute(
        "SELECT room_id, host_user_id, guest_user_id FROM rooms"
    ).fetchall():
        host = r["host_user_id"] or ""
        add(host)
        add(r["guest_user_id"] or "")
        # 예전 방은 room_id 가 곲 초대받은 사람의 user_id 다
        if not host:
            add(r["room_id"])
    for r in conn.execute("SELECT user_id FROM room_members").fetchall():
        add(r["user_id"])

    now = time.time()
    for uid, name in people.items():
        role = "owner" if uid == owner_id else "member"
        try:
            conn.execute(
                """
                INSERT INTO app_visitors (user_id, name, role, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO NOTHING
                """,
                (uid, name, role, now, now),
            )
        except sqlite3.OperationalError:
            pass
    try:
        conn.execute(
            "INSERT INTO app_meta (k, v) VALUES ('migr_app_visitors', '1') "
            "ON CONFLICT(k) DO UPDATE SET v = excluded.v"
        )
        conn.commit()
    except sqlite3.OperationalError:
        pass

@app.before_request
def _touch_app_visitor():
    """이 앱을 여는 정상 호출마다 그 사람을 사용자 수에 남긴다 (익명은 빠진다)."""
    if not request.path.startswith("/api/"):
        return None
    user_id, role = get_caller()
    if not user_id or role not in ("owner", "member"):
        return None
    try:
        conn = get_db()
        try:
            record_visitor(conn, user_id, role)
        finally:
            conn.close()
    except Exception:  # noqa: BLE001  (사용자 수 기록 때문에 요청을 막지 않는다)
        pass
    return None

# --- 아바타(표준 12x12 픽셀 그리드) 검증 -----------------------------------
def normalize_avatar(raw):
    """빈 문자열이면 아바타 없음. 아니면 압축 JSON 문자열로 정규화해 돌려준다."""
    if raw is None:
        raise ValueError("아바타 데이터가 없습니다.")
    if not isinstance(raw, str):
        raise ValueError("아바타 형식이 올바르지 않습니다.")
    raw = raw.strip()
    if raw == "":
        return ""
    if len(raw) > AVATAR_MAX_LEN:
        raise ValueError("아바타가 너무 큽니다. (16KB 이하)")
    try:
        obj = json.loads(raw)
    except Exception:
        raise ValueError("아바타 데이터를 읽을 수 없습니다.")
    if not isinstance(obj, dict):
        raise ValueError("아바타 형식이 올바르지 않습니다.")
    try:
        size = int(obj.get("s") or 12)
    except Exception:
        raise ValueError("아바타 크기가 올바르지 않습니다.")
    if size not in AVATAR_SIZES:
        raise ValueError("아바타는 12x12 또는 16x16 규격이어야 합니다.")

    raw_pal = obj.get("p")
    if not isinstance(raw_pal, list) or len(raw_pal) > PALETTE_MAX:
        raise ValueError("색상 팔레트가 올바르지 않습니다.")
    palette = []
    for color in raw_pal:
        if color is None:
            palette.append(None)
        elif isinstance(color, str) and HEX6.match(color):
            palette.append(color.lower())
        else:
            raise ValueError("색상 값이 올바르지 않습니다.")

    raw_grid = obj.get("g")
    if not isinstance(raw_grid, list) or len(raw_grid) != size:
        raise ValueError("아바타 격자 크기가 올바르지 않습니다.")
    rows = []
    for row in raw_grid:
        if not isinstance(row, str) or len(row) != size:
            raise ValueError("아바타 격자 크기가 올바르지 않습니다.")
        for ch in row:
            if ch not in "0123456789abcdef":
                raise ValueError("도트 값을 읽을 수 없습니다.")
            if ch != "0" and int(ch, 16) >= len(palette):
                raise ValueError("팔레트에 없는 색상을 쓰고 있습니다.")
        rows.append(row.lower())

    return json.dumps(
        {"v": 1, "s": size, "p": palette, "g": rows},
        separators=(",", ":"),
        ensure_ascii=False,
    )

def normalize_props(raw):
    if not isinstance(raw, list):
        raise ValueError("소품 목록이 올바르지 않습니다.")
    if len(raw) > PROP_LIMIT:
        raise ValueError("소품은 %d개까지 놓을 수 있습니다." % PROP_LIMIT)
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        ptype = item.get("type")
        if ptype not in PROP_TYPES:
            continue
        try:
            x = clamp01(float(item.get("x")))
            y = clamp01(float(item.get("y")))
        except (TypeError, ValueError):
            continue
        try:
            scale = float(item.get("s") or 1)
        except (TypeError, ValueError):
            scale = 1.0
        scale = min(2.0, max(0.6, scale))
        flip = 1 if item.get("f") else 0
        out.append(
            {
                "type": ptype,
                "x": round(x, 4),
                "y": round(y, 4),
                "s": round(scale, 2),
                "f": flip,
            }
        )
    return json.dumps(out, separators=(",", ":"), ensure_ascii=False)

def ensure_space(conn, space_key, now):
    row = conn.execute(
        "SELECT room_id, theme_id, room_title, notice, props_json, updated_at FROM room_spaces WHERE room_id = ?",
        (space_key,),
    ).fetchone()
    if row is not None:
        return row
    conn.execute(
        """
        INSERT OR IGNORE INTO room_spaces (room_id, theme_id, room_title, notice, props_json, updated_at)
        VALUES (?, ?, '', '', ?, ?)
        """,
        (space_key, THEME_ID, default_props_json(), now),
    )
    conn.commit()
    return conn.execute(
        "SELECT room_id, theme_id, room_title, notice, props_json, updated_at FROM room_spaces WHERE room_id = ?",
        (space_key,),
    ).fetchone()

def space_payload(row):
    props = []
    if row is not None:
        try:
            loaded = json.loads(row["props_json"] or "[]")
            if isinstance(loaded, list):
                props = loaded
        except Exception:
            props = []
    theme_id = (row["theme_id"] if row is not None else THEME_ID) or THEME_ID
    if theme_id not in THEME_IDS:
        theme_id = THEME_ID
    return {
        "theme_id": theme_id,
        "theme_label": THEME_LABEL,
        "room_title": ((row["room_title"] if row is not None else "") or ""),
        "notice": ((row["notice"] if row is not None else "") or ""),
        "props": props,
        "updated_at": (int(row["updated_at"]) if row is not None else 0),
    }

def remember_owner(conn, user_id, name):
    conn.execute(
        "INSERT INTO app_meta (k, v) VALUES ('owner_user', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v",
        (user_id,),
    )
    if name:
        conn.execute(
            "INSERT INTO app_meta (k, v) VALUES ('owner_name', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v",
            (name,),
        )

def meta_value(conn, key):
    row = conn.execute("SELECT v FROM app_meta WHERE k = ?", (key,)).fetchone()
    return (row["v"] if row else "") or ""

# --- 하단 고정 링크 값 -------------------------------------------------------
def clean_footer_link(raw_label, raw_url):
    """저장할 하단 링크로 다듬는다. 잘못된 값이면 ValueError(한국어 안내)."""
    label = raw_label if isinstance(raw_label, str) else ""
    url = raw_url if isinstance(raw_url, str) else ""
    label = " ".join(label.split())
    url = url.strip()
    if not label:
        raise ValueError("표시 문구를 입력해 주세요.")
    if len(label) > FOOTER_LABEL_MAX:
        raise ValueError("표시 문구는 %d자까지 넣을 수 있어요." % FOOTER_LABEL_MAX)
    if not url:
        raise ValueError("링크 주소를 입력해 주세요.")
    if len(url) > FOOTER_URL_MAX:
        raise ValueError("링크 주소는 %d자까지 넣을 수 있어요." % FOOTER_URL_MAX)
    if not FOOTER_URL_RE.match(url):
        raise ValueError("링크 주소는 https:// 로 시작하는 주소여야 해요.")
    return {"label": label, "url": url}

def footer_link_from_meta(conn):
    """지금 설정된 하단 링크. 저장한 값이 없거나 깨졌으면 기본값을 돌려준다."""
    raw = meta_value(conn, FOOTER_META_KEY)
    if raw:
        try:
            obj = json.loads(raw)
            return clean_footer_link(obj.get("label"), obj.get("url"))
        except Exception:  # noqa: BLE001
            pass
    return dict(DEFAULT_FOOTER_LINK)

def footer_link_for_request():
    """이 요청에 보여 줄 하단 링크 (api/load · api/state 공통)."""
    conn = get_db()
    try:
        return footer_link_from_meta(conn)
    finally:
        conn.close()

# --- 읽음 상태 ---------------------------------------------------------------
def room_participants(conn, row, owner_id):
    """그 방에 있는 사람들의 user_id. 같은 방의 두 사람에게만 읽음 상태를 만든다."""
    if is_group_room(row):
        return group_member_ids(conn, row["room_id"])
    host = row["host_user_id"] or ""
    if host:
        people = [host, row["guest_user_id"] or ""]
    else:
        # 기존 방: room_id가 초대받은 사람, owner_user가 방장
        people = [row["room_id"], owner_id or meta_value(conn, "owner_user")]
    out = []
    for uid in people:
        if uid and uid not in out:
            out.append(uid)
    return out

def seed_room_reads(conn, owner_fallback=""):
    """처음 한 번: 지금 있는 방들의 대화를 이미 읽은 것으로 맞춰 둔다.

    이미 있는 행은 건드리지 않으므로(INSERT OR IGNORE) 몇 번을 돌아도 읽음 위치가
    뒤로 가지 않고, 새로 생기는 방·새로 입장하는 사람은 0(전부 안 읽음)에서 시작한다.
    기존 방의 방장 id를 아직 모르면 표시를 남기지 않고 다음 요청에서 다시 시도한다.
    """
    if meta_value(conn, "migr_room_reads") == "1":
        return
    any_msg = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM messages").fetchone()["m"]
    if int(any_msg or 0) <= 0:
        conn.execute(
            "INSERT INTO app_meta (k, v) VALUES ('migr_room_reads', '1') "
            "ON CONFLICT(k) DO UPDATE SET v = excluded.v"
        )
        conn.commit()
        return

    now = str(now_ms())
    owner_id = meta_value(conn, "owner_user") or (owner_fallback or "")
    complete = True
    for r in conn.execute("SELECT " + ROOM_COLS + " FROM rooms").fetchall():
        if not (r["host_user_id"] or "") and not owner_id:
            complete = False
        last = conn.execute(
            "SELECT COALESCE(MAX(id), 0) AS m FROM messages WHERE room_id = ?",
            (r["room_id"],),
        ).fetchone()["m"]
        for uid in room_participants(conn, r, owner_id):
            conn.execute(
                "INSERT OR IGNORE INTO room_reads (user_id, room_id, last_read_msg_id, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (uid, r["room_id"], int(last or 0), now),
            )
    if complete:
        conn.execute(
            "INSERT INTO app_meta (k, v) VALUES ('migr_room_reads', '1') "
            "ON CONFLICT(k) DO UPDATE SET v = excluded.v"
        )
    conn.commit()

def read_cursor(conn, user_id, room_id):
    """이 사람이 이 방에서 마지막으로 읽은 메시지 id. 없으면 0(전부 안 읽음)."""
    row = conn.execute(
        "SELECT last_read_msg_id FROM room_reads WHERE user_id = ? AND room_id = ?",
        (user_id, room_id),
    ).fetchone()
    return int(row["last_read_msg_id"] or 0) if row is not None else 0

def unread_count(conn, room_id, user_id, cursor=None):
    """내가 아직 안 읽은, 상대가 보낸 말의 수."""
    if cursor is None:
        cursor = read_cursor(conn, user_id, room_id)
    row = conn.execute(
        """
        SELECT COUNT(*) AS c FROM messages
        WHERE room_id = ? AND id > ?
          AND COALESCE(NULLIF(sender_user_id, ''), sender_id, '') != ?
        """,
        (room_id, int(cursor or 0), user_id),
    ).fetchone()
    return int(row["c"] or 0) if row is not None else 0

def store_read(conn, user_id, room_id, msg_id, now):
    """읽음 위치는 뒤로 가지 않는다: 지금 값과 새 값 중 큰 쪽으로 저장."""
    msg_id = max(0, int(msg_id or 0))
    conn.execute(
        """
        INSERT INTO room_reads (user_id, room_id, last_read_msg_id, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, room_id) DO UPDATE SET
            last_read_msg_id = MAX(room_reads.last_read_msg_id, excluded.last_read_msg_id),
            updated_at = excluded.updated_at
        """,
        (user_id, room_id, msg_id, str(now)),
    )
    return read_cursor(conn, user_id, room_id)

# --- 방 종류·권한 -----------------------------------------------------------
# 기존 방: host_user_id == ''  (예전처럼 방 주인(owner) ↔ room_id(초대받은 사람) 1:1)
# 새 방  : host_user_id != ''  (누구나 만든 방, 6자리 코드로 한 사람이 입장)
ROOM_COLS = (
    "room_id, label, created_at, updated_at, host_user_id, guest_user_id, invite_code, max_members"
)

def room_row(conn, room_id):
    if not room_id:
        return None
    return conn.execute(
        "SELECT " + ROOM_COLS + " FROM rooms WHERE room_id = ?", (room_id,)
    ).fetchone()

def is_new_room(row):
    return bool(row is not None and (row["host_user_id"] or ""))

def room_max_members(row):
    """이 방의 정원. 기존 방·1:1 방은 2, 단체방은 최대 8."""
    if row is None:
        return 2
    try:
        raw = row["max_members"]
    except (IndexError, KeyError):
        return 2
    try:
        value = int(raw or 2)
    except (TypeError, ValueError):
        return 2
    return GROUP_MAX if value > 2 else 2

def is_group_room(row):
    return room_max_members(row) > 2

def group_member_rows(conn, room_id):
    return conn.execute(
        "SELECT user_id, role, joined_at FROM room_members WHERE room_id = ? "
        "ORDER BY joined_at ASC, rowid ASC",
        (room_id,),
    ).fetchall()

def group_member_ids(conn, room_id):
    return [r["user_id"] for r in group_member_rows(conn, room_id)]

def is_group_member(conn, room_id, user_id):
    if not user_id:
        return False
    row = conn.execute(
        "SELECT 1 FROM room_members WHERE room_id = ? AND user_id = ? LIMIT 1",
        (room_id, user_id),
    ).fetchone()
    return row is not None

def member_count(conn, row):
    """지금 이 방에 있는 사람 수 (방장 포함)."""
    if row is None:
        return 0
    if is_group_room(row):
        got = conn.execute(
            "SELECT COUNT(*) AS c FROM room_members WHERE room_id = ?", (row["room_id"],)
        ).fetchone()
        count = int(got["c"] or 0) if got is not None else 0
        # 구성원 표가 비어 있는 예전 단체방은 방장 한 사람으로 센다
        return count if count else (1 if (row["host_user_id"] or "") else 0)
    if is_new_room(row):
        return 1 + (1 if (row["guest_user_id"] or "") else 0)
    return 2 if meta_value(conn, "owner_user") else 1

def legacy_owner_id(conn):
    """방장 신원이 rooms 에 비어 있던 예전 방들의 방장 user_id (app_meta.owner_user)."""
    return meta_value(conn, "owner_user")

def is_legacy_owner(conn, caller_id, caller_role):
    """예전 방(host_user_id 가 빈 방)의 방장인가.

    방장 신원(owner_user)이 남아 있으면 그 user_id 만 방장이다. 신원이 아직 없을 때만
    역할(owner)을 인정한다 — 헤더가 없는 호출은 get_caller 가 viewer 라 여기 닿지 않는다.
    """
    if not caller_id:
        return False
    owner_id = legacy_owner_id(conn)
    if owner_id:
        return caller_id == owner_id
    return caller_role == "owner"

def can_access_room(conn, row, caller_id, caller_role):
    """이 사람이 그 방에 들어갈 수 있는가. 남의 방은 절대 열리지 않는다."""
    if row is None or not caller_id:
        return False
    if is_group_room(row):
        if caller_id == (row["host_user_id"] or ""):
            return True
        return is_group_member(conn, row["room_id"], caller_id)
    host = row["host_user_id"] or ""
    if host:
        return caller_id == host or caller_id == (row["guest_user_id"] or "")
    # 예전 방: 손님은 room_id 가 곧 그 사람 id, 방장은 owner_user 의 user_id
    if row["room_id"] == caller_id:
        return True
    return is_legacy_owner(conn, caller_id, caller_role)

def space_key_for(row):
    """새 방은 방장의 개인 공간 위에서 대화한다. 기존 방은 방마다 공간 그대로."""
    if is_new_room(row):
        return "space:" + (row["host_user_id"] or "")
    return row["room_id"]

def pref_of(conn, user_id):
    if not user_id:
        return None
    return conn.execute(
        "SELECT display_name, avatar_data FROM user_prefs WHERE user_id = ?", (user_id,)
    ).fetchone()

def bg_row_of(conn, user_id, scope_key):
    """내 배경 한 줄. 없으면 None."""
    if not user_id or not scope_key:
        return None
    return conn.execute(
        "SELECT user_id, scope_key, kind, preset, dim, img, img_mime, updated_at "
        "FROM user_backgrounds WHERE user_id = ? AND scope_key = ?",
        (user_id, scope_key),
    ).fetchone()

def bg_payload(row, scope_key):
    """화면에 보낼 배경 한 건. 사진 자체는 넣지 않고 '있다/없다'와 바뀐 시각만 준다."""
    if row is None:
        return None
    kind = row["kind"] if row["kind"] in BG_KINDS else "none"
    return {
        "scope": scope_key,
        "kind": kind,
        "preset": row["preset"] if kind == "preset" else "",
        "dim": max(0, min(BG_DIM_MAX, int(row["dim"] or 0))),
        "has_img": bool(row["img"]),
        "ver": int(row["updated_at"] or 0),
    }

def bg_all_map(conn, user_id):
    """내 배경 설정 전체 (방 id → 설정, '*' → 전체 기본값)."""
    if not user_id:
        return {}
    out = {}
    for r in conn.execute(
        "SELECT user_id, scope_key, kind, preset, dim, img, img_mime, updated_at "
        "FROM user_backgrounds WHERE user_id = ?",
        (user_id,),
    ).fetchall():
        out[r["scope_key"]] = bg_payload(r, r["scope_key"])
    return out

def bg_resolved(conn, user_id, room_id):
    """그 방에 지금 적용되는 배경. (그 방 → 전체 기본값 → None = 앱 기본)"""
    room_id = (room_id or "").strip()
    if room_id:
        row = bg_row_of(conn, user_id, room_id)
        if row is not None:
            return bg_payload(row, room_id)
    row = bg_row_of(conn, user_id, BG_ALL)
    if row is not None:
        return bg_payload(row, BG_ALL)
    return None

def bg_visible(row):
    """실제로 화면에 그릴 설정인가. kind=none 은 '이 방은 앱 기본'이라는 표지다."""
    if row is None:
        return None
    if (row["kind"] or "") == "none":
        return None
    return row

def person_pairs(conn, row, caller_id, caller_role):
    """(역할키, user_id) 두 사람. 새 방은 host/guest, 기존 방은 member/owner."""
    host = row["host_user_id"] or ""
    if host:
        return [("host", host), ("guest", row["guest_user_id"] or "")]
    if is_legacy_owner(conn, caller_id, caller_role):
        return [("member", row["room_id"]), ("owner", caller_id)]
    return [("member", caller_id), ("owner", legacy_owner_id(conn))]

def group_people(conn, row, caller_id):
    """단체방 사람 전원의 이름/아바타/위치. 자리를 아직 옮기지 않은 사람은 분산 자리에 선다."""
    room_id = row["room_id"]
    positions = {}
    for r in conn.execute(
        "SELECT user_id, x, y, updated_at FROM room_avatars WHERE room_id = ?", (room_id,)
    ).fetchall():
        positions[r["user_id"]] = r

    people = []
    for idx, mrow in enumerate(group_member_rows(conn, room_id)):
        uid = mrow["user_id"]
        pref = pref_of(conn, uid)
        name = ((pref["display_name"] if pref else "") or "").strip()
        is_me = (uid == caller_id)
        is_host = (mrow["role"] == "host")
        if not name:
            if is_me:
                name = "나"
            elif is_host:
                name = "방장"
            else:
                name = "참여자 %d" % (idx + 1)
        avatar = ((pref["avatar_data"] if pref else "") or "")
        pos = positions.get(uid)
        spot = GROUP_SPOTS[idx % len(GROUP_SPOTS)]
        people.append(
            {
                "role": "host" if is_host else "member",
                "user_id": uid,
                "is_me": is_me,
                "is_host": is_host,
                "name": name[:24],
                "avatar": avatar,
                "x": round(float(pos["x"]), 4) if pos is not None else spot["x"],
                "y": round(float(pos["y"]), 4) if pos is not None else spot["y"],
                "updated_at": int(pos["updated_at"]) if pos is not None else 0,
            }
        )
    return people

def room_people(conn, row, caller_id, caller_role):
    """방 안의 두 사람의 이름/아바타/위치. is_me로 내 캐릭터를 구분한다."""
    if is_group_room(row):
        return group_people(conn, row, caller_id)
    room_id = row["room_id"]
    positions = {}
    for r in conn.execute(
        "SELECT user_id, x, y, updated_at FROM room_avatars WHERE room_id = ?", (room_id,)
    ).fetchall():
        positions[r["user_id"]] = r

    host = row["host_user_id"] or ""
    people = []
    for person_role, uid in person_pairs(conn, row, caller_id, caller_role):
        if not uid:
            continue
        pref = pref_of(conn, uid)
        name = ((pref["display_name"] if pref else "") or "").strip()
        is_me = (uid == caller_id)
        if not name:
            if is_me:
                name = "나"
            elif host:
                name = "방장" if person_role == "host" else "초대받은 사람"
            elif person_role == "member":
                name = "방 주인"
            else:
                name = meta_value(conn, "owner_name") or "초대한 사람"
        avatar = ((pref["avatar_data"] if pref else "") or "")
        pos = positions.get(uid)
        mx, my = DEFAULT_SPOTS.get(person_role, (0.5, 0.86))
        people.append(
            {
                "role": person_role,
                "user_id": uid,
                "is_me": is_me,
                "name": name[:24],
                "avatar": avatar,
                "x": round(float(pos["x"]), 4) if pos is not None else mx,
                "y": round(float(pos["y"]), 4) if pos is not None else my,
                "updated_at": int(pos["updated_at"]) if pos is not None else 0,
            }
        )
    return people

def room_exists(conn, room_id):
    row = conn.execute("SELECT room_id FROM rooms WHERE room_id = ?", (room_id,)).fetchone()
    return row is not None

# 아바타를 한 번도 움직이지 않았을 때의 기본 자리 (index.html과 같은 값)
DEFAULT_SPOTS = {
    "member": (0.64, 0.88),
    "owner": (0.36, 0.84),
    "guest": (0.64, 0.88),
    "host": (0.36, 0.84),
}

def snapshot_positions(conn, row, caller_id, caller_role):
    """메시지를 보낸 시점의 사람들 위치를 저장할 형태로 만든다.

    단체방은 {user_id: {x, y}} 로 전원을 남기고, 1:1 방은 예전처럼
    host/guest(또는 owner/member) 키를 쓴다.
    """
    out = {}
    if is_group_room(row):
        room_id = row["room_id"]
        stored = {}
        for r in conn.execute(
            "SELECT user_id, x, y FROM room_avatars WHERE room_id = ?", (room_id,)
        ).fetchall():
            stored[r["user_id"]] = r
        for idx, uid in enumerate(group_member_ids(conn, room_id)):
            pos = stored.get(uid)
            if pos is not None:
                out[uid] = {"x": round(float(pos["x"]), 4), "y": round(float(pos["y"]), 4)}
            else:
                spot = GROUP_SPOTS[idx % len(GROUP_SPOTS)]
                out[uid] = {"x": spot["x"], "y": spot["y"]}
        return out
    for key, uid in person_pairs(conn, row, caller_id, caller_role):
        if not uid:
            continue
        pos = conn.execute(
            "SELECT x, y FROM room_avatars WHERE room_id = ? AND user_id = ?",
            (row["room_id"], uid),
        ).fetchone()
        if pos is not None:
            out[key] = {"x": round(float(pos["x"]), 4), "y": round(float(pos["y"]), 4)}
        else:
            dx, dy = DEFAULT_SPOTS.get(key, (0.5, 0.86))
            out[key] = {"x": dx, "y": dy}
    return out

def message_payload(row):
    """메시지 한 건을 응답 형태로 바꾼다. positions_json은 positions 객체가 된다."""
    item = dict(row)
    raw = item.pop("positions_json", "") or ""
    positions = None
    if raw:
        try:
            loaded = json.loads(raw)
        except Exception:
            loaded = None
        if isinstance(loaded, dict) and loaded:
            positions = loaded
    item["positions"] = positions
    if not item.get("sender_user_id"):
        item["sender_user_id"] = item.get("sender_id") or ""
    raw_emotion = item.get("emotion")
    item["emotion"] = raw_emotion if raw_emotion in EMOTIONS else None
    # 앱 카드: card_json 이 있으면 카드 객체로 풀어 준다. 없으면 None (예전 글 메시지)
    raw_card = item.pop("card_json", "") or ""
    card = None
    if raw_card:
        try:
            loaded_card = json.loads(raw_card)
        except Exception:  # noqa: BLE001
            loaded_card = None
        if isinstance(loaded_card, dict):
            card = clean_card(loaded_card)
    item["card"] = card
    item["msg_type"] = "app_card" if card else "text"
    item.pop("sender_id", None)
    return item

def room_members_payload(conn, row, caller_id):
    """단체방 구성원 목록 (방 목록·화면이 사람들을 그릴 때 쓴다)."""
    room_id = row["room_id"]
    positions = {}
    for r in conn.execute(
        "SELECT user_id, x, y FROM room_avatars WHERE room_id = ?", (room_id,)
    ).fetchall():
        positions[r["user_id"]] = r
    last_emotion = {}
    for m in conn.execute(
        "SELECT sender_user_id, emotion FROM messages WHERE room_id = ? "
        "AND COALESCE(sender_user_id, '') != '' AND emotion IS NOT NULL "
        "ORDER BY id DESC",
        (room_id,),
    ).fetchall():
        uid = m["sender_user_id"]
        if uid in last_emotion:
            continue
        if m["emotion"] in EMOTIONS:
            last_emotion[uid] = m["emotion"]
    out = []
    for idx, mrow in enumerate(group_member_rows(conn, room_id)):
        uid = mrow["user_id"]
        pref = pref_of(conn, uid)
        pos = positions.get(uid)
        spot = GROUP_SPOTS[idx % len(GROUP_SPOTS)]
        out.append(
            {
                "user_id": uid,
                "display_name": ((pref["display_name"] if pref else "") or "").strip()[:24],
                "avatar_data": ((pref["avatar_data"] if pref else "") or ""),
                "emotion": last_emotion.get(uid),
                "x": round(float(pos["x"]), 4) if pos is not None else spot["x"],
                "y": round(float(pos["y"]), 4) if pos is not None else spot["y"],
                "role": "host" if mrow["role"] == "host" else "member",
                "is_me": (uid == caller_id),
            }
        )
    return out

def room_item(conn, row, caller_id, caller_role, my_avatar):
    """방 목록 한 줄. 내가 상대를 알아보기 좋게 상대 이름·아바타를 붙인다."""
    room_id = row["room_id"]
    host = row["host_user_id"] or ""
    guest = row["guest_user_id"] or ""
    max_members = room_max_members(row)
    group = max_members > 2
    room_size = member_count(conn, row)
    msg_row = conn.execute(
        "SELECT COUNT(*) AS c FROM messages WHERE room_id = ?", (room_id,)
    ).fetchone()
    msg_count = int(msg_row["c"]) if msg_row else 0

    label = (row["label"] or "").strip()
    avatar_data = ""
    peer_name = ""
    is_host = False
    if group:
        is_host = (caller_id == host)
        if not label:
            label = "단체방"
        head = pref_of(conn, host)
        avatar_data = ((head["avatar_data"] if head else "") or "")
    elif host:
        is_host = (caller_id == host)
        peer_id = guest if is_host else host
        if peer_id:
            peer = pref_of(conn, peer_id)
            peer_name = ((peer["display_name"] if peer else "") or "").strip()
            avatar_data = ((peer["avatar_data"] if peer else "") or "")
        if peer_name:
            label = peer_name
        elif not label:
            label = DEFAULT_ROOM_LABEL
    else:
        if is_legacy_owner(conn, caller_id, caller_role):
            peer = pref_of(conn, room_id)
            avatar_data = ((peer["avatar_data"] if peer else "") or "")
        else:
            avatar_data = my_avatar or ""
        if not label:
            label = "대화방"

    last_read = read_cursor(conn, caller_id, room_id)
    return {
        "room_id": room_id,
        "label": label[:24],
        "updated_at": int(row["updated_at"] or 0),
        "created_at": int(row["created_at"] or 0),
        "msg_count": msg_count,
        "unread_count": unread_count(conn, room_id, caller_id, last_read),
        "last_read_msg_id": last_read,
        "avatar_data": avatar_data,
        "is_new": bool(host),
        "is_host": is_host,
        "invite_code": (row["invite_code"] or ""),
        "guest_joined": bool(guest) if not group else (room_size > 1),
        "max_members": max_members,
        "is_group": group,
        "member_count": room_size,
        "members": room_members_payload(conn, row, caller_id) if group else [],
    }

def archived_item(conn, row, archive, user_id):
    """나간 방 한 줄 — 떠난 순간까지의 대화만 담는다(읽기 전용)."""
    room_id = row["room_id"]
    last_id = int(archive["left_at_msg_id"] or 0)
    got = conn.execute(
        "SELECT COUNT(*) AS c FROM messages WHERE room_id = ? AND id <= ?", (room_id, last_id)
    ).fetchone()
    max_members = room_max_members(row)
    label = (archive["label"] or row["label"] or "나간 방").strip()
    host = row["host_user_id"] or ""
    head = pref_of(conn, host)
    return {
        "room_id": room_id,
        "label": label[:24],
        "updated_at": int(row["updated_at"] or 0),
        "created_at": int(row["created_at"] or 0),
        "msg_count": int(got["c"] or 0) if got is not None else 0,
        "unread_count": 0,
        "last_read_msg_id": last_id,
        "avatar_data": ((head["avatar_data"] if head else "") or ""),
        "is_new": bool(host),
        "is_host": False,
        "invite_code": "",
        "guest_joined": True,
        "max_members": max_members,
        "is_group": max_members > 2,
        "member_count": member_count(conn, row),
        "members": room_members_payload(conn, row, user_id) if max_members > 2 else [],
        "is_left": True,
        "archived": True,
        "left_at_msg_id": last_id,
        "left_at": int(archive["left_at"] or 0),
    }

def resolve_room(conn, body_room_id, caller_id, caller_role):
    """요청이 가리키는 방을 권한 안에서 찾는다. 없거나 남의 방이면 None."""
    room_id = (body_room_id or "").strip()
    if room_id:
        row = room_row(conn, room_id)
        return row if can_access_room(conn, row, caller_id, caller_role) else None
    if caller_role == "member":
        row = room_row(conn, caller_id)
        return row if row is not None else None
    return None

def new_invite_code(conn):
    for _ in range(40):
        code = "".join(
            INVITE_CHARS[b % len(INVITE_CHARS)] for b in os.urandom(INVITE_LEN)
        )
        dup = conn.execute(
            "SELECT 1 FROM rooms WHERE invite_code = ? LIMIT 1", (code,)
        ).fetchone()
        if not dup:
            return code
    # 극히 드문 경우: uuid 조각으로 대신한다
    return uuid.uuid4().hex[:INVITE_LEN].upper()

def free_group_spot(conn, room_id):
    """단체방에서 아직 아무도 서 있지 않은 분산 자리. 다 찼으면 가장 먼 자리를 준다."""
    used = []
    for r in conn.execute(
        "SELECT user_id, x, y FROM room_avatars WHERE room_id = ?", (room_id,)
    ).fetchall():
        used.append((float(r["x"]), float(r["y"])))
    best = None
    best_gap = -1.0
    for spot in GROUP_SPOTS:
        gap = 1.0
        for ux, uy in used:
            gap = min(gap, max(abs(spot["x"] - ux), abs(spot["y"] - uy)))
        if gap > 0.05:
            return spot
        if gap > best_gap:
            best_gap = gap
            best = spot
    return best or GROUP_SPOTS[0]

def archive_of(conn, room_id, user_id):
    """이 사람이 그 방에서 나간 기록(추억 보관함). 없으면 None."""
    if not room_id or not user_id:
        return None
    return conn.execute(
        "SELECT room_id, user_id, left_at_msg_id, left_at, label FROM room_left_archives "
        "WHERE room_id = ? AND user_id = ?",
        (room_id, user_id),
    ).fetchone()

def archive_room(conn, row, user_id, now):
    """나가기 직전 상태를 보관한다. left_at_msg_id = 지금까지의 마지막 메시지 id."""
    room_id = row["room_id"]
    last = conn.execute(
        "SELECT COALESCE(MAX(id), 0) AS m FROM messages WHERE room_id = ?", (room_id,)
    ).fetchone()["m"]
    conn.execute(
        """
        INSERT INTO room_left_archives (room_id, user_id, left_at_msg_id, left_at, label)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(room_id, user_id) DO UPDATE SET
            left_at_msg_id = excluded.left_at_msg_id,
            left_at = excluded.left_at,
            label = excluded.label
        """,
        (room_id, user_id, int(last or 0), now, (row["label"] or "").strip()[:24]),
    )
    return int(last or 0)

def leave_note(conn, row, user_id, now):
    """나간 사람의 마지막 인사(발자국)를 방에 남긴다.

    보낸 사람은 떠난 사람 그대로 남기고(sender_role='system'), 서 있던 자리를 함께 적어
    화면이 그 자리에 '먼저 떠난 자리 아바타'를 세울 수 있게 한다.
    """
    room_id = row["room_id"]
    pref = pref_of(conn, user_id)
    name = ((pref["display_name"] if pref else "") or "").strip() or "한 사람"
    pos = conn.execute(
        "SELECT x, y FROM room_avatars WHERE room_id = ? AND user_id = ?", (room_id, user_id)
    ).fetchone()
    if pos is not None:
        spots = {user_id: {"x": round(float(pos["x"]), 4), "y": round(float(pos["y"]), 4)}}
    else:
        spots = {}
    conn.execute(
        """
        INSERT INTO messages (room_id, sender_id, sender_user_id, sender_role, sender_name, text,
                              emotion, client_msg_id, created_at, positions_json)
        VALUES (?, ?, ?, 'system', ?, ?, NULL, NULL, ?, ?)
        """,
        (
            room_id,
            user_id,
            user_id,
            ("💨 " + name)[:24],
            "님이 발자국만 남기고 나갔어요 👣",
            now,
            json.dumps(spots, separators=(",", ":"), ensure_ascii=False),
        ),
    )

def departed_people(conn, row, caller_id, with_caller=False):
    """이 방에 말은 남겼지만 지금은 없는 사람(먼저 떠난 사람)들.

    화면은 이 사람들을 흐린 '먼저 떠난 자리 아바타'로 세우고, 그 사람의 옛 말을
    넘겨 볼 때 그 자리에 말풍선을 띄운다. 자리는 마지막으로 남긴 말의 위치를 쓴다.
    """
    room_id = row["room_id"]
    if is_group_room(row):
        members = set(group_member_ids(conn, room_id))
    else:
        members = set(room_participants(conn, row, meta_value(conn, "owner_user")))
    seen = {}
    rows = conn.execute(
        "SELECT id, sender_user_id, sender_name, positions_json FROM messages "
        "WHERE room_id = ? ORDER BY id ASC",
        (room_id,),
    ).fetchall()
    for m in rows:
        uid = (m["sender_user_id"] or "").strip()
        if not uid:
            continue
        if uid in members or (uid == caller_id and not with_caller):
            seen.pop(uid, None)
            continue
        spot = None
        raw = m["positions_json"] or ""
        if raw:
            try:
                loaded = json.loads(raw)
            except Exception:  # noqa: BLE001
                loaded = None
            if isinstance(loaded, dict) and isinstance(loaded.get(uid), dict):
                got = loaded[uid]
                try:
                    spot = (float(got.get("x")), float(got.get("y")))
                except (TypeError, ValueError):
                    spot = None
        prev = seen.get(uid) or {}
        seen[uid] = {
            "uid": uid,
            "name": (m["sender_name"] or "").strip(),
            "x": round(spot[0], 4) if spot else prev.get("x", 0.5),
            "y": round(spot[1], 4) if spot else prev.get("y", 0.86),
            "last_msg_id": int(m["id"]),
        }
    out = []
    for item in sorted(seen.values(), key=lambda it: it["last_msg_id"])[-GROUP_MAX:]:
        uid = item["uid"]
        pref = pref_of(conn, uid)
        name = ((pref["display_name"] if pref else "") or "").strip()
        if not name:
            name = item["name"].replace("💨", "").strip() or "먼저 떠난 사람"
        out.append(
            {
                "role": "gone",
                "user_id": uid,
                "is_me": False,
                "is_host": False,
                "gone": True,
                "name": name[:24],
                "avatar": ((pref["avatar_data"] if pref else "") or ""),
                "x": item["x"],
                "y": item["y"],
                "updated_at": 0,
                "last_msg_id": item["last_msg_id"],
            }
        )
    return out

@app.get("/api/load")
def load():
    """가벼운 확인용. 여기에도 하단 링크를 담아 밖에서 지금 값을 엿볼 수 있게 한다."""
    _user_id, role = get_caller()
    return jsonify(
        ok=True,
        theme={"id": THEME_ID, "label": THEME_LABEL},
        app_version=APP_VERSION,
        bundle=BUNDLE_NAME,
        footer_link=footer_link_for_request(),
        app_cards=card_presets(),
        dev_apps=DEV_APPS,
        is_owner=(role == "owner"),
    )

# --- 자체 빌드 패키지 -------------------------------------------------------
# 이 미니앱의 소스(index.html · app.py · assets/)를 zip 한 개로 담아 준다.
# 받은 사람이 자기 피클 채팅에 이 파일을 올리면 같은 메신저를 자기 계정에 다시 만든다.
#
# 이 플랫폼은 백엔드 실행 폴더에 app.py(와 다른 .py)만 넣고 페이지·그림은 넣지 않는다.
# 그래서 ① 실행 폴더에 원본이 있으면 그것을 담고(로컬·시험 환경),
#           ② 없으면 bundle_source.py 에 담아 둔 배포본 사본(base64(zlib))으로 담는다.
# 사본은 tools/build_pm_bundle_source.py 가 만들며, 페이지를 고치면 다시 돌린다.
BUNDLE_NAME = "private-messenger.zip"
BUNDLE_PAGE = "index.html"
BUNDLE_FILES = (BUNDLE_PAGE, "app.py", "dev_app_list.py")
BUNDLE_DIRS = ("assets",)
# 대화·기록이 든 파일, 캐시, 시험 코드, 숨김 파일은 절대 상자에 넣지 않는다.
BUNDLE_SKIP_DIRS = ("__pycache__", "tests", "test")
BUNDLE_SKIP_EXT = (
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite",
    ".sqlite3",
    ".pyc",
    ".pyo",
)

try:  # 배포본에 담아 둔 페이지·그림 사본 (없으면 실행 폴더의 원본만 쓴다)
    import bundle_source
except Exception:  # noqa: BLE001
    bundle_source = None

def bundle_allowed(rel_path):
    """상자에 넣어도 되는 파일인가. (숨김·DB·캐시·시험 폴더 제외)"""
    for part in rel_path.replace("\\", "/").split("/"):
        if not part or part.startswith("."):
            return False
        if part in BUNDLE_SKIP_DIRS:
            return False
    return not rel_path.lower().endswith(BUNDLE_SKIP_EXT)

def bundle_files_from_disk(root):
    """실행 폴더에 있는 원본들. (이름 → 절대 경로)"""
    out = []
    for name in BUNDLE_FILES:
        path = root / name
        if path.is_file() and bundle_allowed(name):
            out.append((name, str(path)))
    for folder in BUNDLE_DIRS:
        base = root / folder
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if bundle_allowed(rel) and rel != "bundle_source.py":
                out.append((rel, str(path)))
    return out

def bundle_bytes_from_source():
    """bundle_source.py 에 담아 둔 사본. (이름 → 바이트)"""
    out = {}
    if bundle_source is None:
        return out
    for name, entry in getattr(bundle_source, "FILES", {}).items():
        if not bundle_allowed(name):
            continue
        try:
            out[name] = zlib.decompress(base64.b64decode(entry["z"]))
        except Exception:  # noqa: BLE001
            continue
    return out

# --- 사본에서 다시 나눠 주기 --------------------------------------------------
# 이 .zip 으로 새로 만든 사본의 실행 폴더에는 .py 만 있고 페이지·그림은 없다. 그런데
# 이 앱은 페이지(약 300KB)와 그림(약 44KB)이 커서 그것들의 사본(bundle_source.py)을
# 상자에 함께 넣으면 192KB 한도를 넘는다. 그래서 상자에 페이지가 없으면 공개 저장소의
# 최신 배포본을 받아 상자를 만든다. 사본이 나눠 주는 것은 자기 버전이 아니라 최신
# 배포본이며, 받은 사람은 늘 지금 버전을 설치하게 된다.
UPSTREAM_REPO = "ykpark924/pickle-private-messenger"
UPSTREAM_TTL = 3600  # 받아 둔 소스를 다시 쓰는 시간(초)
UPSTREAM_NAMES = (BUNDLE_PAGE, "app.py", "dev_app_list.py", "README.md")

def bundle_upstream_archive():
    """공개 저장소의 최신 소스 압축 파일. 받은 것은 한 시간 동안 다시 쓴다."""
    cache = os.path.join(str(DATA_DIR), "bundle_upstream.zip")
    try:
        if time.time() - os.path.getmtime(cache) < UPSTREAM_TTL:
            with open(cache, "rb") as fh:
                return fh.read()
    except OSError:
        pass
    try:
        import urllib.request
        req = urllib.request.Request(
            "https://codeload.github.com/%s/zip/refs/heads/main" % UPSTREAM_REPO,
            headers={"User-Agent": "pickle-private-messenger"},
        )
        with urllib.request.urlopen(req, timeout=8) as res:  # noqa: S310
            data = res.read()
        try:
            os.makedirs(str(DATA_DIR), exist_ok=True)
            tmp = cache + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, cache)
        except OSError:
            pass
        return data
    except Exception:  # noqa: BLE001
        try:  # 내려받기가 막혔으면 예전에 받아 둔 것이라도 쓴다
            with open(cache, "rb") as fh:
                return fh.read()
        except OSError:
            return b""

def bundle_bytes_from_upstream():
    """공개 저장소의 최신 배포본에서 상자에 담을 파일만 꺼낸다."""
    out = {}
    raw = bundle_upstream_archive()
    if not raw:
        return out
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for info in zf.infolist():
                if info.is_dir() or "/" not in info.filename:
                    continue
                rel = info.filename.split("/", 1)[1]
                in_dir = any(rel.startswith(folder + "/") for folder in BUNDLE_DIRS)
                if rel not in UPSTREAM_NAMES and not in_dir:
                    continue
                if not bundle_allowed(rel):
                    continue
                out[rel] = zf.read(info)
    except Exception:  # noqa: BLE001
        return {}
    return out

# --- 자체 빌드 상자에 하단 링크 굽기 -----------------------------------------
# 상자 안 페이지·서버 코드의 기본값을 지금 설정값으로 바꾸면, 그 .zip 으로 새로 만든
# 사본도 첫 화면부터 같은 하단 링크를 보여 준다. (사본의 주인이 나중에 또 바꿀 수 있다)
# 바꿀 자리는 아래 세 곳뿐이며, 각 줄 끝의 표식으로 찾는다.
#   app.py    : DEFAULT_FOOTER_LINK = {...}  # @footer-link
#   index.html: <!-- @footer-link:start --> ... <!-- @footer-link:end -->
#   index.html: var FOOTER_LINK_DEFAULT = {...};  // @footer-link
PAGE_FOOTER_JS_MARK = "// @footer-link"
PAGE_FOOTER_HTML_START = "<!-- @footer-link:start -->"
PAGE_FOOTER_HTML_END = "<!-- @footer-link:end -->"
APP_FOOTER_MARK = "# @footer-link"

def html_escape_text(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))

def bake_footer_app(data, link):
    """상자 속 app.py 의 기본값 줄을 지금 설정값으로 바꾼다."""
    if link == DEFAULT_FOOTER_LINK:
        return data
    line = ("DEFAULT_FOOTER_LINK = %s  %s"
            % (json.dumps(link, ensure_ascii=False), APP_FOOTER_MARK)).encode("utf-8")
    out, hits = re.subn(rb"(?m)^DEFAULT_FOOTER_LINK = .*?  # @footer-link\s*$", lambda m: line, data)
    return out if hits else data

def bake_footer_page(data, link):
    """상자 속 index.html 의 기본값(마크업·스크립트)을 지금 설정값으로 바꾼다."""
    if link == DEFAULT_FOOTER_LINK:
        return data
    label = html_escape_text(link["label"])
    url = html_escape_text(link["url"])
    anchor = ('<a class="foot-link" id="footLink" href="%s" target="_blank" rel="noopener"'
              ' title="%s">%s</a>' % (url, label, label))
    start = PAGE_FOOTER_HTML_START.encode("utf-8")
    end = PAGE_FOOTER_HTML_END.encode("utf-8")
    block = re.compile(re.escape(start) + rb".*?" + re.escape(end), re.S)
    out, hits = block.subn(lambda m: start + b"\n    " + anchor.encode("utf-8") + b"\n    " + end, data)
    if not hits:
        out = data
    js_line = ("var FOOTER_LINK_DEFAULT = %s;  %s"
               % (json.dumps(link, ensure_ascii=False), PAGE_FOOTER_JS_MARK)).encode("utf-8")
    out, hits2 = re.subn(rb"(?m)^([ \t]*)var FOOTER_LINK_DEFAULT = .*?;  // @footer-link\s*$",
                         lambda m: m.group(1) + js_line, out)
    return out if hits2 else data

def bake_footer_file(name, data, link):
    if name == BUNDLE_PAGE:
        return bake_footer_page(data, link)
    if name == "app.py":
        return bake_footer_app(data, link)
    return data

def bundle_zip_info(name):
    """같은 원본이면 같은 바이트가 나오도록 시각을 고정한다."""
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    return info

@app.get("/api/bundle")
def bundle():
    """설치 파일(.zip) — 이 미니앱의 페이지·서버 코드·그림을 그대로 담는다.

    지금 설정된 하단 링크를 페이지·app.py 기본값으로 구워 넣어, 이 상자로 만든 사본도
    첫 화면부터 같은 링크를 보여 준다.
    """
    root = Path(__file__).resolve().parent
    link = footer_link_for_request()
    files = []            # 담을 것 (이름, 바이트) — 담는 차례도 그대로 지킨다
    written = []
    for name, path in bundle_files_from_disk(root):
        with open(path, "rb") as fh:
            files.append((name, fh.read()))
        written.append(name)
    # 실행 폴더에 없는 것(페이지·그림)은 배포본에 담아 둔 사본으로 채운다
    for name, data in sorted(bundle_bytes_from_source().items()):
        if name in written:
            continue
        files.append((name, data))
        written.append(name)
    # 사본이라 사본(bundle_source.py)까지 없으면 공개 저장소의 최신 배포본으로 채운다.
    # 이때는 반쪽짜리 섞입을 만들지 않도록 상자 전체를 최신 배포본으로 맞춘다.
    if BUNDLE_PAGE not in written:
        up = bundle_bytes_from_upstream()
        if up:
            order = (BUNDLE_PAGE, "app.py", "dev_app_list.py", "README.md")
            files = [(name, up[name]) for name in order if name in up]
            files += [(name, data) for name, data in sorted(up.items())
                      if name not in order]
            written = [name for name, _ in files]
    if BUNDLE_PAGE not in written or "app.py" not in written:
        return jsonify(ok=False, error="설치 파일을 만들지 못했어요. 잠시 뒤 다시 시도해 주세요."), 500
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for name, data in files:
            zf.writestr(bundle_zip_info(name), bake_footer_file(name, data, link),
                        compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return Response(
        buf.getvalue(),
        mimetype="application/zip",
        headers={
            "Content-Disposition": "attachment; filename=%s" % BUNDLE_NAME,
            "Cache-Control": "no-store",
        },
    )

@app.get("/api/new_messages")
def new_messages():
    """내가 참여한 방에서 상대가 보낸 새 메시지만. 남들끼리 대화는 여기로 오지 않는다."""
    since_id = request.args.get("since_id", default=0, type=int)
    caller_id, caller_role = get_caller()
    conn = get_db()
    try:
        row = conn.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM messages").fetchone()
        latest_id = row["max_id"] if row else 0

        mine = {}
        for r in conn.execute(
            "SELECT " + ROOM_COLS + " FROM rooms").fetchall():
            if can_access_room(conn, r, caller_id, caller_role):
                mine[r["room_id"]] = r

        msgs = []
        if mine:
            placeholders = ",".join("?" for _ in mine)
            for m in conn.execute(
                """
                SELECT id, room_id, sender_id, sender_user_id, sender_role, sender_name, text,
                       emotion, created_at, positions_json, card_json
                FROM messages
                WHERE id > ? AND room_id IN (%s)
                ORDER BY id ASC
                """ % placeholders,
                tuple([since_id] + list(mine.keys())),
            ).fetchall():
                room = mine[m["room_id"]]
                sender = (m["sender_user_id"] or m["sender_id"] or "")
                if sender and sender == caller_id:
                    continue
                if is_group_room(room):
                    # 단체방은 나 아닌 사람의 말이면 모두 새 대화다 (방장·참여자 구분 없이)
                    msgs.append(message_payload(m))
                    continue
                if is_new_room(room):
                    my_key = "host" if (room["host_user_id"] or "") == caller_id else "guest"
                    if m["sender_role"] == my_key:
                        continue
                else:
                    # 기존 방: 예전과 똑같이 상대가 보낸 말만 (방장 여부는 신원으로 판단)
                    wanted = "member" if is_legacy_owner(conn, caller_id, caller_role) else "owner"
                    if m["sender_role"] != wanted:
                        continue
                msgs.append(message_payload(m))
        return jsonify(ok=True, latest_id=latest_id, messages=msgs)
    finally:
        conn.close()

@app.post("/api/profile")
def save_profile():
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    raw_name = body.get("name")
    name = (raw_name or "").strip()[:24] if isinstance(raw_name, str) else ""

    avatar = None
    if "avatar_data" in body:
        try:
            avatar = normalize_avatar(body.get("avatar_data"))
        except ValueError as exc:
            return jsonify(ok=False, error=str(exc) or "아바타 형식이 올바르지 않습니다."), 400

    now = int(time.time() * 1000)
    conn = get_db()
    try:
        pref = conn.execute(
            "SELECT display_name, avatar_data FROM user_prefs WHERE user_id = ?", (user_id,)
        ).fetchone()
        current_name = ((pref["display_name"] if pref else "") or "").strip()
        current_avatar = ((pref["avatar_data"] if pref else "") or "")

        final_name = name or current_name
        if not final_name:
            return jsonify(ok=False, error="이름을 입력해 주세요."), 400
        final_avatar = current_avatar if avatar is None else avatar

        conn.execute(
            """
            INSERT INTO user_prefs (user_id, display_name, avatar_data, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                display_name = excluded.display_name,
                avatar_data = excluded.avatar_data,
                updated_at = excluded.updated_at
            """,
            (user_id, final_name, final_avatar, now),
        )
        if role == "member":
            # 이름을 바꾸면 예전에 코드로 들어와 둔 방(room_id = 내 id)의 이름표만 따라 바꾼다.
            # 방이 없는 사람에게 방을 만들어 주지 않는다 — 입장은 오직 6자리 코드로만.
            existing = conn.execute(
                "SELECT room_id FROM rooms WHERE room_id = ?", (user_id,)
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE rooms SET label = ?, updated_at = ? WHERE room_id = ?",
                    (final_name, now, user_id),
                )
        else:
            remember_owner(conn, user_id, final_name)
        conn.commit()
        return jsonify(ok=True, my_name=final_name, my_avatar=final_avatar)
    finally:
        conn.close()

@app.get("/api/state")
def state():
    user_id, role = get_caller()
    requested_room = (request.args.get("room_id") or "").strip()
    now = now_ms()

    conn = get_db()
    try:
        pref = conn.execute(
            "SELECT display_name, avatar_data FROM user_prefs WHERE user_id = ?", (user_id,)
        ).fetchone()
        my_name = ((pref["display_name"] if pref else "") or "").strip()
        my_avatar = ((pref["avatar_data"] if pref else "") or "")

        if role == "owner":
            remember_owner(conn, user_id, my_name)
            conn.commit()
            # 방장 id를 이제 알면 읽음 상태 시드를 마무리한다 (이미 있던 대화는 읽음)
            if meta_value(conn, "migr_room_reads") != "1":
                try:
                    seed_room_reads(conn, user_id)
                except sqlite3.OperationalError:
                    pass
            # 이미 쓰던 사람을 사용자 수에 한 번만 더해 두고, 지금 열람자 이름을 새로 남긴다
            try:
                seed_app_visitors(conn)
            except sqlite3.OperationalError:
                pass
        if user_id and role in ("owner", "member"):
            record_visitor(conn, user_id, role, my_name)

        # 초대받은 사람(member)은 앱을 열었다는 이유만으로 방을 갖지 않는다.
        # (모르는 사람이 설치만 수락하고 방장에게 바로 말을 거는 일을 막는다)
        # 들어온 방은 6자리 코드로 join 한 방뿐이고, 없으면 rooms 는 빈 목록으로 돌려준다.

        room_rows = []
        for r in conn.execute("SELECT " + ROOM_COLS + " FROM rooms").fetchall():
            if not can_access_room(conn, r, user_id, role):
                continue
            room_rows.append(r)
        room_rows.sort(key=lambda r: (-int(r["updated_at"] or 0), int(r["created_at"] or 0)))

        rooms = [room_item(conn, r, user_id, role, my_avatar) for r in room_rows]

        # --- 나간 방(추억 보관함): 떠나기 전 대화만 읽기 전용으로 보여 준다 ----------
        archived = []
        for a in conn.execute(
            "SELECT room_id, user_id, left_at_msg_id, left_at, label FROM room_left_archives "
            "WHERE user_id = ? ORDER BY left_at DESC",
            (user_id,),
        ).fetchall():
            arow = room_row(conn, a["room_id"])
            if arow is None or can_access_room(conn, arow, user_id, role):
                # 방이 사라졌거나 다시 들어온 방이면 보관함도 정리한다
                conn.execute(
                    "DELETE FROM room_left_archives WHERE room_id = ? AND user_id = ?",
                    (a["room_id"], user_id),
                )
                continue
            archived.append(archived_item(conn, arow, a, user_id))
        if archived:
            conn.commit()
        rooms = rooms + archived
        by_id = dict((item["room_id"], item) for item in rooms)

        active_room_id = ""
        if requested_room and requested_room in by_id:
            active_room_id = requested_room
        elif room_rows:
            active_room_id = rooms[0]["room_id"]
        elif archived:
            active_room_id = archived[0]["room_id"]

        messages = []
        space = None
        people = []
        active_room = None
        if active_room_id:
            row = room_row(conn, active_room_id)
            left_limit = None
            arch_row = archive_of(conn, active_room_id, user_id)
            if arch_row is not None and not can_access_room(conn, row, user_id, role):
                left_limit = int(arch_row["left_at_msg_id"] or 0)
            if left_limit is None:
                sql = (
                    "SELECT id, room_id, sender_id, sender_user_id, sender_role, sender_name, text, "
                    "emotion, created_at, positions_json, card_json FROM messages WHERE room_id = ? "
                    "ORDER BY id ASC"
                )
                args = (active_room_id,)
            else:
                # 나간 뒤에 남들이 나눈 말은 절대 보이지 않는다 (떠난 순간까지만)
                sql = (
                    "SELECT id, room_id, sender_id, sender_user_id, sender_role, sender_name, text, "
                    "emotion, created_at, positions_json, card_json FROM messages WHERE room_id = ? "
                    "AND id <= ? ORDER BY id ASC"
                )
                args = (active_room_id, left_limit)
            messages = [message_payload(m) for m in conn.execute(sql, args).fetchall()]
            if left_limit is None:
                space_row = ensure_space(conn, space_key_for(row), now)
            else:
                # 나간 방은 꾸미기를 새로 만들지 않고 지금 것을 보여 주기만 한다
                space_row = conn.execute(
                    "SELECT room_id, theme_id, room_title, notice, props_json, updated_at "
                    "FROM room_spaces WHERE room_id = ?",
                    (space_key_for(row),),
                ).fetchone()
            space = space_payload(space_row)
            people = room_people(conn, row, user_id, role)
            # 나간 방을 보는 사람은 자기 자리도 '떠난 자리'로 함께 본다
            people = people + departed_people(conn, row, user_id, left_limit is not None)
            active_room = by_id.get(active_room_id)

        return jsonify(
            ok=True,
            role=role,
            my_user_id=user_id,
            my_name=my_name,
            my_avatar=my_avatar,
            rooms=rooms,
            total_unread=sum(
                int(item.get("unread_count") or 0)
                for item in rooms
                if not item.get("is_left")
            ),
            active_room_id=active_room_id,
            active_room=active_room,
            messages=messages,
            space=space,
            people=people,
            theme={"id": THEME_ID, "label": THEME_LABEL},
            now=now,
            app_version=APP_VERSION,
            is_owner=(role == "owner"),
            # 내 배경 설정만 (다른 사람 것과 사진 데이터는 여기에 없다)
            my_backgrounds=bg_all_map(conn, user_id),
            # 사용자 수는 방장에게만 나간다 (그 밖의 응답에는 이 열쇠 자체가 없다)
            **({"owner_stats": owner_stats(conn)} if role == "owner" else {}),
            footer_link=footer_link_from_meta(conn),
            app_cards=card_presets(),
            dev_apps=DEV_APPS,
        )
    finally:
        conn.close()

@app.post("/api/footer-link")
def footer_link_save():
    """메인 화면 맨 아래 고정 링크를 바꾼다. 만든 사람(owner)만 저장할 수 있다."""
    _user_id, role = get_caller()
    if role != "owner":
        return jsonify(ok=False, error="하단 링크는 만든 사람만 바꿀 수 있어요."), 403
    body = request.get_json(silent=True) or {}
    try:
        if body.get("reset"):
            link = dict(DEFAULT_FOOTER_LINK)
        else:
            link = clean_footer_link(body.get("label"), body.get("url"))
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO app_meta (k, v) VALUES (?, ?) "
            "ON CONFLICT(k) DO UPDATE SET v = excluded.v",
            (FOOTER_META_KEY, json.dumps(link, ensure_ascii=False)),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify(ok=True, footer_link=link, app_version=APP_VERSION)

# --- 대화방 배경 (내 화면에만) ------------------------------------------------
# 저장하는 것은 언제나 '내 배경'이다. 방을 같이 쓰는 다른 사람의 화면은 바뀌지 않고,
# 내가 정한 사진도 나에게만 내려간다 (모든 조회는 X-User 로 좁혀 찾는다).
def bg_parse_image(raw):
    """data:image/...;base64,.... 한 장을 (bytes, mime) 으로. 잘못됐으면 ValueError."""
    if not isinstance(raw, str):
        raise ValueError("사진을 읽지 못했어요. 다시 골라 주세요.")
    text = raw.strip()
    if text.startswith("data:"):
        head, _sep, data = text.partition(",")
        if ";base64" not in head:
            raise ValueError("사진은 base64 로 보내 주세요.")
        mime = head[5:].split(";")[0].strip().lower()
        text = data
    else:
        mime = "image/jpeg"
    if mime not in BG_MIMES:
        raise ValueError("JPG · PNG · WebP 사진만 배경으로 쓸 수 있어요.")
    try:
        blob = base64.b64decode(text, validate=False)
    except Exception:  # noqa: BLE001
        raise ValueError("사진을 읽지 못했어요. 다시 골라 주세요.")
    if not blob:
        raise ValueError("사진이 비어 있어요.")
    if len(blob) > BG_MAX_BYTES:
        raise ValueError("사진이 너무 커요. 조금 작은 사진으로 다시 골라 주세요.")
    # 실제로 그림인지 앞자리로 한 번 더 확인한다 (확장자만 믿지 않는다)
    if blob[:3] == b"\xff\xd8\xff":
        mime = "image/jpeg"
    elif blob[:8] == b"\x89PNG\r\n\x1a\n":
        mime = "image/png"
    elif blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise ValueError("사진 파일이 아니에요. JPG · PNG · WebP 사진을 골라 주세요.")
    return blob, mime

def bg_save_state(conn, user_id, room_id):
    return {
        "backgrounds": bg_all_map(conn, user_id),
        "room_id": room_id,
        "active": bg_resolved(conn, user_id, room_id),
    }

@app.get("/api/room/background")
def room_background_get():
    """내 배경 설정과 이 방에 지금 적용되는 값. 사진 자체는 담지 않는다."""
    user_id, role = get_caller()
    if not user_id or role not in ("owner", "member"):
        return jsonify(ok=False, error="배경은 이 메신저를 쓰는 사람만 정할 수 있어요."), 403
    raw_room_id = (request.args.get("room_id") or "").strip()
    conn = get_db()
    try:
        room_id = ""
        if raw_room_id:
            row = resolve_room(conn, raw_room_id, user_id, role)
            if row is None:
                return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
            room_id = row["room_id"]
        return jsonify(ok=True, **(bg_save_state(conn, user_id, room_id)))
    finally:
        conn.close()

@app.post("/api/room/background")
def room_background_save():
    """배경을 정한다. scope=room 이면 이 방만, scope=all 이면 모든 방에.

    kind: preset(기본 프리셋) · photo(내 사진) · none(기본으로 되돌리기)
    scope=all 에서 none 이면 내가 정한 배경을 전부 지운다.
    """
    user_id, role = get_caller()
    if not user_id or role not in ("owner", "member"):
        return jsonify(ok=False, error="배경은 이 메신저를 쓰는 사람만 정할 수 있어요."), 403
    body = request.get_json(silent=True) or {}
    scope = (body.get("scope") or "room").strip().lower()
    if scope not in ("room", "all"):
        return jsonify(ok=False, error="적용 범위를 다시 골라 주세요."), 400
    kind = (body.get("kind") or "preset").strip().lower()
    if kind not in BG_KINDS:
        return jsonify(ok=False, error="배경 종류를 다시 골라 주세요."), 400
    try:
        dim = int(body.get("dim") if body.get("dim") is not None else 0)
    except (TypeError, ValueError):
        dim = 0
    dim = max(0, min(BG_DIM_MAX, dim))
    preset = (body.get("preset") or "").strip().lower()
    if kind == "preset" and preset not in BG_PRESET_IDS:
        return jsonify(ok=False, error="기본 배경을 다시 골라 주세요."), 400
    blob = None
    mime = ""
    if kind == "photo" and body.get("image"):
        try:
            blob, mime = bg_parse_image(body.get("image"))
        except ValueError as exc:
            return jsonify(ok=False, error=str(exc)), 400

    conn = get_db()
    try:
        room_id = ""
        if scope == "room":
            row = resolve_room(conn, (body.get("room_id") or "").strip(), user_id, role)
            if row is None:
                return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
            room_id = row["room_id"]
        now = now_ms()

        def keep_photo(key):
            """어둡기만 바꾸는 요청이면 저장된 사진을 그대로 둔다."""
            if kind != "photo":
                return blob, mime
            if blob is not None:
                return blob, mime
            row = bg_row_of(conn, user_id, key)
            if row is not None and row["img"] and (row["kind"] or "") == "photo":
                return bytes(row["img"]), row["img_mime"] or "image/jpeg"
            return None, ""

        def photo_missing():
            return jsonify(ok=False, error="사진 배경이 없습니다. 내 사진을 먼저 골라 주세요."), 400

        if scope == "all":
            # 전체 방 = 모든 방이 같은 배경을 쓰게 한다 (방마다 따로 정한 값도 함께 정리)
            if kind == "photo":
                blob_all, mime_all = keep_photo(BG_ALL)
                if blob_all is None:
                    return photo_missing()
            else:
                blob_all, mime_all = blob, mime
            conn.execute(
                "DELETE FROM user_backgrounds WHERE user_id = ? AND scope_key != ?",
                (user_id, BG_ALL),
            )
            if kind == "none":
                conn.execute(
                    "DELETE FROM user_backgrounds WHERE user_id = ? AND scope_key = ?",
                    (user_id, BG_ALL),
                )
                conn.commit()
                return jsonify(ok=True, **bg_save_state(conn, user_id, ""))
            conn.execute(
                """
                INSERT INTO user_backgrounds
                    (user_id, scope_key, kind, preset, dim, img, img_mime, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, scope_key) DO UPDATE SET
                    kind = excluded.kind, preset = excluded.preset, dim = excluded.dim,
                    img = excluded.img, img_mime = excluded.img_mime,
                    updated_at = excluded.updated_at
                """,
                (user_id, BG_ALL, kind, preset if kind == "preset" else "", dim,
                 blob_all, mime_all, now),
            )
            conn.commit()
            return jsonify(ok=True, **bg_save_state(conn, user_id, ""))

        if kind == "none":
            # 이 방만 기본으로. 전체 방 기본값이 있어도 이 방은 앱 기본으로 남긴다.
            if bg_row_of(conn, user_id, BG_ALL) is None:
                conn.execute(
                    "DELETE FROM user_backgrounds WHERE user_id = ? AND scope_key = ?",
                    (user_id, room_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO user_backgrounds
                        (user_id, scope_key, kind, preset, dim, img, img_mime, updated_at)
                    VALUES (?, ?, 'none', '', 0, NULL, '', ?)
                    ON CONFLICT(user_id, scope_key) DO UPDATE SET
                        kind = 'none', preset = '', dim = 0, img = NULL, img_mime = '',
                        updated_at = excluded.updated_at
                    """,
                    (user_id, room_id, now),
                )
            conn.commit()
            return jsonify(ok=True, **bg_save_state(conn, user_id, room_id))

        if kind == "photo":
            blob_room, mime_room = keep_photo(room_id)
            if blob_room is None:
                return photo_missing()
        else:
            blob_room, mime_room = blob, mime
        conn.execute(
            """
            INSERT INTO user_backgrounds
                (user_id, scope_key, kind, preset, dim, img, img_mime, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, scope_key) DO UPDATE SET
                kind = excluded.kind, preset = excluded.preset, dim = excluded.dim,
                img = excluded.img, img_mime = excluded.img_mime,
                updated_at = excluded.updated_at
            """,
            (user_id, room_id, kind, preset if kind == "preset" else "", dim,
             blob_room, mime_room, now),
        )
        conn.commit()
        return jsonify(ok=True, **bg_save_state(conn, user_id, room_id))
    finally:
        conn.close()

@app.get("/api/room/background/image")
def room_background_image():
    """내가 올린 배경 사진. 나에게만 나간다 (헤더가 없거나 남의 사진이면 404)."""
    user_id, role = get_caller()
    if not user_id or role not in ("owner", "member"):
        return jsonify(ok=False, error="사진을 찾을 수 없습니다."), 404
    raw_room_id = (request.args.get("room_id") or "").strip()
    conn = get_db()
    try:
        want = None
        if raw_room_id:
            row = resolve_room(conn, raw_room_id, user_id, role)
            if row is None:
                return jsonify(ok=False, error="사진을 찾을 수 없습니다."), 404
            mine = bg_row_of(conn, user_id, row["room_id"])
            # 이 방에 직접 정한 값이 있으면 그것만 따른다 ('none' 이면 사진 없음)
            want = bg_visible(mine)
            if mine is None:
                want = bg_visible(bg_row_of(conn, user_id, BG_ALL))
        else:
            want = bg_visible(bg_row_of(conn, user_id, BG_ALL))
        if want is None or not want["img"]:
            return jsonify(ok=False, error="사진 배경이 없습니다."), 404
        resp = Response(bytes(want["img"]), mimetype=want["img_mime"] or "image/jpeg")
        resp.headers["Cache-Control"] = "private, max-age=604800"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp
    finally:
        conn.close()

@app.post("/api/read")
def mark_read():
    """이 방을 여기까지 읽었다고 남긴다. 배지(안 읽은 수)가 여기서 줄어든다."""
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    raw_room_id = (body.get("room_id") or "").strip()

    now = now_ms()
    conn = get_db()
    try:
        row = resolve_room(conn, raw_room_id, user_id, role)
        if row is None:
            return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
        room_id = row["room_id"]

        last = conn.execute(
            "SELECT COALESCE(MAX(id), 0) AS m FROM messages WHERE room_id = ?", (room_id,)
        ).fetchone()["m"]
        max_id = int(last or 0)

        raw = body.get("last_read_msg_id")
        if raw is None or raw == "":
            target = max_id
        else:
            try:
                target = int(raw)
            except (TypeError, ValueError):
                return jsonify(ok=False, error="읽은 위치가 올바르지 않습니다."), 400
            if target < 0:
                target = 0
            if target > max_id:
                target = max_id

        stored = store_read(conn, user_id, room_id, target, now)
        conn.commit()
        return jsonify(
            ok=True,
            room_id=room_id,
            last_read_msg_id=stored,
            unread_count=unread_count(conn, room_id, user_id, stored),
            now=now,
        )
    finally:
        conn.close()

@app.post("/api/rooms/create")
def rooms_create():
    """누구나 자기 방을 만든다. 6자리 방 코드가 함께 발급된다.

    max_members=8이면 8명까지 들어오는 단체방, 그 외(2)는 예전 그대로 1:1 방이다.
    """
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    raw_label = body.get("label")
    label = (raw_label or "").strip()[:40] if isinstance(raw_label, str) else ""
    if not label:
        label = DEFAULT_ROOM_LABEL
    try:
        want = int(body.get("max_members"))
    except (TypeError, ValueError):
        want = 2
    max_members = GROUP_MAX if want > 2 else 2

    now = now_ms()
    conn = get_db()
    try:
        code = new_invite_code(conn)
        room_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO rooms (room_id, label, created_at, updated_at, host_user_id, guest_user_id, invite_code, max_members)
            VALUES (?, ?, ?, ?, ?, '', ?, ?)
            """,
            (room_id, label, now, now, user_id, code, max_members),
        )
        ensure_space(conn, "space:" + user_id, now)
        conn.execute(
            "INSERT OR IGNORE INTO room_members (room_id, user_id, role, joined_at) "
            "VALUES (?, ?, 'host', ?)",
            (room_id, user_id, now),
        )
        if max_members > 2:
            # 방장은 첫 번째 분산 자리(정면 가운데)에서 시작한다
            spot = GROUP_SPOTS[0]
            conn.execute(
                "INSERT OR REPLACE INTO room_avatars (room_id, user_id, x, y, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (room_id, user_id, spot["x"], spot["y"], now),
            )
        conn.commit()
        row = room_row(conn, room_id)
        return jsonify(
            ok=True,
            room=room_item(conn, row, user_id, role, ""),
            invite_code=code,
        )
    finally:
        conn.close()

@app.post("/api/rooms/join")
def rooms_join():
    """6자리 코드로 방에 들어간다.

    1:1 방(max_members 2)은 한 사람만, 단체방은 정원(8명)까지 들어온다.
    단체방에 들어온 사람은 겹치지 않는 분산 자리에서 시작한다.
    """
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    raw = body.get("code")
    code = re.sub(r"[\s\-]", "", raw if isinstance(raw, str) else "").upper()
    if len(code) != INVITE_LEN or any(ch not in INVITE_CHARS for ch in code):
        return jsonify(ok=False, error="방 코드를 다시 확인해 주세요."), 404

    now = now_ms()
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT " + ROOM_COLS + " FROM rooms WHERE invite_code = ? LIMIT 1", (code,)
        ).fetchone()
        if row is None or not (row["host_user_id"] or ""):
            return jsonify(ok=False, error="방 코드를 다시 확인해 주세요."), 404

        host = row["host_user_id"] or ""
        guest = row["guest_user_id"] or ""

        # --- 단체방: 정원(8명)까지 같은 코드로 들어온다 ----------------------
        if is_group_room(row):
            room_id = row["room_id"]
            if user_id == host or is_group_member(conn, room_id, user_id):
                # 다시 들어온 사람의 '나간 방' 보관함은 지운다 (이제 진짜 방이다)
                conn.execute(
                    "DELETE FROM room_left_archives WHERE room_id = ? AND user_id = ?",
                    (room_id, user_id),
                )
                conn.commit()
                return jsonify(
                    ok=True, room=room_item(conn, row, user_id, role, ""), already=True
                )
            room_size = member_count(conn, row)
            if room_size >= GROUP_MAX:
                return jsonify(
                    ok=False,
                    error="정원(%d명)이 모두 찼어요." % GROUP_MAX,
                    member_count=room_size,
                    max_members=GROUP_MAX,
                ), 409
            joined = conn.execute(
                "INSERT OR IGNORE INTO room_members (room_id, user_id, role, joined_at) "
                "VALUES (?, ?, 'member', ?)",
                (room_id, user_id, now),
            )
            # 같은 순간에 두 사람이 들어와 정원을 넘겼다면 이번 사람만 되돌린다
            after = conn.execute(
                "SELECT COUNT(*) AS c FROM room_members WHERE room_id = ?", (room_id,)
            ).fetchone()
            if joined.rowcount and int(after["c"] or 0) > GROUP_MAX:
                conn.execute(
                    "DELETE FROM room_members WHERE room_id = ? AND user_id = ?",
                    (room_id, user_id),
                )
                conn.commit()
                return jsonify(
                    ok=False,
                    error="정원(%d명)이 모두 찼어요." % GROUP_MAX,
                    member_count=int(after["c"] or 0) - 1,
                    max_members=GROUP_MAX,
                ), 409
            spot = free_group_spot(conn, room_id)
            conn.execute(
                "INSERT OR REPLACE INTO room_avatars (room_id, user_id, x, y, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (room_id, user_id, spot["x"], spot["y"], now),
            )
            conn.execute(
                "UPDATE rooms SET updated_at = ? WHERE room_id = ?", (now, room_id)
            )
            conn.execute(
                "DELETE FROM room_left_archives WHERE room_id = ? AND user_id = ?",
                (room_id, user_id),
            )
            conn.commit()
            row = room_row(conn, room_id)
            return jsonify(ok=True, room=room_item(conn, row, user_id, role, ""))

        if user_id == host or (guest and user_id == guest):
            return jsonify(
                ok=True, room=room_item(conn, row, user_id, role, ""), already=True
            )
        if guest:
            return jsonify(ok=False, error="이미 다른 분과 대화 중인 방이에요."), 409

        cur = conn.execute(
            "UPDATE rooms SET guest_user_id = ?, updated_at = ? "
            "WHERE room_id = ? AND COALESCE(guest_user_id, '') = ''",
            (user_id, now, row["room_id"]),
        )
        conn.commit()
        if cur.rowcount == 0:
            return jsonify(ok=False, error="이미 다른 분과 대화 중인 방이에요."), 409
        conn.execute(
            "INSERT OR IGNORE INTO room_members (room_id, user_id, role, joined_at) "
            "VALUES (?, ?, 'guest', ?)",
            (row["room_id"], user_id, now),
        )
        conn.commit()
        row = room_row(conn, row["room_id"])
        return jsonify(ok=True, room=room_item(conn, row, user_id, role, ""))
    finally:
        conn.close()

@app.post("/api/rooms/reissue")
def rooms_reissue():
    """방장이 새 초대 코드를 발급한다 (나간 사람과 다시 연결하는 유일한 길).

    - 참여자가 나간 방(guest_user_id 비어 있음)에서 방장만 발급할 수 있다.
    - 나갈 때 예전 코드는 지워지므로, 새 코드를 받은 사람만 다시 들어올 수 있다.
    - 아직 아무도 들어오지 않은 방에서 코드를 바꾸는 것도 같은 요청으로 된다.
    """
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    raw_room_id = (body.get("room_id") or "").strip()

    now = now_ms()
    conn = get_db()
    try:
        row = resolve_room(conn, raw_room_id, user_id, role)
        if row is None:
            return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
        room_id = row["room_id"]
        host = row["host_user_id"] or ""
        guest = row["guest_user_id"] or ""
        if not host or user_id != host:
            return jsonify(ok=False, error="방장만 새 방 코드를 발급할 수 있어요."), 403
        if is_group_room(row) and member_count(conn, row) >= GROUP_MAX:
            return jsonify(
                ok=False,
                error="정원(%d명)이 모두 찼어요. 참여자가 나간 뒤에 새 코드를 발급할 수 있어요."
                % GROUP_MAX,
            ), 409
        if guest:
            return jsonify(
                ok=False,
                error="이미 대화 중인 방이에요. 상대가 나간 뒤에 새 코드를 발급할 수 있어요.",
            ), 409

        code = new_invite_code(conn)
        conn.execute(
            "UPDATE rooms SET invite_code = ?, updated_at = ? WHERE room_id = ?",
            (code, now, room_id),
        )
        conn.commit()
        row = room_row(conn, room_id)
        return jsonify(
            ok=True,
            room=room_item(conn, row, user_id, role, ""),
            invite_code=code,
        )
    finally:
        conn.close()

@app.post("/api/rooms/delete")
def rooms_delete():
    """방을 지우거나 방에서 나간다.

    - 새 방의 방장(host) : 방과 그 방의 대화·읽음·아바타 기록을 함께 지운다.
    - 새 방의 참여자(guest): guest_user_id와 invite_code를 함께 비운다. 내 목록에서 사라지고
      방장은 계속 쓰지만, 예전 6자리 코드로는 다시 들어올 수 없다. 다시 연결하려면 방장이
      새 코드를 발급(/api/rooms/reissue)해 알려 줘야 한다.
    - 기존 방의 owner     : 방과 대화 기록을 지운다. (member가 나가면 그 방도 사라진다)
    - 참여자가 아니면 404 — 남의 방은 지울 수 없다.
    """
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    raw_room_id = (body.get("room_id") or "").strip()

    now = now_ms()
    conn = get_db()
    try:
        row = resolve_room(conn, raw_room_id, user_id, role)
        if row is None:
            return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
        room_id = row["room_id"]
        host = row["host_user_id"] or ""
        guest = row["guest_user_id"] or ""

        # --- 단체방: 참여자는 나가기만, 방장은 방 자체를 지운다 -----------------
        if is_group_room(row):
            if user_id != host:
                if not is_group_member(conn, room_id, user_id):
                    return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
                # 나가기 전까지의 대화는 본인만 다시 볼 수 있게 보관한다(읽기 전용)
                archive_room(conn, row, user_id, now)
                conn.execute(
                    "DELETE FROM room_members WHERE room_id = ? AND user_id = ?",
                    (room_id, user_id),
                )
                conn.execute(
                    "DELETE FROM room_reads WHERE room_id = ? AND user_id = ?",
                    (room_id, user_id),
                )
                # 남아 있는 사람들이 볼 수 있게 '발자국' 인사를 남기고 자리를 비운다
                leave_note(conn, row, user_id, now)
                conn.execute(
                    "DELETE FROM room_avatars WHERE room_id = ? AND user_id = ?",
                    (room_id, user_id),
                )
                # 나간 사람이 예전 코드로 곧바로 다시 들어오지 못하게 코드도 함께 지운다.
                # 남아 있는 사람들은 그대로이고, 다시 부르려면 방장이 새 코드를 발급한다.
                conn.execute(
                    "UPDATE rooms SET invite_code = '', updated_at = ? WHERE room_id = ?",
                    (now, room_id),
                )
                conn.commit()
                return jsonify(ok=True, deleted="left", room_id=room_id, now=now)
            conn.execute("DELETE FROM messages WHERE room_id = ?", (room_id,))
            conn.execute("DELETE FROM room_reads WHERE room_id = ?", (room_id,))
            conn.execute("DELETE FROM room_avatars WHERE room_id = ?", (room_id,))
            conn.execute("DELETE FROM room_members WHERE room_id = ?", (room_id,))
            conn.execute("DELETE FROM room_left_archives WHERE room_id = ?", (room_id,))
            conn.execute("DELETE FROM rooms WHERE room_id = ?", (room_id,))
            conn.commit()
            return jsonify(ok=True, deleted="room", room_id=room_id, now=now)

        # 새 방: 참여자(guest)는 나가기만, 방장은 방 자체를 지운다
        if host and user_id != host:
            if user_id != guest:
                return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
            # 나간 사람이 예전 코드로 곧바로 다시 들어오지 못하게 코드도 함께 지운다.
            # 다시 연결은 방장이 새 코드를 발급해 수락하는 방식으로만 된다.
            conn.execute(
                "UPDATE rooms SET guest_user_id = '', invite_code = '', updated_at = ? "
                "WHERE room_id = ?",
                (now, room_id),
            )
            conn.execute(
                "DELETE FROM room_reads WHERE room_id = ? AND user_id = ?", (room_id, user_id)
            )
            conn.execute(
                "DELETE FROM room_avatars WHERE room_id = ? AND user_id = ?", (room_id, user_id)
            )
            conn.execute(
                "DELETE FROM room_members WHERE room_id = ? AND user_id = ?", (room_id, user_id)
            )
            conn.commit()
            return jsonify(ok=True, deleted="left", room_id=room_id, now=now)

        conn.execute("DELETE FROM messages WHERE room_id = ?", (room_id,))
        conn.execute("DELETE FROM room_reads WHERE room_id = ?", (room_id,))
        conn.execute("DELETE FROM room_avatars WHERE room_id = ?", (room_id,))
        conn.execute("DELETE FROM room_members WHERE room_id = ?", (room_id,))
        # 새 방은 방장의 개인 공간 위에서 대화하므로 공간은 남기고, 기존 방은 방 공간도 지운다
        if not host:
            conn.execute("DELETE FROM room_spaces WHERE room_id = ?", (room_id,))
        conn.execute("DELETE FROM rooms WHERE room_id = ?", (room_id,))
        conn.commit()
        return jsonify(ok=True, deleted="room", room_id=room_id, now=now)
    finally:
        conn.close()

@app.post("/api/rooms/forget")
def rooms_forget():
    """나간 방을 내 목록에서 치운다 (추억 보관함만 지운다 — 방과 다른 사람 기록은 그대로)."""
    user_id, _role = get_caller()
    body = request.get_json(silent=True) or {}
    room_id = (body.get("room_id") or "").strip()
    if not room_id:
        return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
    conn = get_db()
    try:
        cur = conn.execute(
            "DELETE FROM room_left_archives WHERE room_id = ? AND user_id = ?",
            (room_id, user_id),
        )
        conn.commit()
        if not cur.rowcount:
            return jsonify(ok=False, error="치울 나간 방이 없어요."), 404
        return jsonify(ok=True, removed="archive", room_id=room_id, now=now_ms())
    finally:
        conn.close()

@app.post("/api/room/move")
def room_move():
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    raw_room_id = (body.get("room_id") or "").strip()
    if not raw_room_id and role != "member":
        return jsonify(ok=False, error="방을 먼저 선택해 주세요."), 400
    try:
        x = float(body.get("x"))
        y = float(body.get("y"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="좌표가 올바르지 않습니다."), 400
    if x != x or y != y:
        return jsonify(ok=False, error="좌표가 올바르지 않습니다."), 400
    x = round(clamp01(x), 4)
    y = round(clamp01(y), 4)
    now = now_ms()

    conn = get_db()
    try:
        row = resolve_room(conn, raw_room_id, user_id, role)
        if row is None:
            return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
        room_id = row["room_id"]
        conn.execute(
            """
            INSERT INTO room_avatars (room_id, user_id, x, y, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(room_id, user_id) DO UPDATE SET
                x = excluded.x, y = excluded.y, updated_at = excluded.updated_at
            """,
            (room_id, user_id, x, y, now),
        )
        conn.commit()
        return jsonify(ok=True, room_id=room_id, x=x, y=y, updated_at=now)
    finally:
        conn.close()

@app.post("/api/room/space")
def room_space():
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    raw_room_id = (body.get("room_id") or "").strip()
    if not raw_room_id and role != "member":
        return jsonify(ok=False, error="방을 먼저 선택해 주세요."), 400

    conn = get_db()
    try:
        row = resolve_room(conn, raw_room_id, user_id, role)
        if row is None:
            return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
        room_id = row["room_id"]
        key = space_key_for(row)
        now = now_ms()
        ensure_space(conn, key, now)
        current = conn.execute(
            "SELECT room_title, notice, props_json FROM room_spaces WHERE room_id = ?",
            (key,),
        ).fetchone()
        room_title = (current["room_title"] if current else "") or ""
        notice = (current["notice"] if current else "") or ""
        props_json = (current["props_json"] if current else "[]") or "[]"

        if "room_title" in body:
            value = body.get("room_title")
            room_title = (value or "").strip()[:40] if isinstance(value, str) else ""
        if "notice" in body:
            value = body.get("notice")
            notice = (value or "").strip()[:200] if isinstance(value, str) else ""
        if "props" in body:
            try:
                props_json = normalize_props(body.get("props"))
            except ValueError as exc:
                return jsonify(ok=False, error=str(exc)), 400
        theme_id = THEME_ID
        if "theme_id" in body:
            wanted = body.get("theme_id")
            if isinstance(wanted, str) and wanted in THEME_IDS:
                theme_id = wanted

        conn.execute(
            """
            UPDATE room_spaces
            SET theme_id = ?, room_title = ?, notice = ?, props_json = ?, updated_at = ?
            WHERE room_id = ?
            """,
            (theme_id, room_title, notice, props_json, now, key),
        )
        conn.commit()
        space_row = conn.execute(
            "SELECT room_id, theme_id, room_title, notice, props_json, updated_at FROM room_spaces WHERE room_id = ?",
            (key,),
        ).fetchone()
        return jsonify(ok=True, room_id=room_id, space=space_payload(space_row))
    finally:
        conn.close()

@app.post("/api/send")
def send():
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    text = (body.get("text") or "").strip()
    raw_room_id = (body.get("room_id") or "").strip()
    client_msg_id = (body.get("client_msg_id") or "").strip() or None
    raw_emotion = body.get("emotion")
    emotion = raw_emotion if raw_emotion in EMOTIONS else None
    raw_card = body.get("card")
    card = None
    if raw_card is not None:
        card = clean_card(raw_card)
        if card is None:
            return jsonify(ok=False, error="카드 내용을 확인해 주세요. (분류·제목이 필요해요)"), 400
    card_json = json.dumps(card, separators=(",", ":"), ensure_ascii=False) if card else ""

    # 카드만 보내도 되고, 글과 함께 보내도 된다. 글 없이 카드만 오면 목록·알림용 짧은 글을 남긴다.
    if not text and card:
        text = (CARD_META[card["category"]]["badge"] + " " + card["title"]).strip()

    if not text:
        return jsonify(ok=False, error="보낼 말을 입력해 주세요."), 400

    now = int(time.time() * 1000)
    conn = get_db()
    try:
        pref = conn.execute(
            "SELECT display_name FROM user_prefs WHERE user_id = ?", (user_id,)
        ).fetchone()
        name = (pref["display_name"] if pref else "").strip()
        if not name:
            name = (body.get("name") or "").strip()[:24]
            if not name:
                return jsonify(ok=False, error="먼저 내 이름을 설정해 주세요."), 400
            conn.execute(
                """
                INSERT INTO user_prefs (user_id, display_name) VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET display_name = excluded.display_name
                """,
                (user_id, name),
            )

        if not raw_room_id:
            if role != "member":
                return jsonify(ok=False, error="왼쪽에서 대화할 상대를 선택해 주세요."), 400
        row = resolve_room(conn, raw_room_id, user_id, role)
        if row is None:
            # 나간 방(추억 보관함)에는 말을 보낼 수 없다 — 보고만 할 수 있다
            if archive_of(conn, raw_room_id, user_id) is not None:
                return jsonify(
                    ok=False, error="나간 방에는 메시지를 보낼 수 없어요.", is_left=True
                ), 403
            # 들어온 방이 없는 멤버는 코드로 먼저 입장해야 한다. (방을 만들어 주지 않는다)
            if role != "owner":
                return jsonify(ok=False, error="방 코드로 먼저 입장해 주세요."), 403
            return jsonify(ok=False, error="해당 대화방을 찾을 수 없습니다."), 404
        room_id = row["room_id"]

        host = row["host_user_id"] or ""
        if is_group_room(row):
            sender_role = "host" if user_id == host else "member"
            conn.execute("UPDATE rooms SET updated_at = ? WHERE room_id = ?", (now, room_id))
        elif host:
            sender_role = "host" if user_id == host else "guest"
            conn.execute("UPDATE rooms SET updated_at = ? WHERE room_id = ?", (now, room_id))
        else:
            sender_role = role
            if role == "member":
                # 예전 코드로 들어와 둔 방이면 이름표만 따라 바꾼다. 없는 방은 만들지 않는다.
                existing = conn.execute(
                    "SELECT room_id FROM rooms WHERE room_id = ?", (room_id,)
                ).fetchone()
                if existing:
                    conn.execute(
                        "UPDATE rooms SET label = ?, updated_at = ? WHERE room_id = ?",
                        (name, now, room_id),
                    )
            else:
                conn.execute("UPDATE rooms SET updated_at = ? WHERE room_id = ?", (now, room_id))

        cur = conn.execute(
            """
            INSERT OR IGNORE INTO messages (room_id, sender_id, sender_user_id, sender_role, sender_name, text, emotion, client_msg_id, created_at, positions_json, card_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                room_id,
                user_id,
                user_id,
                sender_role,
                name,
                text,
                emotion,
                client_msg_id,
                now,
                json.dumps(
                    snapshot_positions(conn, row, user_id, role),
                    separators=(",", ":"),
                    ensure_ascii=False,
                ),
                card_json,
            ),
        )
        # 보낸 사람은 방금 쓴 말까지는 읽은 상태가 된다 (내 말이 내 안 읽음으로 잡히지 않게)
        written = cur.lastrowid if getattr(cur, "rowcount", 0) else None
        if not written and client_msg_id:
            got = conn.execute(
                "SELECT id FROM messages WHERE client_msg_id = ?", (client_msg_id,)
            ).fetchone()
            written = int(got["id"]) if got is not None else None
        if written:
            store_read(conn, user_id, room_id, int(written), now)
        conn.commit()

        messages = [
            message_payload(m)
            for m in conn.execute(
                """
                SELECT id, room_id, sender_id, sender_user_id, sender_role, sender_name, text,
                       emotion, created_at, positions_json, card_json
                FROM messages
                WHERE room_id = ?
                ORDER BY id ASC
                """,
                (room_id,),
            ).fetchall()
        ]
        return jsonify(ok=True, room_id=room_id, messages=messages, now=now)
    finally:
        conn.close()
