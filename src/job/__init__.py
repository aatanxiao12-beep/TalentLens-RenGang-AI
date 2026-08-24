"""岗位画像包。

对外使用：
    from src.job import parse_job, parse_match
    job = parse_job("Java开发工程师", jd_text)
    report = parse_match(candidate, job)
"""

from src.job.exceptions import EmptyJobInputError, JobProfileError, MatchReportError
from src.job.matcher import parse_match
from src.job.profiler import parse_job

__all__ = [
    "EmptyJobInputError",
    "JobProfileError",
    "MatchReportError",
    "parse_job",
    "parse_match",
]
