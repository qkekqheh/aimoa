"""길안내 고르기 페이지(/go): 장소 하나를 카카오맵·티맵·네이버 지도로 바로 열거나 전화를 건다.

카카오톡 말풍선에서는 https 주소만 눌리므로, 앱 주소(kakaomap:// · tmap:// · nmap://)는 이 페이지의 버튼에 둔다.
앱이 없으면 잠시 뒤 웹 지도(카카오·네이버)나 앱 설치 화면(티맵)으로 넘어간다. 인증키가 필요 없다.
"""
import html
import re
from urllib.parse import parse_qs, quote

APP_NAME = "aimoa"          # 네이버 지도 앱 주소에 넣는 호출 앱 이름


def _num(v, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None


def links(name: str, lat=None, lng=None, addr: str = "") -> dict:
    """버튼마다 (앱 주소, 앱이 없을 때 주소)."""
    lat, lng = _num(lat, 33, 39), _num(lng, 124, 132)     # 대한민국 범위 밖 좌표는 버린다
    n = quote(name)
    q = quote(f"{name} {addr}".strip()) if addr and not (lat and lng) else n
    if lat and lng:
        kakao = (f"kakaomap://route?ep={lat},{lng}&by=CAR", f"https://map.kakao.com/link/to/{n},{lat},{lng}")
        tmap = f"tmap://route?goalname={n}&goalx={lng}&goaly={lat}"
        naver = (f"nmap://route/car?dlat={lat}&dlng={lng}&dname={n}&appname={APP_NAME}",
                 f"https://map.naver.com/p/search/{q}")
    else:
        kakao = (f"kakaomap://search?q={q}", f"https://map.kakao.com/link/search/{q}")
        tmap = f"tmap://search?name={n}"
        naver = (f"nmap://search?query={q}&appname={APP_NAME}", f"https://map.naver.com/p/search/{q}")
    return {"kakao": kakao, "tmap": tmap, "naver": naver}


def page(query: str) -> tuple[int, str]:
    q = {k: v[0] for k, v in parse_qs(query or "").items()}
    name = (q.get("n") or "").strip()[:60]
    if not name:
        return 400, "<!DOCTYPE html><meta charset='utf-8'><p>장소 이름이 없습니다.</p>"
    addr = (q.get("a") or "").strip()[:120]
    tel = re.sub(r"[^0-9-]", "", q.get("t") or "")[:20]
    L = links(name, q.get("lat"), q.get("lng"), addr)
    e = lambda s: html.escape(s, quote=True)
    btn = lambda key, label, app, web: (f'<a class="b {key}" href="{e(web)}" data-app="{e(app)}">{label}</a>')
    body = [
        f"<h1>{e(name)}</h1>",
        f'<p class="ad">{e(addr)}</p>' if addr else "",
        '<p class="lb">어떤 앱으로 길안내할까요?</p>',
        # 순서: 차량 내비 1위 티맵 → 지도 앱 1위 네이버 지도 → 카카오맵(모바일인덱스·컨슈머인사이트). 한 번 고른 앱은 다음부터 맨 위로.
        '<div id="apps">',
        btn("tmap", "티맵으로 길안내", L["tmap"], "#store"),
        btn("naver", "네이버 지도로 길안내", *L["naver"]),
        btn("kakao", "카카오맵으로 길안내", *L["kakao"]),
        "</div>",
        f'<a class="b tel" href="tel:{e(tel)}">전화 걸기 {e(tel)}</a>' if tel else "",
        '<p class="ft">앱이 없으면 웹 지도(티맵은 설치 화면)로 넘어가요. 가기 전에 전화로 진료·접수 시간을 확인하세요.</p>',
    ]
    doc = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(name)} 길안내</title>
<style>
:root{{color-scheme:light dark}}
body{{margin:0;font:17px/1.5 system-ui,-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;background:light-dark(#f5f2ed,#171513);color:light-dark(#24201c,#f1ece6)}}
main{{max-width:480px;margin:0 auto;padding:28px 18px}}
h1{{font-size:22px;margin:0 0 4px}}.ad{{margin:0 0 18px;color:light-dark(#655b52,#b8ada2);font-size:15px}}
.lb{{margin:8px 0 10px;font-size:15px;color:light-dark(#655b52,#b8ada2)}}
.b{{display:block;text-align:center;text-decoration:none;font-weight:700;border-radius:14px;padding:16px;margin:0 0 10px;min-height:56px;box-sizing:border-box}}
.kakao{{background:#fee500;color:#191600}}.tmap{{background:#3d4cf2;color:#fff}}.naver{{background:#03c75a;color:#fff}}
.tel{{background:light-dark(#fff,#25211e);color:light-dark(#24201c,#f1ece6);border:1px solid light-dark(#e3ddd5,#3a342f)}}
.ft{{font-size:13px;color:light-dark(#655b52,#b8ada2);margin-top:14px}}
</style></head><body><main>{''.join(body)}</main>
<script>
(function(){{
  var ua=navigator.userAgent||"", ios=/iPhone|iPad|iPod/.test(ua);
  var store=ios?"https://apps.apple.com/kr/app/id431589174":"https://play.google.com/store/apps/details?id=com.skt.tmap.ku";
  var box=document.getElementById("apps"), fav=null;
  try{{ fav=localStorage.getItem("ttm_map"); }}catch(e){{}}
  if(fav){{ var f=box.querySelector("a."+fav); if(f) box.insertBefore(f, box.firstChild); }}
  document.querySelectorAll("a[data-app]").forEach(function(a){{
    a.addEventListener("click",function(ev){{
      ev.preventDefault();
      try{{ localStorage.setItem("ttm_map", a.className.split(" ")[1]); }}catch(e){{}}
      var web=a.getAttribute("href")==="#store"?store:a.getAttribute("href"), left=false;
      var hide=function(){{left=true;}};
      document.addEventListener("visibilitychange",hide,{{once:true}}); window.addEventListener("pagehide",hide,{{once:true}});
      location.href=a.getAttribute("data-app");
      setTimeout(function(){{ if(!left && document.visibilityState==="visible") location.href=web; }},1600);
    }});
  }});
}})();
</script></body></html>"""
    return 200, doc
