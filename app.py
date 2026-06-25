"""
反诈电话风险提示系统 - Flask后端
提供音频上传、Whisper ASR语音识别、风险分析接口
"""

import os
import tempfile
import numpy as np
import soundfile as sf
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from risk_analyzer import RiskAnalyzer

try:
    from zhconv import convert as zh_convert
except ImportError:
    def zh_convert(text, _):
        return text

app = Flask(__name__, static_folder="static", static_url_path="")
CORS(app)

# ---------- 延迟加载 Whisper 模型 ----------
_model = None


def get_model():
    """延迟加载 Whisper 模型（首次调用时自动下载 base 模型）"""
    global _model
    if _model is None:
        import whisper
        print("[Loading] Whisper small model (first time may download ~488MB)...")
        _model = whisper.load_model("small")
        print("[Ready] Whisper model loaded")
    return _model


# ---------- 风险分析器 ----------
analyzer = RiskAnalyzer()


# ============================================================
#  API 路由
# ============================================================

@app.route("/")
def index():
    """前端首页"""
    return send_from_directory("static", "index.html")


@app.route("/api/health", methods=["GET"])
def health():
    """健康检查"""
    return jsonify({"status": "ok", "service": "反诈电话风险提示系统"})


@app.route("/api/analyze", methods=["POST"])
def analyze_audio():
    """
    核心接口：上传音频 → ASR识别 → 风险分析

    Request: multipart/form-data, field: audio
    Response: {
        "success": true,
        "text": "识别的文本",
        "risk_analysis": { ... }
    }
    """
    if "audio" not in request.files:
        return jsonify({"success": False, "error": "未收到音频文件，请通过 audio 字段上传"}), 400

    audio_file = request.files["audio"]
    if audio_file.filename == "":
        return jsonify({"success": False, "error": "文件名为空"}), 400

    # 保存到临时文件
    suffix = os.path.splitext(audio_file.filename)[1] or ".wav"
    tmp_path = None

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            audio_file.save(tmp.name)
            tmp_path = tmp.name

        # Step 1: 用 soundfile 加载音频（无需 ffmpeg）
        audio_data, sample_rate = sf.read(tmp_path)

        # 转单声道
        if audio_data.ndim > 1:
            audio_data = audio_data.mean(axis=1)

        # 重采样到 16kHz（Whisper 最佳采样率）
        if sample_rate != 16000:
            import math
            ratio = 16000 / sample_rate
            target_len = int(len(audio_data) * ratio)
            indices = np.linspace(0, len(audio_data) - 1, target_len)
            audio_data = np.interp(indices, np.arange(len(audio_data)), audio_data)
            sample_rate = 16000

        audio_data = audio_data.astype(np.float32)

        # Step 2: Whisper ASR 语音识别
        model = get_model()
        result = model.transcribe(audio_data, language="zh", fp16=False)
        text = zh_convert(result["text"].strip(), "zh-cn")

        if not text:
            return jsonify({
                "success": True,
                "text": "",
                "risk_analysis": {
                    "risk_level": "无法判断",
                    "risk_score": 0,
                    "risk_color": "#9E9E9E",
                    "risk_icon": "❓",
                    "detected_categories": [],
                    "keywords_found": [],
                    "suggestions": ["未能从语音中识别到有效内容。"],
                    "summary": "语音内容无法识别，请确认音频质量并重试。",
                    "general_tips": analyzer.general_tips,
                }
            })

        # Step 2: 风险分析
        risk_result = analyzer.analyze(text)

        return jsonify({
            "success": True,
            "text": text,
            "risk_analysis": risk_result,
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": f"处理失败: {str(e)}"
        }), 500

    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


@app.route("/api/analyze-text", methods=["POST"])
def analyze_text():
    """
    文本直传接口：直接分析文本（用于调试或文本输入场景）

    Request: JSON { "text": "..." }
    """
    data = request.get_json(silent=True)
    if not data or "text" not in data:
        return jsonify({"success": False, "error": "请提供 text 字段"}), 400

    text = data["text"].strip()
    risk_result = analyzer.analyze(text)

    return jsonify({
        "success": True,
        "text": text,
        "risk_analysis": risk_result,
    })


@app.route("/api/samples", methods=["GET"])
def list_samples():
    """列出测试样本音频"""
    samples_dir = os.path.join(os.path.dirname(__file__), "test_samples")
    samples = []
    if os.path.exists(samples_dir):
        for f in sorted(os.listdir(samples_dir)):
            if f.endswith((".wav", ".mp3", ".ogg", ".webm", ".m4a")):
                # 友好名称
                name_map = {
                    "sample1_high_risk.wav": "高风险：冒充公检法",
                    "sample2_medium_risk.wav": "中风险：投资理财诈骗",
                    "sample3_low_risk.wav": "低风险：正常家庭通话",
                    "sample4_loan_fraud.wav": "贷款诈骗",
                    "sample5_fake_customer_service.wav": "冒充客服诈骗",
                    "sample6_task_scam.wav": "刷单返利诈骗",
                    "sample7_threat_scam.wav": "威胁恐吓诈骗",
                }
                samples.append({
                    "filename": f,
                    "label": name_map.get(f, f),
                    "url": f"/samples/{f}",
                })
    return jsonify({"success": True, "samples": samples})


@app.route("/samples/<path:filename>")
def serve_sample(filename):
    """提供测试音频文件"""
    samples_dir = os.path.join(os.path.dirname(__file__), "test_samples")
    return send_from_directory(samples_dir, filename)


# ============================================================
#  启动
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("[Anti-Fraud Voice Risk Analysis System]")
    print("=" * 60)
    print("Access: http://localhost:5000")
    print("API: POST /api/analyze      (upload audio)")
    print("API: POST /api/analyze-text (analyze text)")
    print("API: GET  /api/samples      (list samples)")
    print("=" * 60)
    app.run(debug=True, host="0.0.0.0", port=5000)
