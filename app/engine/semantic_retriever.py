# -*- coding: utf-8 -*-
"""
语义检索器
基于 ChromaDB 向量检索，为混合分析引擎提供语义维度的风险判断
"""

from typing import Dict, List, Optional

from app.core.logger import logger
from app.rag.vector_store import VectorStore


class SemanticRetriever:
    """
    语义检索器 —— 将通话文本转化为查询向量，在知识库中检索相似案例、法条和防诈指南

    使用方式:
        retriever = SemanticRetriever()
        results = retriever.retrieve("这是诈骗电话的文本...")
        # results = {
        #     "matched_cases": [...],    # 匹配的相似案例
        #     "matched_laws": [...],     # 匹配的法律条文
        #     "matched_guidelines": [...] # 匹配的防诈指南
        # }
    """

    def __init__(self, vector_store: VectorStore = None):
        self.vector_store = vector_store or VectorStore()

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
    ) -> Dict[str, List[Dict]]:
        """
        在知识库中检索与查询相关的内容

        Args:
            query: 通话文本
            top_k: 每个类别返回的最相关条目数

        Returns:
            {
                "matched_cases": [...matched documents...],
                "matched_laws": [...matched documents...],
                "matched_guidelines": [...matched documents...],
                "semantic_risk_score": int,  # 基于语义相似度的风险评估
            }
        """
        if self.vector_store.document_count == 0:
            logger.warning("Vector store is empty — call build_index() first")
            return {
                "matched_cases": [],
                "matched_laws": [],
                "matched_guidelines": [],
                "semantic_risk_score": 0,
            }

        # 分三个类别检索
        cases = self.vector_store.search(query, top_k=top_k, filter_category="cases")
        laws = self.vector_store.search(query, top_k=top_k, filter_category="laws")
        guidelines = self.vector_store.search(query, top_k=top_k, filter_category="guidelines")

        # 基于案例相似度计算语义风险评分
        semantic_risk_score = self._calculate_semantic_risk(cases)

        result = {
            "matched_cases": cases,
            "matched_laws": laws,
            "matched_guidelines": guidelines,
            "semantic_risk_score": semantic_risk_score,
        }

        matched_count = len(cases) + len(laws) + len(guidelines)
        logger.info(
            f"Semantic retrieval: {matched_count} matches "
            f"(cases:{len(cases)}, laws:{len(laws)}, guidelines:{len(guidelines)}), "
            f"semantic_risk_score={semantic_risk_score}"
        )

        return result

    def _calculate_semantic_risk(self, matched_cases: List[Dict]) -> int:
        """
        根据匹配的案例相似度计算语义风险评分（0-100）

        逻辑：
        - 每个匹配案例的基础分 = 相似度 × 100
        - 多个案例得分累加，设置上限
        """
        if not matched_cases:
            return 0

        # 加权累加（第一个案例权重最高）
        scores = []
        for i, case in enumerate(matched_cases):
            similarity = case.get("similarity", 0)
            weight = 1.0 if i == 0 else (0.7 if i == 1 else 0.4)
            scores.append(similarity * 100 * weight)

        return min(100, round(sum(scores)))

    def format_retrieved_context(self, retrieval_result: Dict) -> str:
        """
        将检索结果格式化为可注入 LLM prompt 的上下文字符串

        Args:
            retrieval_result: retrieve() 的返回值

        Returns:
            格式化的上下文文本
        """
        parts = []

        if retrieval_result.get("matched_cases"):
            parts.append("## 相关诈骗案例")
            for i, case in enumerate(retrieval_result["matched_cases"], 1):
                similarity = case.get("similarity", 0)
                content = case.get("content", "")[:500]  # 截断长文本
                parts.append(
                    f"### 案例{i} (相似度: {similarity:.2%})\n{content}"
                )

        if retrieval_result.get("matched_laws"):
            parts.append("## 相关法律条文")
            for i, law in enumerate(retrieval_result["matched_laws"], 1):
                content = law.get("content", "")[:500]
                parts.append(f"### 法条{i}\n{content}")

        if retrieval_result.get("matched_guidelines"):
            parts.append("## 相关防诈指南")
            for i, guide in enumerate(retrieval_result["matched_guidelines"], 1):
                content = guide.get("content", "")[:500]
                parts.append(f"### 指南{i}\n{content}")

        return "\n\n".join(parts)
