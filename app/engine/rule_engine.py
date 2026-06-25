# -*- coding: utf-8 -*-
"""
规则引擎 —— 基于关键词匹配的加权评分系统
保留原有 RiskAnalyzer 全部功能，重构为模块化结构
"""

try:
    import zhconv

    def _to_simplified(text: str) -> str:
        return zhconv.convert(text, "zh-cn")
except ImportError:

    def _to_simplified(text: str) -> str:
        return text


# ==================== 诈骗检测规则定义 ====================

FRAUD_CATEGORIES = {
    "冒充公检法": {
        "weight": 10,
        "keywords": [
            "公安", "检察院", "法院", "警察", "警官", "涉嫌",
            "洗钱", "通缉令", "逮捕令", "安全账户", "冻结",
            "刑事", "办案", "协查", "保密", "配合", "转账",
            "不要挂电话", "安静的地方", "证明清白",
        ],
        "suggestion": (
            '公检法机关不会通过电话、QQ、微信办案，'
            '更不会要求转账至所谓的"安全账户"。'
            '接到此类电话请立即挂断，拨打110或前往就近派出所核实。'
        ),
        "icon": "gov",
    },
    "投资理财诈骗": {
        "weight": 9,
        "keywords": [
            "稳赚", "高收益", "内幕消息", "老师带单", "投资平台",
            "数字货币", "区块链", "理财", "涨停股", "牛股推荐",
            "荐股", "翻倍", "暴利", "躺赚", "财务自由",
            "投资群", "带单老师", "盈利截图",
        ],
        "suggestion": (
            '凡是承诺"稳赚不赔""高额回报"的都是诈骗。'
            '投资理财请选择银行、证券公司等正规金融机构，'
            '不要轻信网友推荐的投资项目。'
        ),
        "icon": "invest",
    },
    "贷款诈骗": {
        "weight": 8,
        "keywords": [
            "无抵押", "低利息", "快速放款", "保证金", "手续费",
            "验资费", "解冻费", "贷款", "借款", "下款",
            "额度", "信用贷款", "黑户可贷", "不看征信", "秒到账",
        ],
        "suggestion": (
            '正规贷款机构不会在放款前收取任何费用。'
            '以"保证金""手续费""解冻费"等名义要求先转账的均为诈骗。'
            '请通过银行等正规渠道办理贷款。'
        ),
        "icon": "loan",
    },
    "刷单返利诈骗": {
        "weight": 7,
        "keywords": [
            "刷单", "兼职刷单", "日赚", "佣金", "做任务",
            "垫付", "返利", "在家赚钱", "手机赚钱", "轻松赚钱",
            "点赞赚钱", "关注赚钱", "任务佣金", "连续任务",
        ],
        "suggestion": (
            '所有要求垫付资金的"刷单""做任务"都是诈骗。'
            '不要被前期小额返利所诱惑，最终会越陷越深、血本无归。'
        ),
        "icon": "task",
    },
    "冒充客服诈骗": {
        "weight": 8,
        "keywords": [
            "退款", "理赔", "客服", "订单异常", "备用金",
            "屏幕共享", "快递丢失", "质量问题", "双倍赔偿",
            "误开会员", "取消会员", "自动扣费", "关闭业务",
        ],
        "suggestion": (
            "接到自称电商/快递客服的电话，请通过官方APP或官网核实。"
            "不要开启屏幕共享功能，不要向对方提供的账户转账。"
        ),
        "icon": "service",
    },
    "杀猪盘/情感诈骗": {
        "weight": 6,
        "keywords": [
            "网恋", "博彩", "系统漏洞", "带你赚钱", "感情",
            "交友", "相亲", "恋爱", "见面礼金", "礼物",
            "知心", "缘分",
        ],
        "suggestion": (
            '网络交友请保持警惕。对方以恋爱为名引导投资、赌博或借款的，'
            '极有可能是"杀猪盘"诈骗。不要向未见过面的网友转账。'
        ),
        "icon": "romance",
    },
    "威胁恐吓诈骗": {
        "weight": 10,
        "keywords": [
            "绑架", "出事了", "你家人", "威胁", "恐吓",
            "不客气", "后果自负", "黑社会", "砍你", "不要报警",
            "我知道你家", "跟踪你",
        ],
        "suggestion": (
            "接到威胁恐吓电话请保持冷静，不要因恐惧而转账。"
            "第一时间拨打110报警，同时联系家人确认安全。"
        ),
        "icon": "threat",
    },
    "信息泄露风险": {
        "weight": 5,
        "keywords": [
            "身份证号", "银行卡号", "银行卡密码", "验证码",
            "短信验证码", "个人信息", "账号密码", "支付密码", "微信支付密码",
        ],
        "suggestion": (
            "切勿向任何人透露身份证号、银行卡号、密码、短信验证码等敏感信息。"
            "银行工作人员和公安机关绝不会索要你的密码和验证码。"
        ),
        "icon": "privacy",
    },
}

# 高危短语（单独命中即额外加分）
CRITICAL_PHRASES = [
    "安全账户", "转账汇款", "不要挂电话", "不要告诉任何人",
    "找个安静的地方", "配合调查", "证明你的清白",
    "把钱转过来", "马上转账", "把钱转到",
]

# 通用防诈提示
GENERAL_TIPS = [
    '接到陌生来电，做到不听、不信、不转账。',
    '如有疑问，可拨打全国反诈热线 96110 咨询。',
    '下载国家反诈中心APP，开启来电预警功能。',
    '遭遇诈骗后，第一时间拨打110并保存转账记录等证据。',
]


class RuleEngine:
    """基于关键词匹配的规则分析引擎"""

    def __init__(self, categories: dict = None, critical_phrases: list = None):
        self.categories = categories or FRAUD_CATEGORIES
        self.critical_phrases = critical_phrases or CRITICAL_PHRASES
        self.general_tips = GENERAL_TIPS

    def analyze(self, text: str) -> dict:
        """
        纯规则分析（不依赖 RAG）

        Returns:
            {
                "risk_score": int,       # 0-100 风险评分
                "risk_level": str,       # 高风险/中风险/低风险/无法判断
                "risk_color": str,       # 颜色代码
                "risk_icon": str,        # 图标标识
                "detected_categories": [{"name", "icon", "keywords", "count", "suggestion"}],
                "keywords_found": [...],
                "critical_found": [...],
                "suggestions": [...],
                "summary": str,
                "general_tips": [...],
            }
        """
        text = _to_simplified(text)

        # 空/过短文本
        if not text or len(text.strip()) < 3:
            return self._empty_result(
                "语音内容过短，无法进行有效的风险分析。",
                "请提供更长的通话语音进行分析。",
                "语音时长不足",
                "#9E9E9E",
                "?",
            )

        if len(text.strip()) < 10:
            return self._empty_result(
                "语音内容较短，分析结果仅供参考。",
                "语音内容较短，可能存在误判。",
                "语音时长较短",
                "#9E9E9E",
                "?",
            )

        detected = []
        all_keywords = []

        # 遍历所有类别进行关键词匹配
        for category_name, info in self.categories.items():
            found = [kw for kw in info["keywords"] if kw in text]
            if found:
                detected.append({
                    "name": category_name,
                    "icon": info["icon"],
                    "weight": info["weight"],
                    "keywords": found,
                    "count": len(found),
                    "suggestion": info["suggestion"],
                })
                all_keywords.extend(found)

        # 高危短语
        critical_found = [p for p in self.critical_phrases if p in text]

        # 评分
        if not detected:
            return self._empty_result(
                "未检测到明显诈骗特征。",
                "该通话内容未发现电信诈骗的典型特征，属于正常通话。",
                "安全",
                "#4CAF50",
                "safe",
            )

        weighted_score = sum(d["weight"] * d["count"] for d in detected)
        weighted_score += len(critical_found) * 3
        risk_score = min(100, round(weighted_score * 0.9))

        # 风险等级
        if risk_score >= 55:
            risk_level, risk_color, risk_icon = "高风险", "#F44336", "danger"
        elif risk_score >= 25:
            risk_level, risk_color, risk_icon = "中风险", "#FF9800", "warning"
        else:
            risk_level, risk_color, risk_icon = "低风险", "#FFC107", "low"

        suggestions = [d["suggestion"] for d in detected]

        cats_str = "、".join(d["name"] for d in detected)
        if risk_score >= 60:
            summary = (
                f"该通话高度疑似诈骗电话！检测到 {cats_str} "
                f"等典型诈骗特征，强烈建议立即挂断并拨打110报警。"
            )
        elif risk_score >= 30:
            summary = (
                f"该通话存在可疑特征，涉及 {cats_str} 等方面。"
                f"建议提高警惕，不要轻信对方说辞。"
            )
        else:
            summary = (
                f"该通话含有少量风险词汇 ({cats_str})，"
                f"整体风险较低，但仍建议保持警惕。"
            )

        return {
            "risk_score": risk_score,
            "risk_level": risk_level,
            "risk_color": risk_color,
            "risk_icon": risk_icon,
            "detected_categories": [
                {"name": d["name"], "icon": d["icon"], "keywords": d["keywords"], "count": d["count"]}
                for d in detected
            ],
            "keywords_found": list(set(all_keywords)),
            "critical_found": critical_found,
            "suggestions": suggestions,
            "summary": summary,
            "general_tips": self.general_tips,
        }

    @staticmethod
    def _empty_result(suggestions_text, summary, risk_level_text, color, icon):
        return {
            "risk_score": 0,
            "risk_level": "无法判断" if "无法" in risk_level_text else risk_level_text,
            "risk_color": color,
            "risk_icon": icon,
            "detected_categories": [],
            "keywords_found": [],
            "critical_found": [],
            "suggestions": [suggestions_text],
            "summary": summary,
            "general_tips": GENERAL_TIPS,
        }
