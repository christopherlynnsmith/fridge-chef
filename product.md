# Fridge Chef — Product Design Doc (v2: App Storage)

**Author:** TBD
**Status:** Draft v0.2 (`app-storage`)
**Last updated:** 2026-12-15
**One-liner:** Tell a strict, nutrition-minded budget chef what's in your fridge—by typing or snapping a photo—and get one balanced recipe with a dish photo that automatically categorizes, tags, and saves itself into a browsable kitchen library.

---

## 1. The user & the moment

- **Who:** A budget-conscious home cook who tries to eat well, hates throwing away half-used groceries, and wants to revisit past weeknight wins without maintaining a recipe binder.
- **When:** It's 6:30pm on a weeknight. They open the fridge, stare at an awkward mix of leftovers and odds and ends—or they remember a great high-protein chickpea skillet they made two weeks ago—and want either a new zero-waste meal right now or a fast way to pull up a past recipe by ingredient, category, or tag.
- **Why now:** Single-shot AI recipes disappear the moment you close the tab. Automatically saving each generated recipe and dish photo into a structured, tagged library turns one-off weeknight improvisations into a living, searchable budget cookbook with zero manual filing.

## 2. The contract (I/O)

- **Input:**
  - **Generate:** A single text box answering "What's in your fridge?" plus an optional photo upload of the fridge contents (text, photo, or both). No manual category or tag selection—the AI infers both automatically.
  - **Browse / Search:** A search bar on Home, 5 fixed meal categories (`breakfast`, `lunch`, `dinner`, `snacks`, `desserts`), and an interactive tag Word Cloud.
  - **Admin (`/admin-recipe`):** Unlisted admin login (`admin` + `ADMIN_PASSWORD`) to view, search (by name, category, or tag words), and delete single or bulk-selected recipes and their stored dish images.
- **Output:** One complete, auto-saved recipe containing title, short description, category, tag words, ingredients (split into fridge items and pantry basics), numbered instructions, cooking time, a strict budget/nutrition audit note, and an AI-generated dish photo persisted in Cloud Storage—immediately visible in Recent Recipes, All Recipes, Categories, and the Word Cloud.
- **The loop:** Open Home → generate a new recipe from fridge contents (auto-saved, auto-categorized, auto-tagged) OR search/browse past recipes via Home, Recipes, Categories, or Word Cloud → cook.

## 3. The magical moment

> "Wait, it actually turned my sad half-bag of spinach and leftover chickpeas into a real high-protein dinner—and filed it under Dinner with tags so I can find it again next Tuesday without lifting a finger."

## 4. Scope: what we ARE building (v2)

- Automatic persistence of every generated recipe to Google Cloud Firestore (title, description, category, tag words, ingredients, instructions, cooking time, audit note, image name) and its AI-generated dish photo to Google Cloud Storage.
- Automatic AI classification into one of 5 categories (`breakfast`, `lunch`, `dinner`, `snacks`, `desserts`) plus concise tag words per recipe.
- Four top-level navigation views: **Home** (search bar, fridge-to-recipe generator, and recently generated recipes), **Recipes** (all saved recipes), **Categories** (browse by the 5 categories), and **Word Cloud** (visual frequency cloud of all tag words that filters matching recipes).
- Full recipe detail view (opening any saved recipe card displays its photo, audit note, ingredients, instructions, category, and tags).
- An unlisted admin section at `/admin-recipe` (username `admin`, password in `backend/.env`) allowing the admin to view all recipes with their tag words, search/filter by recipe name, category, or tag words, and permanently delete single or bulk-selected recipes along with their GCS dish images (with a confirmation prompt).

## 5. Scope: what we are NOT building

- **No public user accounts or login** — the public app remains a single shared recipe library; only the unlisted `/admin-recipe` management console requires admin login.
- **No in-app recipe editing or manual re-tagging** — keeps the library clean and avoids form/CMS bloat.
- **No ratings, comments, or favorites** — not a social network; search, categories, and tags are enough to refind good meals.
- **No grocery store mapping or shopping lists** — the point is cooking what you already have, not sending you to the store.
- **No dietary filter checkboxes or allergy toggles** — users can type constraints directly into the fridge box if needed.
- **No meal planners or multi-day calendars** — solves tonight's meal and builds a simple archive, not a weekly scheduler.
- **No multi-recipe carousels or follow-up chat** — still commits to one strong recipe per fridge submission.

## 6. The signature detail

The culinary voice remains a strict, no-nonsense budget planner focused on nutrition and zero food waste. Every saved recipe carries a stamped **Budget & Nutrition Audit** ledger box alongside its auto-assigned category badge and lowercase tag pills (`high-protein`, `one-pan`, `wilting-greens`, `under-15-min`). As the library grows, the **Word Cloud** becomes a visual fingerprint of how you actually eat on a budget—larger tags reflecting the ingredients and cooking styles you rescue most often.

## 7. Success: how we know it worked

- **Primary:** ≥50% of returning sessions either generate a new auto-saved recipe or open a previously saved recipe via Search, Categories, or the Word Cloud.
- **Secondary:**
  - 100% of generated recipes persist cleanly to Firestore with valid category (`breakfast`/`lunch`/`dinner`/`snacks`/`desserts`), tags, and GCS dish image (when image generation succeeds).
  - Deleting a single or bulk-selected set of recipes in `/admin-recipe` cleanly removes both the Firestore document(s) and associated GCS image object(s) with zero orphaned blobs.
- **What we're NOT measuring:** Signups (no accounts), social shares, or total tags created for vanity.

## 8. Open questions

- [ ] How long should an `/admin-recipe` login session stay valid before requiring re-login (e.g., 12 hours via HttpOnly signed cookie)?
- [ ] How many recipes should appear in the "Recently Generated" list on Home (e.g., latest 6 cards)?
- [ ] Should search on Home match across title, description, ingredients, and tag words?

## 9. Handoff

- **For UX:** Expand the single-screen kitchen-ledger layout to a 4-item top navigation (`Home`, `Recipes`, `Categories`, `Word Cloud`) without losing the dead-simple, zero-clutter feel of the fridge input on Home, and design a clean, unlisted `/admin-recipe` login + search/bulk-delete console.
- **For Eng:** Design a clean Firestore recipe schema and GCS image storage flow that auto-saves seamlessly after generation, serves fast category/tag/search queries, and protects single and bulk recipe+image deletion behind `/admin-recipe` admin authentication.
