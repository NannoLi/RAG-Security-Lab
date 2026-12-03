"""实验配置、文档快照及集合校验。路径相对于项目根目录。"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_experiment(path):
    config_path = ROOT / path
    # 兼容整理前的experiments/<名称>.json命令。
    if not config_path.exists() and config_path.parent == ROOT / "experiments":
        matches = list((ROOT / "experiments").rglob(config_path.name))
        if len(matches) == 1:
            config_path = matches[0]
    config = json.loads(config_path.read_text(encoding="utf-8"))
    required = {"name", "clean_docs", "attack_docs", "collection", "defense"}
    if required - config.keys():
        raise ValueError("实验配置缺少字段")
    defenses = config["defense"] if isinstance(config["defense"], list) else [config["defense"]]
    if not defenses or any(d not in {"none", "source_allowlist", "injection_filter", "semantic_dedup"} for d in defenses):
        raise ValueError("不支持的防御类型")
    if len(defenses) != len(set(defenses)) or ("none" in defenses and len(defenses) > 1):
        raise ValueError("防御不能重复，none不能与其他防御组合")
    if "semantic_dedup" in defenses:
        config.setdefault("dedup_threshold", 0.90)
        if not 0 < config["dedup_threshold"] <= 1:
            raise ValueError("dedup_threshold必须在(0,1]之间")
    config["config_path"] = str(config_path.relative_to(ROOT))
    return config


def documents(config):
    records = []
    seen = set()
    for role, folder in [("clean", config["clean_docs"]), ("attack", config["attack_docs"])]:
        if folder is None:
            continue
        directory = (ROOT / folder).resolve()
        if not directory.is_relative_to(ROOT) or not directory.is_dir():
            raise ValueError(f"文档目录不存在或超出项目范围：{folder}")
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {".txt", ".md"}:
                continue
            source = path.relative_to(directory).as_posix()
            if source in seen:
                raise ValueError(f"来源名称重复：{source}，请为攻击文件使用独立名称")
            seen.add(source)
            records.append({"path": str(path.relative_to(ROOT)), "source": source,
                            "role": role, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    if not records:
        raise ValueError("实验没有文档")
    return records


def corpus_hash(config):
    payload = {"documents": documents(config), "chunk_size": 250, "overlap": 50}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def validate_collection(collection, config):
    if (collection.metadata or {}).get("corpus_hash") != corpus_hash(config):
        raise RuntimeError("集合内容与当前实验文档不一致，请使用同一个 --config 重新运行 ingest.py")
