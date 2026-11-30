# ruff: noqa: E501 — 글(캡션 · 소개)은 한 줄씩 두는 편이 읽기 쉽다
"""샘플 독자 · 게시물 내용 — showcase_photos.py(사진 그리기)와 seed_showcase.py(DB 심기)가 같이 쓴다.

의존성 없는 데이터만 둔다(사진 스크립트는 앱 없이 playwright 만 깔고 돈다).

- 책: app/static/covers/showcase 의 표지 17장(파일 이름 = 키). 문장(quote)은 저작권이 끝난 작품에서만,
  외국 작품은 원문을 직접 옮긴 한 줄이다. 저작권이 남은 책(한강 · 샐린저)은 문장을 넣지 않는다.
- 사진: 게시물이 쓰는 (표지, 장면) 짝만 그린다 — 파일 이름 <표지>-<장면>.jpg.
- 한 게시물의 사진은 비율이 같아야 한다(4:5 장면끼리 · 1:1 장면끼리).
"""

from typing import NamedTuple

COVER_DIR = "/static/covers/showcase"


class Book(NamedTuple):
    title: str
    author: str
    quote: str | None  # 저작권이 끝난 작품의 한 줄(직접 옮김) — 없으면 None
    cover: str  # 표지 주소(이 사이트의 /static/… 또는 https://)


def _sc(slug: str, title: str, author: str, quote: str | None = None) -> tuple[str, Book]:
    return slug, Book(title, author, quote, f"{COVER_DIR}/{slug}.jpg")


# 표지 파일 17장 — 사진은 이 책들로만 찍는다
SHOWCASE = dict(
    [
        _sc("1984", "1984", "조지 오웰", "전쟁은 평화, 자유는 예속, 무지는 힘."),
        _sc("animal-farm", "동물농장", "조지 오웰", "모든 동물은 평등하다. 그러나 어떤 동물은 다른 동물보다 더 평등하다."),
        _sc("azaleas", "진달래꽃", "김소월", "나 보기가 역겨워 가실 때에는 말없이 고이 보내 드리우리다"),
        _sc(
            "buckwheat",
            "메밀꽃 필 무렵",
            "이효석",
            "산허리는 온통 메밀밭이어서 피기 시작한 꽃이 소금을 뿌린 듯이 흐뭇한 달빛에 숨이 막힐 지경이다.",
        ),
        _sc("catcher", "호밀밭의 파수꾼", "J. D. 샐린저"),
        _sc("demian", "데미안", "헤르만 헤세", "새는 알을 깨고 나오려 싸운다. 알은 세계다. 태어나려는 자는 한 세계를 깨뜨려야 한다."),
        _sc(
            "gatsby",
            "위대한 개츠비",
            "F. 스콧 피츠제럴드",
            "그렇게 우리는 물결을 거스르는 배처럼, 끊임없이 과거로 떠밀리면서도 앞으로 나아간다.",
        ),
        _sc("human-acts", "소년이 온다", "한강"),
        _sc("lucky-day", "운수 좋은 날", "현진건", "괴상하게도 오늘은! 운수가 좋더니만……"),
        _sc(
            "metamorphosis",
            "변신",
            "프란츠 카프카",
            "어느 날 아침 뒤숭숭한 꿈에서 깨어난 그레고르 잠자는 침대 속에서 자기가 커다란 벌레로 변해 있는 것을 알았다.",
        ),
        _sc("no-longer-human", "인간 실격", "다자이 오사무", "부끄러움 많은 생애를 보내 왔습니다."),
        _sc("old-man-sea", "노인과 바다", "어니스트 헤밍웨이", "인간은 파멸당할 수는 있어도 패배하지는 않는다."),
        _sc("the-stranger", "이방인", "알베르 카뮈", "오늘 엄마가 죽었다. 아니, 어쩌면 어제였는지도 모른다."),
        _sc("the-white-book", "흰", "한강"),
        _sc("vegetarian", "채식주의자", "한강"),
        _sc("we-do-not-part", "작별하지 않는다", "한강"),
        _sc("wings", "날개", "이상", "날개야 다시 돋아라. 날자. 날자. 날자. 한 번만 더 날자꾸나."),
    ]
)

AL = "https://image.aladin.co.kr/product/"
# 사진 없는 게시물에만 쓰는 책 — 표지는 서점(알라딘) 주소(scripts/seed_posts.py 의 BOOKS 와 같다)
EXTRA = {
    "little-prince": Book("어린 왕자", "앙투안 드 생텍쥐페리", "가장 중요한 것은 눈에 보이지 않아.", AL + "2245/67/cover500/e912435521_1.jpg"),
    "siddhartha": Book("싯다르타", "헤르만 헤세", "지식은 전할 수 있어도 지혜는 전할 수 없다.", AL + "3536/26/cover500/e893746058_1.jpg"),
    "plague": Book("페스트", "알베르 카뮈", None, AL + "23483/56/cover500/ek79263858_1.jpg"),
    "under-wheel": Book("수레바퀴 아래서", "헤르만 헤세", None, AL + "2778/71/cover500/e942435144_1.jpg"),
}
BOOKS = SHOWCASE | EXTRA

# 장면 → 비율. 4:5 = 1080×1350, 1:1 = 1080×1080
SCENES = {
    "desk": "4:5",
    "page": "4:5",  # 필사 노트 — 게시물 문장을 손글씨로 옮겨 적고 형광펜(문장이 있는 책만)
    "cafe": "4:5",
    "shelf": "4:5",
    "lamp": "4:5",  # 밤 · 스탠드 불빛
    "train": "4:5",  # 기차 창가
    "rain": "4:5",  # 비 오는 창가
    "library": "4:5",  # 도서관 긴 책상
    "bed": "1:1",
    "park": "1:1",
    "picnic": "1:1",  # 체크무늬 돗자리
    "beach": "1:1",  # 모래사장
    "bedside": "1:1",  # 머리맡 협탁 · 휴대폰 · 안경
    "flatlay": "1:1",  # 리넨 위 위에서 내려다본 책 · 찻잔 · 마른 꽃
}


class Reader(NamedTuple):
    slug: str  # 이메일 앞부분(<slug>@sample.haedok.app)
    nickname: str
    bio: str  # ≤ 150자
    hue: int  # 프로필 그림의 기본 색(0~359)


READERS = [
    Reader("soeun", "소은", "시집과 짧은 소설을 소리 내어 읽어요.\n마음에 든 문장은 노트에 옮겨 적고요 ✍️", 340),
    Reader("taeo", "태오", "출퇴근 지하철 40분이 제 독서 시간. 얇은 고전부터 하나씩 읽고 있어요", 205),
    Reader("dahye", "다혜", "주말엔 동네 카페 창가 자리에서 한 권 ☕ 책이랑 커피 사진을 자주 올려요", 30),
    Reader("jaehee", "재희", "한강 작가의 책을 처음부터 다시 읽는 중. 천천히, 오래 머무르면서", 260),
    Reader("yoonseul", "윤슬", "바다 보러 갈 때마다 책 한 권 챙겨요. 여행지에서 읽은 책 기록", 185),
    Reader("garam", "가람", "디스토피아와 우화를 좋아해요. 읽고 나면 누군가와 꼭 이야기하고 싶어지는 책들", 120),
    Reader("saebyeok", "새벽세시", "다들 잠든 시간에 스탠드 켜고 읽어요. 불면증이 만들어 준 독서 습관", 230),
    Reader("chaewon", "채원", "국문과 대학원생. 밑줄 긋고 여백에 메모하는 걸 좋아해요", 290),
    Reader("jungho", "정호", "은퇴하고 젊을 때 읽던 책을 다시 읽습니다.\n그때와는 다른 데서 멈추게 되네요", 45),
    Reader("ara", "아라", "동네 독서 모임 '목요일 책상'을 꾸려요. 이달의 책 후기를 올립니다", 10),
    Reader("sihoo", "시후", "대학생. 이름만 알던 고전을 올해 처음 제대로 읽어 보는 중", 160),
    Reader("bookcat", "책방고양이", "육아 틈틈이 읽어요. 아이 낮잠 시간이 곧 독서 시간 🐈", 75),
]


class Post(NamedTuple):
    who: str  # Reader.slug
    book: str  # BOOKS 키
    status: str  # done | reading
    rating: int | None
    hours: float  # 몇 시간 전에 올렸나
    photos: tuple[str, ...]  # 장면 이름(사진 파일 <book>-<장면>.jpg). 비면 표지가 그림이 된다
    quote: bool  # 책의 문장을 게시물에 넣나(page 장면이 있으면 반드시 True)
    caption: str
    hot: bool = False  # 좋아요 · 댓글이 많이 붙는 인기 게시물


P = Post
POSTS = [
    # ── 최근 24시간
    P("taeo", "the-stranger", "done", 4, 0.6, ("train",), True, "퇴근길 2호선에서 마지막 장을 덮었어요. 뫼르소한테 화가 났다가, 이해됐다가, 마지막엔 이상하게 부러웠어요.\n바깥에서 보면 저도 꽤 이방인처럼 살고 있는 것 같기도 하고."),
    P("saebyeok", "no-longer-human", "done", 4, 2, ("lamp",), True, "새벽 세 시에 읽기엔 좀 위험한 책이었다. 요조의 수기를 읽는 내내 웃는 얼굴이 무서웠다."),
    P("dahye", "gatsby", "reading", None, 4, ("cafe", "desk"), False, "비 그친 오후, 창가 자리 득템 ☕ 개츠비 파티 장면 읽는 중인데 문장이 반짝반짝해요.", hot=True),
    P("jaehee", "the-white-book", "done", 5, 7, ("rain",), False, "흰 것들에 대한 짧은 글들. 한 꼭지 읽고 창밖을 오래 봤어요. 빨리 읽으면 안 되는 책."),
    P("bookcat", "lucky-day", "done", 5, 11, (), True, "아이 재우고 단편 하나. 제목이 이렇게 아플 수 있나요. 마지막 장면에서 한참 못 움직였어요."),
    P("ara", "demian", "done", 4, 19, ("library", "page"), True, "목요일 책상 11월의 책 🙂 다섯 명이 다섯 군데에 밑줄을 그어 왔어요. 저는 역시 알 이야기.\n||마지막에 데미안이 싱클레어에게 남긴 말||은 모임 끝나고도 한참 이야기했네요.", hot=True),
    # ── 그 전
    P("garam", "1984", "done", 5, 27, ("desk", "page"), True, "두 번째 읽는 1984. 처음엔 빅 브라더가 무서웠는데, 이번엔 ||윈스턴이 끝내 2 더하기 2가 5라고 믿게 되는 장면||이 제일 무서웠어요. 남의 일 같지 않아서.", hot=True),
    P("yoonseul", "old-man-sea", "done", 5, 33, ("beach", "picnic"), True, "강릉 바다 앞에서 노인과 바다. 너무 뻔한 조합인가 싶었는데, 파도 소리 들으면서 읽으니 산티아고가 바로 옆에 있는 것 같았어요 🌊", hot=True),
    P("jungho", "buckwheat", "done", 5, 40, ("page",), True, "고등학교 교과서에서 읽은 지 사십 년. 그때는 시험 문제였던 문장이 이제는 그냥 아름답습니다.\n봉평에 한번 가 봐야겠어요."),
    P("sihoo", "metamorphosis", "done", 4, 46, ("bed",), True, "첫 문장이 유명한 건 알았는데 끝까지 읽은 건 처음. 벌레가 된 것보다 가족들 반응이 더 충격이었어요. ||마지막에 다 같이 소풍 가는 장면||은 진짜…"),
    P("chaewon", "wings", "done", 5, 52, ("page", "desk"), True, "'박제가 되어 버린 천재'로 시작해서 '날자'로 끝나는 소설. 여백에 메모하다 보니 책이 더 지저분해졌어요 ✏️", hot=True),
    P("soeun", "azaleas", "done", 5, 58, ("page",), True, "소리 내어 읽으면 더 좋은 시집. 오늘은 진달래꽃만 세 번 읽었어요. 노트에 옮겨 적다 보니 '사뿐히 즈려밟고'에서 손이 멈추더라고요."),
    P("garam", "animal-farm", "done", 4, 64, (), True, "짧고 날카롭다. 돼지들이 두 발로 걷기 시작하는 장면에서 소름."),
    P("dahye", "vegetarian", "done", 4, 70, ("cafe",), False, "카페에서 읽기엔 너무 무거운 책이었어요… 3부까지 다 읽고 한참 멍하니 앉아 있었어요."),
    P("taeo", "animal-farm", "reading", None, 75, ("train",), False, "출근길 동물농장. 얇아서 지하철 독서용으로 딱이에요. 지금 풍차 짓는 중."),
    P(
        "jaehee",
        "we-do-not-part",
        "done",
        5,
        80,
        ("lamp", "desk"),
        False,
        "작별하지 않는다를 다시 읽었어요. 처음 읽을 때는 눈 내리는 장면들이 그저 아름다웠는데, 이번에는 그 눈이 얼마나 무거운지가 보였어요.\n\n"
        "||인선이 끝내 하려던 일||을 알고 나서 처음으로 돌아가 읽으니 전혀 다른 책 같았어요. 이 책 읽고 제주에 다녀온 사람들 이야기를 많이 봤는데, 저도 내년 봄엔 꼭 가 보려고요.",
        hot=True,
    ),
    P("bookcat", "no-longer-human", "reading", None, 86, ("bedside",), False, "낮잠 시간 40분 동안 30쪽. 오늘은 여기까지 🐈"),
    P("ara", "vegetarian", "done", 4, 94, ("library",), False, "독서 모임 10월의 책이었어요. 이 책만큼 의견이 갈린 책이 없었던 것 같아요. 저는 별 넷, 모임 평균은 3.2!"),
    P("yoonseul", "the-white-book", "reading", None, 100, (), False, "겨울 바다 가기 전에 챙겨 둔 책."),
    P("saebyeok", "metamorphosis", "done", 4, 108, ("lamp",), True, "잠이 안 와서 펼쳤는데 잠이 더 안 오는 책."),
    P("sihoo", "catcher", "done", 3, 115, ("park",), False, "홀든이 왜 이렇게 다 싫어하는지 반쯤은 알 것 같고 반쯤은 모르겠어요. 별 셋인데 자꾸 생각나네요."),
    P("jungho", "old-man-sea", "done", 5, 122, (), False, "젊을 때는 노인이 졌다고 생각했는데, 이번에는 이겼다고 생각했습니다."),
    P("chaewon", "human-acts", "done", 5, 130, ("desk",), False, "읽는 내내 몇 번을 덮었다 다시 폈는지 몰라요. 오월이 오면 다시 꺼내 읽게 될 책."),
    P("garam", "catcher", "reading", None, 140, (), False, "홀든 말투 은근 중독성 있네요. 반쯤 읽음."),
    P("soeun", "wings", "done", 4, 150, ("flatlay",), True, "이상의 문장은 소리 내어 읽으면 숨이 차요. 그게 좋아요."),
    P("dahye", "demian", "done", 5, 160, ("cafe", "shelf"), True, "주말 카페 독서 📚 데미안은 읽을 때마다 밑줄 긋는 곳이 달라져요."),
    P("taeo", "lucky-day", "done", 4, 170, (), False, "출근길에 단편 하나를 다 읽을 수 있어서 좋았는데, 회사 도착해서 기분이 이상했어요. 김 첨지…"),
    P("jaehee", "human-acts", "done", 5, 180, (), False, "그해 오월의 이야기를 이렇게밖에 쓸 수 없었겠구나 싶었어요."),
    P("yoonseul", "gatsby", "done", 4, 190, ("beach",), True, "광안리 모래사장에서 개츠비. 밤바다 불빛 보면서 초록 불빛 생각했어요."),
    P("bookcat", "azaleas", "done", 5, 200, ("bedside",), False, "아이가 잠든 옆에서 시 한 편씩. 짧아서 육아하면서 읽기 좋아요."),
    P("ara", "1984", "reading", None, 210, ("library",), False, "12월 모임 책 미리 읽는 중. 두꺼워서 다들 각오하라고 공지했어요 😅"),
    P("saebyeok", "the-stranger", "done", 5, 220, ("rain",), False, "비 오는 밤에 다시 읽은 이방인. 햇빛이 그렇게 뜨거운 소설인데 밖엔 비가 와서 이상하게 좋았다."),
    P("bookcat", "little-prince", "done", 5, 228, (), True, "아이한테 읽어 주다가 제가 더 빠져 버렸어요. 여우 나오는 장면은 몇 번을 읽어도 좋네요."),
    P("sihoo", "1984", "done", 4, 235, (), True, "이게 1949년에 나온 책이라는 게 안 믿겨요."),
    P("jungho", "demian", "done", 4, 250, ("park",), False, "공원 벤치에서 다시 읽는 데미안. 스무 살 때는 싱클레어였는데, 지금은 자꾸 그 아버지 쪽에 마음이 갑니다."),
    P("sihoo", "plague", "reading", None, 258, (), False, "카뮈는 처음인데 생각보다 술술 읽혀요. 오랑에 쥐가 나오기 시작했어요."),
    P("chaewon", "lucky-day", "done", 5, 265, ("page", "library"), True, "현진건 단편 발표 준비. 반어법 설명하려고 다시 읽었는데, 매번 마지막 장면에서 무너져요."),
    P("garam", "metamorphosis", "done", 5, 280, ("desk",), False, "회사 다니는 사람이라면 그레고르가 남 같지 않을 거예요. 출근 걱정부터 하는 첫 장면에서 웃다가 울 뻔."),
    P("soeun", "buckwheat", "done", 5, 295, ("picnic",), False, "가을 소풍에 들고 간 단편. 메밀꽃은 이미 졌지만 문장으로 실컷 봤어요."),
    P("ara", "siddhartha", "done", 4, 302, (), True, "모임에서 제일 조용하게 읽힌 책. 강가에 앉아 있는 장면이 다들 좋았대요."),
    P("dahye", "old-man-sea", "reading", None, 310, (), False, "얇아 보여서 골랐는데 생각보다 천천히 읽혀요."),
    P("taeo", "wings", "done", 3, 325, (), False, "솔직히 반은 이해 못 했어요. 그래도 마지막 문단은 좋네요."),
    P("jaehee", "vegetarian", "done", 5, 340, ("rain",), False, "세 번째 읽기. 이번엔 언니 인혜의 이야기가 가장 크게 들렸어요."),
    P("jungho", "under-wheel", "done", 4, 345, (), False, "손주가 고등학생이 되었습니다. 이 책을 선물할까 고민 중입니다."),
    P("yoonseul", "buckwheat", "done", 4, 360, ("train",), False, "강릉 가는 기차에서. 창밖 풍경이랑 너무 잘 어울려서 아껴 읽었어요."),
    P("bookcat", "catcher", "reading", None, 380, (), False, "고등학생 때 읽다 만 책 재도전."),
    P("ara", "human-acts", "done", 5, 400, ("library", "shelf"), False, "9월 모임의 책. 다 같이 읽고 아무도 쉽게 말을 꺼내지 못했던 날.", hot=True),
    P("sihoo", "demian", "reading", None, 420, ("bedside",), False, "데미안 읽는 중. 싱클레어 고민이 너무 제 얘기 같아서 놀라는 중."),
    P("jungho", "azaleas", "done", 5, 440, (), False, "젊을 때 아내에게 읽어 주던 시집입니다. 오랜만에 둘이 같이 읽었어요."),
    P("saebyeok", "we-do-not-part", "reading", None, 460, ("bed",), False, "눈 내리는 장면만 읽고 또 읽는 중."),
    P("chaewon", "the-white-book", "done", 4, 480, (), False, "흰 것들의 목록. 산문인지 시인지 모를 문장들이라 천천히 소리 내어 읽었어요."),
    P("taeo", "little-prince", "done", 5, 490, (), True, "어릴 때 읽었던 거랑 완전히 다른 책. 여우 이야기 나올 때 지하철에서 울 뻔했어요."),
]


def photo_name(book: str, scene: str) -> str:
    return f"{book}-{scene}.jpg"


def photo_plan() -> list[tuple[str, str]]:
    """그릴 사진 (표지, 장면) — 게시물에 나오는 순서대로, 중복 없이."""
    seen: dict[tuple[str, str], None] = {}
    for p in POSTS:
        for scene in p.photos:
            seen[(p.book, scene)] = None
    return list(seen)


# ── 댓글 — 샘플 독자끼리만. 게시물마다 정해진 씨앗(random.Random)으로 골라 매번 같다
COMMENTS_DONE = [
    "저도 이 책 정말 좋아해요!",
    "후기 보고 장바구니에 담았어요",
    "별점 보고 고민 끝. 이번 주에 읽어 볼게요",
    "문장 고르신 거 너무 좋다",
    "저는 중간에 멈췄었는데 다시 읽어 봐야겠어요",
    "이 책 얘기하는 사람 만나서 반가워요",
    "읽고 나서 한동안 다른 책이 안 읽혔던 기억이 나요",
    "글 읽으니까 다시 펼쳐 보고 싶어지네요",
    "저랑 같은 데서 멈추셨네요",
    "다음 모임 책으로 추천하고 싶어요",
]
COMMENTS_READING = [
    "다 읽으면 후기 꼭 올려 주세요!",
    "어디쯤 읽고 계세요?",
    "그 부분 지나면 훨씬 빨리 읽혀요",
    "저도 같이 읽어요. 지금 절반쯤이에요",
    "끝까지 가 보면 왜 유명한지 알게 돼요",
]
COMMENTS_SCENE = {
    "desk": ["책상 정리된 거 부러워요", "펜까지 감성 가득"],
    "page": ["필사 글씨 너무 예뻐요", "저도 필사 노트 시작해 볼까 봐요"],
    "cafe": ["카페 어디예요? 분위기 좋아요", "커피랑 책, 완벽한 주말"],
    "shelf": ["책장 구경하는 재미가 있네요", "책장 색감 너무 좋다"],
    "lamp": ["스탠드 불빛 감성…", "밤 독서는 왜 이렇게 집중이 잘될까요"],
    "train": ["기차 독서 최고죠", "창밖 보면서 읽으면 더 좋더라고요"],
    "rain": ["빗소리 들리는 사진이에요", "비 오는 날 딱 맞는 책"],
    "library": ["도서관 책상 그립다", "이런 자리면 하루 종일 읽겠어요"],
    "bed": ["침대 독서는 늘 졸음과의 싸움이죠", "이불 속 독서 부러워요"],
    "park": ["벤치 독서 좋은 계절이네요", "초록초록하다"],
    "picnic": ["돗자리 독서라니 낭만이에요", "사과까지 완벽해요"],
    "beach": ["바다 앞 독서 부러워요 🌊", "모래 위 책 사진 너무 좋다"],
    "bedside": ["안경까지 완벽한 밤 독서 세트", "자기 전에 한 장씩, 저도 그래요"],
    "flatlay": ["꽃이랑 책 조합 좋아요", "찻잔 어디서 사셨어요?"],
}
COMMENTS_BOOK = {
    "1984": ["요즘 다시 읽으면 더 무섭죠", "||101호|| 생각하면 아직도 소름이에요"],
    "animal-farm": ["짧은데 여운은 제일 긴 책", "돼지들 이름 다 기억나요 ㅋㅋ"],
    "azaleas": ["소리 내어 읽으면 진짜 다르죠", "교과서로만 알던 시인데 다시 읽고 싶어요"],
    "buckwheat": ["달밤 장면 묘사는 언제 읽어도 좋아요", "봉평 메밀꽃 축제 가 보세요, 정말 그 문장 같아요"],
    "catcher": ["홀든은 미워할 수가 없어요", "스무 살 전에 읽어야 하는 책이라던데"],
    "demian": ["아브락사스!", "읽을 때마다 다른 사람이 보이는 책"],
    "gatsby": ["초록 불빛 장면 좋아요", "닉의 시선으로 읽는 게 묘하게 좋더라고요"],
    "human-acts": ["저도 이 책은 한 번에 못 읽었어요", "오래 남는 책이죠"],
    "lucky-day": ["마지막 장면은 잊을 수가 없어요", "제목 다시 보면 마음이 아파요"],
    "metamorphosis": ["그레고르 너무 안쓰러워요", "가족들 반응이 진짜 핵심이죠"],
    "no-longer-human": ["읽고 나면 기운이 쭉 빠지는 책", "첫 문장부터 마음이 무거웠어요"],
    "old-man-sea": ["산티아고 할아버지 응원하면서 읽었어요", "얇은데 무게는 엄청나죠"],
    "the-stranger": ["뫼르소 이해하는 데 저는 두 번 걸렸어요", "햇빛 묘사가 계속 기억나요"],
    "the-white-book": ["천천히 읽어야 하는 책 맞아요", "흰 표지부터 좋아요"],
    "vegetarian": ["3부까지 읽고 저도 한참 멍했어요", "토론하기 좋은 책이에요"],
    "we-do-not-part": ["이 책 읽고 제주 다녀왔어요", "눈 장면이 계속 생각나요"],
    "wings": ["'날자' 부분 소리 내어 읽으면 소름", "이상 소설은 읽을수록 새로워요"],
}
REPLIES = ["고마워요!", "맞아요 저도요", "꼭 같이 이야기해요", "ㅎㅎ 감사해요", "그쵸? 저도 그 부분 좋았어요", "읽어 보시면 후기 들려주세요"]
REPLIES_READING = ["다 읽으면 또 올릴게요", "이제 절반 넘었어요!", "고마워요, 힘내서 읽어 볼게요"]
