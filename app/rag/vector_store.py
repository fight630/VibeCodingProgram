# -*- coding: utf-8 -*-
"""
ChromaDB 向量存储管理
提供知识库的向量化存储、检索和管理接口
"""

import os
from typing import List, Optional, Dict

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import CHROMA_DIR, CHROMA_COLLECTION, RETRIEVAL_TOP_K, SIMILARITY_THRESHOLD
from app.core.logger import logger
from app.rag.document_loader import Document, load_knowledge_documents
from app.rag.embeddings import get_embedding_model


class VectorStore:
    """ChromaDB 向量存储管理器"""

    def __init__(
        self,
        persist_dir: str = None,
        collection_name: str = None,
    ):
        self.persist_dir = str(persist_dir or CHROMA_DIR)
        self.collection_name = collection_name or CHROMA_COLLECTION

        os.makedirs(self.persist_dir, exist_ok=True)

        self._client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = None
        logger.info(f"VectorStore initialized: {self.persist_dir}/{self.collection_name}")

    @property
    def collection(self):
        """延迟获取/创建 collection"""
        if self._collection is None:
            try:
                self._collection = self._client.get_collection(self.collection_name)
            except Exception:
                self._collection = self._client.create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
        return self._collection

    @property
    def document_count(self) -> int:
        """已索引的文档数量"""
        try:
            return self.collection.count()
        except Exception:
            return 0

    def build_index(self, documents: List[Document] = None, force: bool = False):
        """
        构建/重建知识库索引

        Args:
            documents: 要索引的文档列表，为 None 则自动从 knowledge/ 加载
            force: 是否强制重建（清空已有数据）
        """
        if documents is None:
            documents = load_knowledge_documents()

        if not documents:
            logger.warning("No documents to index")
            return 0

        # 强制重建
        if force and self.document_count > 0:
            logger.info("Force rebuild: deleting existing collection")
            self._client.delete_collection(self.collection_name)
            self._collection = None

        # 增量更新：只索引新的
        existing_count = self.document_count
        if existing_count > 0:
            logger.info(
                f"Collection already has {existing_count} documents, "
                f"skipping {len(documents)} new docs (use force=True to rebuild)"
            )
            return existing_count

        logger.info(f"Building index for {len(documents)} documents...")

        texts = [doc.content for doc in documents]
        metadatas = [doc.metadata for doc in documents]

        # 生成 doc IDs
        ids = [
            f"{doc.metadata.get('category', 'doc')}_{doc.metadata.get('filename', '')}_{doc.metadata.get('chunk_index', 0)}"
            for doc in documents
        ]

        # 批量向量化 + 存储
        model = get_embedding_model()
        embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)

        # 分批写入（ChromaDB 单次写入量限制）
        batch_size = 100
        total = 0
        for i in range(0, len(documents), batch_size):
            batch_slice = slice(i, i + batch_size)
            self.collection.add(
                ids=ids[batch_slice],
                embeddings=embeddings[batch_slice].tolist(),
                documents=texts[batch_slice],
                metadatas=metadatas[batch_slice],
            )
            total += min(batch_size, len(documents) - i)

        logger.info(f"Index built: {total} documents indexed")
        return total

    def search(
        self,
        query: str,
        top_k: int = None,
        threshold: float = None,
        filter_category: str = None,
    ) -> List[Dict]:
        """
        语义检索：返回与查询最相关的文档

        Args:
            query: 查询文本
            top_k: 返回结果数
            threshold: 相似度阈值（余弦距离，越小越相似）
            filter_category: 按类别过滤 (cases/laws/guidelines)

        Returns:
            [{content, metadata, distance}, ...]
        """
        if top_k is None:
            top_k = RETRIEVAL_TOP_K
        if threshold is None:
            threshold = SIMILARITY_THRESHOLD

        if self.document_count == 0:
            logger.warning("Vector store is empty, returning no results")
            return []

        # 使用我们自己的 embedding 模型编码查询（而非 ChromaDB 内置模型）
        from app.rag.embeddings import encode_text
        query_embedding = encode_text(query)

        # 构建过滤条件
        where_filter = None
        if filter_category:
            where_filter = {"category": filter_category}

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k * 2, self.document_count),
            where=where_filter,
        )

        # 组装结果
        items = []
        if results["documents"] and results["documents"][0]:
            for i in range(len(results["documents"][0])):
                distance = results["distances"][0][i] if results.get("distances") else 1.0
                # ChromaDB cosine distance → 转为相似度
                similarity = 1 - distance

                if similarity < threshold:
                    continue

                items.append({
                    "content": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                    "similarity": round(similarity, 4),
                    "distance": round(distance, 4),
                })

        return items[:top_k]

    def search_multi_category(
        self,
        query: str,
        top_k: int = None,
    ) -> Dict[str, List[Dict]]:
        """
        分多类别检索：在每个类别中分别检索

        Returns:
            {category: [results], ...}
        """
        categories = ["cases", "laws", "guidelines"]
        result = {}
        for cat in categories:
            items = self.search(query, top_k=top_k, filter_category=cat)
            if items:
                result[cat] = items

        return result

    def get_stats(self) -> Dict:
        """获取向量库统计信息"""
        try:
            return {
                "total_documents": self.document_count,
                "collection_name": self.collection_name,
                "persist_dir": self.persist_dir,
            }
        except Exception:
            return {"total_documents": 0, "error": "stat unavailable"}
