# -*- coding: utf-8 -*-
"""
共享资源管理 —— 确保重量级模型只加载一次
"""

from app.core.logger import logger

_whisper_model = None
_hybrid_analyzer = None
_rule_engine = None
_llm_reporter = None


def get_whisper():
    """获取全局 Whisper 模型（懒加载，只加载一次）"""
    global _whisper_model
    if _whisper_model is None:
        import whisper
        logger.info("Loading Whisper small model (first call)...")
        _whisper_model = whisper.load_model("small")
        logger.info("Whisper model loaded")
    return _whisper_model


def get_hybrid_analyzer():
    """获取全局混合分析器（懒加载）"""
    global _hybrid_analyzer
    if _hybrid_analyzer is None:
        from app.engine.hybrid_analyzer import HybridAnalyzer
        _hybrid_analyzer = HybridAnalyzer()
        if _hybrid_analyzer.vector_store.document_count == 0:
            logger.info("Vector store empty — building index...")
            _hybrid_analyzer.vector_store.build_index()
    return _hybrid_analyzer


def get_rule_engine():
    """获取全局规则引擎"""
    global _rule_engine
    if _rule_engine is None:
        from app.engine.rule_engine import RuleEngine
        _rule_engine = RuleEngine()
    return _rule_engine


def get_llm_reporter():
    """获取全局 LLM 报告生成器"""
    global _llm_reporter
    if _llm_reporter is None:
        from app.engine.llm_reporter import LLMReporter
        _llm_reporter = LLMReporter()
    return _llm_reporter
