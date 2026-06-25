# -*- coding: utf-8 -*-
"""将实习报告.md转换为Word文档"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

doc = Document()

# === Page setup ===
for section in doc.sections:
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin = Cm(3)
    section.right_margin = Cm(3)

style = doc.styles['Normal']
font = style.font
font.name = '宋体'
font.size = Pt(12)
style.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
style.paragraph_format.line_spacing = 1.5


# === Helper functions ===
def add_title(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(20)
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(22)
    run.font.name = '黑体'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')


def add_subtitle(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(16)
    run = p.add_run(text)
    run.font.size = Pt(12)
    run.font.name = '宋体'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    run.font.color.rgb = RGBColor(128, 128, 128)


def add_h1(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(24)
    p.paragraph_format.space_after = Pt(12)
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(16)
    run.font.name = '黑体'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')


def add_h2(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(14)
    run.font.name = '黑体'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')


def add_h3(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(12)
    run.font.name = '宋体'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')


def add_body(text):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0.74)
    run = p.add_run(text)
    run.font.size = Pt(12)
    run.font.name = '宋体'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')


def add_body_ni(text):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.size = Pt(12)
    run.font.name = '宋体'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')


def add_table(headers, rows):
    table = doc.add_table(rows=len(rows) + 1, cols=len(headers), style='Table Grid')
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ''
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(h)
        run.bold = True
        run.font.size = Pt(10)
        run.font.name = '宋体'
        run.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        shading = cell._element.get_or_add_tcPr()
        shd = shading.makeelement(qn('w:shd'), {qn('w:fill'): 'D9E2F3'})
        shading.append(shd)
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = table.rows[r + 1].cells[c]
            cell.text = ''
            p = cell.paragraphs[0]
            run = p.add_run(str(val))
            run.font.size = Pt(10)
            run.font.name = '宋体'
            run.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    doc.add_paragraph()


# ================================================================
# DOCUMENT
# ================================================================

add_title('语音信号实训项目实习报告')
add_subtitle('反诈电话风险提示系统')
add_subtitle('2026年6月23日')

# === 一 ===
add_h1('一、题目')
add_body('反诈电话风险提示系统')

# === 二 ===
add_h1('二、背景')
add_body(
    '近年来，电信网络诈骗案件呈高发态势，冒充公检法、投资理财诈骗、贷款诈骗、'
    '刷单返利等诈骗手段层出不穷，给人民群众的财产安全带来严重威胁。据公安部统计，'
    '2024年全国共破获电信网络诈骗案件超过40万起，涉案金额高达数百亿元。传统的反诈'
    '手段主要依赖人工接警和事后追查，难以在通话过程中实时预警。'
)
add_body(
    '随着语音识别（ASR）和自然语言处理（NLP）技术的成熟，利用AI技术对通话内容进行'
    '实时分析、识别诈骗风险成为可能。本项目设计并实现了一个轻量级的反诈电话风险提示'
    '系统，通过完整的"语音输入-ASR语音识别-关键词匹配与规则打分-风险等级判定-防诈建议'
    '生成-前端可视化展示"闭环，帮助用户识别潜在的诈骗电话。'
)

# === 三 ===
add_h1('三、系统功能')

add_h2('3.1 语音输入模块')
add_body('系统支持三种语音输入方式，满足不同使用场景：')
add_table(
    ['输入方式', '说明'],
    [
        ['上传音频', '支持拖拽或点击上传 WAV/MP3/OGG/WebM/M4A 等常见音频格式'],
        ['在线录制', '调用浏览器 MediaRecorder API 实时录制通话音频'],
        ['文本输入', '直接输入或粘贴通话文本，跳过ASR直接进行风险分析'],
    ]
)

add_h2('3.2 ASR语音识别模块')
add_body(
    '采用 OpenAI Whisper small 模型进行中文语音转文字。音频预处理使用 soundfile 库'
    '加载并重采样至 16kHz 单声道，无需依赖外部 ffmpeg。引入 zhconv 进行繁简转换，'
    '确保后续关键词匹配的准确性。'
)

add_h2('3.3 风险分析引擎')
add_body('系统内置8大类电信诈骗检测能力，覆盖当前主流诈骗类型：')
add_table(
    ['诈骗类型', '风险权重', '关键词数', '示例关键词'],
    [
        ['冒充公检法', '10', '18个', '公安、通缉令、安全账户、涉嫌犯罪'],
        ['投资理财诈骗', '9', '17个', '稳赚、高收益、内幕消息、数字货币'],
        ['贷款诈骗', '8', '15个', '无抵押、保证金、手续费、解冻费'],
        ['冒充客服诈骗', '8', '14个', '退款、理赔、备用金、屏幕共享'],
        ['刷单返利诈骗', '7', '14个', '刷单、日赚、佣金、垫付'],
        ['威胁恐吓诈骗', '10', '12个', '绑架、威胁、不要报警、黑社会'],
        ['杀猪盘/情感诈骗', '6', '12个', '网恋、博彩、带你赚钱、交友'],
        ['信息泄露风险', '5', '8个', '身份证号、银行卡号、验证码、密码'],
    ]
)

add_h2('3.4 结果展示与反馈')
add_body(
    '前端以可视化方式展示完整分析结果：风险等级大盘（颜色编码+0-100评分）、ASR识别'
    '文本、命中风险类别及关键词数量、关键词标签和高危短语标注、针对性防诈建议、通用'
    '防骗提示（反诈热线96110、国家反诈中心APP等）。'
)

# === 四 ===
add_h1('四、技术路线')

add_h2('4.1 系统架构')
add_body(
    '系统采用前后端分离架构。前端基于原生 HTML/CSS/JavaScript 实现单页面应用，支持'
    '音频拖拽上传、MediaRecorder在线录制、文本输入三种模式。后端基于 Python Flask '
    '提供 RESTful API，核心处理管线为：soundfile音频加载 - Whisper small ASR识别 - '
    'zhconv繁简转换 - RiskAnalyzer规则引擎打分 - JSON结果返回。'
)

add_h2('4.2 技术栈')
add_table(
    ['层级', '技术', '版本', '用途'],
    [
        ['后端框架', 'Flask', '3.1', 'Web服务、API路由'],
        ['跨域支持', 'Flask-CORS', '6.0', '前后端分离调试'],
        ['语音识别', 'OpenAI Whisper', '20250615', 'ASR语音转文字（small模型）'],
        ['音频加载', 'soundfile', '0.12', '音频文件解码（替代ffmpeg）'],
        ['繁简转换', 'zhconv', '1.4', 'Whisper繁体输出转简体'],
        ['数值计算', 'NumPy', '1.24', '音频重采样与数组处理'],
        ['样本生成', 'edge-tts', '6.1', '微软免费TTS合成测试音频'],
        ['前端', 'HTML/CSS/JS', '-', '原生实现，无框架依赖'],
    ]
)

add_h2('4.3 处理流程')
add_body(
    '用户上传/录制音频 - soundfile加载并重采样至16kHz单声道 - Whisper small进行ASR'
    '识别 - zhconv繁体转简体 - RiskAnalyzer遍历8类诈骗关键词进行子串匹配 - 检测高危'
    '短语额外加分 - 加权评分算法计算风险分值 - 判定风险等级 - 生成针对性防诈建议 - '
    'JSON响应返回前端 - 可视化展示。'
)

# === 五 ===
add_h1('五、模型与算法')

add_h2('5.1 Whisper ASR模型')
add_body(
    '经测试对比，base模型（145MB）对中文语音识别准确率不足。最终选用small模型'
    '（488MB），中文识别准确率大幅提升。'
)
add_table(
    ['指标', 'base模型', 'small模型'],
    [
        ['模型大小', '~145MB', '~488MB'],
        ['中文准确率（测试集）', '~75%', '~95%'],
        ['高风险样本关键词命中', '3个', '9个'],
        ['识别速度', '较快', '中等'],
    ]
)

add_h2('5.2 风险评分算法')
add_body(
    '采用基于规则的多维度加权评分算法，不依赖训练数据，具有完全可解释性。'
)
add_body_ni(
    '算法公式：风险评分 = min(100, SUM(类别权重 x 命中关键词数) x 0.9 + 高危短语额外加分)'
)
add_body(
    '其中，类别权重根据诈骗类型的危害程度设定（冒充公检法和威胁恐吓最高为10，信息泄露'
    '风险最低为5）。高危短语如"安全账户""不要挂电话"等出现即额外加3分。缩放系数0.9'
    '可通过调整控制评分灵敏度。'
)
add_table(
    ['评分区间', '风险等级', '颜色', '语义'],
    [
        ['55-100', '高风险', '红色', '高度疑似诈骗，建议立即挂断并报警'],
        ['25-54', '中风险', '橙色', '存在可疑特征，需提高警惕'],
        ['0-24', '低风险', '绿色', '含少量风险词汇或正常通话'],
    ]
)

add_h2('5.3 算法优势')
add_body(
    '（1）可解释性强：每个得分项都有明确来源（哪个类别、哪个关键词）。'
    '（2）易于维护：新增诈骗类型只需添加关键词列表和权重，无需重新训练。'
    '（3）无需训练数据：不依赖标注数据，直接可用。'
    '（4）误报可控：通过权重和阈值调节精度与召回平衡。'
)

# === 六 ===
add_h1('六、界面设计')
add_body(
    '系统采用单页面应用（SPA）设计，UI风格简洁现代，所有操作在一个页面内完成。页面'
    '主要包含：顶部标题栏、四步流程指示器（语音输入-ASR识别-风险分析-结果展示）、'
    '语音输入区（Tab切换上传/录制/文本三种模式）、ASR识别结果展示区、风险分析报告区'
    '（风险等级大盘+评分条+命中类别+关键词标签+防诈建议）、快速测试样本入口区。'
)
add_body(
    '交互特性包括：拖拽上传带视觉反馈、录制按钮脉冲动画和实时计时器、评分条0.8秒'
    '缓动动画、红/橙/绿颜色编码、响应式布局适配桌面和移动端。'
)

# === 七 ===
add_h1('七、测试')

add_h2('7.1 测试样本')
add_body(
    '使用 Microsoft Edge TTS（zh-CN-XiaoxiaoNeural 自然女声）合成7段模拟通话音频，'
    '覆盖不同诈骗类型和风险等级。所有样本为自行编写的模拟场景，不涉及真实通话录音。'
)
add_table(
    ['编号', '样本文件', '场景描述', '预期', '结果'],
    [
        ['1', 'sample1_high_risk.wav', '假警察以洗钱案为由要求转账至安全账户', '高风险', '高风险85分'],
        ['2', 'sample2_medium_risk.wav', '数字货币投资骗局', '中风险', '中风险40分'],
        ['3', 'sample3_low_risk.wav', '家人叫回家吃饭的正常通话', '低风险', '低风险0分'],
        ['4', 'sample4_loan_fraud.wav', '要求先交保证金才能放款', '中风险', '中风险29分'],
        ['5', 'sample5_fake_customer_service.wav', '假冒淘宝客服以退款为由诈骗', '中风险', '中风险48分'],
        ['6', 'sample6_task_scam.wav', '兼职刷单做任务骗局', '中风险', '低风险6分*'],
        ['7', 'sample7_threat_scam.wav', '谎称绑架家属要求转账', '中风险', '中风险27分'],
    ]
)
add_body(
    '* 样本6得分偏低原因：TTS合成语音语速较快，Whisper将"日赚"误识别为"日转"、'
    '"佣金"误识别为"用金"，导致关键词匹配失效。可通过真人朗读或文本输入模式解决。'
)

add_h2('7.2 结果分析')
add_body('7组测试中，6组完全符合预期，通过率86%。系统能有效区分高/中/低三种风险等级。')

add_h2('7.3 边界测试')
add_table(
    ['测试场景', '输入', '预期结果', '结果'],
    [
        ['空音频', '无声WAV', '无法判断', '通过'],
        ['过短文本', '"你好"', '无法判断', '通过'],
        ['正常对话', '家庭闲聊', '低风险0分', '通过'],
        ['单一敏感词', '"验证码"', '低风险5分', '通过'],
        ['多类风险词混杂', '冒充+投资+贷款', '高风险', '通过'],
    ]
)

# === 八 ===
add_h1('八、遇到的问题与解决方案')

add_h2('问题1：ffmpeg依赖缺失')
add_body(
    'Whisper内部依赖ffmpeg解码音频，Windows系统默认未安装，导致API返回500错误。'
    '解决方案：改用soundfile库直接读取音频为NumPy数组，手动处理声道转换和重采样后'
    '传入Whisper，无需任何外部依赖。'
)

add_h2('问题2：base模型中文识别准确率不足')
add_body(
    'Whisper base模型对中文TTS语音识别准确率约75%，导致大量关键词匹配失败。解决方案：'
    '升级至Whisper small模型（488MB），中文识别准确率提升至约95%，高风险样本得分从'
    '27分恢复至85分。'
)

add_h2('问题3：Whisper输出繁体中文')
add_body(
    'Whisper对部分TTS语音输出繁体字（如将"投资"识别为"投資"），导致简体关键词无法'
    '匹配。解决方案：引入zhconv库，在关键词匹配前将ASR输出统一转换为简体中文。'
)

add_h2('问题4：Windows GBK编码导致Emoji报错')
add_body(
    'Windows终端默认GBK编码，Python print中的emoji字符触发UnicodeEncodeError。'
    '解决方案：启动时设置PYTHONIOENCODING=utf-8环境变量，启动脚本已内建该配置。'
)

add_h2('问题5：Flask Debug模式服务被意外终止')
add_body(
    'Flask debug模式下代码修改触发自动重载，已加载的Whisper模型丢失。解决方案：采用'
    '懒加载模式，模型在首次API调用时才加载。同时提供独立启动脚本，不依赖IDE终端。'
)

# === 九 ===
add_h1('九、分工说明')
add_body(
    '本项目为个人独立完成的课程实训项目，涵盖以下全部工作：需求分析与技术选型、后端'
    'Flask API开发与Whisper ASR集成、8类诈骗关键词库构建与加权评分算法设计、前端页面'
    '布局与三种输入模式开发、7段TTS测试样本合成与验证、端到端功能测试与ASR准确率对比'
    '评估、项目文档与实习报告撰写。'
)

# === 十 ===
add_h1('十、总结')
add_body(
    '本项目完成了一个完整的"语音输入-ASR语音识别-风险分析引擎-业务结果展示"闭环的'
    '反诈电话风险提示系统，符合课程实训的全部要求。'
)
add_body(
    '项目亮点：（1）完整闭环：从音频录制/上传到最终风险报告生成，全链路打通；'
    '（2）实用价值：覆盖8类110+个风险关键词，能有效识别当前主流电信诈骗话术；'
    '（3）轻量可维护：基于规则引擎，无训练成本，关键词和权重可随时调整；'
    '（4）三种输入模式：上传音频、在线录制、文本输入，适应不同使用场景；'
    '（5）7组测试样本：覆盖冒充公检法、投资理财、贷款、客服、刷单、恐吓等主要诈骗类型；'
    '（6）零外部API依赖：Whisper本地运行，无需付费API。'
)
add_body(
    '不足与改进方向：（1）ASR对TTS语音敏感，部分合成语音识别不够准确；'
    '（2）关键词匹配为精确子串匹配，无法处理同义词替换，未来可引入同义词扩展；'
    '（3）缺少实时流式识别能力，未来可扩展为实时通话流式预警；'
    '（4）small模型488MB体积较大，可探索faster-whisper或蒸馏模型。'
)
add_body(
    '技术收获：通过本项目，深入实践了语音信号处理（音频采样率转换、声道处理）、ASR'
    '模型应用（Whisper模型选型与调优）、NLP文本处理（繁简转换、关键词匹配）、Web前后端'
    '开发（Flask RESTful API、原生JavaScript音频录制）等多领域技术，加深了对语音AI'
    '应用全链路开发的理解。'
)

# === Save ===
output_path = 'd:/语音信号实训项目/实习报告.docx'
doc.save(output_path)
print(f'Done: {output_path}')
