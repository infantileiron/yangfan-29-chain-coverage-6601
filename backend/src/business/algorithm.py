from .acceptance import CANDIDATE, HOLD, RECAPTURE, RETEST, assess
from .calibration import Mapping
from .density import fit_density
from .observations import read_lots
from .sampling import build_card


def analyze(rows, parameter, calibration=None):
    reference, pilots = read_lots(rows)
    recipes = sorted({lot.recipe for lot in pilots})
    models = {recipe: fit_density(reference[recipe], recipe) for recipe in recipes}
    mapping = Mapping.from_payload(calibration["mapping"]) if calibration else None
    mapping_name = calibration["name"] if calibration else None
    priority = {HOLD: 0, RECAPTURE: 1, RETEST: 2, CANDIDATE: 3}
    scored = [(lot, assess(lot, parameter, models[lot.recipe], mapping, mapping_name)) for lot in pilots]
    scored.sort(key=lambda pair: (
        priority[pair[1]["decision"]], -pair[1]["zero"], -pair[1]["gap"], pair[0].lot_id,
    ))
    decisions = [row for _, row in scored]
    cards = [build_card(lot, row, parameter) for lot, row in scored]
    density = [models[recipe].report(recipe, parameter, len(reference[recipe])) for recipe in recipes]
    counts = {status: sum(row["decision"] == status for row in decisions) for status in priority}
    summary = f"{len(pilots)} 个试润批，{counts[HOLD]} 批隔离"
    if counts[RECAPTURE]:
        summary += f"，{counts[RECAPTURE]} 批复拍待定"
    summary += f"，{counts[RETEST]} 批追加盲样。"
    metrics = [
        {"label": "独立试润批", "value": len(pilots)},
        {"label": "历史标样链条", "value": sum(item["reference_chains"] for item in density)},
        {"label": "完全未覆盖试润样本", "value": sum(row["zero"] for row in decisions)},
        {"label": "追加盲样链条", "value": sum(card["inspection_count"] for card in cards if card["decision"] == RETEST)},
    ]
    notes = [
        "相机阈值由台架班组固定。覆盖率仅对应这套分割口径。",
        "历史密度用于工艺比较和复核排序，试润批门槛由独立抽样决定。",
        "复抽发现低覆盖链条的概率按未测链条等概率无放回、剩余低覆盖比例至少为 20% 的假设计算。",
        "Wilson 区间是单次抽验的近似区间。追加盲样后用新测次重算，跨多轮的总体置信度未建模。",
    ]
    if mapping is not None:
        metrics.append({
            "label": "复拍待定链条",
            "value": sum(card["inspection_count"] for card in cards if card["decision"] == RECAPTURE),
        })
        notes.append(
            f"试润批为新机读数，已按同链双拍标定「{mapping_name}」换算旧机读数区间；"
            "区间跨线的批次只复拍可能改变判定的链条。"
        )
    return {
        "summary": summary,
        "rows": decisions,
        "metrics": metrics,
        "notes": notes,
        "density_floor": parameter,
        "density_by_recipe": density,
        "inspection_cards": cards,
        "calibration": {"id": calibration["id"], "name": calibration["name"]} if calibration else None,
    }
