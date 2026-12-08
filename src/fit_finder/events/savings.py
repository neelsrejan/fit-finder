"""Dollar readout for the warning design mock.

Every knob below is an assumption. None of them was measured on a store.
The proxy rates and the false-alarm shares come from the replay.
"""

from __future__ import annotations

ASSUMPTION_LABEL = "assumption/placeholder, not measured"

COST_PER_RETURN = 20.0
FOLLOW_RATE = 0.35
ORDER_VOLUME = 100_000
AVERAGE_ITEM_PRICE = 100.0
LOST_SALE_SHARE = 0.10

FORMULA = (
    "savings = orders × (proxy rate A − proxy rate arm) × follow rate × cost per return"
    " − orders × false-alarm share × follow rate × lost-sale share × average item price"
)


def lost_sale_cost(
    orders: float,
    false_alarm_rate: float,
    follow_rate: float,
    lost_sale_share: float,
    average_item_price: float,
) -> float:
    """Cost of fit orders a followed warning talks the shopper out of."""
    return float(orders * false_alarm_rate * follow_rate * lost_sale_share * average_item_price)


def gross_savings(
    orders: float,
    rate_a: float,
    rate_arm: float,
    follow_rate: float,
    cost_per_return: float,
) -> float:
    return float(orders * (rate_a - rate_arm) * follow_rate * cost_per_return)


def net_savings(
    orders: float,
    rate_a: float,
    rate_arm: float,
    follow_rate: float,
    cost_per_return: float,
    false_alarm_rate: float,
    lost_sale_share: float,
    average_item_price: float,
) -> float:
    gross = gross_savings(orders, rate_a, rate_arm, follow_rate, cost_per_return)
    lost = lost_sale_cost(orders, false_alarm_rate, follow_rate, lost_sale_share, average_item_price)
    return float(gross - lost)
