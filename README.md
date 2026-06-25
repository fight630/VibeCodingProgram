# 🛡️ 反诈电话风险提示系统 (RAG增强版) v2.0

基于 **Whisper ASR + 规则引擎 + RAG语义检索 + LLM** 的语音反诈风险分析系统。

> 完成"语音输入 → ASR识别 → 风险分析 → 结果展示"全链路闭环。
> 支持规则引擎与 RAG 检索增强的双路混合分析，12组标注测试集 F1=57.3%，较纯规则提升 156%。

---

## 功能特性

| 功能 | 说明 |
|------|------|
| 🎙️ 多种输入 | 上传音频 / 在线录制 / 文本输入 / 实时守护 / 模拟实时 |
| 📝 ASR 识别 | Whisper small 中文语音转文字 + zhconv 繁简自动转换 |
| 🛡️ 风险分析 | 8类诈骗检测(110+关键词) + 8类加权评分算法 |
| 🧬 混合引擎 | 规则引擎 + ChromaDB 语义检索双路动态权重融合 |
| 🔗 知识库RAG | 12篇反诈文档(案例+法条+指南) → 29个语义块向量检索 |
| 🤖 LLM 报告 | Ollama(Qwen2.5) / DeepSeek API 双模式生成结构化反诈报告 |
| 📊 量化评估 | 12组标注测试集，Accuracy/Precision/Recall/F1 四维对比 |
| 🐳 Docker | Dockerfile + docker-compose 一键部署 |

---

## 快速开始

### 环境要求
- Python 3.10+
- Chrome/Edge 浏览器（实时守护需要）

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

首次运行会自动下载：
- Whisper small 模型 (~488MB)
- sentence-transformers Embedding 模型 (~118MB)

> 国内用户已配置 `HF_ENDPOINT=https://hf-mirror.com` 镜像加速。

### 2. 构建知识库索引（首次运行自动触发）

```bash
python build_index.py          # 增量构建
python build_index.py --force  # 强制重建
python build_index.py --stats  # 查看统计
```

### 3. 启动服务

```bash
python main.py
```

**或双击 `启动项目.bat`**（自动检测 Python、安装依赖、构建索引、启动服务）

### 4. 访问

| URL | 说明 |
|-----|------|
| `http://localhost:5000` | 前端页面 |
| `http://localhost:5000/docs` | Swagger API 文档 |
| `http://localhost:5000/redoc` | ReDoc 文档 |

### Docker 部署

```bash
docker build -t anti-fraud-rag .
docker run -p 5000:5000 anti-fraud-rag
# 或 docker-compose up -d
```

---

## 项目结构

```
├── main.py                    # FastAPI 主入口
├── build_index.py             # 知识库向量索引构建工具
├── eval_experiment.py         # 对比实验脚本
├── requirements.txt           # Python 依赖
├── Dockerfile                 # Docker 镜像
├── docker-compose.yml         # Docker Compose
├── .gitignore
├── 启动项目.bat / .ps1        # Windows 启动脚本
│
├── app/
│   ├── api/
│   │   ├── routes.py          # REST API 路由 (17端点)
│   │   ├── schemas.py         # Pydantic 数据模型
│   │   └── simulate.py        # 模拟实时分析 (SSE)
│   ├── core/
│   │   ├── config.py          # 配置管理 (环境变量)
│   │   ├── logger.py          # 结构化日志
│   │   └── resources.py       # 全局模型实例管理
│   ├── engine/
│   │   ├── rule_engine.py     # 规则引擎 (8类110+关键词)
│   │   ├── semantic_retriever.py  # ChromaDB 语义检索器
│   │   ├── hybrid_analyzer.py # 混合分析引擎 (动态权重融合)
│   │   └── llm_reporter.py    # LLM 报告生成器
│   ├── rag/
│   │   ├── embeddings.py      # sentence-transformers Embedding
│   │   ├── vector_store.py    # ChromaDB 向量存储管理
│   │   ├── document_loader.py # Markdown 语义分块加载
│   │   └── chains.py          # LangChain 编排
│   └── eval/
│       ├── evaluator.py       # 量化评估框架
│       └── test_set.json      # 12组标注测试集
│
├── knowledge/                 # 知识库文档 (12篇)
│   ├── cases/                 # 7篇真实诈骗案例分析
│   ├── laws/                  # 3篇法律法规条文
│   └── guidelines/            # 2篇防诈指南
│
├── static/                    # 前端 (SPA)
│   ├── index.html
│   ├── style.css
│   └── script.js
│
├── test_samples/              # 7段 TTS 测试音频
│
├── app.py                     # [旧版] Flask 入口
├── risk_analyzer.py           # [旧版] 规则引擎
└── generate_samples.py        # TTS 样本生成脚本
```

---

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/` | 前端页面 |
| GET | `/api/health` | 健康检查 + RAG状态 |
| POST | `/api/analyze` | 上传音频 → ASR → 混合分析 |
| POST | `/api/analyze-text` | 文本分析 |
| POST | `/api/analyze-mode` | 可选模式 (hybrid/rule_only/semantic_only) |
| GET | `/api/index/stats` | 知识库索引统计 |
| POST | `/api/index/rebuild` | 重建知识库索引 |
| GET | `/api/knowledge/doc?source=` | 获取知识库文档全文 |
| GET | `/api/simulate/{filename}` | SSE 模拟实时分析 |
| GET | `/api/samples` | 测试样本列表 |
| GET | `/samples/{filename}` | 下载测试音频 |

---

## 评估结果

在 12 组标注测试集上的对比实验：

| 方案 | 准确率 | 精确率 | 召回率 | **F1** |
|------|:------:|:------:|:------:|:------:|
| 纯规则引擎 (Baseline) | 16.7% | 38.1% | 15.9% | 22.4% |
| 纯语义检索 | 58.3% | 23.3% | 33.3% | 27.5% |
| **混合分析 (Hybrid)** | **75.0%** | **59.3%** | **55.6%** | **57.3%** |

> RAG 混合方案 F1 相比纯规则引擎提升 **+156%**，准确率提升 4.5 倍。

```bash
# 运行评估
python eval_experiment.py
python eval_experiment.py --json --save results.json
```

---

## 配置

通过环境变量配置（详见 `app/core/config.py`）：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `HF_ENDPOINT` | `https://hf-mirror.com` | HuggingFace 镜像 |
| `LLM_MODE` | `ollama` | LLM 模式: ollama / deepseek / none |
| `OLLAMA_MODEL` | `qwen2.5:1.5b` | Ollama 模型 |
| `DEEPSEEK_API_KEY` | (空) | DeepSeek API Key |
| `RETRIEVAL_TOP_K` | `3` | 检索返回文档数 |
| `RULE_WEIGHT` | `0.5` | 规则引擎权重 |

---

## 技术栈

| 层级 | 技术 |
|------|------|
| Web框架 | FastAPI + Uvicorn |
| 语音识别 | OpenAI Whisper small (488MB) |
| 向量数据库 | ChromaDB |
| Embedding | sentence-transformers (paraphrase-multilingual-MiniLM-L12-v2, 384维) |
| RAG编排 | LangChain |
| LLM | Ollama (Qwen2.5) / DeepSeek API |
| 前端 | 原生 HTML/CSS/JS (SPA) |
| 容器化 | Docker + docker-compose |

---

## 旧版 (v1.0)

原始 Flask 版本保留在 `app.py` + `risk_analyzer.py`：

```bash
python app.py           # Flask 版本启动
```

---

## License

仅供学习和研究使用。如遇诈骗请拨打 **96110** 或 **110**。
