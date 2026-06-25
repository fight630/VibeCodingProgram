# -*- coding: utf-8 -*-
"""
模拟实时通话分析
将完整音频分块 → 逐段 ASR + 分析 → SSE 渐进推送结果
"""

import os
import json
import numpy as np
import soundfile as sf

from app.core.config import TEST_SAMPLES_DIR
from app.core.logger import logger


def _sse(data: dict) -> str:
    """格式化为 Server-Sent Events 消息"""
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def chunk_audio(file_path: str, chunk_sec: float = 4.0, overlap_sec: float = 1.0) -> list:
    """将音频文件切成多个重叠片段"""
    audio, sr = sf.read(file_path)

    if audio.ndim > 1:
        audio = audio.mean(axis=1)

    if sr != 16000:
        ratio = 16000 / sr
        target_len = int(len(audio) * ratio)
        indices = np.linspace(0, len(audio) - 1, target_len)
        audio = np.interp(indices, np.arange(len(audio)), audio)
        sr = 16000

    audio = audio.astype(np.float32)

    chunk_samples = int(chunk_sec * sr)
    overlap_samples = int(overlap_sec * sr)
    step = chunk_samples - overlap_samples

    chunks = []
    start = 0
    while start < len(audio):
        end = min(start + chunk_samples, len(audio))
        chunk = audio[start:end]
        if len(chunk) < chunk_samples:
            chunk = np.pad(chunk, (0, chunk_samples - len(chunk)))
        chunks.append((chunk, start / sr, end / sr))
        start += step
        if end >= len(audio):
            break

    return chunks


async def simulate_live_analysis(filename: str):
    """
    模拟实时分析：逐段 ASR+分析，通过 SSE 渐进推送
    """
    file_path = os.path.join(TEST_SAMPLES_DIR, filename)

    if not os.path.exists(file_path):
        yield _sse({"type": "error", "message": f"文件不存在: {filename}"})
        return

    logger.info(f"[Simulate] {filename}")

    from app.core.resources import get_whisper, get_hybrid_analyzer

    chunks = chunk_audio(file_path, chunk_sec=5.0, overlap_sec=1.5)
    total = len(chunks)
    logger.info(f"[Simulate] {total} chunks")

    # 复用全局模型实例，不重复加载
    model = get_whisper()
    analyzer = get_hybrid_analyzer()

    try:
        from zhconv import convert as zh_convert
    except ImportError:
        def zh_convert(t, _): return t

    yield _sse({"type": "start", "total_chunks": total, "filename": filename})

    all_text = ""
    cumulative = 0

    for i, (seg_audio, start_t, end_t) in enumerate(chunks):
        idx = i + 1

        yield _sse({"type": "progress", "chunk": idx, "total": total,
                     "time_range": f"{start_t:.1f}s-{end_t:.1f}s"})

        try:
            result = model.transcribe(seg_audio, language="zh", fp16=False)
            text = zh_convert(result["text"].strip(), "zh-cn")
        except Exception as e:
            logger.error(f"[Simulate] ASR error: {e}")
            continue

        if not text or len(text) < 2:
            continue

        # 提取增量
        new_text = text
        if all_text and len(text) > len(all_text):
            for j in range(min(len(all_text), 50), 0, -1):
                if text.startswith(all_text[-j:]):
                    new_text = text[j:]
                    break
        elif all_text and text in all_text:
            continue

        if len(new_text.strip()) < 2:
            continue

        all_text = text

        # 分析
        analysis = analyzer.analyze(text)
        score = analysis.get("risk_score", 0)
        cumulative = score if cumulative == 0 else int(cumulative * 0.6 + score * 0.4)

        yield _sse({
            "type": "utterance",
            "chunk": idx, "total": total,
            "time": f"{start_t:.1f}s-{end_t:.1f}s",
            "text": new_text,
            "risk_score": score,
            "cumulative_score": cumulative,
            "risk_level": analysis.get("risk_level", "低风险"),
            "risk_color": analysis.get("risk_color", "#4CAF50"),
            "keywords": analysis.get("keywords_found", []),
            "critical": analysis.get("critical_found", []),
            "matched_cases": _format_matches(analysis.get("matched_cases", [])),
            "matched_laws": _format_matches(analysis.get("matched_laws", [])),
            "matched_guidelines": _format_matches(analysis.get("matched_guidelines", [])),
            "summary": analysis.get("summary", ""),
        })

    yield _sse({"type": "done", "total_text": all_text, "final_score": cumulative})


def _format_matches(docs: list) -> list:
    """提取匹配文档的关键信息"""
    return [
        {
            "title": d.get("metadata", {}).get("title", ""),
            "similarity": d.get("similarity", 0),
            "source": d.get("metadata", {}).get("source", ""),
            "content": (d.get("content", "") or "")[:300],
        }
        for d in (docs or [])[:2]
    ]
