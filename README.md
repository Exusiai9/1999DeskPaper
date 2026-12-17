# 1999DeskPaper v1.2.1

Windows 互动壁纸工具。支持本地壁纸、角色动画、点击语音和跟随所选程序的音量驱动口型。

## 覆盖更新

从托盘退出程序，备份原目录和 %LOCALAPPDATA%\1999Desk。将 1999DeskPaper-v1.2.1-update.zip 解压到原 launch.bat 所在目录，选择替换同名文件，再双击 launch.bat。无需卸载或逐版更新。请勿运行旧版卸载脚本。

## 安装和启动

1. 解压 1999DeskPaper-v1.2.1.zip 到文档等可写目录。
2. 双击 `launch.bat`。第一次可能弹出「打开文件 - 安全警告」（提示无法验证发布者），点「运行」即可——程序会顺手清除这些文件的「来自网络」标记，之后不再提示。首次会联网安装依赖。缺少 Python 时，按提示输入 `Y`，由 Windows 包管理器安装。

启动后，将鼠标停在主屏桌面右上角约 0.2 秒，打开「背景剪贴簿」或「人物档案」。移出后控制条自动收起。单击托盘图标也能唤出控制条。「锁定热区」仅关闭悬停入口，托盘右键可重新开启。

全局快捷键优先使用 Ctrl+Alt+D。注册失败时依次尝试 Ctrl+Alt+Shift+D、Ctrl+Shift+F10。实际使用的组合键显示在托盘右键菜单和「设置 → 动态与互动」中。

在「设置 → 动态与互动」调整视差、呼吸运镜、Live2D 视线、静置动作间隔和台词静音。静置动作默认每 50 秒尝试一次，语音期间跳过。「定时随机语音」默认关闭，可选 30 秒至 60 分钟。手动触发台词后重新计时，双屏仅主屏自动播放。全屏时默认暂停动态效果，锁屏时自动暂停。点击角色可以打断上一句，头部和身体会优先选择相应部位的台词。「动作与台词」可单独播放本地动作或切换台词。效果以造型实际提供的动作、物理文件与语音为准。

点击台词使用[社区整理的国服语音配置](https://github.com/St-Pavlov-Foundation/re1999-data/blob/4ebd80c77aa9a039c66af13dfede16aba3404620/data/json/character_voice.json)。本地索引按中文台词摘要、衣着和实际配音语言查找时间点，日常与战斗语音均参与点击互动。剧情造型缺少独立配置时尝试通用或默认衣着配置。缺少对应语言或动作时跳过该段演出，口型仍由音量驱动。需要更新索引时，在项目根目录放入上述 character_voice.json 并运行 `python build_voice_cues.py`，原始配置不需要随程序分发。

第一次启动时，程序会自动下载角色渲染运行库（下表的四个脚本，约 1.4 MB），随后弹出「选择你的第一个角色」，从网站列表中挑一个即可开始下载。

之后可随时在「人物」面板里更换角色。

## 动态壁纸

在「背景剪贴簿 → 动态壁纸」中预览，点「设为壁纸」才会应用。视频静音循环，保留独立人物和音频。视频设置由各屏共享，选择静态图片或点「恢复图片」会退出视频模式，恢复各屏原有图片布局。

- 箱中四景采用 [UTTU 背景原图](https://uttu.merui.net/gallery/scrapbook/?type=backgrounds)，程序自行绘制窗外雨雪和室内光尘，属于二次制作。缺少的原图在选择时下载。「生成视频」将预览效果编码为 12 秒 WebM 循环，需在 PATH 中安装支持 libvpx-vp9 的 FFmpeg。
- 也可粘贴可信的 HTTPS 视频文件直链，点「在线预览」和「下载视频」。支持 MP4 和 WebM，最大 256 MB。不解析视频网站页面、网盘分享页或播放列表。MP4 在可用时自动转为 VP9，以兼容 Qt WebEngine。直接导入本地视频时推荐 WebM。
- 缓存保存在 %LOCALAPPDATA%\1999Desk\reels。关闭窗口取消未完成任务。切换视频不会自动改变氛围制造机的天气，避免双重粒子可选择「原景」。

## 氛围制造机

从右上角控制条打开「氛围制造机」。设置自动保存，音乐与环境音只播放一份。点击「添加」可多选本地音乐，默认按列表循环。「移除」只修改播放列表。关闭面板后继续播放，下次启动是否播放由「启动时播放」决定。

- 循环背景可选本地 WebM 或 MP4，推荐 WebM VP9。实际解码能力由 Qt WebEngine 决定。视频自身静音，播放失败时保留原壁纸。点「清除」恢复图片。视频和天气应用于启用了应用壁纸的屏幕。
- 天气包含细雨、飘雪和浮尘。它们是桌面绘制的效果。原始 Unity 场景包还不能直接播放。
- 音乐与环境音支持本地 OGG、Opus、MP3、FLAC、WAV 和 M4A 等格式。「UTTU 曲库」在浏览器打开[曲目索引](https://uttu.merui.net/music/list/)，可搜索 SUITCASE LOBBY RECORDS。UTTU 仅用于浏览。
- 首次打开氛围制造机时自动缓存 [Lobby 02](https://gamethemesongs.com/Reverse_-_1999_-_Home_-_Lobby_2.html)、[Lobby 03](https://gamethemesongs.com/Reverse_-_1999_-_Home_-_Lobby_3.html) 和[国服官网背景音乐](https://re.bluepoch.com/home/)，追加到唱片列表，不抢播。两首大厅录音来自第三方曲库，官网曲目单独标注。文件保存在 `%LOCALAPPDATA%\1999Desk\music`，不会加入源码仓库。点击「同步原声」可重新添加移除的唱片、补齐缺失文件。下载失败时已缓存的曲目仍可使用。
- 「其他程序出声时暂停」监听默认输出设备的其他进程音量，停止出声约两秒后恢复。仅在该功能开启且有曲目播放时检测。角色台词可单独调音量，台词期间可自动降低音乐。

## 渲染和省电

默认优先使用硬件加速。检测到 WebGL 初始化失败或持续丢失上下文时，会自动重启一次并使用软件渲染。也可手动运行 `launch.bat --software-gpu`。

桌面互动时目标 60 FPS，正常 30 FPS，静置 15 秒后 15 FPS。电池节能时目标分别为 30、15、15 FPS。帧率限制针对角色和桌面特效，视频由浏览器解码。可在「设置 → 动态与互动」切换全屏暂停、遮挡暂停和电池节能。

所有桌面均被普通不透明窗口覆盖时暂停绘制，保留音乐。置顶人物和部分透明、异形窗口不参与遮挡暂停。锁屏暂停动态和氛围声音，全屏声音暂停由「氛围制造机」单独控制。

## 角色运行库

程序首次启动时自动从各项目的官方 CDN 下载下列文件到 `assets/characters/l2d/`，下载过程中会显示进度条。若网络不可用，也可以手动放置，放好后重启 1999Desk。

已存在的文件会跳过，只补缺失的部分。

| 文件位置 | 来源 |
| -------- | --- |
| `assets/characters/l2d/cubism/core.js` | [Live2D Cubism SDK for Web](https://www.live2d.com/en/sdk/download/web/) 自带的 Core 浏览器脚本 |
| `assets/characters/l2d/cubism/pixi.js` | [PixiJS v6.5.10](https://github.com/pixijs/pixijs/releases/tag/v6.5.10) 浏览器构建 |
| `assets/characters/l2d/cubism/display.js` | [pixi-live2d-display](https://github.com/guansss/pixi-live2d-display) 的 Cubism 4 浏览器构建，须提供 `PIXI.live2d.Live2DModel` |
| `assets/characters/l2d/spine-player.js` | [Spine Web Player](https://esotericsoftware.com/spine-player)，版本须匹配所用 Spine 模型 |

## 卸载

在托盘图标上右键退出 1999Desk，然后删除解压目录即可，其中包含程序、虚拟环境和已下载的素材。

用户设置和缓存位于 `%LOCALAPPDATA%\1999Desk`，需要一并清除时手动删除该目录。

## 公开仓库包含什么

公开仓库提交程序源码、安装脚本、依赖清单、说明、程序图标、默认壁纸和语音情绪表。`.gitignore` 会排除第三方运行库、模型、贴图、语音、其他壁纸、字体和资源缓存。发布前用 `git status --short` 检查待提交文件，已有 Git 历史时也要检查已跟踪文件与历史对象。源码和第三方素材说明见 [原项目许可说明](assets/license.txt)。

游戏素材和第三方脚本有各自的权利人和条款。Live2D Core 与 Spine 的运行和分发条件分别见 [Live2D 官方 Core 说明](https://docs.live2d.com/en/cubism-sdk-manual/cubism-core/) 和 [Spine Editor 及 Runtimes 许可](https://esotericsoftware.com/spine-editor-license)。

