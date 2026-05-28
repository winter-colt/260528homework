from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
APP_DIR = ROOT_DIR / "app"
DATA_DIR = ROOT_DIR / "data"
AUTH_DIR = DATA_DIR / "auth"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = DATA_DIR / "reports"

PLATFORM_NAME = "舆论分析平台"
PLATFORM_TAGLINE = "面向小范围研究与课程演示的轻量舆论分析平台"
PLATFORM_VERSION = "0.2.0"

DEFAULT_SOURCE = "remote"
DEFAULT_SLEEP_MIN = 2.0
DEFAULT_SLEEP_MAX = 4.0

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "123456")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "opinion_platform_local")


@dataclass(frozen=True)
class ProfileConfig:
    slug: str
    title: str
    description: str
    domain: str
    keywords: tuple[str, ...]
    source: str = DEFAULT_SOURCE


DEFAULT_PROFILE = ProfileConfig(
    slug="weibo-opinion-default",
    title="微博热点话题默认配置",
    description="默认分析配置，预设 #沈月向王鹤棣道歉# 作为初始关键词。",
    domain="微博公开话题舆论分析",
    keywords=("#沈月向王鹤棣道歉#",),
)
DEFAULT_KEYWORDS = DEFAULT_PROFILE.keywords
LATEST_REPORT_PATH = REPORTS_DIR / "platform_report.json"
WEIBO_AUTH_STATE_PATH = AUTH_DIR / "weibo_auth.json"
WEIBO_LOGIN_URL = "https://weibo.com/login.php"
WEIBO_VISITOR_URL = "https://s.weibo.com/top/summary"
WEIBO_SEARCH_URL = "https://s.weibo.com/weibo?q="

PLATFORM_PAGES = [
    {
        "path": "/",
        "title": "态势总览",
        "description": "查看当前话题的热度、情绪结构、焦点内容和关键判断。",
    },
    {
        "path": "/datasets",
        "title": "洞察看板",
        "description": "查看分析批次、内容样本、历史结果和当前数据边界。",
    },
    {
        "path": "/run-center",
        "title": "任务中心",
        "description": "以普通用户视角发起新的舆情分析，并在需要时展开高级设置。",
    },
    {
        "path": "/platform",
        "title": "平台能力",
        "description": "查看平台定位、运行基线、数据存储和采样边界。",
    },
]


def ensure_data_dirs() -> None:
    for path in (DATA_DIR, AUTH_DIR, RAW_DIR, PROCESSED_DIR, REPORTS_DIR):
        path.mkdir(parents=True, exist_ok=True)


def default_profile_payload() -> dict:
    payload = asdict(DEFAULT_PROFILE)
    payload["keywords"] = list(DEFAULT_PROFILE.keywords)
    return payload
