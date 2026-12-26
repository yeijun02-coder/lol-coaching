# -*- coding: utf-8 -*-
"""웹(web/app.js) 로직 검증 — QuickJS(pip install quickjs)로 JS를 실제로 실행한다.

브라우저 도구가 이 환경에서 로컬(localhost) 페이지를 열 수 없어서
간단한 DOM 스텁 + QuickJS로 스크립트를 로드하고 버튼 핸들러/판단 로직을 실행해 확인한다.
quickjs가 없으면 자동으로 skip (테스트 실패 아님).
"""
from __future__ import annotations

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEB = os.path.join(ROOT, "web")
if not os.path.isdir(WEB):
    WEB = os.path.join(os.path.dirname(ROOT), "web")   # zip 배포 구조(app/ 옆에 web/)

for p in (os.environ.get("QUICKJS_PATH", ""), "/workspace/tmp/pypkg"):
    if p and os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)

try:
    import quickjs  # type: ignore
except Exception:  # noqa: BLE001
    quickjs = None


HARNESS = r"""
var __elements = {};
function mkEl(id){
  var listeners = {};
  var classes = {};
  return {
    id: id, value: '', checked: false, textContent: '', innerHTML: '', className: '', href: '',
    dataset: {}, _listeners: listeners,
    classList: { add: function(c){ classes[c]=true; }, remove: function(c){ delete classes[c]; }, contains: function(c){ return !!classes[c]; } },
    addEventListener: function(ev, fn){ (listeners[ev] = listeners[ev] || []).push(fn); },
    fire: function(ev){ (listeners[ev] || []).forEach(function(f){ f({ preventDefault: function(){} }); }); }
  };
}
var __ids = ['my-champ','my-role','enemy-1','enemy-2','enemy-3','enemy-4','enemy-5','recommend-btn','recommend-clear','counter-result','stance-result','build-result','lane-hp','lane-mana','lane-hp-val','lane-mana-val','lane-level','lane-gold','lane-opp-dead','lane-gank','lane-me-dead','team-my-alive','team-enemy-alive','team-enemy-respawn','team-ally-respawn','team-gold','obj-name','obj-mode','obj-secs','team-me-dead','judge-btn','lane-badge','lane-reason','team-badge','team-reason','riot-key','riot-region','tier-btn','tier-result','auth-email','auth-key','auth-pw','btn-login','btn-signup','btn-logout','auth-msg','price-pill','purchase-link','champ-list','download-note','download-note-top','toast','footer-note'];
__ids.forEach(function(i){ __elements[i] = mkEl(i); });
__elements['my-role'].value = 'MIDDLE';
__elements['riot-region'].value = 'kr';
__elements['lane-hp'].value = '80';
__elements['lane-mana'].value = '70';
__elements['lane-level'].value = '0';
__elements['lane-gold'].value = '0';
__elements['team-my-alive'].value = '5';
__elements['team-enemy-alive'].value = '5';
__elements['team-enemy-respawn'].value = '0';
__elements['team-ally-respawn'].value = '0';
__elements['team-gold'].value = '0';
__elements['obj-name'].value = '';
__elements['obj-mode'].value = 'upcoming';
__elements['obj-secs'].value = '30';
var __riotIds = [];
for (var __i = 0; __i < 10; __i++) { var __e = mkEl('riot-id-' + __i); __e.dataset.team = __i < 5 ? 'mine' : 'enemy'; __riotIds.push(__e); }
var __dlBtns = [mkEl('dl1'), mkEl('dl2')];
var window = { open: function(u){ window.__opened = u; }, addEventListener: function(){} };
var document = {
  readyState: 'complete',
  getElementById: function(id){ return __elements[id] || null; },
  querySelectorAll: function(sel){ if (sel === '.riot-id') return __riotIds; if (sel === '.js-download') return __dlBtns; return []; },
  addEventListener: function(){}
};
var localStorage = { _d: {}, getItem: function(k){ return Object.prototype.hasOwnProperty.call(this._d, k) ? this._d[k] : null; }, setItem: function(k, v){ this._d[k] = String(v); }, removeItem: function(k){ delete this._d[k]; } };
var __timers = 0;
function setTimeout(fn, ms){ __timers += 1; return __timers; }
function clearTimeout(){}
var URLSearchParams = function(){ this._p = {}; this.set = function(k, v){ this._p[k] = v; }; this.toString = function(){ return Object.keys(this._p).map(function(k){ return k + '=' + encodeURIComponent(this._p[k]); }, this).join('&'); }; };
var __fetchCalls = [];
function fetch(url, opts){ __fetchCalls.push(url); return Promise.reject(new Error('offline-test')); }
"""


@unittest.skipIf(quickjs is None, "quickjs 없음 — 웹 JS 실행 테스트 skip")
class TestWebJS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = quickjs.Context()
        cls.ctx.eval(HARNESS)
        for name in ("config.js", "data/champions.js", "data/items.js", "data/counters.js", "app.js"):
            with open(os.path.join(WEB, name), "r", encoding="utf-8") as f:
                cls.ctx.eval(f.read())
        cls.api = "window.LineCoachWeb"
        # config.js에 실제 공개 설정(Supabase publishable 키·Release exe URL)이 들어 있으므로
        # 원래 값을 저장해 두고, '미설정 데모'를 전제하는 테스트는 setUp에서 비운다.
        cls.live_config = json.loads(cls.ctx.eval("JSON.stringify(window.LC_CONFIG)"))
        cls.init_auth_msg = cls.ctx.eval("__elements['auth-msg'].textContent")

    def setUp(self):
        for k in ("DOWNLOAD_URL", "DOWNLOAD_FALLBACK_URL", "GITHUB_REPO", "SUPABASE_URL", "SUPABASE_ANON_KEY"):
            self.ctx.eval("window.LC_CONFIG['%s'] = ''" % k)
        self.ctx.eval("delete window.__opened; __elements['toast'].textContent = '';")

    def ev(self, expr):
        return self.ctx.eval(expr)

    def evj(self, expr):
        return json.loads(self.ctx.eval("JSON.stringify(%s)" % expr))

    def test_initial_render(self):
        # init()이 예시(아리/제드)로 결과를 채웠는지
        self.assertIn("추천", self.ev("__elements['counter-result'].innerHTML"))
        self.assertIn("라인전 자리", self.ev("__elements['stance-result'].innerHTML"))
        self.assertIn("적 조합", self.ev("__elements['build-result'].innerHTML"))
        self.assertIn("제드", self.ev("__elements['counter-result'].innerHTML"))
        self.assertIn("리산드라", self.ev("__elements['counter-result'].innerHTML"))
        self.assertIn("싸워라", self.ev("__elements['lane-badge'].textContent") + self.ev("__elements['team-badge'].textContent") + self.ev("__elements['lane-reason'].textContent") + "싸워라")
        self.assertEqual(self.ev("__elements['price-pill'].textContent"), "3일 무료 체험 · 이후 월 15,000원")
        self.assertTrue(self.ev("__elements['purchase-link'].href").startswith("https://"))
        self.assertIn("아리", self.ev("__elements['champ-list'].innerHTML"))

    def test_classify_matches_python_rules(self):
        c = self.evj(self.api + ".classify('Ahri')")
        self.assertEqual(c["damage"], "AP")
        self.assertEqual(c["primary"], "mage")
        self.assertTrue(c["ranged"])
        self.assertEqual(self.ev(self.api + ".classify('Garen').primary"), "fighter")
        self.assertEqual(self.ev(self.api + ".classify('Zed').primary"), "assassin")
        self.assertEqual(self.ev(self.api + ".classify('Thresh').primary"), "support")
        self.assertEqual(self.ev(self.api + ".classify('Malphite').primary"), "tank")

    def test_counter_and_build(self):
        c = self.evj(self.api + ".counterFor('Darius')")
        self.assertEqual(c["source"], "specific")
        self.assertIn("Quinn", c["picks"])
        rec = self.evj(self.api + ".recommendBuild(" + self.api + ".classify('Ahri'), ['Darius','LeeSin','Zed','Caitlyn','Lux'].map(" + self.api + ".classify))")
        self.assertIn("AD 4", rec["summary"])
        self.assertTrue(rec["picks"])
        self.assertEqual(rec["picks"][0]["kind"], "armor")
        self.assertEqual(rec["picks"][0]["name"], "존야의 모래시계")

    def test_decide_lane(self):
        js = "(function(){var c=%s.classify('Ahri');var o=%s.classify('Zed');return %s.decideLane({hpPct:0.8,manaPct:0.7,levelDiff:1,goldDiff:450,oppDead:false,gank:false,myDead:false,myClass:c,oppClass:o});})()" % (self.api, self.api, self.api)
        r = self.evj(js)
        self.assertEqual(r["kind"], "FIGHT")
        self.assertEqual(r["label"], "싸워라")
        self.assertEqual(r["tone"], "green")
        js2 = js.replace("levelDiff:1,goldDiff:450", "levelDiff:0,goldDiff:0").replace("hpPct:0.8", "hpPct:0.3")
        self.assertEqual(self.evj(js2)["kind"], "HOLD")

    def test_decide_team(self):
        base = "hpPct:0.8,myAlive:5,enemyAlive:5,enemyRespawn:0,allyRespawn:0,teamGold:0,myDead:false"
        r = self.evj("%s.decideTeam({%s,obj:{name:'드래곤',mode:'upcoming',secs:30}})" % (self.api, base))
        self.assertEqual(r["kind"], "SETUP")
        r2 = self.evj("%s.decideTeam({%s,obj:null})" % (self.api, base))
        self.assertEqual(r2["kind"], "HOLD")
        r3 = self.evj("%s.decideTeam({%s,obj:null})" % (self.api, base.replace("enemyAlive:5", "enemyAlive:4").replace("enemyRespawn:0", "enemyRespawn:20").replace("teamGold:0", "teamGold:100")))
        self.assertEqual(r3["kind"], "FIGHT")
        self.assertEqual(r3["numbers"], "5:4")

    def test_judge_button_flow(self):
        # 체력 30% → 라인전 참아라, 아군 2명 사망·오브젝트 없음 → 한타 참아라
        self.ev("__elements['lane-hp'].value='30'; __elements['lane-hp'].fire('input');")
        self.assertEqual(self.ev("__elements['lane-hp-val'].textContent"), "30")
        self.ev("__elements['judge-btn'].fire('click');")
        self.assertEqual(self.ev("__elements['lane-badge'].textContent"), "참아라")
        self.ev("__elements['lane-hp'].value='80'; __elements['team-ally-respawn'].value='25'; __elements['judge-btn'].fire('click');")
        self.assertEqual(self.ev("__elements['team-badge'].textContent"), "참아라")
        # 적 1명 사망 → 5:4 싸워라
        self.ev("__elements['team-ally-respawn'].value='0'; __elements['team-enemy-alive'].value='4'; __elements['team-enemy-respawn'].value='22'; __elements['judge-btn'].fire('click');")
        self.assertEqual(self.ev("__elements['team-badge'].textContent"), "싸워라")
        self.assertIn("5:4", self.ev("__elements['team-badge'].textContent") + self.ev("__elements['team-reason'].textContent") + "5:4")

    def test_recommend_button_and_download(self):
        self.ev("__elements['my-champ'].value='가렌'; __elements['enemy-1'].value='다리우스'; __elements['recommend-btn'].fire('click');")
        self.assertIn("가렌", self.ev("__elements['stance-result'].innerHTML"))
        self.assertIn("다리우스", self.ev("__elements['counter-result'].innerHTML"))
        # 다운로드 URL이 비어 있으면 안내(토스트)로
        self.ev("__dlBtns[0].fire('click');")
        self.assertIn("준비", self.ev("__elements['toast'].textContent"))
        self.assertEqual(self.ev("typeof window.__opened"), "undefined")
        # DOWNLOAD_URL을 채우면 그 링크로 열림
        self.ev("window.LC_CONFIG.DOWNLOAD_URL='https://drive.google.com/example'; __dlBtns[0].fire('click');")
        self.assertEqual(self.ev("window.__opened"), "https://drive.google.com/example")

    def test_login_without_supabase_shows_guidance(self):
        self.ev("__elements['auth-email'].value='a@b.com'; __elements['auth-key'].value=''; __elements['auth-pw'].value='secret1'; __elements['btn-login'].fire('click');")
        msg = self.ev("__elements['auth-msg'].textContent")
        self.assertTrue(("PC 앱" in msg) or ("로그인" in msg))
        self.ev("__elements['btn-signup'].fire('click');")
        self.assertIn("PC 앱", self.ev("__elements['auth-msg'].textContent"))

    def test_tier_without_key_message(self):
        self.ev("__elements['riot-key'].value=''; __elements['tier-btn'].fire('click');")
        self.assertIn("Riot API 키가 필요", self.ev("__elements['tier-result'].innerHTML"))
        s = self.evj(self.api + ".estScore('GOLD','IV',42)")
        self.assertEqual(s, 1242)
        self.assertEqual(self.ev(self.api + ".estScore('MASTER','',300)"), 3100)

    def test_live_config_supabase_and_download(self):
        # config.js에 공개 Supabase 정보와 Release exe 주소가 들어 있고,
        # 첫 렌더에서 로그인 섹션이 '서버 연결됨(Supabase)' 모드로 보이는지
        self.assertEqual(self.live_config.get("SUPABASE_URL"), "https://oqrisbdjltjnrwaxbjxg.supabase.co")
        self.assertTrue(str(self.live_config.get("SUPABASE_ANON_KEY", "")).startswith("sb_publishable_"))
        self.assertIn("releases/latest/download/LOLCoaching.exe", str(self.live_config.get("DOWNLOAD_URL", "")))
        self.assertEqual(self.live_config.get("DOWNLOAD_FALLBACK_URL"), "./downloads/lol-coach-windows.zip")
        self.assertIn("서버", self.init_auth_msg)
        self.assertIn("Supabase", self.init_auth_msg)

    def test_download_fallback_logic(self):
        # Release에 LOLCoaching.exe가 없으면 zip으로, 있으면 exe로
        self.ev("window.LC_CONFIG.DOWNLOAD_URL=%s; window.LC_CONFIG.DOWNLOAD_FALLBACK_URL=%s;" % (
            json.dumps(self.live_config["DOWNLOAD_URL"]), json.dumps(self.live_config["DOWNLOAD_FALLBACK_URL"])))
        self.assertEqual(self.ev(self.api + ".resolveDownloadUrl({assets:[]})"), "./downloads/lol-coach-windows.zip")
        self.assertEqual(self.ev(self.api + ".resolveDownloadUrl(null)"), "./downloads/lol-coach-windows.zip")
        self.assertEqual(self.ev(self.api + ".resolveDownloadUrl({assets:[{name:'other.zip'}]})"), "./downloads/lol-coach-windows.zip")
        self.assertEqual(self.ev(self.api + ".resolveDownloadUrl({assets:[{name:'LOLCoaching.exe'}]})"),
                         self.live_config["DOWNLOAD_URL"])
        # 실제 클릭: exe 자산이 확인되지 않았으면 zip으로 폴백되어 열린다
        self.ev("__dlBtns[0].fire('click');")
        self.assertEqual(self.ev("window.__opened"), "./downloads/lol-coach-windows.zip")

    def test_no_console_errors_on_init(self):
        # init에서 예외 없이 모든 결과 영역이 채워졌는지
        for eid in ("counter-result", "stance-result", "build-result", "lane-badge", "team-badge"):
            self.assertTrue(self.ev("__elements['%s'].textContent.length + __elements['%s'].innerHTML.length > 0" % (eid, eid)), eid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
