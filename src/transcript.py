"""
字幕抓取模块

使用 yt-dlp 从 YouTube 抓取字幕，支持中文和英文字幕
"""

import logging
import json
import tempfile
import subprocess
from pathlib import Path
from typing import List, Optional

from .config import Subtitle

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def fetch_subtitles(url: str, lang_priority: str = "en", cookies_file: Optional[str] = None, merge_sentences: bool = True) -> List[Subtitle]:
    """
    从 YouTube 抓取字幕

    Args:
        url: YouTube 视频URL
        lang_priority: 字幕语言优先级，逗号分隔（默认: 英文）
        cookies_file: YouTube cookies文件路径（可选，用于避免429错误）
        merge_sentences: 是否合并碎片字幕成完整句子（默认True）

    Returns:
        字幕条目列表
    """
    logger.info(f"正在抓取字幕: {url}")

    langs = lang_priority.split(',')

    # 使用临时目录保存字幕文件
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        for lang in langs:
            # 先尝试 json3 格式
            json3_file = temp_path / f"subtitle.{lang}.json3"
            if _download_subtitle_cmd(url, lang, cookies_file, json3_file, "json3"):
                try:
                    with open(json3_file, 'r', encoding='utf-8') as f:
                        sub_data = json.load(f)
                    subtitles = _parse_json3_subtitles(sub_data, lang)
                    logger.info(f"成功获取 {len(subtitles)} 条 {lang} 字幕 (json3)")

                    # 断句合并
                    if merge_sentences and subtitles:
                        from .sentence_merge import merge_subtitles_to_sentences
                        subtitles = merge_subtitles_to_sentences(subtitles)

                    return subtitles
                except Exception as e:
                    logger.warning(f"解析json3字幕失败: {e}")

            # 再尝试 vtt 格式
            vtt_file = temp_path / f"subtitle.{lang}.vtt"
            if _download_subtitle_cmd(url, lang, cookies_file, vtt_file, "vtt"):
                try:
                    subtitles = _parse_vtt_subtitles(vtt_file, lang)
                    logger.info(f"成功获取 {len(subtitles)} 条 {lang} 字幕 (vtt)")

                    # 断句合并
                    if merge_sentences and subtitles:
                        from .sentence_merge import merge_subtitles_to_sentences
                        subtitles = merge_subtitles_to_sentences(subtitles)

                    return subtitles
                except Exception as e:
                    logger.warning(f"解析vtt字幕失败: {e}")

    raise ValueError("无法获取任何字幕，请检查视频是否有可用字幕")


def _download_subtitle_cmd(url: str, lang: str, cookies_file: Optional[str], output_file: Path, format_type: str) -> bool:
    """使用命令行 yt-dlp 下载字幕"""
    cmd = [
        'yt-dlp',
        '--skip-download',
        '--write-auto-sub',
        '--sub-lang', lang,
        '--sub-format', format_type,
        '-o', str(output_file.with_suffix('')),
    ]

    if cookies_file:
        cmd.extend(['--cookies', cookies_file])

    cmd.append(url)

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=str(output_file.parent)
        )

        # 查找实际生成的文件
        actual_files = list(output_file.parent.glob(f"*.{lang}.{format_type}"))
        if actual_files:
            # 重命名到期望的文件名
            import shutil
            shutil.move(str(actual_files[0]), str(output_file))
            return True

        return False

    except Exception as e:
        logger.warning(f"下载字幕命令失败: {e}")
        return False


def _parse_json3_subtitles(sub_data: dict, lang: str) -> List[Subtitle]:
    """解析JSON3格式字幕"""
    subtitles = []

    if 'events' in sub_data:
        for event in sub_data['events']:
            if 'segs' in event:
                # 合并文本片段
                text_parts = []
                for seg in event['segs']:
                    if 'utf8' in seg:
                        text_parts.append(seg['utf8'])

                text = ''.join(text_parts).strip()
                if text:  # 跳过空字幕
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


def _parse_vtt_subtitles(vtt_file: Path, lang: str) -> List[Subtitle]:
    """解析VTT格式字幕"""
    subtitles = []
    import re

    with open(vtt_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # 移除VTT头部
    lines = content.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i].strip()

        # 查找时间戳行 (00:00:00.000 --> 00:00:05.000)
        if '-->' in line:
            time_match = re.search(r'(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})\.(\d{3})', line)
            if time_match:
                h1, m1, s1, ms1 = map(int, [time_match.group(1), time_match.group(2), time_match.group(3), time_match.group(4)])
                h2, m2, s2, ms2 = map(int, [time_match.group(5), time_match.group(6), time_match.group(7), time_match.group(8)])

                start_time = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000
                end_time = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000

                # 获取字幕文本
                i += 1
                text_lines = []
                while i < len(lines) and lines[i].strip() and not ('-->' in lines[i]):
                    text_lines.append(lines[i].strip())
                    i += 1

                text = ' '.join(text_lines)
                # 移除VTT标签
                text = re.sub(r'<[^>]+>', '', text)

                if text:
                    subtitles.append(Subtitle(
                        index=len(subtitles) + 1,
                        start_time=start_time,
                        end_time=end_time,
                        text=text,
                        lang=lang
                    ))
        i += 1

    return subtitles


def format_subtitles_for_ai(subtitles: List[Subtitle], max_length: int = 8000) -> str:
    """
    将字幕格式化为适合AI分析的文本

    Args:
        subtitles: 字幕列表
        max_length: 最大文本长度（用于控制token使用）

    Returns:
        格式化的字幕文本
    """
    lines = []
    total_length = 0

    for sub in subtitles:
        line = f"[{sub.start_timestamp}] {sub.text}"
        lines.append(line)
        total_length += len(line)

        if total_length >= max_length:
            logger.warning(f"字幕过长，截断到 {max_length} 字符")
            break

    return '\n'.join(lines)
