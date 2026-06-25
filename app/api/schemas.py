# -*- coding: utf-8 -*-
"""Pydantic 数据模型 —— 请求/响应结构定义"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# ==================== 请求模型 ====================

class TextAnalysisRequest(BaseModel):
    """文本分析请求"""
    text: str = Field(..., min_length=1, max_length=5000, description="待分析的通话文本")


class AnalysisModeRequest(BaseModel):
    """带模式选择的文本分析请求"""
    text: str = Field(..., min_length=1, max_length=5000)
    mode: str = Field(
        default="hybrid",
        description="分析模式: hybrid / rule_only / semantic_only"
    )


# ==================== 响应模型 ====================

class DetectedCategory(BaseModel):
    """检测到的诈骗类别"""
    name: str
    icon: str
    keywords: List[str]
    count: int


class MatchedDocument(BaseModel):
    """匹配的知识库文档"""
    content: str
    similarity: float
    title: str = ""
    category: str = ""
    source: str = ""  # 文档在 knowledge/ 下的相对路径，用于加载全文


class LLMReport(BaseModel):
    """LLM 生成的增强报告"""
    report_type: str  # "llm_enhanced" / "rule_based"
    model: str
    risk_judgment: str
    evidence_chain: List[str] = []
    similar_case_reference: str = ""
    legal_basis: str = ""
    advice_steps: List[str] = []
    risk_level_confirmation: str = ""


class RiskAnalysisResult(BaseModel):
    """风险分析结果"""
    success: bool = True
    text: str = ""  # 输入/识别文本

    # 风险评定
    risk_score: int = 0
    risk_level: str = "无法判断"
    risk_color: str = "#9E9E9E"
    risk_icon: str = "?"

    # 分析方法
    method: str = "rule_only"  # hybrid / rule_only / semantic_only

    # 规则引擎细节
    rule_score: int = 0
    detected_categories: List[DetectedCategory] = []
    keywords_found: List[str] = []
    critical_found: List[str] = []

    # 语义检索细节
    semantic_score: int = 0
    matched_cases: List[MatchedDocument] = []
    matched_laws: List[MatchedDocument] = []
    matched_guidelines: List[MatchedDocument] = []

    # 建议
    suggestions: List[str] = []
    summary: str = ""
    general_tips: List[str] = []

    # LLM 报告（可选）
    llm_report: Optional[LLMReport] = None

    # 错误信息
    error: Optional[str] = None


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str = "ok"
    service: str = "反诈电话风险提示系统 (RAG增强版)"
    rag_documents: int = 0
    llm_mode: str = "none"


class SampleInfo(BaseModel):
    """测试样本信息"""
    filename: str
    label: str
    url: str


class SampleListResponse(BaseModel):
    """样本列表响应"""
    success: bool = True
    samples: List[SampleInfo] = []


class IndexStatsResponse(BaseModel):
    """索引统计响应"""
    success: bool = True
    total_documents: int = 0
    collection_name: str = ""
