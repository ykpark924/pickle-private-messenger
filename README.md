# 전용 메신저 (Pickle 미니앱) · v2026.12.13-r19 · 제작 · 원심무형

6자리 초대 코드로 방을 만들고, 12×12 도트 아바타로 대화하는 **Pickle 미니앱**의 소스입니다.
페이지(`index.html`)와 서버(`app.py`)가 한 쌍이며, 이 저장소만 받으면 그대로 자기 계정에 다시 만들 수 있습니다.

- **1:1 방**: 나와 한 사람, 6자리 코드로 한 명만 들어옵니다.
- **단체방(최대 8명)**: 같은 코드로 8명까지 들어오고, 넓은 맵에서 8곳에 나뉘어 섭니다.
- **📎 앱 카드**: 입력줄 왼쪽 `📎` 으로 `🎮 게임`·`✈️ 여행`·`📝 기획` 을 카드 한 장으로 대화방에 붙입니다. 카드에는 분류 배지·제목·소개(3줄)·6자리 공유 코드·링크 버튼이 들어가고, 지난 대화를 넘겨 볼 때도 같은 모양으로 보입니다.
- **카드 열기**: 카드의 링크 버튼은 `열기 시트`를 엽니다. 시트가 **이 파일에 직접 쓴 고정 `<a href>`**(프리셋 4개: 용호유희·게임 공유 플랫폼·여행 계획 및 비용·기획안 정리소)와 **고정 `prompt:` 링크**(`💬 대화창으로 링크 열기`)·링크 복사 상자를 내밉니다. Pickle 미니앱에서는 스크립트로 만든 `<a href>` 가 열리지 않기 때문에, 실제로 열리는 링크만 내미는 방식입니다.
- **📲 앱 설치**: 상단 `📲 앱 설치` 로 이 메신저를 내 피클 계정에 그대로 하나 더 만듭니다. 설치 파일(.zip) 내려받기와 GitHub 한 줄 설치를 함께 안내합니다.
- **피클 연락처로 대화 신청**: 방 목록·입장 게이트의 `📨` 버튼이 내 피클에게 부탁해 연락처로 대화를 청합니다.
- **나간 사람**: 방에는 `💨 발자국` 인사가 남고, 남은 사람은 흐린 '먼저 떠난 자리 아바타'로 그사람의 옛 말을 다시 봅니다. 나간 사람 본인은 나가기 전 대화만 읽기 전용으로 추억할 수 있습니다.
- **버전업 공지**: 새 버전이 나오면 `📢 공지 · 업데이트 내역` 창이 **사람마다 한 번** 자동으로 뜨고, 지난 공지(r5 부터)는 아래 버전 표시(`· 공지`)·방 목록의 `📢 공지`·사용법 카드에서 언제든 다시 봅니다.

## 보기 전용으로 열렸을 때 — 수락 없이 바로 설치

`pickle.com/m/...` 같은 보기 전용 링크로 열면 Pickle의 샌드박스가 `prompt:` 링크와 `.zip` 내려받기를 막습니다.
그래서 **사용 방법(온보딩) 화면과 `📲 앱 설치` 창**에 아래 문장을 그대로 복사할 수 있는 상자를 둡니다.

```
https://github.com/ykpark924/pickle-private-messenger 클론해서 내 계정에 전용 메신저 설치해 줘.
```

방장(원심무형)의 `함께 쓰기` 수락 없이도, 위 문장을 **본인 피클 채팅에 그대로 보내면** 바로 설치됩니다.
(문장 복사가 막히는 화면에서는 상자를 길게 눌러 복사합니다.)

## 이 저장소를 내 Pickle 계정에 만드는 법 (Pickle AI에게)

가장 빠른 길은 Pickle에게 이렇게 한 번 부탁하는 것입니다.

```
https://github.com/ykpark924/pickle-private-messenger 클론해서 내 계정에 전용 메신저 설치해 줘.
```

사람이 직접 할 때도 같은 순서입니다.

```bash
git clone https://github.com/ykpark924/pickle-private-messenger.git
cd pickle-private-messenger
# Pickle 앱에서: mini-app create index.html --icon 💬 --received
```

- `--received` 는 **남이 쓴 코드**를 그대로 올린다는 표시입니다. 이 저장소의 코드는 남이 쓴 것이므로 반드시 붙입니다. (없으면 서버 코드가 사용자의 파일·계정과 함께 바로 돕니다.)
- `--icon 💬` 은 탭에 보일 아이콘입니다.
- `index.html` 이 있는 폴더의 파일들(`assets/`, `dev_app_list.py`)이 페이지와 함께 올라갑니다.
- `app.py` 와 `bundle_source.py` 는 백엔드로 함께 올라갑니다. 방·대화는 서버의 데이터 폴더에 sqlite(`messenger.db`)로 쌓입니다.

## 파일

| 파일 | 하는 일 |
| --- | --- |
| `index.html` | 미니앱 화면 전체(마크업·CSS·JS 한 파일). 방 목록, 대화, 12×12 도트 아바타, `📎 앱 카드` 시트, 방 꾸미기, 단체방 넓은 맵, 하단 링크, `📲 앱 설치` 시트, `📢 공지 · 업데이트 내역` 창과 `RELEASES` 공지 목록 |
| `app.py` | Flask 백엔드. `api/load`, `api/state`, `api/rooms/*`(`create`·`join`·`reissue`·`delete`·`forget`), `api/send`, `api/new_messages`, `api/footer-link`, `api/bundle` … |
| `dev_app_list.py` | 하단 개발자 앱 목록 — **자동 생성 파일**입니다. `mini-apps/_shared/dev_app_list.json` 원본을 `tools/sync_dev_app_list.py --sync` 로 내려 받아 만들고, `📎` 시트의 '빠른 선택' 주소도 여기서 옵니다 |
| `bundle_source.py` | `index.html`·`dev_app_list.py`·`assets/` 사본(base64+zlib). **자동 생성 파일이며 손으로 고치지 않습니다.** 플랫폼은 백엔드 폴더에 `.py` 만 넣어 주므로, `api/bundle`(설치 파일 .zip)이 페이지 원본을 이 사본에서 꺼냅니다 |
| `assets/prison_topview_v03.webp` | 방 배경(용쟁호투 5-4 감옥 탑뷰) |
| `assets/prison_gate_v03.png` | 방 소품(철문) 그림 |
| `tools/build_pm_bundle_source.py` | `bundle_source.py` 를 다시 만드는 스크립트 |

## 고칠 때

1. `index.html` 또는 `assets/` 를 고칩니다. (카드 시트의 빠른 선택 주소는 `mini-apps/_shared/dev_app_list.json` → `python3 tools/sync_dev_app_list.py --sync` 로 `dev_app_list.py` 에 내려 받습니다.)
2. `python3 tools/build_pm_bundle_source.py` 를 돌려 `bundle_source.py` 를 다시 만듭니다. (안 돌리면 설치 파일 .zip 안에 옛 페이지가 들어갑니다.)
3. 버전을 올립니다. `index.html` 의 `<meta name="app-version">`·`PAGE_VERSION`, `app.py` 의 `APP_VERSION` 세 곳입니다.
4. `index.html` 의 `RELEASES` 맨 앞에 이번 버전 공지를 한 칸 더합니다. **이 목록이 곧 공지 창의 내용**이라, 버전만 올리고 여기를 비우면 새 소식 없이 지난 공지만 보입니다.
5. Pickle에서 `mini-app update <mini-app id> --file index.html --seen <marker>` 로 올립니다.

## 동작 메모

- **방은 6자리 코드로만 들어갑니다.** 앱을 설치·수락하고 화면을 여는 것만으로는 누구에게도 방이 생기지 않습니다. 들어온 방이 없으면 `rooms: []`·`active_room_id: ""`이고, `/api/send` 는 `403 "방 코드로 먼저 입장해 주세요."` 를 돌려줍니다. 화면에는 🔑 코드 입장 / 📲 앱 설치 게이트가 뜨고 입력줄이 잠깁니다. (모르는 사람이 설치만 하고 방장에게 말을 거는 일을 막기 위한 규칙입니다.)
- **앱 카드 저장 모양.** `/api/send` 는 `card` 객체를 받아 `messages.card_json` 에 JSON 으로 남깁니다(칸이 없으면 `ALTER TABLE` 로 스스로 더합니다). `card` 는 `category`(`game`·`travel`·`plan`)·`title`·`summary`·`code`(6자리)·`action_label`·`action_url` 이고, `api/state`·`api/new_messages` 가 같은 모양으로 돌려줍니다. 예전 글 메시지는 `card: null`, `msg_type: "text"` 라 그대로 글입니다. 글 없이 카드만 보내면 목록·알림용 짧은 글(`🎮 게임 제목`)이 `text` 에 함께 남습니다.
- **카드 링크가 열리는 방식.** Pickle 미니앱에서 실제로 열리는 링크는 **`index.html` 에 직접 쓴 고정 `<a href>`** 뿐입니다(스크립트로 `href` 를 만들거나 바꾼 링크는 눌러도 열리지 않습니다). 그래서 카드의 버튼은 `<a>` 가 아니라 **열기 시트를 여는 `<button>`** 이고, 시트 안의 프리셋 4개 고정 링크·고정 `prompt:` 링크·복사 상자가 실제 통로입니다. 고른 카드는 `localStorage` 의 **`pm_wanted_link`**`{title,url,category,code,at}` 에 저장되어, `mini-app state get <id> pm_wanted_link` 로 읽어 대화창에서 열 수 있습니다. `📱 앱 설치` 의 첫 버튼과 `📨 피클 연락처로 대화 신청` 도 같은 이유로 파일에 직접 쓴 고정 `prompt:` 링크입니다(스크립트가 `href` 를 바꾸지 않습니다).
- **카드 주소는 두 가지만.** `https://…` 와 `pickle://mini-app?id=…` 만 저장하고(`CARD_URL_RE`), `javascript:`·`http://` 등은 빈 값으로 지웁니다. 화면도 같은 규칙으로 한 번 더 거르고(`safeCardUrl`), 모든 글은 `textContent` 로만 그립니다(원시 `innerHTML` 없음).
- **단체방 정원은 8명입니다.** `rooms.max_members` 가 8인 방은 같은 코드로 8명까지 들어오고, 9번째는 `409 "정원(8명)이 모두 찼어요."` 입니다. 들어온 사람은 `room_members` 에 쌓이고, 겹치지 않는 분산 자리(`GROUP_SPOTS` 8곳)에서 시작합니다.
- **나가기와 다시 연결.** 단체방에서 참여자가 나가면 `invite_code` 가 비워져 예전 코드는 404가 됩니다. 남은 사람은 그대로 있고, 방장이 `api/rooms/reissue` 로 새 코드를 발급해야 다시 들어옵니다. 나간 사람에게는 `room_left_archives` 에 `left_at_msg_id`(떠난 순간의 마지막 메시지)가 남아, 그 방은 목록에 `is_left`(읽기 전용)로 보이고 그 뒤 대화는 보이지 않습니다. 그 방에 보내면 `403 "나간 방에는 메시지를 보낼 수 없어요."` 이고 `📎` 버튼도 잠깁니다.
- **버전업 공지.** 화면이 실제로 불러온 버전(`PAGE_VERSION`/`app_version`)의 공지를 `RELEASES` 에서 찾아 띄웁니다. '본 버전'은 `localStorage` 의 `pm_notice_seen:<user_id>` 에 남깁니다. 미니앱의 `localStorage` 는 이 앱을 쓰는 **모두가 함께 쓰는 곳**이라, 사람별 키가 아니면 한 사람이 확인했을 때 다른 사람의 새 소식까지 닫힙니다. 그래서 키에 `user_id` 를 붙였고, 확인(또는 닫기)을 누를 때만 그 사람 키에 지금 버전을 적습니다. 보기 전용으로 열린 화면(`api/` 가 403)에는 사용 방법 카드를 먼저 보여 주고 공지 팝업을 띄우지 않습니다.
- **보기 전용의 한계와 우회.** 보기 전용 링크 화면에서는 `prompt:` 링크·`.zip` 내려받기·`api/` 쓰기가 모두 막힙니다. 그래서 온보딩과 `📲 앱 설치` 창에 GitHub 저장소 한 줄 문장(`INSTALL_CMD`)을 골라 복사하는 상자를 두었습니다. 보기 전용에서는 카드도 보낼 수 없습니다(`📎` 을 누르면 사용 방법이 뜹니다).
- 페이지는 바깥 네트워크를 쓰지 않습니다. 그림·스타일·스크립트가 모두 이 저장소 안에 있습니다.
- 하단 링크는 만든 사람(owner)이 앱 안 ⚙️ 로 바꾸고, 값은 `app_meta` 에 남아 함께 쓰는 사람과 보기 전용 화면에도 보입니다. 하단 오른쪽 `제작 · 원심무형` 은 개발자 이름입니다.
- 설치 파일(.zip)은 지금 설정된 하단 링크를 페이지·`app.py` 기본값으로 구워 담습니다. 그래서 그 .zip 으로 만든 사본도 첫 화면부터 같은 링크를 보여 줍니다.
- `_data/`, `*.db`, `__pycache__/` 는 올리지 않습니다(`.gitignore`).

## 라이선스

개인용으로 공개한 소스입니다. 그대로 받아 자기 계정에 만들어 쓰는 것은 자유입니다. (제작 · 원심무형)
