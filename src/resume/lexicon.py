"""简历规则共用的词表与分隔符。"""

from __future__ import annotations

import re

# 至今类日期：没有具体日历，normalized 留空
PRESENT_DATES = frozenset({"至今", "现在", "present", "now", "current"})

# 技能列表分隔：顿号、逗号、斜杠等
SKILL_SPLIT = re.compile(r"[,，、;/|·•]+")
