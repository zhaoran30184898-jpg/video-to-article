"""
字幕渲染模块

提供字幕嵌入GIF的功能，包括字幕样式配置和SRT字幕文件生成
"""

import tempfile
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

from .config import Subtitle


@dataclass
class SubtitleStyle:
    """字幕样式配置"""
    enabled: bool = True
    font_name: str = "Arial"
    font_size: int = 24
    font_color: str = "white"
    background_color: str = "black@0.5"  # 半透明背景
    border_color: str = "black"
    border_width: int = 2
    position: str = "bottom"  # bottom, top, center
    margin_v: int = 20  # 垂直边距
    alignment: int = 2  # 0=左, 1=中, 2=右 (ffmpeg使用2表示居中)
    alpha: float = 0.5  # 背景透明度

    def get_ffmpeg_color(self, color: str) -> str:
        """将颜色名称转换为ffmpeg格式"""
        # ffmpeg支持的颜色名称和@alpha语法
        if '@' in color:
            return color
        return color


def generate_srt_file(subtitles: List[Subtitle], output_path: Optional[Path] = None) -> Path:
    """
    生成SRT字幕文件

    Args:
        subtitles: 字幕列表
        output_path: 输出文件路径（如果为None，使用临时文件）

    Returns:
        SRT文件路径
    """
    if output_path is None:
        output_path = Path(tempfile.gettempdir()) / "temp_subtitle.srt"

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        for idx, sub in enumerate(subtitles, 1):
            # SRT格式：序号
            f.write(f"{idx}\n")

            # 时间戳格式：HH:MM:SS,mmm
            start_time = _format_srt_time(sub.start_time)
            end_time = _format_srt_time(sub.end_time)
            f.write(f"{start_time} --> {end_time}\n")

            # 字幕文本（处理换行）
            text = sub.text.replace('\n', '\n')  # 保持原有换行
            f.write(f"{text}\n\n")

    return output_path


def _format_srt_time(seconds: float) -> str:
    """将秒数转换为SRT时间戳格式 (HH:MM:SS,mmm)"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millisecs = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millisecs:03d}"


def filter_subtitles_by_time(
    subtitles: List[Subtitle],
    start_time: float,
    end_time: float
) -> List[Subtitle]:
    """
    按时间范围过滤字幕

    Args:
        subtitles: 原始字幕列表
        start_time: 开始时间（秒）
        end_time: 结束时间（秒）

    Returns:
        过滤后的字幕列表（时间已相对化到0开始）
    """
    filtered = []

    for sub in subtitles:
        # 检查字幕是否与时间范围有交集
        if sub.end_time > start_time and sub.start_time < end_time:
            # 计算相对时间
            relative_start = max(0, sub.start_time - start_time)
            relative_end = min(end_time - start_time, sub.end_time - start_time)

            # 确保结束时间大于开始时间
            if relative_end > relative_start:
                filtered.append(Subtitle(
                    index=len(filtered) + 1,
                    start_time=relative_start,
                    end_time=relative_end,
                    text=sub.text,
                    lang=sub.lang
                ))

    return filtered


def build_drawtext_filter(
    srt_file: Path,
    style: SubtitleStyle
) -> str:
    """
    构建ffmpeg drawtext滤镜参数

    Args:
        srt_file: SRT字幕文件路径
        style: 字幕样式配置

    Returns:
        ffmpeg drawtext滤镜字符串
    """
    # 转义文件路径（Windows路径需要特殊处理）
    srt_path_str = str(srt_file).replace('\\', '/').replace(':', '\\:')

    # 基本参数
    filter_params = [
        f"textfile='{srt_path_str}'",
        "reload=1",  # 每帧重新加载字幕文件
        f"fontsize={style.font_size}",
        f"fontcolor={style.font_color}",
        f"bordercolor={style.border_color}",
        f"borderw={style.border_width}",
    ]

    # 背景框（半透明）
    if style.background_color:
        bg_color = style.get_ffmpeg_color(style.background_color)
        filter_params.extend([
            "box=1",
            f"boxcolor={bg_color}"
        ])

    # 位置
    if style.position == "bottom":
        filter_params.append(f"x=(w-text_w)/2:y=h-text_h-{style.margin_v}")
    elif style.position == "top":
        filter_params.append(f"x=(w-text_w)/2:y={style.margin_v}")
    elif style.position == "center":
        filter_params.append("x=(w-text_w)/2:y=(h-text_h)/2")

    # 文字对齐
    filter_params.append(f"fix_bounds=1")  # 防止文字超出边界

    return "drawtext=" + ":".join(filter_params)


def build_subtitle_filter_complex(
    srt_file: Path,
    style: SubtitleStyle,
    video_start_offset: float = 0.0
) -> str:
    """
    构建复杂的字幕滤镜链（支持时间偏移）

    Args:
        srt_file: SRT字幕文件路径
        style: 字幕样式配置
        video_start_offset: 视频开始偏移量（秒）

    Returns:
        ffmpeg滤镜字符串
    """
    # 使用setpts调整时间戳
    drawtext = build_drawtext_filter(srt_file, style)

    if video_start_offset > 0:
        # 需要时间偏移
        return f"setpts=PTS-STARTPTS,{drawtext}"
    else:
        return drawtext


def parse_srt_timestamp(timestamp_str: str) -> float:
    """
    解析SRT时间戳字符串为秒数

    Args:
        timestamp_str: SRT时间戳格式 (HH:MM:SS,mmm)

    Returns:
        秒数（浮点数）
    """
    # 匹配格式：00:00:15,500
    match = re.match(r'(\d+):(\d+):(\d+),(\d+)', timestamp_str)
    if match:
        hours, minutes, seconds, millis = map(int, match.groups())
        return hours * 3600 + minutes * 60 + seconds + millis / 1000
    return 0.0


def clean_subtitles_for_gif(subtitles: List[Subtitle], max_length: int = 50) -> List[Subtitle]:
    """
    清理字幕文本以适配GIF显示

    Args:
        subtitles: 原始字幕列表
        max_length: 单行最大长度

    Returns:
        清理后的字幕列表
    """
    cleaned = []

    for sub in subtitles:
        text = sub.text.strip()

        # 移除多余的空白字符
        text = re.sub(r'\s+', ' ', text)

        # 如果太长，尝试截断
        if len(text) > max_length:
            # 尝试在词边界截断
            truncated = text[:max_length]
            last_space = truncated.rfind(' ')
            if last_space > max_length * 0.7:  # 如果最后一个空位在70%之后
                text = truncated[:last_space] + '...'
            else:
                text = truncated + '...'

        if text:  # 确保不为空
            cleaned.append(Subtitle(
                index=sub.index,
                start_time=sub.start_time,
                end_time=sub.end_time,
                text=text,
                lang=sub.lang
            ))

    return cleaned
