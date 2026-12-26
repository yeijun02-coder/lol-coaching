# -*- coding: utf-8 -*-
"""PC 앱과 같은 데이터(data/*.json)를 웹(web/data/*.js)에서도 쓰도록 JS 래퍼로 내보낸다.

file:// 로 index.html을 바로 열어도 동작하도록 fetch 대신 <script>로 로드되는 JS 변수로 넣는다.
사용법:  python tools/build_web_data.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
WEB_ROOT = os.path.join(ROOT, "web") if os.path.isdir(os.path.join(ROOT, "web")) else os.path.join(os.path.dirname(ROOT), "web")
WEB_DATA = os.path.join(WEB_ROOT, "data")


def _write(name, var, obj):
    os.makedirs(WEB_DATA, exist_ok=True)
    path = os.path.join(WEB_DATA, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write("// 자동 생성: tools/build_web_data.py — data/%s 에서 변환\n" % name.replace(".js", ".json"))
        f.write("window.%s = %s;\n" % (var, json.dumps(obj, ensure_ascii=False, separators=(",", ":"))))
    return path


def main():
    champs = json.load(open(os.path.join(DATA, "champions_ko.json"), encoding="utf-8"))
    items = json.load(open(os.path.join(DATA, "items_ko.json"), encoding="utf-8"))
    counters = json.load(open(os.path.join(DATA, "counters_ko.json"), encoding="utf-8"))
    _write("champions.js", "LC_CHAMPIONS", champs)
    _write("items.js", "LC_ITEMS", {"version": items.get("version", ""), "items": items.get("items", {})})
    _write("counters.js", "LC_COUNTERS", counters)
    print("web data written:", os.listdir(WEB_DATA))


if __name__ == "__main__":
    main()
