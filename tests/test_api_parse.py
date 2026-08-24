"""HTTP 前半段：简历 / 岗位 / 对照。假 Gateway，解析稿在内存。"""

from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient
from httpx import Response

from src.api.app import create_app
from src.api.data.parse_draft_repo import MemoryParseDraftRepository
from src.api.data.session_repo import JsonFileSessionRepository
from src.interview.agent import InterviewAgent
from tests.fakes import ScriptedGateway
from tests.http_auth import login_client


@pytest.fixture
def drafts() -> MemoryParseDraftRepository:
    return MemoryParseDraftRepository()


@pytest.fixture
def client(tmp_path: Path, drafts: MemoryParseDraftRepository) -> TestClient:
    agent = InterviewAgent(ScriptedGateway())
    repo = JsonFileSessionRepository(tmp_path)
    test_client = TestClient(create_app(agent=agent, repo=repo, parse_drafts=drafts))
    login_client(test_client)
    return test_client


def _ok(response: Response) -> dict:
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 200
    return body["data"]


def _err(response: Response, status: int) -> dict:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == status
    assert body["data"] is None
    return body


def _sample_docx(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("姓名：张三")
    doc.add_paragraph("邮箱：zhangsan@example.com")
    doc.add_paragraph("现居：杭州")
    doc.add_paragraph("教育经历")
    doc.add_paragraph("某某大学 本科 计算机科学与技术 2020.09-2024.06")
    doc.add_paragraph("工作经历")
    doc.add_paragraph("某某科技公司 Java工程师 2024.07-至今")
    doc.add_paragraph("专业技能")
    doc.add_paragraph("Java、Spring、Kubernetes")
    doc.save(path)
    return path


def test_parse_resume_docx(client: TestClient, tmp_path: Path) -> None:
    path = _sample_docx(tmp_path / "resume.docx")
    data = _ok(
        client.post(
            "/api/resumes",
            files={
                "file": (
                    "resume.docx",
                    path.read_bytes(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
    )
    assert data["resume_id"]
    assert data["profile"]["basic_info"]["email"] == "zhangsan@example.com"
    fetched = _ok(client.get(f"/api/resumes/{data['resume_id']}"))
    assert fetched["profile"]["basic_info"]["email"] == "zhangsan@example.com"


def test_parse_resume_rejects_txt(client: TestClient) -> None:
    _err(
        client.post(
            "/api/resumes",
            files={"file": ("resume.txt", "姓名：张三".encode("utf-8"), "text/plain")},
        ),
        400,
    )


def test_parse_job(client: TestClient) -> None:
    data = _ok(
        client.post(
            "/api/jobs",
            json={"title": "Java开发工程师", "description": "负责 K8s 上的 Java 服务。"},
        )
    )
    assert data["job_id"]
    assert data["job"]["title"] == "Java开发工程师"
    assert data["job"]["role_family"] == "backend"
    fetched = _ok(client.get(f"/api/jobs/{data['job_id']}"))
    assert fetched["job"]["source_title"] == "Java开发工程师"


def test_parse_job_empty_title(client: TestClient) -> None:
    _err(
        client.post("/api/jobs", json={"title": "  ", "description": "一段 JD"}),
        400,
    )


def test_parse_match(client: TestClient, tmp_path: Path) -> None:
    resume_path = _sample_docx(tmp_path / "resume.docx")
    resume = _ok(
        client.post(
            "/api/resumes",
            files={"file": ("resume.docx", resume_path.read_bytes(), "application/octet-stream")},
        )
    )
    job = _ok(
        client.post(
            "/api/jobs",
            json={"title": "Java开发工程师", "description": "负责 K8s 上的 Java 服务。"},
        )
    )
    data = _ok(
        client.post(
            "/api/matches",
            json={"resume_id": resume["resume_id"], "job_id": job["job_id"]},
        )
    )
    assert data["match_id"]
    assert data["match"]["covered_must"][0]["name"] == "Kubernetes"
    fetched = _ok(client.get(f"/api/matches/{data['match_id']}"))
    assert fetched["resume_id"] == resume["resume_id"]


def test_parse_match_unknown_resume(client: TestClient) -> None:
    _err(client.post("/api/matches", json={"resume_id": "missing", "job_id": "missing"}), 404)


def test_list_resume_and_job_drafts(client: TestClient, tmp_path: Path) -> None:
    path = _sample_docx(tmp_path / "resume.docx")
    resume = _ok(
        client.post(
            "/api/resumes",
            files={"file": ("resume.docx", path.read_bytes(), "application/octet-stream")},
        )
    )
    job = _ok(
        client.post(
            "/api/jobs",
            json={"title": "Java开发工程师", "description": "负责 K8s 上的 Java 服务。"},
        )
    )
    resumes = _ok(client.get("/api/resumes"))
    jobs = _ok(client.get("/api/jobs"))
    assert any(item["resume_id"] == resume["resume_id"] for item in resumes)
    assert resumes[0]["label"]
    assert any(item["job_id"] == job["job_id"] for item in jobs)
    assert jobs[0]["title"] == "Java开发工程师"


def test_parse_then_start_interview(client: TestClient, tmp_path: Path) -> None:
    resume_path = _sample_docx(tmp_path / "resume.docx")
    resume = _ok(
        client.post(
            "/api/resumes",
            files={"file": ("resume.docx", resume_path.read_bytes(), "application/octet-stream")},
        )
    )
    job = _ok(
        client.post(
            "/api/jobs",
            json={"title": "Java开发工程师", "description": "负责 K8s 上的 Java 服务。"},
        )
    )
    match = _ok(
        client.post(
            "/api/matches",
            json={"resume_id": resume["resume_id"], "job_id": job["job_id"]},
        )
    )
    started = _ok(
        client.post(
            "/api/interviews",
            json={
                "resume_id": resume["resume_id"],
                "job_id": job["job_id"],
                "match_id": match["match_id"],
            },
        )
    )
    assert started["status"] == "in_progress"
    assert started["current_question"]
