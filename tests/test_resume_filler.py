"""语义填槽：映射目标与补丁应用。"""

from __future__ import annotations

from src.domain.candidate import CandidateProfile, UnmappedBlock
from src.resume.patch import FieldSource, PatchOperation, ProfilePatch, ProfilePatchSet
from src.resume.patch_apply import apply_patches
from src.resume.slots import mapping_targets, path_allowed


def test_mapping_targets_includes_append_on_existing_project() -> None:
    from src.domain.candidate import Project

    profile = CandidateProfile(projects=[Project(name="A")])
    targets = mapping_targets(profile)
    assert "projects" in targets["append"]
    assert "projects.0.achievements" in targets["append"]
    assert "projects.0.description" in targets["set_if_empty"]


def test_path_allows_append_new_experience() -> None:
    assert path_allowed("experience", PatchOperation.APPEND)


def test_apply_patches_append_project_from_leftover() -> None:
    profile = CandidateProfile()
    leftover = [
        UnmappedBlock(
            block_id="b1",
            text="创新创业大赛：带队完成国家级一等奖项目",
            section="awards",
            reason="section_not_in_schema",
        )
    ]
    patch_set = ProfilePatchSet(
        patches=[
            ProfilePatch(
                path="awards",
                operation=PatchOperation.APPEND,
                value={"name": "创新创业大赛", "description": "带队完成国家级一等奖项目"},
                source=FieldSource(text="创新创业大赛：带队完成国家级一等奖项目", block_id="b1"),
            )
        ]
    )
    updated, remaining = apply_patches(profile, leftover, patch_set, "")
    assert len(updated.awards) == 1
    assert remaining == []
