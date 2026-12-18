"""用 GitHub REST API 发布（git push 走不通时的替代路径）。

github.com 主站在国内经常被重置，`git push` 会报 schannel/SSL 错误或
"CONNECT tunnel failed 502"；api.github.com 和 uploads.github.com 通常还能通。
所以这里不碰 git 协议，直接用 Git Data API 造一个 commit：

  blobs → tree → commit → 移动 main 指针

用法（在 Python版/ 下）：
    python tools/_gh_publish.py source     # 只推源码
    python tools/_gh_publish.py release    # 只建 Release 并传附件
    python tools/_gh_publish.py all
"""
from __future__ import annotations

import base64
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from make_release import THEMES, read_version

ROOT = Path(__file__).resolve().parents[1]
BASE_DIR = ROOT.parent
TOKEN_FILE = BASE_DIR / ".gh_token.txt"
OWNER = "Tao-BlueChubbyFish"
REPO = "Minecraft-Worktimer"
API = "https://api.github.com"
UPLOAD = "https://uploads.github.com"

VERSION, TAG = read_version()                  # 2.0.2 / v2.0.2
THEME = THEMES.get(VERSION, "")
BRAND = f"MC 工时牌 {TAG}" + (f"：{THEME}" if THEME else "")

# 蓝奏云每传一次 zip 就换一个链接，发版前改这两行
CN_URL = "https://wwbpm.lanzoue.com/i7aFi4k4wrqj"
CN_CODE = "h5n0"

# 只传源码：打包工程/发布/vX.Y/源码 是 make_release.py 生成的发布快照
# （已排除个人数据、打包中间产物）。不要直接传本地 git 仓库里的内容——
# 那里面有 打包工程/、更新文档 docx、根级页面，传上去仓库会变乱。
SRC = BASE_DIR / "打包工程" / "发布" / TAG / "源码"
DIST_EXE = BASE_DIR / "打包工程" / "dist" / f"MCWorkTimer_{TAG}.exe"
ZIP = BASE_DIR / "打包工程" / "发布" / TAG / f"MCWorkTimer_{TAG}.zip"


def token() -> str:
    if not TOKEN_FILE.exists():
        raise SystemExit(
            f"没有发布令牌：{TOKEN_FILE}\n"
            "这个文件不在仓库里（.gitignore 排除），交接副本也不会带。\n"
            "没有它就只能手工上传，或者向原作者要一个令牌。")
    return TOKEN_FILE.read_text(encoding="utf-8").strip()


def api(method: str, path: str, payload=None, raw: bytes | None = None,
        ctype: str = "application/json", timeout: int = 120):
    url = path if path.startswith("http") else API + path
    if raw is not None:
        body = raw
    elif payload is not None:
        body = json.dumps(payload).encode()
    else:
        body = None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", f"token {token()}")
    req.add_header("Accept", "application/vnd.github+json")
    if body is not None:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = r.read().decode("utf-8", "replace")
            return json.loads(text) if text.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise SystemExit(f"HTTP {e.code} {method} {url}\n{detail}") from None


def local_files() -> dict[str, tuple[str, str]]:
    """路径 -> (git 模式, 绝对路径)，取自发布用的源码快照。"""
    if not SRC.exists():
        raise SystemExit(f"没有源码快照：{SRC}\n先跑 python tools/make_release.py")
    files = {}
    for p in sorted(SRC.rglob("*")):
        if p.is_file():
            files[p.relative_to(SRC).as_posix()] = ("100644", str(p))
    return files


def make_blob(abs_path: str) -> str:
    data = Path(abs_path).read_bytes()
    res = api("POST", f"/repos/{OWNER}/{REPO}/git/blobs",
              {"content": base64.b64encode(data).decode(), "encoding": "base64"})
    return res["sha"]


def push_source() -> None:
    ref = api("GET", f"/repos/{OWNER}/{REPO}/git/ref/heads/main")
    parent = ref["object"]["sha"]
    base_tree = api("GET", f"/repos/{OWNER}/{REPO}/git/commits/{parent}")["tree"]["sha"]

    files = local_files()
    print(f"本地 {len(files)} 个文件，父提交 {parent[:7]}")

    paths = sorted(files)
    with ThreadPoolExecutor(max_workers=8) as pool:
        shas = list(pool.map(lambda p: make_blob(files[p][1]), paths))
    print(f"已上传 {len(shas)} 个 blob")

    entries = [{"path": p, "mode": files[p][0], "type": "blob", "sha": s}
               for p, s in zip(paths, shas)]

    # 带 base_tree：在 v1.4 的树上覆盖，远程有而本地没有的文件（历史文档、
    # LICENSE）保持原样，不因为这次发版被删掉
    tree = api("POST", f"/repos/{OWNER}/{REPO}/git/trees",
               {"base_tree": base_tree, "tree": entries})["sha"]
    commit = api("POST", f"/repos/{OWNER}/{REPO}/git/commits",
                 {"message": f"{TAG}：{THEME}" if THEME else TAG,
                  "tree": tree, "parents": [parent]})["sha"]
    api("PATCH", f"/repos/{OWNER}/{REPO}/git/refs/heads/main",
        {"sha": commit, "force": False})
    print(f"main 已更新到 {commit[:7]}")


def upload_asset(release_id: int, path: Path) -> None:
    size_mb = path.stat().st_size / 1048576
    name = urllib.parse.quote(path.name)
    url = f"{UPLOAD}/repos/{OWNER}/{REPO}/releases/{release_id}/assets?name={name}"
    print(f"  上传 {path.name}（{size_mb:.1f} MB）…", end=" ", flush=True)
    api("POST", url, raw=path.read_bytes(),
        ctype="application/octet-stream", timeout=900)
    print("完成")


def get_release(tag: str):
    try:
        return api("GET", f"/repos/{OWNER}/{REPO}/releases/tags/{tag}")
    except SystemExit:
        return None


def make_releases() -> None:
    # 1) 自动更新源：固定 tag=update，pre-release（不抢 latest）
    rel = get_release("update")
    if rel is None:
        rel = api("POST", f"/repos/{OWNER}/{REPO}/releases", {
            "tag_name": "update",
            "name": "自动更新源 · 请勿手动下载",
            "body": "这个位置只给程序自己下载用，请不要手动下载。\n\n"
                    "想装的话，去 Releases 里最新的那条正式版，"
                    "下载 zip 解压使用。",
            "prerelease": True,
            "draft": False,
        })
        print(f"已建 pre-release update（id={rel['id']}）")
    else:
        print(f"update 已存在（id={rel['id']}）")

    have = {a["name"] for a in rel.get("assets", [])}
    if DIST_EXE.name in have:
        print(f"  {DIST_EXE.name} 已在 update 里，跳过")
    else:
        upload_asset(rel["id"], DIST_EXE)

    # 2) 正式版：tag 用当前版本号，附件只有 zip
    rel = get_release(TAG)
    # 正文必须列明细：「新做的」和「修掉的」各写几条，每条说**用户看到的现象**，
    # 不写参数名。2026-12-11 用户要求：不许只写"详见 README"——下载页是唯一
    # 会被绝大多数人读到的地方，写在那里才算数。
    body = (
        f"**Windows 用户下载 `MCWorkTimer_{TAG}.zip`**，解压后双击里面的 exe。\n\n"
        "解压前先建一个空文件夹（比如 D 盘新建「MC 工时牌」），把 zip 解压进去。"
        "里面的 exe 和两个 json 要一直待在一起，别把 exe 单独拖到桌面。\n\n"
        f"**{TAG} 新做的**：\n\n"
        "- 「今日结算」加了「复制」按钮：点一下把当天一行字复制出来"
        "（例如 `12-18 09:12→18:12，有效 8 小时 18 分钟，加班 30 分钟`），填表、发群直接用。\n\n"
        "**修掉的**：\n\n"
        "- 小雨下落时不再左右抖：去掉横向那一点风，雨丝只垂直落，速度也快了一档。\n"
        "- 更新提示不再写「点右边」这类方位词，改成直接点按钮名（蓝奏云 / 取消 / 更新）；"
        "写不进文件夹时也给出口（改走蓝奏云）。\n"
        "- 补丁版号不再被截成 v2.0：用 2.0 的人之前会看到「有新版本 v2.0」，"
        "和自己手上的一样。\n"
        "- 备份恢复会跳过写坏的半截文件，不再拿坏备份顶掉好记录；"
        "下载新 exe 时同名文件不再静默覆盖。\n\n"
        "**顺带**：exe 瘦身——打包排掉了用不到的 Qt 库，47.9 MB → 31.9 MB，程序本体没动。\n\n"
        "存档和设置不用动：把新 exe 换进原来的文件夹，"
        "`config.json` / `data.json` 留在原地即可。\n\n"
        "**国内下载慢的话用蓝奏云**（链接没换，提取码不变）：\n"
        f"{CN_URL}　提取码：{CN_CODE}\n\n"
        "> 非官方作品，与 Mojang 无关联，不用于商业用途。"
    )
    if rel is None:
        rel = api("POST", f"/repos/{OWNER}/{REPO}/releases", {
            "tag_name": TAG,
            "name": BRAND,
            "body": body,
            "prerelease": False,
            "draft": False,
            "make_latest": "true",
        })
        print(f"已建 Release {TAG}（id={rel['id']}）")
    else:
        print(f"{TAG} 已存在（id={rel['id']}），只补正文与标题")
        api("PATCH", f"/repos/{OWNER}/{REPO}/releases/{rel['id']}",
            {"body": body, "name": BRAND})

    have = {a["name"] for a in rel.get("assets", [])}
    if ZIP.name in have:
        print(f"  {ZIP.name} 已在 {TAG} 里，跳过")
    else:
        upload_asset(rel["id"], ZIP)


def main() -> int:
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("source", "all"):
        push_source()
    if what in ("release", "all"):
        make_releases()
    print("完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
