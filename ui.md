# Fridge Chef — UX Design Doc (v2: App Storage)

**Designer:** TBD
**Status:** Draft v0.2 (`app-storage`)
**Last updated:** 2026-12-15

---

## 1. The design bet

We are betting that keeping the warm-pantry "kitchen ledger" aesthetic while adding a minimal 4-item top navigation (`Home`, `Recipes`, `Categories`, `Word Cloud`) lets Fridge Chef grow from a one-shot generator into a browsable budget cookbook without feeling like a bloated recipe portal. Home stays laser-focused on two immediate actions—search what's already saved or generate a new meal from your fridge—while newly created recipes automatically file themselves into Recent Recipes, Categories, and the Word Cloud in the background.

## 2. The defining interaction

The user opens **Home**, types a few stray ingredients (or snaps a fridge photo), and taps **Build My Meal**. The composer locks and a skeleton recipe card slides open directly below with rotating chef microcopy ("Auditing your fridge… categorizing and tagging… plating your dish…"). Within seconds, the new recipe settles in—stamped with its auto-assigned category badge (e.g., `DINNER`), tag pills (`high-protein`, `one-pan`, `spinach`), the boxed **Budget & Nutrition Audit**, ingredients, steps, and a quiet `"Saved to library"` stamp with a copyable **Removal Link** tucked discreetly at the bottom. Simultaneously, the dish photo fades in from Cloud Storage and the new card appears at the top of **Recently Generated** below. Feels like: stamping a fresh recipe card and watching it snap straight into your kitchen index box.

## 3. Screen inventory

All 4 top-level views share one persistent, lightweight top navigation bar (`Home`, `Recipes`, `Categories`, `Word Cloud`) and reuse the same **Recipe Detail Modal/View** whenever any recipe card is clicked:

- **Home** — Search bar for saved recipes, the Fridge Input composer (text + optional photo) to generate a new recipe, the active generated recipe card, and a grid of recently generated recipes.
- **Recipes** — Full browsable list/grid of all saved recipes (newest first) with live keyword filtering.
- **Categories** — Overview of the 5 fixed categories (`Breakfast`, `Lunch`, `Dinner`, `Snacks`, `Desserts`) with recipe counts; clicking a category filters and displays its recipes in place.
- **Word Cloud** — Interactive visual word cloud of all tag words (sized by frequency); clicking any tag displays the recipes matching that tag directly underneath.

*(Plus a lightweight **Recipe Detail Overlay** when opening any saved recipe card, and a minimal **Remove Recipe Confirmation** page when visiting a generated removal URL.)*

## 4. Screen-by-screen specs

### Home

**Purpose:** Let the user immediately search saved recipes, generate a new auto-saved recipe from their fridge, or jump back into recent meals.

**Layout (top to bottom):**
1. **Top Navigation Bar** — Left: compact `Fridge Chef` wordmark. Right: 4 crisp links (`Home`, `Recipes`, `Categories`, `Word Cloud`) with a solid herb-green underline on the active tab.
2. **Search Bar** — Clean single-line search input ("Search saved recipes by title, ingredient, or tag…") with instant results dropdown or inline filtered strip when typing, plus a clear "×" button.
3. **Fridge Input Card** — Same unified composer as v1: "What's in your fridge?" multi-line textarea, inline "Add fridge photo" button + square thumbnail preview, and "Build My Meal" primary CTA. No category or tag inputs—the AI handles both.
4. **Active Generated Recipe Card** *(shown after generation)* — Full recipe card: dish photo, title, `cookingTime · servings`, category badge, short description, **Budget & Nutrition Audit** ledger box, tag word pills, `From your fridge` vs. `Pantry basics` ingredients, numbered steps, a subtle `"Saved automatically"` indicator with a compact `"Copy remove link"` button, and `"Clear"`.
5. **Recently Generated Section** — Section heading (`RECENTLY GENERATED`) with a responsive 2-column (1-column mobile) grid of the latest 6 saved recipe cards. Each compact card shows: 16:9 dish thumbnail (or clean neutral placeholder if no photo), category stamp, title, cooking time, 1-line description, and up to 3 tag pills.

**Key interactions:**
- Typing in the Search Bar → filters saved recipes by title, description, ingredients, or tags and shows matching cards cleanly (with a clear button to return to the default Recent view).
- Submitting text and/or photo in Fridge Input Card → generates recipe + dish photo, auto-saves to Firestore & GCS, renders the Active Recipe Card, and prepends the new card to **Recently Generated**.
- Clicking any card in Recently Generated → opens the **Recipe Detail Overlay** with the full recipe.
- Clicking `"Copy remove link"` on the freshly generated recipe → copies the tokenized removal URL to the clipboard with brief `"Copied"` feedback.

**States:**
- **Default:** Search bar, Fridge Input Card, and Recently Generated grid populated from Firestore.
- **Empty / first-time (0 saved recipes):** Search bar and Fridge Input Card at the top; Recently Generated shows one calm ledger line: `"No saved recipes yet. Tell me what's in your fridge above and I'll start your library."`
- **Loading (generating):** Composer locks, skeleton recipe card shimmers with chef microcopy; Recent Recipes below remain visible.
- **Error:** Inline chef-voiced error banner (422 unreadable photo or 502 hiccup) preserving user inputs; if dish photo fails, recipe still saves and renders with the fallback strip.
- **Edge / "too much":** Home caps the Recent grid at 6 cards with a `"View all recipes →"` link to the **Recipes** tab so Home never becomes an infinite scroll.

---

### Recipes

**Purpose:** Browse the complete archive of all generated recipes in one clean, scannable grid.

**Layout (top to bottom):**
1. **Top Navigation Bar** — `Recipes` active.
2. **Header Strip** — Page title (`All Recipes`), total count badge (e.g., `24 recipes`), and a lightweight inline filter input.
3. **Recipe Card Grid** — Responsive 2–3 column grid (1 column on mobile) ordered newest first. Each card displays dish thumbnail, category pill, title, cooking time, short description, and up to 3 tag pills.

**Key interactions:**
- Clicking any recipe card → opens **Recipe Detail Overlay**.
- Clicking a tag pill on a card → switches to **Word Cloud** pre-filtered on that tag (or filters in place).

**States:**
- **Default:** Full grid of saved recipes.
- **Empty:** `"Your recipe library is empty. Head to Home to cook what's in your fridge."` with a `"Go to Home"` button.
- **Loading:** 6 shimmering card skeletons matching the grid layout.
- **Error:** Inline retry banner (`"Couldn't load saved recipes. Try again."`).
- **Edge / "too much":** Paginates or loads 24 at a time with a `"Load more"` button once the library grows large.

---

### Categories

**Purpose:** Let the user browse saved recipes by meal type (`Breakfast`, `Lunch`, `Dinner`, `Snacks`, `Desserts`).

**Layout (top to bottom):**
1. **Top Navigation Bar** — `Categories` active.
2. **Category Selector Grid** — 5 tactile ledger cards (`Breakfast`, `Lunch`, `Dinner`, `Snacks`, `Desserts`), each displaying its name and live recipe count (e.g., `Dinner · 8 recipes`).
3. **Selected Category Recipes** — Directly below the 5 cards, displays the recipe grid for the selected category (defaults to the first non-empty category, or shows all 5 cards cleanly until one is tapped).

**Key interactions:**
- Clicking a category card → highlights it with the herb-green border and loads that category's recipes directly below.
- Clicking a recipe card → opens **Recipe Detail Overlay**.

**States:**
- **Default:** 5 category cards with accurate counts + recipe grid for the active category.
- **Empty category:** Shows `"No [category] recipes saved yet."` without hiding the other 4 categories.
- **Loading:** Subtle skeleton strip for the category grid.
- **Error:** Inline retry banner.
- **Edge / "too much":** Category cards always stay fixed at 5; recipe list below scrolls cleanly.

---

### Word Cloud

**Purpose:** Visualize all AI-generated tag words sized by frequency and let users click any tag to see matching recipes.

**Layout (top to bottom):**
1. **Top Navigation Bar** — `Word Cloud` active.
2. **Tag Word Cloud Canvas** — A centered, airy, editorial typographic cloud inside a crisp ledger card. Each tag is a clickable pill/word whose font size (from `0.85rem` to `2.1rem`) and ink weight scale proportionally with how many recipes use that tag, with a subtle count superscript (e.g., `high-protein 6`).
3. **Tagged Recipes Section** — Appears directly below when a tag is clicked, showing `"Recipes tagged: #high-protein"` (with a clear/reset button) and the matching recipe card grid.

**Key interactions:**
- Clicking any word in the cloud → highlights that tag in solid herb green and displays all matching recipes below.
- Clicking the active tag again (or `"Clear filter"`) → clears the selection.
- Clicking any matching recipe card → opens **Recipe Detail Overlay**.

**States:**
- **Default:** All tags rendered in the typographic cloud; clicking one reveals matching recipes below.
- **Empty (0 tags):** `"No tags yet—generate your first recipe on Home and tags will appear here automatically."`
- **Loading:** Shimmering pill placeholders inside the cloud frame.
- **Error:** Inline retry banner.
- **Edge / "too much":** If >60 unique tags exist, display the top 60 most frequent tags so the cloud stays readable and legible on mobile.

---

### Recipe Detail Overlay & Removal URL Page (Supporting Views)

- **Recipe Detail Overlay:** Triggered by clicking any saved recipe card on any tab. Displays the full kitchen-ledger recipe (dish photo from GCS, title, `cookingTime · servings`, category badge, description, **Budget & Nutrition Audit**, tag pills, `From your fridge` vs. `Pantry basics`, numbered instructions, and a `"Close"` button + `Esc` key support). Does **not** expose a public delete button.
- **Removal URL Page (`/remove/{recipe_id}?token={delete_token}`):** Visiting the generated removal link shows the recipe title, thumbnail, and a single `"Permanently delete recipe & image"` button (using `POST` so link-previews/crawlers never accidentally delete a recipe on `GET`). Clicking confirm deletes both the Firestore document and GCS image and shows `"Recipe and dish photo deleted."`

## 5. The user journey

It's 6:30pm on Wednesday. The user opens Fridge Chef and lands on **Home**. At the top is a clean 4-tab nav (`Home`, `Recipes`, `Categories`, `Word Cloud`), followed by a search bar and the familiar "What's in your fridge?" input box. They snap a photo of half a bag of spinach, two eggs, and leftover chickpeas and tap **Build My Meal**. Five seconds later, *Spiced Chickpea & Spinach Egg Skillet* appears right below the composer, stamped `DINNER`, tagged `high-protein`, `one-pan`, `chickpeas`, `zero-waste`, with its Budget & Nutrition Audit and warm overhead dish photo. A quiet ledger footer notes `"Saved automatically"` alongside a `"Copy remove link"` button in case they ever want to purge it. Looking down, the recipe is already sitting at the top of **Recently Generated**.

On Friday afternoon, they want a quick snack using yogurt and berries they remember making last week. They click **Categories**, tap **Snacks**, and spot the card immediately—or they click **Word Cloud**, see `high-protein` standing out in bold serif type, tap it, and pull up every high-protein budget meal they've generated. When they decide an old test recipe wasn't worth keeping, they paste its saved removal URL into the browser, click confirm, and both the recipe and its Cloud Storage photo vanish cleanly.

## 6. Component & visual notes

- **Typography:** Same kitchen-ledger system as v1—`Newsreader` serif for titles and large Word Cloud terms, `Inter` for body/steps/cards, and `IBM Plex Mono` for nav counts, category stamps (`DINNER`), cooking times, and the `BUDGET & NUTRITION AUDIT` header.
- **Color:** Warm pantry paper (`#FAF8F3`), crisp white cards (`#FFFFFF`), deep charcoal ink (`#1F2421`), and herb green (`#2E5E3E`) for the active nav indicator, primary CTA, selected category/tag, and "From your fridge" highlights.
- **Motion:** Brisk 150–220ms ease-out transitions for tab switching, card hover elevation, overlay open/close, and dish-photo fade-in. Word Cloud tags scale smoothly on hover without chaotic bouncing.
- **The signature visual:** The **Budget & Nutrition Audit** stamped box on every recipe, now paired with the typographic **Word Cloud** that turns the user's zero-waste habits into an editorial pantry index.
- **Microcopy voice:** Direct, frugal, nutrition-literate. Examples: *"Saved automatically."* / *"No snacks saved yet—cook what you paid for."* / *"Permanently delete recipe & image."*

## 7. Accessibility & inclusion

- **Screen readers & low vision:** Semantic `<nav aria-label="Primary">` with `aria-current="page"` on active tab; Word Cloud tags rendered as real `<button>` elements with `aria-pressed` and accessible count text (not an inaccessible `<canvas>` wordcloud); Recipe Detail Overlay uses `role="dialog"`, `aria-modal="true"`, focus management, and `Esc` to close; WCAG AA ≥4.5:1 contrast throughout.
- **Motor difficulties:** All nav items, category cards, tag buttons, and overlay controls maintain ≥44×44px tap targets; full keyboard navigation across tabs and search.
- **Low-bandwidth / spotty connectivity:** Client-side fridge photo compression before upload; `loading="lazy"` on saved recipe thumbnails in grid views; graceful fallback when a recipe has no dish photo.
- **Non-English users:** Deferred in v2 (English UI and strict-chef prompt only).

## 8. What we are NOT designing

- **No login, signup, or user profile UI** — single shared library; removal is handled via the generated tokenized URL.
- **No inline recipe editor or manual tag/category editor** — AI classifies automatically; keeps the app zero-maintenance.
- **No ratings, star icons, comments, or favorites** — avoids social/CMS clutter.
- **No public "Delete" button on recipe cards** — prevents random visitors from wiping the shared library; deletion happens only via the generated removal link.
- **No drag-and-drop meal calendar or grocery list drawer** — stays strictly out of scope.

## 9. Open design questions

- [ ] Should the generated `"Copy remove link"` appear only immediately after generating a recipe, or also inside a collapsible footer in the Recipe Detail Overlay? *(Recommendation: only immediately after generation, plus returned in the API response, so random browsers can't delete other people's recipes.)*
- [ ] In the **Categories** tab, should all 5 categories stay visible as compact tabs at the top while scrolling a long category list?
- [ ] Should clicking a tag pill inside a Recipe Detail Overlay jump straight to the **Word Cloud** filtered on that tag?

## 10. Handoff to engineering

Build a single-page hash/client-routed shell (`#home`, `#recipes`, `#categories`, `#word-cloud`) inside the existing vanilla HTML/CSS/JS frontend served by FastAPI so tab transitions are instant and bookmarkable without adding a JS bundler. The backend needs to auto-save generated recipes to Firestore, upload generated dish photos to GCS (serving them via public URL or a clean `/api/images/{image_name}` proxy route so bucket ACLs stay simple), expose fast list/search/category/tag-count endpoints, and serve a safe two-step removal URL (`/remove/{id}?token=...`) that deletes both the Firestore document and its GCS object.
