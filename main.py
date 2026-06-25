# -*- coding: utf-8 -*-
"""
反诈电话风险提示系统 (RAG增强版)
FastAPI 主入口 —— 启动服务并自动初始化知识库索引
"""

import sys
import os

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# HuggingFace 国内镜像（解决下载模型被墙的问题）
if "HF_ENDPOINT" not in os.environ:
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import HOST, PORT, DEBUG, CHROMA_DIR
from app.core.logger import logger


def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用"""

    app = FastAPI(
        title="反诈电话风险提示系统 (RAG增强版)",
        description=(
            "基于 Whisper ASR + 规则引擎 + RAG 语义检索 + LLM 的"
            "语音反诈风险分析系统"
        ),
        version="2.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 注册 REST 路由
    app.include_router(router)

    # 挂载静态文件
    static_dir = os.path.join(os.path.dirname(__file__), "static")
    if os.path.exists(static_dir):
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    # 根路由 → 前端首页
    from fastapi.responses import FileResponse

    @app.get("/")
    async def index():
        index_path = os.path.join(static_dir, "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path)
        return {"message": "反诈电话风险提示系统 API", "docs": "/docs"}

    return app


# 全局 app 实例
app = create_app()


# ==================== 启动事件 ====================

@app.on_event("startup")
async def startup_event():
    """服务启动时自动检查/初始化知识库索引"""
    print("=" * 60)
    print("  反诈电话风险提示系统 (RAG增强版) v2.0")
    print("=" * 60)

    # 初始化向量存储（延迟加载，首次调用时触发）
    from app.rag.vector_store import VectorStore
    store = VectorStore()

    doc_count = store.document_count
    if doc_count == 0:
        print("[INIT] 向量库为空，正在构建知识库索引...")
        count = store.build_index()
        print(f"[INIT] 索引构建完成: {count} 条文档")
    else:
        print(f"[INIT] 向量库已有 {doc_count} 条文档，跳过索引构建")

    # 检查 LLM 状态
    from app.engine.llm_reporter import LLMReporter
    reporter = LLMReporter()
    if reporter.available:
        print(f"[INIT] LLM 已就绪: {reporter.mode}")
    else:
        print(f"[INIT] LLM 不可用 ({reporter.mode})，将使用规则引擎降级模式")

    print(f"[INIT] ChromaDB: {CHROMA_DIR}")
    print(f"[INIT] API 文档: http://localhost:{PORT}/docs")
    print(f"[INIT] 前端页面: http://localhost:{PORT}")
    print("=" * 60)


# ==================== 直接运行 ====================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=HOST,
        port=PORT,
        reload=DEBUG,
        log_level="info",
    )
