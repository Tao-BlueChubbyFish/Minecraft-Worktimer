"""一键生成发布包。

做的事：
1. 从 app/__init__.py 读当前版本号
2. 把 dist 里刚打好的 exe 复制进 <父目录>/exe启动版/（运行版永远是最新的）
3. 把源码（排除个人数据、缓存、打包中间产物）复制到 <父目录>/打包工程/发布/vX.Y/源码/
4. 写一份「上传步骤.txt」，里面写清这次要传什么

exe 只留两处：exe启动版（你双击运行的）+ 打包工程/dist（打包产物）。
发布目录里**不再放 exe 副本**，免得三份一样的文件不知道用哪个。

为什么不直接传整个项目：`config.json` / `data.json` 里是你的上班时间和加班记录，
传到公开仓库等于公开作息。这个脚本只带源码。

用法：双击 打包工程/一键发版.bat，或 `python tools/make_release.py`
"""
from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]        # 源码根（含 app/ main.py 那一层）
BASE = ROOT.parent                                # 同级目录：exe启动版 / 打包工程 / 发布

# 复制源码时要跳过的东西
SKIP_DIR = {"__pycache__", ".git", ".workbuddy", "build", "dist", ".venv", "venv"}
SKIP_FILE = {"config.json", "data.json", "crash.log"}
SKIP_SUFFIX = {".pyc", ".pyo", ".log", ".spec"}

REPO = "https://github.com/Tao-BlueChubbyFish/Minecraft-Worktimer"

# 版本主题名。规矩见 docs/功能规划-情绪价值.md：x.0 用重名（意象 + 文言），
# x.N（第二位）用轻名（两个字的日常语词）。发布标题按规范写成「MC 工时牌 v2.0：时之花」，
# 版本号后面用全角冒号——空格会和软件名糊成一片。
# **补丁版（x.y.Z，第三位）不取名**：沿用上一版的主题，标题只写版本号（2026-12-11 用户定）。
THEMES = {
    "1.0.0": "初火",
    "1.1.0": "时光",
    "1.2.0": "流年",
    "2.0.0": "时之花",
}


def read_version() -> tuple[str, str]:
    ns: dict = {}
    text = (ROOT / "app" / "__init__.py").read_text(encoding="utf-8")
    exec(compile(text, "__init__.py", "exec"), ns)          # 只读常量，安全
    return str(ns["__version__"]), str(ns["__version_label__"])


def copy_tree(src: Path, dst: Path) -> int:
    count = 0
    for item in src.rglob("*"):
        rel = item.relative_to(src)
        if any(part in SKIP_DIR for part in rel.parts):
            continue
        if item.is_dir():
            continue
        if item.name in SKIP_FILE or item.suffix in SKIP_SUFFIX:
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        count += 1
    return count


PACK_README = """{brand}

★ 拿到手先做这一件事：解压到一个单独的文件夹
   下载下来是一个 zip 包，右键「全部解压缩」，别在压缩包里直接双击。
   解压前先建个空文件夹，比如 D 盘新建「MC 工时牌」，把 zip 解压进去。
   里面的 exe 和两个 json 要一直待在一起，别把 exe 单独拖到桌面。

一、这是什么
   一块挂在桌面上的像素风工时牌。上班时间设一次，它自己计时，
   还差多久下班抬头就能看见；到点了会立一块木牌，问你要不要回家。
   不用注册、不用登录、不上传，时间只存在你自己电脑上。

二、第一步：下载 & 打开
   1. 只在这两个地方下，别处的可能是被人改动过的：
      GitHub：github.com/Tao-BlueChubbyFish/Minecraft-Worktimer
              （页面上 Releases 里最新那条，附件是 MCWorkTimer_{tag}.zip）
      蓝奏云：国内备用通道，链接和提取码写在 GitHub 那条发布页的正文里
              （换过链接也能在那边找到最新的，所以这里不写死）
   2. 解压，双击里面的 {exe}
   3. 如果弹出「已保护你的电脑」，点「更多信息」→「仍要运行」。
      这是没买签名证书的固定提示，不是中病毒。

三、界面认一认（就这几样）
   顶部草皮那行字 —— 软件名
   中间的大数字 —— 还剩多久；数字上面一行小字写着是等上班、等下班还是加班中
   数字下面的格子条 —— 今天的进度，格子走到头就到点
   条子中间的小旗 —— 午休开始的地方
   右上角齿轮 —— 所有设置都在这里（右键窗口叫出的也是同一个菜单）
   齿轮左边的小横线 —— 收进托盘，计时照跑

四、常用的三个操作
   1. 改上班时间
      点齿轮 →「工作时长设置…」，填上班、下班和午休。改完马上生效，
      已经记下的时间不动。忘了改也没事：双击窗口空白处能补录今天几点上班。
   2. 到点收工
      到点后条子镶一圈金边，空白处立起木牌，点它选「回家」或「再干会儿」。
      选「回家」会放烟花，今天就算结束。
   3. 看这周干了多少
      齿轮 →「牛马日常」→「本周工作时长…」，
      每天几点到几点、一共攒了多少都在里面。

五、想调得更顺手（可选，不做也不影响用）
   嫌占地方：齿轮 →「窗口尺寸」，能缩成只剩一条进度条
   不想总看见：点齿轮左边的小横线收进托盘，计时不停
   挡鼠标了：右键窗口，它会变半透明 3 秒，这期间能点到下面的东西

六、出问题先看这四条
   1. 双击没反应、像卡住了 —— 看系统托盘有没有它，
      有就是已经在跑了（只允许开一份）
   2. 记的时间不见了 —— 齿轮 →「打开数据文件夹」看还在不在；真没了就点
      「打开备份文件夹」，程序每天自动备份一份，留最近 30 天
   3. 打不开、一闪就没了 —— 八成还在压缩包里，先解压出来再双击
   4. 弹出一堆看不懂的报错 —— 别急着关窗口，拍张照发下面邮箱

七、安全提示 & 求助
   这个程序不注册账号、不收集信息、不上传任何东西，只在「检查更新」时
   访问一次下载页。你的时间就在 data.json 里，随时可以自己打开看。
   遇到 bug、有想法、哪里不好用，发邮件到 248929102@qq.com，
   写上版本号（{tag}）和当时在做什么，我看到会回。

八、小备注（记不住也没关系）
   · 升级：新 exe 放进原文件夹、删掉旧的，config.json 和 data.json 不要动
   · 想放桌面：右键 exe →「发送到」→「桌面快捷方式」，快捷方式随便挪
   · 唯一要避免的：把 exe 单独搬到别处，那样它会以为换了地方，重新记一份
   · 当前版本：{brand}
"""


def build_release_zip(exe: Path, out_dir: Path, tag: str, brand: str) -> Path | None:
    """打一个 zip 包：解压出来就是一个文件夹，exe 与两个 json 天然在一起。

    发单个 exe 时，用户从浏览器下载，文件多半落在桌面或「下载」里，
    数据也在那儿生成——桌面变脏、容易误删，而且他看不见记录在哪。
    压成 zip、里面套一层文件夹，解压就是独立的一摞，位置由用户选。

    内层文件夹故意不跟 zip 同名：Windows 的「全部解压缩」默认会建一个和 zip
    同名的目录，同名就会套出「版本包\\版本包\\exe」两层，看着像解压工具抽风。
    """
    if not exe.exists():
        return None
    folder = "MC 工时牌"                      # 解压后用户看到的那个目录
    zp = out_dir / f"MCWorkTimer_{tag}.zip"   # 下载页上的文件名，保持英文

    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, f"{folder}/{exe.name}")
        z.writestr(f"{folder}/使用说明.txt",
                   PACK_README.format(brand=brand, exe=exe.name, tag=tag))
    return zp


def main() -> int:
    version, label = read_version()
    tag = label if label.startswith("v") else f"v{label}"
    theme = THEMES.get(version, "")
    brand = f"MC 工时牌 {tag}" + (f"：{theme}" if theme else "")

    out = BASE / "打包工程" / "发布" / tag
    if out.exists():
        shutil.rmtree(out)
    src_dir = out / "源码"
    src_dir.mkdir(parents=True)

    n = copy_tree(ROOT, src_dir)

    # .gitignore：防止以后有人在本地误提交个人数据
    (src_dir / ".gitignore").write_text(
        "config.json\ndata.json\ncrash.log\n*.log\n__pycache__/\n*.pyc\ndist/\nbuild/\n*.spec\n",
        encoding="utf-8")

    # exe：从 dist 复制进「exe启动版」，运行版跟着发版一起更新
    exe_name = f"MCWorkTimer_{tag}.exe"
    dist_exe = BASE / "打包工程" / "dist" / exe_name
    run_dir = BASE / "exe启动版"
    run_dir.mkdir(exist_ok=True)
    run_exe = run_dir / exe_name
    if dist_exe.exists():
        shutil.copy2(dist_exe, run_exe)
        for old in run_dir.glob("MCWorkTimer_*.exe"):
            if old.name != exe_name:
                old.unlink()                 # 老版本的 exe 挪走，免得双击错文件
        exe_note = f"{run_exe}（{run_exe.stat().st_size / 1048576:.1f} MB）"
    elif run_exe.exists():
        exe_note = f"{run_exe}（旧文件，dist 里没找到这次打包的产物）"
    else:
        exe_note = f"⚠ 没找到 {exe_name}，先跑一次打包"

    pack = build_release_zip(run_exe, out, tag, brand)
    if pack:
        pack_note = f"{pack}（{pack.stat().st_size / 1048576:.1f} MB）"
    else:
        pack_note = f"⚠ 没打出 zip 包：{exe_name} 不在，先跑一次打包"

    (out / "上传步骤.txt").write_text(f"""{brand} 发布包

一、源码（拖拽上传）
 1. 打开 {REPO}
 2. Add file → Upload files
 3. 打开本文件夹里的「源码」，Ctrl+A 全选里面的东西，拖进网页
    ★ 拖里面的内容，不要拖「源码」文件夹本身，否则会多套一层目录
 4. Commit changes

二、先建「自动更新源」（给旧版自动更新用的 exe，别让人手动下）
 1. Releases → Create a new release
 2. Tag 固定填 update（不随版本变，已有就 Edit 或往那条里加附件）
 3. 标题：自动更新源 · 请勿手动下载
 4. ★ 勾上 Set as a pre-release（不勾就会抢走 latest，下载页会指错）
 5. 附件传这个 exe：{exe_note}
 6. Publish release

三、再建正式版（Latest，用户看到的就是这条）
 1. Releases → Create a new release
 2. Tag: {tag}    标题: {brand}
 3. 附件只传这个 zip（解压即得独立文件夹，exe 与 config/data 在一起）：{pack_note}
 4. Publish release
 5. 正文第一句写清：Windows 用户下载 MCWorkTimer_{tag}.zip，解压后双击里面的 exe
 6. 正文后面按「新做的 / 修掉的」列明细，每条说用户看到的现象；
    不许只写"详见 README"——下载页才是绝大多数人唯一会读的地方

四、版本文件 latest.json（版本变了才改）
 {{
   "version": "{version}",
   "url": "{REPO}/releases/latest",
   "asset": "{REPO}/releases/download/update/MCWorkTimer_{tag}.exe",
   "size": <exe 的字节数，不是 zip 的>
 }}

五、给自己的提醒
 · config.json / data.json 是个人数据，已经在「源码」里排除了
 · 程序里的「检查更新」读的就是 latest.json；asset 指 exe、size 用 exe 的字节，
   抄成 zip 的会让新版自己更新时一直报「文件不完整」
 · update 那条千万别标 Latest，否则 releases/latest 会跳到只有 exe 的页面
""", encoding="utf-8")

    print(f"发布包已生成：{out}")
    print(f"  源码 {n} 个文件")
    print(f"  exe  {exe_note}")
    print(f"  zip 包 {pack_note}")
    print(f"  版本 {version}（{tag}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
