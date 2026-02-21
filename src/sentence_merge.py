"""
英文字幕断句合并模块

将碎片化的YouTube自动字幕合并成完整的句子
"""

import logging
import re
from typing import List

from .config import Subtitle

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# 特殊标记（需要跳过）
SPECIAL_MARKERS = {
    '[music]', '[applause]', '[laughter]', '[silence]',
    'Music', 'Applause', 'Laughter', 'Silence',
    '[Music]', '[Applause]', '[Laughter]', '[Silence]'
}

# 句子开始标记（新句子开始）
SENTENCE_STARTERS = {
    'now', 'so', 'okay', 'but', 'however', 'well',
    'first', 'second', 'third', 'finally', 'lastly',
    'hey', 'hi', 'hello', 'guys', 'everyone',
    'today', 'this', 'let', 'when', 'if', 'what'
}


def merge_subtitles_to_sentences(
    subtitles: List[Subtitle],
    max_gap: float = 3.0,
    min_length: int = 20
) -> List[Subtitle]:
    """
    将碎片化的字幕合并成完整的句子

    Args:
        subtitles: 原始字幕列表（可能包含碎片）
        max_gap: 合并的最大时间间隔（秒），默认3秒
        min_length: 合并后的最小字符数，默认20

    Returns:
        合并后的完整句子列表

    合并规则：
    1. 时间间隔小于max_gap秒的相邻字幕合并
    2. 合并后检查是否构成完整句子（以.!?结尾）
    3. 过滤掉纯音乐标记[Music]、[Applause]等
    4. 保留第一句的开始时间作为时间戳

    示例：
        输入：
        [22.9s] "Hey, how's it going? If you're an"
        [25.5s] "experienced jumper and you pretty much"
        [27.4s] "have the basics down."

        输出：
        [22.9s] "Hey, how's it going? If you're an experienced jumper and you pretty much have the basics down."
    """
    if not subtitles:
        return []

    logger.info(f"开始断句合并：原始字幕 {len(subtitles)} 条")

    merged = []
    current_sentence = None

    for i, sub in enumerate(subtitles):
        text = clean_subtitle_text(sub.text)

        # 跳过空文本和特殊标记
        if not text:
            continue
        if is_special_marker(text):
            continue

        if current_sentence is None:
            # 第一条有效字幕
            current_sentence = Subtitle(
                index=sub.index,
                start_time=sub.start_time,
                end_time=sub.end_time,
                text=text,
                lang=sub.lang
            )
        elif should_continue_merging(current_sentence, sub, max_gap):
            # 合并到当前句子
            current_sentence.text += " " + text
            current_sentence.end_time = sub.end_time
        else:
            # 完成当前句子，开始新句子
            merged.append(current_sentence)
            current_sentence = Subtitle(
                index=sub.index,
                start_time=sub.start_time,
                end_time=sub.end_time,
                text=text,
                lang=sub.lang
            )

    # 添加最后一个句子
    if current_sentence:
        merged.append(current_sentence)

    # 过滤掉太短的句子（可能是噪音）
    result = [s for s in merged if len(s.text) >= min_length]

    logger.info(f"断句合并完成：原始 {len(subtitles)} 条 -> 合并后 {len(result)} 条完整句子")

    return result


def should_continue_merging(current: Subtitle, next_sub: Subtitle, max_gap: float) -> bool:
    """
    判断两条字幕是否应该继续合并

    规则：
    1. 时间间隔小于max_gap
    2. 当前文本不以句号、问号、感叹号结尾
    3. 下一条不是新的段落开始（如"Okay," "So," "Now,"等）
    """
    # 检查时间间隔
    time_gap = next_sub.start_time - current.end_time
    if time_gap > max_gap:
        return False

    # 检查当前句子是否完整
    if is_complete_sentence(current.text):
        # 当前句子已经完整，但如果是列举模式可以继续
        if not is_listing_pattern(current.text, next_sub.text):
            return False

    # 检查下一条是否是新句子的开始
    if is_new_sentence_start(next_sub.text):
        return False

    return True


def is_complete_sentence(text: str) -> bool:
    """
    判断文本是否构成完整句子

    完整句子通常以 . ! ? 结尾
    """
    text = text.strip()
    if not text:
        return False

    # 检查是否以标点符号结尾
    last_char = text[-1]
    if last_char in '.!?':
        return True

    return False


def is_new_sentence_start(text: str) -> bool:
    """
    判断是否是新句子的开始

    检查是否以句子开始标记开头
    """
    text = text.strip().lower()

    # 移除引号
    text = text.strip('"\'')

    # 获取第一个单词
    words = text.split()
    if not words:
        return False

    first_word = words[0].rstrip(',:.')

    return first_word in SENTENCE_STARTERS


def is_listing_pattern(current_text: str, next_text: str) -> bool:
    """
    判断是否是列举模式

    例如："The four mistakes are: first, ... second, ..."
    """
    current_lower = current_text.lower()
    next_lower = next_text.lower()

    # 检查当前是否是列举的引入句
    listing_intro_words = ['are', 'include', 'following', 'is', 'mistakes', 'tips', 'steps']
    if any(word in current_lower for word in listing_intro_words):
        # 检查是否以冒号或逗号结尾（列举的标志）
        if current_text.rstrip()[-1:] in ':,':
            return True

    return False


def is_special_marker(text: str) -> bool:
    """
    判断是否是特殊标记（音乐、掌声等）
    """
    text_lower = text.lower().strip()
    return text_lower in SPECIAL_MARKERS or text_lower in [m.lower() for m in SPECIAL_MARKERS]


def clean_subtitle_text(text: str) -> str:
    """
    清理字幕文本：
    - 移除[Music]、[Applause]等标记
    - 移除多余的空白字符
    - 修正断句处的空格
    """
    # 先移除方括号内的所有内容（如 [Music], [Applause]）
    text = re.sub(r'\[[^\[\]]*\]', '', text)

    # 移除特殊标记（没有方括号的）
    for marker in SPECIAL_MARKERS:
        text = text.replace(marker, '')

    # 移除HTML标签
    text = re.sub(r'<[^>]+>', '', text)

    # 规范化空格
    text = ' '.join(text.split())

    return text.strip()


def format_merged_sentences(subtitles: List[Subtitle]) -> str:
    """
    将合并后的字幕格式化为可读文本

    用于调试和验证断句效果
    """
    lines = []
    for sub in subtitles:
        lines.append(f"[{sub.start_timestamp}] {sub.text}")
    return '\n'.join(lines)


if __name__ == "__main__":
    # 测试代码
    test_subtitles = [
        Subtitle(1, 22.9, 25.5, "Hey, how's it going? If you're an"),
        Subtitle(2, 25.5, 27.4, "experienced jumper and you pretty much"),
        Subtitle(3, 27.4, 30.0, "have the basics down, you're past this"),
        Subtitle(4, 30.0, 33.0, "video. But this video is for you guys"),
        Subtitle(5, 35.0, 38.0, "[Music]"),
        Subtitle(6, 40.0, 43.0, "Now, let's talk about the first mistake."),
    ]

    merged = merge_subtitles_to_sentences(test_subtitles)
    print(format_merged_sentences(merged))
