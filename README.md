# B 站视频理解 · bilibili-video-understanding

把 B 站视频链接或 BV 号发给 Codex，让它结合画面和声音回答问题，并标出可以回看的时间点。适合跟学软件教程、核对讲解和演示是否一致，或逐段分析动作。

> 请用 `$bilibili-video-understanding` 看 BV1bf1LYmE8Y 的 10:05–10:20。画面中的红箭头指向哪里？讲解者对不同地面的步幅有什么建议？请用中文回答并标出时间点。

## 功能

- **识别视频和分 P**。支持 BV 号、B 站视频页，以及直接跳转到视频页的 `b23.tv` 短链。用 `?p=2` 指定第 2 P，省略时默认第 1 P。多个分 P 逐个处理。
- **结合画面和声音分析**。Codex 通过内置 Video Understanding 按时间采样画面、读取音频。长视频可以先看概览，再提高关键片段的采样帧率，无需事先生成完整转录稿或批量导出截图。
- **控制流量和文件去留**。默认下载最高 **720p** 的可用 MP4，已有本地原片可直接复用。通过技能分析后，Codex 会清理本次临时文件，保留用户原片和明确要求保存的文件。

## 依赖

| 依赖 | 用途 |
| --- | --- |
| Codex 和内置 `video-tool:video-understanding` | 查看画面和读取音轨。听取讲解还需要当前模型支持音频输入。 |
| Git 和 GitHub 仓库读取权限 | 克隆技能。访问私有仓库时，请先在本机登录有权限的 GitHub 账号。 |
| Python 3.11+ 和 pip | 运行脚本、安装依赖。建议使用 64 位 Python。 |
| `yt-dlp` | 解析 B 站链接并获取所选分 P 的音视频流。 |
| `imageio-ffmpeg` | 提供 FFmpeg，用于合并音视频和裁剪片段。 |

下面的安装命令会装好最后两个包。无需另配第三方模型 API Key。请先确认当前 Codex 会话中有 Video Understanding 工具，单独运行 Python 脚本只能准备媒体文件。

## 安装到当前用户的 Codex

以下步骤适用于 **Windows PowerShell**。如果已经安装过这个技能，可直接跳到[使用示例](#使用示例)。

在 PowerShell 中执行以下命令。它会优先使用 `CODEX_HOME`，未设置时使用用户目录下的 `.codex`。技能和 Python 依赖分开存放，依赖不会装到系统 Python 的全局包目录。

```powershell
$root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skill = Join-Path $root 'skills/bilibili-video-understanding'
$deps = Join-Path $root 'tools/bilibili-video-understanding'

git clone https://github.com/ShadowPriestCookie/bilibili-video-understanding.git "$skill"
if ($LASTEXITCODE -ne 0) { throw '克隆失败，请检查仓库访问权限和目标目录。' }

python -m pip install --only-binary=:all: --target "$deps" yt-dlp imageio-ffmpeg
if ($LASTEXITCODE -ne 0) { throw '依赖安装失败，请检查 Python 版本和 pip 输出。' }

python -I -B "$skill/scripts/bili.py" --help
```

看到 `--start`、`--end`、`--max-height` 等选项，说明脚本可以启动并导入依赖。这一步不会下载视频。新开一个 Codex 对话，发送开头的示例即可验证音视频分析。若技能列表尚未刷新，重启 Codex 后再试。

## 使用示例

直接把以下任一请求发给 Codex。需要显式指定技能时，在请求前加上 `$bilibili-video-understanding`。

**概览与时间线**

> 总结这个视频，按主题列出时间点，说明每一段演示了什么。https://www.bilibili.com/video/BV1bf1LYmE8Y

**核对画面和讲解**

> 看 BV1bf1LYmE8Y 的 07:04–07:16。手稿上的红色区域和英文讲解有什么关系？请区分画面信息与口头说明。

**跟学多 P 教程**

> 只看我发的教程链接中的第 2 P。按操作顺序整理菜单路径和参数值，标出看不清的地方，并附原片时间点。

**保存原片或复用本地文件**

> 分析 BV1bf1LYmE8Y，把完整视频保留为 `D:\Videos\BV1bf1LYmE8Y.mp4`。如果已有这个文件，就直接使用，不要重新下载。

## 可选的命令行用法

在上面的 PowerShell 会话中，以下命令从已有原片截取 10:05–10:20。运行前确认输入文件存在。

```powershell
python -I -B "$skill/scripts/bili.py" 'D:\Videos\BV1bf1LYmE8Y.mp4' --start 605 --end 620
```

脚本末行输出 JSON。`path` 是生成的 MP4 路径，`offset_seconds` 是片段起点。示例中片段第 3 秒对应原片第 608 秒，即 10:08。

| 参数 | 说明 |
| --- | --- |
| `--start`、`--end` | 起止秒数，结束时间不含在内。脚本接收本地 MP4 时需要指定裁剪范围。在线来源会先下载所选分 P，再裁剪，指定短片段仍可能消耗整段流量。 |
| `--max-height` | 在线下载的画面高度上限，默认 720。需要看清小字时可指定 1080，实际画质取决于视频源。 |
| `--output` | 指定要保留的新 MP4 路径，不覆盖已有文件。省略时写入当前目录下的 `work`，标记为 `temporary=true`。手动运行脚本时需自行清理临时文件。 |

## 访问与隐私

- 仅处理你有权访问和使用的视频。脚本不读取浏览器 Cookie。遇到登录、付费或验证限制时，可以改用有权使用的本地视频。
- Codex 的 Video Understanding 处理本地路径时可能上传视频。如果素材要求离线处理，请勿交给该工具。只允许提交局部内容时，先在本地裁剪，再将片段交给 Codex。
