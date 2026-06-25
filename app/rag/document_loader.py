# -*- coding: utf-8 -*-
"""
知识库文档加载与分块
递归加载 knowledge/ 目录下的所有 .md 文件，使用语义感知分块
"""

import re
from pathlib import Path
from typing import List, Dict
from dataclasses import dataclass, field

from app.core.config import KNOWLEDGE_DIR, CHUNK_SIZE, CHUNK_OVERLAP
from app.core.logger import logger


@dataclass
class Document:
    """知识库文档结构"""
    content: str
    metadata: dict = field(default_factory=dict)


def load_knowledge_documents(directory: Path = None) -> List[Document]:
    """
    递归加载知识库目录中的所有 Markdown 文件
    按 ## 标题进行语义分块，每个块保留元数据（来源、类别、标题）
    """
    if directory is None:
        directory = KNOWLEDGE_DIR

    if not directory.exists():
        logger.warning(f"Knowledge directory not found: {directory}")
        return []

    all_documents = []
    md_files = sorted(directory.rglob("*.md"))

    for md_file in md_files:
        # 推导文档类别（cases / laws / guidelines）
        category = _infer_category(md_file, directory)
        raw_text = md_file.read_text(encoding="utf-8")
        chunks = _semantic_split(raw_text)

        for i, chunk in enumerate(chunks):
            if not chunk.strip():
                continue

            # 提取块标题（第一个 # 标题行）
            title = _extract_title(chunk) or md_file.stem

            doc = Document(
                content=chunk.strip(),
                metadata={
                    "source": str(md_file.relative_to(directory)),
                    "source_path": str(md_file),
                    "category": category,
                    "filename": md_file.name,
                    "title": title,
                    "chunk_index": i,
                },
            )
            all_documents.append(doc)

    logger.info(
        f"Loaded {len(md_files)} files → {len(all_documents)} chunks "
        f"from {directory}"
    )
    return all_documents


def _infer_category(file_path: Path, base_dir: Path) -> str:
    """从文件路径推导文档类别"""
    try:
        relative = file_path.relative_to(base_dir)
        return relative.parts[0] if len(relative.parts) > 1 else "general"
    except ValueError:
        return "general"


def _extract_title(chunk: str) -> str:
    """提取分块中的第一个标题"""
    match = re.search(r"^#+\s*(.+)", chunk, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _semantic_split(text: str, max_chunk_size: int = None, overlap: int = None) -> List[str]:
    """
    基于 Markdown 标题的语义分块
    尽量保持 ## 段落完整，超长段落再按句子边界切分
    """
    if max_chunk_size is None:
        max_chunk_size = CHUNK_SIZE
    if overlap is None:
        overlap = CHUNK_OVERLAP

    # 按 ## 标题分块
    sections = re.split(r"\n(?=## )", text)

    chunks = []
    current_chunk = ""
    for section in sections:
        # 如果加入当前段落不会超限，则合并
        if len(current_chunk) + len(section) <= max_chunk_size:
            current_chunk += ("\n" if current_chunk else "") + section
        else:
            # 保存当前块
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            # 新段落可能超长，需要进一步按句子拆分
            if len(section) > max_chunk_size:
                sub_chunks = _split_by_sentence(section, max_chunk_size, overlap)
                chunks.extend(sub_chunks)
                current_chunk = ""
            else:
                current_chunk = section

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks


def _split_by_sentence(text: str, max_size: int, overlap: int) -> List[str]:
    """按句子边界拆分超长段落（中英文句号、换行）"""
    sentences = re.split(r"(?<=[。！？\n])(?![。！？\n])", text)

    chunks = []
    current = ""
    for sent in sentences:
        if len(current) + len(sent) <= max_size:
            current += sent
        else:
            if current.strip():
                chunks.append(current.strip())
            # 重叠处理：保留上一块尾部作为上下文
            if overlap > 0 and len(current) > overlap:
                current = current[-overlap:] + sent
            else:
                current = sent

    if current.strip():
        chunks.append(current.strip())

    return chunks
