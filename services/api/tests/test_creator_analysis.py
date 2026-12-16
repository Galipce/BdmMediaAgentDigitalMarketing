"""Spec 0018 (plan step 6): the creator analysis — what it shows and what the panel computes (AC-4, AC-5;
R-7a of Revision 1)."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.instagram_client import IgPost
from app.models import CreatorAnalysis
from tests.instagram_flow import ACCOUNT_ID, LONG_TOKEN, analysis_url, connect, fake_creator_ai, fake_instagram, make_posts
from tests.outreach_flow import Setup


def _run(s: Setup, client=None):
    return (client or s.editor).post(analysis_url(s.ws["id"]))


def test_editor_starts_and_every_role_reads(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig, fake_creator_ai():
        s = Setup()
        connect(s.manager, s.ws["id"])
        empty = s.viewer.get(analysis_url(s.ws["id"])).json()
        assert empty == {"analysis": None, "remainingToday": 3, "running": False}
        reads, tokens = len(ig.users_read), len(ig.tokens_used)
        r = _run(s)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["remainingToday"] == 2 and body["running"] is False
        a = body["analysis"]
        assert a["generatedBy"] == "mert@ornek.com" and a["generatedAt"] == fixed_now.isoformat()
        # the period is the analysed posts' span (50 posts, one a day)
        assert a["periodEnd"] == datetime(2026, 12, 14, 19, 0, tzinfo=UTC).isoformat()
        assert a["periodStart"] == (datetime(2026, 12, 14, 19, 0, tzinfo=UTC) - timedelta(days=49)).isoformat()
        assert a["stats"]["followers"] == 18400 and a["stats"]["postsAnalyzed"] == 50
        assert a["stats"]["reach30d"] == 212000
        assert set(a["text"]) == {"niche", "topics", "tone", "audience", "categories"}
        assert a["fewPosts"] is False and a["captionsMissing"] is False
        assert ig.posts_limits == [50]
        # Revision 2 (review MINOR-3): profile, posts, reach and audience all read the stored account,
        # with the stored token
        assert ig.users_read[reads:] == [ACCOUNT_ID] * 4
        assert ig.tokens_used[tokens:] == [LONG_TOKEN] * 4
        for c in (s.owner, s.manager, s.viewer):
            assert c.get(analysis_url(s.ws["id"])).json()["analysis"] == a


def test_numbers_computed_by_the_panel(api_client: TestClient, db_session: Session, fixed_now):
    """R-9, G-5: per-type counts and averages, the top 5 by likes + comments, newest first on a tie."""
    base = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    def post(i: int, media: str, product: str | None, likes: int, comments: int) -> IgPost:
        return IgPost(media, product, base - timedelta(days=i), f"Metin {i}", likes, comments, f"https://www.instagram.com/p/{i}/")

    posts = [
        post(0, "VIDEO", "REELS", 100, 0),
        post(1, "VIDEO", "REELS", 300, 10),
        post(2, "CAROUSEL_ALBUM", "FEED", 90, 10),  # 100, ties with post 0 (newer wins)
        post(3, "IMAGE", "FEED", 50, 0),
        post(4, "VIDEO", "FEED", 500, 0),
        post(5, "IMAGE", "FEED", 20, 0),
        post(6, "CAROUSEL_ALBUM", "FEED", 200, 0),
    ]
    with fake_instagram() as ig, fake_creator_ai():
        ig.posts = posts
        s = Setup()
        connect(s.manager, s.ws["id"])
        a = _run(s).json()["analysis"]
        assert a["stats"]["formats"] == [
            {"type": "reels", "posts": 2, "avgEngagement": 205},
            {"type": "video", "posts": 1, "avgEngagement": 500},
            {"type": "carousel", "posts": 2, "avgEngagement": 150},
            {"type": "image", "posts": 2, "avgEngagement": 35},
        ]
        assert a["stats"]["avgEngagement"] == round((100 + 310 + 100 + 50 + 500 + 20 + 200) / 7)
        top = [(t["rank"], t["permalink"], t["engagement"]) for t in a["topPosts"]]
        assert top == [
            (1, "https://www.instagram.com/p/4/", 500),
            (2, "https://www.instagram.com/p/1/", 310),
            (3, "https://www.instagram.com/p/6/", 200),
            (4, "https://www.instagram.com/p/0/", 100),
            (5, "https://www.instagram.com/p/2/", 100),
        ]
        assert a["topPosts"][0]["why"] == "Sıra 1: güçlü açılış." and a["topPosts"][0]["type"] == "video"


def test_refresh_replaces_the_previous_analysis(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig, fake_creator_ai():
        s = Setup()
        connect(s.manager, s.ws["id"])
        first = _run(s).json()["analysis"]
        ig.followers = 19000
        second = _run(s, s.manager).json()["analysis"]
        assert second["stats"]["followers"] == 19000 and second["generatedBy"] == "ayse@ornek.com"
        assert first != second
        assert db_session.query(CreatorAnalysis).count() == 1


def test_few_posts_and_no_posts(api_client: TestClient, db_session: Session, fixed_now):
    """G-6."""
    with fake_instagram() as ig, fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        ig.posts = make_posts(3)
        a = _run(s).json()["analysis"]
        assert a["fewPosts"] is True and a["stats"]["postsAnalyzed"] == 3 and len(a["topPosts"]) == 3
        ig.posts = make_posts(4)  # the edge: 1-4 posts are "few"
        assert _run(s).json()["analysis"]["fewPosts"] is True
        ig.posts = []
        calls = len(ai.payloads)
        r = _run(s)
        assert r.status_code == 422 and r.json()["error"]["code"] == "INSTAGRAM_NO_POSTS"
        assert len(ai.payloads) == calls  # the model is not asked
        assert s.viewer.get(analysis_url(s.ws["id"])).json()["analysis"]["stats"]["postsAnalyzed"] == 4
        ig.posts = make_posts(5)  # the failure cost nothing: the third run of the day still goes
        assert _run(s).json()["analysis"]["fewPosts"] is False


def test_audience_only_from_100_followers_and_as_percentages(api_client: TestClient, db_session: Session, fixed_now):
    """R-7, AC-5."""
    with fake_instagram() as ig, fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        a = _run(s).json()["analysis"]
        assert a["audience"]["age"] == [
            {"label": "25-34", "percent": 46.0},
            {"label": "18-24", "percent": 28.0},
            {"label": "35-44", "percent": 17.0},
        ]
        assert [g["label"] for g in a["audience"]["gender"]] == ["Kadın", "Erkek", "Belirtilmemiş"]
        assert len(a["audience"]["country"]) == 3 and a["text"]["audience"] is not None
        ig.followers = 100  # the edge: 100 and above have an audience
        a = _run(s).json()["analysis"]
        assert a["audience"] is not None and a["text"]["audience"] is not None
        ig.followers = 99
        a = _run(s).json()["analysis"]
        assert a["audience"] is None and a["text"]["audience"] is None
        assert ai.payloads[-1]["audience"] is None


def test_fields_instagram_does_not_give(api_client: TestClient, db_session: Session, fixed_now):
    """Revision 1 / R-7a: no captions, no reels flag, no audience, no reach → still an analysis."""
    with fake_instagram() as ig, fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        ig.posts = make_posts(8, captions=False, reels=False)
        ig.audience_value = None
        ig.reach_value = None
        r = _run(s)
        assert r.status_code == 200, r.text
        a = r.json()["analysis"]
        assert a["captionsMissing"] is True
        assert {f["type"] for f in a["stats"]["formats"]} <= {"video", "carousel", "image"}  # no "reels"
        assert a["audience"] is None and a["stats"]["reach30d"] is None
        assert all(p["caption"] == "" for p in ai.payloads[-1]["posts"])
