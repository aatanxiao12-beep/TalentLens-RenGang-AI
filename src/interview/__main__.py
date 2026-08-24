"""交互面试 CLI：新开一场或从落盘会话恢复。

PowerShell 示例（路径有空格必须加引号）：

    python -m src.interview --resume "精选简历1 -java版.pdf" --jd-file samples\\java_backend_jd.txt
    python -m src.interview --session <session_id>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.domain.grade import GRADE_LABELS, MATCH_GRADE_LABELS, grade_bar_units
from src.domain.interview import InterviewSession, InterviewStatus
from src.interview.agent import InterviewAgent
from src.interview.exceptions import (
    InterviewAnswerTooLongError,
    InterviewError,
    InterviewSessionNotFoundError,
)
from src.interview.router import MIN_QA_ROUNDS, completed_qa_rounds
from src.interview.store import load_session, save_session
from src.job import parse_job, parse_match
from src.llm.gateway import LLMGatewayError, create_gateway
from src.resume import parse_resume
from src.summary import summarize_interview
from src.summary.exceptions import SummaryError
from src.utils.logger import get_logger, setup_logging

_REPO = Path(__file__).resolve().parents[2]
_DEFAULT_JD = _REPO / "samples" / "java_backend_jd.txt"

logger = get_logger("interview.cli")

_QUIT = {"q", "quit", "exit", "结束", "end"}


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    setup_logging("INFO")

    if args.session and args.resume:
        print("不要同时传 --session 和 --resume。恢复请只用 --session。", file=sys.stderr)
        return 2
    if not args.session and not args.resume:
        print("请提供 --resume 开新场，或 --session <id> 恢复中断的面试。", file=sys.stderr)
        return 2

    session: InterviewSession | None = None
    if args.session:
        try:
            session = load_session(args.session)
        except InterviewSessionNotFoundError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        except InterviewError as exc:
            print(f"恢复失败: {exc}", file=sys.stderr)
            return 1
        if session.status != InterviewStatus.COMPLETED and not session.awaiting_answer():
            print("会话不是待回答状态，无法继续作答。", file=sys.stderr)
            return 1

    try:
        gateway = create_gateway(temperature=0, max_tokens=4096)
    except LLMGatewayError as exc:
        print(f"未配置 LLM，无法真实面试: {exc}", file=sys.stderr)
        return 1

    agent = InterviewAgent(gateway)
    paused = False

    if args.session:
        assert session is not None
        _banner(f"恢复面试 session={session.session_id}")
        _line(
            f"status={session.status.value} 已问={session.question_count()} "
            f"已完成轮次={completed_qa_rounds(session)} "
            f"elapsed={session.elapsed_minutes_since()}min"
        )
        if session.status == InterviewStatus.COMPLETED:
            _line("本场已结束，跳过作答，生成总结。")
        else:
            _print_turn(session, first=True)
            try:
                session, paused = _qa_loop(agent, session)
            except InterviewError as exc:
                print(f"本轮失败: {exc}", file=sys.stderr)
                return 1
    else:
        started = _start_new_interview(args, gateway, agent)
        if started is None:
            return 1
        session = started
        try:
            session, paused = _qa_loop(agent, session)
        except InterviewError as exc:
            print(f"本轮失败: {exc}", file=sys.stderr)
            return 1

    if paused:
        _banner("面试已暂停")
        _line(f"未结束。恢复：python -m src.interview --session {session.session_id}")
        return 0

    _banner("面试结束")
    _line(
        f"status={session.status.value} 轮次={completed_qa_rounds(session)} "
        f"题数={session.question_count()} applied={_enum(session.last_applied_route)}"
    )
    _banner("总结评估 summarize_interview")
    try:
        report = summarize_interview(session, gateway=gateway)
    except SummaryError as exc:
        print(f"评估报告失败: {exc}", file=sys.stderr)
        return 1
    _print_report(report)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TalentLens 交互面试：开新场或恢复落盘会话")
    parser.add_argument("--session", help="从 data/sessions/{id}.json 恢复，不再解析简历")
    parser.add_argument("--resume", help="简历路径（.pdf / .docx），有空格请加引号")
    parser.add_argument("--title", default="Java开发工程师", help="岗位名称")
    parser.add_argument("--jd-file", type=Path, default=_DEFAULT_JD, help="JD 文本文件（UTF-8）")
    parser.add_argument("--no-fill", action="store_true", help="简历只走规则解析，不调用 LLM 填槽")
    return parser


def _start_new_interview(args: argparse.Namespace, gateway, agent: InterviewAgent) -> InterviewSession | None:
    """解析简历 / JD / 匹配后 start，成功则落盘。失败打印原因并返回 None。"""
    resume_path = Path(args.resume)
    if not resume_path.exists():
        print(f"简历不存在: {resume_path}", file=sys.stderr)
        print("PowerShell 下路径有空格必须加引号，例如 --resume \"精选简历1 -java版.pdf\"", file=sys.stderr)
        return None
    if not args.jd_file.exists():
        print(f"JD 文件不存在: {args.jd_file}", file=sys.stderr)
        return None

    _banner("1/5 解析简历 parse_resume")
    try:
        parsed = parse_resume(resume_path, fill=not args.no_fill)
    except Exception as exc:
        print(f"简历解析失败: {exc}", file=sys.stderr)
        return None
    profile = parsed.profile
    _line(
        f"姓名={profile.basic_info.name or '（空）'} "
        f"职位={profile.basic_info.current_title or '（空）'} "
        f"技能数={len(profile.skills)} 经历数={len(profile.experience)}"
    )

    _banner("2/5 岗位画像 parse_job")
    jd_text = args.jd_file.read_text(encoding="utf-8")
    try:
        job = parse_job(args.title, jd_text, gateway=gateway)
    except Exception as exc:
        print(f"岗位画像失败: {exc}", file=sys.stderr)
        return None
    _line(f"title={job.title} family={job.role_family.value} skills={[s.name for s in job.skills[:8]]}")

    _banner("3/5 人岗对照 parse_match")
    try:
        report = parse_match(profile, job, gateway=gateway)
    except Exception as exc:
        print(f"人岗匹配失败: {exc}", file=sys.stderr)
        return None
    _line(f"covered_must={[item.name for item in report.covered_must]}")
    _line(f"to_verify={[item.name for item in report.to_verify]}")
    _line(f"gaps={[item.name for item in report.gaps]}")
    _line("interview_tasks（出题参考，不是白名单）:")
    for task in report.interview_tasks:
        _line(f"  - [{task.target.value}] {task.name} | {task.reason}")

    _banner("4/5 面试 Agent（图：prepare→ask；作答后 evaluate→route→ask|end）")
    _line(
        f"硬规则：每方向最多 2 题；满 {MIN_QA_ROUNDS} 轮才能 end；"
        f"基础最多 16 轮后情景 2 轮并结束。输入 q / 结束 可提前结束。"
    )
    try:
        logger.info("cli graph invoke start_interview")
        session = agent.start(profile, job, report)
        saved = save_session(session)
    except InterviewError as exc:
        print(f"开场失败: {exc}", file=sys.stderr)
        return None
    _line(f"会话已落盘 {saved}")
    _print_turn(session, first=True)
    return session


def _qa_loop(
    agent: InterviewAgent,
    session: InterviewSession,
    *,
    directory: Path | None = None,
) -> tuple[InterviewSession, bool]:
    """问答循环。paused=True 表示 Ctrl+C / EOF 暂停，未调用 end。"""
    while session.status != InterviewStatus.COMPLETED and session.awaiting_answer():
        try:
            raw = input("\n你的回答> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已暂停，会话保持进行中。", flush=True)
            save_session(session, directory=directory)
            return session, True
        if raw.lower() in _QUIT or raw in _QUIT:
            session = agent.end(session)
            save_session(session, directory=directory)
            _line("人工结束面试。")
            break
        if not raw:
            print("回答不能为空，请再输入；或输入 q 结束。")
            continue
        elapsed = session.elapsed_minutes_since()
        _line(f"图节点 evaluate → route → ask|end  elapsed={elapsed}min")
        try:
            logger.info("cli graph invoke continue_interview elapsed=%s", elapsed)
            session = agent.continue_(session, raw, elapsed_minutes=elapsed)
            save_session(session, directory=directory)
        except InterviewAnswerTooLongError as exc:
            print(exc)
            print("本轮未提交，请压缩后重新输入。")
            continue
        _print_turn(session, first=False)
    return session, False


def _print_turn(session, *, first: bool) -> None:
    if not first:
        _line(
            f"评测结果 grade={_enum(session.last_grade)} "
            f"({GRADE_LABELS.get(session.last_grade, '—') if session.last_grade else '—'}) "
            f"shallow={session.last_shallow} comment={session.last_eval_note or ''}"
        )
        _line(
            f"路由 model={_enum(session.last_model_route)} "
            f"applied={_enum(session.last_applied_route)} "
            f"intent={_enum(session.intent)} focus={session.current_focus_name}"
        )
    if session.status.value == "completed":
        _line("本场已结束，不再出题。")
        return
    _line(
        f"出题 intent={_enum(session.intent)} focus={session.current_focus_name} "
        f"已问={session.question_count()} 已完成轮次={completed_qa_rounds(session)}"
    )
    print(f"\n面试官: {session.current_question}")


def _print_report(report) -> None:
    match_label = MATCH_GRADE_LABELS[report.match_grade]
    _line(f"岗位匹配 {match_label}（{report.match_grade.value}）  {report.match_comment}")
    _line("")
    _line(report.summary)
    _line("")
    _line("能力雷达（五级）：")
    for axis in report.radar:
        filled = grade_bar_units(axis.grade)
        bar = "█" * filled + "░" * (5 - filled)
        note = f"  {axis.evidence}" if axis.evidence else ""
        _line(f"  {axis.name:<12} {bar} {MATCH_GRADE_LABELS[axis.grade]}（{axis.grade.value}）{note}")
    _line("")
    _line("优势：")
    for item in report.strengths:
        _line(f"  + {item.title}：{item.detail}")
    _line("劣势：")
    for item in report.weaknesses:
        _line(f"  - {item.title}：{item.detail}")
    _line("提升建议：")
    for item in report.suggestions:
        _line(f"  > {item.title}：{item.detail}")


def _enum(value: object) -> str:
    return getattr(value, "value", None) or "—"


def _banner(title: str) -> None:
    print(f"\n======== {title} ========", flush=True)


def _line(text: str) -> None:
    print(text, flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
