"""검수·드라이런용 픽스처: 정상 2 + 자막없음 1 + 네트워크실패 1."""
from __future__ import annotations
from .extractor import FakeExtractor
from .subparser import Segment

_SEGS_A = [
    Segment(1.2, "안녕하세요 오늘은 김치찌개를 끓여볼게요"),
    Segment(15.0, "돼지고기 목살 300g을 준비합니다"),
    Segment(42.5, "김치 반 포기를 먹기 좋게 썰어주세요 *중요* [팁]"),
    Segment(80.0, "냄비에 기름을 두르고 고기를 볶습니다"),
    Segment(150.3, "물 500ml를 붓고 15분간 끓입니다"),
    Segment(3725.0, "완성입니다 맛있게 드세요 <b>구독</b> 부탁해요"),
]
_SEGS_B = [
    Segment(3.0, "계란말이 만들기 시작합니다"),
    Segment(20.0, "계란 4개를 풀고 소금 약간"),
    Segment(55.0, "약불에서 돌돌 말아주세요"),
]


def build_fake_extractor() -> FakeExtractor:
    fixtures = {
        "aaaaaaaaaaa": ({"id": "aaaaaaaaaaa", "title": "백종원 김치찌개 | 최고의 레시피",
                         "channel": "요리채널/테스트", "upload_date": "20260101",
                         "duration": 3800, "webpage_url": "https://www.youtube.com/watch?v=aaaaaaaaaaa",
                         "sub_kind": "수동(ko)"}, _SEGS_A),
        "bbbbbbbbbbb": ({"id": "bbbbbbbbbbb", "title": "초간단 계란말이",
                         "channel": "요리채널/테스트", "upload_date": "20260215",
                         "duration": 300, "webpage_url": "https://www.youtube.com/watch?v=bbbbbbbbbbb",
                         "sub_kind": "자동 생성(ko)"}, _SEGS_B),
        "ccccccccccc": ({"id": "ccccccccccc", "title": "자막 없는 브이로그", "channel": "요리채널/테스트",
                         "upload_date": "20260301", "duration": 100,
                         "webpage_url": "https://www.youtube.com/watch?v=ccccccccccc"}, None),
        # ddddddddddd: fixtures에 없음 → ExtractError(실패 격리 시연)
    }
    listing = [{"id": "aaaaaaaaaaa", "title": "백종원 김치찌개 | 최고의 레시피"},
               {"id": "bbbbbbbbbbb", "title": "초간단 계란말이"},
               {"id": "ccccccccccc", "title": "자막 없는 브이로그"},
               {"id": "ddddddddddd", "title": "삭제된 영상"}]
    return FakeExtractor(fixtures, listing)
