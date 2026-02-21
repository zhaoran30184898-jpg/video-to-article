"""
GIF生成模块

下载视频片段并转换为GIF动图
支持字幕嵌入和文件大小控制
"""

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, List

from .config import KeyPoint, Subtitle, SubtitleStyle

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def generate_gif(
    video_url: str,
    keypoint: KeyPoint,
    output_path: Path,
    duration: float = 10.0,
    fps: int = 12,
    width: int = 420,
    cookies_file: Optional[str] = None,
    full_video_path: Optional[Path] = None,
    subtitles: Optional[List[Subtitle]] = None,
    subtitle_style: Optional[SubtitleStyle] = None,
    max_file_size: int = 5 * 1024 * 1024
) -> Path:
    """
    生成指定时间段的 GIF（支持字幕嵌入和文件大小控制）

    Args:
        video_url: 视频URL
        keypoint: 关键点对象
        output_path: 输出文件路径
        duration: GIF持续时间（秒）
        fps: GIF帧率
        width: GIF宽度
        cookies_file: YouTube cookies文件路径
        full_video_path: 已下载的完整视频路径（如果提供，跳过下载）
        subtitles: 字幕列表（用于嵌入到GIF）
        subtitle_style: 字幕样式配置
        max_file_size: 最大文件大小（字节），默认5MB

    Returns:
        生成的GIF文件路径
    """
    # 检查ffmpeg
    if not _check_ffmpeg():
        raise RuntimeError("ffmpeg 未安装或不在PATH中")

    logger.info(f"[{keypoint.index}] 生成 GIF: {keypoint.description}")

    # 计算下载时间范围
    start_time = max(0, keypoint.start_time)
    end_time = keypoint.end_time

    # 确保视频已下载
    if full_video_path is None or not full_video_path.exists():
        logger.info("下载完整视频...")
        full_video_path = _download_full_video(video_url, cookies_file)
        logger.info(f"视频下载完成: {full_video_path}")

    # 创建临时目录
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_dir = Path(temp_dir)

        # 裁剪视频片段
        segment_file = temp_dir / f"segment_{start_time:.0f}_{end_time:.0f}.mp4"
        _trim_video_segment(full_video_path, start_time, end_time, segment_file)

        # 生成SRT字幕文件（如果提供了字幕）
        srt_file = None
        if subtitles and subtitle_style and subtitle_style.enabled:
            from .subtitle_renderer import filter_subtitles_by_time, generate_srt_file
            # 过滤出当前时间范围的字幕
            filtered_subs = filter_subtitles_by_time(subtitles, start_time, end_time)
            if filtered_subs:
                srt_file = temp_dir / "subtitle.srt"
                generate_srt_file(filtered_subs, srt_file)
                logger.debug(f"生成字幕文件: {srt_file}, {len(filtered_subs)}条字幕")

        # 转换为GIF（带文件大小控制）
        gif_file = _convert_to_gif_with_size_check(
            segment_file, output_path, fps, width,
            max_size=max_file_size, min_fps=6, min_width=320,
            srt_file=srt_file, subtitle_style=subtitle_style
        )

    logger.info(f"[OK] GIF 生成完成: {gif_file} ({gif_file.stat().st_size / 1024:.1f} KB)")
    return gif_file


def _check_ffmpeg() -> bool:
    """检查ffmpeg是否可用"""
    try:
        result = subprocess.run(
            ['ffmpeg', '-version'],
            capture_output=True,
            text=True,
            timeout=5
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _download_full_video(url: str, cookies_file: Optional[str] = None) -> Path:
    """
    使用yt-dlp命令行下载完整视频

    Args:
        url: 视频URL
        cookies_file: cookies文件路径

    Returns:
        下载的视频文件路径
    """
    # 创建临时文件
    temp_dir = Path.cwd() / "temp_videos"
    temp_dir.mkdir(exist_ok=True)

    output_template = temp_dir / "video_%(id)s.%(ext)s"

    # 构建yt-dlp命令
    cmd = [
        'yt-dlp',
        '-f', 'bestvideo[height<=720]+bestaudio/best[height<=720]',
        '--merge-output-format', 'mp4',
        '-o', str(output_template),
        '--no-playlist'
    ]

    if cookies_file:
        cmd.extend(['--cookies', cookies_file])

    cmd.append(url)

    logger.info(f"下载命令: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
            timeout=600  # 10分钟超时
        )

        # 查找下载的视频文件
        video_files = list(temp_dir.glob("video_*.mp4"))
        if not video_files:
            raise FileNotFoundError("未找到下载的视频文件")

        # 返回最新的文件
        video_file = max(video_files, key=lambda p: p.stat().st_mtime)
        logger.info(f"视频已下载: {video_file} ({video_file.stat().st_size / 1024 / 1024:.1f} MB)")
        return video_file

    except subprocess.CalledProcessError as e:
        logger.error(f"视频下载失败: {e.stderr}")
        raise RuntimeError(f"视频下载失败: {e.stderr}")
    except subprocess.TimeoutExpired:
        raise RuntimeError("视频下载超时")


def _trim_video_segment(
    input_file: Path,
    start_time: float,
    end_time: float,
    output_file: Path
) -> Path:
    """
    使用ffmpeg裁剪视频片段

    Args:
        input_file: 输入视频文件
        start_time: 开始时间（秒）
        end_time: 结束时间（秒）
        output_file: 输出文件

    Returns:
        裁剪后的视频文件路径
    """
    duration = end_time - start_time

    # ffmpeg命令：使用-ss和-t进行精确裁剪
    cmd = [
        'ffmpeg',
        '-ss', str(start_time),
        '-i', str(input_file),
        '-t', str(duration),
        '-c:v', 'libx264',  # 视频编码
        '-c:a', 'aac',       # 音频编码
        '-preset', 'ultrafast',  # 快速编码
        '-y',                # 覆盖输出文件
        str(output_file)
    ]

    logger.debug(f"裁剪命令: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
            timeout=120
        )

        if not output_file.exists():
            raise FileNotFoundError(f"裁剪后的视频文件未生成: {output_file}")

        logger.debug(f"视频片段已裁剪: {output_file}")
        return output_file

    except subprocess.CalledProcessError as e:
        logger.error(f"视频裁剪失败: {e.stderr}")
        raise RuntimeError(f"视频裁剪失败: {e.stderr}")
    except subprocess.TimeoutExpired:
        raise RuntimeError("视频裁剪超时")


def _convert_to_gif(
    video_file: Path,
    output_path: Path,
    fps: int = 12,
    width: int = 420,
    srt_file: Optional[Path] = None,
    subtitle_style: Optional[SubtitleStyle] = None
) -> Path:
    """
    使用ffmpeg转换视频为GIF（支持字幕嵌入）

    Args:
        video_file: 输入视频文件
        output_path: 输出GIF文件
        fps: GIF帧率
        width: GIF宽度
        srt_file: SRT字幕文件路径（可选）
        subtitle_style: 字幕样式配置（可选）

    Returns:
        生成的GIF文件路径
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 构建滤镜参数
    filter_parts = [f'fps={fps}', f'scale={width}:-1:flags=lanczos']

    # 添加字幕滤镜
    if srt_file and subtitle_style and subtitle_style.enabled:
        from .subtitle_renderer import build_drawtext_filter
        drawtext_filter = build_drawtext_filter(srt_file, subtitle_style)
        filter_parts.append(drawtext_filter)
        logger.debug("添加字幕滤镜")

    # 使用简单的ffmpeg命令生成GIF
    # 不使用调色板以提高速度和兼容性
    cmd = [
        'ffmpeg',
        '-i', str(video_file),
        '-vf', ','.join(filter_parts),
        '-y',
        str(output_path)
    ]

    logger.debug(f"GIF转换命令: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
            timeout=60
        )

        if not output_path.exists():
            raise FileNotFoundError(f"GIF文件未生成: {output_path}")

        # 检查文件大小
        file_size = output_path.stat().st_size
        logger.debug(f"GIF已生成: {output_path} ({file_size / 1024:.1f} KB)")

        return output_path

    except subprocess.CalledProcessError as e:
        logger.error(f"GIF转换失败: {e.stderr}")
        raise RuntimeError(f"GIF转换失败: {e.stderr}")
    except subprocess.TimeoutExpired:
        raise RuntimeError("GIF转换超时")


def _convert_to_gif_with_size_check(
    video_file: Path,
    output_path: Path,
    fps: int,
    width: int,
    max_size: int,
    min_fps: int = 6,
    min_width: int = 320,
    srt_file: Optional[Path] = None,
    subtitle_style: Optional[SubtitleStyle] = None
) -> Path:
    """
    转换GIF并确保文件大小不超过限制（通过降低帧率重试）

    Args:
        video_file: 输入视频文件
        output_path: 输出GIF文件
        fps: 初始帧率
        width: 初始宽度
        max_size: 最大文件大小（字节）
        min_fps: 最低帧率
        min_width: 最低宽度
        srt_file: SRT字幕文件路径（可选）
        subtitle_style: 字幕样式配置（可选）

    Returns:
        生成的GIF文件路径
    """
    # 定义降级策略：先降帧率，再降宽度
    attempts = [
        # 尝试1: 原始参数
        {"fps": fps, "width": width},
        # 尝试2: 降低帧率到10fps
        {"fps": max(min_fps, 10), "width": width},
        # 尝试3: 降低帧率到8fps
        {"fps": max(min_fps, 8), "width": width},
        # 尝试4: 降低帧率到最低
        {"fps": min_fps, "width": width},
        # 尝试5: 降低宽度到380px
        {"fps": min_fps, "width": max(min_width, 380)},
        # 尝试6: 降低宽度到最低
        {"fps": min_fps, "width": min_width},
    ]

    for i, attempt in enumerate(attempts):
        current_fps = attempt["fps"]
        current_width = attempt["width"]

        logger.debug(f"尝试 {i+1}/{len(attempts)}: fps={current_fps}, width={current_width}")

        try:
            # 生成GIF
            result_path = _convert_to_gif(
                video_file,
                output_path,
                fps=current_fps,
                width=current_width,
                srt_file=srt_file,
                subtitle_style=subtitle_style
            )

            # 检查文件大小
            file_size = result_path.stat().st_size

            if file_size <= max_size:
                logger.info(f"GIF生成成功: {file_size / 1024:.1f} KB (fps={current_fps}, width={current_width})")
                return result_path
            else:
                logger.warning(f"GIF文件过大: {file_size / 1024:.1f} KB > {max_size / 1024:.1f} KB，继续尝试...")

        except Exception as e:
            logger.warning(f"尝试 {i+1} 失败: {e}")

    # 所有尝试都失败，返回最后一次的结果
    logger.warning(f"无法将GIF文件大小控制在 {max_size / 1024:.1f} KB 以内，返回最后一次尝试的结果")
    return _convert_to_gif(
        video_file,
        output_path,
        fps=min_fps,
        width=min_width,
        srt_file=srt_file,
        subtitle_style=subtitle_style
    )


def generate_all_gifs(
    video_url: str,
    keypoints: list,
    output_dir: Path,
    duration: float = 10.0,
    fps: int = 12,
    width: int = 420,
    cookies_file: Optional[str] = None,
    subtitles: Optional[List[Subtitle]] = None,
    subtitle_style: Optional[SubtitleStyle] = None,
    max_file_size: int = 5 * 1024 * 1024
) -> dict:
    """
    为所有关键点生成GIF
    只下载一次视频，然后为每个关键点生成GIF

    Args:
        video_url: 视频URL
        keypoints: 关键点列表
        output_dir: 输出目录
        duration: GIF持续时间
        fps: GIF帧率
        width: GIF宽度
        cookies_file: cookies文件路径
        subtitles: 字幕列表（用于嵌入到GIF）
        subtitle_style: 字幕样式配置
        max_file_size: 最大文件大小（字节）

    Returns:
        关键点索引到GIF路径的映射字典
    """
    gif_paths = {}
    full_video_path = None

    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)

    # 下载完整视频（只下载一次）
    try:
        logger.info("=" * 50)
        logger.info("开始下载完整视频...")
        full_video_path = _download_full_video(video_url, cookies_file)
        logger.info(f"[OK] 视频下载完成: {full_video_path.name}")
        logger.info("=" * 50)
    except Exception as e:
        logger.error(f"视频下载失败: {e}")
        return {kp.index: None for kp in keypoints}

    # 为每个关键点生成GIF
    for kp in keypoints:
        # 生成GIF文件名
        safe_desc = ''.join(c for c in kp.description if c.isalnum() or c in '._-')[:20]
        gif_name = f"keypoint_{kp.index:02d}_{safe_desc}.gif"
        gif_path = output_dir / gif_name

        try:
            generate_gif(
                video_url,
                kp,
                gif_path,
                duration,
                fps,
                width,
                cookies_file,
                full_video_path,
                subtitles,
                subtitle_style,
                max_file_size
            )
            gif_paths[kp.index] = gif_path

        except Exception as e:
            logger.error(f"[FAIL] 关键点 {kp.index} GIF生成失败: {e}")
            gif_paths[kp.index] = None

    return gif_paths


def cleanup_temp_videos():
    """清理临时视频文件"""
    temp_dir = Path.cwd() / "temp_videos"
    if temp_dir.exists():
        for file in temp_dir.glob("*.mp4"):
            try:
                file.unlink()
                logger.debug(f"已删除临时文件: {file}")
            except Exception as e:
                logger.warning(f"删除临时文件失败 {file}: {e}")


def generate_hierarchical_gifs(
    video_url: str,
    hierarchical_keypoints: list,
    output_dir: Path,
    duration: float = 10.0,
    fps: int = 12,
    width: int = 420,
    cookies_file: Optional[str] = None,
    subtitles: Optional[List[Subtitle]] = None,
    subtitle_style: Optional[SubtitleStyle] = None,
    max_file_size: int = 5 * 1024 * 1024
) -> dict:
    """
    为层级关键点生成GIF（为子关键点生成GIF）

    Args:
        video_url: 视频URL
        hierarchical_keypoints: 父关键点列表（包含子关键点）
        output_dir: 输出目录
        duration: GIF持续时间
        fps: GIF帧率
        width: GIF宽度
        cookies_file: cookies文件路径
        subtitles: 字幕列表（用于嵌入到GIF）
        subtitle_style: 字幕样式配置
        max_file_size: 最大文件大小（字节）

    Returns:
        关键点索引到GIF路径的映射字典（包含子关键点）
    """
    logger.info("=" * 50)
    logger.info("开始为层级关键点生成GIF...")
    logger.info("=" * 50)

    gif_paths = {}
    full_video_path = None
    total_subkeypoints = sum(len(p.sub_keypoints) for p in hierarchical_keypoints)

    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)

    # 下载完整视频（只下载一次）
    try:
        logger.info("下载完整视频...")
        full_video_path = _download_full_video(video_url, cookies_file)
        logger.info(f"[OK] 视频下载完成: {full_video_path.name}")
    except Exception as e:
        logger.error(f"视频下载失败: {e}")
        return {}

    # 为每个子关键点生成GIF
    current = 0
    for parent in hierarchical_keypoints:
        logger.info(f"处理父关键点#{parent.index}: {parent.description}")

        for sub in parent.sub_keypoints:
            current += 1
            logger.info(f"[{current}/{total_subkeypoints}] 处理子关键点#{sub.index}: {sub.description}")

            # 生成GIF文件名：sub_父序号_子序号_描述
            sub序号 = sub.index % 100  # 提取子序号
            safe_desc = ''.join(c for c in sub.description if c.isalnum() or c in '._-')[:15]
            gif_name = f"sub_{parent.index:02d}_{sub序号:02d}_{safe_desc}.gif"
            gif_path = output_dir / gif_name

            try:
                generate_gif(
                    video_url,
                    sub,
                    gif_path,
                    duration,
                    fps,
                    width,
                    cookies_file,
                    full_video_path,
                    subtitles,
                    subtitle_style,
                    max_file_size
                )
                gif_paths[sub.index] = gif_path
                logger.info(f"[OK] 子关键点#{sub.index} GIF生成完成")

            except Exception as e:
                logger.error(f"[FAIL] 子关键点#{sub.index} GIF生成失败: {e}")
                gif_paths[sub.index] = None

    logger.info("=" * 50)
    successful = sum(1 for p in gif_paths.values() if p is not None)
    logger.info(f"GIF生成完成: {successful}/{total_subkeypoints} 成功")
    logger.info("=" * 50)

    return gif_paths
