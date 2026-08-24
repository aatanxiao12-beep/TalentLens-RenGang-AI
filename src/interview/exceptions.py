"""面试 Agent 对外异常。"""


class InterviewError(Exception):
    """面试流程失败。"""


class InterviewNotAwaitingError(InterviewError):
    """当前不是等待回答的状态。"""


class InterviewAnswerTooLongError(InterviewError):
    """单答超过 token 上限，未写入会话。"""


class InterviewSessionNotFoundError(InterviewError):
    """磁盘上没有对应 session_id 的 JSON。"""


class InterviewReportNotFoundError(InterviewError):
    """总结尚未生成。"""
