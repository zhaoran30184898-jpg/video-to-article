"""
主流程集成模块

将所有模块集成到一个完整的处理流程中
"""

import logging
from pathlib import Path
from typing import Dict, Optional
from dataclasses import dataclass

from .config import Config, Subtitle, KeyPoint
from .transcript import fetch_subtitles
from .keypoint import identify_keypoints
from .gif_generator import generate_all_gifs
from .article import create_article_with_metadata

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class ProcessResult:
    """处理结果数据类"""
    success: bool
    video_url: str
    video_title: str
    subtitles_count: int = 0
    keypoints_count: int = 0
    gifs_count: int = 0
    article_path: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "success": self.success,
            "video_url": self.video_url,
            "video_title": self.video_title,
            "subtitles_count": self.subtitles_count,
            "keypoints_count": self.keypoints_count,
            "gifs_count": self.gifs_count,
            "article_path": self.article_path,
            "error": self.error
        }


class VideoToArticle:
    """视频转文章处理器"""

    def __init__(self, config: Config):
        """
        初始化处理器

        Args:
            config: 配置对象
        """
        self.config = config
        logger.info("VideoToArticle 初始化完成")

    def process(self, video_url: str, video_title: Optional[str] = None) -> ProcessResult:
        """
        完整处理流程

        Args:
            video_url: YouTube视频URL
            video_title: 可选的视频标题

        Returns:
            处理结果对象
        """
        try:
            logger.info(f"开始处理视频: {video_url}")

            # Step 1: 抓取字幕
            logger.info("Step 1: 抓取字幕...")
            subtitles = fetch_subtitles(
                video_url,
                lang_priority=self.config.subtitle_langs,
                cookies_file=self.config.cookies_file
            )
            logger.info(f"获取 {len(subtitles)} 条字幕")

            # Step 2: 识别关键点
            logger.info("Step 2: 识别关键点...")
            keypoints = identify_keypoints(
                subtitles,
                self.config.api_key,
                model=self.config.api_model
            )
            logger.info(f"识别 {len(keypoints)} 个关键点")

            # Step 3: 生成GIF
            logger.info("Step 3: 生成GIF...")
            gif_paths = generate_all_gifs(
                video_url,
                keypoints,
                self.config.gifs_dir,
                duration=self.config.gif_duration,
                fps=self.config.gif_fps,
                width=self.config.gif_width,
                cookies_file=self.config.cookies_file
            )
            successful_gifs = sum(1 for p in gif_paths.values() if p is not None)
            logger.info(f"成功生成 {successful_gifs}/{len(keypoints)} 个GIF")

            # Step 4: 生成文章
            logger.info("Step 4: 生成文章...")

            # 获取视频标题
            if not video_title:
                video_title = self._extract_video_title(video_url)

            article_result = create_article_with_metadata(
                video_url,
                video_title,
                subtitles,
                keypoints,
                gif_paths,
                self.config.api_key,
                self.config.article_file
            )

            logger.info("处理完成!")

            return ProcessResult(
                success=True,
                video_url=video_url,
                video_title=video_title,
                subtitles_count=len(subtitles),
                keypoints_count=len(keypoints),
                gifs_count=article_result["gifs_count"],
                article_path=str(article_result["path"])
            )

        except Exception as e:
            logger.error(f"处理失败: {e}")
            return ProcessResult(
                success=False,
                video_url=video_url,
                video_title=video_title or "Unknown",
                error=str(e)
            )

    def _extract_video_title(self, url: str) -> str:
        """从URL提取视频标题"""
        try:
            import yt_dlp
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'skip_download': True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                return info.get('title', '运动教学视频')
        except Exception as e:
            logger.warning(f"无法获取视频标题: {e}")
            return "运动教学视频"

    def batch_process(self, urls: list) -> list:
        """
        批量处理多个视频

        Args:
            urls: 视频URL列表

        Returns:
            处理结果列表
        """
        results = []
        total = len(urls)

        for idx, url in enumerate(urls, 1):
            logger.info(f"处理进度: {idx}/{total}")

            # 为每个视频创建独立的输出目录
            original_article_file = self.config.article_file
            self.config.article_file = self.config.output_dir / f"article_{idx}.md"

            result = self.process(url)
            results.append(result)

            # 恢复原始配置
            self.config.article_file = original_article_file

        return results


def create_processor(api_key: str, **kwargs) -> VideoToArticle:
    """
    创建处理器实例的便捷函数

    Args:
        api_key: 智谱AI API密钥
        **kwargs: 其他配置参数

    Returns:
        VideoToArticle实例
    """
    config = Config(api_key=api_key, **kwargs)
    return VideoToArticle(config)
