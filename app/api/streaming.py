# -*- coding: utf-8 -*-
"""
WebSocket 实时流式分析端点
接收浏览器 PCM 音频流（float32, 16kHz, mono），实时返回逐句分析结果
"""

import json
import asyncio
import numpy as np
from fastapi import WebSocket, WebSocketDisconnect

from app.core.logger import logger
from app.engine.stream_analyzer import StreamAnalyzer

# 全局流式分析器实例（所有连接共享 Whisper 模型）
_stream_analyzer = None


def get_stream_analyzer() -> StreamAnalyzer:
    global _stream_analyzer
    if _stream_analyzer is None:
        _stream_analyzer = StreamAnalyzer()
    return _stream_analyzer


async def handle_stream(ws: WebSocket):
    """
    WebSocket 实时分析处理

    协议:
      Client → Server:
        - 二进制: PCM float32, 16kHz mono 音频数据
        - JSON {"action": "stop"}   结束通话
        - JSON {"action": "reset"}  重置会话

      Server → Client (JSON):
        - {"type": "status", ...}    连接状态
        - {"type": "utterance", ...} 单句分析结果（含累积评分）
        - {"type": "summary", ...}   通话结束摘要
    """
    await ws.accept()
    analyzer = get_stream_analyzer()
    logger.info("[WS] Client connected")

    # 记录结果用于异步推送
    result_queue = asyncio.Queue()

    # 注册推送回调（将同步结果放入异步队列）
    def on_result(message: dict):
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.call_soon_threadsafe(result_queue.put_nowait, message)
        except Exception:
            pass

    analyzer.on_result(on_result)

    # 后台推送任务
    push_running = True

    async def push_worker():
        while push_running:
            try:
                msg = await asyncio.wait_for(result_queue.get(), timeout=0.2)
                await ws.send_json(msg)
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"[WS] Push error: {e}")
                break

    push_task = asyncio.create_task(push_worker())

    await ws.send_json({
        "type": "status",
        "message": "ready",
        "details": "流式分析引擎已就绪，请开始发送音频",
    })

    try:
        while True:
            data = await ws.receive()

            # 文本消息 → 控制指令
            if "text" in data:
                try:
                    command = json.loads(data["text"])
                    action = command.get("action", "")

                    if action == "stop":
                        logger.info("[WS] Client requested stop")
                        summary = analyzer.finalize()
                        await ws.send_json(summary)
                        await ws.send_json({
                            "type": "status",
                            "message": "done",
                        })
                        break

                    elif action == "reset":
                        logger.info("[WS] Client requested reset")
                        analyzer.context.reset()
                        analyzer.vad.reset()
                        await ws.send_json({
                            "type": "status",
                            "message": "reset",
                        })
                        continue

                except json.JSONDecodeError:
                    logger.warning(f"[WS] Invalid JSON text: {data.get('text', '')[:100]}")

            # 二进制消息 → PCM 音频数据
            elif "bytes" in data:
                raw_bytes = data["bytes"]

                if len(raw_bytes) < 4:
                    continue  # 太短，跳过

                try:
                    # float32, little-endian
                    audio_chunk = np.frombuffer(raw_bytes, dtype=np.float32)

                    if len(audio_chunk) == 0:
                        continue

                    # 裁剪异常值
                    audio_chunk = np.clip(audio_chunk, -1.0, 1.0)

                except Exception as e:
                    logger.error(f"[WS] Audio parse error: {e}")
                    continue

                # 异步喂入分析器（Whisper 在独立线程运行，不阻塞音频接收）
                await analyzer.feed_async(audio_chunk)

    except WebSocketDisconnect:
        logger.info("[WS] Client disconnected")

    except Exception as e:
        logger.error(f"[WS] Error: {e}", exc_info=True)

    finally:
        push_running = False
        push_task.cancel()
        try:
            summary = analyzer.finalize()
            await ws.send_json(summary)
        except Exception:
            pass
        logger.info("[WS] Connection closed")
