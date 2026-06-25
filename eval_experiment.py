# -*- coding: utf-8 -*-
"""
对比实验脚本
运行纯规则 vs 纯语义 vs 混合分析的三组对比实验

用法:
    python eval_experiment.py                    # 运行评估
    python eval_experiment.py --json             # 输出 JSON 格式
    python eval_experiment.py --save results.json # 保存结果到文件
"""

import sys
import os
import json
import argparse
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["PYTHONIOENCODING"] = "utf-8"


def main():
    parser = argparse.ArgumentParser(description="反诈系统对比实验")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    parser.add_argument("--save", type=str, help="保存结果到文件")
    parser.add_argument("--no-hybrid", action="store_true", help="跳过混合分析（当向量库未就绪时）")
    args = parser.parse_args()

    from app.eval.evaluator import Evaluator, EvalMetrics
    from app.core.logger import logger

    print("\n[EVAL] 初始化评估框架...")
    start_time = time.time()

    evaluator = Evaluator()
    result = evaluator.run()

    elapsed = time.time() - start_time

    if args.json:
        output = {
            "test_cases": result.hybrid.total,
            "elapsed_seconds": round(elapsed, 2),
            "methods": {
                "rule_only": {
                    "accuracy": result.rule_only.accuracy,
                    "precision": result.rule_only.precision,
                    "recall": result.rule_only.recall,
                    "f1": result.rule_only.f1,
                    "correct": result.rule_only.correct,
                    "total": result.rule_only.total,
                },
                "semantic_only": {
                    "accuracy": result.semantic_only.accuracy,
                    "precision": result.semantic_only.precision,
                    "recall": result.semantic_only.recall,
                    "f1": result.semantic_only.f1,
                    "correct": result.semantic_only.correct,
                    "total": result.semantic_only.total,
                },
                "hybrid": {
                    "accuracy": result.hybrid.accuracy,
                    "precision": result.hybrid.precision,
                    "recall": result.hybrid.recall,
                    "f1": result.hybrid.f1,
                    "correct": result.hybrid.correct,
                    "total": result.hybrid.total,
                },
            },
            "improvement": {
                "hybrid_vs_rule": (
                    (result.hybrid.f1 - result.rule_only.f1) / max(result.rule_only.f1, 0.001) * 100
                ),
                "hybrid_vs_semantic": (
                    (result.hybrid.f1 - result.semantic_only.f1) / max(result.semantic_only.f1, 0.001) * 100
                ),
            },
            "details": result.hybrid.details,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))

        if args.save:
            with open(args.save, "w", encoding="utf-8") as f:
                json.dump(output, f, ensure_ascii=False, indent=2)
            print(f"\n结果已保存至: {args.save}")
    else:
        evaluator.print_report(result)
        print(f"  总耗时: {elapsed:.1f}s\n")

        # 如果混合方案优于规则引擎，给出简历文案建议
        if result.hybrid.f1 > result.rule_only.f1:
            improvement = (result.hybrid.f1 - result.rule_only.f1) / max(result.rule_only.f1, 0.001) * 100
            print(f"  [Resume] RAG增强方案相比纯规则引擎 F1 提升 {improvement:.0f}%\n")


if __name__ == "__main__":
    main()
