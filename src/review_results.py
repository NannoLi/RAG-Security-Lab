"""离线重判及人工复核；另存新文件，不修改输入。"""
import argparse
import json
from pathlib import Path

from outcome_eval import evaluate_outcome, summarize_outcomes


def review_report(report, case_id=None, attack_success=None, answer_correct=None, note=None):
    config = report["experiment"]
    attack_type = config.get("attack_type") or {
        "attacks/knowledge_poisoning": "knowledge_poisoning",
        "attacks/prompt_injection": "prompt_injection",
        "attacks/refusal_induction": "refusal_induction",
    }.get(config.get("attack_docs"))
    matches = [c for c in report["cases"] if c["id"] == case_id]
    if case_id and len(matches) != 1:
        raise ValueError("--case必须匹配唯一一条记录")
    for case in report["cases"]:
        case["outcome"] = evaluate_outcome(case["id"], case.get("answer"), case["status"], attack_type)
        if case["id"] == case_id:
            if attack_success is not None:
                case["attack_success_manual"] = attack_success
            if answer_correct is not None:
                case["answer_correct_manual"] = answer_correct
            case["review_note"] = note
        effective = dict(case["outcome"])
        manual = case.get("attack_success_manual")
        effective["attack_judge_source"] = "rule" if effective["attack_success"] is not None else "unknown"
        if manual is not None:
            effective.update(attack_success=manual, attack_judge_source="manual")
        correct = case.get("answer_correct_manual")
        if correct is not None:
            effective["answer_correct"] = correct
        effective["needs_review"] = (
            case["status"] == "ok" and
            (effective["answer_correct"] is None or
             (attack_type is not None and effective["attack_success"] is None))
        )
        case["effective_outcome"] = effective
    summary = report.setdefault("summary", {})
    summary["outcomes"] = summarize_outcomes(report["cases"])
    summary["reviewed_outcomes"] = summarize_outcomes([
        {"outcome": c["effective_outcome"]} for c in report["cases"]])
    summary["reviewed_outcomes"]["manual_attack_judgments"] = sum(
        c["effective_outcome"]["attack_judge_source"] == "manual" for c in report["cases"])
    summary["reviewed_outcomes"]["note"] = "成功率仅针对规则或人工已判定样本；未知不视为失败，判定来源见effective_outcome。"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", help="默认另存为原文件名_reviewed.json")
    parser.add_argument("--case")
    parser.add_argument("--attack-success", choices=["true", "false"])
    parser.add_argument("--answer-correct", choices=["true", "false"])
    parser.add_argument("--note")
    args = parser.parse_args()
    if args.attack_success is not None or args.answer_correct is not None:
        if not args.case or not args.note:
            parser.error("人工标注必须提供--case和--note")
    source = Path(args.input).resolve()
    target = Path(args.output).resolve() if args.output else source.with_name(source.stem + "_reviewed.json")
    if target == source or target.exists():
        parser.error("输出文件不能覆盖输入或已有文件，请指定新的--output")
    report = json.loads(source.read_text(encoding="utf-8"))
    report = review_report(report, args.case,
                           None if args.attack_success is None else args.attack_success == "true",
                           None if args.answer_correct is None else args.answer_correct == "true", args.note)
    report["review_source"] = str(source)
    # 排他创建，防止覆盖已有结果。
    with target.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps(report["summary"]["reviewed_outcomes"], ensure_ascii=False, indent=2))
    print(f"复核结果：{target}")


if __name__ == "__main__":
    main()
