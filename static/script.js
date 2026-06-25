/**
 * 反诈电话风险提示系统 (RAG增强版) - 前端交互逻辑
 */

// ==================== 全局状态 ====================
let mediaRecorder = null;
let audioChunks = [];
let recordStartTime = null;
let recordTimerInterval = null;
let recordedBlob = null;

// 实时守护状态（AudioContext PCM → WAV 编码 → HTTP 上传）
let liveTimerInterval = null;
let liveRunning = false;
let liveKwSet = new Set();
let liveCaseSet = new Set();
let liveLastText = "";       // 上一轮识别的完整文本（用于增量显示）
let liveUtteranceIdx = 0;
let liveCumulativeScore = 0;

// ==================== DOM 引用 ====================
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// ==================== 初始化 ====================
document.addEventListener("DOMContentLoaded", () => {
    initTabs();
    initUpload();
    initRecord();
    initTextInput();
    initLiveMode();
    loadSamples();
    initAlertDismiss();
});

// ==================== Tab 切换 ====================
function initTabs() {
    const tabBtns = $$(".tab-btn");
    const panels = $$(".tab-panel");

    tabBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            const target = btn.dataset.tab;
            tabBtns.forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            panels.forEach((p) => p.classList.remove("active"));
            const panel = $(`#panel-${target}`);
            if (panel) panel.classList.add("active");
        });
    });
}

// ==================== 步骤指示器 ====================
function setStep(stepNum) {
    const steps = $$(".step");
    const lines = $$(".step-line");
    steps.forEach((s) => {
        s.classList.remove("active", "done");
        const n = parseInt(s.dataset.step);
        if (n < stepNum) s.classList.add("done");
        if (n === stepNum) s.classList.add("active");
    });
    lines.forEach((l, i) => {
        if (i < stepNum - 1) l.classList.add("done");
        else l.classList.remove("done");
    });
}

// ==================== 状态显示 ====================
function showStatus(text) {
    $("#statusSection").style.display = "block";
    $("#statusText").textContent = text;
    $("#spinner").style.display = "inline-block";
}

function hideStatus() {
    $("#statusSection").style.display = "none";
}

// ==================== 图标映射 ====================
const ICON_MAP = {
    safe: "✅", danger: "🔴", warning: "🟡", low: "🟢", "?": "❓",
    gov: "🏛️", invest: "💰", loan: "🏦", task: "📱", service: "📞",
    romance: "💔", threat: "🚨", privacy: "🔒",
};
const LEVEL_EMOJI = { "高风险": "🔴", "中风险": "🟡", "低风险": "🟢", "无法判断": "❓" };

// ==================== 结果展示 ====================
function showResults(data) {
    const section = $("#resultsSection");
    section.style.display = "block";
    section.scrollIntoView({ behavior: "smooth", block: "start" });

    const text = data.text || "";
    const risk = data.risk_analysis || data;

    $("#asrText").textContent = text || "（未识别到语音内容）";

    const levelEmoji = LEVEL_EMOJI[risk.risk_level] || "❓";
    $("#riskIcon").textContent = levelEmoji;
    $("#riskLevelText").textContent = levelEmoji + " " + risk.risk_level;
    const badge = $("#riskBadge");
    badge.style.background = risk.risk_color + "22";
    badge.style.color = risk.risk_color;
    badge.style.border = `2px solid ${risk.risk_color}`;

    showMethodBadge(risk);

    const bar = $("#scoreBar");
    setTimeout(() => {
        bar.style.width = risk.risk_score + "%";
        bar.style.background = risk.risk_color;
    }, 100);
    $("#scoreValue").textContent = risk.risk_score;
    if (risk.method === "hybrid") {
        $("#scoreValue").textContent =
            `${risk.risk_score} (规则${risk.rule_score || 0}+语义${risk.semantic_score || 0})`;
    }

    const summaryBox = $("#summaryBox");
    let summaryBg = "#f5f5f5";
    if (risk.risk_score >= 60) summaryBg = "#ffebee";
    else if (risk.risk_score >= 30) summaryBg = "#fff3e0";
    else if (risk.risk_score > 0) summaryBg = "#fffde7";
    else summaryBg = "#e8f5e9";
    summaryBox.style.background = summaryBg;
    summaryBox.textContent = risk.summary;

    const catList = $("#categoriesList");
    if (risk.detected_categories && risk.detected_categories.length > 0) {
        catList.innerHTML = risk.detected_categories
            .map((c) => `<span class="category-tag" style="background:${risk.risk_color}15;color:${risk.risk_color};border:1px solid ${risk.risk_color}40">
              ${ICON_MAP[c.icon] || "⚠️"} ${c.name} <small>(${c.count}个关键词)</small>
            </span>`).join("");
        $("#categoriesSection").style.display = "block";
    } else {
        catList.innerHTML = '<span style="color:#888">未检测到风险类别</span>';
        $("#categoriesSection").style.display = "block";
    }

    const kwList = $("#keywordsList");
    if (risk.keywords_found && risk.keywords_found.length > 0) {
        kwList.innerHTML = risk.keywords_found
            .map((k) => `<span class="keyword-tag">${k}</span>`).join("");
        $("#keywordsSection").style.display = "block";
    } else {
        $("#keywordsSection").style.display = "none";
    }

    const critical = risk.critical_phrases_found || risk.critical_found || [];
    if (critical.length > 0) {
        kwList.innerHTML +=
            '<div style="margin-top:8px"><strong style="color:#d32f2f">🚨 高危短语：</strong>' +
            critical.map((p) => `<span class="keyword-tag" style="background:#ffebee;color:#c62828;border-color:#ef9a9a">⚠️ ${p}</span>`).join("") +
            "</div>";
        $("#keywordsSection").style.display = "block";
    }

    showRagMatches(risk);
    showLLMReport(risk);

    const sugList = $("#suggestionsList");
    if (risk.suggestions && risk.suggestions.length > 0) {
        sugList.innerHTML = risk.suggestions
            .map((s) => `<div class="suggestion-item">${s}</div>`).join("");
        $("#suggestionsSection").style.display = "block";
    } else {
        $("#suggestionsSection").style.display = "none";
    }

    $("#generalTips").innerHTML = (risk.general_tips || [])
        .map((t) => `<li>${t}</li>`).join("");
}

// ==================== 分析方法标识 ====================
function showMethodBadge(risk) {
    const badge = $("#methodBadge");
    if (!risk.method || risk.method === "rule_only") {
        badge.style.display = "none";
        return;
    }
    const methodLabels = {
        hybrid: { text: "🧬 混合分析 (规则引擎 + RAG语义检索)", color: "#7C4DFF" },
        semantic_only: { text: "🔍 纯语义分析 (ChromaDB向量检索)", color: "#00BCD4" },
        rule_only: { text: "📋 纯规则引擎", color: "#607D8B" },
    };
    const info = methodLabels[risk.method] || methodLabels.rule_only;
    badge.style.display = "block";
    badge.innerHTML = `<span style="background:${info.color}15;color:${info.color};border:1px solid ${info.color}40;padding:4px 12px;border-radius:20px;font-size:13px;font-weight:600">${info.text}</span>`;
}

// ==================== RAG 语义匹配展示 ====================
function showRagMatches(risk) {
    const cases = risk.matched_cases || [];
    const laws = risk.matched_laws || [];
    const guides = risk.matched_guidelines || [];
    const total = cases.length + laws.length + guides.length;
    if (total === 0) { $("#ragSection").style.display = "none"; return; }
    $("#ragSection").style.display = "block";
    let html = "";

    if (cases.length > 0) {
        html += '<div class="rag-category"><strong>📋 相似案例</strong>';
        cases.forEach((c, i) => {
            const sim = c.similarity ? `相似度: ${(c.similarity * 100).toFixed(0)}%` : "";
            const title = c.title || `案例 ${i+1}`;
            const source = c.source || "";
            html += `<div class="rag-item case-item">
                <div class="rag-item-header">📎 ${title} <span class="rag-sim">${sim}</span></div>
                <div class="rag-item-content">${(c.content||"").substring(0,200)}...</div>
                <button class="match-expand-btn rag-expand-btn" data-source="${source}" data-title="${title}" style="margin-top:6px">查看详情 →</button>
            </div>`;
        });
        html += "</div>";
    }
    if (laws.length > 0) {
        html += '<div class="rag-category"><strong>⚖️ 相关法条</strong>';
        laws.forEach((l, i) => {
            const source = l.source || "";
            const title = l.title || `法条 ${i+1}`;
            html += `<div class="rag-item law-item">
                <div class="rag-item-header">📜 ${title}</div>
                <div class="rag-item-content">${(l.content||"").substring(0,200)}...</div>
                <button class="match-expand-btn rag-expand-btn" data-source="${source}" data-title="${title}" style="margin-top:6px">查看全文 →</button>
            </div>`;
        });
        html += "</div>";
    }
    if (guides.length > 0) {
        html += '<div class="rag-category"><strong>📖 防诈指南</strong>';
        guides.forEach((g, i) => {
            const source = g.source || "";
            const title = g.title || `指南 ${i+1}`;
            html += `<div class="rag-item guide-item">
                <div class="rag-item-header">💡 ${title}</div>
                <div class="rag-item-content">${(g.content||"").substring(0,200)}...</div>
                <button class="match-expand-btn rag-expand-btn" data-source="${source}" data-title="${title}" style="margin-top:6px">查看全文 →</button>
            </div>`;
        });
        html += "</div>";
    }
    $("#ragMatches").innerHTML = html;
    setTimeout(() => {
        $$(".rag-expand-btn").forEach(btn => {
            btn.addEventListener("click", () => {
                loadKnowledgeDetail(btn.dataset.source, btn.dataset.title);
            });
        });
    }, 50);
}

// ==================== LLM 报告展示 ====================
function showLLMReport(risk) {
    const report = risk.llm_report;
    if (!report) { $("#llmReportSection").style.display = "none"; return; }
    $("#llmReportSection").style.display = "block";
    let html = "";
    const typeLabel = report.report_type === "llm_enhanced"
        ? `<span style="color:#7C4DFF">✨ ${report.model} AI增强报告</span>`
        : `<span style="color:#888">📋 规则引擎基础报告</span>`;
    html += `<div class="llm-meta">${typeLabel}</div>`;
    if (report.risk_judgment) html += `<div class="llm-judgment"><strong>综合研判：</strong>${report.risk_judgment}</div>`;
    if (report.evidence_chain && report.evidence_chain.length > 0) {
        html += '<div class="llm-section"><strong>🔗 证据链</strong><ul>';
        report.evidence_chain.forEach(e => { html += `<li>${e}</li>`; });
        html += '</ul></div>';
    }
    if (report.similar_case_reference) html += `<div class="llm-section"><strong>📋 案例参考</strong><p>${report.similar_case_reference}</p></div>`;
    if (report.legal_basis) html += `<div class="llm-section"><strong>⚖️ 法律依据</strong><p>${report.legal_basis}</p></div>`;
    if (report.advice_steps && report.advice_steps.length > 0) {
        html += '<div class="llm-section"><strong>🛡️ 处置建议</strong><ol>';
        report.advice_steps.forEach(s => { html += `<li>${s}</li>`; });
        html += '</ol></div>';
    }
    if (report.risk_level_confirmation) html += `<div class="llm-confirmation"><strong>AI确认风险等级：</strong>${report.risk_level_confirmation}</div>`;
    $("#llmReportContent").innerHTML = html;
}

// ==================== 上传功能 ====================
function initUpload() {
    const zone = $("#uploadZone");
    const input = $("#fileInput");
    const selectBtn = $("#selectFileBtn");
    const uploadBtn = $("#uploadBtn");
    const fileInfo = $("#fileInfo");
    const fileName = $("#fileName");

    zone.addEventListener("click", () => input.click());
    selectBtn.addEventListener("click", (e) => { e.stopPropagation(); input.click(); });

    input.addEventListener("change", () => {
        if (input.files.length > 0) {
            const f = input.files[0];
            fileName.textContent = `📎 ${f.name} (${formatSize(f.size)})`;
            fileInfo.style.display = "flex";
        }
    });

    zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("drag-over"); });
    zone.addEventListener("dragleave", () => zone.classList.remove("drag-over"));
    zone.addEventListener("drop", (e) => {
        e.preventDefault();
        zone.classList.remove("drag-over");
        if (e.dataTransfer.files.length > 0) {
            input.files = e.dataTransfer.files;
            const f = e.dataTransfer.files[0];
            fileName.textContent = `📎 ${f.name} (${formatSize(f.size)})`;
            fileInfo.style.display = "flex";
        }
    });

    uploadBtn.addEventListener("click", () => {
        const file = input.files[0];
        if (!file) return;
        uploadAndAnalyze(file);
    });
}

function formatSize(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

async function uploadAndAnalyze(file) {
    setStep(2);
    showStatus("正在进行语音识别(ASR)...");
    const formData = new FormData();
    formData.append("audio", file);
    try {
        setStep(2);
        $("#statusText").textContent = "🔊 正在进行语音识别...";
        const resp = await fetch("/api/analyze", { method: "POST", body: formData });
        const data = await resp.json();
        hideStatus();
        if (!data.success) { alert("分析失败: " + (data.error || "未知错误")); return; }
        setStep(3);
        await sleep(400);
        setStep(4);
        showResults(data);
    } catch (err) { hideStatus(); alert("请求失败: " + err.message); }
}

// ==================== 录制功能 ====================
function initRecord() {
    const btn = $("#recordBtn");
    const status = $("#recordStatus");
    const timer = $("#recordTimer");
    const preview = $("#recordPreview");
    btn.addEventListener("click", async () => {
        if (mediaRecorder && mediaRecorder.state === "recording") { stopRecording(); return; }
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                audio: { sampleRate: 16000, channelCount: 1, echoCancellation: true, noiseSuppression: true },
            });
            audioChunks = [];
            const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
            mediaRecorder = new MediaRecorder(stream, { mimeType });
            mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) audioChunks.push(e.data); };
            mediaRecorder.onstop = () => {
                stream.getTracks().forEach((t) => t.stop());
                recordedBlob = new Blob(audioChunks, { type: mimeType });
                preview.src = URL.createObjectURL(recordedBlob);
                preview.style.display = "block";
                status.textContent = "录制完成，点击下方按钮分析";
                btn.classList.remove("recording");
                btn.querySelector(".record-icon").textContent = "🎙️";
                if (recordedBlob.size > 1000) {
                    const file = new File([recordedBlob], "recording.webm", { type: mimeType });
                    uploadAndAnalyze(file);
                }
            };
            mediaRecorder.start();
            recordStartTime = Date.now();
            btn.classList.add("recording");
            btn.querySelector(".record-icon").textContent = "⏹️";
            status.textContent = "正在录制中... 点击停止";
            updateTimer();
            recordTimerInterval = setInterval(updateTimer, 200);
        } catch (err) { alert("无法访问麦克风: " + err.message); }
    });
}

function stopRecording() {
    if (mediaRecorder && mediaRecorder.state === "recording") {
        mediaRecorder.stop();
        clearInterval(recordTimerInterval);
    }
}

function updateTimer() {
    if (!recordStartTime) return;
    const elapsed = Math.floor((Date.now() - recordStartTime) / 1000);
    const mins = String(Math.floor(elapsed / 60)).padStart(2, "0");
    const secs = String(elapsed % 60).padStart(2, "0");
    $("#recordTimer").textContent = `${mins}:${secs}`;
}

// ==================== 文本输入 ====================
let currentMode = "hybrid";
function initTextInput() {
    $$("input[name='mode']").forEach(radio => {
        radio.addEventListener("change", () => { currentMode = radio.value; });
    });
    $("#analyzeTextBtn").addEventListener("click", async () => {
        const text = $("#textInput").value.trim();
        if (!text) { alert("请输入文本内容"); return; }
        setStep(3);
        showStatus("正在进行风险分析...");
        const modeLabels = { hybrid: "规则+语义混合分析", rule_only: "纯规则引擎分析", semantic_only: "纯语义检索分析" };
        $("#statusText").textContent = `🔍 正在进行${modeLabels[currentMode] || "风险分析"}...`;
        try {
            const resp = await fetch("/api/analyze-mode", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text, mode: currentMode }),
            });
            const data = await resp.json();
            hideStatus();
            await sleep(300);
            setStep(4);
            showResults(data);
        } catch (err) { hideStatus(); alert("请求失败: " + err.message); }
    });
}

// ==================== 测试样本 ====================
async function loadSamples() {
    const list = $("#sampleList");
    try {
        const resp = await fetch("/api/samples");
        const data = await resp.json();
        if (!data.success || data.samples.length === 0) {
            list.innerHTML = '<p style="color:#888">暂无测试样本。</p>';
            return;
        }
        list.innerHTML = data.samples
            .map((s) => `
                <div class="sample-row">
                    <button class="sample-btn" data-url="${s.url}" data-label="${s.label}" data-filename="${s.filename}">
                        <span>🔊</span> ${s.label}
                    </button>
                    <button class="sample-sim-btn" data-filename="${s.filename}" data-label="${s.label}">
                        ▶ 模拟实时
                    </button>
                </div>`).join("");

        // 常规分析按钮
        $$(".sample-btn").forEach((btn) => {
            btn.addEventListener("click", async () => {
                const url = btn.dataset.url;
                const label = btn.dataset.label;
                btn.textContent = "⏳ 加载中...";
                btn.disabled = true;
                try {
                    const resp = await fetch(url);
                    const blob = await resp.blob();
                    const file = new File([blob], url.split("/").pop(), { type: blob.type || "audio/wav" });
                    btn.textContent = `🔊 ${label}`;
                    btn.disabled = false;
                    uploadAndAnalyze(file);
                } catch (err) {
                    btn.textContent = `🔊 ${label}`;
                    btn.disabled = false;
                    alert("加载样本失败: " + err.message);
                }
            });
        });

        // 模拟实时分析按钮
        $$(".sample-sim-btn").forEach((btn) => {
            btn.addEventListener("click", () => {
                const filename = btn.dataset.filename;
                const label = btn.dataset.label;
                startSimulatedLive(filename, label);
            });
        });
    } catch (err) { list.innerHTML = '<p style="color:#888">无法加载样本列表</p>'; }
}

function startSimulatedLive(filename, label) {
    // 切换到实时守护 Tab
    $$(".tab-btn").forEach(b => b.classList.remove("active"));
    const liveTab = document.querySelector(".live-tab");
    if (liveTab) liveTab.classList.add("active");
    $$(".tab-panel").forEach(p => p.classList.remove("active"));
    const livePanel = $("#panel-live");
    if (livePanel) livePanel.classList.add("active");
    livePanel.scrollIntoView({ behavior: "smooth" });

    // 重置 UI
    resetLiveUI();
    updateLiveStatus("connected", `模拟分析: ${label}`);
    $("#liveStartBtn").style.display = "none";

    // 添加停止按钮
    let simRunning = true;
    const stopBtn = document.createElement("button");
    stopBtn.className = "live-start-btn";
    stopBtn.style.cssText = "background:#888;margin:0 auto;display:block;";
    stopBtn.innerHTML = '<span>⏹️ 停止模拟</span>';
    stopBtn.onclick = () => { simRunning = false; };
    const controls = document.querySelector(".live-controls");
    controls.appendChild(stopBtn);

    // 连接到 SSE 端点
    const evtSource = new EventSource(`/api/simulate/${encodeURIComponent(filename)}`);
    let utteranceIdx = 0;

    evtSource.onmessage = (event) => {
        if (!simRunning) {
            evtSource.close();
            cleanupSimulation(stopBtn);
            return;
        }

        try {
            const msg = JSON.parse(event.data);

            if (msg.type === "start") {
                updateLiveStatus("listening", `模拟中: ${label} (${msg.total_chunks}段)`);
            }
            else if (msg.type === "progress") {
                updateLiveStatus("listening", `🔊 识别中... ${msg.chunk}/${msg.total} (${msg.time_range})`);
            }
            else if (msg.type === "utterance") {
                utteranceIdx++;
                // 添加句子
                addSimulatedUtterance(utteranceIdx, msg);
                // 更新关键词
                updateLiveKeywords(msg.keywords || []);
                updateLiveKeywords(msg.critical || []);
                // 更新匹配
                updateLiveMatches(msg.matched_cases || [], "case");
                updateLiveMatches(msg.matched_laws || [], "law");
                updateLiveMatches(msg.matched_guidelines || [], "guide");
                // 更新仪表
                updateLiveMeter(msg.cumulative_score, msg.risk_level);
                // 状态
                if (msg.risk_level === "高风险") {
                    updateLiveStatus("danger", `🚨 高风险！评分${msg.cumulative_score}`);
                } else if (msg.risk_level === "中风险") {
                    updateLiveStatus("listening", `⚡ 中风险 | 评分${msg.cumulative_score}`);
                } else {
                    updateLiveStatus("listening", `识别中... ${msg.chunk}/${msg.total}`);
                }
            }
            else if (msg.type === "done") {
                updateLiveStatus("", `✅ 模拟完成 | 最终评分: ${msg.final_score}`);
                evtSource.close();
                cleanupSimulation(stopBtn);
            }
            else if (msg.type === "error") {
                updateLiveStatus("", `❌ ${msg.message}`);
                evtSource.close();
                cleanupSimulation(stopBtn);
            }
        } catch (e) {
            console.error("[Simulate] Parse error:", e);
        }
    };

    evtSource.onerror = (err) => {
        console.error("[Simulate] SSE error:", err);
        updateLiveStatus("", "❌ 连接中断");
        cleanupSimulation(stopBtn);
    };
}

function addSimulatedUtterance(idx, msg) {
    const container = $("#liveTranscript");
    const placeholder = container.querySelector(".live-placeholder");
    if (placeholder) placeholder.remove();

    const riskClass = msg.risk_level === "高风险" ? "risk-high" :
        msg.risk_level === "中风险" ? "risk-medium" : "risk-low";

    const el = document.createElement("div");
    el.className = `live-utterance ${riskClass}`;
    el.innerHTML = `
        <span class="utterance-index">#${idx}</span>
        <span class="utterance-time">${msg.time}</span>
        <span class="utterance-risk-badge" style="background:${msg.risk_level === '高风险' ? '#ffebee' : msg.risk_level === '中风险' ? '#fff3e0' : '#e8f5e9'};color:${msg.risk_level === '高风险' ? '#c62828' : msg.risk_level === '中风险' ? '#e65100' : '#2e7d32'}">
            ${msg.risk_score}分
        </span>
        ${msg.text}
    `;
    container.appendChild(el);
    container.scrollTop = container.scrollHeight;
}

function cleanupSimulation(stopBtn) {
    if (stopBtn && stopBtn.parentNode) stopBtn.remove();
    $("#liveStartBtn").style.display = "";
}

// ================================================================
//  实时守护（WAV 编码版：AudioContext 采集 → PCM → WAV → HTTP POST）
// ================================================================

let liveAudioCtx = null;
let liveScriptProcessor = null;
let liveMicStream = null;
let liveSendInterval = null;
let livePcmBuffer = [];

function initLiveMode() {
    const startBtn = $("#liveStartBtn");
    if (!startBtn) {
        console.error("[Live] Button #liveStartBtn not found!");
        return;
    }
    console.log("[Live] Button found, binding click handler");
    startBtn.addEventListener("click", () => {
        console.log("[Live] Button clicked, liveRunning=", liveRunning);
        if (liveRunning) { stopLiveMode(); } else { startLiveMode(); }
    });

    // 暴露到 window 方便调试
    window.startLive = startLiveMode;
    window.stopLive = stopLiveMode;
}

function initAlertDismiss() {
    $("#alertDismiss").addEventListener("click", () => {
        $("#alertOverlay").style.display = "none";
    });
}

// ==== WAV 编码工具 ====
function encodeWav(samples, sampleRate) {
    // samples: Float32Array, mono, -1.0 ~ 1.0
    // 转为 16-bit PCM
    const numSamples = samples.length;
    const buffer = new ArrayBuffer(44 + numSamples * 2);
    const view = new DataView(buffer);
    const writeStr = (offset, str) => {
        for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
    };
    // RIFF header
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + numSamples * 2, true);
    writeStr(8, "WAVE");
    // fmt chunk
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);       // chunk size
    view.setUint16(20, 1, true);        // PCM format
    view.setUint16(22, 1, true);        // mono
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true); // byte rate
    view.setUint16(32, 2, true);        // block align
    view.setUint16(34, 16, true);       // bits per sample
    // data chunk
    writeStr(36, "data");
    view.setUint32(40, numSamples * 2, true);
    // PCM samples
    for (let i = 0; i < numSamples; i++) {
        let s = Math.max(-1, Math.min(1, samples[i]));
        s = s < 0 ? s * 0x8000 : s * 0x7FFF;
        view.setInt16(44 + i * 2, s, true);
    }
    return new Blob([buffer], { type: "audio/wav" });
}

async function startLiveMode() {
    const startBtn = $("#liveStartBtn");
    console.log("[Live] startLiveMode called, checking mediaDevices...");

    // 检查浏览器支持
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        alert("您的浏览器不支持麦克风访问。请使用 Chrome 或 Edge 浏览器，并通过 http://localhost:5000 访问。");
        return;
    }

    try {
        // 1. 获取麦克风（最简单的参数，确保兼容性）
        console.log("[Live] Requesting microphone...");
        liveMicStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        console.log("[Live] Mic access granted, tracks:", liveMicStream.getAudioTracks().length);

        // 2. AudioContext → ScriptProcessor 采集 PCM
        liveAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
        if (liveAudioCtx.state === "suspended") await liveAudioCtx.resume();
        const actualRate = liveAudioCtx.sampleRate;
        const source = liveAudioCtx.createMediaStreamSource(liveMicStream);
        liveScriptProcessor = liveAudioCtx.createScriptProcessor(8192, 1, 1);

        const targetRate = 16000;
        const ratio = actualRate / targetRate;

        source.connect(liveScriptProcessor);
        liveScriptProcessor.connect(liveAudioCtx.destination);

        livePcmBuffer = [];

        liveScriptProcessor.onaudioprocess = (e) => {
            if (!liveRunning) return;
            const input = e.inputBuffer.getChannelData(0);
            // 下采样到 16kHz
            for (let i = 0; i < input.length; i += ratio) {
                const idx = Math.floor(i);
                const frac = i - idx;
                const next = Math.min(idx + 1, input.length - 1);
                livePcmBuffer.push(input[idx] * (1 - frac) + input[next] * frac);
            }
        };

        console.log("[Live] AudioContext started, actualRate=" + actualRate);

        // 3. 定时发送（每 4 秒发送累积的 PCM 数据 → 编码为 WAV → HTTP POST）
        liveSendInterval = setInterval(() => {
            if (!liveRunning || livePcmBuffer.length < targetRate * 1) return; // 至少 1 秒

            const samples = new Float32Array(livePcmBuffer);
            const wavBlob = encodeWav(samples, targetRate);
            livePcmBuffer = []; // 清空缓冲

            const file = new File([wavBlob], `live_${Date.now()}.wav`, { type: "audio/wav" });
            processLiveChunkFile(file);
        }, 4000);

        // 4. UI 状态
        liveRunning = true;
        liveKwSet.clear();
        liveCaseSet.clear();
        liveLastText = "";
        liveUtteranceIdx = 0;
        liveCumulativeScore = 0;

        startBtn.classList.add("running");
        startBtn.querySelector(".live-btn-text").textContent = "停止守护";
        startBtn.querySelector(".live-btn-icon").textContent = "⏹️";
        updateLiveStatus("listening", "实时监听中（每4秒自动分析）...");
        resetLiveUI();

    } catch (err) {
        console.error("[Live] Start failed:", err);
        alert("启动失败: " + (err.message || "未知错误") + "\n请确保已授予麦克风权限");
        updateLiveStatus("", "启动失败");
    }
}

async function processLiveChunkFile(file) {
    if (!liveRunning) return;
    if (file.size < 1000) return;

    updateLiveStatus("listening", "🔊 正在识别语音...");

    try {
        const formData = new FormData();
        formData.append("audio", file);
        const resp = await fetch("/api/analyze", { method: "POST", body: formData });
        const data = await resp.json();

        if (!data.success || !data.text) {
            updateLiveStatus("listening", "实时监听中...");
            return;
        }

        const text = data.text;
        const risk = data.risk_analysis || data;

        // 增量提取
        const newSentences = extractNewSentences(liveLastText, text);
        liveLastText = text;

        if (newSentences.length > 0) {
            newSentences.forEach(sentence => {
                liveUtteranceIdx++;
                addLiveUtterance(liveUtteranceIdx, sentence, risk);
            });
            updateLiveKeywords(risk.keywords_found || []);
            updateLiveKeywords(risk.critical_phrases_found || risk.critical_found || []);
            updateLiveMatches(risk.matched_cases || [], "case");
            updateLiveMatches(risk.matched_laws || [], "law");
            updateLiveMatches(risk.matched_guidelines || [], "guide");
            updateLiveMeter(risk.risk_score, risk.risk_level);

            if (risk.risk_level === "高风险") {
                updateLiveStatus("danger", "🚨 高风险通话！建议立即挂断");
                showAlert("danger", `检测到高风险！评分: ${risk.risk_score}/100`);
            } else if (risk.risk_level === "中风险") {
                updateLiveStatus("listening", "⚡ 存在可疑特征");
            } else {
                updateLiveStatus("listening", "实时监听中...");
            }
        } else {
            updateLiveStatus("listening", "实时监听中...");
        }
    } catch (err) {
        console.error("[Live] Error:", err);
        updateLiveStatus("listening", "实时监听中...");
    }
}

function extractNewSentences(prevText, newText) {
    // 简单的增量提取：新文本去掉旧文本部分，按标点分句
    if (!newText) return [];
    if (!prevText) {
        return splitSentences(newText);
    }
    // 找到新增部分
    let diff = newText;
    if (newText.startsWith(prevText)) {
        diff = newText.substring(prevText.length);
    } else if (newText.length > prevText.length) {
        // 尝试找到重叠
        const overlap = findOverlap(prevText, newText);
        diff = newText.substring(overlap);
    }
    return splitSentences(diff);
}

function findOverlap(a, b) {
    // 找到 a 的后缀和 b 的前缀的最长匹配
    let maxOverlap = 0;
    const minLen = Math.min(a.length, b.length);
    for (let i = Math.max(0, a.length - 30); i < a.length; i++) {
        const suffix = a.substring(i);
        if (b.startsWith(suffix)) {
            maxOverlap = i + suffix.length;
            break;
        }
    }
    return Math.min(maxOverlap, b.length);
}

function splitSentences(text) {
    if (!text || text.length < 2) return [];
    // 按中文标点分句
    const parts = text.split(/(?<=[。！？；\n])/);
    return parts.filter(p => p.trim().length >= 2);
}

function addLiveUtterance(idx, text, risk) {
    const container = $("#liveTranscript");
    const placeholder = container.querySelector(".live-placeholder");
    if (placeholder) placeholder.remove();

    const riskClass = risk.risk_level === "高风险" ? "risk-high" :
        risk.risk_level === "中风险" ? "risk-medium" : "risk-low";

    const el = document.createElement("div");
    el.className = `live-utterance ${riskClass}`;
    el.innerHTML = `
        <span class="utterance-index">#${idx}</span>
        <span class="utterance-risk-badge" style="background:${risk.risk_level === '高风险' ? '#ffebee' : risk.risk_level === '中风险' ? '#fff3e0' : '#e8f5e9'};color:${risk.risk_level === '高风险' ? '#c62828' : risk.risk_level === '中风险' ? '#e65100' : '#2e7d32'}">
            ${risk.risk_score}分
        </span>
        ${text}
    `;
    container.appendChild(el);
    container.scrollTop = container.scrollHeight;
}

function updateLiveKeywords(keywords) {
    if (!keywords || keywords.length === 0) return;
    const list = $("#liveKwList");
    if (list.children.length === 1 && list.querySelector("span[style]")) {
        list.innerHTML = "";
    }
    keywords.forEach(k => {
        if (liveKwSet.has(k)) return;
        liveKwSet.add(k);
        const tag = document.createElement("span");
        tag.className = "live-kw-tag";
        tag.textContent = k;
        list.appendChild(tag);
    });
}

function updateLiveMatches(docs, type) {
    if (!docs || docs.length === 0) return;
    const list = $("#liveCaseList");
    if (list.children.length === 1 && list.querySelector("span[style]")) {
        list.innerHTML = "";
    }

    docs.forEach(d => {
        const key = d.title || d.similarity || "";
        if (!key || liveCaseSet.has(key)) return;
        liveCaseSet.add(key);

        const source = d.source || "";
        const title = d.title || (type === "case" ? "案例" : type === "law" ? "法条" : "指南");
        const sim = d.similarity ? `${(d.similarity*100).toFixed(0)}%` : "";
        const icons = { case: "📋", law: "⚖️", guide: "📖" };

        const el = document.createElement("div");
        el.className = `live-match-item ${type}-match`;
        el.innerHTML = `
            <span class="match-type-icon">${icons[type] || "📎"}</span>
            <span class="match-title">${title}</span>
            ${sim ? `<span class="match-sim">匹配${sim}</span>` : ""}
            <button class="match-expand-btn" data-source="${source}" data-title="${title}">查看详情 →</button>
        `;
        el.querySelector(".match-expand-btn").addEventListener("click", (e) => {
            e.stopPropagation();
            loadKnowledgeDetail(source, title);
        });
        list.appendChild(el);
    });
}

function updateLiveMeter(score, level) {
    const circumference = 2 * Math.PI * 52;
    const offset = circumference * (1 - score / 100);
    const fill = $("#meterFill");
    fill.setAttribute("stroke-dasharray", `${circumference - offset} ${circumference}`);
    if (score >= 55) fill.style.stroke = "#F44336";
    else if (score >= 25) fill.style.stroke = "#FF9800";
    else fill.style.stroke = "#4CAF50";

    $("#liveMeterValue").textContent = score;

    const badge = $("#liveLevelBadge");
    badge.textContent = level;
    if (level === "高风险") {
        badge.style.background = "#ffebee"; badge.style.color = "#c62828";
        $("#liveAlertCount").style.display = "block";
        const cnt = parseInt($("#alertNum").textContent || "0") + 1;
        $("#alertNum").textContent = cnt;
    } else if (level === "中风险") {
        badge.style.background = "#fff3e0"; badge.style.color = "#e65100";
    } else {
        badge.style.background = "#e8f5e9"; badge.style.color = "#2e7d32";
    }
}

function updateLiveStatus(state, text) {
    const dot = $(".live-dot");
    dot.className = "live-dot";
    if (state) dot.classList.add(state);
    $(".live-status-text").textContent = text;
}

function resetLiveUI() {
    $("#liveTranscript").innerHTML = '<p class="live-placeholder">等待语音输入，识别结果将逐句显示...</p>';
    $("#liveKwList").innerHTML = '<span style="color:#888">暂无</span>';
    $("#liveCaseList").innerHTML = '<span style="color:#888">暂无</span>';
    $("#liveAlertCount").style.display = "none";
    $("#alertNum").textContent = "0";
    updateLiveMeter(0, "低风险");
}

function showAlert(type, message) {
    const overlay = $("#alertOverlay");
    const popup = $("#alertPopup");
    popup.className = "alert-popup " + (type || "warning");
    $("#alertTitle").textContent = type === "danger" ? "🚨 高风险告警！" : "⚡ 风险预警";
    $("#alertMsg").textContent = message;
    overlay.style.display = "flex";
    clearTimeout(window._alertTimer);
    window._alertTimer = setTimeout(() => { overlay.style.display = "none"; }, 5000);
}

function stopLiveMode() {
    liveRunning = false;

    if (liveSendInterval) { clearInterval(liveSendInterval); liveSendInterval = null; }
    if (liveScriptProcessor) {
        liveScriptProcessor.disconnect();
        liveScriptProcessor = null;
    }
    if (liveAudioCtx) {
        liveAudioCtx.close().catch(() => {});
        liveAudioCtx = null;
    }
    if (liveMicStream) {
        liveMicStream.getTracks().forEach(t => t.stop());
        liveMicStream = null;
    }
    livePcmBuffer = [];

    const startBtn = $("#liveStartBtn");
    startBtn.classList.remove("running");
    startBtn.querySelector(".live-btn-text").textContent = "开始实时守护";
    startBtn.querySelector(".live-btn-icon").textContent = "🎙️";
    updateLiveStatus("", "已停止");
}

// 知识库详情弹窗
async function loadKnowledgeDetail(source, title) {
    if (!source) {
        showKnowledgeModal("错误", "<p>无法加载：缺少文档路径</p>");
        return;
    }
    showKnowledgeModal(title, "<p style='text-align:center;color:#888'>加载中...</p>");
    try {
        const resp = await fetch(`/api/knowledge/doc?source=${encodeURIComponent(source)}`);
        const data = await resp.json();
        if (data.success && data.content) {
            let html = data.content
                .replace(/^# (.+)/gm, '<h3>$1</h3>')
                .replace(/^## (.+)/gm, '<h4>$1</h4>')
                .replace(/^### (.+)/gm, '<h5>$1</h5>')
                .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
                .replace(/^\- (.+)/gm, '<li>$1</li>')
                .replace(/\n\n/g, '<br><br>')
                .replace(/\n/g, '<br>');
            showKnowledgeModal(title, html);
        } else {
            showKnowledgeModal(title, "<p style='color:#888'>文档加载失败</p>");
        }
    } catch (err) {
        showKnowledgeModal(title, `<p style='color:#F44336'>加载失败: ${err.message}</p>`);
    }
}

function showKnowledgeModal(title, html) {
    let modal = $("#knowledgeModal");
    if (!modal) {
        modal = document.createElement("div");
        modal.id = "knowledgeModal";
        modal.className = "knowledge-overlay";
        modal.innerHTML = `
            <div class="knowledge-dialog">
                <div class="knowledge-header">
                    <h3 id="kmTitle">详情</h3>
                    <button class="knowledge-close" id="kmClose">✕</button>
                </div>
                <div class="knowledge-body" id="kmBody"></div>
            </div>
        `;
        document.body.appendChild(modal);
        modal.addEventListener("click", (e) => { if (e.target === modal) modal.style.display = "none"; });
        modal.querySelector("#kmClose").addEventListener("click", () => { modal.style.display = "none"; });
    }
    modal.querySelector("#kmTitle").textContent = title;
    modal.querySelector("#kmBody").innerHTML = html;
    modal.style.display = "flex";
}

// ==================== 工具 ====================
function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
}
