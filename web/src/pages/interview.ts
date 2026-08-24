/** 当场问答。右侧独立回顾栏；结束 / 放弃用原生 dialog。 */
import { api, ApiError, type InterviewPublic, type InterviewTurn } from "../api";
import type { User } from "../api";
import { hrefOf, navigate } from "../router";
import { createSpeechInput, speechInputHint, speechInputSupported } from "../speech-input";
import { banner, escapeHtml, focusPage, setTitle, shell, statusLabel } from "../ui";

let activeSpeech: ReturnType<typeof createSpeechInput> | null = null;

export async function renderInterview(root: HTMLElement, user: User, id: string): Promise<void> {
  setTitle("这一问");
  root.innerHTML = shell(user, `<h1>这一问。</h1><p class="lede" role="status">正在到来…</p>`, "stage");
  try {
    const session = await api.getInterview(id);
    paint(root, user, session);
  } catch (err) {
    root.innerHTML = shell(
      user,
      `<section>
         <p class="kicker">TalentLens</p>
         <h1>找不到这场对话。</h1>
         ${banner("error", err instanceof ApiError ? err.message : "这场面试不在这里")}
         <p><a href="/">回到你的面试</a></p>
       </section>`,
      "stage",
    );
  }
}

function renderTurnsSidebar(turns: InterviewTurn[]): string {
  if (!turns.length) {
    return "";
  }
  return `
    <aside class="stage-review" aria-label="问答回顾">
      <header class="stage-review__head">
        <h2 class="stage-review__title">回顾</h2>
        <span class="stage-review__count">${turns.length} 轮</span>
      </header>
      <ol class="turn-list">
        ${turns.map(turnCard).join("")}
      </ol>
    </aside>
  `;
}

function turnCard(turn: InterviewTurn): string {
  const focus = turn.focus_name
    ? `<span class="turn-card__tag">${escapeHtml(turn.focus_name)}</span>`
    : "";
  const grade = turn.grade_label
    ? `<span class="turn-card__grade">${escapeHtml(turn.grade_label)}</span>`
    : "";
  const answer = turn.answer
    ? `<blockquote class="turn-card__answer">${escapeHtml(turn.answer)}</blockquote>`
    : "";
  const note = turn.evaluation
    ? `<p class="turn-card__note">${escapeHtml(turn.evaluation)}</p>`
    : "";
  return `
    <li class="turn-card">
      <div class="turn-card__meta">
        <span class="turn-card__index">${String(turn.round).padStart(2, "0")}</span>
        ${focus}
        ${grade}
      </div>
      <p class="turn-card__question">${escapeHtml(turn.question)}</p>
      ${answer}
      ${note}
    </li>
  `;
}

function paint(
  root: HTMLElement,
  user: User,
  session: InterviewPublic,
  error = "",
  draftAnswer = "",
): void {
  setTitle(session.current_focus_name ? session.current_focus_name : "这一问");
  const done = session.status === "completed";
  const turns = session.turns || [];
  const hasReview = turns.length > 0;
  const question = session.current_question
    ? `<h1 class="question">${escapeHtml(session.current_question)}</h1>`
    : `<h1>这一问已经结束。</h1>`;
  const points = session.expected_points?.length
    ? `<ul class="chips">${session.expected_points.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
    : "";
  const last = session.last_grade_label
    ? `<p class="stage-main__feedback meta">上一答 · ${escapeHtml(session.last_grade_label)}${session.last_eval_note ? " · " + escapeHtml(session.last_eval_note) : ""}</p>`
    : "";
  const discardBtn = !done
    ? `<button type="button" class="stage-close" data-action="discard" aria-label="放弃这场面试" title="放弃这场面试">×</button>`
    : "";
  const form = !done && session.awaiting_answer
    ? `
      <form class="stack stage-answer" id="answer-form">
        <div class="field field--answer">
          <div class="field__label-row">
            <label for="answer-text">你的回答</label>
            ${
              speechInputSupported()
                ? `<button type="button" class="voice-btn" data-action="voice" title="语音输入">🎤</button>`
                : ""
            }
          </div>
          <textarea id="answer-text" name="answer" required ${error ? 'aria-invalid="true"' : ""}>${escapeHtml(draftAnswer)}</textarea>
        </div>
        <p id="voice-status" class="meta voice-status" role="status"></p>
        <p class="meta">写清楚你做过什么就好；可用语音录入，识别后再点下一问。</p>
        <p id="answer-status" class="meta" role="status"></p>
        <div class="row stage-main__actions">
          <button type="submit" class="btn--primary">下一问</button>
          <button type="button" data-action="end">结束</button>
        </div>
      </form>
    `
    : done
      ? `<p class="stage-main__actions"><a class="btn btn--primary" href="${hrefOf({ name: "report", id: session.session_id })}">看看总结</a></p>`
      : `<div class="row stage-main__actions"><button type="button" data-action="end">结束</button></div>`;

  root.innerHTML = shell(
    user,
    `
    <div class="stage-shell reveal${hasReview ? " stage-shell--with-review" : ""}">
      <article class="stage-main">
        <header class="stage-main__head">
          <div class="stage-main__head-text">
            <p class="kicker">${escapeHtml(statusLabel(session.status))}
              ${session.interview_stage === "scenario" ? " · 情景综合" : ""}
              ${session.current_focus_name ? " · " + escapeHtml(session.current_focus_name) : ""}</p>
            <p class="stage-main__stats meta">${session.completed_rounds} 轮 · ${session.elapsed_minutes} 分钟</p>
          </div>
          ${discardBtn}
        </header>
        ${error ? banner("error", error) : ""}
        ${last}
        ${question}
        ${points}
        ${form}
      </article>
      ${renderTurnsSidebar(turns)}
    </div>
    <dialog id="end-dialog" aria-labelledby="end-title">
      <form method="dialog" class="stack">
        <h2 id="end-title">结束这场面试？</h2>
        <p class="lede">结束后，我们会为你写下总结。</p>
        <div class="row">
          <button value="cancel">再想想</button>
          <button value="confirm" class="btn--primary">结束</button>
        </div>
      </form>
    </dialog>
    <dialog id="discard-dialog" aria-labelledby="discard-title">
      <form method="dialog" class="stack">
        <h2 id="discard-title">放弃这场面试？</h2>
        <p class="lede">不会生成总结，这场记录会被删除，无法恢复。</p>
        <div class="row">
          <button value="cancel">再想想</button>
          <button value="confirm" class="btn btn--danger">放弃并离开</button>
        </div>
      </form>
    </dialog>
  `,
    "stage",
  );

  const formEl = root.querySelector("#answer-form") as HTMLFormElement | null;
  const voiceBtn = root.querySelector("[data-action=voice]") as HTMLButtonElement | null;
  const answerArea = root.querySelector("#answer-text") as HTMLTextAreaElement | null;
  const voiceStatus = root.querySelector("#voice-status") as HTMLElement | null;

  if (activeSpeech?.isRecording()) {
    activeSpeech.dispose();
  }
  activeSpeech = null;

  voiceBtn?.addEventListener("click", () => {
    void (async () => {
      if (!answerArea || voiceBtn.disabled) {
        return;
      }
      if (!activeSpeech) {
        activeSpeech = createSpeechInput();
      }
      const speech = activeSpeech;
      if (speech.isRecording()) {
        voiceBtn.disabled = true;
        if (voiceStatus) {
          voiceStatus.textContent = "正在识别…";
        }
        try {
          const blob = await speech.stop();
          voiceBtn.classList.remove("is-recording");
          const { text } = await api.transcribeAudio(blob);
          const prev = answerArea.value.trim();
          answerArea.value = prev ? `${prev}\n${text}` : text;
          if (voiceStatus) {
            voiceStatus.textContent = "已写入识别结果，请检查后提交";
          }
        } catch (err) {
          const message = err instanceof ApiError ? err.message : (err as Error).message;
          if (voiceStatus) {
            voiceStatus.textContent = message;
          }
        } finally {
          voiceBtn.disabled = false;
        }
        return;
      }
      if (speech.isBusy()) {
        return;
      }
      voiceBtn.disabled = true;
      try {
        await speech.start();
        voiceBtn.classList.add("is-recording");
        if (voiceStatus) {
          voiceStatus.textContent = "录音中… 再次点击结束并识别";
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : speechInputHint() || "无法启动麦克风";
        if (voiceStatus) {
          voiceStatus.textContent = message;
        }
      } finally {
        voiceBtn.disabled = false;
      }
    })();
  });

  formEl?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const answer = String(new FormData(formEl).get("answer") || "").trim();
    if (!answer) {
      return;
    }
    const button = formEl.querySelector("button[type=submit]") as HTMLButtonElement;
    const live = root.querySelector("#answer-status") as HTMLElement;
    button.disabled = true;
    live.textContent = "正在听你的回答…";
    try {
      const next = await api.submitAnswer(session.session_id, answer);
      paint(root, user, next);
    } catch (err) {
      paint(root, user, session, err instanceof ApiError ? err.message : "这一次没能送出", answer);
    }
  });

  const dialog = root.querySelector("#end-dialog") as HTMLDialogElement;
  root.querySelector("[data-action=end]")?.addEventListener("click", () => {
    dialog.showModal();
  });
  dialog.addEventListener("close", async () => {
    if (dialog.returnValue !== "confirm") {
      return;
    }
    const draft = formEl ? String(new FormData(formEl).get("answer") || "") : "";
    try {
      await api.endInterview(session.session_id);
      navigate(hrefOf({ name: "report", id: session.session_id }));
    } catch (err) {
      paint(root, user, session, err instanceof ApiError ? err.message : "现在还不能结束", draft);
    }
  });

  const discardDialog = root.querySelector("#discard-dialog") as HTMLDialogElement | null;
  root.querySelector("[data-action=discard]")?.addEventListener("click", () => {
    discardDialog?.showModal();
  });
  discardDialog?.addEventListener("close", async () => {
    if (discardDialog.returnValue !== "confirm") {
      return;
    }
    if (activeSpeech?.isRecording()) {
      activeSpeech.dispose();
      activeSpeech = null;
    }
    try {
      await api.discardInterview(session.session_id);
    } catch (err) {
      // 已删或不存在：同样离开当场页，避免卡在无效 session
      if (!(err instanceof ApiError && err.code === 404)) {
        const draft = formEl ? String(new FormData(formEl).get("answer") || "") : "";
        paint(root, user, session, err instanceof ApiError ? err.message : "现在还不能放弃", draft);
        return;
      }
    }
    navigate(hrefOf({ name: "home" }));
  });
  focusPage();
}
