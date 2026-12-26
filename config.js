// LOL 코칭 웹 설정 — 이 파일 하나만 고치면 사이트 전체에 반영됩니다.
window.LC_CONFIG = {
  // ① PC 앱 다운로드 — GitHub Release에 올라온 Windows 실행 파일(.exe)
  //    · GITHUB_REPO의 최신 Release에 LOLCoaching.exe가 있으면 DOWNLOAD_URL(exe)을 열고,
  //      아직 없으면 DOWNLOAD_FALLBACK_URL(zip)로 자동 폴백합니다(버튼이 404로 가지 않게).
  //    · PC 앱 소스는 .github/workflows/build-windows.yml 이 windows-latest + PyInstaller로
  //      빌드해 Release에 자동 업로드합니다.
  GITHUB_REPO: "yeijun02-coder/lol-coaching",
  DOWNLOAD_URL: "https://github.com/yeijun02-coder/lol-coaching/releases/latest/download/LOLCoaching.exe",
  DOWNLOAD_FALLBACK_URL: "./downloads/lol-coach-windows.zip",

  // ② 구독(Gumroad) — 상품 등록 후 링크와 product_id를 넣으세요.
  PURCHASE_URL: "https://noirvault27.gumroad.com/l/linecoach",
  GUMROAD_PRODUCT_ID: "",
  PRICE_TEXT: "3일 무료 체험 · 이후 월 15,000원",

  // ③ Riot API (티어 조회) — 기본 지역. 키는 방문자가 화면에서 직접 입력합니다(저장 안 함).
  RIOT_REGION: "kr",

  // ④ 서버 로그인(Supabase Auth) — 공개 URL과 publishable(anon public) 키만 넣습니다.
  //    (service_role / secret 키는 절대 여기에 넣지 않습니다.)
  SUPABASE_URL: "https://oqrisbdjltjnrwaxbjxg.supabase.co",
  SUPABASE_ANON_KEY: "sb_publishable_64LbcKI5Q3Bmac4I90OvAw_RpGLWWjO",

  // ⑤ PC 앱 config.json과 같은 값 (문의/저작권 표기)
  COMPANY: "NoirVault",
  VERSION: "1.0.0"
};
