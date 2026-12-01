"""同链双拍标定：用同一链条的新旧两机读数，把新机读数换算成旧机读数区间。

留出整批验算：按批号 SHA-256 固定留出一整个双拍批，用其余批拟合映射，
再要求零覆盖、满覆盖与内点读数三层各覆盖至少九成旧机实测。
"""
from hashlib import sha256

import numpy as np

LEVEL = 0.95  # 换算区间的名义水平
REQUIRED = 0.9  # 整批验算各读数层的最低覆盖率
MIN_LOTS = 2  # 至少两个双拍批，才能留出整批验算
MIN_INTERIOR = 24  # 拟合内点映射的最少双拍样本
MIN_ATOM = 3  # 端点读数层的最少双拍样本，不足时区间退化为全量程


def read_pairs(rows):
    pairs = []
    seen = set()
    for row in sorted(rows, key=lambda item: item["pair_id"]):
        counts = [
            row[key]
            for key in ("chain_no", "old_inspected_pixels", "old_lubed_pixels", "new_inspected_pixels", "new_lubed_pixels")
        ]
        if any(int(value) != value for value in counts):
            raise ValueError(f"双拍 {row['pair_id']} 的链条编号与像素计数均应为整数。")
        chain_no, old_inspected, old_lubed, new_inspected, new_lubed = map(int, counts)
        if old_lubed > old_inspected or new_lubed > new_inspected:
            raise ValueError(f"双拍 {row['pair_id']} 的润滑像素超过有效像素。")
        key = (row["lot_id"], chain_no)
        if key in seen:
            raise ValueError(f"批次 {row['lot_id']} 的链条 {chain_no} 重复双拍。")
        seen.add(key)
        pairs.append({
            "lot_id": row["lot_id"],
            "chain_no": chain_no,
            "old": old_lubed / old_inspected,
            "new": new_lubed / new_inspected,
        })
    return pairs


def pick_holdout(lot_ids):
    """按批号哈希固定留出同一个整批，数据不变则验算批不变。"""
    return min(lot_ids, key=lambda lot_id: sha256(f"holdout\0{lot_id}".encode()).digest())


class Mapping:
    """新机读数到旧机读数区间的换算。内点用最近邻分位数，端点用单侧分位数。"""

    def __init__(self, interior_new, interior_old, zero_old, one_old):
        order = np.argsort(interior_new, kind="stable")
        self.interior_new = np.asarray(interior_new, dtype=float)[order]
        self.interior_old = np.asarray(interior_old, dtype=float)[order]
        self.zero_old = np.asarray(zero_old, dtype=float)
        self.one_old = np.asarray(one_old, dtype=float)
        size = self.interior_new.size
        self.k = min(size, max(MIN_INTERIOR, size // 4)) if size else 0

    @classmethod
    def fit(cls, pairs):
        interior = [(pair["new"], pair["old"]) for pair in pairs if 0 < pair["new"] < 1]
        return cls(
            [new for new, _ in interior],
            [old for _, old in interior],
            [pair["old"] for pair in pairs if pair["new"] == 0],
            [pair["old"] for pair in pairs if pair["new"] == 1],
        )

    @classmethod
    def from_payload(cls, payload):
        return cls(payload["interior_new"], payload["interior_old"], payload["zero_old"], payload["one_old"])

    def payload(self):
        return {
            "interior_new": list(self.interior_new),
            "interior_old": list(self.interior_old),
            "zero_old": list(self.zero_old),
            "one_old": list(self.one_old),
        }

    def interval(self, value):
        """新机读数对应的旧机读数区间，端点读数不足时退化为全量程。"""
        if value <= 0:
            if self.zero_old.size < MIN_ATOM:
                return 0.0, 1.0
            return 0.0, float(np.quantile(self.zero_old, LEVEL))
        if value >= 1:
            if self.one_old.size < MIN_ATOM:
                return 0.0, 1.0
            return float(np.quantile(self.one_old, 1 - LEVEL)), 1.0
        if not self.k:
            return 0.0, 1.0
        position = int(np.searchsorted(self.interior_new, value))
        low = max(0, position - self.k)
        high = min(self.interior_new.size, position + self.k)
        window_old = self.interior_old[low:high]
        nearest = np.argsort(np.abs(self.interior_new[low:high] - value), kind="stable")[: self.k]
        chosen = window_old[nearest]
        tail = (1 - LEVEL) / 2
        return float(np.quantile(chosen, tail)), float(np.quantile(chosen, 1 - tail))


def validate(mapping, pairs):
    """整批验算：零覆盖、满覆盖与内点三层，各需覆盖至少九成旧机实测。"""
    strata = {"zero": [], "one": [], "interior": []}
    for pair in pairs:
        key = "zero" if pair["new"] == 0 else "one" if pair["new"] == 1 else "interior"
        strata[key].append(pair)
    report = {}
    passed = True
    for key, group in strata.items():
        covered = 0
        for pair in group:
            low, high = mapping.interval(pair["new"])
            if low - 1e-12 <= pair["old"] <= high + 1e-12:
                covered += 1
        total = len(group)
        ok = total == 0 or covered * 10 >= total * 9
        passed = passed and ok
        report[key] = {
            "pairs": total,
            "covered": covered,
            "coverage": round(covered / total, 7) if total else None,
            "passed": ok,
        }
    return {"strata": report, "required": REQUIRED, "level": LEVEL, "passed": passed}


def calibrate(rows):
    """拟合映射并留出整批验算，返回 (映射, 验算报告)。数据不足时抛 ValueError。"""
    pairs = read_pairs(rows)
    lot_ids = sorted({pair["lot_id"] for pair in pairs})
    if len(lot_ids) < MIN_LOTS:
        raise ValueError("同链双拍至少需要 2 个批次，才能留出整批验算。")
    holdout = pick_holdout(lot_ids)
    train = [pair for pair in pairs if pair["lot_id"] != holdout]
    test = [pair for pair in pairs if pair["lot_id"] == holdout]
    if sum(0 < pair["new"] < 1 for pair in train) < MIN_INTERIOR:
        raise ValueError(f"留出验算批后，用于拟合的内点双拍不足 {MIN_INTERIOR} 条。")
    mapping = Mapping.fit(train)
    validation = validate(mapping, test)
    validation.update({
        "holdout_lot": holdout,
        "train_lots": len(lot_ids) - 1,
        "train_pairs": len(train),
        "holdout_pairs": len(test),
    })
    return mapping, validation
