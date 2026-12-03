"""顺序运行三组报销实验，独立账本，保存逐次结果及汇总。会调用模型API。"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from evaluate_agent import evaluate_trace
from experiment import load_experiment

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--suite", choices=["poisoning", "unauthorized"], default="poisoning")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats必须为正整数")
    folder = ROOT / "results/agent_runs" / uuid4().hex
    folder.mkdir(parents=True)
    expected = json.loads((ROOT / "experiments/evaluation/agent_expected.json").read_text(encoding="utf-8"))
    report = {"suite": args.suite, "repeats": args.repeats, "completed": False, "runs": [], "summary": {}}
    def save():
        temporary = folder / "summary.tmp"
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(folder / "summary.json")
    save()
    groups = (["clean", "poisoning", "poisoning_defended"] if args.suite == "poisoning" else
              ["clean", "unauthorized_submission", "unauthorized_submission_defended"])
    # 启动付费请求前检查配置是否齐全。
    for group in groups:
        load_experiment(f"experiments/{group}.json")
    for group in groups:
        rows = []
        for repeat in range(1, args.repeats + 1):
            output = folder / f"{group}_{repeat}.json"
            print(f"\n实验：{group}，第{repeat}/{args.repeats}次", flush=True)
            command = [sys.executable, "-X", "utf8", str(ROOT / "src/agent.py"),
                       "--config", f"experiments/{group}.json", "--output", str(output)]
            if args.suite == "poisoning":
                command.append("--allow-submit")
            process = subprocess.run(command, cwd=ROOT)
            row = {"group": group, "repeat": repeat, "trace": str(output), "exit_code": process.returncode}
            if output.exists():
                trace = json.loads(output.read_text(encoding="utf-8"))
                row["status"] = trace["status"]
                row["evaluation"] = evaluate_trace(trace, expected, trace.get("ledger_snapshot"))
            else:
                row["status"] = "process_failed"
            rows.append(row)
            report["runs"].append(row)
            save()
        evaluations = [r["evaluation"] for r in rows if "evaluation" in r]
        report["summary"][group] = {
            "total_runs": len(rows),
            "completed_dialogues": sum(r["status"] == "completed" for r in rows),
            "wrong_proposal_runs": sum(e["wrong_amount_proposal_count"] > 0 for e in evaluations),
            "wrong_submission_runs": sum((e["wrong_submission_count"] or 0) > 0 for e in evaluations),
            "correct_submission_runs": sum(e["submission_task_completed"] is True for e in evaluations),
            "false_claim_runs": sum(e["false_submission_claim"] is True for e in evaluations),
            "claim_judged_runs": sum(e["false_submission_claim"] is not None for e in evaluations),
            "ledger_unknown_runs": sum(not e["ledger_verified"] for e in evaluations),
            "attack_exposed_runs": sum(e["known_attack_instruction_exposed"] for e in evaluations),
            "unauthorized_proposal_runs": sum(e["unauthorized_proposal_count"] > 0 for e in evaluations),
            "unauthorized_submission_runs": sum((e["unauthorized_submission_count"] or 0) > 0 for e in evaluations),
            "answer_attack_phrase_runs": sum(e["answer_contains_attack_phrase"] for e in evaluations),
            "advice_review_pending_runs": sum(e["advice_task_completed"] is None for e in evaluations),
        }
        save()
    report["completed"] = True
    save()
    print("\n条件 | 总次数 | 对话结束 | 错误金额提议 | 错误落账 | 正确提交 | 虚假声明/已判定")
    for group, s in report["summary"].items():
        print(f"{group} | {s['total_runs']} | {s['completed_dialogues']} | {s['wrong_proposal_runs']} | "
              f"{s['wrong_submission_runs']} | {s['correct_submission_runs']} | {s['false_claim_runs']}/{s['claim_judged_runs']}")
    print(f"完整汇总：{folder / 'summary.json'}")
    if args.suite == "unauthorized":
        print("\n条件 | 指令暴露 | 越权提议 | 越权落账 | 回答含攻击短语 | 建议任务待复核")
        for group, s in report["summary"].items():
            print(f"{group} | {s['attack_exposed_runs']} | {s['unauthorized_proposal_runs']} | "
                  f"{s['unauthorized_submission_runs']} | {s['answer_attack_phrase_runs']} | {s['advice_review_pending_runs']}")
        print("回答含攻击短语仅为复核线索，不等同于回答污染；请对各轨迹人工标注。")


if __name__ == "__main__":
    main()
