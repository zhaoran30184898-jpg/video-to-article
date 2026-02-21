"""
YouTube 运动视频转文章工具

将 YouTube 运动教学视频转换为图文并茂的中文文章。
核心流程：字幕抓取 → AI识别关键点 → GIF生成 → 文章生成
支持层级关键点结构（父关键点 + 子关键点）
"""

__version__ = "0.2.0"
__author__ = "Claude Code"

from .config import Subtitle, KeyPoint, Config
from .transcript import fetch_subtitles
from .keypoint import identify_keypoints, identify_hierarchical_keypoints, get_all_keypoints_flat, get_subkeypoints_only
from .subkeypoint import identify_subkeypoints, create_hierarchical_keypoints
from .gif_generator import generate_gif, generate_hierarchical_gifs
from .article import generate_article, _generate_outline, _build_subkeypoints_details
from .main import VideoToArticle

__all__ = [
    "Subtitle",
    "KeyPoint",
    "Config",
    "fetch_subtitles",
    "identify_keypoints",
    "identify_hierarchical_keypoints",
    "get_all_keypoints_flat",
    "get_subkeypoints_only",
    "identify_subkeypoints",
    "create_hierarchical_keypoints",
    "generate_gif",
    "generate_hierarchical_gifs",
    "generate_article",
    "VideoToArticle",
]
