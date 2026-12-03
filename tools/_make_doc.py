# -*- coding: utf-8 -*-
"""生成《更新文档-v2.0.docx》（开发自检 / 重出文档用，不进打包）。

    python tools/_make_doc.py

配图来自 %TEMP% 下的三张截图（标准档、英文档、迷你档），缺图会在文档里标出来。
"""

from __future__ import annotations

import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

TEMP = os.environ.get("TEMP") or r"C:\Users\24892\AppData\Local\Temp"
PIC_MAIN = os.path.join(TEMP, "doc_v20_main.png")
PIC_EN = os.path.join(TEMP, "doc_v20_en.png")
PIC_MINI = os.path.join(TEMP, "doc_v20_mini.png")
# 输出到兄弟目录「文档/」。用相对推导，**别写死 D:\小房间**：
# 交接副本或换台机器时，写死的路径会把文档塞回原作者电脑上。
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # → Python版/
OUT = os.path.normpath(os.path.join(_ROOT, "..", "文档", "更新文档-v2.0.docx"))

doc = Document()
sec = doc.sections[0]
sec.left_margin = Cm(2.6)
sec.right_margin = Cm(2.6)
sec.top_margin = Cm(2.2)
sec.bottom_margin = Cm(2.2)

st = doc.styles["Normal"]
st.font.name = "微软雅黑"
st.font.size = Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
st.paragraph_format.line_spacing = 1.45
st.paragraph_format.space_after = Pt(6)

GREEN = RGBColor(0x3F, 0x6B, 0x24)
GREY = RGBColor(0x66, 0x66, 0x66)


def title(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(text)
    r.font.size = Pt(22)
    r.font.bold = True
    r.font.color.rgb = GREEN


def sub(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(16)
    r = p.add_run(text)
    r.font.size = Pt(9.5)
    r.font.color.rgb = GREY


def h1(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    r.font.size = Pt(15)
    r.font.bold = True
    r.font.color.rgb = GREEN


def para(text):
    doc.add_paragraph().add_run(text)


def bullet(text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.left_indent = Cm(0.9)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.4
    p.add_run(text)


def lead(text):
    """题记：一句话说清这一版的魂，排在标题下面。"""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(14)
    r = p.add_run(text)
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = GREEN


def pic(path, caption, width=15.2):
    if not path or not os.path.exists(path):
        para("（缺图：%s）" % path)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(path, width=Cm(width))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.space_after = Pt(14)
    r = c.add_run(caption)
    r.font.size = Pt(9)
    r.font.color.rgb = GREY


title("MC 工时牌 v2.0 更新说明：时之花")
sub("一个放在桌面角落的像素风工时小牌子　·　2026-12-01")
lead("进度走一格，草长一寸，花开一朵。")

para("这一版从 v1.4 直接跳到 2.0。名字叫「时之花」——不是因为好看，"
     "是因为它本来就靠花开表示时间：那根进度条走完，草就长满，花就开遍。")
para("下面是这一版动了的地方。全部都只在“窗上看到什么”这一层，"
     "你记的上班时间、加班记录、统计口径，一个都没变。")

pic(PIC_MAIN, "图 1　v2.0 的样子：太阳在天上走，云量跟着天气变，天上的颜色是一整片渐变")

h1("一、窗上那片天，现在会走了")
para("上一版的天是死的：底色分三段，云的数量四季一个样，只有颜色深浅不同。这一版它活过来了。")
bullet("有了太阳。白天从左边升起、右边落下，按钟点走。它画在云后面，所以云会从它前面飘过去。")
bullet("云量跟着天气变。晴天只飘几朵，阴天铺满，下雨下雪更密。以前四种天气云一样多，"
       "看着像同一片天换了滤镜。")
bullet("天色的过渡不再是一段一段的色块，改成逐行取色，从上到下一整片渐变。")
bullet("大雨换成短促的斜线：整条雨丝顺着倾角往下落，不再“画斜的、直着掉”。"
       "帧率调低时也不会一格一格地抖了。小雨加了一点风，不再排成整齐的竖列。")
bullet("秋天的落叶换成 4×4 的点阵叶子，有轮廓也有一道叶脉，翻面时会换成镜像那一版。"
       "以前是一条三格宽的纯色横条，远看和雨丝只差颜色。")

h1("二、迷你档：只剩一条")
para("以前最小是「小档」，还有面板、数字、每日一句。现在多了一个更小的：整窗就一条进度条，"
     "没有边框、没有数字，摆在任务栏边上就是一条草。")
para("鼠标移进去，左上角会浮出一行剩余时间（比如「还有 3:00」），移开就收。"
     "右键菜单、托盘、收工提醒全都还在，只是不占地方。")
para("顺带修了两个毛病：条子和屏幕边缘之间原来留着一条缝，现在四周都贴住；"
     "切到迷你档关掉再打开，会变回标准档——现在它会记住你用的是哪一档。")
pic(PIC_MINI, "图 2　迷你档：只剩一条进度条，鼠标放上去才显示剩余时间", width=15.2)

h1("三、两种语言")
para("整个界面都能切中文 / English：菜单、弹窗、托盘提示、任务栏标题、每日一句全在内。"
     "右键菜单 →「系统」→「语言」，点一下立刻换，不用重启。")
para("英文的每日一句不是把中文翻过去，是按英文习惯另写的一组；"
     "米哈游那些台词只收“官方英文原文确实存在、且能在一行里放得下”的十条——"
     "宁可少，也不给一句看着像翻译的假台词。")
pic(PIC_EN, "图 3　英文界面：同一片草地，同一套像素字")

h1("四、真实天气：填错了当场就知道")
para("上一版填地名是“盲填”：填完保存，它认成哪儿你并不知道。这一版把结果摊开给你看。")
bullet("输入框下面会实时告诉你识别结果：「已识别：浙江 杭州」。认错了，改一个字它会重查。")
bullet("查不到会直说「查不到这个地名，换成英文或加「市」」，不会再默默退回随机天气。")
bullet("保存之后，顶栏会亮八秒「天气取自 浙江 杭州」，一眼就能看出认的是不是你要的地方。")
bullet("支持的地名更多了：中文、日文汉字、带变音符的拉丁字母（München、Kraków），"
       "以及俄文、阿拉伯文、泰文——以前这几种一律查不到。")
bullet("顺手修了一个烦人的 bug：每次重新设置上班时间，真实天气都会被悄悄关掉。现在不会了。")
para("另外提醒一句：这套地名库收的是“写法”不是“读音”，所以假名（とうきょう）和韩文（서울）查不到，"
     "写 Tokyo、Seoul 就行。中文译名覆盖也不全：大阪、纽约查不到，东京会落到江苏的同名小村——"
     "填英文或拼音最稳。")

h1("五、不会再把记录弄丢")
para("这件事以前靠自觉：程序、设置、数据三个文件都放在 exe 旁边，你把 exe 拖到别处，"
     "它就当你是新用户，从零开始记。这一版补了两道。")
bullet("下载的是一个 zip 包，解压出来就是一个独立文件夹，三个文件天生在一起。"
       "想在桌面留入口，右键 exe →「发送到」→「桌面快捷方式」，快捷方式随便挪。")
bullet("每天自动把记录和设置备份一份到系统目录，留最近 30 天。记录不见了、"
       "或者文件被改坏了，下次启动会自动从最近一份恢复，顶栏会告诉你「已从 12-01 备份恢复」。")
bullet("右键菜单 →「系统」里多了两项：「打开数据文件夹」「打开备份文件夹」。"
       "想知道自己的记录存在哪、想手动拷一份，点开就有。")

h1("六、台词按官方原文校过")
para("这一版把中文台词池里能查到的句子逐条对照了官方语音和文本，改了八处用字，删掉三条查无出处的。")
bullet("「时间使之发芽」不是「使其」；「人情长存」不是「常存」；「偶遇之物」不是「偶得」。")
bullet("「总有地上的生灵，敢于面对雷霆的威光」——原来漏了「地上的」，「直面」也应该是「面对」。")
bullet("「若知是梦何须醒」后面还有一句「不比真如一相会」；「一无所有？或者，赢下所有！」是问句。")
bullet("「我将，点燃星海」——「点燃大海」是成就名，不是台词。")

h1("七、升级怎么升")
bullet("用 exe 的：把新 exe 放进原来那个文件夹，删掉旧的。config.json（设置）和 data.json（工时数据）"
       "不要动，它们会被原样接着用。")
bullet("程序名和 exe 名字没变，还是 MCWorkTimer_v2.0.exe；新旧两个版本不会同时运行"
       "（会互相拦），所以关掉旧的再开新的就行。")
bullet("用源码的：替换 app 文件夹和 main.py，配置照旧能用。")
bullet("如果之前开过「开机自启」，升级后它会自动指向新位置，不用重新勾。")

os.makedirs(os.path.dirname(OUT), exist_ok=True)
doc.save(OUT)
print("已生成：", OUT)
