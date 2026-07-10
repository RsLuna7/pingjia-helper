# -*- coding: utf-8 -*-
"""
评教助手 —— 自动完成教学质量管理平台"未完成"列表中的全部学生评教。

用法：
  python pingjia_helper.py                    # 正常使用（真实评教系统）
  python pingjia_helper.py --demo             # 同时录制演示视频到 demo_videos/
  python pingjia_helper.py --url <网址> --auto --profile demo_profile
                                              # 开发测试（本地模拟页，跳过人工确认）

本工具只代替使用者本人的手动点击：登录（含验证码）完全由用户手动完成，
脚本不接触、不存储任何账号密码。请仅在自己的账号上使用。
"""
import argparse
import os
import random
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

# ============================ 配置区 ============================
# 评教系统入口网址（换学期/换环境时改这里，或运行时用 --url 覆盖）
# 默认：webvpn 无客户端门户改写地址（校外免客户端时用）。
# 提示：在校园网内 / 连了学校 VPN 客户端时，这个改写地址可能在登录成功后仍返回
#   403（Sangfor 网关鉴权通过、却拒绝把请求代理到后端），此时改用下面的直连地址：
#   python pingjia_helper.py --url "https://ddpj.sztu.edu.cn/index.html?v=3.41.0#/my-task/main/UnFinished"
START_URL = ("https://ddpj-sztu-edu-cn-s.webvpn.sztu.edu.cn:8118/"
             "index.html?v=3.41.0#/my-task/main/UnFinished")
# 直连地址（校内 / VPN 客户端环境；遇到上面登录后 403 时换用这个）
START_URL_DIRECT = ("https://ddpj.sztu.edu.cn/"
                    "index.html?v=3.41.0#/my-task/main/UnFinished")

OPTION_INDEX = 0        # 每道单选题选第几个选项：0 = 第一个（最高档）
CONFIRM_FIRST = True    # 第一门课填完后暂停，人工确认后再提交

# 标签题白名单：只点这些标签（页面上还有负面标签，绝不能全选！）
# 留空列表 [] 表示不点任何标签
TAGS_TO_SELECT = [
    "教书育人", "理论联系实际", "有挑战性", "融入前沿知识",
    "教学方法多样", "师生互动良好", "受益匪浅",
]

# 文字评价：每门课从下面随机挑一句
COMMENTS = [
    "老师授课认真负责，课程内容充实，收获很大。",
    "课程安排合理，讲解清晰易懂，受益匪浅。",
    "老师教学热情高，课堂互动多，学习体验很好。",
    "课程内容理论联系实际，对专业学习帮助很大。",
]

# 标签题里单个标签的选择器（真实页面是 span.index__card_item--xxxx；改版时可微调）
TAG_SELECTOR = "span[class*='index__card_item']"

# 登录状态保存目录（跨运行保留，下学期不用重新登录）
PROFILE_DIR = (Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
               / "PingjiaHelper" / "profile")
# ===============================================================


class AlreadyAnswered(Exception):
    """当前问卷是只读的已答状态（多老师课程里已提交过的页签）。"""


def log(msg: str) -> None:
    print(msg, flush=True)


def pause(prompt: str, auto: bool) -> None:
    """需要人工确认的地方停一下；--auto 模式（离线测试）直接跳过。"""
    if auto:
        log(f"[自动模式] 跳过确认：{prompt}")
        return
    input(prompt)


def safe_goto(page, url: str) -> None:
    """打开网址。webvpn 转发慢、登录重定向多，加载超时不算致命——
    页面留给用户手动处理即可，不让脚本崩掉。"""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
    except PWTimeout:
        log("  （页面加载较慢，已超时但不影响：请直接在浏览器里继续操作。）")


def save_error_screenshot(page) -> str:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = f"error_{stamp}.png"
    try:
        page.screenshot(path=path, full_page=True)
        # 同时保存页面 HTML，便于排查选择器和真实结构的差异
        Path(f"error_{stamp}.html").write_text(page.content(), encoding="utf-8")
    except Exception:
        return "（截图失败）"
    return path


def enter_first_task(page) -> bool:
    """在任务列表点第一个「评价」，直到到达问卷页（出现 form）。

    真实系统可能有两级列表（任务 → 课程），录制文件里出现过两次「评价」
    点击，这里最多穿透三级。返回 False 表示列表里已没有可评价的任务。
    """
    for _ in range(3):
        if page.locator("form:visible").count() > 0:
            return True  # 已经在问卷页（上一轮点击慢了半拍才跳转）
        try:
            # webvpn 下 SPA 首屏可能要几十秒才挂载出表格
            page.wait_for_selector("tbody", timeout=90000)
        except PWTimeout:
            return False
        links = page.locator("tbody").get_by_text("评价", exact=True)
        try:
            links.first.wait_for(state="visible", timeout=15000)
        except PWTimeout:
            return False
        links.first.click()
        try:
            # webvpn 转发慢，问卷页可能要十几秒才出来
            page.wait_for_selector("form", timeout=20000)
            return True
        except PWTimeout:
            continue  # 可能进入了下一级列表，继续找「评价」
    return page.locator("form:visible").count() > 0


def get_question_groups(page) -> list:
    """找出问卷里所有单选题，返回每道题的选项集合（input[type=radio] 的 Locator 列表）。

    三层兜底，适配不同版本的页面结构：
    1. AntD 标准容器 .ant-radio-group
    2. 数字 id 的问题容器（用户录制文件里是 #21、#22 ... 这种结构）
    3. 按 input 的 name 属性分组
    """
    containers = page.locator("form .ant-radio-group")
    if containers.count() > 0:
        return [containers.nth(i).locator("input[type='radio']")
                for i in range(containers.count())]

    groups = []
    containers = page.locator("form div[id]")
    for i in range(containers.count()):
        c = containers.nth(i)
        cid = c.get_attribute("id") or ""
        if cid.isdigit() and c.locator("input[type='radio']").count() >= 2:
            groups.append(c.locator("input[type='radio']"))
    if groups:
        return groups

    inputs = page.locator("form input[type='radio']")
    names = []
    for i in range(inputs.count()):
        nm = inputs.nth(i).get_attribute("name")
        if nm and nm not in names:
            names.append(nm)
    return [page.locator(f"form input[type='radio'][name='{nm}']") for nm in names]


def select_radio(radios, index: int) -> None:
    """选中一组选项里的第 index 个；input 直接点不生效时改点外层 label。"""
    target = radios.nth(min(index, radios.count() - 1))
    target.scroll_into_view_if_needed()
    target.click(force=True)  # 很多组件库把 input 视觉隐藏，需要 force
    if not target.is_checked():
        target.locator("xpath=ancestor::label[1]").click(force=True)


def fill_questionnaire(page, comment: str) -> None:
    """通用填写：单选题全部选第 OPTION_INDEX 个选项，标签全选，文本框填评语。

    每道单选题填完后校验选中状态，任何一题不通过就抛异常 ——
    提交不可逆，绝不提交不完整的问卷。
    """
    page.wait_for_selector("form", timeout=30000)
    # webvpn 下问卷内容可能转圈十几秒才出来：等到题目真正渲染出来为止
    page.wait_for_selector("form input[type='radio']", timeout=60000)
    page.wait_for_timeout(800)  # 再等渲染稳定一拍

    # 已作答的问卷是只读回显（控件全部禁用），不能填也不能提交
    if (page.locator("form textarea[disabled]").count() > 0
            or page.locator("form input[type='radio']").first.is_disabled()):
        raise AlreadyAnswered("当前页签的问卷已作答过（只读状态）")

    groups = get_question_groups(page)
    total = len(groups)
    if total == 0:
        raise RuntimeError("问卷里没有找到单选题（三种识别方式都没匹配到），"
                           "页面结构可能有变。")
    log(f"  共 {total} 道单选题，逐题选择第 {OPTION_INDEX + 1} 个选项...")
    for i, radios in enumerate(groups):
        if radios.count() == 0:
            raise RuntimeError(f"第 {i + 1} 道题里没有找到任何选项。")
        select_radio(radios, OPTION_INDEX)

    if TAGS_TO_SELECT:
        tags = page.locator(f"form {TAG_SELECTOR}:visible")
        clicked = []
        for want in TAGS_TO_SELECT:
            t = tags.filter(has_text=re.compile(f"^{re.escape(want)}$"))
            if t.count():
                t.first.click(timeout=5000)
                clicked.append(want)
            else:
                log(f"  （页面上没有标签「{want}」，跳过）")
        if clicked:
            log(f"  标签题：已点选 {len(clicked)} 个：{'、'.join(clicked)}")

    boxes = page.locator("form textarea")
    for i in range(boxes.count()):
        boxes.nth(i).fill(comment)
        if not boxes.nth(i).input_value().strip():
            raise RuntimeError("文字评价填写后校验失败（内容为空）。")
    log(f"  文字评价：{comment}")

    # 最终校验放在所有操作之后：任何一步误点把单选题碰乱都能在提交前拦住。
    # 既查"有且仅有一个选中"，也查"选中的确实是配置指定的那一档"
    for i, radios in enumerate(groups):
        states = radios.evaluate_all(
            "els => els.map(e => e.checked ? 1 : 0)")
        expected = min(OPTION_INDEX, len(states) - 1)
        if sum(states) != 1 or states[expected] != 1:
            raise RuntimeError(f"第 {i + 1} 道题提交前校验失败"
                               f"（选中状态 {states}，期望第 {expected + 1} 个）。")


def switch_to_unanswered_tab(page) -> bool:
    """多老师课程：在老师页签之间找一个未作答的，切过去。找到返回 True。"""
    tabs = page.locator("div[role='tab']")
    for i in range(tabs.count()):
        tab = tabs.nth(i)
        try:
            if tab.get_attribute("aria-selected") == "true":
                continue
            tab.click(timeout=5000)
        except Exception:
            continue
        page.wait_for_timeout(3000)
        try:
            page.wait_for_selector("form input[type='radio']", timeout=20000)
        except PWTimeout:
            continue
        if (page.locator("form textarea[disabled]").count() == 0
                and not page.locator("form input[type='radio']")
                .first.is_disabled()):
            log("  已切换到未作答的老师页签。")
            return True
    return False


def submit_and_next(page) -> bool:
    """提交当前问卷并点确定。返回 True 表示已点「下一门课程」进入下一份问卷。"""
    page.get_by_role("button", name=re.compile(r"提\s*交")).first.click()
    page.get_by_role("button", name="确定").first.click(timeout=10000)
    # 真实页面既出现过弹窗里的「下一门课程」，也有页面右上角的「下一课程」
    nxt = page.get_by_role("button", name=re.compile(r"下一门?课程"))
    try:
        nxt.first.click(timeout=8000)
        return True
    except PWTimeout:
        return False


def main() -> None:
    # 输出被重定向（管道/日志）时按 UTF-8 写；真终端交给 Windows 控制台自己处理
    if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="评教助手")
    ap.add_argument("--url", default=START_URL, help="入口网址（默认真实评教系统）")
    ap.add_argument("--auto", action="store_true", help="跳过所有人工确认（离线测试用）")
    ap.add_argument("--demo", action="store_true", help="录制演示视频到 demo_videos/")
    ap.add_argument("--dry-run", action="store_true",
                    help="只填第一门课并截图（dryrun.png），不提交，自检用")
    ap.add_argument("--wait-login", action="store_true",
                    help="不用按回车：轮询页面直到任务列表出现（最长10分钟）")
    ap.add_argument("--checkpoint", action="store_true",
                    help="第一门课填完后截图并等待 approve.txt/abort.txt 文件信号")
    ap.add_argument("--headless", action="store_true", help="无头模式（离线测试用）")
    ap.add_argument("--chrome", action="store_true",
                    help="用 Chrome 而不是 Edge（用前请先完全退出你平时开着的 Chrome）")
    ap.add_argument("--profile", default=str(PROFILE_DIR), help="浏览器用户数据目录")
    args = ap.parse_args()

    Path(args.profile).mkdir(parents=True, exist_ok=True)
    for stale in ("approve.txt", "abort.txt"):  # 清掉上次运行的残留信号
        Path(stale).unlink(missing_ok=True)

    log("=" * 50)
    log(" 评教助手：自动完成未完成列表里的所有评教")
    log(" 登录由你本人完成，脚本不接触账号密码。")
    log("=" * 50)

    with sync_playwright() as p:
        ctx_kwargs = dict(
            channel="chrome" if args.chrome else "msedge",
            headless=args.headless,
            viewport={"width": 1280, "height": 800},
        )
        if args.demo:
            ctx_kwargs["record_video_dir"] = "demo_videos"
            ctx_kwargs["record_video_size"] = {"width": 1280, "height": 800}
        ctx = p.chromium.launch_persistent_context(args.profile, **ctx_kwargs)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        safe_goto(page, args.url)

        if args.wait_login:
            log("\n请在弹出的浏览器里登录。脚本会自动检测任务列表，"
                "登录后无需任何其他操作（最长等 30 分钟）...")
            for i in range(900):
                page.wait_for_timeout(2000)
                try:
                    if (page.locator("tbody").get_by_text("评价", exact=True)
                            .first.is_visible()):
                        log("已检测到任务列表，开始工作。")
                        break
                except Exception:
                    pass
                # webvpn 有时给白屏：页面基本没内容、又不在登录页时，
                # 每隔约 40 秒自动重新导航救活；正在登录页则绝不打扰
                if i % 20 == 19:
                    url = page.url.lower()
                    on_login = ("auth" in url or "login" in url
                                or "cas" in url or "idp" in url)
                    try:
                        body_len = page.evaluate(
                            "() => document.body.innerText.trim().length")
                    except Exception:
                        body_len = 0
                    if not on_login and body_len < 20:
                        log("  （页面疑似白屏，自动刷新...）")
                        try:
                            # goto 相同网址不会真正重载，必须用 reload（相当于 F5）
                            page.reload(wait_until="domcontentloaded",
                                        timeout=60000)
                        except Exception:
                            pass
            else:
                log("等待登录超时（30 分钟），退出。")
                ctx.close()
                sys.exit(1)
        else:
            pause("\n请在弹出的浏览器里完成登录，看到『未完成』任务列表后，"
                  "回到这里按回车 > ", args.auto)

        done = 0
        try:
            safe_goto(page, args.url)
            entered = enter_first_task(page)
            # 兜底：自动进不去问卷时，交给用户手动进入第一份问卷，
            # 之后靠「下一门课程」按钮串联，不再依赖列表结构。
            # 按了回车但页面上还没有问卷时不放行，循环提示（Ctrl+C 可退出）
            while not entered and not args.auto:
                log("没有自动进入问卷（页面加载慢或列表结构不同）。")
                pause("请你在浏览器里手动点进第一门课的问卷页，"
                      "等题目显示出来后，回到这里按回车 > ", args.auto)
                if page.locator("form:visible").count() > 0:
                    entered = True
                else:
                    log("浏览器里还没有看到问卷题目，请先进入问卷再按回车。")
            if not entered:
                log("未完成列表里没有找到「评价」入口 —— 可能任务已全部完成。")
            else:
                retry_used = False
                skip_streak = 0
                while True:
                    try:
                        fill_questionnaire(page, random.choice(COMMENTS))
                    except AlreadyAnswered:
                        skip_streak += 1
                        if skip_streak > 3:
                            log("连续多次遇到已作答问卷，剩余任务无法自动处理，"
                                "结束（请在浏览器里人工确认）。")
                            break
                        log("  当前问卷已作答过，寻找未作答的老师页签...")
                        if switch_to_unanswered_tab(page):
                            continue
                        log("  本任务所有页签都已作答，回列表找剩余任务...")
                        safe_goto(page, args.url)
                        if not enter_first_task(page):
                            log("列表里没有更多任务。")
                            break
                        continue
                    except Exception as exc:
                        # 只重试"填写"阶段（提交前），刷新一次再来；
                        # 提交阶段的异常不重试，避免重复提交
                        if retry_used:
                            raise
                        retry_used = True
                        log(f"  填写失败（{exc}），刷新页面重试一次...")
                        try:
                            page.reload(wait_until="domcontentloaded",
                                        timeout=60000)
                        except Exception:
                            pass
                        continue
                    retry_used = False
                    skip_streak = 0
                    if args.dry_run:
                        page.screenshot(path="dryrun.png", full_page=True)
                        log("『试运行』第一门课已填完但未提交，"
                            "截图已存 dryrun.png，浏览器即将关闭。")
                        ctx.close()
                        return
                    if done == 0 and args.checkpoint:
                        page.screenshot(path="dryrun.png", full_page=True)
                        log("检查点：第一门课已填完（未提交），截图存 dryrun.png。"
                            "等待 approve.txt（放行）或 abort.txt（中止）...")
                        decision = None
                        for _ in range(450):  # 最长 15 分钟
                            if Path("approve.txt").exists():
                                decision = "go"
                                break
                            if Path("abort.txt").exists():
                                decision = "stop"
                                break
                            page.wait_for_timeout(2000)
                        if decision != "go":
                            log("未获放行信号，退出（什么都没提交）。")
                            ctx.close()
                            return
                        log("收到放行信号，开始提交并继续。")
                    if done == 0 and CONFIRM_FIRST:
                        pause("第一门课已填好（尚未提交）。请到浏览器里检查一遍，"
                              "确认无误后回车提交 > ", args.auto)
                    if submit_and_next(page):
                        done += 1
                        log(f"√ 已完成第 {done} 门，自动进入下一门课程...")
                        continue
                    done += 1
                    log(f"√ 已完成第 {done} 门。回到列表检查是否还有剩余任务...")
                    safe_goto(page, args.url)
                    if not enter_first_task(page):
                        log("列表里没有更多可自动进入的「评价」入口。"
                            "如果浏览器里确实还有未完成任务，请重新运行脚本，"
                            "在提示时手动点进那门课的问卷即可续跑。")
                        break
        except Exception as e:
            shot = save_error_screenshot(page)
            log(f"\n×× 出错停止（没有提交不完整的问卷）：{e}")
            log(f"   出错截图已保存：{shot}")
            pause("按回车关闭浏览器 > ", args.auto)
            ctx.close()
            sys.exit(1)

        log(f"\n=== 全部完成！共完成 {done} 门课程评价 ===")
        safe_goto(page, args.url)  # 回到任务列表，方便核对完成状态
        page.wait_for_timeout(5000)
        page.screenshot(path="final_status.png", full_page=True)
        log("最终任务列表截图已存 final_status.png。")
        log("浏览器保持打开：请核对任务列表（未完成应已清空/减少）。")
        pause("核对完成后，回到这里按回车关闭浏览器 > ", args.auto)
        ctx.close()
        if args.demo:
            log("演示视频已保存到 demo_videos/ 目录（.webm 格式）。")


if __name__ == "__main__":
    main()
