"""订购资格与账务。

订购资格和阅片资格严格分开：付款人能替全组下单、查询自己订单的账务，
但订单本身不创建任何认领或同意，付款人不会因此看到任何成片。
"""
from __future__ import annotations

from .errors import AuthError
from .model import Order
from .registry import Registry


class OrderService:
    def __init__(self, registry: Registry):
        self.registry = registry

    def place_order(
        self, order_id: str, trip: str, group: str, payer_account: str, albums: int
    ) -> Order:
        account = self.registry.account(payer_account)
        if account.kind not in ("payer", "guardian"):
            raise AuthError("只有行程报名内的付款账户可以下单")
        if albums <= 0:
            raise ValueError("订购数量必须为正数")
        order = Order(
            id=order_id,
            trip=trip,
            group=group,
            payer=payer_account,
            albums=albums,
            at=self.registry.clock.now,
        )
        self.registry.add_order(order)
        return order

    def billing(self, payer_account: str) -> list[Order]:
        """仅返回该付款人自己的订单；账务视图不含任何观看授权信息。"""
        self.registry.account(payer_account)
        return [
            order
            for order in self.registry.orders.values()
            if order.payer == payer_account
        ]
