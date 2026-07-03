# 评教助手

自动完成教学质量管理平台"未完成"列表中的全部学生评教，
代替手动逐门课点选。零基础可用：双击 exe，登录，按两次回车。

<img src="./demo/demo.gif" width="720" alt="Demo">

> 演示视频录制于仓库自带的本地模拟页面，课程与教师均为虚构数据。

## 特性

- 🖱️ 自动循环：进问卷 → 逐题选择 → 标签全选 → 填评语 → 提交 → 下一门
- 🔐 不碰凭据：登录（含验证码）完全由你本人在浏览器中完成，脚本不接触、不存储账号密码
- ✅ 安全阀：每题填完校验选中状态，校验失败立即停止并截图，绝不提交不完整的问卷
- 👀 首次确认：第一门课填完先暂停，人工核对后才开始全自动
- 💾 记住登录：登录态保存在本机浏览器配置目录，下次运行免登录

## 使用（exe，推荐零基础用户）

1. 下载「评教助手.exe」，双击运行
   （SmartScreen 提示时：更多信息 → 仍要运行）
2. 在弹出的浏览器里登录，看到"未完成"列表后回到黑色窗口按回车
3. 第一门课填完后到浏览器里核对一遍，再按回车，剩下全自动

## 使用（源码）

```bash
pip install playwright   # 驱动系统 Edge，无需 playwright install 下载浏览器
python pingjia_helper.py
```

## 配置

打开 `pingjia_helper.py` 顶部的"配置区"，均有中文注释：

| 配置项 | 说明 | 默认 |
|---|---|---|
| `START_URL` | 评教系统入口网址 | 深技大教学质量管理平台 |
| `OPTION_INDEX` | 单选题选第几个选项 | `0`（第一个） |
| `TAGS_TO_SELECT` | 标签题白名单：只点这些标签（页面上有负面标签，切勿全选） | 7 个正面标签 |
| `CONFIRM_FIRST` | 第一门课后是否暂停人工确认 | `True` |
| `COMMENTS` | 文字评语候选（每门课随机挑一句） | 4 句 |

命令行参数（编排/调试用）：

| 参数 | 说明 |
|---|---|
| `--dry-run` | 只填第一门课并截图 `dryrun.png`，不提交 |
| `--wait-login` | 不用按回车：自动轮询检测登录完成（最长 30 分钟），白屏自动刷新 |
| `--checkpoint` | 第一门课填完后等待 `approve.txt`/`abort.txt` 文件信号再提交（供外部程序审核） |
| `--url` / `--profile` / `--auto` / `--headless` / `--demo` | 入口网址 / 浏览器数据目录 / 跳过确认 / 无头 / 录屏 |

已适配的真实页面特性：webvpn 慢加载（自动等待+重试）、多级任务列表、
多老师课程页签、已作答只读问卷跳过、负面标签规避。

## 本地开发 / 测试

仓库自带模拟评教站点（`mock_site/mock.html`），无需登录即可离线跑通全流程：

```bash
python pingjia_helper.py --url "file:///<仓库绝对路径>/mock_site/mock.html" --auto --profile demo_profile
```

加 `--demo` 可同时录制演示视频到 `demo_videos/`；`smoke_test.py` 是模拟页的结构冒烟测试。

## 打包

```bash
pip install pyinstaller
pyinstaller --onefile --collect-all playwright --name 评教助手 pingjia_helper.py
```

产物在 `dist/评教助手.exe`（约 80 MB，含 Playwright driver，驱动系统 Edge）。

## 声明

本工具仅代替使用者本人的手动点击操作，不绕过任何认证，
不接触、不存储账号密码。请仅在自己的账号上使用，
使用产生的一切后果由使用者自行承担。
