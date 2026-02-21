"""
测试断句合并功能
"""

import unittest
from src.sentence_merge import (
    merge_subtitles_to_sentences,
    should_continue_merging,
    is_complete_sentence,
    is_new_sentence_start,
    clean_subtitle_text,
    is_special_marker
)
from src.config import Subtitle


class TestSentenceMerge(unittest.TestCase):
    """测试断句合并功能"""

    def test_merge_fragments(self):
        """测试碎片字幕合并"""
        subtitles = [
            Subtitle(1, 22.9, 25.5, "Hey, how's it going? If you're an"),
            Subtitle(2, 25.5, 27.4, "experienced jumper and you pretty much"),
            Subtitle(3, 27.4, 30.0, "have the basics down."),
        ]

        result = merge_subtitles_to_sentences(subtitles)

        self.assertEqual(len(result), 1)
        self.assertIn("experienced jumper", result[0].text)
        self.assertEqual(result[0].start_time, 22.9)

    def test_filter_music_markers(self):
        """测试音乐标记过滤"""
        subtitles = [
            Subtitle(1, 10.0, 12.0, "Hey guys, welcome back"),
            Subtitle(2, 12.0, 15.0, "[Music]"),
            Subtitle(3, 15.0, 18.0, "Today we're going to talk about jumping"),
        ]

        result = merge_subtitles_to_sentences(subtitles)

        # 应该过滤掉 [Music] 标记
        self.assertEqual(len(result), 2)
        self.assertNotIn("[Music]", result[0].text)
        self.assertNotIn("[Music]", result[1].text)

    def test_sentence_boundary_detection(self):
        """测试句子边界检测"""
        # 以句号结尾的句子
        self.assertTrue(is_complete_sentence("This is a sentence."))
        self.assertTrue(is_complete_sentence("What's up?"))
        self.assertTrue(is_complete_sentence("Wow!"))

        # 不完整的句子
        self.assertFalse(is_complete_sentence("This is an incomplete"))
        self.assertFalse(is_complete_sentence(""))

    def test_new_sentence_start(self):
        """测试新句子开始检测"""
        # 这些是新句子开始
        self.assertTrue(is_new_sentence_start("Now, let's talk about"))
        self.assertTrue(is_new_sentence_start("So, the next step is"))
        self.assertTrue(is_new_sentence_start("Okay, here's what you need"))
        self.assertTrue(is_new_sentence_start("Hey guys, welcome"))

        # 这些不是新句子开始
        self.assertFalse(is_new_sentence_start("and then you go"))
        self.assertFalse(is_new_sentence_start("to the next level"))

    def test_clean_subtitle_text(self):
        """测试字幕文本清理"""
        # 移除 [Music] 标记
        self.assertEqual(clean_subtitle_text("This is great [Music]"), "This is great")

        # 移除多个空格
        self.assertEqual(clean_subtitle_text("This    is    great"), "This is great")

        # 移除 HTML 标签
        self.assertEqual(clean_subtitle_text("This is <b>great</b>"), "This is great")

    def test_special_marker_detection(self):
        """测试特殊标记检测"""
        self.assertTrue(is_special_marker("[Music]"))
        self.assertTrue(is_special_marker("[Applause]"))
        self.assertTrue(is_special_marker("Music"))
        self.assertFalse(is_special_marker("This is text"))

    def test_time_gap_merging(self):
        """测试时间间隔合并判断"""
        # 创建测试字幕
        current = Subtitle(1, 10.0, 15.0, "This is the first part")
        next_close = Subtitle(2, 15.5, 18.0, "and this is close")
        next_far = Subtitle(3, 25.0, 28.0, "this is far away")

        # 间隔小的应该合并
        self.assertTrue(should_continue_merging(current, next_close, max_gap=3.0))

        # 间隔大的不应该合并
        self.assertFalse(should_continue_merging(current, next_far, max_gap=3.0))

    def test_complex_merge_scenario(self):
        """测试复杂合并场景"""
        subtitles = [
            Subtitle(1, 10.0, 12.0, "Hey, how's it going? If you're an"),
            Subtitle(2, 12.0, 14.0, "experienced rider and you"),
            Subtitle(3, 14.0, 16.0, "have the basics down."),
            Subtitle(4, 16.5, 18.0, "[Music]"),
            Subtitle(5, 20.0, 22.0, "Now, let's talk about"),
            Subtitle(6, 22.0, 24.0, "the first mistake."),
        ]

        result = merge_subtitles_to_sentences(subtitles, max_gap=3.0)

        # 应该合并成3个句子
        self.assertEqual(len(result), 2)

        # 第一个句子包含前三条的合并内容
        self.assertIn("experienced rider", result[0].text)

        # 第二个句子从 "Now" 开始
        self.assertIn("first mistake", result[1].text)


if __name__ == '__main__':
    unittest.main()
