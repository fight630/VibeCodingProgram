# 反诈语音风险分析系统 (RAG增强版) Docker 镜像
# 构建: docker build -t anti-fraud-rag .
# 运行: docker run -p 5000:5000 anti-fraud-rag

FROM python:3.10-slim

LABEL maintainer="AI开发工程师"
LABEL description="基于 Whisper ASR + RAG + LangChain 的反诈语音风险分析系统"

# 设置工作目录
WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件并安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 复制项目文件
COPY . .

# 预下载 Whisper small 模型（可选，加速首次启动）
# RUN python -c "import whisper; whisper.load_model('small')"

# 构建知识库索引（在镜像构建时完成）
RUN python build_index.py

# 暴露端口
EXPOSE 5000

# 启动服务（使用 uvicorn 生产模式）
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "5000", "--log-level", "info"]
