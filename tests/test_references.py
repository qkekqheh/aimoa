"""자료 3단계 기준: 2단계(대학병원·학회 공개 자료)는 '더 알아보기'에 링크로만, 숫자 없이."""
import re

from ttaemachum import guide, official
from ttaemachum.tools import get_parenting_guide

HEAD = "### 더 알아보기"
BD = "2025-06-15"


def _ref_block(md: str) -> list[str]:
    lines = md.split("\n")
    if HEAD not in md:
        return []
    i = next(k for k, l in enumerate(lines) if l.startswith(HEAD)) + 1
    out = []
    while i < len(lines) and lines[i].startswith("- "):
        out.append(lines[i]); i += 1
    return out


def test_reference_topics_exist():
    for key in official.REFERENCES:
        assert key in guide.TOPICS, key


def test_reference_domains_tier2_only():
    for key, refs in official.REFERENCES.items():
        for org, title, url, about in refs:
            assert url.startswith("https://"), url
            assert any(d in url for d in official.REFERENCE_DOMAINS), url
            assert not any(d in url for d in ("blog", "cafe", "tistory", "namu", "youtube")), url


def test_reference_text_has_no_numbers():
    for refs in official.REFERENCES.values():
        for org, title, url, about in refs:
            assert not re.search(r"\d", org + title + about), (title, about)


def test_tier2_never_in_official_sources():
    for sid, s in official.SOURCES.items():
        assert not any(d in s["url"] for d in ("snuh.org", "amc.seoul.kr")), sid


def test_guide_renders_references_below_official_text():
    for key in official.REFERENCES:
        title = guide.TOPICS[key]["title"]
        md = get_parenting_guide(BD, title)["markdown"]
        if get_parenting_guide(BD, title)["topic"] != key:
            continue
        refs = _ref_block(md)
        assert refs, key
        assert md.index(HEAD) > md.index("**먼저 챙길 일**")
        assert md.index(HEAD) < md.index("**근거**")
        for line in refs:
            if line.startswith("- 링크 확인일"):
                continue
            visible = re.sub(r"\(https?://[^)]+\)", "", line)
            assert not re.search(r"\d", visible), line


def test_tier2_links_only_in_reference_section():
    for key in official.REFERENCES:
        md = get_parenting_guide(BD, guide.TOPICS[key]["title"])["markdown"]
        if HEAD not in md:
            continue
        before = md[:md.index(HEAD)]
        assert "snuh.org" not in before and "amc.seoul.kr" not in before


def test_topic_without_reference_has_no_section():
    for q in ("대소변 가리기", "RSV", "중이염", "이유식", "발달"):
        md = get_parenting_guide(BD, q)["markdown"]
        assert HEAD not in md, q


def test_no_video_column_or_adult_pages():
    for refs in official.REFERENCES.values():
        for org, title, url, about in refs:
            assert "/tv/" not in url and "bbs" not in url and "영상" not in about, url
            assert "nMedInfo" in url, url          # 대학병원 의학정보(질환 설명) 페이지만


def test_reference_checked_date_shown_in_full_view():
    md = get_parenting_guide(BD, "열성 경련")["markdown"]
    assert f"링크 확인일 {official.REF_CHECKED}" in md


def test_brief_keeps_only_short_source_and_full_view_keeps_references():
    # 짧게 볼 때는 '출처: 기관' 한 줄만(사용자 의견 2026-12-07), 참고 링크·문서명은 자세히 보기에
    from ttaemachum.dispatch import run_text
    out = run_text("get_parenting_guide", {"birth_date": BD, "topic": "열성 경련"})[0]
    assert HEAD not in out and "더 알아보기" not in out and "근거" not in out
    assert out.rstrip().split("\n")[-1].startswith("출처: 질병관리청")
    full = run_text("get_parenting_guide", {"birth_date": BD, "topic": "열성 경련", "detail": "full"})[0]
    assert "snuh.org" in full and "「열성 경련」" in full


def test_full_title_finds_its_own_topic():
    for key, topic in guide.TOPICS.items():
        assert guide.find_topic(topic["title"]) == key, (key, topic["title"])
