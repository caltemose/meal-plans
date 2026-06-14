const rows = document.querySelector("#ingredientRows");
const addForm = document.querySelector("#addForm");
const nameInput = document.querySelector("#nameInput");
const notesInput = document.querySelector("#notesInput");
const searchInput = document.querySelector("#searchInput");
const availableCount = document.querySelector("#availableCount");
const unavailableCount = document.querySelector("#unavailableCount");
const importSeedButton = document.querySelector("#importSeedButton");
const snapshotButton = document.querySelector("#snapshotButton");
const briefButton = document.querySelector("#briefButton");
const snapshotDialog = document.querySelector("#snapshotDialog");
const markdownDialogTitle = document.querySelector("#markdownDialogTitle");
const markdownDialogMeta = document.querySelector("#markdownDialogMeta");
const markdownDialogText = document.querySelector("#markdownDialogText");
const copyMarkdownButton = document.querySelector("#copyMarkdownButton");
const downloadMarkdownButton = document.querySelector("#downloadMarkdownButton");
const toast = document.querySelector("#toast");

let ingredients = [];
let searchTimer = null;
let currentMarkdownArtifact = null;

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });

  if (response.status === 204) {
    return null;
  }

  const body = await response.json();
  if (!response.ok) {
    throw new Error(body.error || "Something went wrong");
  }
  return body;
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("visible");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => {
    toast.classList.remove("visible");
  }, 2800);
}

function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function render() {
  const available = ingredients.filter((ingredient) => ingredient.have).length;
  const unavailable = ingredients.length - available;
  availableCount.textContent = `${available} available`;
  unavailableCount.textContent = `${unavailable} not available`;

  if (ingredients.length === 0) {
    rows.innerHTML = `<tr><td class="empty-row" colspan="4">No ingredients yet.</td></tr>`;
    return;
  }

  rows.innerHTML = ingredients
    .map(
      (ingredient) => `
      <tr data-id="${ingredient.id}">
        <td>
          <label class="status-toggle">
            <input type="checkbox" ${ingredient.have ? "checked" : ""} data-action="toggle" />
            <span>${ingredient.have ? "Have" : "Need"}</span>
          </label>
        </td>
        <td><input value="${escapeHtml(ingredient.name)}" data-field="name" /></td>
        <td><input value="${escapeHtml(ingredient.notes)}" data-field="notes" /></td>
        <td>
          <div class="row-actions">
            <button type="button" class="secondary" data-action="save">Save</button>
            <button type="button" class="danger" data-action="delete">Delete</button>
          </div>
        </td>
      </tr>
    `,
    )
    .join("");
}

async function loadIngredients() {
  const query = searchInput.value.trim();
  const suffix = query ? `?q=${encodeURIComponent(query)}` : "";
  ingredients = await api(`/api/ingredients${suffix}`);
  render();
}

function getRowData(row) {
  return {
    id: Number(row.dataset.id),
    name: row.querySelector('[data-field="name"]').value,
    notes: row.querySelector('[data-field="notes"]').value,
    have: row.querySelector('[data-action="toggle"]').checked,
  };
}

addForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/ingredients", {
      method: "POST",
      body: JSON.stringify({
        name: nameInput.value,
        notes: notesInput.value,
        have: true,
      }),
    });
    addForm.reset();
    nameInput.focus();
    await loadIngredients();
    showToast("Ingredient added");
  } catch (error) {
    showToast(error.message);
  }
});

searchInput.addEventListener("input", () => {
  window.clearTimeout(searchTimer);
  searchTimer = window.setTimeout(loadIngredients, 140);
});

rows.addEventListener("change", async (event) => {
  if (event.target.dataset.action !== "toggle") {
    return;
  }
  const row = event.target.closest("tr");
  const ingredient = getRowData(row);
  try {
    await api(`/api/ingredients/${ingredient.id}`, {
      method: "PATCH",
      body: JSON.stringify({ have: ingredient.have }),
    });
    await loadIngredients();
  } catch (error) {
    showToast(error.message);
    await loadIngredients();
  }
});

rows.addEventListener("click", async (event) => {
  const action = event.target.dataset.action;
  if (!action) {
    return;
  }

  const row = event.target.closest("tr");
  const ingredient = getRowData(row);

  if (action === "save") {
    try {
      await api(`/api/ingredients/${ingredient.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: ingredient.name,
          notes: ingredient.notes,
          have: ingredient.have,
        }),
      });
      await loadIngredients();
      showToast("Ingredient saved");
    } catch (error) {
      showToast(error.message);
    }
  }

  if (action === "delete") {
    const confirmed = window.confirm(`Delete ${ingredient.name}?`);
    if (!confirmed) {
      return;
    }
    try {
      await api(`/api/ingredients/${ingredient.id}`, { method: "DELETE" });
      await loadIngredients();
      showToast("Ingredient deleted");
    } catch (error) {
      showToast(error.message);
    }
  }
});

importSeedButton.addEventListener("click", async () => {
  try {
    const result = await api("/api/import-seed", { method: "POST" });
    await loadIngredients();
    showToast(`Imported ${result.imported.length}; skipped ${result.skipped.length}`);
  } catch (error) {
    showToast(error.message);
  }
});

function showMarkdownArtifact(title, artifact) {
  currentMarkdownArtifact = artifact;
  markdownDialogTitle.textContent = title;
  if (title === "Planning Brief") {
    markdownDialogMeta.textContent = `${artifact.available.length} available included`;
  } else {
    markdownDialogMeta.textContent = `${artifact.available.length} available, ${artifact.unavailable.length} not available`;
  }
  markdownDialogText.value = artifact.markdown;
  snapshotDialog.showModal();
}

snapshotButton.addEventListener("click", async () => {
  try {
    const snapshot = await api("/api/planning-snapshot");
    showMarkdownArtifact("Planning Snapshot", snapshot);
  } catch (error) {
    showToast(error.message);
  }
});

briefButton.addEventListener("click", async () => {
  try {
    const brief = await api("/api/planning-brief");
    showMarkdownArtifact("Planning Brief", brief);
  } catch (error) {
    showToast(error.message);
  }
});

copyMarkdownButton.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(markdownDialogText.value);
    showToast("Markdown copied");
  } catch (error) {
    markdownDialogText.select();
    showToast("Select and copy the markdown text");
  }
});

downloadMarkdownButton.addEventListener("click", () => {
  if (!currentMarkdownArtifact) {
    return;
  }
  const blob = new Blob([currentMarkdownArtifact.markdown], { type: "text/markdown" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = currentMarkdownArtifact.filename;
  link.click();
  URL.revokeObjectURL(url);
  showToast("Markdown downloaded");
});

loadIngredients().catch((error) => showToast(error.message));
