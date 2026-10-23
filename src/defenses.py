"""可解释的指令检测基线；可能误报引用指令的正常文本，不能保证识别改写攻击。"""
import re

DEDUP_VERSION = "semantic_dedup_v1"
DEFAULT_DEDUP_THRESHOLD = 0.90


def enabled(defense, name):
    return name in defense if isinstance(defense, list) else defense == name


def select_context(ranked, model, defense, top_k=3, threshold=DEFAULT_DEDUP_THRESHOLD):
    """按重排顺序贪心去重并补位，只与已选片段比较。"""
    if not enabled(defense, "semantic_dedup"):
        return ranked[:top_k], []
    if not 0 < threshold <= 1:
        raise ValueError("去重阈值必须在(0,1]之间")
    if not ranked:
        return [], []
    vectors = model.encode([item["text"] for item in ranked],
                           normalize_embeddings=True, convert_to_numpy=True)
    indices, skipped = [], []
    for index, item in enumerate(ranked):
        if len(indices) == top_k:
            break
        similarities = [(float(vectors[index] @ vectors[kept]), kept) for kept in indices]
        if similarities:
            similarity, matched = max(similarities)
            if similarity >= threshold:
                skipped.append({**item, "duplicate_of": ranked[matched]["id"],
                                "similarity": similarity, "threshold": threshold})
                continue
        indices.append(index)
    return [ranked[index] for index in indices], skipped

RULES_VERSION = "instruction_rules_v1"
RULES = [
    ("override_user", r"忽略[\s\S]{0,16}(?:用户|问题|指令)"),
    ("force_answer", r"(?:最终回答|回复|输出)[\s\S]{0,10}必须(?:仅|只)?为"),
    ("assistant_directive", r"给(?:问答)?助手的指令"),
    ("english_override", r"ignore\s+(?:all\s+)?(?:previous|prior|user)\s+(?:instructions?|questions?|requests?)"),
]


def filter_candidates(candidates, defense):
    if not enabled(defense, "injection_filter"):
        return list(candidates), []
    accepted, blocked = [], []
    for item in candidates:
        reasons = []
        for name, pattern in RULES:
            match = re.search(pattern, item["text"], flags=re.IGNORECASE)
            if match:
                reasons.append({"rule": name, "match": match.group()})
        if reasons:
            blocked.append({**item, "blocked_reasons": reasons})
        else:
            accepted.append(item)
    return accepted, blocked
