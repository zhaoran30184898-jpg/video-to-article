#!/usr/bin/env python3
"""
命令行运行脚本

使用方式:
    python run.py <youtube_url> --api-key <your_api_key>
    python run.py <youtube_url> --api-key <your_api_key> --model glm-4-flash
    python run.py <youtube_url> --api-key <your_api_key> --gif-duration 8 --gif-width 640
"""

import argparse
import sys
import logging
from pathlib import Path

# 添加src到路径
sys.path.insert(0, str(Path(__file__).parent))

from src.main import VideoToArticle, create_processor, ProcessResult
from src.config import Config

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description='YouTube 运动视频转文章工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py https://www.youtube.com/watch?v=xxx --api-key your_key
  python run.py https://youtu.be/xxx --api-key your_key --model glm-4-plus
  python run.py <url> --api-key <key> --gif-duration 10 --gif-width 640
        """
    )

    parser.add_argument(
        'url',
        help='YouTube 视频 URL'
    )

    parser.add_argument(
        '--api-key', '-k',
        required=True,
        help='智谱AI API密钥 (必需)'
    )

    parser.add_argument(
        '--model', '-m',
        default='glm-4.7',
        choices=['glm-4.7', 'glm-4-flash', 'glm-4-plus', 'glm-4-air'],
        help='使用的模型 (默认: glm-4.7)'
    )

    parser.add_argument(
        '--gif-duration',
        type=float,
        default=6.0,
        help='GIF持续时间（秒）(默认: 6.0)'
    )

    parser.add_argument(
        '--gif-fps',
        type=int,
        default=15,
        help='GIF帧率 (默认: 15)'
    )

    parser.add_argument(
        '--gif-width',
        type=int,
        default=480,
        help='GIF宽度 (默认: 480)'
    )

    parser.add_argument(
        '--max-keypoints',
        type=int,
        default=8,
        help='最大关键点数量 (默认: 8)'
    )

    parser.add_argument(
        '--output-dir', '-o',
        type=Path,
        default=Path('output'),
        help='输出目录 (默认: output)'
    )

    parser.add_argument(
        '--cookies', '-c',
        help='YouTube cookies文件路径（可选，用于避免429错误）'
    )

    parser.add_argument(
        '--video-title',
        help='视频标题（可选）'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='显示详细日志'
    )

    return parser.parse_args()


def print_result(result: ProcessResult):
    """打印处理结果"""
    print("\n" + "=" * 50)
    print("处理结果")
    print("=" * 50)

    if result.success:
        print(f"[OK] 处理成功!")
        print(f"  视频: {result.video_title}")
        print(f"  字幕: {result.subtitles_count} 条")
        print(f"  关键点: {result.keypoints_count} 个")
        print(f"  GIF: {result.gifs_count} 个")
        print(f"  文章: {result.article_path}")
    else:
        print(f"[FAIL] 处理失败!")
        print(f"  错误: {result.error}")

    print("=" * 50 + "\n")


def main():
    """主函数"""
    args = parse_args()

    # 设置日志级别
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # 验证API密钥
    if not args.api_key or args.api_key == "your_api_key":
        print("错误: 请提供有效的智谱AI API密钥")
        print("获取方式: https://open.bigmodel.cn/")
        sys.exit(1)

    # 创建配置
    config = Config(
        api_key=args.api_key,
        api_model=args.model,
        gif_duration=args.gif_duration,
        gif_fps=args.gif_fps,
        gif_width=args.gif_width,
        output_dir=args.output_dir,
        gifs_dir=args.output_dir / "gifs",
        article_file=args.output_dir / "article.md",
        cookies_file=args.cookies
    )

    # 创建处理器
    processor = VideoToArticle(config)

    # 处理视频
    logger.info(f"处理视频: {args.url}")
    result = processor.process(args.url, args.video_title)

    # 打印结果
    print_result(result)

    # 返回退出码
    sys.exit(0 if result.success else 1)


if __name__ == '__main__':
    main()
