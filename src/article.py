"""
文章生成模块

使用 GLM-4.7 生成带 GIF 的中文文章
支持层级关键点结构和教学大纲
"""

import json
import logging
from typing import List, Dict, Optional
from pathlib import Path

try:
    from zhipuai import ZhipuAI
except ImportError:
    ZhipuAI = None

from .config import KeyPoint, Subtitle

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def generate_article(
    video_url: str,
    video_title: str,
    subtitles: List[Subtitle],
    keypoints: List[KeyPoint],
    gif_paths: Dict[int, Path],
    api_key: str,
    model: str = "glm-4.7",
    hierarchical: bool = True
) -> str:
    """
    生成带 GIF 的 Markdown 文章

    Args:
        video_url: 视频URL
        video_title: 视频标题
        subtitles: 字幕列表
        keypoints: 关键点列表（可以是父关键点列表或扁平列表）
        gif_paths: GIF路径映射 {index: Path}
        api_key: 智谱AI API密钥
        model: 使用的模型名称
        hierarchical: 是否使用层级结构

    Returns:
        Markdown格式的文章内容
    """
    if ZhipuAI is None:
        raise ImportError("zhipuai 未安装，请运行: pip install zhipuai")

    logger.info("生成文章内容...")

    # 检测是否为层级结构
    is_hierarchical = hierarchical and any(kp.is_parent for kp in keypoints)

    if is_hierarchical:
        logger.info("使用层级结构生成文章")
        prompt = _build_hierarchical_article_prompt(
            video_title, subtitles, keypoints, gif_paths
        )
    else:
        logger.info("使用扁平结构生成文章")
        prompt = _build_article_prompt(video_title, subtitles, keypoints, gif_paths)

    try:
        client = ZhipuAI(api_key=api_key)

        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": _get_system_prompt()
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.7,
        )

        article = response.choices[0].message.content
        logger.info("文章生成完成")

        return article

    except Exception as e:
        logger.error(f"文章生成失败: {e}")
        raise


def _get_system_prompt() -> str:
    """获取系统提示词"""
    return """你是一个专业的运动教学文章作者。你擅长将运动教学视频内容转化为图文并茂的中文文章。

你的文章风格：
- 标题吸引人，使用表情符号
- 使用第一人称"我"进行叙述，还原视频中的教学场景
- 按照时间顺序（从早到晚）组织内容
- 保持讲述人的教学逻辑和过渡方式
- 每个子关键点配 GIF 动图 + 详细说明
- 使用口语化、亲切的教学语气

文章结构：
1. 标题（使用表情符号）

2. 📚 课程大纲
   - 按照父关键点组织，列出每个部分的子关键点
   - 使用清晰的层级结构

3. 开场白（以第一人称介绍，说明要教的内容）

4. 详细教学
   - 按时间顺序遍历所有子关键点
   - 每个子关键点一段详细说明 + GIF
   - 使用过渡语句连接各个动作（如"接下来"、"然后"、"现在"等）
   - 标注所属的父关键点部分

5. 整体注意事项（合并所有子关键点的注意点）

6. 总结性鼓励（第一人称）

叙述要求：
- 使用"我"作为叙述主体
- 严格按照视频中的时间顺序
- 保持原有教学步骤和逻辑
- 不要添加视频中没有的内容
- 使用口语化的教学语气
- 英文原句的语气和风格要保留（如感叹、强调等）

GIF 引用格式在每个子关键点说明后添加：![GIF](gifs/文件名.gif)"""


def _build_article_prompt(
    video_title: str,
    subtitles: List[Subtitle],
    keypoints: List[KeyPoint],
    gif_paths: Dict[int, Path]
) -> str:
    """构建文章生成的prompt"""

    # 英文字幕摘要（断句后的完整句子）
    transcript_summary = _build_transcript_summary(subtitles)

    # 关键点按时间戳排序
    sorted_keypoints = sorted(keypoints, key=lambda kp: kp.timestamp)

    keypoints_info = []
    for kp in sorted_keypoints:
        gif_file = gif_paths.get(kp.index)
        gif_ref = f"![GIF](gifs/{gif_file.name})" if gif_file else ""

        keypoints_info.append(
            f"**{kp.description}** (时间: {kp.start_timestamp}, 重要性: {kp.importance}/10)\n"
            f"GIF: {gif_ref}"
        )

    keypoints_text = "\n\n".join(keypoints_info)

    return f"""请以第一人称视角，将这个运动教学视频转化为教学文章。

**视频标题：** {video_title}

**英文字幕（已按时间顺序整理为完整句子）：**
{transcript_summary}

**关键动作节点（按时间顺序）：**
{keypoints_text}

**写作要求：**

1. **第一人称叙述**：使用"我"来还原视频中的教学场景，比如：
   - "Hey guys, today I'm going to show you..." → "嘿伙计们，今天我要教你们..."
   - "Let me demonstrate..." → "让我来演示..."
   - "Notice how I..." → "注意我是如何..."

2. **按时间顺序**：从视频开头开始，按照关键点的时间戳顺序叙述：
   - 使用过渡语句："首先"、"接下来"、"然后"、"最后"
   - 在每个关键动作处，说明对应的时间点

3. **保持原有叙述风格**：
   - 保留英文原句的语气（感叹、强调、停顿等）
   - 使用口语化的教学语气
   - 不要添加视频中没有的内容

4. **文章格式**：
   - 标题：使用表情符号，吸引人的标题
   - 开场白：第一人称介绍要教的内容
   - 正文：按时间顺序，每个关键点一段详细说明 + GIF
   - 注意事项：列出3-5个重要提醒
   - 总结：简短的鼓励性结语

**示例段落格式：**
## 动作分解

首先，让我来演示起跳的准备姿势。Hey guys, pay attention here - you need to keep your body relaxed... 你需要保持身体放松，膝盖微曲...
![GIF](gifs/keypoint_01_xxx.gif)

接下来，我会告诉你如何掌握起跳时机。Now this is important - when the suspension is compressed... 当避震器被压缩到最低点时...
![GIF](gifs/keypoint_02_xxx.gif)

请开始生成文章。"""


def _build_transcript_summary(subtitles: List[Subtitle], max_count: int = 30) -> str:
    """
    将字幕摘要格式化（断句后的完整句子）

    Args:
        subtitles: 断句合并后的字幕列表
        max_count: 最多保留的字幕条数（默认30条完整句子）

    Returns:
        格式化的字幕摘要

    注意：
    - 由于已经断句合并，每条都是完整句子
    - 不再需要"每N条取1条"，可以直接取前N条或均匀采样
    """
    if not subtitles:
        return "（无字幕内容）"

    # 断句后已经是完整句子，直接按顺序取
    # 如果字幕太多，均匀采样以覆盖整个视频
    if len(subtitles) <= max_count:
        selected = subtitles
    else:
        # 均匀采样：确保覆盖整个视频
        step = len(subtitles) / max_count
        selected = [subtitles[int(i * step)] for i in range(max_count)]

    lines = []
    for sub in selected:
        lines.append(f"[{sub.start_timestamp}] {sub.text}")
    return "\n".join(lines)


def save_article(content: str, output_path: Path) -> Path:
    """保存文章到文件"""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(content)

    logger.info(f"文章已保存: {output_path}")
    return output_path


def create_article_with_metadata(
    video_url: str,
    video_title: str,
    subtitles: List[Subtitle],
    keypoints: List[KeyPoint],
    gif_paths: Dict[int, Path],
    api_key: str,
    output_path: Path
) -> dict:
    """
    创建完整文章并保存，包含元数据

    Returns:
        包含文章内容和元数据的字典
    """
    article = generate_article(
        video_url, video_title, subtitles, keypoints, gif_paths, api_key
    )

    # 添加元数据头部
    metadata = f"""---
title: {video_title}
source: {video_url}
keypoints: {len(keypoints)}
---

"""

    full_content = metadata + article
    save_article(full_content, output_path)

    return {
        "content": full_content,
        "path": str(output_path),
        "keypoints_count": len(keypoints),
        "gifs_count": sum(1 for p in gif_paths.values() if p is not None)
    }


def _build_hierarchical_article_prompt(
    video_title: str,
    subtitles: List[Subtitle],
    hierarchical_keypoints: List[KeyPoint],
    gif_paths: Dict[int, Path]
) -> str:
    """
    构建层级文章生成的prompt

    Args:
        video_title: 视频标题
        subtitles: 字幕列表
        hierarchical_keypoints: 父关键点列表（包含子关键点）
        gif_paths: GIF路径映射

    Returns:
        构建的prompt字符串
    """
    # 英文字幕摘要
    transcript_summary = _build_transcript_summary(subtitles)

    # 生成课程大纲
    outline = _generate_outline(hierarchical_keypoints)

    # 生成子关键点详情
    subkeypoints_details = _build_subkeypoints_details(hierarchical_keypoints, gif_paths)

    return f"""请以第一人称视角，将这个运动教学视频转化为带大纲的教学文章。

**视频标题：** {video_title}

**英文字幕（已按时间顺序整理为完整句子）：**
{transcript_summary}

---

## 📚 参考课程大纲

请按以下结构组织文章：

{outline}

---

## 子关键点详细信息

{subkeypoints_details}

---

**写作要求：**

1. **文章开头**：添加完整的课程大纲，使用 📚 图标

2. **第一人称叙述**：使用"我"来还原视频中的教学场景

3. **按时间顺序**：按照子关键点的时间戳顺序叙述，标注所属的父关键点部分

4. **GIF展示**：每个子关键点说明后添加对应的GIF

5. **过渡语句**：使用"首先"、"接下来"、"然后"、"最后"等连接词

6. **层级结构**：使用二级标题（##）标注父关键点部分，三级标题（###）标注子关键点

**示例格式：**

# 🚴 山地车跳跃技巧完整指南

## 📚 课程大纲

### 第一部分：准备姿势
- 子关键点1：身体重心调整
- 子关键点2：握姿准备

### 第二部分：起跳技巧
- ...

## 开场白

嘿伙计们，今天我要教你们...

## 第一部分：准备姿势

首先，让我们从准备姿势开始...

### 子关键点1：身体重心调整

[详细说明...]
![GIF](gifs/sub_01_01_xxx.gif)

### 子关键点2：握姿准备

接下来，注意我的握姿...
![GIF](gifs/sub_01_02_xxx.gif)

## 第二部分：起跳技巧

现在让我们进入起跳部分...

---

请开始生成文章。"""


def _generate_outline(hierarchical_keypoints: List[KeyPoint]) -> str:
    """
    生成课程大纲文本

    Args:
        hierarchical_keypoints: 父关键点列表

    Returns:
        大纲Markdown文本
    """
    outline_lines = []

    for idx, parent in enumerate(hierarchical_keypoints, 1):
        part_num = f"第{idx}部分"
        outline_lines.append(f"### {part_num}：{parent.description}")

        for sub in parent.sub_keypoints:
            outline_lines.append(f"- {sub.description}")

        outline_lines.append("")  # 空行分隔

    return "\n".join(outline_lines)


def _build_subkeypoints_details(
    hierarchical_keypoints: List[KeyPoint],
    gif_paths: Dict[int, Path]
) -> str:
    """
    构建子关键点详情文本

    Args:
        hierarchical_keypoints: 父关键点列表
        gif_paths: GIF路径映射

    Returns:
        详情文本
    """
    details_lines = []

    for parent in hierarchical_keypoints:
        details_lines.append(f"\n**父关键点：{parent.description}**")
        details_lines.append(f"时间范围：{parent.start_timestamp} - {parent.end_timestamp}")
        details_lines.append("")

        for sub in parent.sub_keypoints:
            gif_file = gif_paths.get(sub.index)
            gif_ref = f"![GIF](gifs/{gif_file.name})" if gif_file else "[GIF缺失]"

            details_lines.append(
                f"**{sub.description}** (时间: {sub.start_timestamp}, 重要性: {sub.importance}/10)\n"
                f"GIF: {gif_ref}\n"
            )

    return "\n".join(details_lines)
