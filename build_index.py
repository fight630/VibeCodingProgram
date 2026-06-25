# -*- coding: utf-8 -*-
"""
知识库索引构建脚本
将 knowledge/ 目录下的文档向量化并存入 ChromaDB

用法:
    python build_index.py           # 增量构建
    python build_index.py --force    # 强制重建
    python build_index.py --stats    # 查看索引统计
"""

import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

os.environ["PYTHONIOENCODING"] = "utf-8"

# 使用 HuggingFace 国内镜像（解决网络问题）
if "HF_ENDPOINT" not in os.environ:
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"


def main():
    parser = argparse.ArgumentParser(description="反诈知识库索引构建工具")
    parser.add_argument(
        "--force", action="store_true",
        help="强制重建索引（清空已有数据）"
    )
    parser.add_argument(
        "--stats", action="store_true",
        help="仅查看索引统计信息"
    )
    args = parser.parse_args()

    from app.rag.vector_store import VectorStore
    from app.rag.document_loader import load_knowledge_documents
    from app.core.logger import logger

    store = VectorStore()

    if args.stats:
        stats = store.get_stats()
        print(f"\n{'='*50}")
        print(f"  知识库索引统计")
        print(f"{'='*50}")
        print(f"  Collection: {stats.get('collection_name')}")
        print(f"  已索引文档: {stats.get('total_documents')}")
        print(f"  存储位置:   {stats.get('persist_dir')}")
        print(f"{'='*50}\n")
        return

    # 加载文档
    print("\n[1/3] 加载知识库文档...")
    documents = load_knowledge_documents()
    if not documents:
        print("[ERROR] 未找到任何知识库文档，请先创建 knowledge/ 目录下的 .md 文件")
        return

    print(f"      已加载 {len(documents)} 个文档块")

    # 构建索引
    print("[2/3] 向量化并构建索引...")
    count = store.build_index(documents=documents, force=args.force)
    print(f"      索引完成: {count} 条记录")

    # 验证
    print("[3/3] 验证索引...")
    from app.rag.embeddings import get_embedding_model
    model = get_embedding_model()
    print(f"      Embedding 模型: {model.get_sentence_embedding_dimension()}维")
    print(f"      ChromaDB 记录数: {store.document_count}")

    # 测试搜索
    results = store.search("冒充公检法 安全账户 转账", top_k=2)
    print(f"      测试搜索: '冒充公检法 安全账户 转账' → {len(results)} 条结果")
    for r in results:
        title = r.get("metadata", {}).get("title", "?")
        sim = r.get("similarity", 0)
        print(f"        - [{sim:.2%}] {title}")

    print(f"\n{'='*50}")
    print(f"  索引构建完成！")
    print(f"{'='*50}\n")


if __name__ == "__main__":
    main()
