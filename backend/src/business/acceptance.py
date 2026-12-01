"""Pilot lot action based on independent chain observations."""
from math import sqrt

MAX_LOW_SHARE = 0.15
WILSON_Z = 1.6448536269514722

CANDIDATE = "待签入库"
RETEST = "盲样追加"
RECAPTURE = "复拍待定"
HOLD = "隔离返润"


def score_interval(count, total):
    p = count / total
    z2 = WILSON_Z**2
    scale = 1 + z2 / total
    center = (p + z2 / (2 * total)) / scale
    radius = WILSON_Z * sqrt((p * (1 - p) + z2 / (4 * total)) / total) / scale
    return max(0.0, center - radius), min(1.0, center + radius)


def decide(zero, low, total, census):
    """按确定的零覆盖与低覆盖计数给出批次处置（原规则）。"""
    share = low / total
    if zero:
        return HOLD, "出现完全未覆盖链条"
    if census:
        if share > MAX_LOW_SHARE:
            return HOLD, "全检实测低覆盖比例超过 15%"
        return CANDIDATE, "全检实测低覆盖比例未超过 15%"
    lower, upper = score_interval(low, total)
    if lower > MAX_LOW_SHARE:
        return HOLD, "低覆盖比例的置信下界超过 15%"
    if upper <= MAX_LOW_SHARE:
        return CANDIDATE, "低覆盖比例的置信上界未超过 15%"
    return RETEST, "置信区间跨过 15% 的低覆盖比例限值"


def assess(lot, floor, density, mapping=None, calibration_name=None):
    """试润批判定。引用标定时，每条链的新机读数先换算成旧机读数区间。

    区间整体低于覆盖线才算确定低覆盖，整体不低于覆盖线才算确定合格，
    跨线或可能为零的链条计入待定；最好与最差两种极端计数判定一致时按
    原规则处置，否则整批复拍待定，只复拍可能改变判定的链条。
    """
    bounds = []
    for chain_no, (image, ratio) in sorted(lot.measurements.items()):
        low_end, high_end = mapping.interval(ratio) if mapping is not None else (ratio, ratio)
        bounds.append((chain_no, image, ratio, low_end, high_end))
    total = len(bounds)
    census = total == lot.size
    zero = sum(high <= 0 for _, _, _, _, high in bounds)
    zero_worst = sum(low <= 0 for _, _, _, low, _ in bounds)
    low = sum(high < floor for _, _, _, _, high in bounds)
    low_worst = sum(low < floor for _, _, _, low, _ in bounds)
    uncertain_chains = [
        chain_no
        for chain_no, _, _, low, high in bounds
        if (low < floor <= high) or (low <= 0 < high)
    ]
    decision, reason = decide(zero, low, total, census)
    if mapping is not None:
        best_decision = decision
        worst_decision, _ = decide(zero_worst, low_worst, total, census)
        if worst_decision != best_decision:
            decision = RECAPTURE
            reason = (
                f"同链双拍标定「{calibration_name}」换算后读数拿不准："
                f"最好情形「{best_decision}」、最差情形「{worst_decision}」，只复拍可能改变判定的链条。"
            )
        else:
            reason = f"同链双拍标定「{calibration_name}」换算后：{reason}"
    share = low / total
    if census:
        lower, upper = share, low_worst / total
    else:
        lower = score_interval(low, total)[0]
        upper = score_interval(low_worst, total)[1]
    historical_tail = density.below(floor)
    return {
        "sample_id": lot.lot_id,
        "recipe": lot.recipe,
        "chain_count": lot.size,
        "tested": total,
        "low": low,
        "zero": zero,
        "one": sum(low >= 1 for _, _, _, low, _ in bounds),
        "low_share": round(share, 7),
        "reference_tail": round(historical_tail, 7),
        "gap": round(share - historical_tail, 7),
        "wilson_lower": round(lower, 7),
        "wilson_upper": round(upper, 7),
        "uncertain": len(uncertain_chains),
        "uncertain_chains": uncertain_chains,
        "decision": decision,
        "reason": reason,
    }
