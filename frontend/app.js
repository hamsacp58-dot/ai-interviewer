const state = {
  interviewId: null,
  mode: "text",
  questions: [],
  answered: 0,
  total: 8,
  currentQuestion: null,
};

function showView(id) {
  document.querySelectorAll(".view").forEach((view) => view.classList.remove("active"));
  document.getElementById(id).classList.add("active");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function showStep(stepId) {
  document.querySelectorAll(".step").forEach((step) => step.classList.remove("active"));
  document.getElementById(stepId).classList.add("active");
  const progress = { detailsStep: 1, resumeStep: 2, modeStep: 3 };
  document.querySelectorAll(".progress-step").forEach((item, index) => {
    item.classList.toggle("active", index < progress[stepId]);
  });
}

function toast(message) {
  const element = document.getElementById("toast");
  element.textContent = message;
  element.classList.add("show");
  window.clearTimeout(toast.timer);
  toast.timer = window.setTimeout(() => element.classList.remove("show"), 4000);
}

async function api(url, options = {}) {
  const response = await fetch(url, options);
  let data = {};
  try {
    data = await response.json();
  } catch (_) {
    data = {};
  }
  if (!response.ok) {
    const error = new Error(data.detail || "Something went wrong.");
    error.status = response.status;
    throw error;
  }
  return data;
}

function showPriyaTyping() {
  const messages = document.getElementById("chatMessages");
  const indicator = document.createElement("div");
  indicator.className = "message typing-message";
  indicator.innerHTML = `
    <span class="priya-avatar" aria-hidden="true">${document.querySelector(".interviewer-identity .priya-avatar").innerHTML}</span>
    <div class="typing-bubble"><span>Rahul is typing</span><i></i><i></i><i></i></div>
  `;
  messages.appendChild(indicator);
  messages.scrollTop = messages.scrollHeight;
  return performance.now();
}

async function finishTyping(startedAt) {
  const remaining = Math.max(0, 1300 - (performance.now() - startedAt));
  if (remaining) {
    await new Promise((resolve) => window.setTimeout(resolve, remaining));
  }
  const indicator = document.querySelector(".typing-message");
  if (indicator) indicator.remove();
}

function hideTyping() {
  const indicator = document.querySelector(".typing-message");
  if (indicator) indicator.remove();
}

async function loadAccountOptions() {
  try {
    const user = await api("/api/auth/me");
    const firstName = user.name.split(/\s+/)[0];
    document.getElementById("accountName").textContent = firstName;
    document.getElementById("accountAvatar").textContent = firstName.charAt(0).toUpperCase();
    document.getElementById("logoutButton").classList.remove("hidden");
  } catch (error) {
    if (error.status === 401) {
      window.location.replace("/login");
      return;
    }
    toast(error.message);
    return;
  }
  await loadInterviewHistory();
}

loadAccountOptions();

async function loadInterviewHistory() {
  try {
    const data = await api("/api/interviews/history");
    if (!Array.isArray(data.interviews) || data.interviews.length === 0) return;

    const container = document.getElementById("interviewHistory");
    const list = document.getElementById("interviewHistoryList");
    for (const interview of data.interviews) {
      const item = document.createElement("article");
      item.className = "previous-report";

      const details = document.createElement("div");
      details.className = "previous-report-details";
      const title = document.createElement("strong");
      title.textContent = `${interview.target_role} · ${interview.candidate_name}`;
      const date = document.createElement("span");
      date.textContent = new Date(interview.created_at).toLocaleDateString();
      details.append(title, date);

      const score = document.createElement("strong");
      score.className = "previous-report-score";
      score.textContent = `${Number(interview.overall_score).toFixed(1)} / 100`;

      const button = document.createElement("button");
      button.className = "secondary-button";
      button.type = "button";
      button.textContent = "View report";
      button.addEventListener("click", async () => {
        button.disabled = true;
        try {
          state.interviewId = interview.interview_id;
          const report = await api(`/api/interviews/${encodeURIComponent(interview.interview_id)}/report`);
          renderResults(report.report);
          showView("resultsView");
        } catch (error) {
          toast(error.message);
        } finally {
          button.disabled = false;
        }
      });

      item.append(details, score, button);
      list.appendChild(item);
    }
    container.classList.remove("hidden");
  } catch (error) {
    toast(error.message);
  }
}

document.getElementById("logoutButton").addEventListener("click", async () => {
  try {
    await api("/api/auth/logout", { method: "POST" });
    window.location.assign("/");
  } catch (error) {
    toast(error.message);
  }
});

document.getElementById("startButton").addEventListener("click", () => {
  showView("setupView");
  showStep("detailsStep");
});

document.getElementById("brandButton").addEventListener("click", () => showView("welcomeView"));

document.getElementById("detailsForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const name = document.getElementById("candidateName").value.trim();
  const targetRole = document.getElementById("targetRole").value.trim();
  if (!name || !targetRole) {
    toast("Please enter both your name and target role.");
    return;
  }
  try {
    const data = await api("/api/candidates", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, target_role: targetRole }),
    });
    state.interviewId = data.interview_id;
    document.getElementById("interviewRole").textContent = targetRole;
    showStep("resumeStep");
  } catch (error) {
    toast(error.message);
  }
});

document.getElementById("backDetails").addEventListener("click", () => showStep("detailsStep"));
document.getElementById("backResume").addEventListener("click", () => showStep("resumeStep"));

const resumeFile = document.getElementById("resumeFile");
const dropZone = document.getElementById("dropZone");

async function uploadResume(file) {
  if (!file) return;
  document.getElementById("fileLabel").textContent = "Processing resume...";
  document.getElementById("resumeSummary").classList.add("hidden");
  document.getElementById("continueMode").disabled = true;

  const form = new FormData();
  form.append("file", file);
  try {
    const data = await api(`/api/interviews/${state.interviewId}/resume`, {
      method: "POST",
      body: form,
    });
    document.getElementById("fileLabel").textContent = file.name;
    const summary = data.summary;
    const skills = Array.isArray(summary.skills) ? summary.skills.slice(0, 8).join(", ") : "";
    const projects = Array.isArray(summary.projects) ? summary.projects.length : 0;
    const summaryElement = document.getElementById("resumeSummary");
    summaryElement.innerHTML = `
      <strong>Resume processed successfully</strong><br>
      ${skills ? `<b>Skills:</b> ${escapeHtml(skills)}<br>` : ""}
      <b>Projects found:</b> ${projects}
    `;
    summaryElement.classList.remove("hidden");
    document.getElementById("continueMode").disabled = false;
  } catch (error) {
    document.getElementById("fileLabel").textContent = "Choose a PDF resume";
    resumeFile.value = "";
    toast(error.message);
  }
}

resumeFile.addEventListener("change", (event) => uploadResume(event.target.files[0]));
["dragenter", "dragover"].forEach((name) => {
  dropZone.addEventListener(name, (event) => {
    event.preventDefault();
    dropZone.classList.add("dragging");
  });
});
["dragleave", "drop"].forEach((name) => {
  dropZone.addEventListener(name, (event) => {
    event.preventDefault();
    dropZone.classList.remove("dragging");
  });
});
dropZone.addEventListener("drop", (event) => uploadResume(event.dataTransfer.files[0]));

document.getElementById("continueMode").addEventListener("click", () => showStep("modeStep"));

document.querySelectorAll(".mode-card").forEach((card) => {
  card.addEventListener("click", () => {
    document.querySelectorAll(".mode-card").forEach((item) => item.classList.remove("selected"));
    card.classList.add("selected");
    state.mode = card.dataset.mode;
  });
});

document.getElementById("startInterview").addEventListener("click", async () => {
  const button = document.getElementById("startInterview");
  button.disabled = true;
  button.textContent = "Creating interview...";
  const typingStartedAt = state.mode === "text" ? showPriyaTyping() : null;
  try {
    const data = await api(`/api/interviews/${state.interviewId}/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: state.mode, question_count: 8, difficulty: "beginner_to_intermediate" }),
    });
    state.total = data.progress.total;
    state.answered = data.progress.answered;
    state.currentQuestion = data.question;
    showView("interviewView");
    if (state.mode === "video") {
      document.getElementById("textInterviewPanel").classList.add("hidden");
      document.getElementById("videoInterviewPanel").classList.remove("hidden");
      document.getElementById("progressRing").classList.add("hidden");
      document.querySelector(".context-progress").classList.add("hidden");
      document.getElementById("finishButton").textContent = "End video interview";
      document.getElementById("videoInterviewFrame").src = data.video_url;
    } else {
      document.getElementById("videoInterviewPanel").classList.add("hidden");
      document.getElementById("textInterviewPanel").classList.remove("hidden");
      document.getElementById("progressRing").classList.remove("hidden");
      document.querySelector(".context-progress").classList.remove("hidden");
      document.getElementById("finishButton").textContent = "Finish interview";
      await finishTyping(typingStartedAt);
      renderQuestion(data.question);
    }
  } catch (error) {
    hideTyping();
    toast(error.message);
  } finally {
    button.disabled = false;
    button.innerHTML = "Begin interview <span>→</span>";
  }
});

function renderQuestion(question) {
  const messages = document.getElementById("chatMessages");
  document.getElementById("questionNumber").textContent =
    `Question ${state.answered + 1} of ${state.total}`;
  document.getElementById("categoryBadge").textContent =
    capitalize(question.category || "General");
  const message = document.createElement("div");
  message.className = "message";
  message.innerHTML = `
    <span class="priya-avatar" aria-hidden="true">${document.querySelector(".interviewer-identity .priya-avatar").innerHTML}</span>
    <div class="message-bubble">${escapeHtml(question.text)}</div>
  `;
  messages.appendChild(message);
  messages.scrollTop = messages.scrollHeight;
  updateProgress();
  document.getElementById("answerInput").focus();
}

function updateProgress() {
  const percent = state.total ? Math.round((state.answered / state.total) * 100) : 0;
  document.getElementById("progressText").textContent = `${percent}%`;
  document.getElementById("progressRing").style.background =
    `conic-gradient(var(--green) ${percent}%, #e2e8f0 0)`;
}

document.getElementById("answerForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.getElementById("answerInput");
  const answer = input.value.trim();
  if (!answer || !state.currentQuestion) return;

  const submit = document.getElementById("submitAnswer");
  submit.disabled = true;
  submit.textContent = "Submitting...";
  let typingStartedAt;
  try {
    const messages = document.getElementById("chatMessages");
    const candidateMessage = document.createElement("div");
    candidateMessage.className = "message candidate";
    candidateMessage.innerHTML = `
      <div class="message-avatar">YOU</div>
      <div class="message-bubble">${escapeHtml(answer)}</div>
    `;
    messages.appendChild(candidateMessage);
    input.value = "";
    typingStartedAt = showPriyaTyping();

    const data = await api(`/api/interviews/${state.interviewId}/answer`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question_id: state.currentQuestion.question_id,
        answer,
      }),
    });
    state.answered = data.progress.answered;
    updateProgress();
    if (data.next_question) {
      state.currentQuestion = data.next_question;
      await finishTyping(typingStartedAt);
      renderQuestion(data.next_question);
    } else {
      await finishTyping(typingStartedAt);
      state.currentQuestion = null;
      await finishInterview(false);
    }
  } catch (error) {
    hideTyping();
    toast(error.message);
  } finally {
    submit.disabled = false;
    submit.innerHTML = "Submit answer <span>→</span>";
  }
});

document.getElementById("finishButton").addEventListener("click", async () => {
  if (state.mode === "video") {
    if (!window.confirm("End the video interview?")) return;
    try {
      await api(`/api/interviews/${state.interviewId}/finish?ended_early=true`, { method: "POST" });
      document.getElementById("videoInterviewFrame").src = "about:blank";
      showView("videoCompleteView");
    } catch (error) {
      toast(error.message);
    }
    return;
  }
  if (!window.confirm("Finish the interview early? The report will be based on submitted answers.")) return;
  await finishInterview(true);
});

document.getElementById("newVideoInterview").addEventListener("click", () => window.location.reload());

async function finishInterview(endedEarly) {
  try {
    const data = await api(
      `/api/interviews/${state.interviewId}/finish?ended_early=${endedEarly}`,
      { method: "POST" }
    );
    renderResults(data.report);
    showView("resultsView");
  } catch (error) {
    toast(error.message);
  }
}

function renderResults(report) {
  const categoryNames = {
    technical_correctness: "Technical",
    role_relevance: "Role relevance",
    problem_solving: "Problem solving",
    communication: "Communication",
    examples: "Examples",
  };
  const categoryItems = Object.entries(report.category_scores).map(([key, value]) => `
    <div class="category-item">
      <strong>${value.status === "assessed" ? value.score + "%" : "—"}</strong>
      <span>${categoryNames[key] || key}</span>
    </div>
  `).join("");
  const feedbackItems = report.question_feedback.map((item) => `
    <div class="feedback-item">
      <small>${escapeHtml(item.question_id)} · Score ${item.score}/5</small>
      <p><strong>Question:</strong> ${escapeHtml(item.question)}</p>
      <p>${escapeHtml(item.feedback || "No detailed feedback was available.")}</p>
    </div>
  `).join("");

  document.getElementById("resultsContent").innerHTML = `
    <div class="score-hero">
      <div class="score-circle" style="--score:${report.overall_score}%">
        <div><strong>${report.overall_score}</strong><span>/100</span></div>
      </div>
      <div class="score-copy">
        <h3>${escapeHtml(report.candidate_name)} · ${escapeHtml(report.target_role)}</h3>
        <p>${report.answered_count} of ${report.planned_question_count} questions answered</p>
        <div class="category-grid">${categoryItems}</div>
      </div>
    </div>
    <div class="report-grid">
      <div class="report-card">
        <h3>Strengths</h3>
        <ul>${report.strengths.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
      </div>
      <div class="report-card">
        <h3>Areas to improve</h3>
        <ul>${report.areas_to_improve.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
      </div>
      <div class="report-card">
        <h3>Skills to develop</h3>
        <ul>${(report.missing_skills || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("") || "<li>No specific missing skills were identified.</li>"}</ul>
      </div>
      <div class="report-card">
        <h3>Project recommendations</h3>
        <ul>${(report.project_recommendations || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("") || "<li>No additional project recommendation was identified.</li>"}</ul>
      </div>
      <div class="report-card feedback-list">
        <h3>Question-by-question feedback</h3>
        ${feedbackItems || "<p>No answered questions were available.</p>"}
      </div>
    </div>
    <p class="disclaimer">${escapeHtml(report.feedback_disclaimer)} ${escapeHtml(report.score_disclaimer)}</p>
    <div class="report-actions">
      <a class="secondary-button" href="/api/interviews/${state.interviewId}/report/pdf" target="_blank" style="display:grid;place-items:center;text-decoration:none">Download PDF</a>
      <button class="primary-button" id="newInterview">Start new interview</button>
    </div>
  `;
  document.getElementById("newInterview").addEventListener("click", () => {
    window.location.reload();
  });
}

function capitalize(value) {
  return value ? value.charAt(0).toUpperCase() + value.slice(1) : "General";
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

const privacyModal = document.getElementById("privacyModal");
document.getElementById("privacyButton").addEventListener("click", () => privacyModal.classList.remove("hidden"));
document.getElementById("closePrivacy").addEventListener("click", () => privacyModal.classList.add("hidden"));
privacyModal.addEventListener("click", (event) => {
  if (event.target === privacyModal) privacyModal.classList.add("hidden");
});
document.getElementById("deleteSession").addEventListener("click", async () => {
  if (!state.interviewId) {
    privacyModal.classList.add("hidden");
    toast("No active session to delete.");
    return;
  }
  try {
    await api(`/api/interviews/${state.interviewId}`, { method: "DELETE" });
    state.interviewId = null;
    privacyModal.classList.add("hidden");
    window.location.reload();
  } catch (error) {
    toast(error.message);
  }
});
