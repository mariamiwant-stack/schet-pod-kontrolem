# FILE: app/llm/cost.py
# PURPOSE: Расчёт стоимости вызова модели.
# INPUT: токены и цена за 1M
# OUTPUT: стоимость в рублях
# DEPENDS: нет
# ACCEPTANCE: формула проверяется на трёх примерах
# TODO-VERIFY: нет

def estimate_cost(
    tokens_in: int,
    tokens_out: int,
    price_in_per_million: float,
    price_out_per_million: float,
) -> float:
    cost_in = tokens_in / 1_000_000 * price_in_per_million
    cost_out = tokens_out / 1_000_000 * price_out_per_million
    return round(cost_in + cost_out, 4)