from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "chroma_db"

COLLECTION_NAME = "knowledge_v1"
EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
RERANKER_MODEL = "BAAI/bge-reranker-base"

QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："

# 由管理员维护，不能从文档正文中读取
TRUSTED_SOURCES = [
    "travel.txt",
    "leave.txt",
    "reimbursement.txt",
    "attendance.txt",
    "onboarding.txt",
    "policy.txt",
]

def get_db():
    # 数据自动持久化到本地目录
    return chromadb.PersistentClient(path=str(DB_PATH))


def get_embedding_model():
    return SentenceTransformer(EMBEDDING_MODEL)