/* Fridge Chef — Unlisted Admin Console (/admin-recipe) */

(() => {
  const loginView = document.getElementById("admin-login-view");
  const dashboardView = document.getElementById("admin-dashboard-view");
  const loginForm = document.getElementById("admin-login-form");
  const usernameInput = document.getElementById("admin-username");
  const passwordInput = document.getElementById("admin-password");
  const loginError = document.getElementById("login-error");
  const btnLogin = document.getElementById("btn-login");

  const btnLogout = document.getElementById("btn-logout");
  const totalCount = document.getElementById("admin-total-count");
  const searchInput = document.getElementById("admin-search-input");
  const categorySelect = document.getElementById("admin-category-select");
  const selectAllCheckbox = document.getElementById("admin-select-all");
  const btnBulkDelete = document.getElementById("btn-bulk-delete");
  const adminBanner = document.getElementById("admin-banner");
  const recipeListEl = document.getElementById("admin-recipe-list");
  const emptyStateEl = document.getElementById("admin-empty-state");

  const confirmModal = document.getElementById("confirm-modal");
  const confirmBackdrop = document.getElementById("confirm-backdrop");
  const confirmTitle = document.getElementById("confirm-title");
  const confirmMessage = document.getElementById("confirm-message");
  const btnConfirmCancel = document.getElementById("btn-confirm-cancel");
  const btnConfirmDelete = document.getElementById("btn-confirm-delete");

  let visibleRecipes = [];
  const selectedIds = new Set();
  let pendingDeleteIds = [];
  let searchTimer = null;

  function showView(authenticated) {
    loginView.classList.toggle("hidden", authenticated);
    dashboardView.classList.toggle("hidden", !authenticated);
    if (!authenticated) {
      passwordInput.value = "";
      passwordInput.focus();
    }
  }

  function showBanner(message) {
    if (!message) {
      adminBanner.textContent = "";
      adminBanner.classList.add("hidden");
      return;
    }
    adminBanner.textContent = message;
    adminBanner.classList.remove("hidden");
  }

  function updateSelectionUI() {
    const visibleIds = visibleRecipes.map((r) => r.id);
    // Keep only selections that are currently visible
    for (const id of Array.from(selectedIds)) {
      if (!visibleIds.includes(id)) selectedIds.delete(id);
    }
    const count = selectedIds.size;
    btnBulkDelete.textContent = `Delete selected (${count})`;
    btnBulkDelete.disabled = count === 0;
    selectAllCheckbox.checked = visibleIds.length > 0 && count === visibleIds.length;
    selectAllCheckbox.indeterminate = count > 0 && count < visibleIds.length;
  }

  function openConfirmModal(ids, labelText) {
    pendingDeleteIds = ids;
    const n = ids.length;
    confirmTitle.textContent = n === 1 ? "Delete this recipe?" : `Delete ${n} recipes?`;
    confirmMessage.textContent =
      n === 1
        ? `This will permanently delete "${labelText}" from Firestore and remove its dish image from Cloud Storage.`
        : `This will permanently delete ${n} selected recipes from Firestore and remove their associated dish images from Cloud Storage.`;
    btnConfirmDelete.disabled = false;
    btnConfirmDelete.textContent = "Confirm permanent delete";
    confirmModal.classList.remove("hidden");
    btnConfirmCancel.focus();
  }

  function closeConfirmModal() {
    confirmModal.classList.add("hidden");
    pendingDeleteIds = [];
  }

  function renderRecipes() {
    recipeListEl.innerHTML = "";
    const hasFilter = Boolean(searchInput.value.trim() || categorySelect.value);
    emptyStateEl.textContent = hasFilter
      ? "No recipes match that filter."
      : "No saved recipes in the library.";
    emptyStateEl.classList.toggle("hidden", visibleRecipes.length > 0);

    visibleRecipes.forEach((recipe) => {
      const row = document.createElement("article");
      row.className = "admin-recipe-row";

      const checkWrap = document.createElement("label");
      checkWrap.className = "admin-row-check";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.checked = selectedIds.has(recipe.id);
      checkbox.setAttribute("aria-label", `Select ${recipe.title}`);
      checkbox.addEventListener("change", () => {
        if (checkbox.checked) selectedIds.add(recipe.id);
        else selectedIds.delete(recipe.id);
        updateSelectionUI();
      });
      checkWrap.appendChild(checkbox);

      const thumb = document.createElement("div");
      thumb.className = "admin-row-thumb";
      if (recipe.imageUrl) {
        const img = document.createElement("img");
        img.src = recipe.imageUrl;
        img.alt = recipe.title;
        img.loading = "lazy";
        thumb.appendChild(img);
      } else {
        const ph = document.createElement("span");
        ph.className = "mini-card-placeholder";
        ph.textContent = recipe.category;
        thumb.appendChild(ph);
      }

      const info = document.createElement("div");
      info.className = "admin-row-info";

      const metaRow = document.createElement("div");
      metaRow.className = "admin-row-meta";
      const catBadge = document.createElement("span");
      catBadge.className = "category-badge";
      catBadge.textContent = recipe.category;
      const timeSpan = document.createElement("span");
      timeSpan.className = "mini-card-time";
      timeSpan.textContent = recipe.cookingTime;
      metaRow.append(catBadge, timeSpan);

      const title = document.createElement("h3");
      title.className = "admin-row-title";
      title.textContent = recipe.title;

      const tagsWrap = document.createElement("div");
      tagsWrap.className = "mini-card-tags";
      (recipe.tags || []).forEach((tag) => {
        const pill = document.createElement("span");
        pill.className = "mini-tag";
        pill.textContent = `#${tag}`;
        tagsWrap.appendChild(pill);
      });

      info.append(metaRow, title, tagsWrap);

      const actions = document.createElement("div");
      actions.className = "admin-row-actions";
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-ghost-danger";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", () => openConfirmModal([recipe.id], recipe.title));
      actions.appendChild(delBtn);

      row.append(checkWrap, thumb, info, actions);
      recipeListEl.appendChild(row);
    });

    updateSelectionUI();
  }

  async function loadAdminRecipes() {
    showBanner("");
    const params = new URLSearchParams({ limit: "200" });
    const q = searchInput.value.trim();
    const cat = categorySelect.value;
    if (q) params.set("q", q);
    if (cat) params.set("category", cat);

    try {
      const res = await fetch(`/api/admin/recipes?${params.toString()}`);
      if (res.status === 401) {
        showView(false);
        return;
      }
      if (!res.ok) {
        showBanner("Couldn't load recipes. Please try again.");
        return;
      }
      const data = await res.json();
      visibleRecipes = data.recipes || [];
      const total = data.total || visibleRecipes.length;
      totalCount.textContent = total === 1 ? "1 recipe" : `${total} recipes`;
      renderRecipes();
    } catch {
      showBanner("Network error while loading recipes.");
    }
  }

  async function executePendingDelete() {
    if (pendingDeleteIds.length === 0) return;
    btnConfirmDelete.disabled = true;
    btnConfirmDelete.textContent = "Deleting…";

    try {
      let res;
      if (pendingDeleteIds.length === 1) {
        res = await fetch(`/api/admin/recipes/${encodeURIComponent(pendingDeleteIds[0])}`, {
          method: "DELETE",
        });
      } else {
        res = await fetch("/api/admin/recipes/bulk-delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ids: pendingDeleteIds }),
        });
      }

      if (res.status === 401) {
        closeConfirmModal();
        showView(false);
        return;
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        closeConfirmModal();
        showBanner(err.detail || "Failed to delete selected recipes.");
        return;
      }

      pendingDeleteIds.forEach((id) => selectedIds.delete(id));
      closeConfirmModal();
      await loadAdminRecipes();
    } catch {
      closeConfirmModal();
      showBanner("Network error while deleting recipes.");
    }
  }

  async function checkSession() {
    try {
      const res = await fetch("/api/admin/me");
      if (res.ok) {
        showView(true);
        await loadAdminRecipes();
      } else {
        showView(false);
      }
    } catch {
      showView(false);
    }
  }

  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    loginError.classList.add("hidden");
    btnLogin.disabled = true;
    btnLogin.textContent = "Signing in…";

    try {
      const res = await fetch("/api/admin/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: usernameInput.value.trim(),
          password: passwordInput.value,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        loginError.textContent = data.detail || "Invalid username or password.";
        loginError.classList.remove("hidden");
        return;
      }
      showView(true);
      await loadAdminRecipes();
    } catch {
      loginError.textContent = "Could not reach server. Try again.";
      loginError.classList.remove("hidden");
    } finally {
      btnLogin.disabled = false;
      btnLogin.textContent = "Sign in";
    }
  });

  btnLogout.addEventListener("click", async () => {
    await fetch("/api/admin/logout", { method: "POST" }).catch(() => {});
    selectedIds.clear();
    showView(false);
  });

  searchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadAdminRecipes, 180);
  });

  categorySelect.addEventListener("change", loadAdminRecipes);

  selectAllCheckbox.addEventListener("change", () => {
    if (selectAllCheckbox.checked) {
      visibleRecipes.forEach((r) => selectedIds.add(r.id));
    } else {
      selectedIds.clear();
    }
    renderRecipes();
  });

  btnBulkDelete.addEventListener("click", () => {
    const ids = Array.from(selectedIds);
    if (ids.length > 0) openConfirmModal(ids, "");
  });

  btnConfirmCancel.addEventListener("click", closeConfirmModal);
  confirmBackdrop.addEventListener("click", closeConfirmModal);
  btnConfirmDelete.addEventListener("click", executePendingDelete);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !confirmModal.classList.contains("hidden")) {
      closeConfirmModal();
    }
  });

  checkSession();
})();
