-- 베이비샵 상품 초기 데이터입니다. 프론트 목업(frontapp/api/shop/shop.data.ts)의 15개 상품과 id 를 맞춥니다.
-- 이미지 주소는 프론트 public 폴더 기준 경로입니다.
-- 여러 번 실행해도 이미 있는 id 는 건너뜁니다.
INSERT INTO products (id, name, product_category, product_description, product_image_url, product_seller, product_external_url, product_is_visible, product_price) VALUES
    (1,  'F자 임산부 바디필로우',           'mom',     '엄마의 몸을 부드럽게 감싸는 포근 소재',     '/assets/images/shop/products/1/1.webp',          'NESTEP SELECT', NULL, TRUE, 98400),
    (2,  '아토맘 튼살크림 150ml',           'mom',     '임신 중 늘어나는 피부를 위한 보습 크림',    '/assets/images/shop/products/2/2.jpg',           'ATOPALM',       NULL, TRUE, 25500),
    (3,  '블룸마터니티 제로 임산부 복대',    'clothes', '배를 편안하게 받쳐 주는 임산부 복대',      '/assets/images/shop/products/3/1.jpg',           'BLOOM',         NULL, TRUE, 18900),
    (4,  '임산부 압박밴드',                 'clothes', '하루 종일 가볍게 입는 종아리 슬리브',      '/assets/images/shop/products/4/11.jpg',          'NESTEP SELECT', NULL, TRUE, 20000),
    (5,  '기능성 임산부치약 치주염 치약',    'bath',    '임신 중 구강 관리를 위한 치약',            '/assets/images/shop/products/5/9.webp',          'FINEFRA',       NULL, TRUE, 14900),
    (6,  '제왕절개 복대 + 휴대폰 포켓',      'clothes', '허리를 단단하게 지지해 주는 보호대',       '/assets/images/shop/products/6/1.webp',          'NESTEP SELECT', NULL, TRUE, 23900),
    (7,  '임산부 트리트먼트 세트',           'bath',    '촉촉하게 씻어 주는 바디워시 2종 세트',     '/assets/images/shop/products/7/1.png',           'SONAEL',        NULL, TRUE, 59900),
    (8,  '슬림라이트 손목 보호대',           'clothes', '가볍게 착용하는 산모 손목보호대',          '/assets/images/shop/products/8/9.jpg',           'Mothersbaby',   NULL, TRUE, 20000),
    (9,  '에어 사각 방석',                   'mom',     '앉아 있는 시간을 편안하게 해 주는 방석',    '/assets/images/shop/products/9/1.jpg',           'NESTEP SELECT', NULL, TRUE, 19000),
    (10, '아기 욕조 온도 감지 논슬립 욕조',  'bath',    '아기 욕조 온도 감지 논슬립 욕조',          '/assets/images/shop/products/10/hd/1-thumb.jpg', 'NESTEP SELECT', NULL, TRUE, 39800),
    (11, '밤보드림 아이 기저귀 1박스',       'bath',    '밤보드림 아이 기저귀 1박스',               '/assets/images/shop/products/11/hd/1-thumb.jpg', 'NESTEP SELECT', NULL, TRUE, 89000),
    (12, '데일리 모이스처 바디로션',         'bath',    '데일리 모이스처 바디로션',                 '/assets/images/shop/products/12/hd/1-thumb.jpg', 'NESTEP SELECT', NULL, TRUE, 25500),
    (13, '별빛 코튼 이중 거즈 블랭킷',       'sleep',   '별빛 코튼 이중 거즈 블랭킷',               '/assets/images/shop/products/13/hd/1-thumb.jpg', 'NESTEP SELECT', NULL, TRUE, 25600),
    (14, '마이 퍼스트 테디 베어',            'gift',    '마이 퍼스트 테디 베어',                    '/assets/images/shop/products/14/hd/1-thumb.jpg', 'NESTEP SELECT', NULL, TRUE, 28800),
    (15, '소프트 거즈 손수건 2종',           'feeding', '소프트 거즈 손수건 2종',                   '/assets/images/shop/products/15/hd/1-thumb.jpg', 'NESTEP SELECT', NULL, TRUE, 16000)
ON CONFLICT (id) DO NOTHING;

-- id 를 직접 넣었으므로, 이후 자동 생성되는 id 가 겹치지 않게 시퀀스를 맞춥니다.
SELECT setval(pg_get_serial_sequence('products', 'id'), (SELECT MAX(id) FROM products));
