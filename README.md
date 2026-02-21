# YouTube 运动视频转文章工具

将 YouTube 运动教学视频转换为图文并茂的中文文章。

## 功能特点

- 自动抓取 YouTube 字幕（支持中英文）
- AI 识别运动动作关键点
- 自动生成 GIF 动图
- 生成带 GIF 的 Markdown 文章

## 安装

### 1. 创建虚拟环境

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 安装 ffmpeg

确保系统已安装 ffmpeg 并在 PATH 中：

- Windows: 下载并添加到 PATH
- Mac: `brew install ffmpeg`
- Linux: `sudo apt install ffmpeg`

## 使用方法

### 基本用法

```bash
python run.py <youtube_url> --api-key <your_api_key>
```

### 示例

```bash
# 使用默认设置
python run.py https://www.youtube.com/watch?v=xxx --api-key your_api_key

# 自定义 GIF 参数
python run.py <url> --api-key <key> --gif-duration 10 --gif-width 640

# 使用不同的模型
python run.py <url> --api-key <key> --model glm-4-plus
```

### 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--api-key` | 智谱AI API密钥（必需） | - |
| `--model` | 使用模型 | glm-4-flash |
| `--gif-duration` | GIF持续时间（秒） | 6.0 |
| `--gif-fps` | GIF帧率 | 15 |
| `--gif-width` | GIF宽度 | 480 |
| `--max-keypoints` | 最大关键点数量 | 8 |
| `--output-dir` | 输出目录 | output |
| `--verbose` | 显示详细日志 | False |

## 获取 API Key

访问 [智谱AI开放平台](https://open.bigmodel.cn/) 注册并获取 API 密钥。

## 输出结构

```
output/
├── article.md      # 生成的文章
└── gifs/           # GIF动图
    ├── keypoint_01_xxx.gif
    ├── keypoint_02_xxx.gif
    └── ...
```

## 开发

运行测试：

```bash
pytest tests/ -v
```

## 注意事项

- API Key 不会写入文件，请妥善保管
- 首次运行可能需要较长时间下载视频
- GIF 生成依赖 ffmpeg，请确保已正确安装
