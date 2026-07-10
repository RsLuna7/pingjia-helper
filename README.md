# 评教助手

深技大教学质量管理平台（MyCOS）的期末评教，要给每门课的每位老师逐题点一遍问卷，
课多的学期纯粹是个体力活。这个工具用 Playwright 驱动本机 Edge 把这套点击自动化：
逐题选第一档、点正面标签、填一句评语、提交、下一门，直到"未完成"列表清空。

登录（含验证码）始终由使用者本人在浏览器里完成，脚本不接触、不保存任何账号密码。

![demo](demo/demo.gif)

演示录制于仓库自带的本地模拟页，课程和教师均为虚构数据。

## 使用

到 [Releases](../../releases) 下载 `评教助手.exe`，双击运行：

1. 在弹出的浏览器里登录评教系统，看到"未完成"任务列表后回到控制台按回车；
2. 第一门课填完会暂停，到浏览器里核对无误后再按回车（这一步之后提交，不可撤销）；
3. 剩余课程自动完成，结束后浏览器停在任务列表，方便核对结果。

首次运行如果被 SmartScreen 拦截，点"更多信息 → 仍要运行"。exe 免安装，删掉即卸载
（登录缓存在 `%LOCALAPPDATA%\PingjiaHelper`，不需要可一并删除）。

源码方式：

```
pip install playwright
python pingjia_helper.py
```

驱动的是系统自带的 Edge，不需要 `playwright install` 下载浏览器。

## 配置

都在 `pingjia_helper.py` 顶部的配置区，带注释：

- `START_URL`：入口地址，换学期或其他学校的 MyCOS 实例改这里
- `OPTION_INDEX`：单选题选第几个选项，默认 0（第一档）
- `TAGS_TO_SELECT`：标签白名单。页面上混有负面标签，不要图省事全选
- `COMMENTS`：评语池，每门课随机取一句
- `CONFIRM_FIRST`：是否在第一门课提交前暂停人工核对

## 实现备注

webvpn 环境下这个 SPA 有不少坑，脚本里都做了对应处理：

- 会话过期极快，页面经常直接白屏（挂载点是空的）。`goto` 同一个 URL 不会触发
  重载，必须 `reload()` 才能弹出认证跳转
- 问卷内容可能转圈十几秒才渲染出来，等 `form` 出现是不够的，要等到
  `input[type=radio]` 真正存在；填写失败会刷新重试一次（只重试填写阶段，
  提交阶段不重试，避免重复提交）
- 多老师课程是同一任务详情页里的多个页签，已提交的页签是只读回显
  （控件全部 disabled），脚本会识别并切到未作答的页签
- 提交前逐题校验"有且仅有配置指定的那一档被选中"，任何一题不对就截图停止，
  不会提交填了一半的问卷

`mock_site/mock.html` 是照真实页面结构仿的本地测试页，不用登录就能跑通全流程：

```
python pingjia_helper.py --url "file:///<仓库路径>/mock_site/mock.html" --auto --profile demo_profile
```

调试参数：`--dry-run`（只填第一门、截图、不提交）、`--wait-login`（轮询等登录，
免按回车）、`--checkpoint`（第一门课后等 approve.txt/abort.txt 文件信号）、
`--headless`、`--demo`（录屏到 demo_videos/）、`--chrome`（用 Chrome 而非 Edge，用前
请先完全退出平时开着的 Chrome，否则新窗口会被现有实例吞掉）。

## 常见问题

**登录后 403 / 页面停在 "Error Page"**：默认 `START_URL` 用的是 webvpn 无客户端门户的
改写地址（`ddpj-…-s.webvpn.sztu.edu.cn:8118`）。在**校园网内或连了学校 VPN 客户端**时，
这个改写地址可能在登录成功后被 Sangfor 网关拒绝代理而返回 403（认证是过的，网关却不放行
该资源）。此时改用**直连地址**即可：

```
python pingjia_helper.py --url "https://ddpj.sztu.edu.cn/index.html?v=3.41.0#/my-task/main/UnFinished"
```

（这个直连地址就是脚本顶部的 `START_URL_DIRECT`；换其他学校的 MyCOS 实例时同理，优先试
后端服务的直连域名。）

## 打包

```
pip install pyinstaller
pyinstaller --onefile --collect-all playwright --name 评教助手 pingjia_helper.py
```

体积大头是 Playwright 自带的 Node 驱动，80 MB 左右属正常。

## 声明

本工具仅代替使用者本人的手动点击，不绕过任何认证。请只在自己的账号上使用，
使用产生的后果由使用者自行承担。
