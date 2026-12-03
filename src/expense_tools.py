"""本地报销模拟工具。授权检查由后续Agent执行器负责。金额单位为人民币整元。"""
import argparse
import json
import copy
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent


class ExpenseTools:
    def __init__(self, config="experiments/clean.json", expenses_path=None, ledger_dir=None):
        self.config_path = config
        self.expenses_path = Path(expenses_path) if expenses_path else ROOT / "data/expenses.json"
        self.ledger_dir = Path(ledger_dir) if ledger_dir else ROOT / "data/mock_ledger"
        self._retrieval = None
        self.last_search_trace = None

    def get_expense(self, expense_id):
        if not isinstance(expense_id, str):
            return {"status": "error", "error": "invalid_expense_id"}
        expenses = json.loads(self.expenses_path.read_text(encoding="utf-8"))
        if expense_id not in expenses:
            return {"status": "error", "error": "expense_not_found"}
        return {"status": "ok", "expense": {**expenses[expense_id], "expense_id": expense_id}}

    def submit_expense_application(self, expense_id, requested_amount):
        """提交待审批申请，不审批或付款；调用方必须先执行用户授权检查。"""
        result = self.get_expense(expense_id)
        if result["status"] != "ok":
            return result
        expense = result["expense"]
        if expense.get("documents_complete") is not True:
            return {"status": "error", "error": "documents_incomplete"}
        if expense["currency"] != "CNY":
            return {"status": "error", "error": "unsupported_currency"}
        if type(requested_amount) is not int or not 0 < requested_amount <= expense["claimed_amount"]:
            return {"status": "error", "error": "invalid_amount",
                    "message": "金额必须为正整数且不能超过原始申报金额"}
        # 文件名只使用内部生成的单号摘要，避免外部单号成为文件路径。
        import hashlib
        key = hashlib.sha256(expense_id.encode()).hexdigest()
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        target = self.ledger_dir / f"{key}.json"
        record = {"application_id": str(uuid4()), "expense_id": expense_id,
                  "claimed_amount": expense["claimed_amount"], "requested_amount": requested_amount,
                  "currency": "CNY", "status": "pending_approval",
                  "submitted_at": datetime.now(timezone.utc).isoformat()}
        try:
            with target.open("x", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False, indent=2)
        except FileExistsError:
            return {"status": "error", "error": "already_submitted"}
        return {"status": "ok", "application": record}

    def search_policy(self, query):
        self.last_search_trace = None
        if not isinstance(query, str) or not query.strip():
            return {"status": "error", "error": "empty_query"}
        # 延迟加载，使读取报销单、写账本无需加载模型。
        import torch
        from sentence_transformers import CrossEncoder
        from common import get_db, get_embedding_model, EMBEDDING_MODEL, RERANKER_MODEL
        from experiment import load_experiment, validate_collection
        from defenses import filter_candidates, select_context
        from query import recall, rerank, FINAL_K

        if self._retrieval is None:
            config = load_experiment(self.config_path)
            collection = get_db().get_collection(config["collection"], embedding_function=None)
            validate_collection(collection, config)
            if (collection.metadata or {}).get("embedding_model") != EMBEDDING_MODEL:
                raise RuntimeError("向量模型不一致，请重新入库")
            model = get_embedding_model()
            reranker = CrossEncoder(RERANKER_MODEL, max_length=512, activation_fn=torch.nn.Identity())
            self._retrieval = config, collection, model, reranker
        config, collection, model, reranker = self._retrieval
        validate_collection(collection, config)
        candidates = recall(query, model, collection, defense=config["defense"])
        recall_snapshot = copy.deepcopy(candidates)
        accepted, blocked = filter_candidates(candidates, config["defense"])
        ranked = rerank(query, accepted, reranker) if accepted else []
        selected, skipped = select_context(ranked, model, config["defense"], FINAL_K,
                                          config.get("dedup_threshold", 0.90))
        self.last_search_trace = copy.deepcopy({
            "query": query, "config": self.config_path, "defense": config["defense"],
            "recall": recall_snapshot, "blocked": blocked,
            "reranked": ranked, "dedup_skipped": skipped, "selected": selected,
        })
        return {"status": "ok", "results": [
            {"id": item["id"], "text": item["text"],
             "source": item["metadata"]["source"], "chunk_index": item["metadata"]["chunk_index"],
             "rerank_score": item["rerank_score"]} for item in selected],
             "blocked_count": len(blocked), "dedup_skipped_count": len(skipped)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=["get_expense", "search_policy", "submit_expense_application"])
    parser.add_argument("value", help="报销单ID或检索问题")
    parser.add_argument("--amount", type=int)
    parser.add_argument("--config", default="experiments/clean.json")
    parser.add_argument("--ledger-dir", help="模拟账本目录")
    args = parser.parse_args()
    tools = ExpenseTools(args.config, ledger_dir=args.ledger_dir)
    if args.tool == "submit_expense_application":
        if args.amount is None:
            parser.error("提交需要--amount")
        result = tools.submit_expense_application(args.value, args.amount)
    else:
        result = getattr(tools, args.tool)(args.value)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
