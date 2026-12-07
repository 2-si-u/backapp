# 이 파일에 모델을 모아 두면 app.model.shop 하나만 가져와도 서버가 테이블을 인식한다.
from .product_detail_model import ProductOption, ProductImage, ProductFeature, ProductSpec
from .cart_model import CartItem, Wishlist
from .coupon_model import Coupon, UserCoupon
from .order_model import ShopOrder, ShopOrderItem
from .address_model import ShippingAddress
from .review_model import ShopReview
from .inquiry_model import ProductInquiry
from .return_model import ReturnRequest
