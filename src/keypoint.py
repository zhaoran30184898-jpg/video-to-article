"""
关键点识别模块

使用 GLM-4.7 分析字幕，识别运动动作的关键点
支持层级关键点结构（父关键点 + 子关键点）
"""

import json
import logging
from typing import List, Optional

try:
    from zhipuai import ZhipuAI
except ImportError:
    ZhipuAI = None

from .config import KeyPoint, Subtitle
from .subkeypoint import create_hierarchical_keypoints

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def identify_keypoints(
    subtitles: List[Subtitle],
    api_key: str,
    model: str = "glm-4.7",
    max_keypoints: int = 8
) -> List[KeyPoint]:
    """
    使用AI分析字幕，识别关键动作点

    Args:
        subtitles: 字幕列表
        api_key: 智谱AI API密钥
        model: 使用的模型名称
        max_keypoints: 最多识别的关键点数量

    Returns:
        关键点列表
    """
    if ZhipuAI is None:
        raise ImportError("zhipuai 未安装，请运行: pip install zhipuai")

    logger.info(f"使用 {model} 识别关键点...")

    # 构建字幕文本
    transcript_text = _build_transcript_text(subtitles)

    # 构建prompt
    prompt = _build_keypoint_prompt(transcript_text, max_keypoints)

    try:
        client = ZhipuAI(api_key=api_key)

        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "你是一个专业的运动教学分析师，擅长从视频字幕中识别关键动作点。"
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.3,
        )

        # 解析响应
        response_text = response.choices[0].message.content
        logger.info(f"AI响应: {response_text[:200]}...")

        keypoints = _parse_keypoint_response(response_text)

        logger.info(f"成功识别 {len(keypoints)} 个关键点")
        return keypoints

    except Exception as e:
        logger.error(f"关键点识别失败: {e}")
        raise


def _build_transcript_text(subtitles: List[Subtitle], max_count: int = 50) -> str:
    """
    构建字幕文本用于AI分析

    Args:
        subtitles: 断句合并后的字幕列表
        max_count: 最多使用的字幕条数（增加到50条完整句子）

    Returns:
        格式化的字幕文本
    """
    if not subtitles:
        return "（无字幕内容）"

    # 断句后是完整句子，直接按顺序取
    selected = subtitles[:max_count] if len(subtitles) > max_count else subtitles

    lines = []
    for sub in selected:
        lines.append(f"[{sub.start_timestamp}] {sub.text}")
    return '\n'.join(lines)


def _build_keypoint_prompt(transcript: str, max_keypoints: int) -> str:
    """构建关键点识别的prompt"""
    return f"""请分析以下运动教学视频的字幕，识别出 {max_keypoints} 个最重要的动作关键点。

字幕内容：
{transcript}

请以JSON格式返回关键点列表，每个关键点包含：
- index: 序号（从1开始）
- description: 动作描述（简洁明了，10-15字）
- timestamp: 该动作出现的时间点（从字幕时间戳推断，格式为秒数，例如 123.5）
- importance: 重要性评分（1-10分，10分最重要）

注意事项：
1. 优先选择动作转换、技术要点、常见错误等关键时刻
2. timestamp应该是整数，直接从字幕时间戳转换（例如 "01:23:30" 应转为 83.5 秒 = 1*60 + 23.5）
3. 时间戳转换公式：小时*3600 + 分钟*60 + 秒
4. 返回纯JSON格式，不要包含其他说明文字

返回格式示例：
[
  {{"index": 1, "description": "准备姿势站立", "timestamp": 15.0, "importance": 7}},
  {{"index": 2, "description": "下蹲动作要点", "timestamp": 45.5, "importance": 9}}
]"""


def _parse_keypoint_response(response_text: str) -> List[KeyPoint]:
    """解析AI响应，提取关键点"""
    # 尝试提取JSON
    json_start = response_text.find('[')
    json_end = response_text.rfind(']') + 1

    if json_start == -1 or json_end == 0:
        # 尝试查找代码块中的JSON
        if '```' in response_text:
            lines = response_text.split('```')
            for line in lines:
                if '[' in line and ']' in line:
                    json_start = line.find('[')
                    json_end = line.rfind(']') + 1
                    response_text = line[json_start:json_end]
                    break
        else:
            raise ValueError(f"无法从响应中提取JSON: {response_text[:200]}")

    if json_start == -1 or json_end == 0:
        raise ValueError(f"响应格式不正确: {response_text[:200]}")

    json_str = response_text[json_start:json_end]

    try:
        data = json.loads(json_str)
        keypoints = []

        for item in data:
            keypoints.append(KeyPoint(
                index=item['index'],
                description=item['description'],
                timestamp=float(item['timestamp']),
                importance=int(item['importance'])
            ))

        return keypoints

    except json.JSONDecodeError as e:
        logger.error(f"JSON解析失败: {e}")
        logger.error(f"原始内容: {json_str[:500]}")
        raise ValueError(f"无法解析关键点JSON: {e}")


def identify_hierarchical_keypoints(
    subtitles: List[Subtitle],
    api_key: str,
    model: str = "glm-4.7",
    max_parent_keypoints: int = 8
) -> List[KeyPoint]:
    """
    识别层级关键点结构（父关键点 + 子关键点）

    Args:
        subtitles: 字幕列表
        api_key: 智谱AI API密钥
        model: 使用的模型名称
        max_parent_keypoints: 父关键点最大数量

    Returns:
        父关键点列表（每个包含子关键点）
    """
    logger.info("=" * 50)
    logger.info("开始识别层级关键点结构...")
    logger.info("=" * 50)

    # Step 1: 识别父关键点
    logger.info("Step 1: 识别父关键点...")
    parent_keypoints = identify_keypoints(
        subtitles, api_key, model, max_parent_keypoints
    )

    if not parent_keypoints:
        logger.warning("未识别到任何父关键点")
        return []

    logger.info(f"识别到 {len(parent_keypoints)} 个父关键点")

    # Step 2: 为每个父关键点识别子关键点
    logger.info("Step 2: 为每个父关键点识别子关键点...")
    hierarchical_keypoints = create_hierarchical_keypoints(
        parent_keypoints, subtitles, api_key, model
    )

    return hierarchical_keypoints


def get_all_keypoints_flat(hierarchical_keypoints: List[KeyPoint]) -> List[KeyPoint]:
    """
    将层级关键点展平为列表

    Args:
        hierarchical_keypoints: 父关键点列表

    Returns:
        所有关键点的扁平列表（包含父关键点和子关键点）
    """
    all_keypoints = []
    for parent in hierarchical_keypoints:
        all_keypoints.append(parent)
        all_keypoints.extend(parent.sub_keypoints)
    return all_keypoints


def get_subkeypoints_only(hierarchical_keypoints: List[KeyPoint]) -> List[KeyPoint]:
    """
    获取所有子关键点（不包括父关键点）

    Args:
        hierarchical_keypoints: 父关键点列表

    Returns:
        子关键点列表
    """
    subkeypoints = []
    for parent in hierarchical_keypoints:
        subkeypoints.extend(parent.sub_keypoints)
    return subkeypoints
