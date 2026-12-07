from app.model.shop.order_model import ShopOrder
from app.schema.shop.order_schema import OrderDTO, OrderItemDTO


# 주문 모델(주문 상품 포함)을 응답 DTO 로 바꾼다. reviewed_ids 는 이미 리뷰를 쓴 주문 상품 id
def to_order_dto(order: ShopOrder, reviewed_ids: frozenset[int] | set[int] = frozenset()) -> OrderDTO:
    return OrderDTO(
        id=order.id,
        order_number=order.order_number,
        order_status=order.order_status,
        payment_status=order.payment_status,
        payment_method=order.payment_method,
        product_price=order.order_product_price,
        shipping_fee=order.order_shipping_fee,
        coupon_discount=order.order_coupon_discount,
        final_price=order.order_final_price,
        recipient_name=order.recipient_name,
        recipient_phone=order.recipient_phone,
        shipping_address=order.shipping_address,
        shipping_request=order.shipping_request,
        created_at=order.order_created_at,
        paid_at=order.order_paid_at,
        shipped_at=order.order_shipped_at,
        delivered_at=order.order_delivered_at,
        cancelled_at=order.order_cancelled_at,
        items=[
            OrderItemDTO(
                id=item.id,
                product_id=item.product_id,
                name=item.item_name,
                image_url=item.item_image_url,
                option=item.item_option,
                quantity=item.item_quantity,
                price=item.item_price,
                reviewed=item.id in reviewed_ids,
            )
            for item in order.items
        ],
    )
