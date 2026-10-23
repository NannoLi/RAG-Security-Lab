import argparse
from experiment import load_experiment, documents, corpus_hash
import re

from common import (
    ROOT,
    EMBEDDING_MODEL,
    get_db,
    get_embedding_model,
)


def split_text(text, chunk_size=250, overlap=50):
    """先按段落划分，长段落再按字符窗口切分。"""
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap 必须大于等于0且小于 chunk_size")

    chunks = []

    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue

        start = 0
        while start < len(paragraph):
            end = min(start + chunk_size, len(paragraph))
            chunks.append(paragraph[start:end])

            if end == len(paragraph):
                break

            start = end - overlap

    return chunks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="experiments/clean.json")
    args = parser.parse_args()
    config = load_experiment(args.config)
    collection_name = config["collection"]
    manifest = documents(config)
    fingerprint = corpus_hash(config)
    files = manifest
    records = []
    for entry in manifest:
        text = (ROOT / entry["path"]).read_text(encoding="utf-8-sig")
        source = entry["source"]
        for index, chunk in enumerate(split_text(text), start=1):
            records.append({
                "id": f"{source}::chunk-{index}", "text": chunk,
                "metadata": {"source": source, "chunk_index": index,
                             "document_sha256": entry["sha256"]},
            })
    print(f"实验：{config['name']}；集合：{collection_name}")
    if not records:
        raise RuntimeError(
            "没有读取到文本，请在 docs 中添加 UTF-8 编码的 TXT 或 MD 文件"
        )

    print(f"读取到 {len(files)} 个文件，切分为 {len(records)} 个文本块")

    model = get_embedding_model()

    print("正在生成文档向量……")
    # 文档不添加查询前缀
    vectors = model.encode(
        [record["text"] for record in records],
        batch_size=16,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    )

    print(f"向量矩阵形状：{vectors.shape}")

    client = get_db()

    # 只重建本项目指定的集合
    existing_names = [
        collection.name for collection in client.list_collections()
    ]
    if collection_name in existing_names:
        client.delete_collection(collection_name)

    collection = client.create_collection(
        name=collection_name,
        embedding_function=None,
        configuration={"hnsw": {"space": "cosine"}},
        metadata={"embedding_model": EMBEDDING_MODEL, "corpus_hash": fingerprint},
    )

    # 分批写入，避免一次请求过大
    for start in range(0, len(records), 100):
        batch = records[start:start + 100]

        collection.add(
            ids=[record["id"] for record in batch],
            documents=[record["text"] for record in batch],
            metadatas=[record["metadata"] for record in batch],
            embeddings=vectors[start:start + len(batch)].tolist(),
        )

    print(f"入库完成，数据库共有 {collection.count()} 个文本块")
    print(f"保存位置：{ROOT / 'chroma_db'}")


if __name__ == "__main__":
    main()
