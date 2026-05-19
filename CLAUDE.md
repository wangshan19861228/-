# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

Python tkinter 桌面番茄钟应用，可打包为独立 Windows .exe。

## 常用命令

```bash
# 开发运行
python pomodoro.py

# 打包为单文件 EXE
python -m PyInstaller --onefile --windowed --name "番茄钟" --clean pomodoro.py
# 或双击 build_exe.bat

# 清理构建缓存
rm -r -force build, __pycache__
```

## 架构

**单文件架构** — 所有逻辑在 `pomodoro.py`，类 `PomodoroTimer`。

**计时机制**: 使用 `tk.after()` 而非线程，基于 `time.time()` 时间戳计算剩余秒数防止漂移。`tick()` 对齐到系统时钟边界。

**UI 布局**: `pack` 从上到下排列（标题栏 → 模式按钮 → Canvas进度环 → 状态 → 控制按钮 → 计数器 → 工具栏）。Canvas 设置 `fill="both", expand=True` 填充剩余空间，环形进度条和文字随 `<Configure>` 事件按比例缩放。基准尺寸 380×520，最小 300×400。

**音频**: `generate_focus_audio()` 用 `wave` 模块程序化生成棕噪声 + 10Hz Alpha 双耳节拍（左200Hz/右210Hz），写入临时目录，`winsound.SND_LOOP | SND_ASYNC` 循环播放。仅专注模式播放，休息模式自动停止。

**配置持久化**: `config.json` 存储三种时长、置顶开关、音乐开关。`DEFAULT_CONFIG` 定义默认值，`load_config()` / `save_config()` 读写。

**颜色系统**: `MODE_COLORS` 字典定义三种模式的主色和深色变体，按钮、进度环、时间文字统一配色。专注红 `#e74c3c` / 短休绿 `#2ecc71` / 长休蓝 `#3498db`。深色背景 `#1a1a2e`。

**模式切换**: 手动切换即时生效。计时结束时自动切换：专注→短休，每4个番茄→长休，休息→专注。自动切换后会立即 `start()` 开始新计时。

## Git 远程仓库

- 仓库: `https://github.com/wangshan19861228/pomodoro`
- 推送前需确保代理可用: `git config --global http.proxy http://127.0.0.1:7897` (Clash 等工具)
- 提交后 `git push` 即可
