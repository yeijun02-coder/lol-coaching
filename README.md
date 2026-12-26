# LOL 코칭 (LineCoach) — 롤 PC 실시간 코치

리그 오브 레전드(PC)를 하면서 화면 위 작은 창으로 **"지금 싸워라 / 지금은 참아라"**를 알려 주는 Windows용 코치 프로그램입니다.
**라이엇 공식 Live Client Data API(`https://127.0.0.1:2999/liveclientdata/allgamedata`)를 읽기만** 해서 계산하며,
메모리 읽기·입력 주입·오토마우스·스크립트 등 게임을 조작하는 기능은 전혀 없습니다.

- 요금제: **3일 무료 체험 · 이후 월 15,000원** (Gumroad 구독 + 라이선스 키)
- 구성: PC 앱(Python/tkinter) `app/` + 홈페이지에 바로 올리는 정적 웹 `web/` + 이 README

---

## 1. 폴더 구조

```
lol-coach/
├─ README.md                ← 이 파일
├─ app/                     ← PC 앱 (Windows에서 실행)
│  ├─ run.bat               ← 실행: run.bat  /  데모: run-demo.bat
│  ├─ main.py
│  ├─ config.json           ← Gumroad product_id·구매 링크·키 설정 (사용자별)
│  ├─ coach/                ← 코칭 엔진/UI/음성/로그인/라이선스 모듈
│  ├─ data/                 ← Data Dragon(ko_KR 16.24.1)에서 만든 챔프·아이템·상성 표(JSON)
│  ├─ fixtures/             ← 라이엇 공식 샘플 JSON (목/replay용)
│  ├─ tests/                ← 단위·통합 테스트 (python -m unittest)
│  └─ tools/                ← 데이터 생성 스크립트
└─ web/                     ← 정적 웹 버전 (index.html 열면 끝, 빌드 없음)
   ├─ index.html  styles.css  app.js  config.js
   └─ data/                 ← PC 앱과 같은 데이터(JS 래퍼)
```

---

## 2. 설치·실행 (PC 앱)

1. 이 zip을 풀고 **Python 3.10 이상**을 설치합니다(없을 때만). python.org 공식 설치 파일은 tkinter가 포함되어 있고, 설치 시 **“Add python.exe to PATH”**를 체크하세요.
2. `app\run.bat` 더블 클릭 → **로그인 화면**이 뜹니다.
3. **[3일 무료 체험 시작]** → 메인 오버레이 창이 뜨고, 롤 게임에 들어가면 자동으로 붙습니다.
4. 롤을 창/테두리 없는 창 모드로 두고, 오버레이 창을 원하는 위치로 드래그하세요(항상 위).

추가 실행 방법(명령 프롬프트, `app` 폴더에서):
```
run.bat                         실제 게임 (Live Client Data 읽기 전용)
run-demo.bat                    25분 가상 게임을 30배속으로 재생 (롤 클라이언트 없이 UI 미리보기)
python main.py --mock --headless     데모를 콘솔에서 빠르게 검증
python main.py --mock replay --fixture fixtures\liveclientdata_sample.json --headless
python main.py --mock --record mygame.json     (라이브에서 받은 프레임 저장 → 나중에 replay)
python -m unittest discover -s tests -v        테스트 실행
```
자주 쓰는 옵션: `--no-tts`(음성 끄기), `--no-lcu`(챔프 선택 읽기 끄기), `--state-file 경로`(체험/라이선스 상태 파일 위치), `--force-login`.

---

## 3. 뭐가 진짜 동작하고 뭐가 목인가

| 구분 | 내용 |
|---|---|
| **실제로 동작 (Windows·롤 클라이언트)** | Live Client Data 1초 폴링(읽기 전용), 라인 상대 자동 인식, 오브젝트 타이머·알림, 싸워라/참아라 판단(라인전·한타), 예상 골드 차이, 적 핵심 아이템 완성 알림, 내 구매 타이밍, 와드 알림, TTS(Windows SAPI), 챔프 선택 단계 읽기(lockfile+LCU, 읽기 전용), 전역 단축키, 클릭 통과, 음성 질문(Windows 음성 인식), AI 대화(키 입력 시) |
| **목 데이터로만 검증 (이 저장소 환경)** | 위 로직 전체를 데모(`--mock`)·리플레이와 77개 이상의 자동 테스트로 검증. **실제 LoL 클라이언트 없이 확인한 부분**: Live Client Data 실서버 응답과의 미세한 차이(예: 한국어 클라이언트의 일부 필드), Windows PowerShell 음성 인식/TTS 실제 소리, tkinter 화면 렌더링(리눅스 환경에 Tk 라이브러리가 없어 GUI는 코드·뷰모델 검증과 웹/로직 테스트로 갈음), LCU 챔프 셀렉트 실연결 |
| **키가 있어야 켜짐** | 팀 티어/MMR(라이엇 API 키), AI 음성 대화(Gemini/OpenAI 호환 키) |
| **설정 시 켜짐** | 서버 로그인(Supabase URL/anon key를 넣으면 자동 전환, 없으면 로컬 계정 모드) |

---

## 4. 기능 요약

- **게임 자동 감지·브리핑**: “아리 vs 제드 미드전 시작 — 미니언 옆/뒤 …” + 내 챔프·상대 라이너 자동 인식 (`allPlayers[].position`, 비어 있으면 순서로 추정하고 “(라인 추정)” 표시)
- **지금 싸워라 / 참아라 (핵심)**
  - **라인전 1:1**: 내 체력·마나(activePlayer.championStats), 레벨 차, 예상 골드 차, 상대 사망/부활, 적 정글러 포착(수동 30초 창), 챔프 유형(태그)으로 판단 → 초록 **싸워라** / 빨강 **참아라** 배지 + 이유 한 줄
  - **한타 5:5**: 양 팀 생존 인원·부활 시간, 오브젝트 스폰 임박(45초)/방금 스폰, 팀 예상 골드 차 → **싸워라 / 참아라 / 모여라(오브젝트 30~45초 전)**
  - 음성은 **중요한 순간에만** 짧게(판단이 바뀔 때 25초 간격, 오브젝트 30초 전·스폰, 브리핑). 음성 ON/OFF, 볼륨은 설정에서.
- **오브젝트 타이머**: 드래곤(5:00, 처치 후 5:00)·장로(영혼 4개 이후 6:00)·바론(20:00, 6:00)·전령(15:00, 19:45 소멸)·공허유충(8:00~14:45). 60초/30초 전과 스폰 시 알림. 공허유충은 **처치 여부가 API 이벤트에 없어** 시간대만 표시합니다.
- **예상 골드 차이**: 적 골드 필드가 API에 없어 `아이템 가치 합 + CS×21 + 킬×300 + 어시스트×100 (+ 내 보유 골드)`로 추정, “내가 +380골드 앞 (예상·오차 ±500) · CS +14 · 레벨 +1 · 킬 +0” 형태로 표시. 오차 요인(적 미사용 골드, 셧다운·오브젝트 골드)을 화면에도 명시합니다. **계수는 `app/coach/config.py` 한 곳**에 있습니다(패치가 바뀌면 여기만 수정).
- **상성 픽·포지션·빌드**: Data Dragon 태그(탱커/전사/암살자/마법사/원딜/서폿·근접/원거리·AD/AP)와 직접 쓴 일반 상식 카운터 표(38개 챔프 + 태그별 규칙)로 추천, 근거 한 줄 포함. **통계 기반 승률이 아님**을 화면에 표기. 포지션 코칭은 라인전 서는 자리 + 한타 스탠스(원딜=뒤라인, 암살자=측면 플랭, 탱커=앞라인 등). 같은 분류 테이블(`ChampClass`)을 싸움 판단·스탠스·빌드·상성 추천이 공유합니다.
- **빌드 추천**: 상대 조합의 AD/AP 수, 탱커 수, 회복형 유무로 방어·치유 감소·관통템 2~3개 제안(Data Dragon 아이템 가격·태그).
- **적 핵심 아이템 완성 알림**(완성템 = Data Dragon 기준 2000G 이상·하위템 없음), **내 아이템 구매 가능 알림**, **와드 리마인더(110초)**, **CS 비교 경고**.
- **간단 Q&A 입력창**: “뭐 사요?”, “갱 조심해?”, “용 언제?”, “지금 싸워?”, “골드 차이?”, “어디 서?”, “상성 픽” 등 키워드 규칙 기반. AI 키가 있으면 1~3문장 AI 대화로 답합니다.
- **팀 티어 / MMR 추정**: 라이엇 API 키가 있으면 게임 시작 시 10명의 Riot ID로 티어·LP를 불러 팀 평균 “MMR 추정 점수”를 표시(아래 5장).
- **음성 대화**: 오른쪽 Ctrl을 **누르고 말하면** 질문 인식 → Q&A → TTS. 음성 인식이 없으면 텍스트 입력으로.
- **로그인/회원가입**: 첫 화면. 이메일+라이선스 키(구독 키) 로그인, 3일 무료 체험 시작, 구독 링크, 회원가입 탭(이메일·비밀번호·비밀번호 확인·(선택) 라이선스 키).

---

## 5. 라이엇 API 키 · 티어 / MMR (정직한 범위)

- **Live Client Data에는 티어·MMR 필드가 없습니다** (allPlayers 필드는 championName·isDead·items·level·position·respawnTimer·runes·scores·summonerName·summonerSpells·team 뿐).
- 그래서 **Riot API 키가 있을 때만** 공식 API로 조회합니다: `account-v1 /accounts/by-riot-id/{gameName}/{tagLine}` → `league-v4 /entries/by-puuid/{puuid}`.
  - 키 입력: PC 앱 **[설정]** 창의 “Riot API 키” 칸 또는 환경변수 `RIOT_API_KEY`(기본 지역 `kr`). 웹은 티어 섹션 입력칸. **각 사용자가 자기 키를 넣습니다(하드코딩 없음).**
  - **Riot 개발용 키는 24시간마다 만료**됩니다.
  - 키가 없으면 화면에 “티어 정보 — Riot API 키가 필요합니다”만 보이고, 게임 중 Live Client Data의 riotId·챔프·레벨은 그대로 보입니다. **지어낸 티어는 표시하지 않습니다.**
- **MMR은 Riot이 공개하지 않습니다.** 앱의 “MMR 추정 점수”는 티어·디비전·LP를 환산한 숫자(아이언 IV 0LP=0, 티어마다 +400, 디비전마다 +100, LP 1점=1점, 마스터 이상 2800+LP)이며 공식 MMR이 아닙니다.
- 외부 서비스(전적 사이트 등) 스크래핑은 사용하지 않습니다. 라이엇 공식 API만 사용합니다.

---

## 6. 로그인 · 회원가입 · 서버 로그인(Supabase)

- 첫 화면: **LOL 코칭** 로고 · 이메일/라이선스 키/비밀번호 · [로그인] · [3일 무료 체험 시작] · [구독하기 — 월 15,000원] · **회원가입 탭**(이메일, 비밀번호, 비밀번호 확인, (선택) 라이선스 키).
- **로컬 계정 모드(기본)**: 서버 없이 **이 PC에만 저장**됩니다. 계정 `~/.linecoach/accounts.json`(비밀번호는 PBKDF2-HMAC-SHA256·무작위 salt·200,000회 해시만 저장, 평문 없음), 라이선스/체험 상태 `~/.linecoach/license.json`. 가입 즉시 자동 로그인 → 메인 화면.
- **체험**: 첫 실행일 기록 후 3일간 모든 기능. 화면 상단/하단에 “무료 체험 D-3/D-2/D-1” 표시. 4일째부터 라이선스 키 입력 창이 뜨고, 키가 없으면 코칭(알림·음성·판단 카드·Q&A·AI)이 잠기며 “무료 체험이 끝났습니다”를 표시합니다(게임 시간/CS 같은 최소 표시는 유지).
- **라이선스 키 검증**: `POST https://api.gumroad.com/v2/licenses/verify` (`product_id`, `license_key`). 환불·차지백·구독 종료 키는 거부. **통신이 안 되면 키를 저장해 두고 “오프라인 — 나중에 재검증”으로 계속 허용**(유예 7일, 이후 재검증 요구).
- **서버 로그인 켜는 법(Supabase)**: `app/config.json`의 `"auth"`에 값을 넣으면 자동으로 서버 모드로 바뀝니다(비어 있으면 로컬 모드).
  ```json
  "auth": { "mode": "supabase", "supabase_url": "https://<프로젝트>.supabase.co", "supabase_anon_key": "<anon public key>" }
  ```
  회원가입 `POST /auth/v1/signup`, 로그인 `POST /auth/v1/token?grant_type=password`, 로그아웃 `POST /auth/v1/logout`, 세션 확인 `GET /auth/v1/user`를 apikey 헤더로 호출합니다. 로그인 성공 시 이메일·세션 토큰을 로컬(`~/.linecoach/license.json`)에 저장하고 로그아웃 시 삭제합니다. 서버 모드에서도 **라이선스/체험 로직(3일 체험·Gumroad 검증)은 그대로** 작동합니다(계정 로그인 + 구독 상태 이중 구조).
  웹은 `web/config.js`의 `SUPABASE_URL`·`SUPABASE_ANON_KEY`를 채우면 같은 REST 호출로 회원가입/로그인이 켜집니다(정적 사이트라 그 전까지는 안내 문구만 표시).
- 계정 화면 하단에 **“계정은 이 PC에만 저장됩니다”** 문구가 작은 글씨로 표시됩니다.
- 한계: 이 구조의 로컬 계정은 이 PC 전용입니다. 여러 PC·폰에서 같은 계정은 백엔드(Supabase 등)가 필요하며, `coach/auth.py`의 `AuthManager`만 교체하면 서버 모드로 확장됩니다(이미 Supabase Auth REST 지원).

---

## 7. AI 음성 대화 (선택 · 키 필요)

- **기본(무료·오프라인)**: 규칙 기반 Q&A + Windows 음성 인식(System.Speech, ko-KR) + TTS.
  - **오른쪽 Ctrl을 누르고 말하면** 듣기 시작(또는 화면의 “🎤 말하기”, 핫키 `Ctrl+Alt+V`). 말이 끝나면 자동 인식 → 질문 → 음성 답변.
  - 한국어 음성 인식 팩이 없으면 “한국어 음성 인식 팩이 필요해요 — Windows 설정 > 시간 및 언어 > 음성에서 설치” 안내 후 텍스트 입력으로 폴백.
- **AI 대화(키 있을 때)**: PC 앱 **[설정]** 창에 Gemini API 키(무료 등급 있음) 또는 OpenAI 호환 base_url·모델·키를 넣습니다. 키는 `app/config.json`(이 PC)에만 저장되며 하드코딩하지 않습니다. 질문할 때마다 챔프·시간·골드차·오브젝트·싸움 판단 요약을 시스템 프롬프트로 함께 보내 1~3문장으로 답합니다. AI 호출이 실패하면 자동으로 규칙 Q&A로 답합니다. 키가 없으면 화면 하단에 “AI 대화는 설정에서 키를 넣으면 켜져요”가 표시됩니다.
- 웹에는 음성 대화를 넣지 않았습니다(브라우저 마이크 권한·인식 제한). 웹의 “사용법”에 PC 앱에서 지원한다고 안내합니다.

---

## 8. 조작 · 단축키

| 동작 | 방법 |
|---|---|
| 적 정글러 포착(30초 갱 주의) | 오버레이의 **적 정글 포착** 버튼 또는 `Ctrl+Alt+G` |
| 음성 ON/OFF | 헤더 **음성 ON** 버튼 또는 `Ctrl+Alt+T` |
| 클릭 통과(마우스가 게임으로) | 헤더 **통과** 버튼 또는 `Ctrl+Alt+L` (Windows, 실패해도 무방) |
| 질문 입력칸으로 | `Ctrl+Alt+Q` / 질문 입력 후 Enter |
| 음성 질문 | **오른쪽 Ctrl 누르고 말하기**, `Ctrl+Alt+V`, 또는 “🎤 말하기” |
| 창 이동 | 헤더를 드래그 |
| 설정(키·AI·볼륨) | 헤더 **설정** |

챔프 선택 단계: 롤 클라이언트의 `lockfile`(흔한 설치 경로·레지스트리에서 자동 탐색, 안 되면 `config.json`의 `lockfile_path`에 지정)을 읽어 `GET https://127.0.0.1:<port>/lol-champ-select/v1/session`으로 적 픽을 확인해 상성 추천을 먼저 보여 줍니다(읽기 전용). 못 찾으면 알림 창의 **상대 챔프** 입력칸으로 수동 확인.

---

## 9. 설정값 모음 — 패치가 바뀌면 여기만

`app/coach/config.py` 한 곳에 있습니다(패치 26.x, 2026-12 확인):
- 오브젝트: `DRAGON_FIRST_SPAWN=300`, `DRAGON_RESPAWN=300`, `ELDER_RESPAWN=360`, `BARON_FIRST_SPAWN=1200`, `BARON_RESPAWN=360`, `HERALD_FIRST_SPAWN=900`, `HERALD_DESPAWN=1185`, `VOIDGRUBS_FIRST_SPAWN=480`, `VOIDGRUBS_DESPAWN=885`, 경고 `OBJECTIVE_WARN_SECS=(60, 30)`
- 골드 추정: `GOLD_PER_CS=21`, `GOLD_PER_KILL=300`, `GOLD_PER_ASSIST=100`, `GOLD_EST_ERROR=500`
- 판단 임계값: `GOLD_AHEAD_FIGHT=300`, `GOLD_BEHIND_HOLD=-500`, `TEAM_GOLD_FIGHT=2000`, `TEAM_GOLD_HOLD=-2000`, `HP_HIGH=0.70`, `HP_LOW=0.40`, `HP_CRITICAL=0.35`, `MANA_LOW=0.20`, `GANK_WINDOW_SEC=30`, `DEVICE…`(아래 참고)
- 웹 버전은 `web/app.js` 상단의 같은 이름 상수(`T={...}`)를 함께 고치세요.

---

## 10. Gumroad 구독 상품 만들고 product_id·링크 넣는 법

1. Gumroad(`noirvault27.gumroad.com`)에서 **구독 상품(월 ₩15,000, 무료 체험 3일)**을 만듭니다. (가격·결제 등록은 운영자가 Gumroad에서 직접)
2. 상품 편집 화면에서 **License keys(라이선스 키)** 기능을 켜고, 상품의 `product_id`(상품 공유/편집 URL 또는 API의 product_id)를 복사합니다.
3. `app/config.json`:
   ```json
   "product_id": "<Gumroad product_id>",
   "purchase_url": "https://noirvault27.gumroad.com/l/<상품 permalink>",
   "trial_days": 3,
   "price_text": "3일 무료 체험 · 이후 월 15,000원"
   ```
4. 웹 `web/config.js`: `PURCHASE_URL`, `GUMROAD_PRODUCT_ID`도 같은 값으로.
`product_id`가 비어 있으면 키 검증 시 “product_id가 비어 있습니다(config.json 확인)” 안내가 나옵니다(앱은 정상 동작).

---

## 11. 홈페이지에 올리기 · PC 앱 다운로드 링크

- **홈페이지 업로드**: `web/` 폴더를 홈페이지 호스팅(Netlify·Vercel·GitHub Pages·카페24 등 정적 호스팅)에 **그대로 올리면 끝**입니다. 빌드 과정이 없고 `index.html`을 열면 바로 동작합니다(데이터는 `data/*.js`로 `<script>` 로드).
- **PC 앱 다운로드 링크**: 완성된 zip(`lol-coach-windows.zip`)을 구글 드라이브 등에 올린 뒤 공유 링크를 `web/config.js` 상단 한 곳에 넣으세요.
  ```js
  DOWNLOAD_URL: "https://drive.google.com/...."
  ```
  비워 두면 모든 **PC 앱 다운로드** 버튼이 “다운로드 파일을 준비 중입니다. 잠시 후 다시 확인해 주세요.” 안내만 띄웁니다.
- 웹 로그인/회원가입: 정적 사이트라 **진짜 계정 서버가 없습니다**. 라이선스 키는 브라우저에서 Gumroad 검증을 시도하고(CORS로 막히면 “PC 앱에서 로그인하세요” 안내), Supabase를 설정하면 서버 계정 로그인/가입이 켜집니다.

---

## 12. 테스트

```
cd app
python -m unittest discover -s tests -v
```
- `tests/test_all.py`: 데이터 분류·파싱·골드 추정·라인전/한타 판단 규칙·오브젝트 타이머·빌드 추천·Q&A·데모 엔진 통합(1501틱)·라이선스(체험 3일·키 검증·오프라인)·로컬 회원가입/로그인·Supabase 모드(가짜 fetch)·티어 조회(가짜 fetch)·LCU 세션 파싱·LLM 요청/폴백·음성 리스너·리플레이.
- `tests/test_web_js.py`: `web/app.js`를 QuickJS로 실제 실행해 초기 렌더·버튼 동작·판단 로직이 PC 앱과 같은지 확인(quickjs가 없으면 skip).

---

## 13. 데이터 출처 · 법적 고지 · 라이선스

- 챔피언·아이템 데이터: Riot **Data Dragon** `ko_KR` v16.24.1 (`https://ddragon.leagueoflegends.com`, `tools/build_data.py`로 가공). 게임 버전이 바뀌면 `data/_raw/`에 새 버전 JSON을 받아 `python tools/build_data.py`와 `python tools/build_web_data.py`를 다시 실행하세요(오프라인에서도 내장 데이터로 동작).
- 폰트(웹): **Cinzel**, **Noto Serif KR**, **Rajdhani**, **Noto Sans KR** — 모두 **SIL Open Font License 1.1**(Google Fonts CDN). 차단/오프라인이면 Georgia/serif·맑은 고딕으로 폴백합니다. **PC 앱 제목**은 Windows 기본 내장 폰트(Georgia/Batang 계열 세리프 Bold, 금색 `#C8AA6E`)를 사용합니다. LoL 공식 폰트(Beaufort for LOL, Spiegel)와 라이엇 로고·이미지·일러스트는 사용하지 않았습니다.
- 디자인: 직접 만든 심플한 다크 대시보드(짙은 남색·금색). 타사 서비스의 로고·상호·고유 일러스트·화면을 복제하지 않았습니다.
- 고지: **LOL 코칭 (LineCoach) isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc.**

---

## 14. 알아 둘 한계 (억지로 만들지 않은 것)

- **읽을 수 없는 값**: 적 현재 체력·마나, 적 위치(맵 좌표), 적 스킬/소환사 주문 쿨다운, 적 미사용 골드 → 판단에 쓰지 않습니다. “적 정글러 포착”은 사용자가 버튼/단축키로 알려 주는 **수동 30초 창**입니다.
- **공허유충 처치 여부**는 이벤트 목록에 없어 시간대(8:00~14:45)만 표시합니다.
- 한타 판단은 “내 체력”만 정확히 알고 적 체력은 모르므로 인원 수·부활 시간·오브젝트·팀 예상 골드 중심의 어림 판단입니다.
- 예상 골드 차이는 ±500 수준 오차가 있으며, 셧다운·오브젝트·포탑 팀 골드는 반영하지 않습니다.
- 상성 표(38개 챔프 + 태그 규칙)는 일반 상식 기반으로 패치별 승률 데이터가 아닙니다. 없는 챔프는 태그 규칙으로 폴백합니다.
- TTS·음성 인식·전역 단축키·클릭 통과는 Windows에서만 동작합니다(다른 OS에서는 텍스트·버튼으로 대체).
- 이 개발 환경(Linux, Tk/브라우저 로컬 접근 불가)에서는 tkinter 창 렌더링과 실제 LoL 클라이언트 연동을 실행해 볼 수 없었고, 그 부분은 목 데이터·단위 테스트·웹 JS 실행 테스트로 검증했습니다. Windows에서 처음 실행할 때 화면 배치나 음성 인식 팩 설치가 필요할 수 있습니다.
