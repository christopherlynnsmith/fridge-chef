# Fridge Chef — Product Design Doc

**Author:** TBD
**Status:** Draft v0.1
**Last updated:** 2026-12-14
**One-liner:** Tell a strict, nutrition-minded budget chef what's sitting in your fridge—by typing or snapping a photo—and get one balanced recipe with a dish photo that uses it up.

---

## 1. The user & the moment

- **Who:** A budget-conscious home cook who tries to eat well and hates throwing away half-used groceries.
- **When:** It's 6:30pm on a weeknight. They open the fridge, stare at an awkward mix of leftovers and odds and ends—half a bunch of spinach, two eggs, a stray sweet potato, a tub of plain yogurt—and feel the pull to order takeout because they can't see a real meal in front of them.
- **Why now:** Generic recipe sites demand a shopping trip, and generic AI chat gives verbose, bloated lists of five vague ideas. Multimodal models can now look straight into a messy fridge and commit to one practical, nutritionally sound meal in seconds.

## 2. The contract (I/O)

- **Input:** A single text box answering "What's in your fridge?" plus an optional photo upload of the fridge contents. The user can submit text, a photo, or both together in one action.
- **Output:** One complete recipe—title, ingredients list (explicitly tying back to what the user provided, plus basic pantry staples like salt, oil, and water), step-by-step instructions, a concise budget/nutrition callout, and one AI-generated photo of the finished dish.
- **The loop:** One-shot flow. Open app → type ingredients and/or upload a fridge photo → submit → read and cook the recipe. Starting over replaces the current result.

## 3. The magical moment

> "Wait, it actually turned my sad half-bag of spinach and leftover chickpeas into a real, high-protein dinner—and didn't make me buy a single thing."

## 4. Scope: what we ARE building (v1)

- A single input form with a text box ("What's in your fridge?") and an optional fridge photo uploader (either or both accepted).
- Direct one-shot generation that turns the submitted text and/or photo into one structured recipe (title, ingredients, numbered steps).
- A short budget and nutrition callout attached to the recipe—written in the strict budget-planner voice—highlighting protein/nutrient balance and how the leftover ingredients were stretched without waste.
- One AI-generated photo of the finished dish displayed alongside the recipe.
- A clean loading state while the recipe and dish photo generate, plus clear error handling if the input is empty or unreadable.

## 5. Scope: what we are NOT building

- **No grocery store mapping or shopping lists** — the whole point is cooking what you already have, not sending you to the store.
- **No dietary filters or allergy toggles** — adds form friction and kills the single-input contract; users can type constraints directly if needed.
- **No meal planners or multi-day schedules** — solves tonight's dinner, not next week's calendar.
- **No multi-recipe carousels or "pick from 3 options"** — decision fatigue is the exact problem we're removing; commit to one strong recipe.
- **No follow-up chat or iterative tweaking** — keeps the interaction fast, single-shot, and focused.
- **No user accounts, login, or saved recipe history** — zero-friction entry; nothing in v1 breaks without persistence.
- **No ingredient-editing step between photo upload and generation** — uploading a photo submits directly so the flow stays one step, not a wizard.

## 6. The signature detail

The culinary voice is a strict, no-nonsense budget planner who cares deeply about nutrition and zero food waste. Every recipe reads like advice from a sharp, frugal nutritionist who respects your wallet and your macros: terse, practical, zero fluff, and mildly judgmental of wasted produce. Alongside the recipe, a compact "Budget & Nutrition Note" calls out exactly how the dish stretches the user's odd ingredients into a balanced plate (protein, fiber, approximate cost-saving angle) without lecturing or turning into a calorie-counting spreadsheet. If the copy sounds like a bubbly food blog with a three-paragraph backstory, it failed.

## 7. Success: how we know it worked

- **Primary:** ≥60% of users who submit their fridge contents report that they would actually cook the returned recipe (measured via a single post-result sanity check during v1 testing, or repeat weeknight return rate once live).
- **Secondary:**
  - End-to-end generation (recipe + dish photo) completes in under 10 seconds at the 90th percentile.
  - Zero hallucinated specialty ingredients that weren't in the user's text/photo (excluding basic pantry staples: salt, pepper, oil, water).
- **What we're NOT measuring:** Total signups (no accounts), time on page (longer means they're confused or waiting), or social shares.

## 8. Open questions

- [ ] When a user uploads a dark or cluttered fridge photo with no text, how accurately does the vision model identify usable ingredients vs. guessing?
- [ ] What exact set of assumed pantry staples (salt, pepper, cooking oil, water, basic spices) should be allowed without feeling like a "cheat"?
- [ ] Should the recipe text stream/render before the AI dish photo finishes generating, or appear together as one reveal?
- [ ] What is the per-request API cost ceiling for running vision/text recipe generation plus image generation on every submission?

## 9. Handoff

- **For UX:** Make a single-input screen with both a text box and a photo upload feel effortless—not like a form—and give the strict, nutrition-minded budget voice real visual character on the recipe card.
- **For Eng:** Deliver one grounded recipe (zero hallucinated non-pantry ingredients from text or messy fridge photos) plus a matching dish photo fast enough that the wait doesn't kill the weeknight impulse.
