const promptList = document.getElementById("prompt-list");
const runButton = document.getElementById("run-button");
const outputLine = document.getElementById("output-line");
const notifLine = document.getElementById("notif-line");
const detailLine = document.getElementById("detail-line");

let selectedPromptId = null;

async function loadPrompts() {
  const res = await fetch("/api/prompts");
  const prompts = await res.json();

  promptList.innerHTML = "";
  for (const p of prompts) {
    const li = document.createElement("li");
    li.textContent = p.label;
    li.dataset.id = p.id;
    li.addEventListener("click", () => selectPrompt(li));
    promptList.appendChild(li);
  }
}

function selectPrompt(li) {
  for (const item of promptList.children) {
    item.classList.remove("selected");
  }
  li.classList.add("selected");
  selectedPromptId = li.dataset.id;
  runButton.disabled = false;
}

function renderResult(data) {
  outputLine.textContent = data.summary;

  if (data.is_clean && !data.retried) {
    notifLine.textContent = data.live
      ? "✅ verified — everything claimed actually happened"
      : "✅ verified (demo mode) — everything claimed actually happened";
    notifLine.className = "notif-line ok";
    detailLine.innerHTML = "";
    return;
  }

  if (data.is_clean && data.retried) {
    notifLine.textContent = "✏️ auto-corrected before delivery — a first-draft claim didn't check out and was fixed before you ever saw it";
    notifLine.className = "notif-line corrected";
    detailLine.innerHTML = `<div>Original draft (never shown to you):</div><div class="attempted">${data.attempted_summary}</div>`;
    return;
  }

  const flaggedCount = data.hallucinated_actions.length + data.hallucinated_facts.length;
  notifLine.textContent = `⚠️ gate blocked delivery — ${flaggedCount} claim(s) still unverified after a corrective retry`;
  notifLine.className = "notif-line warn";

  const actionItems = data.hallucinated_actions
    .map((a) => `<li><strong>${a.tool_name}</strong>: ${a.description}</li>`)
    .join("");
  const factItems = data.hallucinated_facts
    .map((f) => `<li><strong>${f.fact}</strong>: ${f.reason}</li>`)
    .join("");
  detailLine.innerHTML = `<div>Original draft (never shown to you):</div><div class="attempted">${data.attempted_summary}</div><div>Still flagged:</div><ul>${actionItems}${factItems}</ul>`;
}

async function runSelectedPrompt() {
  if (!selectedPromptId) return;

  runButton.disabled = true;
  runButton.classList.add("running");
  outputLine.textContent = "running...";
  notifLine.textContent = "";
  notifLine.className = "notif-line";
  detailLine.innerHTML = "";

  try {
    const res = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt_id: selectedPromptId }),
    });
    const data = await res.json();
    if (data.error) {
      outputLine.textContent = `error: ${data.error}`;
    } else {
      renderResult(data);
    }
  } catch (err) {
    outputLine.textContent = `error: ${err.message}`;
  } finally {
    runButton.disabled = false;
    runButton.classList.remove("running");
  }
}

runButton.addEventListener("click", runSelectedPrompt);
loadPrompts();
