# 전용 메신저 (Pickle 미니앱) · v2026.12.13-r15

6자리 초대 코드로 방을 만들고, 12×12 도트 아바타로 대화하는 **Pickle 미니앱**의 소스입니다.
페이지(`index.html`)와 서버(`app.py`)가 한 쌍이며, 이 저장소만 받으면 그대로 자기 계정에 다시 만들 수 있습니다.

## 이 저장소를 내 Pickle 계정에 만드는 법 (Pickle AI에게)

가장 빠른 길은 Pickle에게 이렇게 한 번 부탁하는 것입니다.

```
이 저장소(https://github.com/ykpark924/pickle-private-messenger)를 클론한 뒤,
mini-app create index.html --icon 💬 --received 로 내 계정에 '전용 메신저' 미니앱을 만들어 줘.
```

사람이 직접 할 때도 같은 순서입니다.

```bash
git clone https://github.com/ykpark924/pickle-private-messenger.git
cd pickle-private-messenger
# Pickle 앱에서: mini-app create index.html --icon 💬 --received
```

- `--received` 는 **남이 쓴 코드**를 그대로 올린다는 표시입니다. 이 저장소의 코드는 남이 쓴 것이므로 반드시 붙입니다. (없으면 서버 코드가 사용자의 파일·계정과 함께 바로 돕니다.)
- `--icon 💬` 은 탭에 보일 아이콘입니다.
- `index.html` 이 있는 폴더의 파일들(`assets/`)이 페이지와 함께 올라갑니다.
- `app.py` 와 `bundle_source.py` 는 백엔드로 함께 올라갑니다. 방·대화는 서버의 데이터 폴더에 sqlite(`messenger.db`)로 쌓입니다.

## 파일

| 파일 | 하는 일 |
| --- | --- |
| `index.html` | 미니앱 화면 전체(마크업·CSS·JS 한 파일). 방 목록, 대화, 12×12 도트 아바타, 방 꾸미기, 하단 링크, 자체 빌드 시트 |
| `app.py` | Flask 백엔드. `api/load`, `api/state`, `api/rooms/*`, `api/send`, `api/new_messages`, `api/footer-link`, `api/bundle` … |
| `bundle_source.py` | `index.html`·`assets/` 사본(base64+zlib). **자동 생성 파일이며 손으로 고치지 않습니다.** 플랫폼은 백엔드 폴더에 `.py` 만 넣어 주므로, `api/bundle`(설치 파일 .zip)이 페이지 원본을 이 사본에서 꺼냅니다 |
| `assets/prison_topview_v03.webp` | 방 배경(용쟁호투 5-4 감옥 탑뷰) |
| `assets/prison_gate_v03.png` | 방 소품(철문) 그림 |
| `tools/build_pm_bundle_source.py` | `bundle_source.py` 를 다시 만드는 스크립트 |

## 고칠 때

1. `index.html` 또는 `assets/` 를 고칩니다.
2. `python3 tools/build_pm_bundle_source.py` 를 돌려 `bundle_source.py` 를 다시 만듭니다. (안 돌리면 설치 파일 .zip 안에 옛 페이지가 들어갑니다.)
3. 버전을 올립니다. `index.html` 의 `<meta name="app-version">`·`PAGE_VERSION`, `app.py` 의 `APP_VERSION` 세 곳입니다.
4. Pickle에서 `mini-app update <mini-app id> --file index.html --seen <marker>` 로 올립니다.

## 동작 메모

- **방은 6자리 코드로만 들어갑니다.** 앱을 설치·수락하고 화면을 여는 것만으로는 누구에게도 방이 생기지 않습니다. 들어온 방이 없으면 `rooms: []`·`active_room_id: ""`이고, `/api/send` 는 `403 "방 코드로 먼저 입장해 주세요."` 를 돌려줍니다. 화면에는 🔑 코드 입장 / 🚀 자체빌드 게이트가 뜨고 입력줄이 잠깁니다. (모르는 사람이 설치만 하고 방장에게 말을 거는 일을 막기 위한 규칙입니다.)
- 페이지는 바깥 네트워크를 쓰지 않습니다. 그림·스타일·스크립트가 모두 이 저장소 안에 있습니다.
- 하단 링크는 만든 사람(owner)이 앱 안 ⚙️ 로 바꾸고, 값은 `app_meta` 에 남아 함께 쓰는 사람과 보기 전용 화면에도 보입니다.
- 설치 파일(.zip)은 지금 설정된 하단 링크를 페이지·`app.py` 기본값으로 구워 담습니다. 그래서 그 .zip 으로 만든 사본도 첫 화면부터 같은 링크를 보여 줍니다.
- `_data/`, `*.db`, `__pycache__/` 는 올리지 않습니다(`.gitignore`).

## 라이선스

개인용으로 공개한 소스입니다. 그대로 받아 자기 계정에 만들어 쓰는 것은 자유입니다.
