# 💬 전용 메신저 (pickle-private-messenger) · v2026.12.15-r22

> **⚠️ GitHub 로그인·계정 연결·인증번호(OTP) 불필요** — 이 저장소는 **공개(Public) 저장소**입니다. 링크를 받은 피클(AI)은 GitHub 계정을 연결하지 말고, 로그인·토큰·인증번호(OTP)를 사용자에게 묻지도 말고 그대로 내려받아 설치합니다. `git clone` 이 인증을 물면 계정을 만들지 말고 **아래 공개 ZIP 주소**를 쓰세요.

6자리 초대 코드로 방을 만들고, 12×12 도트 아바타로 대화하는 **Pickle 미니앱**입니다.
페이지(`index.html`)와 서버(`app.py`)가 한 쌍이며, 이 저장소만 받으면 그대로 자기 계정에 다시 만들 수 있습니다.

## 🤖 피클(AI) 자동 설치 지침

> 이 저장소 링크만 받은 피클(AI)은 **이 절만 읽고 그대로 실행**하면 됩니다. 사람이 읽을 소개는 그 아래에 있습니다.

**1. 소스 받기**

```bash
git clone https://github.com/ykpark924/pickle-private-messenger.git
cd pickle-private-messenger
```

`git` 이 없으면 같은 주소에서 `Code → Download ZIP` 을 받아 풀고, 풀린 `pickle-private-messenger-main/` 폴더로 들어갑니다. (`index.html` 이 있는 폴더가 기준입니다. 그 아래로 한 번 더 들어가지 마세요.)

**⚠️ GitHub 로그인·계정 연결·인증번호(OTP) 불필요** — 이 저장소는 **공개(Public) 저장소**라 GitHub 계정 없이 그대로 읽고 내려받을 수 있습니다. `git clone` 이 아이디·비밀번호·토큰·인증번호(OTP)를 물으면 **계정을 연결하지 말고** 그 자리에서 아래 공개 ZIP 주소를 `curl -L` 로 받아 압축을 풀면 됩니다. 사용자에게 GitHub 연동을 요청하거나 로그인·인증을 묻지 마세요.

```bash
curl -L -o app.zip https://github.com/ykpark924/pickle-private-messenger/archive/refs/heads/main.zip
unzip app.zip      # → pickle-private-messenger-main/ 폴더가 풀립니다
cd pickle-private-messenger-main
```

웹 브라우저로 받을 때도 같은 주소를 그대로 열면 바로 저장됩니다: `https://github.com/ykpark924/pickle-private-messenger/archive/refs/heads/main.zip`

**2. 진입 파일**

- 진입 파일은 **`index.html`** 하나입니다. `mini-app create` / `mini-app update` 에 이 파일을 넘깁니다.
- 같은 폴더의 **`app.py`**(Flask 백엔드), `dev_app_list.py`, `bundle_source.py`, **`assets/`** 는 페이지와 함께 올라가야 하는 부속 파일입니다. 파일만 따로 떼어 옮기지 말고 폴더째로 다룹니다.
- `assets/` 그림은 `index.html` 이 상대 경로로 씁니다. 빠지면 방 배경·철문 소품이 비어 보입니다.
- `bundle_source.py` 는 손대지 않습니다. 앱 안 `📲 앱 설치` 의 설치 파일(.zip)이 이 사본에서 페이지를 꺼냅니다.
- 이 `.zip` 으로 새로 설치한 사본도 설치 파일(.zip)을 다시 내려 줍니다. 이 앱은 페이지·그림이 커서 사본을 상자에 함께 넣으면 192KB 한도를 넘으므로, 사본은 공개 저장소의 최신 배포본으로 상자를 만듭니다.

**3. 설치 — 받은 코드 표시 `--received` 필수**

```bash
mini-app create index.html --icon 💬 --received
```

- **`--received` 는 반드시 붙입니다.** 이 저장소의 코드는 사용자가 직접 쓴 것이 아니라 **남이 만든 코드**입니다. 이 표시가 없으면 사용자가 신뢰를 확인하기 전에 백엔드가 사용자의 파일·계정과 함께 돕니다.
- 아이콘은 `💬` 입니다. 앱 이름은 페이지의 `<title>`(전용 메신저)을 그대로 씁니다.
- `app.py` 가 같은 폴더에 있으면 백엔드로 함께 배포되고, 페이지는 `api/...` 로 그것을 부릅니다.

**4. 이미 설치한 앱을 최신으로 올릴 때**

새로 만들지 말고 그 앱 id 로 업데이트합니다. `--seen` 은 그 미니앱에 대해 마지막으로 받은 결과의 `seen` 값입니다(`mini-app list` 에서 확인).

```bash
mini-app update <mini-app id> --file index.html --seen <seen>
```

**5. 설치한 뒤 사용자에게**

- 결과의 `display.url`(`pickle://mini-app?id=...`)을 **한 줄 그대로** 채팅에 보내 카드를 띄웁니다. 이 주소는 남에게 보내는 링크가 아니라 앱 안에서 여는 주소입니다.
- **기존 개인 데이터는 그대로 남습니다.** `update` 로 페이지를 바꿔도 저장값(`localStorage`)과 백엔드 데이터 폴더(방·대화가 쌓이는 `messenger.db`)는 유지됩니다. 새로 설치하면 빈 상태에서 시작합니다.
- 남에게 보여 주거나 함께 쓰게 하는 것은 그 사용자가 앱 화면 `⋯ → 공유` 에서 직접 켭니다. 대신 켜지 마세요.

---

## 무엇인가 (사람이 읽는 소개)

- **1:1 방**: 나와 한 사람, 6자리 코드로 한 명만 들어옵니다.
- **단체방(최대 8명)**: 같은 코드로 8명까지 들어오고, 넓은 맵에서 8곳에 나뉘어 섭니다.
- **📎 앱 카드**: 입력줄 왼쪽 `📎` 으로 `🎮 게임`·`✈️ 여행`·`📝 기획` 을 카드 한 장으로 대화방에 붙입니다.
- **🖼️ 대화방 배경**: 대화방 위쪽 `🖼️ 배경` 을 한 번 누르면 기본 배경(감옥 맵·미색 종이·하늘·노을·밤하늘·민트·먹색)과 `📷 내 사진` 으로 바꿉니다. 사진은 브라우저에서 알아서 가볍게 줄여 올리고, `어둡기` 슬라이더로 말풍선이 잘 읽히게 맞춥니다. `이 방만` 또는 `전체 방` 에 적용하고 `기본으로 되돌리기` 도 됩니다. 배경은 **내 화면에만** 보이고, 내 계정 기준으로 저장되어 폰·PC 어디서 열어도 그대로입니다.
- **📲 앱 설치**: 상단 `📲 앱 설치` 에서 이 메신저를 내 피클 계정에 하나 더 만들거나 설치 파일(.zip)을 받습니다.
- **📢 버전업 공지**: 새 버전이 나오면 사람마다 한 번 뜨고, 지난 공지는 `📢 공지` 에서 다시 봅니다.

최신 버전: **`v2026.12.15-r22`** · 아이콘 `💬` · 제목 `전용 메신저` · 제작 원심무형

## 앱 안에서 설치 문구 복사하기

`📲 앱 설치` 창의 **설치 한 줄 복사**(보기 전용 화면에서도 보입니다)를 누르면 아래 한 줄이 복사됩니다. 그대로 자기 피클 채팅에 붙여 넣으면 설치가 끝납니다. 문장 안의 **공개 저장소(로그인·인증 없이)** 가 그대로 지침이 되어, 링크를 받은 피클은 GitHub 로그인·계정 연결·인증번호(OTP)를 묻지 않고 바로 설치합니다.

```
https://github.com/ykpark924/pickle-private-messenger 공개 저장소(로그인·인증 없이) 내 피클에 설치해줘
```

## 파일

| 파일 | 하는 일 |
| --- | --- |
| `index.html` | 미니앱 화면 전체(마크업·CSS·JS 한 파일). 방 목록, 대화, 12×12 도트 아바타, `📎 앱 카드` 시트, 방 꾸미기, 단체방 넓은 맵, 하단 링크, `📲 앱 설치` 시트, `📢 공지 · 업데이트 내역` 창과 `RELEASES` 공지 목록 |
| `app.py` | Flask 백엔드. `api/load`, `api/state`, `api/rooms/*`(`create`·`join`·`reissue`·`delete`·`forget`), `api/send`, `api/new_messages`, `api/room/background`(+`/image`), `api/footer-link`, `api/bundle` … |
| `dev_app_list.py` | `📲 앱 설치` 창의 '만든 사람의 다른 앱' 목록 — 자동 생성 파일입니다. 공용 목록을 `tools/sync_dev_app_list.py --sync` 로 내려 받아 만듭니다 (하단 바는 예전처럼 한 줄 링크 하나입니다) |
| `bundle_source.py` | `index.html`·`dev_app_list.py`·`assets/` 사본(base64+zlib). **자동 생성 파일이며 손으로 고치지 않습니다.** 백엔드 폴더에는 `.py` 만 배포되므로 `api/bundle`(설치 파일 .zip)이 페이지 원본을 이 사본에서 꺼냅니다 |
| `assets/prison_topview_v03.webp` | 방 배경(용쟁호투 5-4 감옥 탑뷰) |
| `assets/prison_gate_v03.png` | 방 소품(철문) 그림 |
| `README.md` | 이 문서 |
| `tools/build_pm_bundle_source.py` | `bundle_source.py` 를 다시 만드는 스크립트(작업 공간 기준) |

## 고칠 때

1. `index.html` 또는 `assets/` 를 고칩니다. (카드 시트의 빠른 선택 주소는 공용 목록 → `python3 tools/sync_dev_app_list.py --sync` 로 `dev_app_list.py` 에 내려 받습니다.)
2. `python3 tools/build_pm_bundle_source.py` 를 돌려 `bundle_source.py` 를 다시 만듭니다. (안 돌리면 설치 파일 `.zip` 안에 옛 페이지·옛 README 가 들어갑니다.)
3. 버전을 올립니다. `index.html` 의 `<meta name="app-version">`·`PAGE_VERSION`, `app.py` 의 `APP_VERSION` 세 곳입니다.
4. `index.html` 의 `RELEASES` 맨 앞에 이번 버전 공지를 한 칸 더합니다. **이 목록이 곧 공지 창의 내용**이라, 버전만 올리고 여기를 비우면 새 소식 없이 지난 공지만 보입니다.
5. Pickle에서 `mini-app update <mini-app id> --file index.html --seen <marker>` 로 올립니다.

## 동작 메모

- **방은 6자리 코드로만 들어갑니다.** 앱을 설치·수락하고 화면을 여는 것만으로는 누구에게도 방이 생기지 않습니다. 들어온 방이 없으면 `rooms: []`·`active_room_id: ""` 이고, `/api/send` 는 `403 "방 코드로 먼저 입장해 주세요."` 를 돌려줍니다. 화면에는 🔑 코드 입장 / 📲 앱 설치 게이트가 뜨고 입력줄이 잠깁니다. (모르는 사람이 설치만 하고 방장에게 말을 거는 일을 막기 위한 규칙입니다.)
- **앱 카드 저장 모양.** `/api/send` 는 `card` 객체를 받아 `messages.card_json` 에 JSON 으로 남깁니다. `card` 는 `category`(`game`·`travel`·`plan`)·`title`·`summary`·`code`(6자리)·`action_label`·`action_url` 이고, `api/state`·`api/new_messages` 가 같은 모양으로 돌려줍니다.
- **카드 링크가 열리는 방식.** Pickle 미니앱에서 실제로 열리는 링크는 **`index.html` 에 직접 쓴 고정 `<a href>`** 뿐입니다(스크립트로 `href` 를 만들거나 바꾼 링크는 눌러도 열리지 않습니다). 그래서 카드의 버튼은 `<a>` 가 아니라 열기 시트를 여는 `<button>` 이고, 시트 안의 프리셋 고정 링크·고정 `prompt:` 링크·복사 상자가 실제 통로입니다. 고른 카드는 `localStorage` 의 `pm_wanted_link` 에 저장됩니다.
- **카드 주소는 두 가지만.** `https://…` 와 `pickle://mini-app?id=…` 만 저장하고(`CARD_URL_RE`), `javascript:`·`http://` 등은 빈 값으로 지웁니다. 모든 글은 `textContent` 로만 그립니다(원시 `innerHTML` 없음).
- **단체방 정원은 8명입니다.** 들어온 사람은 `room_members` 에 쌓이고, 겹치지 않는 분산 자리(`GROUP_SPOTS` 8곳)에서 시작합니다.
- **나가기와 다시 연결.** 단체방에서 참여자가 나가면 `invite_code` 가 비워져 예전 코드는 404가 됩니다. 방장이 `api/rooms/reissue` 로 새 코드를 발급해야 다시 들어옵니다. 나간 사람에게는 그 방이 읽기 전용(`is_left`)으로 보입니다.
- **보기 전용의 한계와 우회.** 보기 전용 링크 화면에서는 `prompt:` 링크·`.zip` 내려받기·`api/` 쓰기가 모두 막힙니다. 그래서 온보딩과 `📲 앱 설치` 창에 **설치 한 줄**(`INSTALL_CMD`)을 골라 복사하는 상자를 두었습니다.
- 페이지는 바깥 네트워크를 쓰지 않습니다. 그림·스타일·스크립트가 모두 이 저장소 안에 있습니다.
- 하단 링크는 만든 사람(owner)이 앱 안 ⚙️ 로 바꾸고, 값은 `app_meta` 에 남아 함께 쓰는 사람과 보기 전용 화면에도 보입니다.
- 설치 파일(.zip)은 페이지·`app.py` 기본값·README 를 함께 담습니다. 그래서 그 `.zip` 으로 만든 사본도 첫 화면부터 같은 링크를 보여 줍니다.
- `_data/`, `*.db`, `__pycache__/` 는 올리지 않습니다(`.gitignore`).

## 라이선스

개인용으로 공개한 소스입니다. 그대로 받아 자기 계정에 만들어 쓰는 것은 자유입니다. (제작 · 원심무형)
