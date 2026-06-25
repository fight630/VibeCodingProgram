# -*- coding: utf-8 -*-
"""
LLM 报告生成器
基于检索增强的上下文，使用 LLM 生成结构化的反诈巡检报告

支持两种模式:
  - ollama: 本地 Qwen2.5，完全离线（默认）
  - deepseek: DeepSeek API，在线，效果更好
"""

import json
import requests
from typing import Dict, Optional

from app.core.config import (
    LLM_MODE,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
)
from app.core.logger import logger


# ==================== Prompt 模板 ====================

RAG_REPORT_PROMPT = """你是一名资深反诈骗分析师。请根据以下信息，生成一份专业的反诈分析报告。

## 通话内容
{conversation_text}

## 规则引擎检测结果
风险等级: {rule_level}
风险评分: {rule_score}/100
命中类别: {categories}
命中风险关键词: {keywords}
高危短语: {critical_phrases}

## 知识库检索结果（相关案例/法条/指南）
{rag_context}

## 要求
请以JSON格式返回分析报告，严格按照以下结构:

```json
{{
  "risk_judgment": "综合判断（1-2句话概括风险评估）",
  "evidence_chain": ["证据1：可疑话术及原因", "证据2：...", ...],
  "similar_case_reference": "引用知识库中的相似案例",
  "legal_basis": "引用相关法律法规条款",
  "advice_steps": ["步骤1：立即采取的行动", "步骤2：...", ...],
  "risk_level_confirmation": "高风险/中风险/低风险/无法判断"
}}
```

只返回 JSON，不要其他内容。"""


class LLMReporter:
    """
    LLM 智能报告生成器 —— 基于 RAG 检索上下文生成结构化反诈分析报告

    使用方式:
        reporter = LLMReporter()
        report = reporter.generate_report(
            text="通话文本...",
            rule_result={{...}},
            rag_context="检索到的案例...",
        )
    """

    def __init__(self, mode: str = None):
        self.mode = mode or LLM_MODE

    @property
    def available(self) -> bool:
        """检查 LLM 是否可用"""
        if self.mode == "none":
            return False
        if self.mode == "ollama":
            return self._check_ollama()
        if self.mode == "deepseek":
            return bool(DEEPSEEK_API_KEY)
        return False

    def _check_ollama(self) -> bool:
        """检查 Ollama 服务是否可用"""
        try:
            resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=3)
            return resp.status_code == 200
        except Exception:
            return False

    def generate_report(
        self,
        text: str,
        rule_result: Dict,
        rag_context: str = "",
    ) -> Optional[Dict]:
        """
        生成 RAG 增强的结构化分析报告

        Args:
            text: 通话文本
            rule_result: 规则引擎分析结果
            rag_context: RAG 检索到的上下文

        Returns:
            结构化报告 dict，或 None（LLM 不可用时）
        """
        if not self.available:
            logger.warning(f"LLM mode '{self.mode}' is not available")
            return None

        # 构建 prompt
        categories_list = [
            f"{c['name']}({c['count']}个关键词)"
            for c in rule_result.get("detected_categories", [])
        ]
        prompt = RAG_REPORT_PROMPT.format(
            conversation_text=text[:1500],  # 截断过长文本
            rule_level=rule_result.get("risk_level", "未知"),
            rule_score=rule_result.get("risk_score", 0),
            categories=", ".join(categories_list) or "无",
            keywords=", ".join(rule_result.get("keywords_found", [])) or "无",
            critical_phrases=", ".join(rule_result.get("critical_found", [])) or "无",
            rag_context=rag_context[:2000] if rag_context else "无相关检索结果",
        )

        logger.info(f"Generating LLM report via {self.mode}...")

        try:
            if self.mode == "ollama":
                return self._call_ollama(prompt)
            elif self.mode == "deepseek":
                return self._call_deepseek(prompt)
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            return None

    def _call_ollama(self, prompt: str) -> Optional[Dict]:
        """调用 Ollama 本地模型"""
        resp = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "num_predict": 1024,
                },
            },
            timeout=120,
        )
        resp.raise_for_status()
        response_text = resp.json().get("response", "")

        # 尝试从响应中提取 JSON
        return self._parse_json_response(response_text)

    def _call_deepseek(self, prompt: str) -> Optional[Dict]:
        """调用 DeepSeek API"""
        resp = requests.post(
            f"{DEEPSEEK_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": DEEPSEEK_MODEL,
                "messages": [
                    {"role": "system", "content": "你是一个资深反诈骗分析师。请严格以JSON格式返回分析结果。"},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 1024,
            },
            timeout=60,
        )
        resp.raise_for_status()
        response_text = resp.json()["choices"][0]["message"]["content"]

        return self._parse_json_response(response_text)

    def _parse_json_response(self, text: str) -> Optional[Dict]:
        """从 LLM 响应中提取 JSON"""
        # 尝试直接解析
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 尝试提取 ```json ... ``` 代码块
        import re
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass

        # 尝试提取 { ... } 对象
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        logger.warning(f"Failed to parse JSON from LLM response: {text[:200]}...")
        return None

    def generate_simple_report(
        self,
        text: str,
        hybrid_result: Dict,
    ) -> Dict:
        """
        生成可用于前端展示的综合报告

        始终返回有效结果（LLM 不可用时降级为规则引擎结果）
        """
        llm_report = self.generate_report(
            text=text,
            rule_result=hybrid_result.get("rule_analysis", {}),
            rag_context=hybrid_result.get("rag_context", ""),
        )

        if llm_report:
            return {
                "report_type": "llm_enhanced",
                "model": self.mode,
                "risk_judgment": llm_report.get("risk_judgment", ""),
                "evidence_chain": llm_report.get("evidence_chain", []),
                "similar_case_reference": llm_report.get("similar_case_reference", ""),
                "legal_basis": llm_report.get("legal_basis", ""),
                "advice_steps": llm_report.get("advice_steps", []),
                "risk_level_confirmation": llm_report.get("risk_level_confirmation", ""),
            }
        else:
            # 降级：使用规则引擎结果构建报告
            return {
                "report_type": "rule_based",
                "model": "none",
                "risk_judgment": hybrid_result.get("summary", ""),
                "evidence_chain": [
                    f"命中类别: {', '.join(c['name'] for c in hybrid_result.get('detected_categories', []))}",
                    f"命中关键词: {', '.join(hybrid_result.get('keywords_found', []))}",
                ],
                "similar_case_reference": "向量数据库未索引或 LLM 未配置，略过案例匹配。",
                "legal_basis": "请参考《反电信网络诈骗法》及相关法律法规。",
                "advice_steps": hybrid_result.get("suggestions", []),
                "risk_level_confirmation": hybrid_result.get("risk_level", ""),
            }
