"""
单元测试模块

测试各个模块的基本功能
"""

import pytest
from pathlib import Path
import sys

# 添加src到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.config import Subtitle, KeyPoint, Config


class TestSubtitle:
    """测试字幕数据类"""

    def test_subtitle_creation(self):
        """测试字幕创建"""
        sub = Subtitle(
            index=1,
            start_time=10.5,
            end_time=15.0,
            text="这是一条字幕"
        )
        assert sub.index == 1
        assert sub.start_time == 10.5
        assert sub.end_time == 15.0
        assert sub.text == "这是一条字幕"

    def test_subtitle_duration(self):
        """测试字幕持续时间计算"""
        sub = Subtitle(
            index=1,
            start_time=10.0,
            end_time=15.0,
            text="测试"
        )
        assert sub.duration == 5.0

    def test_subtitle_timestamp(self):
        """测试时间戳格式化"""
        sub = Subtitle(
            index=1,
            start_time=3665.5,  # 1:01:05.5
            end_time=3670.0,
            text="测试"
        )
        assert sub.start_timestamp == "01:01:05"


class TestKeyPoint:
    """测试关键点数据类"""

    def test_keypoint_creation(self):
        """测试关键点创建"""
        kp = KeyPoint(
            index=1,
            description="下蹲动作",
            timestamp=45.0,
            importance=9
        )
        assert kp.index == 1
        assert kp.description == "下蹲动作"
        assert kp.timestamp == 45.0
        assert kp.importance == 9

    def test_keypoint_auto_time_range(self):
        """测试自动设置GIF时间范围"""
        kp = KeyPoint(
            index=1,
            description="测试动作",
            timestamp=60.0,
            importance=8
        )
        # 默认前后各3秒
        assert kp.start_time == 57.0
        assert kp.end_time == 63.0

    def test_keypoint_boundary_handling(self):
        """测试边界处理"""
        kp = KeyPoint(
            index=1,
            description="测试",
            timestamp=1.0,  # 接近0
            importance=5
        )
        # start_time不应该小于0
        assert kp.start_time == 0.0
        assert kp.end_time == 4.0


class TestConfig:
    """测试配置类"""

    def test_config_creation(self):
        """测试配置创建"""
        config = Config(api_key="test_key")
        assert config.api_key == "test_key"
        assert config.api_model == "glm-4.7"
        assert config.gif_duration == 6.0
        assert config.gif_fps == 15
        assert config.gif_width == 480

    def test_config_custom_values(self):
        """测试自定义配置值"""
        config = Config(
            api_key="test_key",
            api_model="glm-4-plus",
            gif_duration=10.0,
            gif_fps=20,
            gif_width=640
        )
        assert config.api_model == "glm-4-plus"
        assert config.gif_duration == 10.0
        assert config.gif_fps == 20
        assert config.gif_width == 640

    def test_output_directories(self):
        """测试输出目录创建"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            config = Config(
                api_key="test_key",
                output_dir=tmpdir / "test_output"
            )
            assert config.output_dir.exists()
            assert config.gifs_dir.exists()


@pytest.mark.integration
class TestTranscriptModule:
    """集成测试：字幕模块（需要网络）"""

    def test_fetch_subtitles_requires_url(self):
        """测试字幕抓取需要有效URL"""
        from src.transcript import fetch_subtitles

        with pytest.raises(Exception):
            fetch_subtitles("not_a_valid_url")


@pytest.mark.integration
class TestKeypointModule:
    """集成测试：关键点模块（需要API）"""

    def test_identify_keypoints_requires_api_key(self):
        """测试关键点识别需要API密钥"""
        from src.keypoint import identify_keypoints
        from src.config import Subtitle

        subtitles = [
            Subtitle(1, 0.0, 5.0, "测试字幕")
        ]

        with pytest.raises(Exception):
            identify_keypoints(subtitles, "invalid_key")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
