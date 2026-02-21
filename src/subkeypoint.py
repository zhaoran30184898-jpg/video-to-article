"""
子关键点识别模块

使用 GLM-4.7 将父关键点拆分为2-4个子关键点
"""

import json
import logging
from typing import List, Optional

try:
    from zhipuai import ZhipuAI
except ImportError:
    ZhipuAI = None

from .config import KeyPoint, Subtitle

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def identify_subkeypoints(
    parent_keypoint: KeyPoint,
    subtitles: List[Subtitle],
    api_key: str,
    model: str = "glm-4.7",
    min_count: int = 2,
    max_count: int = 4
) -> List[KeyPoint]:
    """
    使用AI将父关键点拆分为子关键点

    Args:
        parent_keypoint: 父关键点
        subtitles: 完整字幕列表
        api_key: 智谱AI API密钥
        model: 使用的模型名称
        min_count: 最少子关键点数量
        max_count: 最多子关键点数量

    Returns:
        子关键点列表
    """
    if ZhipuAI is None:
        raise ImportError("zhipuai 未安装，请运行: pip install zhipuai")

    logger.info(f"[父关键点#{parent_keypoint.index}] 识别子关键点: {parent_keypoint.description}")

    # 构建字幕上下文
    context = _build_context_subtitles(subtitles, parent_keypoint)

    # 构建prompt
    prompt = _build_subkeypoint_prompt(parent_keypoint, context, min_count, max_count)

    try:
        client = ZhipuAI(api_key=api_key)

        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "你是一个专业的运动动作分析师。你擅长将复杂的动作分解为多个具体的、可可视化的子动作步骤。"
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
        logger.debug(f"AI响应: {response_text[:200]}...")

        subkeypoints = _parse_subkeypoint_response(response_text, parent_keypoint)

        logger.info(f"[OK] 识别到 {len(subkeypoints)} 个子关键点")
        return subkeypoints

    except Exception as e:
        logger.error(f"[FAIL] 子关键点识别失败: {e}")
        # 返回父关键点本身作为唯一子关键点（降级处理）
        fallback = KeyPoint(
            index=parent_keypoint.index * 100 + 1,
            description=parent_keypoint.description,
            timestamp=parent_keypoint.timestamp,
            importance=parent_keypoint.importance,
            start_time=parent_keypoint.start_time,
            end_time=parent_keypoint.end_time
        )
        fallback.parent_id = parent_keypoint.index
        return [fallback]


def _build_context_subtitles(
    subtitles: List[Subtitle],
    parent_keypoint: KeyPoint,
    context_margin: float = 30.0
) -> List[Subtitle]:
    """
    构建父关键点时间范围内的字幕上下文

    Args:
        subtitles: 完整字幕列表
        parent_keypoint: 父关键点
        context_margin: 时间边距（秒）

    Returns:
        相关字幕列表
    """
    start = parent_keypoint.start_time - context_margin
    end = parent_keypoint.end_time + context_margin

    context_subs = [
        sub for sub in subtitles
        if sub.start_time >= start and sub.end_time <= end
    ]

    return context_subs


def _build_subkeypoint_prompt(
    parent: KeyPoint,
    context: List[Subtitle],
    min_count: int,
    max_count: int
) -> str:
    """构建子关键点识别的prompt"""

    # 格式化字幕上下文
    context_text = "\n".join(
        f"[{sub.start_timestamp}] {sub.text}"
        for sub in context[:20]  # 限制数量
    ) if context else "（无相关字幕）"

    return f"""你是专业的运动动作分析师。请将父关键动作拆分为{min_count}-{max_count}个子关键点。

**父关键点：** {parent.description}
**时间范围：** {parent.start_timestamp} - {parent.start_timestamp} (约{parent.duration:.1f}秒)
**动作峰值时间：** {parent.start_timestamp}

**字幕上下文：**
{context_text}

**拆分要求：**
1. 识别{min_count}-{max_count}个具体的子动作步骤
2. 每个子关键点应该是一个独立的、可可视化的动作瞬间
3. 子关键点在时间范围内均匀分布
4. 每个子关键点描述简洁（8-12字）
5. 时间戳应该在父关键点的时间范围内

**返回格式：**
纯JSON数组，不要包含其他说明文字：

[
  {{"index": 1, "description": "准备姿势下蹲", "timestamp": 45.2, "importance": 7}},
  {{"index": 2, "description": "腿部发力瞬间", "timestamp": 47.5, "importance": 9}}
]

**注意事项：**
- timestamp应该是秒数（例如 45.5）
- 所有时间戳应该在 {parent.start_time:.1f} 到 {parent.end_time:.1f} 之间
- 返回纯JSON，不要用```包裹"""


def _parse_subkeypoint_response(
    response_text: str,
    parent: KeyPoint
) -> List[KeyPoint]:
    """解析AI响应，提取子关键点"""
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

    if json_start == -1 or json_end == 0:
        raise ValueError(f"无法从响应中提取JSON: {response_text[:200]}")

    json_str = response_text[json_start:json_end]

    try:
        data = json.loads(json_str)
        subkeypoints = []

        for item in data:
            # 计算子关键点的全局索引：父索引*100 + 子索引
            global_index = parent.index * 100 + item['index']

            # 创建子关键点
            kp = KeyPoint(
                index=global_index,
                description=item['description'],
                timestamp=float(item['timestamp']),
                importance=int(item['importance'])
            )
            kp.parent_id = parent.index

            subkeypoints.append(kp)

        return subkeypoints

    except json.JSONDecodeError as e:
        logger.error(f"JSON解析失败: {e}")
        logger.error(f"原始内容: {json_str[:500]}")
        raise ValueError(f"无法解析子关键点JSON: {e}")


def create_hierarchical_keypoints(
    parent_keypoints: List[KeyPoint],
    subtitles: List[Subtitle],
    api_key: str,
    model: str = "glm-4.7"
) -> List[KeyPoint]:
    """
    创建层级关键点结构

    Args:
        parent_keypoints: 父关键点列表
        subtitles: 字幕列表
        api_key: API密钥
        model: 模型名称

    Returns:
        父关键点列表（包含子关键点）
    """
    logger.info("=" * 50)
    logger.info(f"开始创建层级关键点结构，共 {len(parent_keypoints)} 个父关键点")
    logger.info("=" * 50)

    for parent in parent_keypoints:
        try:
            subkeypoints = identify_subkeypoints(
                parent, subtitles, api_key, model
            )
            parent.sub_keypoints = subkeypoints
            logger.info(f"[OK] 父关键点#{parent.index}: {len(subkeypoints)}个子关键点")

        except Exception as e:
            logger.error(f"[FAIL] 父关键点#{parent.index} 子关键点识别失败: {e}")
            # 创建一个默认的子关键点
            fallback = KeyPoint(
                index=parent.index * 100 + 1,
                description=parent.description,
                timestamp=parent.timestamp,
                importance=parent.importance,
                start_time=parent.start_time,
                end_time=parent.end_time
            )
            fallback.parent_id = parent.index
            parent.sub_keypoints = [fallback]

    total_subkeypoints = sum(len(p.sub_keypoints) for p in parent_keypoints)
    logger.info("=" * 50)
    logger.info(f"层级关键点创建完成: {len(parent_keypoints)} 个父关键点, {total_subkeypoints} 个子关键点")
    logger.info("=" * 50)

    return parent_keypoints
