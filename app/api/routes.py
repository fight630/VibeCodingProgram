# -*- coding: utf-8 -*-
"""
FastAPI 路由定义
提供音频上传/ASR识别/风险分析/文本分析/样本管理等接口
"""

import os
import tempfile
from typing import Optional

import numpy as np
import soundfile as sf
from fastapi import APIRouter, File, UploadFile, Query, HTTPException
from fastapi.responses import FileResponse

from app.api.schemas import (
    TextAnalysisRequest,
    AnalysisModeRequest,
    RiskAnalysisResult,
    HealthResponse,
    SampleListResponse,
    IndexStatsResponse,
    DetectedCategory,
    MatchedDocument,
    LLMReport,
)
from app.core.config import TEST_SAMPLES_DIR, DEBUG
from app.core.logger import logger

router = APIRouter()

# ==================== 延迟加载模块 ====================
# 使用共享资源管理，确保重量级模型只加载一次

from app.core.resources import get_whisper, get_hybrid_analyzer, get_rule_engine, get_llm_reporter

# 保留别名以兼容现有代码
get_whisper_model = get_whisper


# ==================== 音频预处理 ====================

def preprocess_audio(file_path: str) -> np.ndarray:
    """加载音频文件并转换为 Whisper 适用格式（16kHz 单声道 float32）"""
    audio_data, sample_rate = sf.read(file_path)

    # 转单声道
    if audio_data.ndim > 1:
        audio_data = audio_data.mean(axis=1)

    # 重采样到 16kHz
    if sample_rate != 16000:
        import math
        ratio = 16000 / sample_rate
        target_len = int(len(audio_data) * ratio)
        indices = np.linspace(0, len(audio_data) - 1, target_len)
        audio_data = np.interp(indices, np.arange(len(audio_data)), audio_data)

    return audio_data.astype(np.float32)


# ==================== API 路由 ====================

@router.get("/api/health", response_model=HealthResponse)
async def health():
    """健康检查 + RAG 状态"""
    try:
        analyzer = get_hybrid_analyzer()
        doc_count = analyzer.vector_store.document_count
    except Exception:
        doc_count = 0

    try:
        reporter = get_llm_reporter()
        llm_mode = reporter.mode
        if not reporter.available:
            llm_mode += " (unavailable)"
    except Exception:
        llm_mode = "error"

    return HealthResponse(
        status="ok",
        rag_documents=doc_count,
        llm_mode=llm_mode,
    )


@router.get("/api/index/stats", response_model=IndexStatsResponse)
async def index_stats():
    """获取知识库索引统计"""
    analyzer = get_hybrid_analyzer()
    stats = analyzer.vector_store.get_stats()
    return IndexStatsResponse(
        success=True,
        total_documents=stats.get("total_documents", 0),
        collection_name=stats.get("collection_name", ""),
    )


@router.post("/api/index/rebuild")
async def rebuild_index():
    """重建知识库索引"""
    analyzer = get_hybrid_analyzer()
    count = analyzer.vector_store.build_index(force=True)
    return {"success": True, "documents_indexed": count}


@router.get("/api/knowledge/doc")
async def get_knowledge_doc(source: str):
    """
    获取知识库文档的完整内容

    Args:
        source: 文档路径（相对于 knowledge/ 目录），如 "cases/case_01_impersonate_police.md"
    """
    from app.core.config import KNOWLEDGE_DIR
    # 统一路径分隔符
    source = source.replace("\\", "/")
    doc_path = KNOWLEDGE_DIR / source

    # 安全检查：防止路径穿越
    try:
        doc_path = doc_path.resolve()
        KNOWLEDGE_DIR.resolve()
        if not str(doc_path).startswith(str(KNOWLEDGE_DIR.resolve())):
            raise HTTPException(status_code=403, detail="Access denied")
    except Exception:
        raise HTTPException(status_code=403, detail="Access denied")

    if not doc_path.exists():
        raise HTTPException(status_code=404, detail="Document not found")

    content = doc_path.read_text(encoding="utf-8")
    return {
        "success": True,
        "source": source,
        "content": content,
    }


@router.post("/api/analyze-text", response_model=RiskAnalysisResult)
async def analyze_text(request: TextAnalysisRequest):
    """
    文本直传分析接口（含 RAG 增强）
    支持纯文本输入，跳过 ASR 直接进行规则+语义混合分析
    """
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="文本内容为空")

    analyzer = get_hybrid_analyzer()
    result = analyzer.analyze(text)

    # 尝试 LLM 报告
    llm_report = None
    try:
        reporter = get_llm_reporter()
        if reporter.available:
            report = reporter.generate_simple_report(text, result)
            llm_report = LLMReport(**report)
    except Exception as e:
        logger.warning(f"LLM report generation skipped: {e}")

    return _build_response(text, result, llm_report)


@router.post("/api/analyze-mode", response_model=RiskAnalysisResult)
async def analyze_with_mode(request: AnalysisModeRequest):
    """
    支持模式选择的文本分析

    - hybrid: 规则 + 语义混合（默认）
    - rule_only: 仅规则引擎
    - semantic_only: 仅语义检索
    """
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="文本内容为空")

    mode = request.mode

    if mode == "rule_only":
        engine = get_rule_engine()
        rule_result = engine.analyze(text)
        result = {
            "risk_score": rule_result["risk_score"],
            "risk_level": rule_result["risk_level"],
            "risk_color": rule_result["risk_color"],
            "risk_icon": rule_result["risk_icon"],
            "method": "rule_only",
            "rule_analysis": rule_result,
            "rule_score": rule_result["risk_score"],
            "semantic_analysis": {},
            "semantic_score": 0,
            "matched_cases": [],
            "matched_laws": [],
            "matched_guidelines": [],
            "detected_categories": rule_result.get("detected_categories", []),
            "keywords_found": rule_result.get("keywords_found", []),
            "critical_found": rule_result.get("critical_found", []),
            "suggestions": rule_result.get("suggestions", []),
            "summary": rule_result.get("summary", ""),
            "general_tips": rule_result.get("general_tips", []),
            "rag_context": "",
        }
    elif mode == "semantic_only":
        analyzer = get_hybrid_analyzer()
        from app.engine.rule_engine import RuleEngine
        empty_rule = RuleEngine().analyze("正常通话内容无风险")
        semantic = analyzer.semantic_retriever.retrieve(text)
        result = {
            "risk_score": semantic.get("semantic_risk_score", 0),
            "risk_level": "高风险" if semantic.get("semantic_risk_score", 0) >= 55 else (
                "中风险" if semantic.get("semantic_risk_score", 0) >= 25 else "低风险"),
            "risk_color": "#F44336" if semantic.get("semantic_risk_score", 0) >= 55 else (
                "#FF9800" if semantic.get("semantic_risk_score", 0) >= 25 else "#4CAF50"),
            "risk_icon": "danger" if semantic.get("semantic_risk_score", 0) >= 55 else (
                "warning" if semantic.get("semantic_risk_score", 0) >= 25 else "safe"),
            "method": "semantic_only",
            "rule_analysis": empty_rule,
            "rule_score": 0,
            "semantic_analysis": semantic,
            "semantic_score": semantic.get("semantic_risk_score", 0),
            "matched_cases": semantic.get("matched_cases", []),
            "matched_laws": semantic.get("matched_laws", []),
            "matched_guidelines": semantic.get("matched_guidelines", []),
            "detected_categories": [],
            "keywords_found": [],
            "critical_found": [],
            "suggestions": ["基于语义分析，该通话与已知诈骗案例存在相似性，建议保持警惕。"],
            "summary": f"语义分析评分: {semantic.get('semantic_risk_score', 0)}/100",
            "general_tips": [],
            "rag_context": analyzer.semantic_retriever.format_retrieved_context(semantic),
        }
    else:  # hybrid
        analyzer = get_hybrid_analyzer()
        result = analyzer.analyze(text)

    llm_report = None
    try:
        reporter = get_llm_reporter()
        if reporter.available:
            report = reporter.generate_simple_report(text, result)
            llm_report = LLMReport(**report)
    except Exception as e:
        logger.warning(f"LLM report skipped: {e}")

    return _build_response(text, result, llm_report)


@router.post("/api/analyze")
async def analyze_audio(
    audio: UploadFile = File(..., description="音频文件 (WAV/MP3/OGG/WebM/M4A)"),
    mode: str = Query("hybrid", description="分析模式"),
):
    """
    核心接口：上传音频 → ASR识别 → 风险分析（含RAG增强）

    Returns:
        RiskAnalysisResult（非 JSON 模式时以 RiskAnalysisResult schema 返回）
    """
    from fastapi import Query as FastQuery

    if not audio.filename:
        raise HTTPException(status_code=400, detail="文件名为空")

    suffix = os.path.splitext(audio.filename)[1] or ".wav"
    tmp_path = None

    try:
        # 保存临时文件
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            content = await audio.read()
            tmp.write(content)
            tmp_path = tmp.name

        # ASR 识别
        audio_data = preprocess_audio(tmp_path)
        model = get_whisper_model()
        asr_result = model.transcribe(audio_data, language="zh", fp16=False)
        text = asr_result["text"].strip()

        # 繁简转换
        try:
            from zhconv import convert as zh_convert
            text = zh_convert(text, "zh-cn")
        except ImportError:
            pass

        if not text:
            return _empty_result("未能从语音中识别到有效内容。")

        # 根据模式进行风险分析
        if mode == "rule_only":
            engine = get_rule_engine()
            result = engine.analyze(text)
            # 包装为 hybrid 兼容格式
            result = _wrap_rule_result(result)
        elif mode == "semantic_only":
            analyzer = get_hybrid_analyzer()
            semantic = analyzer.semantic_retriever.retrieve(text)
            result = _wrap_semantic_result(semantic)
        else:
            analyzer = get_hybrid_analyzer()
            result = analyzer.analyze(text)

        # LLM 报告
        llm_report = None
        try:
            reporter = get_llm_reporter()
            if reporter.available:
                report = reporter.generate_simple_report(text, result)
                llm_report = LLMReport(**report)
        except Exception as e:
            logger.warning(f"LLM report skipped: {e}")

        return _build_response(text, result, llm_report)

    except Exception as e:
        logger.error(f"Analysis failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"处理失败: {str(e)}")

    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


@router.get("/api/samples", response_model=SampleListResponse)
async def list_samples():
    """列出测试样本音频"""
    samples = []
    if os.path.exists(TEST_SAMPLES_DIR):
        name_map = {
            "sample1_high_risk.wav": "高风险：冒充公检法",
            "sample2_medium_risk.wav": "中风险：投资理财诈骗",
            "sample3_low_risk.wav": "低风险：正常家庭通话",
            "sample4_loan_fraud.wav": "贷款诈骗",
            "sample5_fake_customer_service.wav": "冒充客服诈骗",
            "sample6_task_scam.wav": "刷单返利诈骗",
            "sample7_threat_scam.wav": "威胁恐吓诈骗",
        }
        for f in sorted(os.listdir(TEST_SAMPLES_DIR)):
            if f.endswith((".wav", ".mp3", ".ogg", ".webm", ".m4a")):
                samples.append({
                    "filename": f,
                    "label": name_map.get(f, f),
                    "url": f"/samples/{f}",
                })

    return SampleListResponse(samples=samples)


@router.get("/samples/{filename}")
async def serve_sample(filename: str):
    """提供测试音频文件"""
    file_path = os.path.join(TEST_SAMPLES_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="样本不存在")
    return FileResponse(file_path)


@router.get("/api/simulate/{filename}")
async def simulate_sample(filename: str):
    """
    模拟实时分析：将测试音频分块逐段分析，通过 SSE 渐进推送结果

    前端使用 EventSource 接收，模拟实时通话分析效果
    """
    from fastapi.responses import StreamingResponse
    from app.api.simulate import simulate_live_analysis

    return StreamingResponse(
        simulate_live_analysis(filename),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ==================== 辅助函数 ====================

def _build_response(text: str, result: dict, llm_report: Optional[LLMReport] = None) -> RiskAnalysisResult:
    """构建统一响应格式"""
    # 转换匹配的文档
    def to_matched_docs(docs):
        return [
            MatchedDocument(
                content=d.get("content", ""),
                similarity=d.get("similarity", 0),
                title=d.get("metadata", {}).get("title", ""),
                category=d.get("metadata", {}).get("category", ""),
                source=d.get("metadata", {}).get("source", ""),
            )
            for d in (docs or [])
        ]

    # 确保所有字段存在
    return RiskAnalysisResult(
        success=True,
        text=text,
        risk_score=result.get("risk_score", 0),
        risk_level=result.get("risk_level", "无法判断"),
        risk_color=result.get("risk_color", "#9E9E9E"),
        risk_icon=result.get("risk_icon", "?"),
        method=result.get("method", "rule_only"),
        rule_score=result.get("rule_score", 0),
        detected_categories=[
            DetectedCategory(**c) for c in result.get("detected_categories", [])
        ],
        keywords_found=result.get("keywords_found", []),
        critical_found=result.get("critical_found", []),
        semantic_score=result.get("semantic_score", 0),
        matched_cases=to_matched_docs(result.get("matched_cases", [])),
        matched_laws=to_matched_docs(result.get("matched_laws", [])),
        matched_guidelines=to_matched_docs(result.get("matched_guidelines", [])),
        suggestions=result.get("suggestions", []),
        summary=result.get("summary", ""),
        general_tips=result.get("general_tips", []),
        llm_report=llm_report,
    )


def _empty_result(message: str) -> RiskAnalysisResult:
    return RiskAnalysisResult(
        success=True,
        text="",
        risk_level="无法判断",
        risk_color="#9E9E9E",
        risk_icon="?",
        suggestions=[message],
        summary=message,
    )


def _wrap_rule_result(rule_result: dict) -> dict:
    """将规则引擎结果包装为 hybrid 兼容格式"""
    return {
        "risk_score": rule_result.get("risk_score", 0),
        "risk_level": rule_result.get("risk_level", "无法判断"),
        "risk_color": rule_result.get("risk_color", "#9E9E9E"),
        "risk_icon": rule_result.get("risk_icon", "?"),
        "method": "rule_only",
        "rule_analysis": rule_result,
        "rule_score": rule_result.get("risk_score", 0),
        "semantic_analysis": {},
        "semantic_score": 0,
        "matched_cases": [],
        "matched_laws": [],
        "matched_guidelines": [],
        "detected_categories": rule_result.get("detected_categories", []),
        "keywords_found": rule_result.get("keywords_found", []),
        "critical_found": rule_result.get("critical_found", []),
        "suggestions": rule_result.get("suggestions", []),
        "summary": rule_result.get("summary", ""),
        "general_tips": rule_result.get("general_tips", []),
        "rag_context": "",
    }


def _wrap_semantic_result(semantic: dict) -> dict:
    """将语义搜索结果包装为 hybrid 兼容格式"""
    score = semantic.get("semantic_risk_score", 0)
    if score >= 55:
        level, color, icon = "高风险", "#F44336", "danger"
    elif score >= 25:
        level, color, icon = "中风险", "#FF9800", "warning"
    else:
        level, color, icon = "低风险", "#4CAF50", "safe"

    return {
        "risk_score": score,
        "risk_level": level,
        "risk_color": color,
        "risk_icon": icon,
        "method": "semantic_only",
        "rule_analysis": {},
        "rule_score": 0,
        "semantic_analysis": semantic,
        "semantic_score": score,
        "matched_cases": semantic.get("matched_cases", []),
        "matched_laws": semantic.get("matched_laws", []),
        "matched_guidelines": semantic.get("matched_guidelines", []),
        "detected_categories": [],
        "keywords_found": [],
        "critical_found": [],
        "suggestions": ["基于语义分析检查通话内容。"],
        "summary": f"语义分析评分: {score}/100",
        "general_tips": [],
        "rag_context": "",
    }
