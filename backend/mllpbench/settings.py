"""运行配置。"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data" / "mllpbench.sqlite"
DEFAULT_FIXTURES = ROOT / "fixtures"

MLLPBENCH_DB = Path(os.environ.get("MLLPBENCH_DB", str(DEFAULT_DB)))
MLLPBENCH_FIXTURES = Path(os.environ.get("MLLPBENCH_FIXTURES", str(DEFAULT_FIXTURES)))
SESSION_TTL_SECONDS = int(os.environ.get("MLLPBENCH_SESSION_TTL", "28800"))
STATIC_DIR = ROOT / "static"
HOST_PORT = 15426
QUEUE_SOFT_LIMIT = 500
QUEUE_HARD_LIMIT = 800

# 切口 mllpbench-08：同组化验链的帧数上限（有界窗口，压测风暴下不允许无界堆积）
GROUP_FRAME_LIMIT = int(os.environ.get("MLLPBENCH_GROUP_FRAME_LIMIT", "64"))
# 当班内存上限（MB）：持续灌入断层检验包的压测风暴下，进程常驻内存不得突破
STORM_MEMORY_LIMIT_MB = int(os.environ.get("MLLPBENCH_STORM_MEM_LIMIT_MB", "256"))