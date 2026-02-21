"""
数据结构定义模块

定义项目中使用的所有数据类和配置参数
"""

from dataclasses import dataclass, field
from typing import Optional, List, TYPE_CHECKING
from pathlib import Path

if TYPE_CHECKING:
    from typing import ForwardRef


@dataclass
class SubtitleStyle:
    """字幕样式配置（用于GIF字幕嵌入）"""
    enabled: bool = True           # 是否启用字幕
    font_name: str = "Arial"        # 字体名称
    font_size: int = 20             # 字体大小（像素）
    font_color: str = "white"       # 字体颜色
    background_color: str = "black@0.5"  # 背景颜色（半透明黑色）
    border_color: str = "black"     # 边框颜色
    border_width: int = 2           # 边框宽度
    position: str = "bottom"        # 位置：bottom/top/center
    margin_v: int = 15              # 垂直边距
    alignment: int = 2              # 对齐方式：0=左, 1=中, 2=右


@dataclass
class Subtitle:
    """字幕条目数据结构"""
    index: int
    start_time: float  # 开始时间（秒）
    end_time: float    # 结束时间（秒）
    text: str          # 字幕文本
    lang: str = "zh"   # 语言代码

    @property
    def duration(self) -> float:
        """获取字幕持续时间"""
        return self.end_time - self.start_time

    @property
    def start_timestamp(self) -> str:
        """获取格式化的开始时间戳 (HH:MM:SS)"""
        hours = int(self.start_time // 3600)
        minutes = int((self.start_time % 3600) // 60)
        seconds = int(self.start_time % 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def __str__(self) -> str:
        return f"[{self.start_timestamp}] {self.text}"


@dataclass
class KeyPoint:
    """关键动作点数据结构（支持层级）"""
    index: int
    description: str    # 动作描述
    timestamp: float    # 时间戳（秒）
    importance: int     # 重要性评分 (1-10)
    start_time: float = 0.0  # GIF开始时间
    end_time: float = 0.0    # GIF结束时间

    # 层级结构字段
    parent_id: Optional[int] = None  # 父关键点ID（None表示顶级关键点）
    sub_keypoints: List['KeyPoint'] = field(default_factory=list)  # 子关键点列表

    def __post_init__(self):
        """初始化后处理，设置默认的GIF时间范围"""
        if self.start_time == 0.0:
            self.start_time = max(0, self.timestamp - 3)
        if self.end_time == 0.0:
            self.end_time = self.timestamp + 3

    @property
    def is_parent(self) -> bool:
        """是否为父关键点（有子关键点）"""
        return len(self.sub_keypoints) > 0

    @property
    def is_child(self) -> bool:
        """是否为子关键点"""
        return self.parent_id is not None

    @property
    def level(self) -> int:
        """获取层级深度（0=顶级，1=一级子关键点，2=二级子关键点...）"""
        if not self.is_child:
            return 0
        return 1  # 当前只支持两级结构

    @property
    def start_timestamp(self) -> str:
        """获取格式化的开始时间戳"""
        hours = int(self.start_time // 3600)
        minutes = int((self.start_time % 3600) // 60)
        seconds = int(self.start_time % 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    @property
    def end_timestamp(self) -> str:
        """获取格式化的结束时间戳"""
        hours = int(self.end_time // 3600)
        minutes = int((self.end_time % 3600) // 60)
        seconds = int(self.end_time % 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    @property
    def duration(self) -> float:
        """获取GIF持续时间"""
        return self.end_time - self.start_time

    def add_subkeypoint(self, keypoint: 'KeyPoint') -> None:
        """添加子关键点"""
        keypoint.parent_id = self.index
        self.sub_keypoints.append(keypoint)

    def get_all_keypoints(self) -> List['KeyPoint']:
        """获取所有关键点（包括子关键点）的扁平列表"""
        result = [self]
        for sub in self.sub_keypoints:
            result.extend(sub.get_all_keypoints())
        return result

    def __str__(self) -> str:
        prefix = "  " * self.level if self.is_child else ""
        base = f"{prefix}关键点{self.index}: {self.description} (重要性:{self.importance}/10)"
        if self.is_parent:
            base += f" [{len(self.sub_keypoints)}个子关键点]"
        return base


@dataclass
class Config:
    """配置参数类"""
    # API配置
    api_key: str
    api_model: str = "glm-4.7"  # 使用GLM-4.7模型

    # 字幕配置
    subtitle_langs: str = "en"  # 字幕语言优先级（默认英文）
    cookies_file: Optional[str] = None  # YouTube cookies文件路径

    # GIF配置（已优化：10秒时长，12fps，420px宽度）
    gif_duration: float = 10.0    # GIF持续时间（秒）- 延长到10秒
    gif_fps: int = 12             # GIF帧率 - 降低到12fps
    gif_width: int = 420          # GIF宽度 - 降低到420px
    gif_height: int = -1          # GIF高度（-1表示保持宽高比）

    # GIF文件大小控制
    gif_max_file_size: int = 5 * 1024 * 1024  # 最大文件大小（5MB）
    gif_min_fps: int = 6          # 最低帧率
    gif_min_width: int = 320      # 最低宽度

    # 字幕样式配置
    subtitle_style: SubtitleStyle = field(default_factory=SubtitleStyle)

    # 输出配置
    output_dir: Path = field(default_factory=lambda: Path("output"))
    gifs_dir: Path = field(default_factory=lambda: Path("output/gifs"))
    article_file: Path = field(default_factory=lambda: Path("output/article.md"))

    # 视频下载配置
    video_format: str = "mp4"
    video_quality: str = "720p"   # 下载视频质量

    def __post_init__(self):
        """确保输出目录存在"""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.gifs_dir.mkdir(parents=True, exist_ok=True)
