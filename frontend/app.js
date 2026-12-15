/* Fridge Chef — Single-screen client logic & progressive reveal */

(() => {
  const ALLOWED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
  const MAX_FILE_BYTES = 10 * 1024 * 1024;
  const COMPRESS_MAX_DIM = 1280;
  const COMPRESS_QUALITY = 0.82;

  const LOADING_MESSAGES = [
    "Auditing your fridge…",
    "Balancing protein and fiber…",
    "Stretching every last ingredient…",
    "Plating your dish…",
  ];

  // DOM references
  const page = document.getElementById("app-page");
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
  const recipeTitle = document.getElementById("recipe-title");
  const recipeMeta = document.getElementById("recipe-meta");
  const recipeAudit = document.getElementById("recipe-audit");
  const fridgeIngredientsList = document.getElementById("fridge-ingredients-list");
  const pantryGroup = document.getElementById("pantry-group");
  const pantryIngredientsList = document.getElementById("pantry-ingredients-list");
  const recipeStepsList = document.getElementById("recipe-steps-list");
  const btnClear = document.getElementById("btn-clear");

  // App state
  let selectedFile = null;
  let previewObjectUrl = null;
  let isSubmitting = false;
  let loadingTimer = null;
  let activeRequestId = 0;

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

    if (!ALLOWED_TYPES.has(file.type)) {
      showFileError("Use a JPG, PNG, or WebP under 10 MB.");
      photoInput.value = "";
      return;
    }

    if (file.size > MAX_FILE_BYTES) {
      showFileError("Use a JPG, PNG, or WebP under 10 MB.");
      photoInput.value = "";
      return;
    }

    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
    }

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
      const ctx = canvas.getContext("2d");
      ctx.drawImage(bitmap, 0, 0, width, height);
      bitmap.close();

      const blob = await new Promise((resolve) =>
        canvas.toBlob(resolve, "image/jpeg", quality)
      );
      if (!blob) {
        return file;
      }
      return new File([blob], "fridge-photo.jpg", { type: "image/jpeg" });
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
      page.classList.add("has-result");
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
    page.classList.add("has-result");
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
    dishPhotoFallback.textContent =
      message || "Dish photo unavailable—recipe is ready to cook.";
    dishPhotoFallback.classList.remove("hidden");
  }

  function renderList(container, items) {
    container.innerHTML = "";
    for (const item of items) {
      const li = document.createElement("li");
      li.textContent = item;
      container.appendChild(li);
    }
  }

  function renderRecipe(recipe) {
    resetDishPhotoSlot();
    recipeTitle.textContent = recipe.title;
    const servingsLabel = recipe.servings === 1 ? "1 serving" : `${recipe.servings} servings`;
    recipeMeta.textContent = `${recipe.prepTime} · ${servingsLabel}`;
    recipeAudit.textContent = recipe.auditNote;

    renderList(fridgeIngredientsList, recipe.fridgeIngredients || []);

    const pantry = recipe.pantryIngredients || [];
    if (pantry.length > 0) {
      pantryGroup.classList.remove("hidden");
      renderList(pantryIngredientsList, pantry);
    } else {
      pantryGroup.classList.add("hidden");
    }

    renderList(recipeStepsList, recipe.steps || []);

    composerHelper.classList.add("hidden");
    errorSection.classList.add("hidden");
    loadingSection.classList.add("hidden");
    recipeSection.classList.remove("hidden");
    page.classList.add("has-result");
  }

  async function fetchDishImage(imagePrompt, title, requestId) {
    try {
      const res = await fetch("/api/dish-image", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ imagePrompt, title }),
      });

      if (requestId !== activeRequestId) {
        return;
      }

      if (!res.ok) {
        const errPayload = await res.json().catch(() => ({}));
        showDishPhotoFallback(errPayload.detail);
        return;
      }

      const data = await res.json();
      if (requestId !== activeRequestId) {
        return;
      }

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
      if (text) {
        formData.append("ingredients_text", text);
      }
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
      renderRecipe(payload);

      // Fire stage 2 dish photo generation asynchronously
      fetchDishImage(payload.imagePrompt, payload.title, requestId);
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
    page.classList.remove("has-result");
    updateSubmitState();
    window.scrollTo({ top: 0, behavior: "smooth" });
    textarea.focus();
  }

  // Event listeners
  textarea.addEventListener("input", () => {
    autoResizeTextarea();
    clearFileError();
    updateSubmitState();
  });

  textarea.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      if (!btnSubmit.disabled) {
        handleSubmit(event);
      }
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

  // Drag-and-drop photo support on desktop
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
})();
