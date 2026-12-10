# UI & UX System Guidelines (Research, Data & Engineering Suite)

## 1. Core Philosophy: "Editorial Precision"
- **Aesthetic Direction:** Swiss-grid minimalism meets modern scientific instrumentation (inspired by Linear, Stripe Docs, and *Tufte* data principles).
- **Hierarchy over Decoration:** Avoid drop shadows, heavy gradients, glassmorphism, or decorative illustrations. Rely on `1px` hairline borders, strict typographic scale, and disciplined whitespace.
- **Density Control:** Research tools require high information density without visual clutter. Group related parameters tightly (`4px–8px`), and separate distinct functional blocks generously (`24px–48px`).

---

## 2. Color Palette ("Archival Slate & Cobalt")
A high-contrast, paper-inspired light mode (default for academic readability) paired with a calibrated dark mode. Never use pure `#000000` or `#FFFFFF` for large canvas surfaces.

### Surface & Neutrals (Light Mode Default)
- **Canvas Background:** `#F9FAFB` (Alabaster Off-White — reduces eye strain during long reads)
- **Elevated Surface (Cards/Panels):** `#FFFFFF` (Pure White, strictly paired with a `1px solid #E5E7EB` border)
- **Subtle Surface (Code blocks/Table headers):** `#F3F4F6` (Cool Mist)
- **Primary Text:** `#111827` (Obsidian Ink — high contrast, softer than pure black)
- **Secondary Text (Labels/Captions):** `#4B5563` (Graphite)
- **Hairline Borders & Dividers:** `#E5E7EB` (Neutral Border)

### Surface & Neutrals (Dark Mode)
- **Canvas Background:** `#0B0E14` (Deep Observatory Navy-Black)
- **Elevated Surface:** `#131722` (Slate Panel, paired with `1px solid #1F2937` border)
- **Primary Text:** `#F3F4F6` (Crisp Off-White)
- **Secondary Text:** `#9CA3AF` (Muted Silver)
- **Hairline Borders:** `#1F2937` (Subtle Gridline)

### Brand Accents & Semantic Status
- **Primary Accent (Interactive / Focus / Links):** `#1D4ED8` (International Research Cobalt) | Dark mode: `#3B82F6`
- **Secondary Accent (Highlights / Active States / Badges):** `#0D9488` (Instrument Teal) | Dark mode: `#14B8A6`
- **Semantic Status:**
  - *Validated / Converged / Pass:* `#059669` (Emerald)
  - *Warning / Outlier / Pending:* `#D97706` (Amber)
  - *Error / Diverged / Fail:* `#DC2626` (Crimson)
- **Data Visualization Palette (Colorblind-Safe):** `#1D4ED8` (Cobalt), `#0D9488` (Teal), `#D97706` (Amber), `#7C3AED` (Violet), `#E11D48` (Rose).

---

## 3. Typography
- **UI & Headings:** `Inter` or `Plus Jakarta Sans` — clean, geometric sans-serif.
  - Page Titles: `24px` (1.5rem), Semi-Bold (`600`), tight tracking (`-0.02em`).
  - Section Headers: `16px` (1rem), Medium (`500`).
  - Metadata Overlines: `11px`, Uppercase, tracking `+0.08em`, `#4B5563`.
- **Data, Metrics, Code & Axes:** `JetBrains Mono` or `IBM Plex Mono`.
  - **Mandatory Rule:** Every number in a table, KPI card, axis label, or parameter slider MUST use `font-variant-numeric: tabular-nums;` so digits never jitter horizontally during live updates.

---

## 4. UI Components & Geometry
- **Border Radius:** Keep corners crisp and architectural.
  - Containers/Cards: `6px`
  - Buttons/Inputs: `4px`
  - Badges/Tags: `2px` (rectangular pills feel more technical than rounded `9999px` pills).
- **Buttons:**
  - *Primary:* Solid Cobalt (`#1D4ED8`), white text, `0px` shadow.
  - *Secondary:* Transparent background, `1px solid #D1D5DB` border, `#111827` text.
- **Data Tables:** Left-align text, right-align numbers. Use horizontal rules (`1px solid #E5E7EB`) only; omit vertical cell borders.

---

## 5. Signature UI Object: The "Vernier" Scrollbar & Progress Rail
To establish a unified brand identity across every project, replace default browser scrollbars with a minimalist **Vernier Scale Scrollbar** (inspired by precision calipers and oscilloscopes).

### Visual Behavior
- Ultra-thin track (`6px` wide) flush against the viewport edge.
- **Thumb:** A crisp `2px` bar in `#9CA3AF` that expands to `4px` wide and shifts to **Primary Cobalt (`#1D4ED8`)** on hover or active drag.
- **Top Progress Hairline:** For long-form research pages or multi-step pipelines, pair the scrollbar with a fixed `2px` progress bar pinned to the top edge of the viewport (`z-index: 50`) in `#1D4ED8`.

### CSS Implementation

    /* Signature Minimalist Caliper Scrollbar */
    ::-webkit-scrollbar {
      width: 6px;
      height: 6px;
    }

    ::-webkit-scrollbar-track {
      background: transparent;
    }

    ::-webkit-scrollbar-thumb {
      background-color: rgba(156, 163, 175, 0.4);
      border-radius: 0px;
      border-right: 2px solid transparent;
      background-clip: content-box;
      transition: background-color 0.2s ease, border-right 0.15s ease;
    }

    ::-webkit-scrollbar-thumb:hover,
    ::-webkit-scrollbar-thumb:active {
      background-color: #1D4ED8;
      border-right: 0px solid transparent;
    }

    /* Firefox Support */
    * {
      scrollbar-width: thin;
      scrollbar-color: rgba(156, 163, 175, 0.4) transparent;
    }

---

## 6. Signature Header & Footer Standard
Every application must implement this exact framing so a suite of projects feels cohesive to recruiters and academic reviewers:
1. **Top Utility Bar (`48px` height):**
   - Left: `[Project Acronym]` in bold monospace + `v1.0` badge + `Title of Research / Tool`.
   - Right: Subtle links for `[Paper / Docs]`, `[GitHub]`, and `[Author Name]`.
2. **Reproducibility Footer:**
   - A muted `12px` monospace line at the bottom noting dataset version, model/build hash, or citation link.

---

## 7. UX Architecture & Interaction Rules (Research & Evaluation Flows)

### A. The "Zero-Friction Evaluation" Rule (For Recruiters & Professors)
Visitors reviewing a portfolio or paper demo rarely have sample datasets or API keys ready.
- **Instant Live State:** Never greet the user with an empty screen, a login wall, or a blank upload dropzone. Load a pre-computed, realistic baseline example immediately on page load so interactive charts and outputs are visible within 1 second.
- **1-Click Presets:** Provide `2–3` curated preset buttons above input panels (e.g., `[Preset A: Normal Baseline]`, `[Preset B: Edge Case / Outlier]`, `[Preset C: High Noise]`) so evaluators can test meaningful scenarios in one click.

### B. Progressive Disclosure (Abstract -> Interactive -> Raw)
Structure the vertical flow like an academic paper paired with a workbench:
1. **The Hypothesis / Summary Strip (Top):** A concise 1–2 sentence plain-English explanation of what the system does and what the primary output represents.
2. **The Interactive Workbench (Middle):** Split-pane layout (`30%` left control sidebar for parameters/inputs, `70%` right canvas for live visualizations and primary metrics).
3. **Methodology, Assumptions & Raw Data (Bottom / Collapsible):** Keep mathematical formulations, model hyperparameters, and raw JSON/CSV tables tucked cleanly into expandable `<details>` accordions or secondary tabs below the main workspace so they don't overwhelm first-time viewers.

### C. Parameter & Control Ergonomics
- **Paired Inputs:** Every range slider for a continuous variable (e.g., learning rate, threshold, temperature) MUST have a synchronized, editable monospace number input box right next to it for exact keyboard entry.
- **Sensible Bounds & Defaults:** Clearly display default values and include a `[Reset to Default]` ghost button on every parameter group.
- **Debounced Execution:** If changing a slider triggers heavy computation, debounce execution (`250ms–300ms`) or show a subtle Cobalt progress indicator rather than freezing the UI thread.

### D. Scientific Transparency, States & Error Handling
- **No Unexplained Magic Numbers:** Every key output metric must include a hover tooltip or info popover (`[?]`) explaining its unit, formula, or interpretation range.
- **Skeleton Loaders over Spinners:** During inference or data fetching, render structural skeleton placeholders matching the exact dimensions of the incoming chart or table to prevent layout shift (CLS).
- **Actionable Error States:** Never display raw stack traces or generic `"Something went wrong"` banners. State *what* failed, *why* it likely failed (e.g., `"Input matrix must be square (received 4x5)"`), and offer a 1-click `[Load Valid Example]` recovery button.
- **1-Click Reproducibility & Export:** Every generated chart or result table should provide unobtrusive top-right utility icons for `[Copy BibTeX / Citation]`, `[Export CSV/JSON]`, and `[Copy Shareable Parameter URL]`.

### E. Keyboard & Accessibility Standards
- **Keyboard Navigation:** Support `Cmd/Ctrl + Enter` to trigger primary execution/simulation runs, and `Esc` to close modals or reset active selections.
- **Focus Rings:** Never remove `outline` without replacing it with a crisp `2px` Cobalt focus ring (`outline: 2px solid #1D4ED8; outline-offset: 2px;`) for keyboard users.
- **Color Independence:** Never convey status or chart series differences by color alone—pair semantic colors with distinct icons (`✓`, `!`, `×`) and line styles (solid, dashed, dotted).