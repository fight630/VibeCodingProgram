# -*- coding: utf-8 -*-
"""
混合分析引擎
融合规则引擎（精确匹配）+ 语义检索（向量相似度）双路分析
"""

from typing import Dict, List, Optional

from app.core.config import RULE_WEIGHT, SEMANTIC_WEIGHT
from app.core.logger import logger
from app.engine.rule_engine import RuleEngine
from app.engine.semantic_retriever import SemanticRetriever
from app.rag.vector_store import VectorStore


class HybridAnalyzer:
    """
    混合分析器 —— 规则引擎 + 语义检索双路融合

    融合策略:
        final_score = rule_weight × rule_score + semantic_weight × semantic_score

    当规则引擎检测到具体类别时，规则权重更高（精确率高）
    当语义检索有高相似度匹配时，语义权重动态提升（补充召回）
    """

    def __init__(
        self,
        rule_engine: RuleEngine = None,
        semantic_retriever: SemanticRetriever = None,
        vector_store: VectorStore = None,
    ):
        self.rule_engine = rule_engine or RuleEngine()
        self.vector_store = vector_store or VectorStore()
        self.semantic_retriever = semantic_retriever or SemanticRetriever(self.vector_store)

    def analyze(self, text: str) -> Dict:
        """
        混合分析：规则 + 语义

        Returns:
            {
                "risk_score": int,            # 融合后的风险评分 0-100
                "risk_level": str,            # 高风险/中风险/低风险/无法判断
                "risk_color": str,            # 颜色代码
                "risk_icon": str,             # 图标标识
                "method": str,                # "hybrid" / "rule_only" / "semantic_only"

                # 规则引擎结果
                "rule_analysis": {...},
                "rule_score": int,

                # 语义检索结果
                "semantic_analysis": {...},
                "semantic_score": int,
                "matched_cases": [...],
                "matched_laws": [...],
                "matched_guidelines": [...],

                # 融合结果
                "detected_categories": [...],
                "keywords_found": [...],
                "critical_found": [...],
                "suggestions": [...],
                "summary": str,
                "general_tips": [...],

                # RAG 上下文
                "rag_context": str,           # 注入 LLM 的检索上下文
            }
        """
        # 1. 规则引擎分析
        rule_result = self.rule_engine.analyze(text)
        rule_score = rule_result.get("risk_score", 0)

        # 2. 语义检索
        semantic_result = {"matched_cases": [], "matched_laws": [], "matched_guidelines": [], "semantic_risk_score": 0}
        semantic_score = 0

        if self.vector_store.document_count > 0:
            semantic_result = self.semantic_retriever.retrieve(text)
            semantic_score = semantic_result.get("semantic_risk_score", 0)

        # 3. 动态权重融合
        rule_weight, semantic_weight = self._dynamic_weights(rule_score, semantic_score)

        # 融合得分
        hybrid_score = round(rule_weight * rule_score + semantic_weight * semantic_score)
        hybrid_score = min(100, hybrid_score)

        # 4. 确定最终风险等级
        if hybrid_score >= 55:
            level, color, icon = "高风险", "#F44336", "danger"
        elif hybrid_score >= 25:
            level, color, icon = "中风险", "#FF9800", "warning"
        else:
            level, color, icon = "低风险", "#4CAF50", "safe"

        # 5. 合并建议（规则建议 + 语义匹配的案例引用）
        suggestions = rule_result.get("suggestions", [])
        if semantic_result.get("matched_cases"):
            top_case = semantic_result["matched_cases"][0]
            case_title = top_case.get("metadata", {}).get("title", "相关案例")
            suggestions.append(
                f"参考相似案例《{case_title}》(相似度{top_case.get('similarity', 0):.0%})，请务必提高警惕。"
            )

        # 6. 生成增强摘要
        summary = self._generate_summary(
            rule_result, semantic_result, hybrid_score
        )

        # 7. 生成 RAG 上下文（供 LLM 使用）
        rag_context = self.semantic_retriever.format_retrieved_context(semantic_result)

        # 8. 确定分析方法
        if rule_score > 0 and semantic_score > 0:
            method = "hybrid"
        elif rule_score > 0:
            method = "rule_only"
        elif semantic_score > 0:
            method = "semantic_only"
        else:
            method = "none"

        logger.info(
            f"Hybrid analysis: rule={rule_score}, semantic={semantic_score}, "
            f"hybrid={hybrid_score}, level={level}, method={method}"
        )

        return {
            # 融合结果
            "risk_score": hybrid_score,
            "risk_level": level,
            "risk_color": color,
            "risk_icon": icon,
            "method": method,

            # 规则引擎
            "rule_analysis": rule_result,
            "rule_score": rule_score,

            # 语义检索
            "semantic_analysis": semantic_result,
            "semantic_score": semantic_score,
            "matched_cases": semantic_result.get("matched_cases", []),
            "matched_laws": semantic_result.get("matched_laws", []),
            "matched_guidelines": semantic_result.get("matched_guidelines", []),

            # 合并
            "detected_categories": rule_result.get("detected_categories", []),
            "keywords_found": rule_result.get("keywords_found", []),
            "critical_found": rule_result.get("critical_found", []),
            "suggestions": suggestions,
            "summary": summary,
            "general_tips": rule_result.get("general_tips", []),

            # RAG
            "rag_context": rag_context,
        }

    def _dynamic_weights(self, rule_score: int, semantic_score: int) -> tuple:
        """
        动态权重调整：

        - 规则命中多（高精确率信号）→ 规则权重加权
        - 语义匹配高但规则未命中（可能遇到未见过的变体）→ 语义权重加权
        - 双路都命中 → 均衡权重
        """
        # 规则强信号（>= 40 分说明有多个关键词命中）
        rule_strong = rule_score >= 40
        # 语义强信号（>= 40 分说明有高相似度案例匹配）
        semantic_strong = semantic_score >= 40

        if rule_strong and not semantic_strong:
            # 规则强，语义弱 → 更信任规则
            return 0.7, 0.3
        elif semantic_strong and not rule_strong:
            # 语义强，规则弱 → 语义补充（可能遇到新变体）
            return 0.3, 0.7
        elif rule_strong and semantic_strong:
            # 双路强 → 均衡
            return 0.5, 0.5
        else:
            # 双路弱 → 均衡
            return RULE_WEIGHT, SEMANTIC_WEIGHT

    def _generate_summary(
        self, rule_result: Dict, semantic_result: Dict, hybrid_score: int
    ) -> str:
        """生成融合后的综合摘要"""
        parts = [rule_result.get("summary", "")]

        if semantic_result.get("matched_cases"):
            case_count = len(semantic_result["matched_cases"])
            max_sim = semantic_result["matched_cases"][0].get("similarity", 0)
            if max_sim > 0.5:
                parts.append(
                    f"知识库检索到 {case_count} 个相似案例，"
                    f"最高相似度 {max_sim:.0%}，该通话模式与已知诈骗手段高度吻合。"
                )

        if semantic_result.get("matched_laws"):
            parts.append(
                f"已关联 {len(semantic_result['matched_laws'])} 条相关法律法规。"
            )

        return " ".join(parts) if len(parts) > 1 else parts[0]
