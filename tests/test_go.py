"""길안내 고르기 페이지(/go)와 길찾기 링크."""
import os
from unittest import mock

from ttaemachum import go, mcp_min
from ttaemachum.nightcare import map_link


def test_go_page_has_three_maps_and_phone():
    s, h, b = mcp_min.handle_http("GET", "/go", "n=%EC%84%9C%ED%98%84365%EC%9D%98%EC%9B%90&lat=37.38&lng=127.12&t=031-697-8975")
    page = b.decode()
    assert s == 200 and "text/html" in h["Content-Type"]
    assert "kakaomap://route?ep=37.38,127.12" in page and "tmap://route?goalname=" in page and "nmap://route/car?dlat=37.38" in page
    assert 'href="tel:031-697-8975"' in page and "서현365의원" in page


def test_go_page_escapes_and_drops_bad_coords():
    s, _, b = mcp_min.handle_http("GET", "/go", "n=%3Cscript%3Ex&lat=0&lng=0&t=1;alert(1)")
    page = b.decode()
    assert "<script>x" not in page and "&lt;script&gt;" in page
    assert "kakaomap://search" in page and "route?ep=0" not in page     # 나라 밖 좌표는 버리고 이름으로
    assert 'tel:11"' in page                                           # 전화번호는 숫자·하이픈만
    assert mcp_min.handle_http("GET", "/go", "")[0] == 400


def test_map_link_uses_picker_when_base_url_set():
    r = {"name": "홈닥터의원", "lat": 37.4, "lon": 127.1, "tel": "031-723-0988"}
    with mock.patch.dict(os.environ, {"PUBLIC_BASE_URL": "https://example.org/"}):
        assert map_link(r).startswith("https://example.org/go?n=")
    with mock.patch.dict(os.environ, {"PUBLIC_BASE_URL": ""}):
        assert map_link(r).startswith("https://map.kakao.com/link/to/")
        assert map_link({"name": "어린이집"}).startswith("https://map.kakao.com/link/search/")
