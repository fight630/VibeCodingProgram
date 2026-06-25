# -*- coding: utf-8 -*-
"""
Embedding 模型封装
使用 sentence-transformers 生成文本向量
"""

import os

# 使用 HuggingFace 国内镜像（解决网络问题）
if "HF_ENDPOINT" not in os.environ:
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from sentence_transformers import SentenceTransformer
from app.core.config import EMBEDDING_MODEL
from app.core.logger import logger

_embedding_model = None


def get_embedding_model() -> SentenceTransformer:
    """延迟加载 Embedding 模型（首次调用时自动下载）"""
    global _embedding_model
    if _embedding_model is None:
        logger.info(f"Loading embedding model: {EMBEDDING_MODEL}")
        _embedding_model = SentenceTransformer(EMBEDDING_MODEL)
        logger.info(
            f"Embedding model loaded, dim={_embedding_model.get_sentence_embedding_dimension()}"
        )
    return _embedding_model


def encode_text(text: str) -> list[float]:
    """将单段文本编码为向量"""
    model = get_embedding_model()
    embedding = model.encode(text, normalize_embeddings=True)
    return embedding.tolist()


def encode_texts(texts: list[str]) -> list[list[float]]:
    """批量编码文本"""
    model = get_embedding_model()
    embeddings = model.encode(texts, normalize_embeddings=True)
    return embeddings.tolist()
