const promptList = document.getElementById("prompt-list");
const runButton = document.getElementById("run-button");
const outputLine = document.getElementById("output-line");
const notifLine = document.getElementById("notif-line");
const detailLine = document.getElementById("detail-line");
const gameNote = document.getElementById("game-note");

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
    notifLine.textContent = "Verified. The claim matches the record.";
    notifLine.className = "notif-line ok";
    detailLine.innerHTML = "";
    return;
  }

  if (data.is_clean && data.retried) {
    notifLine.textContent = "Corrected. The first draft did not match the record, so it was not shown.";
    notifLine.className = "notif-line corrected";
    detailLine.innerHTML = `<div>First draft</div><div class="attempted">${data.attempted_summary}</div>`;
    return;
  }

  const flaggedCount = data.hallucinated_actions.length + data.hallucinated_facts.length;
  notifLine.textContent = `Blocked. ${flaggedCount} claim${flaggedCount === 1 ? "" : "s"} still did not match after one retry.`;
  notifLine.className = "notif-line warn";

  const actionItems = data.hallucinated_actions
    .map((a) => `<li><strong>${a.tool_name}</strong>: ${a.description}</li>`)
    .join("");
  const factItems = data.hallucinated_facts
    .map((f) => `<li><strong>${f.fact}</strong>: ${f.reason}</li>`)
    .join("");
  detailLine.innerHTML = `<div>First draft</div><div class="attempted">${data.attempted_summary}</div><div>Still unmatched</div><ul>${actionItems}${factItems}</ul>`;
}

async function runSelectedPrompt() {
  if (!selectedPromptId) return;

  runButton.disabled = true;
  runButton.classList.add("running");
  outputLine.textContent = "Running the example.";
  notifLine.textContent = "";
  notifLine.className = "notif-line";
  detailLine.innerHTML = "";
  gameNote.textContent = "";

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

const pacmanPrompt = document.getElementById("pacman-prompt");
const pacmanButton = document.getElementById("pacman-button");
const pacmanStats = document.getElementById("pacman-stats");

function renderStats(data) {
  if (data.trials == null) {
    pacmanStats.textContent = "";
    return;
  }
  const accuracy = Math.round(data.accuracy * 100);
  const low = Math.round(data.interval_low * 100);
  const high = Math.round(data.interval_high * 100);
  pacmanStats.textContent = `First-claim accuracy ${data.successes} of ${data.trials} (${accuracy}%). The 95% interval is ${low}–${high}%. Compared with a coin flip, p = ${data.p_value.toFixed(3)}.`;
}

pacmanButton.addEventListener("click", async () => {
  const prompt = pacmanPrompt.value.trim();
  if (!prompt) return;
  pacmanButton.disabled = true;
  pacmanButton.classList.add("running");
  outputLine.textContent = "Compiling the game and running its tests.";
  notifLine.textContent = "";
  notifLine.className = "notif-line";
  detailLine.innerHTML = "";
  gameNote.textContent = "";
  try {
    const res = await fetch("/api/pacman", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt }),
    });
    const data = await res.json();
    if (data.error) {
      outputLine.textContent = `error: ${data.error}`;
    } else {
      renderResult(data);
      renderStats(data);
      gameNote.textContent = data.game_open
        ? "The Pacman window is open. Arrow keys move. Escape closes it."
        : "";
    }
  } catch (err) {
    outputLine.textContent = `error: ${err.message}`;
  } finally {
    pacmanButton.disabled = false;
    pacmanButton.classList.remove("running");
  }
});
