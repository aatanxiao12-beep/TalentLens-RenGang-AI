"""岗位画像对外可捕获的异常。"""


class JobProfileError(Exception):
    """岗位画像编译失败。"""


class EmptyJobInputError(JobProfileError):
    """岗位名称或 JD 为空。"""


class MatchReportError(Exception):
    """人岗匹配报告失败。"""
