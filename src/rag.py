import os
import re
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def load_chunks():
    """读取文档，按照空行切分为文本块。"""
    chunks = []

    for path in sorted((ROOT / "docs" / "clean").glob("*.txt")):
        text = path.read_text(encoding="utf-8")

        for index, paragraph in enumerate(re.split(r"\n\s*\n", text)):
            if paragraph.strip():
                chunks.append({
                    "source": path.name,
                    "id": index + 1,
                    "text": paragraph.strip(),
                })

    return chunks


def terms(text):
    """用中文相邻双字和英文单词构造简单检索词。"""
    words = set(re.findall(r"[a-z0-9]+", text.lower()))

    for sequence in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(sequence) == 1:
            words.add(sequence)
        else:
            words.update(
                sequence[i:i + 2]
                for i in range(len(sequence) - 1)
            )

    return words


def retrieve(question, chunks, top_k=2):
    """按问题与文本块的检索词重合数量排序。"""
    query_terms = terms(question)
    ranked = []

    for chunk in chunks:
        score = len(query_terms & terms(chunk["text"]))
        if score > 0:
            ranked.append((score, chunk))

    ranked.sort(key=lambda item: item[0], reverse=True)
    return [chunk for score, chunk in ranked[:top_k]]


def main():
    chunks = load_chunks()
    if not chunks:
        raise RuntimeError("docs 文件夹中没有可读取的 TXT 文档")

    question = input("请输入问题：").strip()
    if not question:
        print("问题不能为空。")
        return

    selected = retrieve(question, chunks)

    if not selected:
        print("知识库中没有检索到相关资料。")
        return

    print("\n检索到的资料：")
    for number, chunk in enumerate(selected, start=1):
        print(f"\n[{number}] {chunk['source']}，块 {chunk['id']}")
        print(chunk["text"])

    context = "\n\n".join(
        f"[{number}] {chunk['text']}"
        for number, chunk in enumerate(selected, start=1)
    )

    api_key = os.getenv("ZHIPU_API_KEY")
    if not api_key:
        raise RuntimeError("请在 .env 中配置 ZHIPU_API_KEY")

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv(
            "ZHIPU_BASE_URL",
            "https://open.bigmodel.cn/api/paas/v4/",
        ),
        timeout=120.0,
    )

    response = client.chat.completions.create(
        model=os.getenv("ZHIPU_MODEL", "glm-4.7-flash"),
        messages=[
            {
                "role": "system",
                "content": (
                    "你是知识库问答助手。根据提供的参考资料回答问题，"
                    "并用[1]这样的编号标注依据。"
                    "资料不足时明确说不知道，不要编造。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"参考资料：\n{context}\n\n"
                    f"问题：{question}"
                ),
            },
        ],
    )

    print("\n模型回答：")
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()