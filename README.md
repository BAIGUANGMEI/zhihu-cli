# zhihu-cli

[![PyPI version](https://img.shields.io/pypi/v/pyzhihu-cli?label=PyPI)](https://pypi.org/project/pyzhihu-cli/)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/pyzhihu-cli)](https://pypi.org/project/pyzhihu-cli/)
[![PyPI - License](https://img.shields.io/pypi/l/pyzhihu-cli)](https://pypi.org/project/pyzhihu-cli/)
[![ClawHub](https://img.shields.io/badge/ClawHub-install-E65100)](https://clawhub.ai/BAIGUANGMEI/pyzhihu-cli)

知乎命令行工具 — 在终端搜索问题、查看回答与专栏文章、发布提问/想法/文章/回答/评论、浏览热榜

> **声明**：本项目为独立维护的社区开源项目（`pyzhihu-cli`），并非知乎官方出品。

## 功能

- **认证** — 二维码扫码登录（终端渲染）或手动粘贴 Cookie 登录（不支持从浏览器自动获取 Cookie）
- **搜索** — 按关键词搜索问题、回答、文章
- **热榜** — 查看知乎热榜及热门回答
- **问题** — 查看问题详情及回答
- **回答 / 专栏文章** — 查看回答与专栏文章详情及评论（支持直接传入专栏链接、`--comments` 与 `--limit`）
- **发布** — 发布提问、想法、文章（图文混合，富文本支持），以及默认预览保护的发布回答（`answer-post`）与评论（`comment`）
- **用户** — 查看用户资料、回答、文章、关注/粉丝
- **推荐** — 获取首页推荐内容（`feed` 显示列表，`feeds` 显示内容+评论）
- **话题** — 查看话题详情及热门问题
- **互动** — 赞同/取消赞同回答，关注/取消关注问题
- **收藏** — 查看收藏夹列表
- **通知** — 查看通知消息
- **JSON 输出** — 所有数据命令支持 `--json`
- **安全执行** — 全局 `--readonly` / `--read-only` 阻止发布、互动和删除
- **降低风控/反爬** — 全局统一 Chrome 浏览器指纹（`User-Agent` + `sec-ch-ua` + `sec-ch-ua-platform` 一致，版本号集中管理于 `config.CHROME_VERSION`）；登录与写操作带 CSRF（`_xsrf` / `x-xsrftoken`）。

## 命令一览

| 分类       | 命令                                     | 说明                           |
|------------|------------------------------------------|--------------------------------|
| Auth       | login, logout, status, whoami            | 登录、退出、状态检查、查看资料 |
| Read       | search, hot, question, answers, answer, read-article | 搜索、热榜、问题详情、回答列表、回答详情、专栏文章 |
| Users      | user, user-answers, user-articles        | 查看资料、回答列表、文章列表   |
| Social     | followers, following                     | 查看粉丝、关注列表             |
| Feed       | feed, feeds, topic                      | 推荐 Feed、推荐+评论、话题详情 |
| Interact   | vote, follow-question, comment           | 赞同回答、关注问题、发表评论（默认预览，需 `--execute` 发送） |
| Create     | ask, pin, article, answer-post           | 发布提问/想法/文章（图文富文本）、发布回答（默认预览，需 `--execute`） |
| Delete     | delete-question, delete-pin, delete-article | 删除自己的提问、想法、文章（需确认，可 -y 跳过） |
| Safety     | --readonly, --read-only                  | 阻止发布、互动和删除，被拦截命令不发起请求 |
| Other      | collections, notifications               | 收藏夹、通知                   |

> 所有数据命令支持 `--json` 输出。

## 安装

需要 Python 3.10+。

```bash
# 推荐：使用 uv
uv tool install pyzhihu-cli

# 如需桌面端可见浏览器扫码登录（遇 40352 风控推荐，复用本机 Chrome / Edge）
uv tool install "pyzhihu-cli[browser]"

# 或使用 pipx
pipx install pyzhihu-cli

# 从源码安装（开发用）
pip install -e .
```

终端二维码登录（`--qrcode`）使用知乎 API（`/api/v3/account/api/login/qrcode`），默认**无需安装 Playwright**；桌面端如遇知乎 `40352` 人机验证风控，可安装可选依赖 `pyzhihu-cli[browser]` 后使用 `zhihu login --browser` 打开可见 Chrome/Edge 窗口扫码登录。

## AI Agent Skill

本项目提供了 AI Agent Skill，可通过 [OpenClaw](https://openclaw.ai) 下载使用：

```
clawhub install pyzhihu-cli
```

安装后，AI Agent 可自动获取 zhihu-cli 的完整使用说明、命令参考、项目架构和开发指南。

**扫码登录与 Agent**：执行 `zhihu login --qrcode` 时，二维码会保存为 **`~/.zhihu-cli/login_qrcode.png`**（Windows 为 `%USERPROFILE%\.zhihu-cli\login_qrcode.png`）。Agent 可读取该图片并发送给用户，由用户在知乎 App 中扫码完成登录。

## 使用

### 登录

支持三种方式：**可见浏览器扫码（桌面推荐）**、**终端二维码扫码（无界面 / OpenClaw）** 或 **手动粘贴 Cookie**。

```bash
# 桌面可见浏览器扫码登录（需安装 pyzhihu-cli[browser]，复用本机 Chrome / Edge，遇 40352 风控推荐）
zhihu login --browser

# 终端二维码扫码登录；二维码会保存为 ~/.zhihu-cli/login_qrcode.png，供 AI Agent 发送给用户扫码
zhihu login --qrcode

# 手动粘贴 Cookie（至少包含 z_c0、_xsrf、d_c0）
zhihu login --cookie "z_c0=xxx; _xsrf=yyy; d_c0=zzz"

# 检查登录状态
zhihu status

# 查看个人资料
zhihu whoami
zhihu whoami --json

# 退出登录
zhihu logout
```

### 只读模式

在命令前加 `--readonly`（或同义参数 `--read-only`），即可阻止所有发布、互动和删除命令。拦截发生在读取登录态和创建客户端之前，不会向知乎发起请求；登录、状态检查和查询命令仍可使用。

```bash
# 查询命令照常执行
zhihu --readonly search "Python"
zhihu --read-only question 12345678

# 以下命令会被拦截，不会发布或删除
zhihu --readonly pin "不会发布"
zhihu --readonly delete-pin 12345678 -y
```

### 搜索

```bash
zhihu search "Python 学习"
zhihu search "机器学习" --type topic
zhihu search "张三" --type people
zhihu search "Python" --json
```

### 热榜

```bash
zhihu hot                          # 全部热榜 + 各3条回答
zhihu hot -l 10                    # 10 条热榜
zhihu hot -a 5                     # 每条 5 条回答
zhihu hot -a 0                     # 仅标题，不带回答
zhihu hot --json
```

### 问题

```bash
# 查看问题详情
zhihu question <question_id>

# 包含回答
zhihu question <question_id> --answers

# 限制回答数量
zhihu question <question_id> --answers --limit 10
```

### 回答

```bash
# 查看回答详情
zhihu answer <answer_id>

# 包含评论（默认显示全部）
zhihu answer <answer_id> --comments
zhihu answer <answer_id> -c

# 限制评论数量
zhihu answer <answer_id> -c -l 5

# 查看专栏文章（支持文章 ID 或完整链接）
zhihu read-article <article_id>
zhihu read-article https://zhuanlan.zhihu.com/p/1234567890 --comments
zhihu read-article 1234567890 --json
```

### 用户

```bash
# 查看用户资料（使用 URL Token）
zhihu user <url_token>

# 查看用户回答
zhihu user-answers <url_token>
zhihu user-answers <url_token> --sort voteups

# 查看用户文章
zhihu user-articles <url_token>

# 粉丝 / 关注
zhihu followers <url_token>
zhihu following <url_token>
```

### 推荐 & 话题

```bash
# 推荐列表（仅 ID、类型、标题、作者）
zhihu feed
zhihu feed --limit 5

# 即使知乎接口返回更大的固定批次，CLI 仍会按 --limit 截断结果
zhihu feed --limit 1 --json

# 推荐 + 回答内容 + 评论
zhihu feeds
zhihu feeds -l 3          # 3 条推荐
zhihu feeds -c 5          # 每条 5 条评论
zhihu feeds -c 0          # 仅推荐内容，不带评论

# 话题
zhihu topic <topic_id> --questions
```

### 互动

```bash
# 赞同 / 取消赞同
zhihu vote <answer_id>
zhihu vote <answer_id> --undo

# 关注 / 取消关注问题
zhihu follow-question <question_id>
zhihu follow-question <question_id> --undo
```

### 创作

发布提问、想法、文章时，**描述/正文均支持 HTML 富文本**（如 `<p>`、`<strong>`、`<a>` 等）。

```bash
# 发布提问
zhihu ask "如何学习 Python？"
zhihu ask "什么是机器学习？" -d "请详细解释" -t 19550517 -t 19551275

# 发布想法（标题 + 可选正文，正文可用 HTML）
zhihu pin "今天天气真好！"
zhihu pin "标题" -c "想法正文内容"

# 发布文章
zhihu article "文章标题" "文章内容"
zhihu article "标题" "内容" -t 19550517

# 带图片发布（-i 可重复使用以添加多张图片）
zhihu ask "求推荐" -d "详情" -i photo.jpg
zhihu pin "标题" -c "正文" -i image1.jpg -i image2.jpg
zhihu article "标题" "内容" -i cover.jpg

# 发布回答（默认仅预览，不发请求；加 --execute 才会实际发布）
zhihu answer-post <question_id> --content "我的回答内容"
zhihu answer-post <question_id> --file answer.txt --execute

# 发表评论（支持 answer / article，默认仅预览，加 --execute 实际发布）
zhihu comment answer <answer_id> --content "写得很好"
zhihu comment article https://zhuanlan.zhihu.com/p/1234567890 --file comment.txt --execute
zhihu comment answer <answer_id> --content "回复内容" --reply-to <comment_id> --execute

# 删除自己发布的内容（会提示确认，加 -y 跳过确认）
zhihu delete-question <问题ID>
zhihu delete-pin <想法ID>
zhihu delete-article <文章ID>
zhihu delete-question 12345678 -y
```

### 其他

```bash
zhihu collections
zhihu notifications
zhihu --version
zhihu -v search "Python"   # 调试日志
zhihu --help
```

## 后续开发

- [x] 发布回答
- [x] 发布评论
- [ ] 发布视频


## 架构

```
CLI (click) → ZhihuClient (requests)
                  ↓ API 请求
              Zhihu V4 API → JSON 响应

zhihu_cli/
├── config.py      # 集中配置：路径、URL、统一 UA/Chrome 版本
├── auth.py        # Cookie 管理、QR 码登录、scan_info 轮询
├── client.py      # ZhihuClient — 所有 API 调用封装
├── display.py     # Rich 终端输出
└── commands/      # Click 子命令
```

使用 `requests` 库通过知乎 V4 API 获取数据。登录认证通过二维码扫描或手动提供 Cookie 完成。

## 工作原理

1. **认证** — 通过 `zhihu login --qrcode`（二维码扫码）或 `zhihu login --cookie "z_c0=...; _xsrf=...; d_c0=..."`（手动粘贴 Cookie）完成登录，登录态保存于 `~/.zhihu-cli/cookies.json`。
2. **登录态校验** — 登录后通过 `/api/v4/me` 接口验证会话有效性。
3. **数据获取** — 使用 requests 通过知乎 V4 API 获取结构化 JSON 数据。
4. **CLI 展示** — 使用 Rich 库渲染美观的终端表格输出。

## 注意事项

- Cookie 存储在 `~/.zhihu-cli/cookies.json`，权限 `0600`
- 需要检查或浏览时可使用全局 `--readonly` / `--read-only`，避免误触发布、互动或删除
- `zhihu status` 只检查本地已保存的 cookie，不发起网络请求
- `zhihu login --cookie` 要求 Cookie 至少包含 `z_c0`、`_xsrf`、`d_c0`
- 用户查询使用 URL Token（即知乎个人主页的路径部分，如 `zhihu.com/people/xxx` 中的 `xxx`）
- 二维码登录使用知乎官方 API，无需安装 Playwright
- 浏览器指纹版本号集中管理于 `config.py` 的 `CHROME_VERSION`，修改一处即可全局生效

## 网络安全设计

本工具在设计与实现上遵循以下安全原则，以降低凭证与隐私风险：

- **凭证仅存本地**  
  登录态（Cookie）仅写入用户本机 `~/.zhihu-cli/cookies.json`，文件权限为 `0600`（仅当前用户可读写）。程序不会将 Cookie 或任何登录凭证上传至本工具维护方或第三方服务。

- **全程 HTTPS**  
  所有与知乎的通信均使用 HTTPS，请求仅发往知乎官方域名（如 `www.zhihu.com`、`api.zhihu.com`），避免凭证或内容在网络上明文传输。

- **无密码落地**  
  支持两种登录方式：二维码扫码（调用知乎官方登录 API，由用户在手机端完成授权）和手动粘贴 Cookie。本工具不收集、不存储账号密码。

- **最小权限与最小请求**  
  仅请求完成当前命令所需的知乎 API，不额外拉取或上报用户数据；Cookie 仅用于向知乎证明身份，不用于其他用途。

- **可审计与可复现**  
  项目开源，依赖列表在 `pyproject.toml` 中声明，无混淆或闭源运行时；用户可自行审查代码与依赖，或在隔离环境中安装运行。

建议仅在可信环境中使用本工具，并妥善保管本地 Cookie 文件；通过 `zhihu logout` 可清除本地保存的登录态。

## 发布到 PyPI 与 ClawHub

### 方式一：GitHub Release 自动发布（推荐）

仓库已配置 [.github/workflows/release.yml](.github/workflows/release.yml)。在 GitHub 上发布新 Release（例如 Tag `v0.2.7`）时，会自动校验版本一致性、执行 `ruff` / `pytest` / `uv build`，并并行发布到 **PyPI** 与 **ClawHub**。

首次启用只需一次性配置以下两项：

1. **PyPI Trusted Publishing (OIDC，免 Token)**：
   - 打开 PyPI 项目设置：[pyzhihu-cli Publishing](https://pypi.org/manage/project/pyzhihu-cli/settings/publishing/) → **Add a new publisher** → 选择 **GitHub**：
     - Owner：`BAIGUANGMEI`
     - Repository：`zhihu-cli`
     - Workflow name：`release.yml`
     - Environment name：`pypi`
   - 在 GitHub 仓库 `Settings → Environments` 中确认创建名为 `pypi` 的 Environment（可选配置保护规则）。
2. **ClawHub API Token**：
   - 登录 [clawhub.ai](https://clawhub.ai) → **Settings → API Tokens** 生成 Token（或本机登录过 `clawhub` 后运行 `clawhub token` 获取）。
   - 在 GitHub 仓库 `Settings → Secrets and variables → Actions` 新增 Repository Secret：`CLAWHUB_TOKEN`。

发布步骤：
1. 同步更新 `pyproject.toml`、`zhihu_cli/__init__.py`、`skill/SKILL.md` 三个文件中的版本号并推送 `main`。
2. 在 GitHub Releases 页面基于对应 Tag（如 `v0.2.7`）点击 **Publish release**，自动触发发布（也可在 Actions 页面手动触发 `workflow_dispatch` 先跑 `dry_run` 演练）。

### 方式二：本地手动发布到 PyPI

```bash
uv build
uv publish
```

- 也可使用 `python -m build` + `twine upload dist/*`；使用 API Token 时用户名填 `__token__`，密码填 token 值。

## License

Apache License 2.0
