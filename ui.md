# Fridge Chef — UX Design Doc

**Designer:** TBD
**Status:** Draft v0.1
**Last updated:** 2026-12-14

---

## 1. The design bet

We are betting that a single, dead-simple workspace—one unified input bar that treats a typed list and a fridge photo as equals, paired with a crisp, editorial "budget kitchen ledger" recipe card—carries the entire experience. Eighty percent of our design effort goes into making the handoff from messy fridge input to a sharp, authoritative, visually appetizing recipe feel effortless and fast. Everything else stays invisible so a tired weeknight cook never feels like they are filling out a form.

## 2. The defining interaction

The user types a few stray ingredients into the box—or snaps/drops a photo of their open fridge, seeing a tight thumbnail preview appear right inside the input frame—and taps "Build My Meal." The button presses down and locks, the input dims into a quiet summary strip, and a crisp status line ticks through the chef's voice ("Auditing your fridge… balancing protein and fiber… plating the dish…") above a structured recipe skeleton. Within seconds, the recipe card settles into place: the dish photo fades in cleanly at the top, followed immediately by the bold title, the boxed "Budget & Nutrition Audit" callout, the ingredient list with each user-supplied item subtly highlighted, and numbered steps built to read at arm's length from a kitchen counter. Total feel: handing a bag of random groceries to a sharp, no-nonsense chef and getting back a crisp, stamped recipe slip.

## 3. Screen inventory

- **Fridge to Plate (Main Workspace)** — The entire v1 application: a single-column page combining the fridge input composer (text + optional photo) and the generated recipe card.

One screen is all v1 needs. Adding a landing page, an ingredient-confirmation step, or a separate result route adds clicks between opening the fridge and turning on the stove.

## 4. Screen-by-screen specs

### Fridge to Plate (Main Workspace)

**Purpose:** Let the user submit what's in their fridge (via text, photo, or both) and immediately receive one balanced, zero-waste recipe with a dish photo.

**Layout (top to bottom):**
1. **Minimal Header** — Product name ("Fridge Chef") and a single-line subtitle establishing the voice ("Eat what you paid for. One balanced meal, zero store runs."). No nav bar, no login button.
2. **Fridge Input Card** — A single unified input surface containing:
   - A multi-line text box labeled "What's in your fridge?" with a concrete, relatable placeholder (e.g., "Half a bag of spinach, 2 eggs, leftover rice, plain yogurt…").
   - An inline photo attachment control ("Add fridge photo" button with camera/upload icon) anchored inside the bottom-left of the input frame; when a photo is selected, a compact square thumbnail with an "×" remove button appears inside the composer without pushing the submit button off-screen.
   - One primary CTA button ("Build My Meal") anchored at the bottom-right (full-width on mobile).
3. **Recipe Result Card** — Appears directly below the input card once a submission is made (hidden on first open). Structured top to bottom:
   - **Dish Photo** — Full-bleed 16:9 (or 4:3 on mobile) AI-generated photo of the finished meal, with a subtle caption tag ("AI-plated preview").
   - **Recipe Title & Quick Strip** — Bold dish title plus a compact 2-item metadata line (prep/cook time and servings, e.g., "20 min · 2 servings").
   - **Budget & Nutrition Audit Box** — The signature callout: a distinct, bordered ledger-style box with 2–3 tight sentences in the strict budget-nutritionist voice explaining how the dish balances protein/fiber and saves the user's ingredients from going bad.
   - **Ingredients List** — Clean two-group or subtly badged list separating "From your fridge" items from "Pantry basics" (salt, pepper, oil, water) so the user immediately sees their exact ingredients used.
   - **Numbered Steps** — Short, imperative cooking steps with generous line spacing and bold step numbers for easy scanning while cooking.
   - **Start Over Action** — A subtle secondary button ("Clear & start over") at the bottom of the card that resets the composer and scrolls smoothly back to the top.

**Key interactions:**
- Typing in the text box OR attaching a fridge photo → enables the "Build My Meal" button immediately (disabled only when both text and photo are empty).
- Drag-and-drop image onto the input card (desktop) or tap camera/upload button (mobile) → validates file type/size, displays the inline thumbnail preview with a remove "×" button.
- Clicking "Build My Meal" (or pressing Cmd/Ctrl+Enter) → locks the input, scrolls smoothly to the loading skeleton below, and fires the single-shot generation request.
- Clicking "Clear & start over" → clears the current recipe, text, and photo thumbnail, returning focus to the text box.
- Editing the text/photo while a recipe is already shown and clicking "Build My Meal" again → replaces the current recipe card with the loading state and then the new result.

**States:**
- **Default:** Input card at the top containing the user's last submitted text/thumbnail; complete Recipe Result Card displayed directly underneath.
- **Empty / first-time:** Centered vertically in the upper viewport so the page feels intentional rather than hollow. Shows the header, the Fridge Input Card with its concrete placeholder, and one quiet helper line underneath ("Type what you have, snap your open fridge, or do both. Pantry basics like salt and oil are assumed."). No fake demo recipes cluttering the page.
- **Loading:** Input controls lock (submit button shows a quiet spinner and "Auditing…"). Below the input, a recipe-shaped skeleton card appears immediately: a soft shimmering rectangle for the dish photo, pulsing bars for the title/audit box/steps, and rotating strict-chef microcopy ("Checking your fridge…", "Balancing protein and fiber…", "Plating your dish…"). If the recipe text arrives before the image finishes generating, the recipe text renders immediately while the image slot holds its shimmer until the photo fades in.
- **Error:**
  - *Unreadable photo / no food detected:* Inline alert banner inside the result area in the chef's voice ("I can't make out actual food in that photo. Snap a brighter shot or type 2–3 ingredients above.") with inputs unlocked and preserved so the user doesn't lose what they typed.
  - *Unsupported file or file too large:* Instant client-side inline message under the input frame ("Use a JPG, PNG, or WebP under 10 MB.") without clearing typed text.
  - *API failure or timeout:* Inline error card ("Kitchen hiccup—couldn't build your recipe. Your ingredients are still right there; try again.") with a direct "Try Again" button.
  - *Image generation failed but recipe succeeded:* Render the full recipe normally and replace the top image slot with a clean, understated placeholder strip ("Dish photo unavailable—recipe is ready to cook.") so a failed image never blocks dinner.
- **Edge / "too much":**
  - *Long ingredient dump (30+ items or paragraph of text):* Text box grows smoothly up to 6 lines, then scrolls internally so the submit button stays visible. The recipe card still commits to one coherent meal rather than forcing every single item into a monstrosity, and the Budget & Nutrition Audit explicitly notes which core items it prioritized.
  - *Very long recipe steps or narrow mobile screen:* Single-column layout with comfortable 16px body text; photo aspect ratio adapts cleanly without horizontal overflow.

## 5. The user journey

It's 6:30pm on a Tuesday. The user opens Fridge Chef on their phone while standing in front of an open fridge. There's no splash screen, no signup wall, and no marketing copy—just the title, a crisp subtitle, and a single box asking "What's in your fridge?" with a camera icon tucked neatly at the bottom. They feel immediate relief that they don't have to configure dietary profiles or pick a cuisine.

They tap the camera icon, snap a quick shot of a cluttered shelf with spinach, eggs, and a half-block of tofu, and add "also leftover brown rice" in the text box. They tap "Build My Meal." The button locks, the skeleton card slides open below, and the chef's status line reads "Auditing your fridge… balancing protein and fiber…" Four seconds later, the recipe text snaps in: *Crisp Tofu & Spinach Egg Skillet over Brown Rice*. A moment later, the warm overhead dish photo fades in at the top. Right beneath the title, the boxed Budget & Nutrition Audit reads: "Zero groceries wasted—combining tofu and eggs gives you ~32g of protein per serving while using up that wilting spinach before it turns." Seeing their exact random items listed under "From your fridge" delivers the spark: they set the phone on the counter and start heating a pan.

Three nights later, they come back with a completely different fridge—half a rotisserie chicken, a lone zucchini, and canned black beans. There's no cluttered history to dismiss; the screen opens clean and ready. This time they just type the three ingredients, tap "Build My Meal," and are cooking in under a minute.

## 6. Component & visual notes

- **Typography:** Editorial-meets-receipt clarity. A crisp, high-contrast serif or sturdy neo-grotesque for the recipe title and headings, paired with a highly legible sans-serif for steps and a monospaced accent for the Budget & Nutrition Audit header and time/serving stamps—evoking a sharp kitchen ledger or nutrition label.
- **Color:** Warm pantry neutrals—off-white paper background, deep charcoal ink for high-contrast reading in dim kitchens, and a single grounded accent color (fresh herb green or terracotta) reserved for the primary CTA and the "From your fridge" ingredient highlight.
- **Motion:** Brisk, purposeful, never bouncy. Transitions are quick and crisp (150–250ms ease-out): the skeleton appears immediately on submit, the recipe card fades upward smoothly when ready, and the dish photo cross-fades in cleanly without layout shift.
- **The signature visual:** The **Budget & Nutrition Audit** block at the top of the recipe card—styled like a stamped kitchen ledger slip with a thin solid border, a monospaced uppercase header (`BUDGET & NUTRITION AUDIT`), and tight, no-fluff copy that calls out the exact rescued ingredients and nutritional payoff. It gives the strict budget-nutritionist voice a physical home on the page.
- **Microcopy voice:** Direct, frugal, nutrition-literate, zero food-blog fluff. Examples: *"Eat what you paid for."* / *"Auditing your fridge…"* / *"Nothing fancy—just 30g of protein out of what you already own."*

## 7. Accessibility & inclusion

- **Screen readers & low vision:** Full semantic HTML (`<main>`, `<form>`, `<label>`, ordered `<ol>` for steps, `<ul>` for ingredients). The loading state and error messages use `aria-live="polite"` so assistive tech announces when the recipe is ready or if an error occurred. The AI-generated dish photo receives descriptive `alt` text derived from the recipe title. High-contrast ink-on-paper palette (≥4.5:1 WCAG AA).
- **Motor difficulties:** All interactive controls (photo upload button, remove thumbnail "×", "Build My Meal", "Clear & start over") have at least 44×44px tap targets. Full keyboard support, including `Cmd/Ctrl+Enter` to submit from the text box. No drag-and-drop-only interactions—file picker is always one tap away.
- **Low-bandwidth / spotty connectivity:** Client-side image resizing/compression before upload so a 12 MB phone photo doesn't stall on kitchen Wi-Fi. Progressive reveal: if the recipe JSON arrives before the generated image, the text renders immediately so the user can start prepping even on a slow connection.
- **Non-English users:** Deferred in v1. The UI copy and strict budget-nutritionist prompt are authored in English only; users who type ingredients in another language may receive an English recipe. Localization would be a v2 effort once the core prompt voice is proven.

## 8. What we are NOT designing

- **No onboarding carousel or landing page** — the empty state of the single workspace explains the product in one glance.
- **No ingredient-review or edit screen after photo upload** — keeping photo + text in a single one-shot submission avoids turning a 10-second task into a multi-step wizard.
- **No recipe history, bookmarks, or saved-favorites drawer** — v1 is stateless and single-shot; no accounts or persistence UI.
- **No dietary filter chips, calorie sliders, or settings modal** — form controls kill the single-input magic; users can type constraints in the box if they want.
- **No multi-recipe switcher or "regenerate with tweaks" chat bar** — commits to one strong recipe per submission.

## 9. Open design questions

- [ ] On mobile, should the "Add fridge photo" button trigger the native camera/photo-library sheet directly, and how big should the thumbnail preview be so the user can confirm their shot wasn't blurry without crowding the text box?
- [ ] Should the "From your fridge" vs. "Pantry basics" split in the ingredients list be two mini-subheadings or a single list with subtle inline tags?
- [ ] When a user submits a second fridge query in the same session, should the page automatically scroll to the new recipe card or keep the input bar pinned in view?

## 10. Handoff to engineering

The hardest UX-to-engineering translation is progressive reveal without layout jank: reserve a fixed aspect-ratio slot for the AI dish photo so the recipe text can render immediately (target <4s) while the dish image streams/loads in seamlessly behind it, and degrade gracefully if image generation fails. Engineering will also need to handle client-side photo compression before upload so mobile fridge photos don't stall on slow connections, and return structured recipe fields (`title`, `prepTime`, `servings`, `auditNote`, `fridgeIngredients`, `pantryIngredients`, `steps`, `imageUrl`) so the UI can style the Budget & Nutrition Audit and ingredient split cleanly.
