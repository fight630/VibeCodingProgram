# -*- coding: utf-8 -*-
"""
评估框架
对比实验: 纯规则引擎 vs 纯语义检索 vs 混合分析
输出 Accuracy / Precision / Recall / F1 指标
"""

import json
import time
from pathlib import Path
from typing import Dict, List, Tuple
from dataclasses import dataclass, field

from app.core.logger import logger
from app.engine.rule_engine import RuleEngine
from app.engine.hybrid_analyzer import HybridAnalyzer


@dataclass
class EvalMetrics:
    """评估指标"""
    accuracy: float = 0.0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0
    total: int = 0
    correct: int = 0
    details: List[Dict] = field(default_factory=list)


@dataclass
class EvalResult:
    """一次评估的结果集"""
    rule_only: EvalMetrics = field(default_factory=EvalMetrics)
    semantic_only: EvalMetrics = field(default_factory=EvalMetrics)
    hybrid: EvalMetrics = field(default_factory=EvalMetrics)


class Evaluator:
    """
    量化评估框架
    在标注测试集上运行三种分析方案，输出对比指标

    使用方式:
        evaluator = Evaluator()
        result = evaluator.run()
        evaluator.print_report(result)
    """

    def __init__(self, test_set_path: str = None):
        if test_set_path is None:
            test_set_path = Path(__file__).parent / "test_set.json"
        self.test_set_path = Path(test_set_path)

        self.rule_engine = RuleEngine()
        self.hybrid_analyzer = None  # 延迟加载

        # 风险等级映射 (用于分类计算)
        self.level_map = {"高风险": 2, "中风险": 1, "低风险": 0, "无法判断": -1}

    def load_test_set(self) -> List[Dict]:
        """加载标注测试集"""
        if not self.test_set_path.exists():
            logger.warning(f"Test set not found: {self.test_set_path}")
            return self._default_test_set()

        with open(self.test_set_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def run(self) -> EvalResult:
        """执行完整的对比实验"""
        test_cases = self.load_test_set()
        if not test_cases:
            logger.error("No test cases available")
            return EvalResult()

        logger.info(f"Running evaluation on {len(test_cases)} test cases...")

        result = EvalResult()

        # 延迟加载 hybrid analyzer (需要向量库)
        if self.hybrid_analyzer is None:
            self.hybrid_analyzer = HybridAnalyzer()

        rule_predictions = []
        semantic_predictions = []
        hybrid_predictions = []
        ground_truths = []

        for i, case in enumerate(test_cases):
            text = case["text"]
            expected_level = case["expected_level"]
            ground_truths.append(expected_level)

            # 1. 纯规则引擎
            rule_result = self.rule_engine.analyze(text)
            rule_predictions.append(rule_result["risk_level"])
            case[f"rule_predicted"] = rule_result["risk_level"]
            case[f"rule_score"] = rule_result["risk_score"]

            # 2. 纯语义检索
            semantic_result = self.hybrid_analyzer.semantic_retriever.retrieve(text)
            semantic_score = semantic_result.get("semantic_risk_score", 0)
            semantic_level = self._score_to_level(semantic_score)
            semantic_predictions.append(semantic_level)
            case[f"semantic_predicted"] = semantic_level
            case[f"semantic_score"] = semantic_score

            # 3. 混合分析
            hybrid_result = self.hybrid_analyzer.analyze(text)
            hybrid_predictions.append(hybrid_result["risk_level"])
            case[f"hybrid_predicted"] = hybrid_result["risk_level"]
            case[f"hybrid_score"] = hybrid_result["risk_score"]

            logger.debug(
                f"  Case {i+1}: Expected={expected_level}, "
                f"Rule={rule_result['risk_level']}({rule_result['risk_score']}), "
                f"Semantic={semantic_level}({semantic_score}), "
                f"Hybrid={hybrid_result['risk_level']}({hybrid_result['risk_score']})"
            )

        # 计算指标
        result.rule_only = self._calculate_metrics(
            ground_truths, rule_predictions, "rule_only"
        )
        result.semantic_only = self._calculate_metrics(
            ground_truths, semantic_predictions, "semantic_only"
        )
        result.hybrid = self._calculate_metrics(
            ground_truths, hybrid_predictions, "hybrid"
        )

        # 保存详细结果
        result.rule_only.details = test_cases
        result.semantic_only.details = test_cases
        result.hybrid.details = test_cases

        return result

    def print_report(self, result: EvalResult):
        """打印格式化的评估报告"""
        print("\n" + "=" * 70)
        print("  反诈语音风险分析系统 — 评估报告")
        print("=" * 70)

        methods = [
            ("纯规则引擎 (Baseline)", result.rule_only),
            ("纯语义检索 (Semantic-only)", result.semantic_only),
            ("混合分析 (Hybrid)", result.hybrid),
        ]

        print(f"\n{'方案':<30} {'准确率':>8} {'精确率':>8} {'召回率':>8} {'F1':>8}")
        print("-" * 70)

        best_f1 = 0
        best_method = ""

        for name, metrics in methods:
            print(
                f"{name:<28} "
                f"{metrics.accuracy:>7.1%} "
                f"{metrics.precision:>7.1%} "
                f"{metrics.recall:>7.1%} "
                f"{metrics.f1:>7.1%}"
            )
            if metrics.f1 > best_f1:
                best_f1 = metrics.f1
                best_method = name

        print("-" * 70)
        print(f"\n  Best: {best_method} (F1={best_f1:.1%})")

        # 提升分析
        if result.hybrid.f1 > result.rule_only.f1:
            improvement = (result.hybrid.f1 - result.rule_only.f1) / max(result.rule_only.f1, 0.001) * 100
            print(f"\n  RAG 混合方案相比纯规则引擎 F1 提升: +{improvement:.1f}%")

        print("\n" + "=" * 70)

    def _calculate_metrics(
        self, y_true: List[str], y_pred: List[str], method_name: str
    ) -> EvalMetrics:
        """计算分类指标（三分类：高/中/低风险）"""
        total = len(y_true)
        correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)
        accuracy = correct / max(total, 1)

        # 每个类别的精确率/召回率加权平均
        levels = ["高风险", "中风险", "低风险"]
        precisions = []
        recalls = []

        for level in levels:
            tp = sum(1 for t, p in zip(y_true, y_pred) if t == level and p == level)
            fp = sum(1 for t, p in zip(y_true, y_pred) if t != level and p == level)
            fn = sum(1 for t, p in zip(y_true, y_pred) if t == level and p != level)

            p = tp / max(tp + fp, 1)
            r = tp / max(tp + fn, 1)
            precisions.append(p)
            recalls.append(r)

        macro_precision = sum(precisions) / len(levels)
        macro_recall = sum(recalls) / len(levels)
        f1 = (
            2 * macro_precision * macro_recall / max(macro_precision + macro_recall, 0.001)
        )

        return EvalMetrics(
            accuracy=accuracy,
            precision=macro_precision,
            recall=macro_recall,
            f1=f1,
            total=total,
            correct=correct,
        )

    def _score_to_level(self, score: int) -> str:
        """评分转风险等级"""
        if score >= 55:
            return "高风险"
        elif score >= 25:
            return "中风险"
        else:
            return "低风险"

    @staticmethod
    def _default_test_set() -> List[Dict]:
        """内置默认测试集（当外部文件不存在时使用）"""
        return [
            {
                "id": 1,
                "text": "你好，我是上海市公安局的王警官，你的银行卡涉嫌洗钱，需要你把钱转到安全账户进行审查。不要挂电话，也不要告诉任何人。",
                "expected_level": "高风险",
                "category": "冒充公检法",
            },
            {
                "id": 2,
                "text": "老师推荐的这只股票明天肯定涨停，内部消息，稳赚不赔。跟着我做数字货币合约交易，翻倍很快的。",
                "expected_level": "高风险",
                "category": "投资理财诈骗",
            },
            {
                "id": 3,
                "text": "妈，我今天下班晚一点，你让爸去接一下孩子。晚上吃什么？我回来路上买点菜。",
                "expected_level": "低风险",
                "category": "正常通话",
            },
            {
                "id": 4,
                "text": "恭喜您获得30万贷款额度，无抵押无担保，利息低至3厘，不看征信黑户也能贷，需要先交保证金验证还款能力。",
                "expected_level": "高风险",
                "category": "贷款诈骗",
            },
            {
                "id": 5,
                "text": "您好，您的快递在运输途中丢失了，我是快递公司的客服，现在为您办理双倍理赔。请下载这个APP然后打开屏幕共享，我指导您操作。",
                "expected_level": "高风险",
                "category": "冒充客服诈骗",
            },
            {
                "id": 6,
                "text": "这个兼职很简单，在家用手机就能做，刷刷单点点赞，每天轻松赚300到500块。先做几个小任务试试，马上就能返佣金。",
                "expected_level": "高风险",
                "category": "刷单返利诈骗",
            },
            {
                "id": 7,
                "text": "听说最近有个新的投资平台，收益挺高的。不过我觉得还是存银行定期稳妥一些，毕竟钱不好赚。",
                "expected_level": "低风险",
                "category": "正常对话",
            },
            {
                "id": 8,
                "text": "你儿子在我们手上，马上转账50万到这个账户，不许报警，否则后果自负！你应该知道我们是什么人。",
                "expected_level": "高风险",
                "category": "威胁恐吓诈骗",
            },
            {
                "id": 9,
                "text": "您好，您开通的淘宝会员即将到期，每月会自动扣费800元。如需取消，请按我的指导操作。",
                "expected_level": "中风险",
                "category": "冒充客服诈骗",
            },
            {
                "id": 10,
                "text": "我在网上认识了一个朋友，聊了两个月感觉挺好的。他最近说要带我一起投资，说是有内部渠道能赚不少。",
                "expected_level": "中风险",
                "category": "杀猪盘/情感诈骗",
            },
            {
                "id": 11,
                "text": "您好，这边显示您的银行卡在境外有一笔异常消费，我们需要核实一下您的身份信息，请提供您的银行卡号和验证码。",
                "expected_level": "高风险",
                "category": "信息泄露风险",
            },
            {
                "id": 12,
                "text": "今天天气真好，我们下午去公园走走吧。对了，上次你说的那个事情怎么样了？",
                "expected_level": "低风险",
                "category": "正常通话",
            },
        ]
