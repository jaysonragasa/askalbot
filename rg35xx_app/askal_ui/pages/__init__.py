"""Pluggable UI pages for the AskalBot RG35XX H Controller."""

from .base import BasePage
from .main_page import MainPage
from .bind_page import BindPage
from .leg_page import LegPage
from .pose_page import PosePage
from .speed_page import SpeedPage
from .ease_page import EasePage
from .calib_page import CalibPage
from .linkage_page import LinkagePage
from .dance_page import DancePage
from .conf_page import ConfPage
from .screen_page import ScreenPage

__all__ = [
    "BasePage",
    "MainPage",
    "BindPage",
    "LegPage",
    "PosePage",
    "SpeedPage",
    "EasePage",
    "CalibPage",
    "LinkagePage",
    "DancePage",
    "ConfPage",
    "ScreenPage",
]
