"""
测试并生成审核HTML页面

运行完整的视频处理流程，并生成一个美观的HTML页面用于审核处理结果。
"""

import argparse
import json
import logging
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
import yt_dlp
import zhipuai

# 添加项目根目录到路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import Config, KeyPoint, Subtitle, SubtitleStyle
from src.sentence_merge import merge_subtitles_to_sentences
from src.keypoint import identify_keypoints, identify_hierarchical_keypoints
from src.gif_generator import generate_all_gifs, generate_hierarchical_gifs
from src.article import generate_article, save_article

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TestResult:
    """测试结果数据类"""

    def __init__(self, video_url: str, api_key: str):
        self.video_url = video_url
        self.api_key = api_key
        self.video_title = ""
        self.video_id = ""
        self.raw_subtitles: List[Subtitle] = []
        self.merged_subtitles: List[Subtitle] = []
        self.keypoints: List[KeyPoint] = []
        self.gif_paths: Dict[int, Path] = {}
        self.article_content = ""
        self.article_path: Optional[Path] = None
        self.start_time = datetime.now()
        self.end_time: Optional[datetime] = None
        self.errors: List[str] = []
        self.temp_dir: Optional[tempfile.TemporaryDirectory] = None


def extract_video_id(url: str) -> str:
    """从YouTube URL提取视频ID"""
    patterns = [
        r'(?:v=|\/)([0-9A-Za-z_-]{11}).*',
        r'(?:embed\/)([0-9A-Za-z_-]{11})',
        r'(?:v\/)([0-9A-Za-z_-]{11})',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return "unknown"


def download_subtitle_raw(url: str, lang: str = "en", cookies_file: Optional[str] = None) -> List[Subtitle]:
    """下载原始字幕（不进行断句合并）"""
    logger.info(f"下载原始字幕: {url}")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        # 尝试 json3 格式
        json3_file = temp_path / f"subtitle.{lang}.json3"
        cmd = [
            'yt-dlp',
            '--skip-download',
            '--write-auto-sub',
            '--sub-lang', lang,
            '--sub-format', 'json3',
            '-o', str(json3_file.with_suffix('')),
        ]
        if cookies_file:
            cmd.extend(['--cookies', cookies_file])
        cmd.append(url)

        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=str(temp_path))

            actual_files = list(temp_path.glob(f"*.{lang}.json3"))
            if actual_files:
                import shutil
                shutil.move(str(actual_files[0]), str(json3_file))

                with open(json3_file, 'r', encoding='utf-8') as f:
                    sub_data = json.load(f)

                return parse_json3_subtitles(sub_data, lang)

        except Exception as e:
            logger.error(f"下载字幕失败: {e}")

    return []


def parse_json3_subtitles(sub_data: dict, lang: str) -> List[Subtitle]:
    """解析JSON3格式字幕"""
    subtitles = []

    if 'events' in sub_data:
        for event in sub_data['events']:
            if 'segs' in event:
                text_parts = []
                for seg in event['segs']:
                    if 'utf8' in seg:
                        text_parts.append(seg['utf8'])

                text = ''.join(text_parts).strip()
                if text:
                    start_time = event.get('tStartMs', 0) / 1000
                    duration = event.get('dDurationMs', 0) / 1000

                    subtitles.append(Subtitle(
                        index=len(subtitles) + 1,
                        start_time=start_time,
                        end_time=start_time + duration,
                        text=text,
                        lang=lang
                    ))

    return subtitles


def get_video_info(url: str) -> dict:
    """获取视频信息"""
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        return {
            'title': info.get('title', 'Unknown'),
            'id': info.get('id', 'unknown'),
            'duration': info.get('duration', 0),
            'thumbnail': info.get('thumbnail', ''),
            'uploader': info.get('uploader', ''),
            'view_count': info.get('view_count', 0),
        }


def format_timestamp(seconds: float) -> str:
    """格式化时间戳为 HH:MM:SS"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def run_test(video_url: str, api_key: str, cookies_file: Optional[str] = None, hierarchical: bool = True, local_video: Optional[str] = None) -> TestResult:
    """运行完整测试流程"""
    result = TestResult(video_url, api_key)

    try:
        # Step 1: 获取视频信息
        logger.info("=" * 50)
        logger.info("Step 1: 获取视频信息...")
        video_info = get_video_info(video_url)
        result.video_title = video_info['title']
        result.video_id = video_info['id']
        logger.info(f"视频标题: {result.video_title}")
        logger.info(f"视频ID: {result.video_id}")

        # Step 2: 下载原始字幕
        logger.info("=" * 50)
        logger.info("Step 2: 下载原始字幕...")
        result.raw_subtitles = download_subtitle_raw(video_url, cookies_file=cookies_file)
        logger.info(f"原始字幕数: {len(result.raw_subtitles)}")

        # Step 3: 断句合并
        logger.info("=" * 50)
        logger.info("Step 3: 断句合并...")
        result.merged_subtitles = merge_subtitles_to_sentences(result.raw_subtitles)
        logger.info(f"断句后字幕数: {len(result.merged_subtitles)}")
        logger.info(f"压缩率: {(1 - len(result.merged_subtitles) / len(result.raw_subtitles)) * 100:.1f}%")

        # Step 4: 识别关键点
        logger.info("=" * 50)
        if hierarchical:
            logger.info("Step 4: 识别层级关键点（父+子）...")
            result.keypoints = identify_hierarchical_keypoints(
                result.merged_subtitles,
                api_key,
                model="glm-4.7"
            )
            total_subs = sum(len(p.sub_keypoints) for p in result.keypoints)
            logger.info(f"识别父关键点数: {len(result.keypoints)}")
            logger.info(f"识别子关键点总数: {total_subs}")
        else:
            logger.info("Step 4: 识别扁平关键点...")
            result.keypoints = identify_keypoints(
                result.merged_subtitles,
                api_key,
                model="glm-4.7"
            )
            logger.info(f"识别关键点数: {len(result.keypoints)}")

        # Step 5: 生成GIF
        logger.info("=" * 50)
        logger.info("Step 5: 生成GIF...")
        output_gifs_dir = Path("output/gifs")
        output_gifs_dir.mkdir(parents=True, exist_ok=True)

        # 配置字幕样式（启用字幕嵌入）
        subtitle_style = SubtitleStyle(
            enabled=True,
            font_size=20,
            font_color="white",
            background_color="black@0.5",
            border_color="black",
            border_width=2,
            position="bottom",
            margin_v=15
        )

        if hierarchical:
            result.gif_paths = generate_hierarchical_gifs(
                video_url,
                result.keypoints,
                output_gifs_dir,
                duration=10.0,  # 延长到10秒
                fps=12,         # 降低到12fps
                width=420,      # 降低到420px
                cookies_file=cookies_file,
                subtitles=result.merged_subtitles,  # 传递字幕
                subtitle_style=subtitle_style,       # 传递字幕样式
                max_file_size=5 * 1024 * 1024        # 5MB限制
            )
        else:
            result.gif_paths = generate_all_gifs(
                video_url,
                result.keypoints,
                output_gifs_dir,
                duration=10.0,  # 延长到10秒
                fps=12,         # 降低到12fps
                width=420,      # 降低到420px
                cookies_file=cookies_file,
                subtitles=result.merged_subtitles,  # 传递字幕
                subtitle_style=subtitle_style,       # 传递字幕样式
                max_file_size=5 * 1024 * 1024        # 5MB限制
            )
        successful_gifs = sum(1 for p in result.gif_paths.values() if p is not None)
        logger.info(f"成功生成GIF: {successful_gifs}/{len(result.gif_paths)}")

        # Step 6: 生成文章
        logger.info("=" * 50)
        logger.info("Step 6: 生成文章...")
        result.article_content = generate_article(
            video_url,
            result.video_title,
            result.merged_subtitles,
            result.keypoints,
            result.gif_paths,
            api_key,
            model="glm-4.7",
            hierarchical=hierarchical
        )

        result.article_path = Path("output/article.md")
        save_article(result.article_content, result.article_path)
        logger.info(f"文章已保存: {result.article_path}")

    except Exception as e:
        logger.error(f"测试失败: {e}")
        result.errors.append(str(e))

    result.end_time = datetime.now()
    return result


def generate_review_html(result: TestResult, output_path: Path) -> Path:
    """生成审核HTML页面"""
    logger.info(f"生成审核HTML: {output_path}")

    # 计算统计数据
    duration = (result.end_time - result.start_time).total_seconds() if result.end_time else 0
    compression_rate = (1 - len(result.merged_subtitles) / len(result.raw_subtitles)) * 100 if result.raw_subtitles else 0
    successful_gifs = sum(1 for p in result.gif_paths.values() if p is not None)

    # 检测是否为层级结构
    is_hierarchical = any(kp.is_parent for kp in result.keypoints)
    total_subkeypoints = sum(len(kp.sub_keypoints) for kp in result.keypoints) if is_hierarchical else 0

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>视频转文章 - 审核报告</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}

        .container {{
            max-width: 1600px;
            margin: 0 auto;
        }}

        header {{
            background: white;
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 20px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
        }}

        h1 {{
            color: #333;
            margin-bottom: 20px;
            font-size: 28px;
        }}

        .video-info {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
        }}

        .info-card {{
            background: #f8f9fa;
            padding: 15px;
            border-radius: 8px;
        }}

        .info-card h3 {{
            font-size: 12px;
            color: #666;
            margin-bottom: 5px;
            text-transform: uppercase;
        }}

        .info-card p {{
            font-size: 16px;
            font-weight: 600;
            color: #333;
        }}

        section {{
            background: white;
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 20px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
        }}

        section h2 {{
            color: #333;
            margin-bottom: 20px;
            font-size: 22px;
            border-bottom: 2px solid #667eea;
            padding-bottom: 10px;
        }}

        /* 层级关键点树状展示 */
        .hierarchical-tree {{
            background: #f8f9fa;
            border-radius: 8px;
            padding: 20px;
        }}

        .parent-node {{
            background: white;
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 15px;
            border-left: 4px solid #667eea;
        }}

        .parent-header {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 10px;
        }}

        .parent-badge {{
            background: #667eea;
            color: white;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 12px;
            font-weight: 600;
        }}

        .parent-title {{
            font-size: 16px;
            font-weight: 600;
            color: #333;
        }}

        .parent-meta {{
            font-size: 12px;
            color: #999;
            margin-left: auto;
        }}

        .subkeypoints-list {{
            margin-left: 20px;
        }}

        .subkeypoint-item {{
            background: #f8f9fa;
            padding: 10px 15px;
            margin-bottom: 8px;
            border-radius: 6px;
            border-left: 2px solid #764ba2;
            display: flex;
            align-items: center;
            gap: 10px;
        }}

        .sub-badge {{
            background: #764ba2;
            color: white;
            padding: 2px 6px;
            border-radius: 3px;
            font-size: 10px;
        }}

        .sub-text {{
            font-size: 14px;
            color: #333;
        }}

        /* 文章与GIF对照视图 */
        .article-gif-sync {{
            display: grid;
            grid-template-columns: 1fr 400px;
            gap: 20px;
            background: #f8f9fa;
            border-radius: 8px;
            padding: 20px;
        }}

        .article-content {{
            background: white;
            border-radius: 8px;
            padding: 20px;
            max-height: 600px;
            overflow-y: auto;
        }}

        .gif-sidebar {{
            background: white;
            border-radius: 8px;
            padding: 15px;
            max-height: 600px;
            overflow-y: auto;
        }}

        .gif-sidebar h3 {{
            font-size: 14px;
            color: #666;
            margin-bottom: 15px;
            position: sticky;
            top: 0;
        }}

        .sidebar-gif-item {{
            margin-bottom: 15px;
            border-radius: 6px;
            overflow: hidden;
            background: #f8f9fa;
        }}

        .sidebar-gif-item img {{
            width: 100%;
            height: 120px;
            object-fit: cover;
        }}

        .sidebar-gif-info {{
            padding: 8px;
        }}

        .sidebar-gif-desc {{
            font-size: 12px;
            color: #333;
        }}

        .subtitle-comparison {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
        }}

        .subtitle-box {{
            background: #f8f9fa;
            border-radius: 8px;
            padding: 20px;
        }}

        .subtitle-box h3 {{
            color: #667eea;
            margin-bottom: 15px;
            font-size: 16px;
        }}

        .subtitle-item {{
            background: white;
            padding: 10px 15px;
            margin-bottom: 10px;
            border-radius: 6px;
            border-left: 3px solid #667eea;
        }}

        .subtitle-item .timestamp {{
            color: #999;
            font-size: 12px;
            margin-right: 10px;
        }}

        .subtitle-item .text {{
            color: #333;
        }}

        .keypoints-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
            gap: 20px;
        }}

        .keypoint-card {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border-radius: 12px;
            padding: 20px;
            color: white;
        }}

        .keypoint-card .index {{
            font-size: 14px;
            opacity: 0.8;
            margin-bottom: 5px;
        }}

        .keypoint-card .description {{
            font-size: 18px;
            font-weight: 600;
            margin-bottom: 15px;
        }}

        .keypoint-card .meta {{
            display: flex;
            justify-content: space-between;
            font-size: 14px;
            opacity: 0.9;
        }}

        .gif-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
            gap: 20px;
        }}

        .gif-item {{
            background: #f8f9fa;
            border-radius: 8px;
            overflow: hidden;
        }}

        .gif-item img {{
            width: 100%;
            height: 200px;
            object-fit: cover;
        }}

        .gif-item .info {{
            padding: 15px;
        }}

        .gif-item .filename {{
            font-size: 12px;
            color: #666;
            margin-bottom: 5px;
        }}

        .gif-item .description {{
            font-size: 14px;
            color: #333;
        }}

        .article-preview {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            max-height: 500px;
            overflow-y: auto;
        }}

        .article-preview pre {{
            white-space: pre-wrap;
            word-wrap: break-word;
            font-family: inherit;
            line-height: 1.8;
            color: #333;
        }}

        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 15px;
        }}

        .stat-card {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border-radius: 12px;
            padding: 20px;
            color: white;
            text-align: center;
        }}

        .stat-card .value {{
            font-size: 32px;
            font-weight: 700;
            margin-bottom: 5px;
        }}

        .stat-card .label {{
            font-size: 14px;
            opacity: 0.9;
        }}

        .errors {{
            background: #fee;
            border-left: 4px solid #f44;
            padding: 15px;
            border-radius: 4px;
            margin-top: 20px;
        }}

        .errors h3 {{
            color: #c33;
            margin-bottom: 10px;
        }}

        .errors ul {{
            list-style: none;
        }}

        .errors li {{
            color: #933;
            padding: 5px 0;
        }}

        @media (max-width: 768px) {{
            .subtitle-comparison {{
                grid-template-columns: 1fr;
            }}
            .article-gif-sync {{
                grid-template-columns: 1fr;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>视频转文章 - 处理结果审核</h1>
            <div class="video-info">
                <div class="info-card">
                    <h3>视频标题</h3>
                    <p>{result.video_title}</p>
                </div>
                <div class="info-card">
                    <h3>视频ID</h3>
                    <p>{result.video_id}</p>
                </div>
                <div class="info-card">
                    <h3>处理模式</h3>
                    <p>{'层级结构' if is_hierarchical else '扁平结构'}</p>
                </div>
                <div class="info-card">
                    <h3>处理时间</h3>
                    <p>{duration:.1f}秒</p>
                </div>
                <div class="info-card">
                    <h3>状态</h3>
                    <p style="color: {'#4caf50' if not result.errors else '#f44336'};">
                        {'✓ 成功' if not result.errors else '✗ 失败'}
                    </p>
                </div>
            </div>
            {generate_errors_html(result.errors) if result.errors else ''}
        </header>

        <section>
            <h2>处理统计</h2>
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="value">{len(result.raw_subtitles)}</div>
                    <div class="label">原始字幕</div>
                </div>
                <div class="stat-card">
                    <div class="value">{len(result.merged_subtitles)}</div>
                    <div class="label">断句后</div>
                </div>
                <div class="stat-card">
                    <div class="value">{compression_rate:.1f}%</div>
                    <div class="label">压缩率</div>
                </div>
                <div class="stat-card">
                    <div class="value">{len(result.keypoints)}</div>
                    <div class="label">父关键点</div>
                </div>
                {f'<div class="stat-card"><div class="value">{total_subkeypoints}</div><div class="label">子关键点</div></div>' if is_hierarchical else ''}
                <div class="stat-card">
                    <div class="value">{successful_gifs}/{len(result.gif_paths)}</div>
                    <div class="label">GIF生成</div>
                </div>
                <div class="stat-card">
                    <div class="value">{len(result.article_content)}</div>
                    <div class="label">文章字数</div>
                </div>
            </div>
        </section>

        {generate_hierarchical_tree_html(result.keypoints) if is_hierarchical else ''}

        {generate_article_gif_sync_html(result.keypoints, result.gif_paths) if is_hierarchical else ''}

        <section>
            <h2>字幕处理对比</h2>
            <div class="subtitle-comparison">
                <div class="subtitle-box">
                    <h3>原始字幕 ({len(result.raw_subtitles)} 条)</h3>
                    {generate_subtitle_html(result.raw_subtitles[:10])}
                    {f'<p style="color:#666; font-style:italic;">... 省略 {len(result.raw_subtitles) - 10} 条 ...</p>' if len(result.raw_subtitles) > 10 else ''}
                </div>
                <div class="subtitle-box">
                    <h3>断句后字幕 ({len(result.merged_subtitles)} 条)</h3>
                    {generate_subtitle_html(result.merged_subtitles[:10])}
                    {f'<p style="color:#666; font-style:italic;">... 省略 {len(result.merged_subtitles) - 10} 条 ...</p>' if len(result.merged_subtitles) > 10 else ''}
                </div>
            </div>
        </section>

        <section>
            <h2>生成的GIF ({successful_gifs}/{len(result.gif_paths)})</h2>
            <div class="gif-grid">
                {generate_gifs_html(result.gif_paths, result.keypoints)}
            </div>
        </section>

        <section>
            <h2>生成的文章</h2>
            <div class="article-preview">
                <pre>{escape_html(result.article_content[:2000])}
{f'\n\n... (文章共 {len(result.article_content)} 字，完整内容请查看 output/article.md)' if len(result.article_content) > 2000 else ''}</pre>
            </div>
        </section>
    </div>
</body>
</html>"""

    # 保存HTML文件
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    logger.info(f"审核HTML已生成: {output_path}")
    return output_path


def generate_errors_html(errors: List[str]) -> str:
    """生成错误HTML"""
    if not errors:
        return ""
    error_items = '\n'.join(f'<li>{escape_html(e)}</li>' for e in errors)
    return f"""<div class="errors">
    <h3>处理错误</h3>
    <ul>{error_items}</ul>
</div>"""


def generate_subtitle_html(subtitles: List[Subtitle]) -> str:
    """生成字幕HTML"""
    items = []
    for sub in subtitles:
        items.append(f'''<div class="subtitle-item">
            <span class="timestamp">[{format_timestamp(sub.start_time)}]</span>
            <span class="text">{escape_html(sub.text)}</span>
        </div>''')
    return '\n'.join(items)


def generate_keypoints_html(keypoints: List[KeyPoint]) -> str:
    """生成关键点HTML"""
    cards = []
    for kp in keypoints:
        cards.append(f'''<div class="keypoint-card">
            <div class="index">关键点 #{kp.index}</div>
            <div class="description">{escape_html(kp.description)}</div>
            <div class="meta">
                <span>时间: {format_timestamp(kp.timestamp)}</span>
                <span>重要性: {kp.importance}/10</span>
            </div>
        </div>''')
    return '\n'.join(cards)


def generate_gifs_html(gif_paths: Dict[int, Path], keypoints: List[KeyPoint]) -> str:
    """生成GIF HTML"""
    items = []
    for kp in keypoints:
        gif_path = gif_paths.get(kp.index)
        if gif_path and gif_path.exists():
            # 获取文件大小
            size_kb = gif_path.stat().st_size / 1024
            items.append(f'''<div class="gif-item">
            <img src="../{gif_path}" alt="{escape_html(kp.description)}">
            <div class="info">
                <div class="filename">{gif_path.name} ({size_kb:.1f} KB)</div>
                <div class="description">{escape_html(kp.description)}</div>
            </div>
        </div>''')
        else:
            items.append(f'''<div class="gif-item" style="opacity: 0.5;">
            <div style="padding: 40px; text-align: center; color: #999;">
                GIF生成失败
            </div>
            <div class="info">
                <div class="filename">关键点 #{kp.index}</div>
                <div class="description">{escape_html(kp.description)}</div>
            </div>
        </div>''')
    return '\n'.join(items)


def escape_html(text: str) -> str:
    """转义HTML特殊字符"""
    return (text
            .replace('&', '&amp;')
            .replace('<', '&lt;')
            .replace('>', '&gt;')
            .replace('"', '&quot;')
            .replace("'", '&#39;'))


def generate_hierarchical_tree_html(hierarchical_keypoints: List[KeyPoint]) -> str:
    """生成层级关键点树状展示HTML"""
    if not hierarchical_keypoints:
        return ""

    tree_items = []
    for parent in hierarchical_keypoints:
        # 父关键点
        parent_html = f'''<div class="parent-node">
            <div class="parent-header">
                <span class="parent-badge">父关键点 #{parent.index}</span>
                <span class="parent-title">{escape_html(parent.description)}</span>
                <span class="parent-meta">时间: {format_timestamp(parent.timestamp)} | 重要性: {parent.importance}/10</span>
            </div>
            <div class="subkeypoints-list">'''

        # 子关键点列表
        for sub in parent.sub_keypoints:
            parent_html += f'''
                <div class="subkeypoint-item">
                    <span class="sub-badge">子关键点 #{sub.index % 100}</span>
                    <span class="sub-text">{escape_html(sub.description)}</span>
                    <span style="margin-left:auto; font-size:12px; color:#999;">{format_timestamp(sub.timestamp)}</span>
                </div>'''

        parent_html += "</div></div>"
        tree_items.append(parent_html)

    return f'''<section>
        <h2>层级关键点结构</h2>
        <div class="hierarchical-tree">
            {''.join(tree_items)}
        </div>
    </section>'''


def generate_article_gif_sync_html(hierarchical_keypoints: List[KeyPoint], gif_paths: Dict[int, Path]) -> str:
    """生成文章与GIF对照视图HTML"""
    if not hierarchical_keypoints:
        return ""

    # 收集所有子关键点及其GIF
    gif_items = []
    for parent in hierarchical_keypoints:
        for sub in parent.sub_keypoints:
            gif_path = gif_paths.get(sub.index)
            if gif_path and gif_path.exists():
                gif_items.append(f'''
                    <div class="sidebar-gif-item">
                        <img src="../{gif_path}" alt="{escape_html(sub.description)}">
                        <div class="sidebar-gif-info">
                            <div class="sidebar-gif-desc">{escape_html(sub.description)}</div>
                        </div>
                    </div>''')

    # 生成大纲预览
    outline_items = []
    for idx, parent in enumerate(hierarchical_keypoints, 1):
        outline_items.append(f"<h3>第{idx}部分：{escape_html(parent.description)}</h3><ul>")
        for sub in parent.sub_keypoints:
            outline_items.append(f"<li>{escape_html(sub.description)}</li>")
        outline_items.append("</ul>")

    return f'''<section>
        <h2>文章大纲预览</h2>
        <div class="article-gif-sync">
            <div class="article-content">
                <h1 style="margin-bottom:20px;">📚 课程大纲</h1>
                {''.join(outline_items)}
            </div>
            <div class="gif-sidebar">
                <h3>子关键点 GIF 预览</h3>
                {''.join(gif_items)}
            </div>
        </div>
    </section>'''


def main():
    """主函数"""
    # 加载 .env 文件（如果存在）
    load_dotenv()

    parser = argparse.ArgumentParser(
        description='测试并生成审核HTML页面',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
API密钥配置优先级（从高到低）:
  1. 命令行参数 --api-key
  2. 环境变量 ZHIPUAI_API_KEY
  3. .env 文件中的配置

示例:
  # 使用 .env 文件（推荐）
  echo "ZHIPUAI_API_KEY=your_key" > .env
  python scripts/test_and_review.py "视频URL"

  # 使用层级结构（默认）
  python scripts/test_and_review.py "视频URL"

  # 使用扁平结构
  python scripts/test_and_review.py "视频URL" --no-hierarchical

  # 使用命令行参数
  python scripts/test_and_review.py "视频URL" --api-key "your_key"
        """
    )
    parser.add_argument('video_url', help='YouTube视频URL')
    parser.add_argument('--api-key', help='智谱AI API密钥（优先级高于环境变量）')
    parser.add_argument('--cookies', help='YouTube cookies文件路径（可选）')
    parser.add_argument('--output', default='output/review.html', help='输出HTML文件路径')
    parser.add_argument('--no-hierarchical', action='store_true', help='使用扁平结构而非层级结构')

    args = parser.parse_args()

    # API密钥优先级：命令行 > 环境变量
    api_key = args.api_key or os.getenv('ZHIPUAI_API_KEY')

    if not api_key:
        parser.error("API密钥未设置。请使用以下方式之一设置:\n"
                     "  1. 命令行参数: --api-key YOUR_KEY\n"
                     "  2. 环境变量: ZHIPUAI_API_KEY=YOUR_KEY\n"
                     "  3. .env 文件: 创建 .env 文件并写入 ZHIPUAI_API_KEY=YOUR_KEY\n"
                     "  获取API密钥: https://open.bigmodel.cn/")

    logger.info("开始测试流程...")
    logger.info(f"视频URL: {args.video_url}")
    hierarchical = not args.no_hierarchical
    logger.info(f"使用{'层级' if hierarchical else '扁平'}结构")

    # 运行测试
    result = run_test(args.video_url, api_key, args.cookies, hierarchical=hierarchical)

    # 生成审核HTML
    output_path = Path(args.output)
    generate_review_html(result, output_path)

    logger.info("=" * 50)
    logger.info("测试完成!")
    logger.info(f"审核报告: {output_path.absolute()}")
    logger.info(f"请在浏览器中打开查看: file://{output_path.absolute()}")


if __name__ == "__main__":
    main()
