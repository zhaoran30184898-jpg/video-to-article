"""
集成测试 - 验证断句功能在完整流程中的效果
"""

import unittest
from src.sentence_merge import merge_subtitles_to_sentences
from src.config import Subtitle


class TestSentenceMergeIntegration(unittest.TestCase):
    """测试断句功能的集成效果"""

    def test_youtube_subtitle_scenario(self):
        """测试模拟YouTube自动字幕的场景"""
        # 模拟YouTube自动字幕的碎片化场景
        raw_subtitles = [
            Subtitle(1, 0.0, 2.5, "Hey, how's it going? If you're an"),
            Subtitle(2, 2.5, 4.8, "experienced jumper and you pretty much"),
            Subtitle(3, 4.8, 6.5, "have the basics down, you're past this"),
            Subtitle(4, 6.5, 8.2, "video. But this video is for you guys"),
            Subtitle(5, 8.2, 10.0, "who are just getting started."),
            Subtitle(6, 10.0, 12.5, "[Music]"),
            Subtitle(7, 13.0, 15.5, "Now, let's talk about the first"),
            Subtitle(8, 15.5, 17.0, "mistake that most riders make."),
            Subtitle(9, 18.0, 20.5, "So the first mistake is not"),
            Subtitle(10, 20.5, 22.0, "timing your takeoff correctly."),
        ]

        merged = merge_subtitles_to_sentences(raw_subtitles)

        # 应该合并成3个句子
        self.assertEqual(len(merged), 3)

        # 验证第一个句子（开场白）
        self.assertIn("experienced jumper", merged[0].text)
        self.assertIn("just getting started", merged[0].text)
        self.assertEqual(merged[0].start_time, 0.0)

        # 验证第二个句子（过渡）
        self.assertIn("first mistake", merged[1].text)
        self.assertEqual(merged[1].start_time, 13.0)

        # 验证第三个句子（具体说明）
        self.assertIn("timing your takeoff", merged[2].text)

    def test_subtitle_reduction_ratio(self):
        """测试字幕数量减少比例"""
        # 模拟大量碎片字幕
        raw_subtitles = []
        for i in range(100):
            raw_subtitles.append(
                Subtitle(i + 1, i * 2.0, i * 2.0 + 1.8, f"Word number {i}")
            )

        merged = merge_subtitles_to_sentences(raw_subtitles)

        # 合并后的句子数量应该显著减少
        # 由于每条字幕之间间隔很小（0.2秒），应该大量合并
        self.assertLess(len(merged), len(raw_subtitles))
        print(f"\n原始字幕: {len(raw_subtitles)} 条 -> 合并后: {len(merged)} 条")

    def test_music_markers_filtration(self):
        """测试音乐标记的过滤效果"""
        raw_subtitles = [
            Subtitle(1, 0.0, 3.0, "Welcome to the video"),
            Subtitle(2, 3.0, 6.0, "[Music]"),
            Subtitle(3, 6.0, 8.0, "[Applause]"),
            Subtitle(4, 8.0, 11.0, "Let's get started with the lesson"),
            Subtitle(5, 11.0, 14.0, "[Music]"),
            Subtitle(6, 14.0, 17.0, "First point is important"),
        ]

        merged = merge_subtitles_to_sentences(raw_subtitles)

        # 所有音乐标记应该被过滤
        for subtitle in merged:
            self.assertNotIn("[Music]", subtitle.text)
            self.assertNotIn("[Applause]", subtitle.text)

        # 应该剩下有效内容的句子（3个，因为 "Let" 和 "First" 是新句子开始标记）
        self.assertEqual(len(merged), 3)

    def test_time_based_sentence_breaking(self):
        """测试基于时间的断句"""
        raw_subtitles = [
            Subtitle(1, 0.0, 3.0, "This is the first sentence"),
            Subtitle(2, 3.5, 6.0, "which continues here"),
            Subtitle(3, 10.0, 13.0, "Now this is a new sentence"),
            Subtitle(4, 13.5, 16.0, "with more content here"),
        ]

        merged = merge_subtitles_to_sentences(raw_subtitles, max_gap=3.0)

        # 前两条应该合并（间隔0.5秒）
        # 后两条应该合并（间隔0.5秒）
        # 但前两条和后两条不应该合并（间隔4秒 > 3秒）
        self.assertEqual(len(merged), 2)

        # 验证时间间隔断句
        self.assertIn("first sentence", merged[0].text)
        self.assertIn("new sentence", merged[1].text)


if __name__ == '__main__':
    unittest.main()
