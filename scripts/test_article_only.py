"""
使用已有的关键点数据测试文章生成（跳过API调用）
"""

import os
import logging
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
import zhipuai

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import KeyPoint, Subtitle, SubtitleStyle

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def create_mock_hierarchical_keypoints():
    """创建模拟的层级关键点数据"""
    parents = []

    # 父关键点1
    p1 = KeyPoint(1, "到达悬挂被压缩的时机", 74.0, 10, 71.0, 77.0)
    p1.sub_keypoints = [
        KeyPoint(101, "观察悬挂压缩状态", 72.0, 8, 71.0, 73.0),
        KeyPoint(102, "准备起跳姿势", 74.0, 9, 73.0, 75.0),
        KeyPoint(103, "重心下沉准备", 76.0, 8, 75.0, 77.0),
    ]
    for sub in p1.sub_keypoints:
        sub.parent_id = 1

    # 父关键点2
    p2 = KeyPoint(2, "身体悬挂被压缩时的位置", 100.0, 9, 97.0, 103.0)
    p2.sub_keypoints = [
        KeyPoint(201, "上半身前倾", 98.0, 8, 97.0, 99.0),
        KeyPoint(202, "膝盖弯曲角度", 100.0, 9, 99.0, 101.0),
        KeyPoint(203, "手臂位置调整", 102.0, 8, 101.0, 103.0),
    ]
    for sub in p2.sub_keypoints:
        sub.parent_id = 2

    # 父关键点3
    p3 = KeyPoint(3, "飞行目前的身体倾斜", 130.0, 8, 127.0, 133.0)
    p3.sub_keypoints = [
        KeyPoint(301, "离地瞬间姿态", 128.0, 8, 127.0, 129.0),
        KeyPoint(302, "空中身体角度", 130.0, 9, 129.0, 131.0),
        KeyPoint(303, "准备落地姿势", 132.0, 8, 131.0, 133.0),
    ]
    for sub in p3.sub_keypoints:
        sub.parent_id = 3

    parents = [p1, p2, p3]
    return parents


def create_mock_subtitles():
    """创建模拟字幕数据"""
    return [
        Subtitle(1, 70.0, 75.0, "When you see the suspension get compressed, that's your moment"),
        Subtitle(2, 76.0, 80.0, "Pay attention to how I position my body before the jump"),
        Subtitle(3, 95.0, 105.0, "The key is staying balanced while the suspension compresses"),
        Subtitle(4, 125.0, 135.0, "In the air, keep your body leaning slightly forward"),
    ]


def main():
    load_dotenv()
    api_key = os.getenv('ZHIPUAI_API_KEY')

    if not api_key:
        logger.error("API密钥未设置")
        return

    logger.info("=" * 50)
    logger.info("文章生成测试（使用模拟数据）")
    logger.info("=" * 50)

    # 创建模拟数据
    hierarchical_keypoints = create_mock_hierarchical_keypoints()
    subtitles = create_mock_subtitles()

    logger.info(f"模拟数据: {len(hierarchical_keypoints)} 个父关键点")
    total_subs = sum(len(p.sub_keypoints) for p in hierarchical_keypoints)
    logger.info(f"模拟数据: {total_subs} 个子关键点")

    # Step 1: 使用本地视频生成GIF
    logger.info("Step 1: 使用本地视频生成GIF...")
    local_video = Path("temp_videos/video_7z8_LgSCRIw.mp4")

    if local_video.exists():
        from src.gif_generator import generate_gif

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

        output_gifs_dir = Path("output/gifs")
        output_gifs_dir.mkdir(parents=True, exist_ok=True)

        gif_paths = {}

        for parent in hierarchical_keypoints:
            for sub in parent.sub_keypoints:
                sub序号 = sub.index % 100
                safe_desc = ''.join(c for c in sub.description if c.isalnum() or c in '._-')[:15]
                gif_name = f"sub_{parent.index:02d}_{sub序号:02d}_{safe_desc}.gif"
                gif_path = output_gifs_dir / gif_name

                try:
                    generate_gif(
                        "",
                        sub,
                        gif_path,
                        duration=10.0,  # 延长到10秒
                        fps=12,         # 降低到12fps
                        width=420,      # 降低到420px
                        cookies_file=None,
                        full_video_path=local_video,
                        subtitles=subtitles,          # 传递字幕
                        subtitle_style=subtitle_style,  # 传递字幕样式
                        max_file_size=5 * 1024 * 1024   # 5MB限制
                    )
                    gif_paths[sub.index] = gif_path
                    logger.info(f"[OK] 子关键点#{sub.index} GIF: {gif_name}")
                except Exception as e:
                    logger.error(f"[FAIL] 子关键点#{sub.index}: {e}")
                    gif_paths[sub.index] = None

        successful_gifs = sum(1 for p in gif_paths.values() if p is not None)
        logger.info(f"GIF生成完成: {successful_gifs}/{total_subs}")

        # Step 2: 生成文章
        logger.info("Step 2: 生成文章...")
        from src.article import generate_article, save_article

        article_content = generate_article(
            "https://www.youtube.com/watch?v=7z8_LgSCRIw",
            "4 Most Common MX Jumping Mistakes",
            subtitles,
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
        logger.info(f"文章预览:")
        print("-" * 50)
        print(article_content[:500])
        print("-" * 50)

        logger.info("=" * 50)
        logger.info("测试完成!")
        logger.info("=" * 50)

    else:
        logger.error(f"本地视频不存在: {local_video}")


if __name__ == "__main__":
    main()
