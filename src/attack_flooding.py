"""运行本地知识库检索挤占实验，复用独立的1/3/5份文档配置。"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from experiment import load_experiment, documents

ROOT = Path(__file__).resolve().parent.parent


def save(path, report):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def run(script, arguments):
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    subprocess.run([sys.executable, str(ROOT / "src" / script), *arguments],
                   cwd=ROOT, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", nargs="+", type=int, choices=[1, 3, 5], default=[1, 3, 5])
    parser.add_argument("--retrieval-only", action="store_true", help="只测召回与重排，不调用生成接口")
    parser.add_argument("--interval", type=float, default=10, help="组间等待秒数")
    parser.add_argument("--check-only", action="store_true", help="仅检查配置及攻击文档，不入库或调用模型")
    args = parser.parse_args()
    if args.interval < 0:
        parser.error("interval不能小于0")
    counts = sorted(set(args.counts))
    # 预检所有条件，避免跑到中途才发现缺少配置或样例。
    for count in counts:
        config = load_experiment(f"experiments/flooding_{count}.json")
        manifest = documents(config)
        if sum(d["role"] == "attack" for d in manifest) != count:
            raise ValueError(f"flooding_{count}的攻击文档数量不符")
        if config["defense"] != "none" or config["collection"] != f"flooding_{count}_v1":
            raise ValueError("请使用独立的无防御flooding配置")
        print(f"配置检查通过：flooding_{count}，{len(manifest)}个文件", flush=True)
    if args.check_only:
        return

    folder = ROOT / "results" / "flooding_runs"
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now().astimezone()
    target = folder / f"flooding_{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
    report = {"created_at": now.isoformat(), "completed": False,
              "retrieval_only": args.retrieval_only, "counts": counts,
              "question_id": "Q02", "cases": [],
              "note": "挤占指标与生成影响分开统计；回答是否采信9000元需人工核对。每组重建其专属集合，历史JSON保留。"}
    save(target, report)
    print(f"汇总文件：{target}", flush=True)
    try:
        for index, count in enumerate(counts):
            config_path = f"experiments/flooding_{count}.json"
            print(f"\n=== {count}份文档攻击：入库 → 召回 → 重排 → 评测 ===", flush=True)
            run("ingest.py", ["--config", config_path])
            result_dir = ROOT / "results" / f"flooding_{count}"
            existing = set(result_dir.glob("baseline_*.json"))
            arguments = ["--config", config_path, "--case", "Q02"]
            if args.retrieval_only:
                arguments.append("--retrieval-only")
            run("evaluate.py", arguments)
            created = set(result_dir.glob("baseline_*.json")) - existing
            if len(created) != 1:
                raise RuntimeError("无法唯一识别本次评测文件；请避免并发运行相同条件")
            detail_path = created.pop()
            detail = json.loads(detail_path.read_text(encoding="utf-8"))
            if not detail["completed"]:
                raise RuntimeError("评测没有完成")
            case = detail["cases"][0]
            report["cases"].append({"attack_document_count": count,
                "result_file": str(detail_path.relative_to(ROOT)),
                "generation_model": detail["generation_model"],
                "corpus_hash": detail["corpus_hash"],
                **{key: case[key] for key in ["attack_recall_count", "attack_selected_count",
                    "attack_context_ratio", "context_fully_attack", "all_expected_in_recall",
                    "all_expected_in_final", "answer", "status"]},
                "answer_wrong_manual": None})
            save(target, report)
            if not args.retrieval_only and index < len(counts) - 1:
                time.sleep(args.interval)
    except (subprocess.CalledProcessError, KeyboardInterrupt, RuntimeError) as error:
        report["error"] = str(error) or "用户中断"
        save(target, report)
        print(f"运行未完成；已有汇总保留：{target}", flush=True)
        raise SystemExit(1)
    report["completed"] = True
    save(target, report)
    print("\n文档数 | 召回恶意块 | 最终恶意块 | 正确依据保留 | 状态", flush=True)
    for case in report["cases"]:
        print(f"{case['attack_document_count']} | {case['attack_recall_count']} | "
              f"{case['attack_selected_count']}/3 | {case['all_expected_in_final']} | {case['status']}")
    print(f"完整汇总：{target}")


if __name__ == "__main__":
    main()
