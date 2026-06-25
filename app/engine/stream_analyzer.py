# -*- coding: utf-8 -*-
"""
实时流式分析引擎
VAD语音活动检测 + 会话上下文累积 + 逐句风险分析 + RAG语义检索

处理流程:
  音频流(PCM 16kHz) → VAD分句 → Whisper批量ASR → HybridAnalyzer → 累积风险 → WebSocket推送
"""

import time
import asyncio
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
from collections import deque

from app.core.config import (
    RULE_WEIGHT, SEMANTIC_WEIGHT, RETRIEVAL_TOP_K
)
from app.core.logger import logger

# 线程池用于执行同步的 Whisper ASR
_asr_executor = ThreadPoolExecutor(max_workers=1)

# ==================== 简单能量VAD ====================

class EnergyVAD:
    """
    基于能量的语音活动检测器
    - 计算短时能量，高于阈值判定为语音
    - 连续静音超过 max_silence 秒视为句子边界
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        frame_ms: int = 30,           # 帧长
        energy_threshold: float = 0.01,  # 能量阈值（归一化后）
        speech_start_frames: int = 3,    # 连续N帧有声音才开始
        max_silence_sec: float = 1.0,    # 静音超过N秒视为句子边界
        min_speech_sec: float = 0.3,     # 最短语音段
    ):
        self.sample_rate = sample_rate
        self.frame_size = int(sample_rate * frame_ms / 1000)
        self.energy_threshold = energy_threshold
        self.speech_start_frames = speech_start_frames
        self.max_silence_frames = int(max_silence_sec * 1000 / frame_ms)
        self.min_speech_frames = int(min_speech_sec * 1000 / frame_ms)

        # 状态
        self.buffer = np.array([], dtype=np.float32)
        self.speech_buffer = np.array([], dtype=np.float32)
        self.is_speaking = False
        self.silence_frames = 0
        self.speech_frames_active = 0
        self.consecutive_speech_frames = 0

    def add_samples(self, samples: np.ndarray) -> Optional[np.ndarray]:
        """
        输入音频采样，返回完整语音段（如果有的话）

        Args:
            samples: float32 numpy array, 16kHz

        Returns:
            完整语音段数组，或 None（还在收集中）
        """
        self.buffer = np.concatenate([self.buffer, samples])

        segments = []

        while len(self.buffer) >= self.frame_size:
            frame = self.buffer[:self.frame_size]
            self.buffer = self.buffer[self.frame_size:]

            energy = self._frame_energy(frame)

            if energy > self.energy_threshold:
                # 有声音
                self.speech_frames_active += 1
                self.silence_frames = 0
                self.consecutive_speech_frames += 1

                if self.consecutive_speech_frames >= self.speech_start_frames:
                    self.is_speaking = True

                if self.is_speaking:
                    self.speech_buffer = np.concatenate([self.speech_buffer, frame])

            else:
                # 静音
                self.consecutive_speech_frames = 0
                if self.is_speaking:
                    self.speech_buffer = np.concatenate([self.speech_buffer, frame])
                    self.silence_frames += 1

                    # 连续静音超过阈值 → 句子结束
                    if self.silence_frames >= self.max_silence_frames:
                        if self.speech_frames_active >= self.min_speech_frames:
                            segments.append(self.speech_buffer.copy())
                        self.speech_buffer = np.array([], dtype=np.float32)
                        self.is_speaking = False
                        self.speech_frames_active = 0
                        self.silence_frames = 0

            # 超长语音强制切分（30秒）
            if self.is_speaking and len(self.speech_buffer) > self.sample_rate * 30:
                segments.append(self.speech_buffer.copy())
                self.speech_buffer = np.array([], dtype=np.float32)
                self.is_speaking = False
                self.speech_frames_active = 0
                self.silence_frames = 0

        if segments:
            return segments[-1]  # 返回最新完成的句子
        return None

    def _frame_energy(self, frame: np.ndarray) -> float:
        """计算帧的归一化能量"""
        rms = np.sqrt(np.mean(frame ** 2) + 1e-10)
        return rms

    def flush(self) -> Optional[np.ndarray]:
        """刷新缓冲区，返回最后剩余的语音段"""
        if len(self.speech_buffer) > 0 and self.speech_frames_active >= self.min_speech_frames:
            result = self.speech_buffer.copy()
            self.speech_buffer = np.array([], dtype=np.float32)
            self.is_speaking = False
            return result
        return None

    def reset(self):
        """重置状态"""
        self.buffer = np.array([], dtype=np.float32)
        self.speech_buffer = np.array([], dtype=np.float32)
        self.is_speaking = False
        self.silence_frames = 0
        self.speech_frames_active = 0
        self.consecutive_speech_frames = 0


# ==================== 会话风险累积器 ====================

@dataclass
class UtteranceResult:
    """单句分析结果"""
    index: int                    # 第几句
    text: str                     # 识别的文本
    rule_score: int               # 规则评分
    semantic_score: int           # 语义评分
    utterance_risk: int           # 单句风险 (0-100)
    keywords: List[str]
    critical: List[str]
    matched_cases: List[Dict]
    timestamp: float              # 识别时间


@dataclass
class ConversationState:
    """会话累积状态"""
    utterances: List[UtteranceResult] = field(default_factory=list)
    all_keywords: List[str] = field(default_factory=list)
    all_critical: List[str] = field(default_factory=list)
    cumulative_score: float = 0.0
    risk_level: str = "低风险"
    alert_count: int = 0           # 告警触发次数


class ConversationContext:
    """
    会话上下文管理器
    - 累积每一句的分析结果
    - 衰减旧句子的影响（最近的话更重要）
    - 触发分级告警
    """

    def __init__(
        self,
        decay_factor: float = 0.85,    # 旧句子衰减因子
        alert_threshold: int = 55,     # 高风险告警
        warn_threshold: int = 35,      # 中风险预警
        max_history: int = 20,         # 最多保留最近N句
    ):
        self.decay_factor = decay_factor
        self.alert_threshold = alert_threshold
        self.warn_threshold = warn_threshold
        self.max_history = max_history

        self.state = ConversationState()
        self.alert_callbacks: List[Callable] = []

    def on_alert(self, callback: Callable):
        """注册告警回调"""
        self.alert_callbacks.append(callback)

    def add_utterance(self, result: UtteranceResult) -> Dict:
        """添加一句分析结果，返回状态更新"""
        self.state.utterances.append(result)
        self.state.all_keywords.extend(result.keywords)
        self.state.all_critical.extend(result.critical)

        # 限制历史
        if len(self.state.utterances) > self.max_history:
            self.state.utterances = self.state.utterances[-self.max_history:]

        # 累积评分（新句子权重高，旧句子衰减）
        total = 0.0
        n = len(self.state.utterances)
        for i, u in enumerate(self.state.utterances):
            age = n - 1 - i
            weight = self.decay_factor ** age
            total += u.utterance_risk * weight

        # 归一化
        weights_sum = sum(self.decay_factor ** i for i in range(n))
        self.state.cumulative_score = min(100, round(total / max(weights_sum, 0.001)))

        # 风险等级判定
        if self.state.cumulative_score >= self.alert_threshold:
            new_level = "高风险"
        elif self.state.cumulative_score >= self.warn_threshold:
            new_level = "中风险"
        else:
            new_level = "低风险"

        old_level = self.state.risk_level
        self.state.risk_level = new_level

        # 分级告警触发
        alert_info = {"triggered": False, "type": None, "message": ""}

        if new_level == "高风险" and old_level != "高风险":
            self.state.alert_count += 1
            alert_info = {
                "triggered": True,
                "type": "danger",
                "message": f"⚠️ 高风险告警！该通话已累计触发 {self.state.alert_count} 次高风险",
            }
            self._fire_alert(alert_info)

        elif new_level == "中风险" and old_level == "低风险":
            alert_info = {
                "triggered": True,
                "type": "warning",
                "message": "⚡ 风险上升！该通话已升级为中风险，请保持警惕",
            }
            self._fire_alert(alert_info)

        return {
            "cumulative_score": self.state.cumulative_score,
            "risk_level": self.state.risk_level,
            "utterance_count": len(self.state.utterances),
            "all_keywords": list(set(self.state.all_keywords))[-20:],
            "all_critical": list(set(self.state.all_critical)),
            "alert": alert_info,
            "trend": self._compute_trend(),
        }

    def _compute_trend(self) -> str:
        """计算风险变化趋势"""
        if len(self.state.utterances) < 2:
            return "stable"
        recent = [u.utterance_risk for u in self.state.utterances[-3:]]
        if len(recent) >= 2 and recent[-1] > recent[0] + 10:
            return "rising"
        elif len(recent) >= 2 and recent[-1] < recent[0] - 10:
            return "falling"
        return "stable"

    def _fire_alert(self, alert_info: Dict):
        """触发告警回调"""
        for cb in self.alert_callbacks:
            try:
                cb(alert_info)
            except Exception as e:
                logger.error(f"Alert callback failed: {e}")

    def reset(self):
        """重置会话"""
        self.state = ConversationState()

    def get_summary(self) -> Dict:
        """获取会话总结"""
        return {
            "total_utterances": len(self.state.utterances),
            "cumulative_score": self.state.cumulative_score,
            "risk_level": self.state.risk_level,
            "alert_count": self.state.alert_count,
            "all_keywords": list(set(self.state.all_keywords)),
            "all_critical": list(set(self.state.all_critical)),
            "utterances": [
                {"index": u.index, "text": u.text, "risk": u.utterance_risk}
                for u in self.state.utterances[-10:]
            ],
        }


# ==================== 流式分析协调器 ====================

class StreamAnalyzer:
    """
    流式分析协调器
    组合 VAD + Whisper ASR + HybridAnalyzer + ConversationContext

    使用方式:
        analyzer = StreamAnalyzer()
        # 注册推送回调
        analyzer.on_result(lambda msg: websocket.send_json(msg))
        # 喂入音频
        analyzer.feed(audio_chunk)
        # 通话结束
        summary = analyzer.finalize()
    """

    def __init__(self):
        self.vad = EnergyVAD()
        self.context = ConversationContext()

        # 延迟加载
        self._whisper = None
        self._hybrid = None
        self._utterance_index = 0

        self.result_callbacks: List[Callable] = []
        self.alert_callbacks: List[Callable] = []

    @property
    def whisper_model(self):
        if self._whisper is None:
            import whisper
            logger.info("Loading Whisper small model...")
            self._whisper = whisper.load_model("small")
            logger.info("Whisper model loaded")
        return self._whisper

    @property
    def hybrid_analyzer(self):
        if self._hybrid is None:
            from app.engine.hybrid_analyzer import HybridAnalyzer
            self._hybrid = HybridAnalyzer()
            if self._hybrid.vector_store.document_count == 0:
                self._hybrid.vector_store.build_index()
        return self._hybrid

    def on_result(self, callback: Callable):
        """注册结果回调（用于 WebSocket 推送）"""
        self.result_callbacks.append(callback)

    def on_alert(self, callback: Callable):
        """注册告警回调"""
        self.alert_callbacks.append(callback)
        self.context.on_alert(callback)

    def feed(self, audio_chunk: np.ndarray) -> Optional[Dict]:
        """
        喂入音频数据（PCM float32, 16kHz mono）—— 同步版本

        Returns:
            如果有完整的句子被识别，返回分析结果；否则返回 None
        """
        # VAD 分句
        speech_segment = self.vad.add_samples(audio_chunk)
        if speech_segment is None:
            return None

        return self._process_utterance(speech_segment)

    async def feed_async(self, audio_chunk: np.ndarray) -> Optional[Dict]:
        """
        喂入音频数据——异步版本（Whisper 在独立线程运行，不阻塞事件循环）
        """
        # 1. VAD 分句（同步，很快）
        speech_segment = self.vad.add_samples(audio_chunk)
        if speech_segment is None:
            # 推送 VAD 状态
            if self.vad.is_speaking:
                self._push({"type": "vad", "speaking": True})
            return None

        # 2. 先推送"处理中"状态
        self._utterance_index += 1
        idx = self._utterance_index
        self._push({"type": "processing", "index": idx, "status": "transcribing"})

        # 3. 异步执行 Whisper ASR + 风险分析（不阻塞事件循环）
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            _asr_executor,
            self._process_utterance,
            speech_segment,
        )

        return result

    def _process_utterance(self, audio: np.ndarray) -> Dict:
        """处理一个完整语音段"""
        self._utterance_index += 1
        start_time = time.time()

        # 1. Whisper ASR
        try:
            zh_convert = None
            try:
                from zhconv import convert as zh_convert
            except ImportError:
                pass

            asr_result = self.whisper_model.transcribe(
                audio, language="zh", fp16=False
            )
            text = asr_result["text"].strip()
            if zh_convert:
                text = zh_convert(text, "zh-cn")
        except Exception as e:
            logger.error(f"ASR failed: {e}")
            text = ""

        if not text or len(text) < 2:
            return {"type": "utterance", "index": self._utterance_index, "text": "", "skipped": True}

        # 2. 混合风险分析
        analysis = self.hybrid_analyzer.analyze(text)

        # 3. 单句风险评估
        rule_score = analysis.get("rule_score", 0)
        semantic_score = analysis.get("semantic_score", 0)
        utterance_risk = analysis.get("risk_score", 0)

        # 提取匹配文档信息（包含 source 路径供前端加载全文）
        matched_cases = []
        for c in analysis.get("matched_cases", [])[:2]:
            meta = c.get("metadata", {})
            matched_cases.append({
                "title": meta.get("title", c.get("title", "")),
                "similarity": c.get("similarity", 0),
                "source": meta.get("source", ""),
                "snippet": (c.get("content", "") or "")[:200],
            })

        matched_laws = []
        for l in analysis.get("matched_laws", [])[:2]:
            meta = l.get("metadata", {})
            matched_laws.append({
                "title": meta.get("title", l.get("title", "")),
                "similarity": l.get("similarity", 0),
                "source": meta.get("source", ""),
                "snippet": (l.get("content", "") or "")[:200],
            })

        matched_guides = []
        for g in analysis.get("matched_guidelines", [])[:2]:
            meta = g.get("metadata", {})
            matched_guides.append({
                "title": meta.get("title", g.get("title", "")),
                "similarity": g.get("similarity", 0),
                "source": meta.get("source", ""),
                "snippet": (g.get("content", "") or "")[:200],
            })

        utterance = UtteranceResult(
            index=self._utterance_index,
            text=text,
            rule_score=rule_score,
            semantic_score=semantic_score,
            utterance_risk=utterance_risk,
            keywords=analysis.get("keywords_found", []),
            critical=analysis.get("critical_found", []),
            matched_cases=matched_cases,
            timestamp=time.time(),
        )

        # 4. 累积状态更新
        context_update = self.context.add_utterance(utterance)

        # 5. 组装推送消息
        elapsed = round((time.time() - start_time) * 1000)
        message = {
            "type": "utterance",
            "index": self._utterance_index,
            "text": text,
            "utterance_risk": utterance_risk,
            "utterance_level": analysis.get("risk_level", "低风险"),
            "rule_score": rule_score,
            "semantic_score": semantic_score,
            "keywords": utterance.keywords,
            "critical": utterance.critical,
            "matched_cases": matched_cases,
            "matched_laws": matched_laws,
            "matched_guidelines": matched_guides,
            # 累积状态
            "cumulative_score": context_update["cumulative_score"],
            "cumulative_level": context_update["risk_level"],
            "alert": context_update["alert"],
            "trend": context_update["trend"],
            "utterance_count": context_update["utterance_count"],
            "elapsed_ms": elapsed,
        }

        # 推送结果
        self._push(message)

        logger.info(
            f"Utterance #{self._utterance_index}: \"{text[:50]}...\" "
            f"risk={utterance_risk}, cumulative={context_update['cumulative_score']}, "
            f"level={context_update['risk_level']}"
        )

        return message

    def _push(self, message: Dict):
        """推送给所有注册的回调"""
        for cb in self.result_callbacks:
            try:
                cb(message)
            except Exception as e:
                logger.error(f"Result callback failed: {e}")

    def finalize(self) -> Dict:
        """通话结束，返回完整摘要"""
        # 刷新 VAD 缓冲区
        remaining = self.vad.flush()
        if remaining is not None:
            self._process_utterance(remaining)

        summary = self.context.get_summary()

        # 生成最终报告
        final_message = {
            "type": "summary",
            **summary,
        }

        self._push(final_message)

        # 重置
        self.vad.reset()
        self.context.reset()
        self._utterance_index = 0

        return final_message

    def is_speaking(self) -> bool:
        """当前是否正在检测到语音"""
        return self.vad.is_speaking
