/** 开场：简历预览 → 职位 → 对照 → 第一问。支持复用已有解析稿。 */
import { api, ApiError, type JobDraftListItem, type ResumeDraftListItem } from "../api";
import type { User } from "../api";
import {
  renderProfilePreview,
  renderProfilePreviewError,
  renderProfilePreviewLoading,
} from "../profile-preview";
import type { ResumeDraft } from "../types/profile";
import { navigate } from "../router";
import { banner, escapeHtml, focusPage, formatTime, setTitle, shell } from "../ui";

const MAX_RESUME_BYTES = 8 * 1024 * 1024;
const JOB_DESC_PLACEHOLDER =
  "将招聘平台或 HR 提供的岗位描述复制粘贴到此处，包括岗位职责、任职要求、学历与经验、加分项等。内容越完整，面试方向越贴近真实岗位。";

type Draft = { title: string; description: string };

type ResumeState = {
  draft: ResumeDraft | null;
  parsing: boolean;
  error: string;
  fileName?: string;
};

type JobReuse = {
  job_id: string;
  title: string;
  description: string;
};

export function renderPrepare(root: HTMLElement, user: User, error = "", draft?: Draft): void {
  setTitle("新的一场");
  root.innerHTML = shell(
    user,
    `
    <section class="reveal">
      <p class="kicker">新的一场</p>
      <h1>准备好了。</h1>
      <p class="lede">先上传简历核对画像，或选用已有稿；再填写职位 JD。</p>
    </section>
    <div id="prepare-error">${error ? banner("error", error) : ""}</div>
    <form class="stack" id="prepare-form">
      <div class="field">
        <span id="resume-label">简历</span>
        <div class="filepick">
          <input id="resume-file" class="file-input" name="resume" type="file"
            accept=".pdf,.docx,application/pdf" required aria-labelledby="resume-label file-title" />
          <div class="file-face">
            <span class="file-title" id="file-title">添加文件</span>
            <span class="file-hint">PDF 或 Word，最大 8 MB</span>
          </div>
        </div>
        <div id="resume-draft-list" class="draft-pick" hidden></div>
      </div>
      <div id="profile-preview-slot"></div>
      <div class="field">
        <label for="job-title">职位</label>
        <input id="job-title" name="title" type="text" required maxlength="120"
          placeholder="例如：Java 开发工程师" value="${escapeHtml(draft?.title || "")}" />
        <div id="job-draft-list" class="draft-pick" hidden></div>
      </div>
      <div class="field">
        <label for="job-desc">职位 JD（Job Description）</label>
        <textarea id="job-desc" name="description" required placeholder="${escapeHtml(JOB_DESC_PLACEHOLDER)}">${escapeHtml(draft?.description || "")}</textarea>
      </div>
      <p id="prepare-status" class="meta" role="status"></p>
      <div class="row">
        <button type="submit" class="btn--primary" id="prepare-submit" disabled>
          请先上传并核对简历
        </button>
        <a href="/">稍后再说</a>
      </div>
    </form>
  `,
  );

  const form = root.querySelector("#prepare-form") as HTMLFormElement;
  const status = root.querySelector("#prepare-status") as HTMLElement;
  const fileInput = root.querySelector("#resume-file") as HTMLInputElement;
  const fileTitle = root.querySelector("#file-title") as HTMLElement;
  const previewSlot = root.querySelector("#profile-preview-slot") as HTMLElement;
  const submitBtn = root.querySelector("#prepare-submit") as HTMLButtonElement;
  const errorSlot = root.querySelector("#prepare-error") as HTMLElement;
  const resumeDraftList = root.querySelector("#resume-draft-list") as HTMLElement;
  const jobDraftList = root.querySelector("#job-draft-list") as HTMLElement;
  const jobTitleInput = root.querySelector("#job-title") as HTMLInputElement;
  const jobDescInput = root.querySelector("#job-desc") as HTMLTextAreaElement;

  let resumeState: ResumeState = { draft: null, parsing: false, error: "" };
  let jobReuse: JobReuse | null = null;
  let selectedResumeId = "";
  let cachedResumes: ResumeDraftListItem[] = [];
  let cachedJobs: JobDraftListItem[] = [];

  const readDraft = (): Draft => ({
    title: jobTitleInput.value.trim(),
    description: jobDescInput.value.trim(),
  });

  const setFormError = (message: string) => {
    errorSlot.innerHTML = message ? banner("error", message) : "";
  };

  const syncResumeUi = () => {
    previewSlot.innerHTML = resumeState.parsing
      ? renderProfilePreviewLoading()
      : resumeState.error
        ? renderProfilePreviewError(resumeState.error)
        : resumeState.draft
          ? renderProfilePreview(resumeState.draft.profile)
          : "";
    fileTitle.textContent = resumeState.fileName || "添加文件";
    if (resumeState.draft) {
      fileInput.removeAttribute("required");
    } else {
      fileInput.setAttribute("required", "");
    }
    submitBtn.disabled = !resumeState.draft || resumeState.parsing;
    submitBtn.textContent = resumeState.draft ? "画像无误，开始" : "请先上传并核对简历";
    if (cachedResumes.length) {
      renderResumeDrafts(cachedResumes);
    }
  };

  const clearJobReuse = () => {
    jobReuse = null;
    if (cachedJobs.length) {
      renderJobDrafts(cachedJobs);
    }
  };

  const renderDraftGrid = (
    container: HTMLElement,
    label: string,
    items: { id: string; title: string; sub?: string }[],
    dataKey: "resume-id" | "job-id",
    onPick: (id: string) => void,
    activeId: string,
  ) => {
    const shown = items.slice(0, 4);
    if (!shown.length) {
      container.hidden = true;
      container.innerHTML = "";
      return;
    }
    container.hidden = false;
    container.innerHTML = `
      <div class="draft-pick__head">
        <span class="draft-pick__label">${escapeHtml(label)}</span>
        ${items.length > 4 ? `<span class="draft-pick__more">共 ${items.length} 份</span>` : ""}
      </div>
      <ul class="draft-pick__grid">
        ${shown
          .map(
            (item) => `
              <li>
                <button
                  type="button"
                  class="draft-pick__chip${activeId === item.id ? " is-active" : ""}"
                  data-${dataKey}="${escapeHtml(item.id)}"
                  title="${escapeHtml(item.sub ? `${item.title} · ${item.sub}` : item.title)}"
                >
                  <span class="draft-pick__chip-title">${escapeHtml(item.title)}</span>
                  ${item.sub ? `<span class="draft-pick__chip-sub">${escapeHtml(item.sub)}</span>` : ""}
                </button>
              </li>`,
          )
          .join("")}
      </ul>
    `;
    container.querySelectorAll(`[data-${dataKey}]`).forEach((node) => {
      node.addEventListener("click", () => {
        const id = (node as HTMLElement).dataset[dataKey === "resume-id" ? "resumeId" : "jobId"];
        if (id) {
          onPick(id);
        }
      });
    });
  };

  const renderResumeDrafts = (items: ResumeDraftListItem[]) => {
    renderDraftGrid(
      resumeDraftList,
      "最近简历",
      items.map((item) => ({
        id: item.resume_id,
        title: item.label,
        sub: item.current_title || formatTime(item.created_at),
      })),
      "resume-id",
      (id) => void loadResumeDraft(id),
      selectedResumeId,
    );
  };

  const renderJobDrafts = (items: JobDraftListItem[]) => {
    renderDraftGrid(
      jobDraftList,
      "最近岗位",
      items.map((item) => ({
        id: item.job_id,
        title: item.title,
        sub: formatTime(item.created_at),
      })),
      "job-id",
      (id) => void loadJobDraft(id),
      jobReuse?.job_id || "",
    );
  };

  const loadResumeDraft = async (resumeId: string) => {
    resumeState = { draft: null, parsing: true, error: "", fileName: "已有简历稿" };
    selectedResumeId = resumeId;
    syncResumeUi();
    try {
      const parsed = await api.getResume(resumeId);
      resumeState = { draft: parsed, parsing: false, error: "", fileName: "已有简历稿" };
      syncResumeUi();
    } catch (err) {
      selectedResumeId = "";
      resumeState = {
        draft: null,
        parsing: false,
        error: err instanceof ApiError ? err.message : "简历稿没能读出来",
        fileName: "",
      };
      syncResumeUi();
    }
  };

  const loadJobDraft = async (jobId: string) => {
    status.textContent = "正在读取岗位稿…";
    try {
      const stored = await api.getJob(jobId);
      const title = stored.job.source_title || stored.job.title;
      const description = stored.job.source_jd || "";
      jobTitleInput.value = title;
      jobDescInput.value = description;
      jobReuse = { job_id: stored.job_id, title, description };
      renderJobDrafts(cachedJobs);
      status.textContent = `已选用「${title}」`;
    } catch (err) {
      status.textContent = err instanceof ApiError ? err.message : "岗位稿没能读出来";
    }
  };

  const parseSelectedFile = async (file: File) => {
    selectedResumeId = "";
    if (file.size > MAX_RESUME_BYTES) {
      resumeState = {
        draft: null,
        parsing: false,
        error: "这份文件有些大，请换成 8 MB 以内的版本",
        fileName: file.name,
      };
      syncResumeUi();
      return;
    }
    resumeState = { draft: null, parsing: true, error: "", fileName: file.name };
    syncResumeUi();
    try {
      const parsed = await api.parseResume(file);
      resumeState = { draft: parsed, parsing: false, error: "", fileName: file.name };
      syncResumeUi();
      void api.listResumes().then((items) => {
        cachedResumes = items;
        renderResumeDrafts(items);
      }).catch(() => undefined);
    } catch (err) {
      resumeState = {
        draft: null,
        parsing: false,
        error: err instanceof ApiError ? err.message : "简历没能读出来",
        fileName: file.name,
      };
      syncResumeUi();
    }
  };

  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    if (!file?.size) {
      resumeState = { draft: null, parsing: false, error: "", fileName: "" };
      selectedResumeId = "";
      syncResumeUi();
      return;
    }
    void parseSelectedFile(file);
  });

  jobTitleInput.addEventListener("input", clearJobReuse);
  jobDescInput.addEventListener("input", clearJobReuse);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const keep = readDraft();
    if (!resumeState.draft) {
      setFormError("请先上传简历并核对人物画像");
      return;
    }
    if (!keep.title || !keep.description) {
      setFormError("请填写职位名称与 JD");
      return;
    }
    setFormError("");
    submitBtn.disabled = true;
    form.setAttribute("aria-busy", "true");
    try {
      let jobId: string;
      if (
        jobReuse &&
        keep.title === jobReuse.title &&
        keep.description === jobReuse.description
      ) {
        jobId = jobReuse.job_id;
        status.textContent = `沿用岗位稿「${keep.title}」。正在对照你的经历…`;
      } else {
        status.textContent = "正在理解这个职位…";
        const job = await api.parseJob(keep.title, keep.description);
        jobId = job.job_id;
        status.textContent = `「${job.job.title}」。正在对照你的经历…`;
        void api.listJobs().then((items) => {
          cachedJobs = items;
          renderJobDrafts(items);
        }).catch(() => undefined);
      }
      const match = await api.parseMatch(resumeState.draft.resume_id, jobId);
      status.textContent = "第一问即将出现…";
      const session = await api.startInterview(
        resumeState.draft.resume_id,
        jobId,
        match.match_id,
      );
      navigate(`/interviews/${session.session_id}`);
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "这一次没能开始";
      const hint = message.includes("对照") || message.includes("匹配") ? "" : "。请检查职位信息";
      setFormError(`${message}${hint}`);
      submitBtn.disabled = false;
      form.removeAttribute("aria-busy");
      status.textContent = "";
    }
  });

  syncResumeUi();
  void Promise.all([api.listResumes(), api.listJobs()])
    .then(([resumes, jobs]) => {
      cachedResumes = resumes;
      cachedJobs = jobs;
      renderResumeDrafts(resumes);
      renderJobDrafts(jobs);
    })
    .catch(() => undefined);

  if (error) {
    focusPage();
  }
}
