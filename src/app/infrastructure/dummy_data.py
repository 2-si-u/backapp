"""개발용 더미 데이터 (회원·게시글).

서버 시작 시 한 번만 넣습니다. 더미 회원은 user_provider_id 가 "dummy-" 로 시작하며,
하나라도 있으면 이미 넣은 것으로 보고 건너뜁니다.
APP_ENV=prod 이거나 SEED_DUMMY_DATA=false 이면 넣지 않습니다.
"""
import os
import random
import string
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.enum.post_enum import PostCategory, PostStatus, PostWriterType
from app.enum.user_enum import UserProvider
from app.model.agree_model import Agree
from app.model.post_extra_model import PostExtra, PostLike, PostPhoto, PostPlaceCoord, PostStat
from app.model.post_model import Post
from app.model.user_model import User

KST = timezone(timedelta(hours=9))
DUMMY_ID_PREFIX = "dummy-"
CODE_ALPHABET = string.ascii_uppercase + string.digits

# (이름, 닉네임, 이메일 아이디, 생년월일)
USERS = {
    UserProvider.KAKAO: [
        ("김서연", "콩콩맘", "seoyeon.kim", "1993-03-14"),
        ("이지은", "별빛아기", "jieun.lee", "1995-07-22"),
        ("박민지", "튼튼이엄마", "minji.park", "1991-11-02"),
        ("최유나", "봄날의햇살", "yuna.choi", "1996-01-30"),
        ("정하늘", "하늘바라기", "haneul.jung", "1990-09-09"),
    ],
    UserProvider.NAVER: [
        ("강수진", "초보엄마수진", "sujin.kang", "1994-05-18"),
        ("조은비", "은비맘", "eunbi.jo", "1992-12-25"),
        ("윤채원", "복덩이네", "chaewon.yoon", "1997-04-07"),
        ("장민서", "민서아빠", "minseo.jang", "1989-08-16"),
        ("임다은", "다은다은", "daeun.lim", "1995-10-11"),
    ],
    UserProvider.GOOGLE: [
        ("한소희", "소희의육아일기", "sohee.han", "1993-06-03"),
        ("오지현", "지현맘", "jihyun.oh", "1991-02-27"),
        ("서예린", "예린이네", "yerin.seo", "1996-08-19"),
        ("신동욱", "동욱파파", "donguk.shin", "1988-12-01"),
        ("권나래", "나래의하루", "narae.kwon", "1994-03-28"),
    ],
}
EMAIL_DOMAIN = {UserProvider.KAKAO: "kakao.com", UserProvider.NAVER: "naver.com", UserProvider.GOOGLE: "gmail.com"}

# 장소: (이름, 주소, 위도, 경도)
PLACES = {
    "seoul_forest": ("서울숲", "서울 성동구 뚝섬로 273", 37.5444, 127.0374),
    "kids_cafe": ("키즈카페 뽀로로파크 잠실점", "서울 송파구 올림픽로 240", 37.5111, 127.0982),
    "library": ("마포중앙도서관", "서울 마포구 성산로 128", 37.5634, 126.9087),
    "obgyn": ("미즈메디병원", "서울 강서구 강서로 295", 37.5497, 126.8494),
    "pediatric": ("서울아산병원 소아청소년과", "서울 송파구 올림픽로43길 88", 37.5266, 127.1082),
    "postnatal": ("강남 산후조리원 센터", "서울 강남구 테헤란로 152", 37.5000, 127.0364),
    "baby_fair": ("코엑스 베이비페어", "서울 강남구 영동대로 513", 37.5116, 127.0595),
    "market": ("망원시장", "서울 마포구 포은로8길 14", 37.5560, 126.9060),
    "park": ("올림픽공원", "서울 송파구 올림픽로 424", 37.5206, 127.1214),
}


def _photos(seed: str, count: int) -> list[tuple[str, str, str]]:
    # S3 가 아닌 외부 URL 이므로 photo_key 가 "post/" 로 시작하지 않게 둔다 (그대로 URL 로 노출됨).
    return [
        (f"dummy/{seed}-{i}.jpg",
         f"https://picsum.photos/seed/nestep-{seed}-{i}/800/600",
         f"https://picsum.photos/seed/nestep-{seed}-{i}/300/225")
        for i in range(1, count + 1)
    ]


# 카테고리별 게시글: (말머리, 제목, 내용, 장소 키 | None, 사진 수)
POSTS = {
    PostCategory.PREGNANCY_STORY: [
        ("일상", "드디어 태동을 느꼈어요!", "20주 차인데 오늘 처음으로 뽈록하는 느낌이 들었어요. 신기하고 벅차네요. 다들 처음 태동 언제 느끼셨어요?", None, 0),
        ("질문", "임신 중기 입덧이 다시 심해졌어요", "16주쯤 괜찮아졌다가 24주인데 다시 울렁거려요. 이런 경우 있으신가요? 병원에 가봐야 할지 고민이에요.", None, 0),
        ("후기", "만삭 사진 촬영 후기 공유해요", "셀프 스튜디오에서 남편이랑 만삭 사진 찍고 왔어요. 소품은 집에서 챙겨갔는데 생각보다 예쁘게 나왔어요!", None, 3),
        ("정보 공유", "임산부 바우처 신청 방법 정리", "국민행복카드로 임신·출산 진료비 지원받을 수 있어요. 병원에서 임신확인서 받고 카드사나 건강보험공단에서 신청하면 됩니다.", None, 0),
        ("후기", "태교 여행 제주도 다녀왔어요", "임신 22주에 2박 3일로 다녀왔어요. 무리하지 않게 숙소 위주로 쉬었는데 정말 힐링됐어요. 사진 몇 장 올려요.", None, 2),
    ],
    PostCategory.PARENTING_STORY: [
        ("질문", "100일 아기 밤잠 몇 시간 자나요?", "저희 아기는 아직 3시간마다 깨요. 수면 교육을 시작해야 할지 고민입니다. 다들 어떻게 하셨나요?", None, 0),
        ("일상", "첫 뒤집기 성공했어요!", "생후 4개월 만에 드디어 뒤집기 성공! 영상으로 못 남긴 게 아쉽지만 사진은 찍었어요 ㅎㅎ", None, 1),
        ("정보 공유", "이유식 초기 재료 순서 정리", "쌀미음 → 찹쌀 → 소고기 → 애호박 → 브로콜리 순으로 3일씩 진행했어요. 알레르기 체크하면서 천천히 하세요.", None, 0),
        ("후기", "키즈카페 다녀왔는데 너무 좋았어요", "돌 지난 아기랑 다녀왔는데 영아존이 따로 있어서 안심하고 놀 수 있었어요. 수유실도 깨끗해요.", "kids_cafe", 2),
        ("질문", "어린이집 적응 기간 얼마나 걸렸나요?", "18개월 아기가 어린이집에 다니기 시작했는데 매일 울어요. 보통 적응까지 얼마나 걸리는지 궁금해요.", None, 0),
    ],
    PostCategory.NEIGHBORHOOD: [
        ("모임", "성동구 유모차 산책 모임 하실 분", "매주 화요일 오전 10시에 서울숲에서 유모차 산책해요. 같은 또래 엄마들이랑 이야기 나누면 좋을 것 같아요!", "seoul_forest", 1),
        ("정보 공유", "망원시장 아기 반찬가게 추천", "망원시장 안쪽에 유아 반찬 파는 곳 있어요. 간이 약해서 돌 지난 아기 먹이기 좋아요.", "market", 1),
        ("질문", "마포구 수유실 있는 도서관 있을까요?", "아기랑 도서관 가고 싶은데 수유실 있는 곳 아시는 분 계신가요?", "library", 0),
        ("일상", "올림픽공원 단풍 구경 다녀왔어요", "유모차 끌고 한 바퀴 돌았는데 길이 평평해서 다니기 편했어요. 단풍 사진 공유해요.", "park", 3),
        ("모임", "송파구 동네 육아 품앗이 모집", "주 1회 돌아가면서 아이들 같이 봐주는 품앗이 해보실 분 구해요. 6~12개월 아기 엄마 환영합니다.", None, 0),
    ],
    PostCategory.HEALTH: [
        ("후기", "강서구 산부인과 진료 후기", "친절하게 설명해주시고 대기 시간도 길지 않았어요. 정밀초음파도 여기서 받았습니다.", "obgyn", 0),
        ("질문", "임신 중 감기약 먹어도 되나요?", "목이 너무 아프고 열이 조금 있어요. 임신 12주인데 약을 먹어도 될지 걱정이에요.", None, 0),
        ("정보 공유", "영유아 건강검진 시기 정리", "생후 14~35일, 4~6개월, 9~12개월, 18~24개월 … 국가 영유아 검진 시기 놓치지 마세요!", None, 1),
        ("후기", "소아과 야간 진료 다녀왔어요", "새벽에 아기가 열이 나서 급하게 다녀왔어요. 응급실보다 대기가 짧아서 좋았어요.", "pediatric", 0),
        ("질문", "임신성 당뇨 검사 전날 주의사항", "다음 주에 임당 검사인데 전날 식사 어떻게 하셨나요? 금식 시간도 궁금해요.", None, 0),
    ],
    PostCategory.LIVELIHOOD: [
        ("추천", "가성비 아기 바운서 추천해요", "3만 원대 바운서 샀는데 진동도 되고 아기가 잘 누워 있어요. 사진 첨부합니다.", None, 2),
        ("후기", "베이비페어 다녀온 후기", "유모차, 카시트 할인 많이 해요. 사은품도 꽤 챙겨왔어요. 미리 사전등록하면 입장 무료!", "baby_fair", 3),
        ("정보 공유", "아기 옷 세탁 팁", "처음 입히기 전에 꼭 한 번 빨아주세요. 유아 전용 세제 쓰고 섬유유연제는 피하는 게 좋아요.", None, 0),
        ("질문", "젖병 소독기 꼭 필요할까요?", "열탕 소독으로 버틸지 소독기를 살지 고민이에요. 써보신 분들 의견 부탁드려요.", None, 0),
        ("추천", "산후조리원 준비물 리스트", "수유 쿠션, 손목 보호대, 수유 브라, 텀블러는 꼭 챙기세요. 나머지는 조리원에서 대부분 줘요.", "postnatal", 1),
    ],
}


def _writer_type(category: PostCategory) -> str:
    # community_service._writer_type 과 같은 규칙
    if category == PostCategory.PARENTING_STORY:
        return PostWriterType.PARENTING_MOM.value
    return PostWriterType.EXPECTANT_MOM.value


async def seed_dummy_data_if_empty(connection: AsyncConnection) -> tuple[int, int]:
    """더미 회원·게시글을 넣고 (회원 수, 게시글 수)를 반환합니다. 넣지 않으면 (0, 0)."""
    if os.getenv("APP_ENV", "dev") == "prod" or os.getenv("SEED_DUMMY_DATA", "true").lower() == "false":
        return 0, 0

    rng = random.Random(20261204)  # 실행할 때마다 같은 데이터가 나오도록 고정
    now = datetime.now(KST)

    async with AsyncSession(bind=connection, expire_on_commit=False) as db:
        exists = await db.scalar(
            select(User.id).where(User.user_provider_id.like(f"{DUMMY_ID_PREFIX}%")).limit(1)
        )
        if exists:
            return 0, 0

        taken = set((await db.scalars(select(User.user_nickname))).all())
        users: list[User] = []
        for provider, people in USERS.items():
            for i, (name, nickname, email_id, birth) in enumerate(people, 1):
                if nickname in taken:
                    continue
                joined = now - timedelta(days=rng.randint(20, 120), hours=rng.randint(0, 23))
                user = User(
                    user_name=name,
                    user_provider=provider.value,
                    user_provider_id=f"{DUMMY_ID_PREFIX}{provider.value.lower()}-{i}",
                    user_email=f"{email_id}@{EMAIL_DOMAIN[provider]}",
                    user_nickname=nickname,
                    user_phone=f"010-{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}",
                    user_birth=datetime.fromisoformat(birth).replace(tzinfo=KST),
                    user_status=True,
                    user_created_at=joined,
                    user_code="-".join("".join(rng.choice(CODE_ALPHABET) for _ in range(6)) for _ in range(2)),
                )
                user.agree = Agree(
                    agree_terms_agreed_at=joined,
                    agree_terms_version=os.getenv("TERMS_VERSION", "1.0"),
                    agree_health_data_agreed_at=joined,
                    agree_health_data_version=os.getenv("HEALTH_DATA_VERSION", "1.0"),
                )
                users.append(user)
        if not users:
            return 0, 0
        db.add_all(users)
        await db.flush()

        post_count = 0
        for c_idx, (category, items) in enumerate(POSTS.items()):
            for p_idx, (prefix, title, content, place_key, photo_count) in enumerate(items):
                author = users[(c_idx * 5 + p_idx) % len(users)]
                created = max(author.user_created_at, now - timedelta(days=rng.randint(0, 14), hours=rng.randint(0, 23)))
                likers = rng.sample(users, rng.randint(0, min(8, len(users))))
                post = Post(
                    post_category=category.value,
                    post_title=title,
                    post_content=content,
                    post_status=PostStatus.POSTING.value,
                    post_created_at=created,
                    post_like=len(likers),
                    post_writer_type=_writer_type(category),
                    user_id=author.id,
                )
                db.add(post)
                await db.flush()

                place = PLACES.get(place_key) if place_key else None
                db.add(PostExtra(
                    post_id=post.id,
                    post_prefix=prefix,
                    place_name=place[0] if place else None,
                    place_address=place[1] if place else None,
                ))
                if place:
                    db.add(PostPlaceCoord(post_id=post.id, latitude=place[2], longitude=place[3]))
                for order, (key, url, thumb) in enumerate(_photos(f"{c_idx}-{p_idx}", photo_count)):
                    db.add(PostPhoto(post_id=post.id, photo_key=key, photo_url=url, thumb_url=thumb, photo_order=order))
                db.add_all(PostLike(post_id=post.id, user_id=u.id) for u in likers)
                db.add(PostStat(post_id=post.id, view_count=len(likers) + rng.randint(5, 150)))
                post_count += 1

        await db.commit()
    return len(users), post_count
