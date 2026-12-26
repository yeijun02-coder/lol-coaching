/* LOL 코칭 웹 — PC 앱과 같은 규칙/데이터를 쓰는 정적 클라이언트 (빌드 과정 없음) */
(function () {
  'use strict';

  var CFG = window.LC_CONFIG || {};
  var CH = (window.LC_CHAMPIONS && window.LC_CHAMPIONS.champions) || {};
  var ITEMS = (window.LC_ITEMS && window.LC_ITEMS.items) || {};
  var COUNTERS = window.LC_COUNTERS || { by_tag: {}, specific: {} };

  // PC 앱 coach/config.py 와 같은 임계값
  var T = {
    GOLD_AHEAD: 300, GOLD_BEHIND: -500, TEAM_GOLD_FIGHT: 2000, TEAM_GOLD_HOLD: -2000,
    HP_HIGH: 0.70, HP_LOW: 0.40, HP_CRIT: 0.35, MANA_LOW: 0.20, OBJ_APPROACH: 45, DEAD_SIG: 12
  };
  var LABEL = { FIGHT: '싸워라', HOLD: '참아라', SETUP: '모여라', NEUTRAL: '관망', DEAD: '부활 대기' };
  var TONE = { FIGHT: 'green', HOLD: 'red', SETUP: 'amber', NEUTRAL: 'gray', DEAD: 'gray' };
  var POS_KO = { TOP: '탑', JUNGLE: '정글', MIDDLE: '미드', BOTTOM: '원딜', UTILITY: '서폿' };

  var HEALING_HEAVY = ['Aatrox','Soraka','Yuumi','Vladimir','Sylas','Warwick','DrMundo','Briar','Olaf','Swain','Zac','Sona','Nami','Milio','Senna','Fiora','Gwen','Kayn','Trundle','Rengar','MasterYi','Tryndamere','Belveth','Volibear','TahmKench','Kled','Renekton','Illaoi','Viego','Nidalee','Shyvana'];
  var ARMOR_TANK = ['3143','3075','3068','3110','2502'];
  var MR_TANK = ['3065','4401','2504','6664','3102'];
  var ARMOR_SQ_AP = ['3157','3047','3110'];
  var ARMOR_SQ_AD = ['3026','3047','6333'];
  var MR_SQUISHY = ['3102','3111','3156','3091','3173'];
  var HYBRID = ['3001','3190','3050'];
  var ANTIHEAL = { tank: '3075', fighter: '3075', ap: '3165', ad: '3033' };

  var LANE_STANCE = {
    marksman: '미니언 뒤 2선 — 상대 서폿 CC 사거리 밖, 상대가 CS 칠 때만 앞으로',
    mage: '미니언 뒤에서 스킬 사거리 끝 — 상대 스킬 빠진 뒤 견제',
    assassin: '미니언 옆/뒤 — 상대 스킬 빠진 순간에만 진입 (미니언 어그로 주의)',
    fighter: '미니언 뒤 1선 — 2렙 먼저 찍고 짧은 교환, 상대 스킬 빠진 뒤 진입',
    tank: '미니언 뒤에서 CS — 부쉬 쪽으로 서서 견제각 줄이기',
    support: '부쉬 장악 + 강가 와드, 원딜 옆에서 CC 각 보기'
  };
  var TEAM_STANCE = {
    marksman: '맨 뒤라인(2선) — 적 돌진 스킬이 빠진 뒤 딜, 앞으로 나가지 않기',
    mage: '스킬 사거리 끝 포지션 — 아군 앞라인 뒤에서 포킹/CC',
    assassin: '측면 플랭(옆구리) — 적 원딜/미드가 CC를 쓴 뒤 진입',
    fighter: '앞~중간 라인 — 적 핵심 딜러에게 붙어서 딜',
    tank: '맨 앞라인 — 먼저 CC 넣고 아군 원딜 바로 앞을 지켜라',
    support: '원딜 옆 — CC/힐/시야, 혼자 앞으로 나가지 않기'
  };
  var JUNGLE_STANCE = '첫 캠프 → 3캠프 후 강가 시야, 5:00 드래곤·8:00 유충 전 해당 라인 커버';

  // ------------------------------------------------------------ 유틸
  function el(id) { return document.getElementById(id); }
  function toast(msg) {
    var t = el('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toast._tm);
    toast._tm = setTimeout(function () { t.classList.remove('show'); }, 3200);
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }

  // ------------------------------------------------------------ 챔프 분류 (Python coach/champdata.py 와 동일 규칙)
  function norm(s) { return String(s || '').replace(/\s+/g, '').replace(/'/g, '').toLowerCase(); }
  function resolveChamp(text) {
    var t = String(text || '').trim();
    if (!t) return null;
    if (CH[t]) return t;
    var i, id;
    for (id in CH) { if (id.toLowerCase() === t.toLowerCase()) return id; }
    for (id in CH) { if (norm(CH[id].ko) === norm(t)) return id; }
    if (/^\d+$/.test(t)) { for (id in CH) { if (String(CH[id].key) === t) return id; } }
    for (id in CH) { if (CH[id].ko.indexOf(t) === 0) return id; }
    return null;
  }
  function classify(id) {
    var info = CH[id];
    if (!info) return { id: id || '?', ko: id || '알 수 없음', tags: [], ranged: false, damage: 'MIXED', range: 0 };
    var tags = info.tags || [];
    var rng = info.range || 0;
    var ranged = rng > 300;
    var a = info.attack || 0, m = info.magic || 0;
    var dmg;
    if (tags.indexOf('Marksman') >= 0) dmg = 'AD';
    else if (tags.indexOf('Mage') >= 0 && tags.indexOf('Fighter') < 0) dmg = 'AP';
    else if (tags.indexOf('Assassin') >= 0) dmg = (m > a) ? 'AP' : 'AD';
    else if (tags.indexOf('Fighter') >= 0) dmg = (m > a) ? 'AP' : 'AD';
    else if (tags.indexOf('Tank') >= 0) dmg = (m >= a + 4) ? 'AP' : 'MIXED';
    else if (tags.indexOf('Support') >= 0) dmg = (m >= a) ? 'AP' : 'AD';
    else dmg = (m > a) ? 'AP' : 'AD';
    var c = {
      id: id, ko: info.ko, tags: tags, ranged: ranged, damage: dmg, range: rng,
      isTank: tags.indexOf('Tank') >= 0, isAssassin: tags.indexOf('Assassin') >= 0,
      isMage: tags.indexOf('Mage') >= 0, isMarksman: tags.indexOf('Marksman') >= 0,
      isFighter: tags.indexOf('Fighter') >= 0, isSupport: tags.indexOf('Support') >= 0
    };
    c.isSquishy = !(c.isTank || c.isFighter);
    if (c.isSupport && !c.isFighter) c.primary = 'support';
    else if (c.isMarksman) c.primary = 'marksman';
    else if (c.isFighter) c.primary = 'fighter';
    else if (c.isAssassin && !(c.isMage && c.ranged)) c.primary = 'assassin';
    else if (c.isTank) c.primary = 'tank';
    else if (c.isMage) c.primary = 'mage';
    else if (c.isAssassin) c.primary = 'assassin';
    else c.primary = 'fighter';
    return c;
  }

  function counterFor(enemyId) {
    if (!CH[enemyId]) return { picks: [], why: '', source: null };
    var spec = COUNTERS.specific && COUNTERS.specific[enemyId];
    if (spec) {
      var pk = (spec.picks || []).filter(function (p) { return CH[p] && p !== enemyId; });
      if (pk.length) return { picks: pk, why: spec.why || '', source: 'specific' };
    }
    var c = classify(enemyId);
    var byTag = COUNTERS.by_tag || {};
    for (var i = 0; i < c.tags.length; i++) {
      var r = byTag[c.tags[i]];
      if (r) {
        var p2 = (r.picks || []).filter(function (p) { return CH[p] && p !== enemyId; });
        if (p2.length) return { picks: p2, why: r.why || '', source: 'tag' };
      }
    }
    return { picks: [], why: '', source: null };
  }

  function laneStance(cls, role, opp) {
    var base = (role === 'JUNGLE') ? JUNGLE_STANCE : (LANE_STANCE[cls.primary] || LANE_STANCE.fighter);
    var extra = '';
    if (opp && role !== 'JUNGLE') {
      if (opp.ranged && !cls.ranged) extra = ' · 상대가 원거리 → 미니언 뒤에서 2렙 먼저';
      else if (opp.isAssassin && cls.isSquishy) extra = ' · 상대 암살자 → 타워 쪽 사거리 유지';
      else if (opp.isTank && !cls.isTank) extra = ' · 상대 탱커 → 짧은 교환 반복, 긴 싸움 피하기';
      else if (cls.ranged && !opp.ranged) extra = ' · 상대 근접 → 사거리 유지하며 CS 칠 때 견제';
    }
    return base + extra;
  }
  function teamStance(cls) { return TEAM_STANCE[cls.primary] || TEAM_STANCE.fighter; }

  // ------------------------------------------------------------ 빌드 추천 (Python items_build.py 와 동일 규칙)
  function recommendBuild(myCls, enemies) {
    var ad = 0, ap = 0, tanks = 0, healers = 0;
    enemies.forEach(function (e) {
      if (e.damage === 'AD' || e.damage === 'MIXED') ad++;
      if (e.damage === 'AP' || e.damage === 'MIXED') ap++;
      if (e.isTank) tanks++;
      if (HEALING_HEAVY.indexOf(e.id) >= 0) healers++;
    });
    var summary = '적 조합: AD ' + ad + ' · AP ' + ap + ' · 탱커 ' + tanks + ' · 회복형 ' + healers;
    var picks = [], seen = {};
    function add(itemId, why, kind) {
      if (!itemId || seen[itemId] || !ITEMS[itemId]) return;
      seen[itemId] = true;
      picks.push({ id: itemId, name: ITEMS[itemId].name, cost: ITEMS[itemId].cost, why: why, kind: kind });
    }
    var squishy = myCls.isSquishy;
    if (ad >= 2 && ad >= ap) {
      if (squishy) add((myCls.damage === 'AP' ? ARMOR_SQ_AP : ARMOR_SQ_AD)[0], '적 AD ' + ad + '명 대비 — 방어력/생존템', 'armor');
      else add(ARMOR_TANK[0], '적 AD ' + ad + '명 대비 — 방어력 탱템', 'armor');
    }
    if (ap >= 2 && ap >= ad) {
      if (squishy) add(MR_SQUISHY[0], '적 AP ' + ap + '명 대비 — 마법 저항/해제', 'mr');
      else add(MR_TANK[0], '적 AP ' + ap + '명 대비 — 마법 저항 탱템', 'mr');
    }
    if (ad >= 2 && ap >= 2 && picks.length < 2) add('3001', '적 AD·AP 혼합 — 방어·마저 겸용템', 'hybrid');
    if (healers >= 1) {
      var key = (myCls.damage === 'AP') ? 'ap' : ((myCls.isMarksman || (squishy && myCls.damage === 'AD')) ? 'ad' : 'tank');
      add(ANTIHEAL[key], '회복형(' + healers + '명) 상대 — 치유 감소', 'antiheal');
    }
    if (tanks >= 2 && picks.length < 3) {
      if (myCls.damage === 'AP' || myCls.primary === 'mage') add('3135', '탱커 ' + tanks + '명 상대 — 마법 관통/%체력 딜', 'antitank');
      else if (myCls.isMarksman || myCls.isAssassin) add('3036', '탱커 ' + tanks + '명 상대 — 방어력 관통', 'antitank');
      else if (myCls.isFighter) add('3071', '탱커 ' + tanks + '명 상대 — 방어력 관통·체력', 'antitank');
      else add('6653', '탱커 ' + tanks + '명 상대 — %체력 지속 딜', 'antitank');
    }
    if (!picks.length) {
      if (squishy) add(myCls.damage === 'AP' ? '3157' : '3026', '조합 균형 — 기본 생존템', 'default');
      else add(ARMOR_TANK[0], '조합 균형 — 기본 탱템', 'default');
    }
    return { summary: summary, picks: picks.slice(0, 3) };
  }

  // ------------------------------------------------------------ 싸움 판단 (Python coach/fight.py 와 동일 규칙)
  function callObj(kind, reason, numbers) {
    return { kind: kind, label: LABEL[kind] || kind, tone: TONE[kind] || 'gray', reason: reason, numbers: numbers || '' };
  }
  function decideLane(c) {
    var hp = Math.round(clamp(c.hpPct, 0, 1) * 100);
    var numbers = '1:1';
    if (c.myDead) return callObj('DEAD', '내가 사망 — 부활 대기', numbers);
    if (c.oppDead) return callObj('FIGHT', '상대 라이너 사망 — 지금 교환/압박해도 된다', numbers);
    if (c.gank) return callObj('HOLD', '적 정글러 포착 30초 내 — 갱 위험이니 교환 참아라', numbers);
    if (c.hpPct < T.HP_CRIT) return callObj('HOLD', '내 체력 ' + hp + '% — 사려라(교환 금지)', numbers);
    if (c.manaPct < T.MANA_LOW && c.hpPct < 0.6) return callObj('HOLD', '마나 ' + Math.round(c.manaPct * 100) + '%·체력 ' + hp + '% — 사거리 유지, 사려라', numbers);
    if (c.hpPct < T.HP_LOW) return callObj('HOLD', '내 체력 ' + hp + '% — 사리며 CS만 챙겨라', numbers);
    if (c.levelDiff >= 1 && c.goldDiff >= T.GOLD_AHEAD && c.hpPct >= T.HP_HIGH)
      return callObj('FIGHT', '레벨 +' + c.levelDiff + '·예상 골드 +' + c.goldDiff + '·체력 ' + hp + '% — 교환 걸어도 된다', numbers);
    if (c.goldDiff >= T.GOLD_AHEAD && c.hpPct >= T.HP_HIGH)
      return callObj('FIGHT', '예상 골드 +' + c.goldDiff + '·체력 ' + hp + '% 우위 — 짧은 교환 걸어도 된다', numbers);
    if (c.goldDiff <= T.GOLD_BEHIND || c.levelDiff <= -1)
      return callObj('HOLD', '예상 골드 ' + (c.goldDiff > 0 ? '+' : '') + c.goldDiff + '·레벨 ' + (c.levelDiff > 0 ? '+' : '') + c.levelDiff + ' 뒤짐 — 교환 참고 사려라', numbers);
    if (c.oppClass && c.oppClass.isAssassin && c.myClass.isSquishy && c.levelDiff <= 0)
      return callObj('HOLD', '상대가 암살자 — 먼저 들어가면 킬각, 사거리 유지하며 사려라', numbers);
    if (c.oppClass && c.oppClass.ranged && !c.myClass.ranged && c.levelDiff <= 0 && c.hpPct < T.HP_HIGH)
      return callObj('HOLD', '원거리 견제 상대 — 미니언 뒤에서 사리며 CS만', numbers);
    if (c.hpPct >= T.HP_HIGH && c.levelDiff >= 0 && c.goldDiff >= 150)
      return callObj('FIGHT', '체력 ' + hp + '%·예상 골드 +' + c.goldDiff + ' — 짧게 견제 교환 정도는 된다', numbers);
    return callObj('HOLD', '반반 구도 — 먼저 들어가지 말고 파밍 위주', numbers);
  }

  function decideTeam(c) {
    var numbers = c.myAlive + ':' + c.enemyAlive;
    var hp = Math.round(clamp(c.hpPct, 0, 1) * 100);
    if (c.myDead) return callObj('DEAD', '내가 사망 — 부활 후 합류', numbers);
    var o = c.obj;
    var imminent = o && o.name && o.mode === 'upcoming' && o.secs <= T.OBJ_APPROACH;
    var upNow = o && o.name && o.mode === 'spawned';
    if (imminent) {
      var secs = Math.round(o.secs);
      if (c.myAlive < c.enemyAlive) return callObj('HOLD', o.name + ' ' + secs + '초 전 · 인원 ' + c.myAlive + ':' + c.enemyAlive + ' 열세 — 오브젝트는 포기하고 파밍/시야', numbers);
      if (c.myAlive > c.enemyAlive) return callObj('FIGHT', o.name + ' ' + secs + '초 전 · 인원 ' + c.myAlive + ':' + c.enemyAlive + ' 우세 — 모여서 싸워도 된다', numbers);
      if (c.hpPct < T.HP_LOW) return callObj('HOLD', o.name + ' ' + secs + '초 전이지만 내 체력 ' + hp + '% — 먼저 회복하고 늦게 합류', numbers);
      return callObj('SETUP', o.name + ' ' + secs + '초 전 — 모여서 시야 잡고 자리 잡아라 (' + numbers + ')', numbers);
    }
    if (c.enemyRespawn >= T.DEAD_SIG && c.myAlive > c.enemyAlive) {
      var tail = (o && o.name && (upNow || (o.mode === 'upcoming' && o.secs <= 90))) ? ' · 지금 오브젝트/타워를 챙겨라' : '';
      return callObj('FIGHT', '적 사망(부활 ' + Math.round(c.enemyRespawn) + '초) · ' + numbers + ' — 지금 싸움 걸어도 된다' + tail, numbers);
    }
    if (c.allyRespawn >= 8) return callObj('HOLD', '아군 부활 전(최대 ' + Math.round(c.allyRespawn) + '초) — 지금은 싸우지 마라', numbers);
    if (upNow) {
      if (c.myAlive >= c.enemyAlive && c.hpPct >= 0.5) return callObj('FIGHT', o.name + ' 스폰 중 · ' + numbers + ' — 먼저 자리 잡았으면 싸워도 된다', numbers);
      return callObj('HOLD', o.name + ' 스폰 중이지만 인원/체력이 불리(' + numbers + ', 내 체력 ' + hp + '%) — 억지로 싸우지 마라', numbers);
    }
    if (c.hpPct < T.HP_LOW) return callObj('HOLD', '내 체력 ' + hp + '% — 먼저 귀환/회복, 한타 보류', numbers);
    if (c.teamGold >= T.TEAM_GOLD_FIGHT) return callObj('FIGHT', '팀 예상 골드 +' + c.teamGold + ' 우세 — 5:5 한타 싸워도 된다', numbers);
    if (c.teamGold <= T.TEAM_GOLD_HOLD) return callObj('HOLD', '팀 예상 골드 ' + c.teamGold + ' 뒤짐 — 5:5 한타 피하고 파밍/시야', numbers);
    return callObj('HOLD', '한타 각은 아니다 — 파밍·시야 작업, 먼저 들어가지 마라', numbers);
  }

  // ------------------------------------------------------------ 화면: 챔프 선택 가이드
  function collectInputs() {
    var myId = resolveChamp(el('my-champ').value);
    var enemies = [];
    for (var i = 1; i <= 5; i++) {
      var t = el('enemy-' + i).value.trim();
      if (!t) continue;
      var id = resolveChamp(t);
      enemies.push({ input: t, id: id });
    }
    return { myId: myId, role: el('my-role').value, enemies: enemies };
  }

  function renderRecommend() {
    var inp = collectInputs();
    var myCls = inp.myId ? classify(inp.myId) : null;
    var enemyCls = inp.enemies.filter(function (e) { return e.id; }).map(function (e) { return classify(e.id); });
    var oppCls = inp.enemies[0] && inp.enemies[0].id ? classify(inp.enemies[0].id) : null;

    // --- 상성 추천 픽
    var cbox = el('counter-result');
    if (!inp.enemies.length) {
      cbox.className = 'result-body muted';
      cbox.textContent = '상대 챔프를 한 명 이상 입력하세요.';
    } else {
      var lines = [];
      inp.enemies.forEach(function (e, idx) {
        if (!e.id) { lines.push('<div class="dim">' + esc(e.input) + ' — 챔프를 찾지 못했어요. 예: 다리우스, 제드, 아리</div>'); return; }
        var c = counterFor(e.id);
        var head = '<div><b>' + (idx === 0 ? '라인 상대 ' : '상대 ') + esc(CH[e.id].ko) + '</b>';
        if (c.picks.length) {
          var names = c.picks.slice(0, 4).map(function (p) { return esc(CH[p].ko); }).join(', ');
          var mine = (inp.myId && c.picks.indexOf(inp.myId) >= 0) ? ' <span class="c-green">(내 챔프가 추천 픽에 있음)</span>' : '';
          head += ' → 추천 픽: <b>' + names + '</b>' + mine + '<br /><span class="dim">' + esc(c.why) + '</span>';
        } else {
          head += ' → 준비된 상성 표 없음 — 일반 원칙: 원거리엔 돌진 암살자·이니시, 탱커엔 %체력 딜러, 암살자엔 표적 CC';
        }
        lines.push(head + '</div>');
      });
      cbox.className = 'result-body';
      cbox.innerHTML = lines.join('');
    }

    // --- 포지션/스탠스
    var sbox = el('stance-result');
    if (!myCls) {
      sbox.className = 'result-body muted';
      sbox.textContent = '내 챔프를 입력하면 라인전 자리와 한타 스탠스를 알려 줍니다.';
    } else {
      sbox.className = 'result-body';
      sbox.innerHTML =
        '<div><b>내 챔프</b> ' + esc(myCls.ko) + ' (' + esc(POS_KO[inp.role] || inp.role) + ' · ' + esc(myCls.damage) + (myCls.ranged ? ' · 원거리' : ' · 근접') + ')</div>' +
        '<div><b>라인전 자리</b> ' + esc(laneStance(myCls, inp.role, oppCls)) + '</div>' +
        '<div><b>한타 자리</b> ' + esc(teamStance(myCls)) + '</div>';
    }

    // --- 빌드
    var bbox = el('build-result');
    if (!myCls || !enemyCls.length) {
      bbox.className = 'result-body muted';
      bbox.textContent = '내 챔프와 상대 챔프(1명 이상)를 입력하면 방어/대응 아이템을 추천합니다.';
    } else {
      var rec = recommendBuild(myCls, enemyCls);
      var items = rec.picks.map(function (p) {
        return '<li><b>' + esc(p.name) + '</b> (' + p.cost + 'G) — ' + esc(p.why) + '</li>';
      }).join('');
      bbox.className = 'result-body';
      bbox.innerHTML = '<div>' + esc(rec.summary) + '</div><ul>' + items + '</ul>' +
        '<div class="small dim">규칙 기반 추천(Data Dragon 태그 기준) — 통계 기반 승률 아님</div>';
    }
  }

  // ------------------------------------------------------------ 화면: 싸움 판단
  function renderJudge() {
    var hp = Number(el('lane-hp').value) / 100;
    var myId = resolveChamp(el('my-champ').value);
    var oppId = resolveChamp(el('enemy-1').value);
    var myCls = classify(myId || 'Ahri');
    var oppCls = oppId ? classify(oppId) : null;
    var lane = decideLane({
      hpPct: hp, manaPct: Number(el('lane-mana').value) / 100, levelDiff: Number(el('lane-level').value) || 0,
      goldDiff: Number(el('lane-gold').value) || 0, oppDead: el('lane-opp-dead').checked, gank: el('lane-gank').checked,
      myDead: el('lane-me-dead').checked, myClass: myCls, oppClass: oppCls
    });
    var objName = el('obj-name').value;
    var team = decideTeam({
      hpPct: hp, myAlive: Number(el('team-my-alive').value), enemyAlive: Number(el('team-enemy-alive').value),
      enemyRespawn: Number(el('team-enemy-respawn').value) || 0, allyRespawn: Number(el('team-ally-respawn').value) || 0,
      teamGold: Number(el('team-gold').value) || 0, myDead: el('team-me-dead').checked,
      obj: objName ? { name: objName, mode: el('obj-mode').value, secs: Number(el('obj-secs').value) || 0 } : null
    });
    paintCall(lane, 'lane');
    paintCall(team, 'team');
  }
  function paintCall(c, prefix) {
    var b = el(prefix + '-badge');
    var r = el(prefix + '-reason');
    b.textContent = c.label;
    b.className = 'badge ' + c.tone;
    r.textContent = c.reason;
  }

  // ------------------------------------------------------------ 팀 티어 (Riot 공식 API)
  var REGIONS = { kr: ['asia', 'kr'], jp: ['asia', 'jp1'], na: ['americas', 'na1'], euw: ['europe', 'euw1'], eune: ['europe', 'eune1'], br: ['americas', 'br1'], tr: ['europe', 'tr1'], oce: ['sea', 'oc1'] };
  var TIERS = ['IRON', 'BRONZE', 'SILVER', 'GOLD', 'PLATINUM', 'EMERALD', 'DIAMOND', 'MASTER', 'GRANDMASTER', 'CHALLENGER'];
  var TIER_KO = { IRON: '아이언', BRONZE: '브론즈', SILVER: '실버', GOLD: '골드', PLATINUM: '플래티넘', EMERALD: '에메랄드', DIAMOND: '다이아', MASTER: '마스터', GRANDMASTER: '그랜드마스터', CHALLENGER: '챌린저' };
  var DIV_OFF = { IV: 0, III: 100, II: 200, I: 300 };
  function estScore(tier, rank, lp) {
    var i = TIERS.indexOf(String(tier || '').toUpperCase());
    if (i < 0) return null;
    lp = Number(lp) || 0;
    if (i <= 6) return i * 400 + (DIV_OFF[String(rank || '').toUpperCase()] || 0) + lp;
    return 2800 + (i - 7) * 400 + lp;
  }
  function tierText(t) {
    if (!t.tier) return '—';
    var ko = TIER_KO[t.tier] || t.tier;
    if (['MASTER', 'GRANDMASTER', 'CHALLENGER'].indexOf(t.tier) >= 0) return ko + ' ' + t.lp + 'LP';
    return ko + ' ' + t.rank + ' ' + t.lp + 'LP';
  }
  function riotGet(url, key) {
    return fetch(url, { headers: { 'X-Riot-Token': key, Accept: 'application/json' } }).then(function (r) {
      if (!r.ok) { var e = new Error('HTTP ' + r.status); e.status = r.status; throw e; }
      return r.json();
    });
  }
  function loadTiers() {
    var box = el('tier-result');
    var key = el('riot-key').value.trim();
    var region = el('riot-region').value || 'kr';
    if (!key) {
      box.className = 'result-body';
      box.innerHTML = '<span class="c-red">Riot API 키가 필요합니다.</span> riottxt.riotgames.com(개발자 포털)에서 발급한 키를 넣어 주세요. 개발용 키는 24시간마다 만료됩니다.';
      return;
    }
    var ids = [];
    document.querySelectorAll('.riot-id').forEach(function (inp) {
      var v = inp.value.trim();
      if (v) ids.push({ team: inp.dataset.team, value: v });
    });
    if (!ids.length) { box.className = 'result-body muted'; box.textContent = '라이엇 ID(이름#태그)를 한 명 이상 입력하세요.'; return; }
    var h = REGIONS[region] || REGIONS.kr;
    box.className = 'result-body muted';
    box.textContent = '불러오는 중… (' + ids.length + '명)';
    var rows = [];
    var chain = Promise.resolve();
    var apiError = null;
    ids.forEach(function (it) {
      chain = chain.then(function () {
        if (apiError) { rows.push({ team: it.team, input: it.value, err: '건너뜀' }); return; }
        var parts = it.value.split('#');
        if (parts.length < 2) { rows.push({ team: it.team, input: it.value, err: '형식은 이름#태그' }); return; }
        var name = parts.slice(0, -1).join('#'), tag = parts[parts.length - 1];
        var accUrl = 'https://' + h[0] + '.api.riotgames.com/riot/account/v1/accounts/by-riot-id/' + encodeURIComponent(name) + '/' + encodeURIComponent(tag);
        return riotGet(accUrl, key).then(function (acc) {
          var lgUrl = 'https://' + h[1] + '.api.riotgames.com/lol/league/v4/entries/by-puuid/' + encodeURIComponent(acc.puuid || '');
          return riotGet(lgUrl, key).then(function (entries) {
            var pick = null;
            (entries || []).forEach(function (e) { if (!pick && e.queueType === 'RANKED_SOLO_5x5') pick = e; });
            if (!pick && entries && entries.length) pick = entries[0];
            if (!pick) { rows.push({ team: it.team, input: it.value, err: '솔로랭크 기록 없음(언랭)' }); return; }
            rows.push({ team: it.team, input: it.value, tier: pick.tier, rank: pick.rank, lp: pick.leaguePoints || 0, score: estScore(pick.tier, pick.rank, pick.leaguePoints || 0) });
          });
        });
      }).catch(function (err) {
        if (!apiError) apiError = err;
        rows.push({ team: it.team, input: it.value, err: (err && err.status === 404) ? '소환사 없음' : ((err && (err.status === 401 || err.status === 403)) ? '키 오류/만료' : ((err && err.status === 429) ? '요청 한도 초과' : '요청 실패(네트워크/CORS)')) });
      });
    });
    chain.then(function () {
      box.className = 'result-body';
      var html = '';
      ['mine', 'enemy'].forEach(function (tm) {
        var rr = rows.filter(function (r) { return r.team === tm; });
        if (!rr.length) return;
        var scored = rr.filter(function (r) { return r.score != null; });
        var avg = scored.length ? Math.round(scored.reduce(function (s, r) { return s + r.score; }, 0) / scored.length) : null;
        html += '<div><b>' + (tm === 'mine' ? '우리 팀' : '적 팀') + '</b> 평균 MMR 추정 <b>' + (avg != null ? avg : '—') + '</b><ul>';
        rr.forEach(function (r) {
          html += '<li>' + esc(r.input) + ' — ' + (r.tier ? esc(tierText(r)) + ' (추정 ' + r.score + ')' : '<span class="dim">' + esc(r.err || '—') + '</span>') + '</li>';
        });
        html += '</ul></div>';
      });
      if (apiError) {
        html += '<div class="c-red small">일부 요청이 실패했습니다. 브라우저에서 Riot API가 CORS/네트워크로 막히면 PC 앱에서 불러와 주세요. (키 만료 시 새 키로 다시 시도)</div>';
      } else {
        html += '<div class="small dim">MMR 추정 점수는 공식 수치가 아닙니다 (티어·디비전·LP 환산).</div>';
      }
      box.innerHTML = html;
    });
  }

  // ------------------------------------------------------------ 로그인/회원가입
  function sbConfigured() { return !!(CFG.SUPABASE_URL && CFG.SUPABASE_ANON_KEY); }
  function sbFetch(path, method, body, token) {
    var headers = { apikey: CFG.SUPABASE_ANON_KEY, 'Content-Type': 'application/json' };
    if (token) headers.Authorization = 'Bearer ' + token;
    return fetch(String(CFG.SUPABASE_URL).replace(/\/+$/, '') + path, { method: method, headers: headers, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) {
        return r.text().then(function (t) {
          var doc = {}; try { doc = t ? JSON.parse(t) : {}; } catch (e) { doc = {}; }
          if (!r.ok) { var err = new Error(doc.error_description || doc.msg || doc.msg || ('HTTP ' + r.status)); err.status = r.status; throw err; }
          return doc;
        });
      });
  }
  function setSession(s) {
    if (s) localStorage.setItem('linecoach_session', JSON.stringify(s)); else localStorage.removeItem('linecoach_session');
  }
  function getSession() {
    try { return JSON.parse(localStorage.getItem('linecoach_session') || 'null'); } catch (e) { return null; }
  }
  function showAuth(msg, isErr) {
    var box = el('auth-msg');
    box.className = 'result-body' + (isErr ? '' : ' muted');
    box.textContent = msg;
  }
  function refreshAuthUI() {
    var mode = el('auth-mode');
    if (mode) mode.textContent = sbConfigured() ? '— 서버 연결됨(Supabase)' : '— 로컬 데모';
    var s = getSession();
    if (s && (s.email || s.key)) {
      showAuth('로그인됨: ' + (s.email || '(라이선스 키)') + ' · ' + (s.via || '라이선스'), false);
      return;
    }
    if (sbConfigured()) {
      showAuth('서버 연결됨(Supabase) — 이메일·비밀번호로 회원가입/로그인할 수 있습니다. 가입 후 메일로 온 확인 링크를 누른 뒤 로그인하세요.', false);
      return;
    }
    showAuth('웹은 정적 사이트라 서버 계정은 Supabase 설정 후에 켜집니다. 지금은 라이선스 키 검증(Gumroad)을 시도하거나 PC 앱에서 로그인하세요.', false);
  }
  function gumroadVerify(key) {
    if (!CFG.GUMROAD_PRODUCT_ID) {
      showAuth('관리자가 web/config.js의 GUMROAD_PRODUCT_ID를 넣어야 키 검증이 됩니다. 지금은 PC 앱에서 로그인해 주세요.', true);
      return;
    }
    var body = new URLSearchParams();
    body.set('product_id', CFG.GUMROAD_PRODUCT_ID);
    body.set('license_key', key);
    body.set('increment_uses_count', 'false');
    showAuth('라이선스 키 확인 중…', false);
    fetch('https://api.gumroad.com/v2/licenses/verify', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: body.toString() })
      .then(function (r) { return r.json(); })
      .then(function (doc) {
        if (doc && doc.success) {
          var p = doc.purchase || {};
          if (p.refunded || p.chargebacked || p.disputed || p.subscription_ended_at || p.subscription_cancelled_at) {
            showAuth('유효하지 않은 구독입니다 (환불/종료).', true); return;
          }
          setSession({ email: el('auth-email').value.trim(), key: key, via: '라이선스 키' });
          showAuth('로그인 완료 — 라이선스가 확인되었습니다.', false);
        } else {
          showAuth('라이선스 키 확인 실패: ' + ((doc && doc.message) || '유효하지 않은 키'), true);
        }
      })
      .catch(function () {
        showAuth('브라우저에서 Gumroad 검증이 막혔거나 오프라인입니다. PC 앱에서 같은 키로 로그인해 주세요.', true);
      });
  }
  function doLogin() {
    var email = el('auth-email').value.trim(), key = el('auth-key').value.trim(), pw = el('auth-pw').value;
    if (key) { gumroadVerify(key); return; }
    if (!sbConfigured()) {
      showAuth('서버 로그인(Supabase)이 아직 설정되지 않았습니다. PC 앱에서 이메일+비밀번호(로컬 계정)로 로그인하거나 라이선스 키를 입력하세요.', true);
      return;
    }
    if (!email || !pw) { showAuth('이메일과 비밀번호를 입력하세요.', true); return; }
    showAuth('로그인 중…', false);
    sbFetch('/auth/v1/token?grant_type=password', 'POST', { email: email, password: pw })
      .then(function (doc) {
        if (!doc.access_token) throw new Error('세션 없음');
        setSession({ email: email, access_token: doc.access_token, refresh_token: doc.refresh_token, via: '서버 계정' });
        showAuth('로그인 완료 — 서버 계정: ' + email, false);
      })
      .catch(function (err) { showAuth('로그인 실패: ' + err.message, true); });
  }
  function doSignup() {
    var email = el('auth-email').value.trim(), pw = el('auth-pw').value, key = el('auth-key').value.trim();
    if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { showAuth('이메일 형식을 확인하세요.', true); return; }
    if (pw.length < 6) { showAuth('비밀번호는 6자 이상으로 정해 주세요.', true); return; }
    if (!sbConfigured()) {
      showAuth('웹은 정적 데모라 회원가입 계정은 서버(Supabase)가 있어야 저장됩니다. 지금은 PC 앱에서 가입해 주세요 — 계정은 PC 앱에서 이 PC에 저장됩니다.', true);
      return;
    }
    showAuth('가입 중…', false);
    sbFetch('/auth/v1/signup', 'POST', { email: email, password: pw })
      .then(function (doc) {
        if (doc.access_token) {
          setSession({ email: email, access_token: doc.access_token, refresh_token: doc.refresh_token, via: '서버 계정' });
          showAuth('회원가입 완료 — 로그인되었습니다.', false);
          if (key) gumroadVerify(key);
        } else {
          showAuth('가입 요청 완료 — 이메일로 온 확인 링크를 누른 뒤 로그인하세요.', false);
        }
      })
      .catch(function (err) { showAuth('회원가입 실패: ' + err.message, true); });
  }
  function doLogout() {
    var s = getSession();
    if (s && s.access_token && sbConfigured()) {
      sbFetch('/auth/v1/logout', 'POST', null, s.access_token).catch(function () {});
    }
    setSession(null);
    showAuth('로그아웃되었습니다.', false);
  }

  // ------------------------------------------------------------ 다운로드 버튼
  // DOWNLOAD_URL = GitHub Release의 Windows 실행 파일(LOLCoaching.exe).
  // 최신 Release에 그 자산이 아직 없으면 DOWNLOAD_FALLBACK_URL(zip)로 폴백해 404를 피합니다.
  var dlState = { checked: false, hasExe: false };
  function hasExeAsset(doc) {
    var assets = (doc && doc.assets) || [];
    for (var i = 0; i < assets.length; i++) {
      if (assets[i] && assets[i].name === 'LOLCoaching.exe') return true;
    }
    return false;
  }
  function resolveDownloadUrl(releaseDoc) {
    var exe = String(CFG.DOWNLOAD_URL || '').trim();
    var zip = String(CFG.DOWNLOAD_FALLBACK_URL || '').trim();
    if (!exe) return '';
    if (zip && !hasExeAsset(releaseDoc)) return zip;
    return exe;
  }
  function updateDownloadNote() {
    var note = '';
    if (dlState.checked) {
      note = dlState.hasExe
        ? 'Windows 실행 파일(LOLCoaching.exe)을 바로 받습니다.'
        : 'Windows 실행 파일(.exe)을 빌드 중입니다 — 지금은 zip으로 받아 주세요.';
    } else if (String(CFG.DOWNLOAD_URL || '').trim()) {
      note = 'Windows 실행 파일(LOLCoaching.exe) 다운로드';
    } else {
      note = '다운로드 링크 준비 중 — 곧 열립니다.';
    }
    var n = el('download-note');
    if (n) n.textContent = note;
  }
  var EXE_CACHE_KEY = 'lc_exe_release_v1';
  function readExeCache() {
    try {
      var raw = localStorage.getItem(EXE_CACHE_KEY);
      if (!raw) return null;
      var c = JSON.parse(raw);
      if (c && typeof c.t === 'number' && (Date.now() - c.t) < 10 * 60 * 1000) return !!c.ok;
    } catch (e) { /* 저장소 접근 불가 시 캐시 없이 진행 */ }
    return null;
  }
  function writeExeCache(ok) {
    try { localStorage.setItem(EXE_CACHE_KEY, JSON.stringify({ ok: !!ok, t: Date.now() })); } catch (e) {}
  }
  function checkExeRelease() {
    var repo = String(CFG.GITHUB_REPO || '').trim();
    if (!repo || !String(CFG.DOWNLOAD_URL || '').trim()) return;
    var cached = readExeCache();
    if (cached !== null) { dlState.checked = true; dlState.hasExe = cached; updateDownloadNote(); return; }
    fetch('https://api.github.com/repos/' + repo + '/releases/latest', { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (doc) {
        dlState.checked = true; dlState.hasExe = hasExeAsset(doc);
        writeExeCache(dlState.hasExe); updateDownloadNote();
      })
      .catch(function () { dlState.checked = true; dlState.hasExe = false; updateDownloadNote(); });
  }
  function doDownload() {
    var exe = String(CFG.DOWNLOAD_URL || '').trim();
    var zip = String(CFG.DOWNLOAD_FALLBACK_URL || '').trim();
    if (!exe) {
      var msg = '다운로드 파일을 준비 중입니다. 잠시 후 다시 확인해 주세요.';
      ['download-note', 'download-note-top'].forEach(function (id) { var n = el(id); if (n) n.textContent = msg; });
      toast(msg);
      return;
    }
    if (!zip) { window.open(exe, '_blank', 'noopener'); return; }
    if (dlState.hasExe) { window.open(exe, '_blank', 'noopener'); return; }
    window.open(zip, '_blank', 'noopener');
    if (dlState.checked) {
      var noteMsg = 'Windows 실행 파일(.exe)을 빌드 중입니다 — 지금은 zip으로 받아 주세요.';
      ['download-note', 'download-note-top'].forEach(function (id) { var n = el(id); if (n) n.textContent = noteMsg; });
      toast(noteMsg);
    }
  }

  // ------------------------------------------------------------ 초기화
  function init() {
    // 가격/구매 링크
    if (el('price-pill') && CFG.PRICE_TEXT) el('price-pill').textContent = CFG.PRICE_TEXT;
    var pl = el('purchase-link');
    if (pl && CFG.PURCHASE_URL) pl.href = CFG.PURCHASE_URL;
    else if (pl) { pl.addEventListener('click', function (e) { e.preventDefault(); toast('구독 링크를 준비 중입니다.'); }); }

    // 챔프 목록 datalist
    var dl = el('champ-list');
    if (dl) {
      var names = Object.keys(CH).map(function (k) { return CH[k].ko; }).sort(function (a, b) { return a.localeCompare(b, 'ko'); });
      dl.innerHTML = names.map(function (n) { return '<option value="' + esc(n) + '"></option>'; }).join('');
    }

    // 다운로드 버튼 (Release .exe 준비 여부 확인 후 없으면 zip 폴백)
    document.querySelectorAll('.js-download').forEach(function (b) { b.addEventListener('click', doDownload); });
    updateDownloadNote();
    checkExeRelease();

    // 도구 이벤트
    var rb = el('recommend-btn');
    if (rb) rb.addEventListener('click', renderRecommend);
    var rc = el('recommend-clear');
    if (rc) rc.addEventListener('click', function () {
      ['my-champ', 'enemy-1', 'enemy-2', 'enemy-3', 'enemy-4', 'enemy-5'].forEach(function (id) { el(id).value = ''; });
      renderRecommend();
    });
    ['my-champ', 'my-role', 'enemy-1', 'enemy-2', 'enemy-3', 'enemy-4', 'enemy-5'].forEach(function (id) {
      var n = el(id); if (n) n.addEventListener('change', renderRecommend);
    });

    // 판단 이벤트
    var sliderPairs = [['lane-hp', 'lane-hp-val'], ['lane-mana', 'lane-mana-val']];
    sliderPairs.forEach(function (p) {
      var s = el(p[0]);
      if (s) s.addEventListener('input', function () { el(p[1]).textContent = s.value; });
    });
    var jb = el('judge-btn');
    if (jb) jb.addEventListener('click', renderJudge);

    // 티어/로그인
    var tb = el('tier-btn'); if (tb) tb.addEventListener('click', loadTiers);
    var bl = el('btn-login'); if (bl) bl.addEventListener('click', doLogin);
    var bs = el('btn-signup'); if (bs) bs.addEventListener('click', doSignup);
    var bo = el('btn-logout'); if (bo) bo.addEventListener('click', doLogout);
    refreshAuthUI();

    // 첫 화면 예시 (바로 결과가 보이도록)
    if (el('my-champ') && !el('my-champ').value) el('my-champ').value = '아리';
    if (el('enemy-1') && !el('enemy-1').value) el('enemy-1').value = '제드';
    renderRecommend();
    renderJudge();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  // 테스트/디버그용 노출
  window.LineCoachWeb = { classify: classify, counterFor: counterFor, recommendBuild: recommendBuild, decideLane: decideLane, decideTeam: decideTeam, resolveChamp: resolveChamp, estScore: estScore, resolveDownloadUrl: resolveDownloadUrl, hasExeAsset: hasExeAsset };
})();
