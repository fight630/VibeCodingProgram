"""
测试样本生成脚本
使用 edge-tts（微软免费TTS）生成3段中文语音样本，模拟不同风险等级的通话内容。

使用方法：
    python generate_samples.py

生成的音频将保存到 test_samples/ 目录：
    - sample1_high_risk.wav   高风险：冒充公检法诈骗
    - sample2_medium_risk.wav 中风险：投资理财诈骗
    - sample3_low_risk.wav    低风险：正常家庭通话

如果 edge-tts 安装失败，可自行录制或使用在线TTS工具生成。
"""

import asyncio
import os
import sys

# Fix Windows GBK encoding issue with emoji characters
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# 样本脚本
SAMPLES = [
    {
        "filename": "sample1_high_risk.wav",
        "label": "高风险样例：冒充公检法",
        "text": (
            "你好，我是市公安局的张警官，警号零五二八。"
            "你的身份证在北京市朝阳区涉嫌一起重大洗钱案件，"
            "目前我们已对你发出通缉令。"
            "为了证明你的清白，请你配合我们调查。"
            "现在找一个安静的地方，不要挂断电话，也不要告诉任何人。"
            "你需要把银行卡里的钱转到我们的安全账户进行资金验证，"
            "验证通过后资金会全额返还。"
            "请把你的银行卡号和密码告诉我。"
        ),
    },
    {
        "filename": "sample2_medium_risk.wav",
        "label": "中风险样例：投资理财诈骗",
        "text": (
            "您好，我是鼎丰投资公司的理财顾问小李。"
            "我们公司最近推出了一款数字货币投资项目，"
            "有内幕消息，保证稳赚不赔，月收益率可以达到百分之三十以上。"
            "我们群里有专业老师带单操作，很多客户都已经赚了几十万了。"
            "您只需要下载我们的投资平台APP，先充值一万元就可以开始操作了。"
            "机会难得，建议您今天就加入，错过了就太可惜了。"
        ),
    },
    {
        "filename": "sample3_low_risk.wav",
        "label": "低风险样例：正常家庭通话",
        "text": (
            "喂，小明啊，今天晚上有空回来吃饭吗？"
            "你妈做了你最爱吃的红烧肉，还炖了排骨汤。"
            "对了，你下班路上记得买点水果回来，买点苹果和香蕉就行。"
            "还有你爸说最近天气热了，让你多喝水，别老在外面吃外卖。"
            "晚上七点开饭，你早点回来啊。"
        ),
    },
]


async def generate_sample(text: str, output_path: str, voice: str = "zh-CN-XiaoxiaoNeural"):
    """使用 edge-tts 生成语音"""
    import edge_tts

    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)
    print(f"  [OK] Generated: {output_path}")


async def main():
    samples_dir = os.path.join(os.path.dirname(__file__), "test_samples")
    os.makedirs(samples_dir, exist_ok=True)

    print("=" * 60)
    print("[Anti-Fraud Voice Risk Analysis - Sample Generator]")
    print("=" * 60)
    print(f"Output dir: {samples_dir}")
    print(f"Sample count: {len(SAMPLES)}")
    print()

    for i, sample in enumerate(SAMPLES, 1):
        output_path = os.path.join(samples_dir, sample["filename"])
        print(f"[{i}/{len(SAMPLES)}] Generating: {sample['label']}")
        print(f"  Text preview: {sample['text'][:50]}...")
        try:
            await generate_sample(sample["text"], output_path)
        except Exception as e:
            print(f"  [FAIL] Generation failed: {e}")
            print(f"  [TIP] Please check network connection (edge-tts requires internet)")
            continue

    print()
    print("=" * 60)
    print("[DONE] Samples generated!")
    print(f"Location: {samples_dir}")
    print("Start project: python app.py")
    print("Then visit: http://localhost:5000")
    print("=" * 60)


if __name__ == "__main__":
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        print("[FAIL] edge-tts not installed. Run: pip install edge-tts")
        sys.exit(1)

    asyncio.run(main())
