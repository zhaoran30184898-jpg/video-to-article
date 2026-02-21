"""
跳过下载步骤，直接测试GIF生成和文章生成
"""

import os
import logging
import json
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

from dotenv import load_dotenv
import zhipuai

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import KeyPoint, Subtitle, SubtitleStyle
from src.keypoint import identify_hierarchical_keypoints
from src.gif_generator import generate_hierarchical_gifs
from src.article import generate_article, save_article
from src.sentence_merge import merge_subtitles_to_sentences

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    load_dotenv()
    api_key = os.getenv('ZHIPUAI_API_KEY')

    if not api_key:
        logger.error("API密钥未设置，请在 .env 文件中设置 ZHIPUAI_API_KEY")
        return

    logger.info("=" * 50)
    logger.info("跳过下载测试 - 直接测试GIF和文章生成")
    logger.info("=" * 50)

    # Step 1: 加载已保存的断句字幕
    logger.info("Step 1: 加载断句字幕...")
    # 这里使用模拟数据，实际应该从文件加载
    # 为了测试，我们创建一些模拟字幕

    test_subtitles = [
        Subtitle(1, 10.0, 15.0, "First key point about jumping"),
        Subtitle(2, 20.0, 25.0, "Second important technique"),
        Subtitle(3, 30.0, 35.0, "Third thing to remember"),
    ]

    logger.info(f"加载了 {len(test_subtitles)} 条字幕")

    # Step 2: 识别层级关键点
    logger.info("Step 2: 识别层级关键点...")
    hierarchical_keypoints = identify_hierarchical_keypoints(
        test_subtitles,
        api_key,
        model="glm-4.7"
    )
    logger.info(f"识别到 {len(hierarchical_keypoints)} 个父关键点")
    total_subs = sum(len(p.sub_keypoints) for p in hierarchical_keypoints)
    logger.info(f"识别到 {total_subs} 个子关键点")

    # Step 3: 使用本地视频生成GIF
    logger.info("Step 3: 使用本地视频生成GIF...")
    local_video = Path("temp_videos/video_7z8_LgSCRIw.mp4")

    if local_video.exists():
        logger.info(f"使用本地视频: {local_video}")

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

        # 修改 gif_generator 中的函数，接受本地视频路径
        # 这里我们需要临时修改一下逻辑
        output_gifs_dir = Path("output/gifs")
        output_gifs_dir.mkdir(parents=True, exist_ok=True)

        # 为每个子关键点生成GIF
        from src.gif_generator import generate_gif
        gif_paths = {}

        for parent in hierarchical_keypoints:
            for sub in parent.sub_keypoints:
                sub序号 = sub.index % 100
                safe_desc = ''.join(c for c in sub.description if c.isalnum() or c in '._-')[:15]
                gif_name = f"sub_{parent.index:02d}_{sub序号:02d}_{safe_desc}.gif"
                gif_path = output_gifs_dir / gif_name

                try:
                    # 直接传入本地视频路径
                    generate_gif(
                        "",  # video_url 不需要
                        sub,
                        gif_path,
                        duration=10.0,  # 延长到10秒
                        fps=12,         # 降低到12fps
                        width=420,      # 降低到420px
                        cookies_file=None,
                        full_video_path=local_video,  # 使用本地视频
                        subtitles=test_subtitles,     # 传递字幕
                        subtitle_style=subtitle_style,  # 传递字幕样式
                        max_file_size=5 * 1024 * 1024   # 5MB限制
                    )
                    gif_paths[sub.index] = gif_path
                    logger.info(f"[OK] 子关键点#{sub.index} GIF生成完成")
                except Exception as e:
                    logger.error(f"[FAIL] 子关键点#{sub.index} GIF生成失败: {e}")
                    gif_paths[sub.index] = None

        successful_gifs = sum(1 for p in gif_paths.values() if p is not None)
        logger.info(f"GIF生成完成: {successful_gifs}/{len(gif_paths)}")

        # Step 4: 生成文章
        logger.info("Step 4: 生成文章...")
        article_content = generate_article(
            "https://www.youtube.com/watch?v=7z8_LgSCRIw",
            "4 Most Common MX Jumping Mistakes",
            test_subtitles,
            hierarchical_keypoints,
            gif_paths,
            api_key,
            model="glm-4.7",
            hierarchical=True
        )

        article_path = Path("output/article.md")
        save_article(article_content, article_path)
        logger.info(f"文章已保存: {article_path}")
        logger.info(f"文章字数: {len(article_content)}")

        logger.info("=" * 50)
        logger.info("测试完成!")
        logger.info("=" * 50)

    else:
        logger.error(f"本地视频不存在: {local_video}")


if __name__ == "__main__":
    main()
