/* Fridge Chef v2 — 4-Tab SPA, Auto-Save, Search, Categories & Word Cloud */

(() => {
  const ALLOWED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
  const MAX_FILE_BYTES = 10 * 1024 * 1024;
  const COMPRESS_MAX_DIM = 1280;
  const COMPRESS_QUALITY = 0.82;

  const LOADING_MESSAGES = [
    "Auditing your fridge…",
    "Categorizing and tagging…",
    "Balancing protein and fiber…",
    "Plating your dish…",
  ];

  // Navigation & Views
  const views = {
    home: document.getElementById("view-home"),
    recipes: document.getElementById("view-recipes"),
    categories: document.getElementById("view-categories"),
    "word-cloud": document.getElementById("view-word-cloud"),
  };
  const navLinks = document.querySelectorAll(".nav-link");

  // Home Search
  const homeSearchInput = document.getElementById("home-search-input");
  const btnClearSearch = document.getElementById("btn-clear-search");
  const btnResetSearch = document.getElementById("btn-reset-search");
  const homeSearchResults = document.getElementById("home-search-results");
  const homeSearchHeading = document.getElementById("home-search-heading");
  const homeSearchGrid = document.getElementById("home-search-grid");
  const homeSearchEmpty = document.getElementById("home-search-empty");

  // Composer
  const form = document.getElementById("fridge-form");
  const textarea = document.getElementById("ingredients-input");
  const photoInput = document.getElementById("photo-input");
  const btnAddPhoto = document.getElementById("btn-add-photo");
  const photoPreviewRow = document.getElementById("photo-preview-row");
  const photoThumb = document.getElementById("photo-thumb");
  const photoFilename = document.getElementById("photo-filename");
  const btnRemovePhoto = document.getElementById("btn-remove-photo");
  const btnSubmit = document.getElementById("btn-submit");
  const btnSubmitLabel = document.getElementById("btn-submit-label");
  const btnSpinner = document.getElementById("btn-spinner");
  const fileError = document.getElementById("file-error");
  const composerHelper = document.getElementById("composer-helper");

  // Active recipe + loading + error
  const loadingSection = document.getElementById("loading-section");
  const loadingStatusText = document.getElementById("loading-status-text");
  const errorSection = document.getElementById("error-section");
  const errorMessage = document.getElementById("error-message");
  const btnRetry = document.getElementById("btn-retry");

  const recipeSection = document.getElementById("recipe-section");
  const dishPhotoSlot = document.getElementById("dish-photo-slot");
  const dishPhotoShimmer = document.getElementById("dish-photo-shimmer");
  const dishPhotoImg = document.getElementById("dish-photo-img");
  const dishPhotoCaption = document.getElementById("dish-photo-caption");
  const dishPhotoFallback = document.getElementById("dish-photo-fallback");
  const recipeCategoryBadge = document.getElementById("recipe-category-badge");
  const recipeTitle = document.getElementById("recipe-title");
  const recipeMeta = document.getElementById("recipe-meta");
  const recipeDescription = document.getElementById("recipe-description");
  const recipeTags = document.getElementById("recipe-tags");
  const recipeAudit = document.getElementById("recipe-audit");
  const fridgeIngredientsList = document.getElementById("fridge-ingredients-list");
  const pantryGroup = document.getElementById("pantry-group");
  const pantryIngredientsList = document.getElementById("pantry-ingredients-list");
  const recipeStepsList = document.getElementById("recipe-steps-list");
  const btnClear = document.getElementById("btn-clear");
  const btnCopyRemove = document.getElementById("btn-copy-remove");
  const removeLinkAnchor = document.getElementById("remove-link-anchor");

  // Recent / All / Categories / Word Cloud
  const recentGrid = document.getElementById("recent-grid");
  const recentEmpty = document.getElementById("recent-empty");

  const recipesCount = document.getElementById("recipes-count");
  const recipesFilterInput = document.getElementById("recipes-filter-input");
  const allRecipesGrid = document.getElementById("all-recipes-grid");
  const allRecipesEmpty = document.getElementById("all-recipes-empty");

  const categoriesGrid = document.getElementById("categories-grid");
  const categoryResultsSection = document.getElementById("category-results-section");
  const categoryResultsHeading = document.getElementById("category-results-heading");
  const categoryRecipesGrid = document.getElementById("category-recipes-grid");
  const categoryRecipesEmpty = document.getElementById("category-recipes-empty");

  const wordCloudCanvas = document.getElementById("word-cloud-canvas");
  const wordCloudEmpty = document.getElementById("word-cloud-empty");
  const tagResultsSection = document.getElementById("tag-results-section");
  const tagResultsHeading = document.getElementById("tag-results-heading");
  const tagRecipesGrid = document.getElementById("tag-recipes-grid");
  const btnClearTag = document.getElementById("btn-clear-tag");

  // Modal
  const recipeModal = document.getElementById("recipe-modal");
  const modalBackdrop = document.getElementById("modal-backdrop");
  const btnCloseModal = document.getElementById("btn-close-modal");
  const modalBody = document.getElementById("modal-body");

  // State
  let selectedFile = null;
  let previewObjectUrl = null;
  let isSubmitting = false;
  let loadingTimer = null;
  let activeRequestId = 0;
  let activeRemoveUrl = "";
  let selectedCategory = null;
  let selectedTag = null;
  let searchDebounce = null;
  let filterDebounce = null;

  // ==================== ROUTING ====================

  function getRouteFromHash() {
    const raw = (window.location.hash || "#home").replace(/^#/, "").trim();
    return views[raw] ? raw : "home";
  }

  function navigateTo(route) {
    const target = views[route] ? route : "home";
    if (window.location.hash !== `#${target}`) {
      window.location.hash = `#${target}`;
      return;
    }
    renderRoute(target);
  }

  function renderRoute(route) {
    Object.entries(views).forEach(([key, el]) => {
      el.classList.toggle("hidden", key !== route);
    });
    navLinks.forEach((link) => {
      const isActive = link.dataset.nav === route;
      link.classList.toggle("active", isActive);
      if (isActive) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });

    if (route === "home") {
      loadRecentRecipes();
    } else if (route === "recipes") {
      loadAllRecipes(recipesFilterInput.value.trim());
    } else if (route === "categories") {
      loadCategories();
    } else if (route === "word-cloud") {
      loadWordCloud();
    }
  }

  window.addEventListener("hashchange", () => renderRoute(getRouteFromHash()));
  document.querySelectorAll("[data-nav]").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      navigateTo(el.dataset.nav);
    });
  });

  // ==================== SHARED CARD & MODAL RENDERING ====================

  function createMiniCard(recipe) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "mini-card";
    card.addEventListener("click", () => openRecipeModal(recipe));

    const media = document.createElement("div");
    media.className = "mini-card-media";
    if (recipe.imageUrl) {
      const img = document.createElement("img");
      img.src = recipe.imageUrl;
      img.alt = recipe.title;
      img.loading = "lazy";
      media.appendChild(img);
    } else {
      const ph = document.createElement("span");
      ph.className = "mini-card-placeholder";
      ph.textContent = recipe.category;
      media.appendChild(ph);
    }

    const body = document.createElement("div");
    body.className = "mini-card-body";

    const top = document.createElement("div");
    top.className = "mini-card-top";
    const badge = document.createElement("span");
    badge.className = "category-badge";
    badge.textContent = recipe.category;
    const time = document.createElement("span");
    time.className = "mini-card-time";
    time.textContent = recipe.cookingTime;
    top.append(badge, time);

    const title = document.createElement("h3");
    title.className = "mini-card-title";
    title.textContent = recipe.title;

    const desc = document.createElement("p");
    desc.className = "mini-card-desc";
    desc.textContent = recipe.description;

    const tags = document.createElement("div");
    tags.className = "mini-card-tags";
    (recipe.tags || []).slice(0, 3).forEach((t) => {
      const span = document.createElement("span");
      span.className = "mini-tag";
      span.textContent = `#${t}`;
      tags.appendChild(span);
    });

    body.append(top, title, desc, tags);
    card.append(media, body);
    return card;
  }

  function renderGrid(container, recipes) {
    container.innerHTML = "";
    recipes.forEach((r) => container.appendChild(createMiniCard(r)));
  }

  function openRecipeModal(recipe) {
    modalBody.innerHTML = "";

    if (recipe.imageUrl) {
      const slot = document.createElement("div");
      slot.className = "dish-photo-slot";
      const img = document.createElement("img");
      img.className = "dish-photo-img loaded";
      img.src = recipe.imageUrl;
      img.alt = recipe.title;
      slot.appendChild(img);
      modalBody.appendChild(slot);
    }

    const content = document.createElement("div");
    content.className = "recipe-content";

    const badges = document.createElement("div");
    badges.className = "recipe-badges";
    const catBadge = document.createElement("span");
    catBadge.className = "category-badge";
    catBadge.textContent = recipe.category;
    badges.appendChild(catBadge);

    const title = document.createElement("h2");
    title.id = "modal-title";
    title.className = "recipe-title";
    title.textContent = recipe.title;

    const meta = document.createElement("p");
    meta.className = "recipe-meta";
    const servingsLabel = recipe.servings === 1 ? "1 serving" : `${recipe.servings} servings`;
    meta.textContent = `${recipe.cookingTime} · ${servingsLabel}`;

    const desc = document.createElement("p");
    desc.className = "recipe-description";
    desc.textContent = recipe.description;

    const tagRow = document.createElement("div");
    tagRow.className = "tag-row";
    (recipe.tags || []).forEach((t) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tag-pill";
      btn.textContent = `#${t}`;
      btn.addEventListener("click", () => {
        closeRecipeModal();
        selectedTag = t;
        navigateTo("word-cloud");
      });
      tagRow.appendChild(btn);
    });

    const audit = document.createElement("aside");
    audit.className = "audit-box";
    audit.innerHTML = `<p class="audit-header">BUDGET &amp; NUTRITION AUDIT</p>`;
    const auditP = document.createElement("p");
    auditP.className = "audit-text";
    auditP.textContent = recipe.auditNote;
    audit.appendChild(auditP);

    const ingBlock = document.createElement("section");
    ingBlock.className = "recipe-block";
    ingBlock.innerHTML = `<h3 class="block-heading">Ingredients</h3>`;

    const fridgeGroup = document.createElement("div");
    fridgeGroup.className = "ingredient-group";
    fridgeGroup.innerHTML = `<p class="ingredient-subhead from-fridge">From your fridge</p>`;
    const fridgeUl = document.createElement("ul");
    fridgeUl.className = "ingredient-list fridge-list";
    ((recipe.ingredients && recipe.ingredients.fridge) || []).forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      fridgeUl.appendChild(li);
    });
    fridgeGroup.appendChild(fridgeUl);
    ingBlock.appendChild(fridgeGroup);

    const pantryItems = (recipe.ingredients && recipe.ingredients.pantry) || [];
    if (pantryItems.length > 0) {
      const pGroup = document.createElement("div");
      pGroup.className = "ingredient-group";
      pGroup.innerHTML = `<p class="ingredient-subhead">Pantry basics</p>`;
      const pUl = document.createElement("ul");
      pUl.className = "ingredient-list pantry-list";
      pantryItems.forEach((item) => {
        const li = document.createElement("li");
        li.textContent = item;
        pUl.appendChild(li);
      });
      pGroup.appendChild(pUl);
      ingBlock.appendChild(pGroup);
    }

    const stepsBlock = document.createElement("section");
    stepsBlock.className = "recipe-block";
    stepsBlock.innerHTML = `<h3 class="block-heading">Instructions</h3>`;
    const stepsOl = document.createElement("ol");
    stepsOl.className = "steps-list";
    (recipe.instructions || []).forEach((step) => {
      const li = document.createElement("li");
      li.textContent = step;
      stepsOl.appendChild(li);
    });
    stepsBlock.appendChild(stepsOl);

    content.append(badges, title, meta, desc, tagRow, audit, ingBlock, stepsBlock);
    modalBody.appendChild(content);

    recipeModal.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    btnCloseModal.focus();
  }

  function closeRecipeModal() {
    recipeModal.classList.add("hidden");
    document.body.style.overflow = "";
  }

  btnCloseModal.addEventListener("click", closeRecipeModal);
  modalBackdrop.addEventListener("click", closeRecipeModal);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !recipeModal.classList.contains("hidden")) {
      closeRecipeModal();
    }
  });

  // ==================== LIBRARY DATA LOADERS ====================

  async function loadRecentRecipes() {
    try {
      const res = await fetch("/api/recipes?limit=6");
      if (!res.ok) return;
      const data = await res.json();
      const list = data.recipes || [];
      renderGrid(recentGrid, list);
      recentEmpty.classList.toggle("hidden", list.length > 0);
    } catch {
      // Keep UI calm if offline
    }
  }

  async function runHomeSearch(query) {
    const trimmed = query.trim();
    btnClearSearch.classList.toggle("hidden", !trimmed);
    if (!trimmed) {
      homeSearchResults.classList.add("hidden");
      return;
    }
    try {
      const res = await fetch(`/api/recipes?q=${encodeURIComponent(trimmed)}&limit=12`);
      if (!res.ok) return;
      const data = await res.json();
      const list = data.recipes || [];
      homeSearchHeading.textContent = `SEARCH RESULTS (${data.total || list.length})`;
      renderGrid(homeSearchGrid, list);
      homeSearchEmpty.classList.toggle("hidden", list.length > 0);
      homeSearchResults.classList.remove("hidden");
    } catch {
      // ignore transient error
    }
  }

  async function loadAllRecipes(query = "") {
    try {
      const qs = query ? `?q=${encodeURIComponent(query)}&limit=100` : "?limit=100";
      const res = await fetch(`/api/recipes${qs}`);
      if (!res.ok) return;
      const data = await res.json();
      const list = data.recipes || [];
      const total = data.total || list.length;
      recipesCount.textContent = total === 1 ? "1 recipe" : `${total} recipes`;
      renderGrid(allRecipesGrid, list);
      allRecipesEmpty.classList.toggle("hidden", list.length > 0 || Boolean(query));
    } catch {
      // ignore
    }
  }

  async function loadCategories() {
    try {
      const res = await fetch("/api/categories");
      if (!res.ok) return;
      const data = await res.json();
      const cats = data.categories || [];
      categoriesGrid.innerHTML = "";

      if (!selectedCategory) {
        const firstNonEmpty = cats.find((c) => c.count > 0);
        selectedCategory = firstNonEmpty ? firstNonEmpty.name : (cats[0] && cats[0].name) || "dinner";
      }

      cats.forEach((cat) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `category-card${cat.name === selectedCategory ? " active" : ""}`;
        btn.setAttribute("role", "tab");
        btn.setAttribute("aria-selected", String(cat.name === selectedCategory));
        const label = document.createElement("span");
        label.className = "category-card-name";
        label.textContent = cat.label;
        const count = document.createElement("span");
        count.className = "category-card-count";
        count.textContent = cat.count === 1 ? "1 recipe" : `${cat.count} recipes`;
        btn.append(label, count);
        btn.addEventListener("click", () => {
          selectedCategory = cat.name;
          loadCategories();
        });
        categoriesGrid.appendChild(btn);
      });

      if (selectedCategory) {
        await loadCategoryRecipes(selectedCategory);
      }
    } catch {
      // ignore
    }
  }

  async function loadCategoryRecipes(category) {
    try {
      const res = await fetch(`/api/recipes?category=${encodeURIComponent(category)}&limit=50`);
      if (!res.ok) return;
      const data = await res.json();
      const list = data.recipes || [];
      categoryResultsHeading.textContent = `${category.toUpperCase()} (${data.total || list.length})`;
      renderGrid(categoryRecipesGrid, list);
      categoryRecipesEmpty.textContent = `No ${category} recipes saved yet.`;
      categoryRecipesEmpty.classList.toggle("hidden", list.length > 0);
      categoryResultsSection.classList.remove("hidden");
    } catch {
      // ignore
    }
  }

  async function loadWordCloud() {
    try {
      const res = await fetch("/api/tags?limit=60");
      if (!res.ok) return;
      const data = await res.json();
      const tags = data.tags || [];
      wordCloudCanvas.innerHTML = "";
      wordCloudEmpty.classList.toggle("hidden", tags.length > 0);

      if (tags.length === 0) {
        tagResultsSection.classList.add("hidden");
        return;
      }

      const maxCount = Math.max(...tags.map((t) => t.count), 1);
      const minCount = Math.min(...tags.map((t) => t.count), 1);

      tags.forEach(({ tag, count }) => {
        const ratio = maxCount === minCount ? 0.5 : (count - minCount) / (maxCount - minCount);
        const fontSize = (0.92 + ratio * 1.15).toFixed(2);
        const fontWeight = ratio > 0.55 ? 600 : 500;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `cloud-tag-btn${tag === selectedTag ? " active" : ""}`;
        btn.style.fontSize = `${fontSize}rem`;
        btn.style.fontWeight = String(fontWeight);
        btn.setAttribute("aria-pressed", String(tag === selectedTag));
        btn.innerHTML = `<span>#${tag}</span><span class="cloud-tag-count">${count}</span>`;
        btn.addEventListener("click", () => {
          selectedTag = selectedTag === tag ? null : tag;
          loadWordCloud();
        });
        wordCloudCanvas.appendChild(btn);
      });

      if (selectedTag) {
        await loadTagRecipes(selectedTag);
      } else {
        tagResultsSection.classList.add("hidden");
      }
    } catch {
      // ignore
    }
  }

  async function loadTagRecipes(tag) {
    try {
      const res = await fetch(`/api/recipes?tag=${encodeURIComponent(tag)}&limit=50`);
      if (!res.ok) return;
      const data = await res.json();
      const list = data.recipes || [];
      tagResultsHeading.textContent = `RECIPES TAGGED #${tag.toUpperCase()} (${data.total || list.length})`;
      renderGrid(tagRecipesGrid, list);
      tagResultsSection.classList.remove("hidden");
    } catch {
      // ignore
    }
  }

  // ==================== COMPOSER & GENERATION ====================

  function updateSubmitState() {
    const hasText = textarea.value.trim().length > 0;
    const hasPhoto = selectedFile !== null;
    btnSubmit.disabled = isSubmitting || (!hasText && !hasPhoto);
  }

  function autoResizeTextarea() {
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 156)}px`;
  }

  function showFileError(message) {
    fileError.textContent = message;
    fileError.classList.remove("hidden");
  }

  function clearFileError() {
    fileError.textContent = "";
    fileError.classList.add("hidden");
  }

  function setSelectedFile(file) {
    clearFileError();
    if (!file) {
      clearSelectedFile();
      return;
    }
    if (!ALLOWED_TYPES.has(file.type) || file.size > MAX_FILE_BYTES) {
      showFileError("Use a JPG, PNG, or WebP under 10 MB.");
      photoInput.value = "";
      return;
    }
    if (previewObjectUrl) URL.revokeObjectURL(previewObjectUrl);
    selectedFile = file;
    previewObjectUrl = URL.createObjectURL(file);
    photoThumb.src = previewObjectUrl;
    photoFilename.textContent = file.name || "fridge-photo.jpg";
    photoPreviewRow.classList.remove("hidden");
    updateSubmitState();
  }

  function clearSelectedFile() {
    selectedFile = null;
    photoInput.value = "";
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = null;
    }
    photoThumb.removeAttribute("src");
    photoFilename.textContent = "";
    photoPreviewRow.classList.add("hidden");
    clearFileError();
    updateSubmitState();
  }

  async function compressImage(file, maxDim = COMPRESS_MAX_DIM, quality = COMPRESS_QUALITY) {
    try {
      const bitmap = await createImageBitmap(file);
      const scale = Math.min(1, maxDim / Math.max(bitmap.width, bitmap.height));
      const width = Math.max(1, Math.round(bitmap.width * scale));
      const height = Math.max(1, Math.round(bitmap.height * scale));
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      canvas.getContext("2d").drawImage(bitmap, 0, 0, width, height);
      bitmap.close();
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
      return blob ? new File([blob], "fridge-photo.jpg", { type: "image/jpeg" }) : file;
    } catch {
      return file;
    }
  }

  function setLoading(loading) {
    isSubmitting = loading;
    form.classList.toggle("is-loading", loading);
    textarea.readOnly = loading;
    btnAddPhoto.disabled = loading;
    btnRemovePhoto.disabled = loading;
    btnSpinner.classList.toggle("hidden", !loading);
    btnSubmitLabel.textContent = loading ? "Auditing…" : "Build My Meal";
    updateSubmitState();

    if (loadingTimer) {
      clearInterval(loadingTimer);
      loadingTimer = null;
    }

    if (loading) {
      let msgIdx = 0;
      loadingStatusText.textContent = LOADING_MESSAGES[0];
      loadingTimer = setInterval(() => {
        msgIdx = (msgIdx + 1) % LOADING_MESSAGES.length;
        loadingStatusText.textContent = LOADING_MESSAGES[msgIdx];
      }, 1500);
      errorSection.classList.add("hidden");
      recipeSection.classList.add("hidden");
      loadingSection.classList.remove("hidden");
      loadingSection.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } else {
      loadingSection.classList.add("hidden");
    }
  }

  function showError(message) {
    recipeSection.classList.add("hidden");
    loadingSection.classList.add("hidden");
    errorMessage.textContent = message;
    errorSection.classList.remove("hidden");
  }

  function resetDishPhotoSlot() {
    dishPhotoFallback.classList.add("hidden");
    dishPhotoSlot.classList.remove("hidden");
    dishPhotoShimmer.classList.remove("hidden");
    dishPhotoImg.classList.add("hidden");
    dishPhotoImg.classList.remove("loaded");
    dishPhotoImg.removeAttribute("src");
    dishPhotoImg.alt = "";
    dishPhotoCaption.classList.add("hidden");
  }

  function showDishPhotoFallback(message) {
    dishPhotoSlot.classList.add("hidden");
    dishPhotoFallback.textContent = message || "Dish photo unavailable—recipe is ready to cook.";
    dishPhotoFallback.classList.remove("hidden");
  }

  function renderList(container, items) {
    container.innerHTML = "";
    items.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      container.appendChild(li);
    });
  }

  function renderActiveRecipe(recipe) {
    resetDishPhotoSlot();
    recipeCategoryBadge.textContent = recipe.category;
    recipeTitle.textContent = recipe.title;
    const servingsLabel = recipe.servings === 1 ? "1 serving" : `${recipe.servings} servings`;
    recipeMeta.textContent = `${recipe.cookingTime} · ${servingsLabel}`;
    recipeDescription.textContent = recipe.description;
    recipeAudit.textContent = recipe.auditNote;

    recipeTags.innerHTML = "";
    (recipe.tags || []).forEach((tag) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tag-pill";
      btn.textContent = `#${tag}`;
      btn.addEventListener("click", () => {
        selectedTag = tag;
        navigateTo("word-cloud");
      });
      recipeTags.appendChild(btn);
    });

    const fridgeItems = (recipe.ingredients && recipe.ingredients.fridge) || [];
    const pantryItems = (recipe.ingredients && recipe.ingredients.pantry) || [];
    renderList(fridgeIngredientsList, fridgeItems);
    pantryGroup.classList.toggle("hidden", pantryItems.length === 0);
    renderList(pantryIngredientsList, pantryItems);
    renderList(recipeStepsList, recipe.instructions || []);

    activeRemoveUrl = recipe.removeUrl || "";
    btnCopyRemove.textContent = "Copy remove link";
    removeLinkAnchor.href = activeRemoveUrl || "#";

    composerHelper.classList.add("hidden");
    errorSection.classList.add("hidden");
    loadingSection.classList.add("hidden");
    recipeSection.classList.remove("hidden");
  }

  async function fetchDishImage(recipeId, imagePrompt, title, requestId) {
    try {
      const res = await fetch("/api/dish-image", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recipeId, imagePrompt, title }),
      });

      if (requestId !== activeRequestId) return;

      if (!res.ok) {
        const errPayload = await res.json().catch(() => ({}));
        showDishPhotoFallback(errPayload.detail);
        return;
      }

      const data = await res.json();
      if (requestId !== activeRequestId) return;

      if (!data.imageDataUrl) {
        showDishPhotoFallback();
        return;
      }

      dishPhotoImg.onload = () => {
        if (requestId !== activeRequestId) return;
        dishPhotoShimmer.classList.add("hidden");
        dishPhotoImg.classList.remove("hidden");
        requestAnimationFrame(() => dishPhotoImg.classList.add("loaded"));
        dishPhotoCaption.classList.remove("hidden");
      };
      dishPhotoImg.onerror = () => {
        if (requestId !== activeRequestId) return;
        showDishPhotoFallback();
      };
      dishPhotoImg.alt = data.altText || `AI-plated preview of ${title}`;
      dishPhotoImg.src = data.imageDataUrl;

      // Refresh Recent Recipes so the saved GCS thumbnail appears on the card
      loadRecentRecipes();
    } catch {
      if (requestId === activeRequestId) {
        showDishPhotoFallback();
      }
    }
  }

  async function handleSubmit(event) {
    if (event) event.preventDefault();
    if (isSubmitting) return;

    const text = textarea.value.trim();
    if (!text && !selectedFile) {
      showFileError("Tell me what's in your fridge or add a photo first.");
      return;
    }

    clearFileError();
    const requestId = ++activeRequestId;
    setLoading(true);

    try {
      const formData = new FormData();
      if (text) formData.append("ingredients_text", text);
      if (selectedFile) {
        const compressed = await compressImage(selectedFile);
        formData.append("fridge_photo", compressed, compressed.name || "fridge-photo.jpg");
      }

      const response = await fetch("/api/recipe", {
        method: "POST",
        body: formData,
      });

      if (requestId !== activeRequestId) return;

      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail =
          payload.detail ||
          "Kitchen hiccup—couldn't build your recipe. Your ingredients are still right there; try again.";
        setLoading(false);
        showError(detail);
        return;
      }

      setLoading(false);
      renderActiveRecipe(payload);
      loadRecentRecipes();

      fetchDishImage(payload.id, payload.imagePrompt, payload.title, requestId);
    } catch {
      if (requestId !== activeRequestId) return;
      setLoading(false);
      showError(
        "Kitchen hiccup—couldn't reach the server. Your ingredients are still right there; try again."
      );
    }
  }

  function handleClear() {
    activeRequestId += 1;
    textarea.value = "";
    autoResizeTextarea();
    clearSelectedFile();
    errorSection.classList.add("hidden");
    recipeSection.classList.add("hidden");
    loadingSection.classList.add("hidden");
    composerHelper.classList.remove("hidden");
    updateSubmitState();
    window.scrollTo({ top: 0, behavior: "smooth" });
    textarea.focus();
  }

  // ==================== EVENT LISTENERS ====================

  homeSearchInput.addEventListener("input", () => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => runHomeSearch(homeSearchInput.value), 180);
  });

  btnClearSearch.addEventListener("click", () => {
    homeSearchInput.value = "";
    runHomeSearch("");
    homeSearchInput.focus();
  });

  btnResetSearch.addEventListener("click", () => {
    homeSearchInput.value = "";
    runHomeSearch("");
  });

  recipesFilterInput.addEventListener("input", () => {
    clearTimeout(filterDebounce);
    filterDebounce = setTimeout(() => loadAllRecipes(recipesFilterInput.value.trim()), 180);
  });

  btnClearTag.addEventListener("click", () => {
    selectedTag = null;
    loadWordCloud();
  });

  btnCopyRemove.addEventListener("click", async () => {
    if (!activeRemoveUrl) return;
    try {
      await navigator.clipboard.writeText(activeRemoveUrl);
      btnCopyRemove.textContent = "Copied!";
      setTimeout(() => {
        btnCopyRemove.textContent = "Copy remove link";
      }, 1800);
    } catch {
      btnCopyRemove.textContent = "Copy failed";
    }
  });

  textarea.addEventListener("input", () => {
    autoResizeTextarea();
    clearFileError();
    updateSubmitState();
  });

  textarea.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter" && !btnSubmit.disabled) {
      handleSubmit(event);
    }
  });

  btnAddPhoto.addEventListener("click", () => photoInput.click());
  photoInput.addEventListener("change", () => {
    const file = photoInput.files && photoInput.files[0];
    if (file) setSelectedFile(file);
  });

  btnRemovePhoto.addEventListener("click", clearSelectedFile);
  form.addEventListener("submit", handleSubmit);
  btnRetry.addEventListener("click", () => handleSubmit());
  btnClear.addEventListener("click", handleClear);

  ["dragenter", "dragover"].forEach((eventName) => {
    form.addEventListener(eventName, (event) => {
      event.preventDefault();
      if (!isSubmitting) form.classList.add("drag-over");
    });
  });
  ["dragleave", "drop"].forEach((eventName) => {
    form.addEventListener(eventName, (event) => {
      event.preventDefault();
      form.classList.remove("drag-over");
    });
  });
  form.addEventListener("drop", (event) => {
    if (isSubmitting) return;
    const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
    if (file) setSelectedFile(file);
  });

  updateSubmitState();
  renderRoute(getRouteFromHash());
})();
