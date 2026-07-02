let selectedPath = "";
let words = [];
let busy = false;
let taskRunning = false;
let pollTimer = null;
let busyStartedAt = null;
let apiReady = false;
let estimateSeconds = 0;
let estimateLabel = "";
let videoDurationLabel = "";

const pickFileBtn = document.getElementById("pick-file-btn");
const selectedFile = document.getElementById("selected-file");
const youtubeUrl = document.getElementById("youtube-url");
const loadYoutubeBtn = document.getElementById("load-youtube-btn");
const transcribeBtn = document.getElementById("transcribe-btn");
const restoreBtn = document.getElementById("restore-btn");
const exportBtn = document.getElementById("export-btn");
const cancelBtn = document.getElementById("cancel-btn");
const overlayCancelBtn = document.getElementById("overlay-cancel-btn");
const transcriptEl = document.getElementById("transcript");
const statusEl = document.getElementById("status");
const statusDetailEl = document.getElementById("status-detail");
const spinnerEl = document.getElementById("spinner");
const busyOverlayEl = document.getElementById("busy-overlay");
const overlayStatusEl = document.getElementById("overlay-status");
const overlayEstimateEl = document.getElementById("overlay-estimate");
const estimateLineEl = document.getElementById("estimate-line");

function formatElapsed(ms) {
  const totalSeconds = Math.floor(ms / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

function formatRemaining(seconds) {
  if (seconds < 60) return `~${Math.max(0, seconds)} sec left`;
  const minutes = Math.max(1, Math.ceil(seconds / 60));
  return `~${minutes} min left`;
}

function setEstimateInfo(info) {
  if (!info || !info.ok) {
    estimateSeconds = 0;
    estimateLabel = "";
    videoDurationLabel = "";
    estimateLineEl.classList.add("hidden");
    estimateLineEl.textContent = "";
    return;
  }

  estimateSeconds = info.estimate_seconds || 0;
  estimateLabel = info.estimate_label || "";
  videoDurationLabel = info.duration_label || "";

  const audioNote = info.has_audio ? "" : " No audio track detected.";
  estimateLineEl.textContent =
    `Video length: ${videoDurationLabel}. Estimated transcription time: ${estimateLabel}.${audioNote}`;
  estimateLineEl.classList.remove("hidden");
}

function progressDetail() {
  if (!taskRunning || !busyStartedAt) {
    return estimateLabel
      ? `Estimated transcription time: ${estimateLabel}`
      : "Please wait. Progress updates every few seconds.";
  }

  const elapsedMs = Date.now() - busyStartedAt;
  const elapsed = formatElapsed(elapsedMs);

  if (!estimateSeconds) {
    return `Elapsed: ${elapsed}`;
  }

  const remaining = Math.max(0, estimateSeconds - Math.floor(elapsedMs / 1000));
  return `Estimated: ${estimateLabel} | Elapsed: ${elapsed} | ${formatRemaining(remaining)}`;
}

function updateProgressDetail() {
  const detail = progressDetail();
  statusDetailEl.textContent = detail;
  statusDetailEl.classList.remove("hidden");
  overlayEstimateEl.textContent = detail;
}

function setStatus(message, detail = "") {
  statusEl.textContent = message;
  overlayStatusEl.textContent = message;

  if (detail) {
    statusDetailEl.textContent = detail;
    statusDetailEl.classList.remove("hidden");
  } else if (!busy) {
    statusDetailEl.classList.add("hidden");
    statusDetailEl.textContent = "";
  }
}

function showError(message) {
  setStatus(message, "See the app log in your Local AppData\\VideoTextEditor folder.");
  finishTask();
}

function setTranscriptLoading(message) {
  transcriptEl.classList.add("loading", "empty");
  transcriptEl.innerHTML = `
    <span class="spinner" aria-hidden="true"></span>
    <span>${message}</span>
  `;
}

function hasSelection() {
  return Boolean(selectedPath || youtubeUrl.value.trim() || words.length);
}

function updateButtonStates() {
  pickFileBtn.disabled = busy;
  loadYoutubeBtn.disabled = busy;
  transcribeBtn.disabled = busy || !selectedPath || !apiReady;
  restoreBtn.disabled = busy || words.length === 0;
  exportBtn.disabled = busy || words.length === 0;
  cancelBtn.disabled = !apiReady || (!busy && !hasSelection());
  overlayCancelBtn.disabled = !busy;
  transcribeBtn.textContent = busy && taskRunning ? "Transcribing..." : "Transcribe video";
}

function setBusy(nextBusy) {
  busy = nextBusy;
  document.body.classList.toggle("is-busy", busy);
  spinnerEl.classList.toggle("hidden", !busy);
  busyOverlayEl.classList.toggle("hidden", !busy);
  statusEl.classList.toggle("working", busy);
  updateButtonStates();

  if (busy) {
    busyStartedAt = Date.now();
    startPolling();
    updateProgressDetail();
    if (!words.length) {
      const eta = estimateLabel ? ` Estimated time: ${estimateLabel}.` : "";
      setTranscriptLoading(`Transcribing... please wait.${eta}`);
    }
  } else {
    busyStartedAt = null;
    stopPolling();
    statusDetailEl.classList.add("hidden");
  }
}

function finishTask() {
  taskRunning = false;
  setBusy(false);
  updateButtonStates();
}

function startPolling() {
  stopPolling();
  pollTimer = window.setInterval(async () => {
    try {
      const snapshot = await pywebview.api.get_status();
      applyStatusSnapshot(snapshot);
    } catch (err) {
      if (taskRunning) {
        setStatus("Waiting for Python...", "Still connecting to the app backend.");
      }
    }
  }, 400);
}

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer);
    pollTimer = null;
  }
}

function applyStatusSnapshot(snapshot) {
  if (!snapshot) return;

  setStatus(snapshot.status || "Ready.");
  if (taskRunning) {
    updateProgressDetail();
  }

  if (snapshot.words && snapshot.words.length > 0 && snapshot.words !== words) {
    words = snapshot.words;
    renderTranscript();
  }

  if (!taskRunning) return;

  if (snapshot.status && snapshot.status.startsWith("Error:")) {
    showError(snapshot.status);
    return;
  }

  if (snapshot.status === "Cancelled.") {
    resetWorkspace(snapshot);
    return;
  }

  if (!snapshot.busy) {
    if (snapshot.word_count > 0) {
      words = snapshot.words || words;
      renderTranscript();
      finishTask();
      return;
    }

    if (snapshot.status && !snapshot.status.startsWith("Starting")) {
      finishTask();
    }
  }
}

function renderTranscript() {
  if (!words.length) {
    if (busy) {
      setTranscriptLoading("Transcribing... please wait.");
      return;
    }
    transcriptEl.classList.add("empty");
    transcriptEl.classList.remove("loading");
    transcriptEl.textContent = "Transcript will appear here after transcription.";
    return;
  }

  transcriptEl.classList.remove("empty", "loading");
  transcriptEl.innerHTML = "";

  for (const word of words) {
    const span = document.createElement("span");
    span.className = "word" + (word.removed ? " removed" : "");
    span.textContent = word.word;
    span.title = `${word.start}s - ${word.end}s`;
    span.addEventListener("click", async () => {
      if (busy) return;
      try {
        const result = await pywebview.api.toggle_word(word.id);
        if (result.ok) {
          words = result.words;
          renderTranscript();
          setStatus(`Toggled "${word.word}".`);
        }
      } catch (err) {
        showError(`Error: ${err.message}`);
      }
    });
    transcriptEl.appendChild(span);
  }
}

function resetWorkspace(snapshot) {
  selectedPath = "";
  youtubeUrl.value = "";
  selectedFile.textContent = "No file selected";
  setEstimateInfo(null);
  words = snapshot?.words || [];
  taskRunning = false;
  finishTask();
  renderTranscript();
  setStatus(snapshot?.status || "Ready.");
  updateButtonStates();
}

async function cancelWork() {
  if (!apiReady) return;
  try {
    const result = await pywebview.api.cancel_task();
    resetWorkspace(result);
  } catch (err) {
    showError(`Error cancelling: ${err.message}`);
  }
}

async function runTask(label, starter) {
  if (busy || !apiReady) return;

  taskRunning = true;
  setBusy(true);
  setStatus(label);
  updateProgressDetail();

  try {
    const result = await starter();
    if (!result || !result.ok) {
      showError(result?.error || "Task failed to start.");
    }
  } catch (err) {
    showError(`Error: ${err.message}`);
  }
}

function bindEvents() {
  pickFileBtn.addEventListener("click", async () => {
    try {
      const path = await pywebview.api.pick_video_file();
      if (!path) return;
      selectedPath = path;
      selectedFile.textContent = path;
      const info = await pywebview.api.get_video_info(path);
      setEstimateInfo(info);
      if (info.ok && !info.has_audio) {
        setStatus("File selected, but no audio track was detected.", estimateLineEl.textContent);
      } else if (info.ok) {
        setStatus("File selected. Click Transcribe video to continue.", estimateLineEl.textContent);
      } else {
        setStatus("File selected. Click Transcribe video to continue.");
      }
      updateButtonStates();
    } catch (err) {
      showError(`Error choosing file: ${err.message}`);
    }
  });

  transcribeBtn.addEventListener("click", async () => {
    if (!selectedPath) {
      showError("Choose a video file first.");
      return;
    }
    await runTask(
      "Starting transcription...",
      () => pywebview.api.load_local_video(selectedPath)
    );
  });

  loadYoutubeBtn.addEventListener("click", async () => {
    estimateSeconds = 0;
    estimateLabel = "~2-5 minutes";
    videoDurationLabel = "";
    estimateLineEl.textContent = "YouTube videos are downloaded first, then transcribed. Estimate: ~2-5 minutes for a short clip.";
    estimateLineEl.classList.remove("hidden");
    await runTask(
      "Starting YouTube download...",
      () => pywebview.api.load_youtube_video(youtubeUrl.value)
    );
  });

  restoreBtn.addEventListener("click", async () => {
    if (busy || !words.length) return;
    try {
      const result = await pywebview.api.restore_all_words();
      if (result.ok) {
        words = result.words;
        renderTranscript();
        setStatus(result.words.length ? `Restored all ${result.words.length} words.` : "Ready.");
      }
    } catch (err) {
      showError(`Error: ${err.message}`);
    }
  });

  exportBtn.addEventListener("click", async () => {
    await runTask(
      "Starting export...",
      () => pywebview.api.export_edited_video()
    );
  });

  cancelBtn.addEventListener("click", cancelWork);
  overlayCancelBtn.addEventListener("click", cancelWork);
  youtubeUrl.addEventListener("input", updateButtonStates);
}

function initApp() {
  apiReady = true;
  bindEvents();
  updateButtonStates();
  setStatus("Ready. Choose a video file, then click Transcribe video.");
}

function waitForApi() {
  if (window.pywebview && window.pywebview.api) {
    initApp();
    return;
  }
  setStatus("Connecting to Python...", "The app should be ready in a moment.");
  window.addEventListener("pywebviewready", initApp);
}

document.addEventListener("DOMContentLoaded", () => {
  setBusy(false);
  waitForApi();
});