# -*- coding: utf-8 -*-
"""
LangChain 编排层
使用 LangChain 框架编排 RAG 流程：
  - RetrievalQA: 检索增强问答
  - StuffDocumentsChain: 文档填充
  - 自定义 PromptTemplate: 反诈分析专用
"""

from typing import Dict, List, Optional

from app.core.logger import logger

# LangChain 是可选依赖，当 LLM 可用时才需要
try:
    from langchain_core.prompts import PromptTemplate
    from langchain_core.documents import Document as LCDocument

    HAS_LANGCHAIN = True
except ImportError:
    HAS_LANGCHAIN = False
    logger.warning("langchain_core not installed, LangChain features disabled")


# ==================== 反诈分析专用 Prompt 模板 ====================

ANTI_FRAUD_SYSTEM_PROMPT = """你是一位资深反诈分析专家，拥有丰富的电信诈骗案例研判经验。

你的任务是：
1. 分析通话内容中是否存在诈骗特征
2. 根据提供的案例、法条和指南进行综合研判
3. 给出专业、可操作的建议

分析原则：
- 基于提供的知识库内容进行分析，引用具体案例
- 识别诈骗话术模式，而非单个词汇
- 建议应具体、可执行
- 如果证据不足，明确说明不确定性"""

ANTI_FRAUD_USER_PROMPT = """## 通话内容
{conversation_text}

## 规则引擎检测结果
{rule_findings}

## 相关知识库内容
{context}

## 问题
请基于以上信息进行综合研判，回答：
1. 该通话是否存在诈骗风险？风险等级如何？
2. 诈骗话术模式分析
3. 引用哪些相似案例？
4. 涉及哪些法律法规？
5. 给出具体的防范和处置建议

请以JSON格式返回分析结果。"""


def create_rag_prompt() -> "PromptTemplate":
    """创建 RAG 反诈分析 Prompt 模板"""
    if not HAS_LANGCHAIN:
        raise ImportError("langchain_core is required")

    return PromptTemplate(
        input_variables=["conversation_text", "rule_findings", "context"],
        template=f"{ANTI_FRAUD_SYSTEM_PROMPT}\n\n{ANTI_FRAUD_USER_PROMPT}",
    )


def format_docs_for_context(docs: List[Dict]) -> str:
    """
    将检索到的文档格式化为 LangChain 兼容的上下文字符串

    Args:
        docs: [{"content": "...", "metadata": {...}}, ...]

    Returns:
        格式化的上下文字符串
    """
    if not docs:
        return "未检索到相关知识库内容。"

    parts = []
    for i, doc in enumerate(docs, 1):
        meta = doc.get("metadata", {})
        title = meta.get("title", f"文档{i}")
        category = meta.get("category", "general")
        similarity = doc.get("similarity", 0)
        content = doc.get("content", "")[:800]

        parts.append(
            f"### 来源{i}: [{category}] {title} (相似度: {similarity:.2%})\n"
            f"{content}\n"
        )

    return "\n".join(parts)


def format_rule_findings(rule_result: Dict) -> str:
    """
    将规则引擎结果格式化为自然语言描述

    Args:
        rule_result: RuleEngine.analyze() 的返回结果

    Returns:
        自然语言描述字符串
    """
    parts = []

    categories = rule_result.get("detected_categories", [])
    if categories:
        parts.append("命中诈骗类别:")
        for cat in categories:
            kw_list = "、".join(cat.get("keywords", []))
            parts.append(
                f"  - {cat['name']} (权重{cat.get('weight', '?')}, "
                f"命中{cat.get('count', 0)}个关键词: {kw_list})"
            )
    else:
        parts.append("未命中任何诈骗类别。")

    critical = rule_result.get("critical_found", [])
    if critical:
        parts.append(f"高危短语: {'、'.join(critical)}")

    parts.append(f"规则评分: {rule_result.get('risk_score', 0)}/100")
    parts.append(f"风险等级: {rule_result.get('risk_level', '未知')}")

    return "\n".join(parts)
