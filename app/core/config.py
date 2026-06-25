# -*- coding: utf-8 -*-
"""
核心配置模块
集中管理所有配置项，支持环境变量覆盖
"""

import os
from pathlib import Path

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# ==================== 路径配置 ====================
KNOWLEDGE_DIR = BASE_DIR / "knowledge"
CHROMA_DIR = BASE_DIR / "chroma_db"
TEST_SAMPLES_DIR = BASE_DIR / "test_samples"

# ==================== Embedding 配置 ====================
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "paraphrase-multilingual-MiniLM-L12-v2"
)
# 也支持: "shibing624/text2vec-base-chinese" (纯中文，稍大但更准)

# ==================== ChromaDB 配置 ====================
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "anti_fraud_knowledge")

# ==================== LLM 配置 ====================
# 本地 Ollama 模式（默认，完全离线）
LLM_MODE = os.getenv("LLM_MODE", "ollama")  # "ollama" | "deepseek" | "none"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")

# DeepSeek API 模式（在线，效果更好）
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# ==================== RAG 检索配置 ====================
RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "3"))
SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.3"))

# ==================== 混合分析器配置 ====================
RULE_WEIGHT = float(os.getenv("RULE_WEIGHT", "0.5"))     # 规则引擎权重
SEMANTIC_WEIGHT = float(os.getenv("SEMANTIC_WEIGHT", "0.5"))  # 语义检索权重

# ==================== 知识库文档分块配置 ====================
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "500"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "50"))

# ==================== 服务配置 ====================
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "5000"))
DEBUG = os.getenv("DEBUG", "true").lower() == "true"
