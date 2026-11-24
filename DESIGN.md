---
name: Data Product Delivery
description: argenx weekly executive dashboard for data product delivery, dark Vast Blue world with icon-coded domain health and stage-coded products
colors:
  bg: "#001a22"
  panel: "#002834"
  panel-2: "#06323f"
  panel-3: "#0b3c4a"
  line: "#134451"
  line-strong: "#22596a"
  ink: "#f2fafc"
  ink-2: "#c5dbe2"
  ink-3: "#93b2bc"
  on-light: "#001a22"
  clear: "#d2f1fa"
  link: "#74cbe5"
  confidence: "#18687f"
  data-1: "#74cbe5"
  data-2: "#2397b8"
  track: "#0b3c4a"
  sig-red: "#e55e5e"
  sig-orange: "#ff7b24"
  sig-yellow: "#ffe224"
  sig-green: "#76cb5f"
  sig-grey: "#9fa5ad"
typography:
  display:
    fontFamily: "Instrument Sans, Arial, Helvetica, sans-serif"
    fontSize: "48px"
    fontWeight: 700
    lineHeight: 1
  figure:
    fontFamily: "Instrument Sans, Arial, Helvetica, sans-serif"
    fontSize: "32px"
    fontWeight: 600
    lineHeight: 1.05
  title:
    fontFamily: "Instrument Sans, Arial, Helvetica, sans-serif"
    fontSize: "28px"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  heading:
    fontFamily: "Instrument Sans, Arial, Helvetica, sans-serif"
    fontSize: "20px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  lead:
    fontFamily: "Instrument Sans, Arial, Helvetica, sans-serif"
    fontSize: "17px"
    fontWeight: 600
    lineHeight: 1.5
  body:
    fontFamily: "Instrument Sans, Arial, Helvetica, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "\"kern\", \"liga\", \"calt\""
  small:
    fontFamily: "Instrument Sans, Arial, Helvetica, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.45
  accent:
    fontFamily: "Inria Serif, Georgia, serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  swatch: "3px"
  tag: "6px"
  control: "10px"
  panel: "16px"
  pill: "999px"
spacing:
  hairline: "1px"
  tight: "8px"
  row: "12px"
  panel: "24px"
  section: "24px"
  gutter: "24px"
  gutter-wide: "40px"
components:
  panel:
    backgroundColor: "{colors.panel}"
    rounded: "{rounded.panel}"
    padding: "24px"
  nav-tab:
    textColor: "{colors.ink-3}"
    typography: "{typography.body}"
    rounded: "{rounded.pill}"
    padding: "6px 16px"
  nav-tab-active:
    backgroundColor: "{colors.panel-3}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "6px 16px"
  segmented-option:
    textColor: "{colors.ink-3}"
    typography: "{typography.small}"
    rounded: "{rounded.pill}"
    padding: "4px 14px"
  segmented-option-active:
    backgroundColor: "{colors.panel-3}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "4px 14px"
  filter-chip:
    textColor: "{colors.ink-3}"
    typography: "{typography.small}"
    rounded: "{rounded.pill}"
    height: "32px"
    padding: "0 12px"
  filter-chip-active:
    backgroundColor: "{colors.panel-3}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    height: "32px"
    padding: "0 12px"
  flag-badge:
    textColor: "{colors.ink-2}"
    typography: "{typography.small}"
    rounded: "{rounded.pill}"
    height: "24px"
    padding: "0 8px"
  source-label:
    textColor: "{colors.ink-3}"
    typography: "{typography.small}"
    rounded: "{rounded.tag}"
    height: "20px"
    padding: "0 6px"
  list-row-active:
    backgroundColor: "{colors.panel-3}"
    rounded: "{rounded.control}"
    padding: "12px"
  preview-card:
    backgroundColor: "{colors.panel-2}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
    padding: "20px"
    width: "300px"
  detail-box:
    backgroundColor: "{colors.panel-2}"
    rounded: "{rounded.control}"
    padding: "14px 16px"
---

# Design System: Data Product Delivery

## Overview

**Creative North Star: "The Quiet Control Room"**

A dark, still room in Vast Blue where the only things that light up are the things that need a leader's attention. The dashboard is read projected, by several executives at once, so the system is built for distance: one strict seven-step type scale, large rings and figures, generous 24px panel padding, and colour that is either brand blue (progress, place, data) or a reserved health signal (red, orange, yellow, green, grey). Everything else is tonal neutral. The craft bar is the category-standard dashboard executed at the level of Linear, the Vercel dashboard and Apple Health's summary; no novelty worlds.

The picture comes first: progress rings for the quarter and each domain, a hive where every product is a hexagon filled to its stage, then figures one hover or one click away. Depth is tonal, not cast: the ground, panels and raised states are four steps of the same blue, separated by one-step-lighter hairlines. Only things that float above the page (the product preview, the chart tooltip) carry a shadow.

Motion explains and then stops. Rings draw and figures count once on load, hive cells lift on hover or focus, the tab glare sweeps once on view change, and all of it is off under reduced motion. Print swaps the whole palette to light through the same variables.

**Key Characteristics:**
- Vast Blue tonal neutrals; Clear Blue marks place and focus; brand tonal blues carry data.
- Reserved health colours for domain verdicts and flags, always paired with an icon and a word; products show their lifecycle stage on a green ramp.
- Instrument Sans for everything; Inria Serif italic for exactly one word, in the product title.
- Sentence case throughout; no all-caps.
- Panels with 16px corners and hairline borders; related figures share one panel split by 1px rules.
- Signature interaction: a hive cell lifts and previews, linked to the Needs attention list.

## Colors

A cold, low-chroma Vast Blue ground with one pale accent for place, two data blues, and a saturated health scale that is the only warm colour on screen.

### Primary
- **Clear Blue** (`clear`): where you are. Focus outline (2px, offset 2px), the hive cell focus ring, caret and form accent colour, the current sort arrow, the serif title word, and the hover colour for figure and name links. Never a panel fill.
- **Confidence Blue** (`confidence`): text selection background; becomes the link colour in print.

### Secondary
- **Data Blue** (`data-1`): certified progress. Solid ring arcs, certified bars, the matching legend swatch, completed gate steps.
- **Deep Data Blue** (`data-2`): forecast. Always used faint (45 to 50% opacity) on top of certified, so planned never reads as done.
- **Link Blue** (`link`): inline text links, underlined at 45% of the text colour with a 3px offset, full colour on hover. It shares its hex with Data Blue (see Do's and Don'ts).

### Tertiary
- **Off Track Red** (`sig-red`): off track and overdue; also the shortfall to target on rings (thin arc) and bars (dashed outline), and "days late" notes.
- **Activated Orange** (`sig-orange`): at risk (slipping, unused).
- **Signal Yellow** (`sig-yellow`): attention (no DPO, not updated, pending URN).
- **On Track Green** (`sig-green`): on track and an on-track verdict.
- **Retired Grey** (`sig-grey`): retired or cancelled products.

### Neutral
- **Abyss Ground** (`bg`): page ground, sticky header, the segmented control trough, the "+N more" cell fill.
- **Vast Blue** (`panel`): every panel surface.
- **Raised Blue** (`panel-2`): row hover, floating preview and tooltip, the hive cell base, detail boxes.
- **Selected Blue** (`panel-3`): current tab, active segment or filter, lit list row. `track` holds the same value for empty progress tracks.
- **Hairline** (`line`): panel borders, table rules, the 1px gaps of ruled strips.
- **Strong Hairline** (`line-strong`): borders on chips, tags, floating cards and the current tab; the ring track at 55%; the scrollbar thumb.
- **Ink** (`ink`, 15:1 on panel): names, figures, headings.
- **Ink Secondary** (`ink-2`, 10:1): body copy, reasons, status words.
- **Ink Muted** (`ink-3`, 6.6:1): labels, metadata, counts, inactive tabs, axes.
- **On Light** (`on-light`): figures printed inside light data bars.

### Named Rules
**The Signal Reserve Rule.** Red, orange, yellow and the signal green mean domain health or a flag and nothing else, and they never appear alone: every use carries its icon and word (trend up, check, warning, stop sign, trend down for health; the registry icon and label for flags). Product cells never take a health colour; they show the stage.

**The Pale Pointer Rule.** Clear Blue shows where you are (focus, current view, hovered figure). It is a line or a text colour, never a surface.

**The Token Mirror Rule.** Colours come from the CSS tokens or their JS mirror for SVG and motion; print overrides the same variables to a light palette, so a hard-coded hex silently breaks print.

## Typography

**Display Font:** Instrument Sans (with Arial, Helvetica)
**Body Font:** Instrument Sans (with Arial, Helvetica)
**Accent Font:** Inria Serif italic (with Georgia), one word only

**Character:** A clean grotesque doing all the work at a few clearly separated sizes, with a single serif italic word as the brand's signature. Both faces are subset to Latin and inlined.

### Hierarchy
- **Display** (700, 48px, 1): the certified-this-quarter figure inside the quarter ring. One per screen.
- **Figure** (600, 32px, 1.05): headline metric values in the speed and adoption strip; proportional digits.
- **Title** (600, 28px, 1.15, -0.01em): page titles and the quarter heading.
- **Heading** (600, 20px, 1.3, -0.01em): panel headings; also the figure inside domain rings.
- **Lead** (600, 17px, 1.5): the product title in the header, preview card names, the quarter verdict, tooltip figures.
- **Body** (400 to 600, 15px, 1.55): copy, table cells, tab labels, hive domain names. Prose blocks cap at 68ch.
- **Small** (400 to 500, 13px, 1.45): labels, metadata, chips, legends, counts, footer, chart axes.

### Named Rules
**The Seven Steps Rule.** Text is 13, 15, 17, 20, 28, 32 or 48px. Nothing in between, including SVG chart labels.

**The One Serif Word Rule.** Inria Serif italic appears once, on "delivery" in the header title, in Clear Blue. Nowhere else.

**The Sentence Case Rule.** All text is sentence case. No all-caps labels, no letter-spaced small caps. One exception: the product's proper name, "Data Product Delivery", is title case (product-owner decision, 2026-10-07).

**The Aligned Numbers Rule.** Tables, axes and counts use tabular numerals; large figures keep proportional digits.

## Layout

A centred column capped at 1440px, with 24px side gutters that widen to 40px from 1024px. Sections stack with 24px gaps under a sticky 64px header (wordmark, divider, title, week and as-of date, tabs pushed right). Panels pad 24px; table cells pad 12px with 24px at the outer edges. The executive overview reads in rows: the Delivery panel first while no product has a gate yet (GitHub extract only); quarter ring beside a ring per domain (four to a row) in one split panel; the hive beside a 380px Needs attention column from 1536px (stacked below that, so the hive has the full width to fit one screen); then Technical readiness when platform files are in the inbox; then the Delivery panel, when there is a GitHub extract and products have gates; then the four-up Speed and adoption strip (two-up from 640px, one-up below); then the quarter chart; and last, Reporting coverage while inputs are incomplete. The domain page follows the same order: its map and attention list, Technical readiness, Speed and adoption, its product table, and Reporting coverage last. Below 1280px the domain page's attention list stacks under the map. The executive overview prints with the domain table in place of the map and without what only scrolls (Needs attention, milestones, speed and adoption, the trend): one A4 landscape page in platform mode, two in gates mode (the quarter summary on page 1, the domain table and the headline numbers on page 2; measured 2026-11-23 with 10 domains, decision pending). Print keeps every text at 13px or more; only the spacing and the domain table's 17px figures (15px) tighten. Page 1 of every print carries the "In development" banner; every later page repeats it in the top margin (`@page @top-center`), so it never overlaps the content.

**The Ruled Strip Rule.** Related figures share one panel and are divided by 1px hairlines (a hairline ground showing through 1px gaps), not split into separate floating cards.

## Elevation & Depth

Tonal layering. Depth is four steps of Vast Blue (ground, panel, raised, selected) plus hairline borders; panels themselves cast nothing. Shadows are reserved for the two things that float over content, both soft and dark-tinted. The active hive cell is redrawn on top at 112% with a Clear Blue outline, which is a highlight rather than elevation.

### Shadow Vocabulary
- **Preview lift** (`box-shadow: 0 24px 48px -16px rgba(0,8,12,0.75)`): the hive product preview card.
- **Tooltip lift** (`box-shadow: 0 16px 32px -12px rgba(0,8,12,0.7)`): the quarter chart hover tooltip.

### Named Rules
**The Flat Panel Rule.** Panels sit flat on the ground with a hairline. Shadow means "this floats over the page and will go away".

## Shapes

Soft, consistent geometry. Panels are 16px; controls, list rows and detail boxes 10px; tabs, chips, toggles and badges are full pills; small source tags are 6px; legend swatches 3px. Borders are always 1px hairlines. Two forms recur. The circle carries progress and status: the quarter and domain progress rings, the stage marks in tables and lists, the signal marks and the gate steps. The pointy-top hexagon is the product on the map (roadmap 1.5, 2026-11-22): the cells of one domain tile into one honeycomb block, so a domain is its block, with no outline of its own.

## Components

### Navigation
- **Style:** three pill tabs, Executive, Domains, Products (roadmap 1.2, user decision 2026-11-23), on the right of the sticky header, built on the vendored react-bits GlareHover. Their pages are headed "Executive summary", "Domain deep dive" (the chooser's heading, and a visible eyebrow link above a domain's name) and "Product detail" (an eyebrow above the list or product heading). Short labels keep the header one 61px row from 1280px with any domain chip (measured: nav 292px; the stakeholder names would need 467px and wrap) and inside 320px on a phone.
- **States:** inactive is Ink Muted text on no fill, Ink on hover; current is Selected Blue fill, Strong Hairline border, Ink text.
- **Signature:** a Clear Blue glare (32% opacity, -30 degrees) crosses the tab once on hover and once on the newly current tab after a view change (800ms); none under reduced motion.
- **Mobile:** the header wraps; tabs drop to their own line (254px of 275px at 320px wide, no horizontal scroll).
- **Pages without a tab:** Delivery (`#/delivery`) and Dependencies (`#/dependencies`) keep their own addresses, reached from the Domains chooser, a domain's deep dive ("<Domain> delivery", "<Domain> dependencies", which set the domain filter) and the footer; the Domains tab stays current on them. Definitions is a footer link and has no current tab. Opening a domain (status board, hive label, "+N more", domain table) goes to `#/domains/<id>` and never sets the domain filter; `#/domain/<id>` is rewritten to it.

### Chips and badges
- **Flag badge:** pill, 24px (32px medium size), Strong Hairline border, no fill, 14px SVG icon in Ink Muted, Ink Secondary label. One calm style for every flag (product-owner decision, 2026-10-07): colour lives on the signal mark and ring arcs, so flags never out-shout the numbers. Reason in the title tooltip.
- **Sign-off state:** not in the header (product-owner decision, 2026-10-07). The footer states "Draft, not yet signed off" or "Signed off by … on …".
- **Filter chip and segmented toggle:** pills; active is Selected Blue with Ink text, inactive Ink Muted with a hairline that strengthens on hover. The Map / Table toggle sits in an Abyss Ground trough.
- **Source label:** 20px, 6px corners, Strong Hairline border, Ink Muted: marks self-reported and external values.

### Cards / Containers
- **Corner Style:** 16px.
- **Background:** Vast Blue on the Abyss Ground.
- **Shadow Strategy:** none (see Elevation & Depth).
- **Border:** 1px Hairline.
- **Internal Padding:** 24px; headings sit 24px from the top with content following at 8 to 20px.

### Stage mark and health mark
Stage mark in tables, lists and the preview: one quarter of the circle per stage, clockwise from 12 o'clock, on a green ramp that brightens as the product advances. Ideation is a dotted ring, Failed / retired a red double ring. On the hive and its legend the same stage is a fill level (see Hive). Health mark (domains only): a coloured icon with its word (On track, At risk, Off track; Above, Met or Below target for a closed quarter; three states since 2026-11-23, ADR-003 revision). "Ahead of pace" is a detail of On track in tooltips and on the domain page, never a mark of its own. The product signal is no longer drawn; it only ranks Needs attention (ADR-003).

Not yet reported: active, no flag, and the owner has never reviewed the row. A thin (1.1px) Ink Muted outline with no fill, the quietest mark. It replaces a wall of yellow during onboarding and turns green at the first review.

### Progress ring
Track in Strong Hairline at 55%; certified in Data Blue, forecast in Deep Data Blue at 45%, and any shortfall to target as a thinner red arc, separated by small gaps with round caps. Figure and "of N target" sit centred inside. Arcs draw once on load (900ms, staggered 350ms).

### Hive and preview (signature)
One honeycomb block per domain, one pointy-top hexagon per product (roadmap 1.5, decided 2026-11-22 after a 177-render design study). Domains keep a fixed order (areas together). Cells fill column by column, the most advanced stage first, so a block reads left to right like a stacked bar; blocks in one row share a row count, so their widths compare. The layout takes the largest cell that fits the room (`app/src/lib/hive.ts`).

- **Stage as fill level:** a cell fills from the bottom, one level per stage (lifecycle: In design 1/4 to Live full; platform: Dev 1/3, Validation 2/3, Production full), at 35% of the stage colour, with a level line and an outline in the stage colour. Stages with no progress are outlines only: Ideation and Repository dotted, Not on GitHub thin grey, Failed / retired red double. How full a cell is says the stage without colour. Print uses the light palette and darkens the outline and level line (45% of the stage colour on Vast Blue).
- **Names:** inside the cells only when at least 80% of that block's names fit whole at 12px or larger (15, 13 or 12px semibold, up to four lines); then every cell is named and the few that do not fit are cut with an ellipsis. Otherwise the block shows no names, never a mix of named and blank cells. The name is always in the preview card, the Table view and the domain page.
- **Domain label above each block, three lines:** the name (15px semibold, links to the domain page); "N products · M production" (platform) or "M live" (gates) in 13px Ink Secondary; the product types from the spec (roadmap 1.10), "5 source · 2 aggregated · 1 consumer" in 13px Ink Muted, plus "type not in spec: n" when some lack one, wrapped to the block's width. The third line is left out when no product has a type. The counts always cover all products of the domain.
- **Executive cap:** the overview shows at most 12 cells per domain (`EXEC_CAP`). A larger domain shows 11 products in the same stage mix (each stage within one cell of its share; within a stage, flagged products first) and a final dashed "+N more" cell that opens the domain page with the domain filter on it. A note under the map says so. 12 is the largest cap at which 12 full domains with three-line labels fit the first screen at 1366 x 768 with cells of at least 24px (13 overflows); at 1920 x 1080 the same map takes cells up to 52px, and names fit when domains are small. Below 1024px the map keeps small cells and scrolls.
- **Domain page:** the full hive of that domain, cells up to 52px radius (90px wide), named where the 80% rule allows; it grows downwards.
- **Interaction:** every cell is a link with its name and stage in its accessible name, reachable by keyboard (a Clear Blue hexagon focus ring). Hover or focus lifts the cell on a spring (no motion under reduced motion), dims the others to 35%, lights the matching Needs attention row and opens the 300px preview card (Raised Blue, 20px padding, Preview lift shadow): name, domain, stage, the first flag's reason, and at most three facts. The card stays within the viewport below the header. A yellow dot in the top corner marks a product that needs attention (gates mode). The Map / Table toggle keeps the domain table as the accessible equivalent, and the overview prints the table.

### Interaction map (Dependencies, roadmap 1.7)
Which data product reads which, from `snapshot.links` (`app/src/lib/deps.ts`, `components/DependencyMap.tsx`). Data flows left to right, from the product that provides it to the product that reads it.

- **Layout:** one column per layer (a product sits one column right of the deepest product it reads; "Read no other product", "Built on 1 layer", ...), one lane per domain in registry order (Unknown last, "Domain not known"), so a link that leaves its lane crosses a domain. Within a cell, boxes are ordered by name and then two barycentre sweeps, so the same snapshot always draws the same picture. A link that skips a column runs straight through a gap between that column's boxes, never behind a box. Boxes are at least 176px wide; a narrower screen scrolls the map inside its panel, and below 640px the view opens on the table.
- **Node:** a 48px Raised Blue box, a 5px domain tone on its left edge (a muted categorical tone, never a signal hue or stage green; the lane label always names the domain), the hive's stage mark as a fill level (lifecycle in gates mode, platform step in platform mode; "Not in the register" or "No repository found" as a thin grey outline), the name in 13px semibold cut with an ellipsis (full name and id in the title), and "reads n · read by m" in Ink Muted. Products are links to their page; a repository without a register product is a focusable image with the same accessible name.
- **Links:** one per producer and consumer (a read the spec and the register both declare is one link). Same domain: Ink Muted at 60%, 1.5px. Crosses domains: Data Blue, 3.2px, drawn on top, the legend words "Crosses domains" and "Yes" in the table; never orange, which means "At risk" (product-owner decision, 2026-11-23: cross-domain reuse is good news). A domain not known: signal grey, dotted. Each with an arrowhead; the legend draws all three. Every line keeps at least 3:1 against the panel and the lane (same domain 3.2:1, crosses domains 7.8:1, not known 5.0:1 on a lane).
- **Interaction:** hover or focus on a box lights it, its neighbours and its links, and dims the rest to 25% (links to 10%). `?p=<id>` lights one on arrival (from the product page). The Map / Table toggle shows the table (product, reads from, port, crosses domains, declared in; cross-domain rows first), and print shows the table.
- **Domain filter:** the links with an end in the domain; the products at their other ends stay in their own lanes with a dashed outline and "other domain", the domain's lane first. The scope tag says "Domain: HCP, with the products it links to in other domains".
- **Around it:** a four-up strip (connected products, links, cross-domain links with their share, the three most-read products) above, and "Approved access (team level)" below: team grants, approval and not proof of use, "No declared read yet" where no spec of the team declares the read. Links of repositories that are not counted (tooling, template, test) are left out, and a note says how many.

### Lists and tables
- **Needs attention:** rows with an 18px signal mark, bold product name, the first flag's reason and the domain and owner in muted text; hovering or focusing lights the row in Selected Blue and the product's cell on the map (its domain's "+N more" cell when the cap leaves it out). Overflow becomes one "N more" link line, never an inner scroll.
- **Tables:** 15px cells with tabular numerals, Hairline row rules, Raised Blue row hover, small muted sortable headers with a Clear Blue arrow on the sorted column. Names and dates never wrap. Numbers are semibold Ink; their labels muted. The owner column is headed "Owner", is in both modes and is the one column that cannot be sorted (1.3, privacy P4): the declared owner by name or work email (plain text, never a mailto link), else its status word in muted ink ("Default owner (domain head)", "No owner recorded", "Owner not confirmed"). A signal mark in a row shows its name on hover ("On track").
- **Domain rows with a disclosure triangle:** each domain row is led by a 12px filled triangle that rotates 90° when open (`aria-expanded`, `aria-controls`). *Executive Table view:* the domain name at 17px semibold, a second line of signal counts (12px mark, 15px semibold count per signal present), then products, live, in pipeline, certified of target, median G1→G4 and unused as 17px semibold values; every figure links to its products. Rows start closed, open to a compact product table and print closed; it fits the panel from 1280px. *Products page:* the row carries only the domain name and its total in small muted text ("12 products", or "3 of 12 products" when filtered); rows start open and print open. "Expand all / Collapse all" sits above.
- **Scrolling table viewport (Products, domain view):** the table box fills the window below the header and scrolls on both axes; the column header row stays pinned, the signal and product columns stay frozen on the left with an edge shadow once scrolled, and pressing on empty table space and dragging pans sideways (grab cursor, 4px threshold). The browser's own scrollbar is the only scrollbar; no hint line.
- **Product search:** a 48px field above the filters (Strong Hairline border, Clear Blue on focus, search icon, "/" key hint). Matching is order-independent and forgiving (substring, letters in order with gaps, one typo); matched letters in names are highlighted in a 20% Clear Blue wash.
- **Reporting coverage strip:** one ruled strip at the end of the executive overview and of each domain page while any input (gate dates, planned GA dates, owner reviews, owners, usage, first consumers, validation score, NextData, GitHub repository) is below 80% of its base. Each cell: small label, the count in Heading weight as a link to the products missing it, "of N base" muted, and a 4px Data Blue bar on Track. Under every number whose input is incomplete, one muted Small line says so ("Gate dates for 5 of 6 active products") and links to the same list. The strip disappears once inputs are complete; the notes stay.
- **Technical readiness strip:** the Speed and adoption strip's twin, directly above it, shown only when platform files are in the inbox, with the tiles of each source present: median finish-spec score (validation tool), failing in NextData ("of N deployed"), and from GitHub never deployed to production ("of N with a repository"), production deploys per shipping product over 30 days and the deployment failure rate ("of N deployments"). Two to five tiles in one row on wide screens, two per row below; an odd count fills the last slot with panel colour. Source labels say Validation tool, NextData or GitHub, and the note names the sources present.
- **On the platform (product page):** an "Open in NextData" link (Clear Blue, arrow icon) beside the heading goes to the best deployment's NextData page. Two cells. Runtime: state and best environment in Lead, the EDP team and NextData domain and other names muted, a small deployments table with an Open link per row where non-running states are bold Ink (never a signal colour). Finish-spec validation: score in Lead with the run date, the owner status in the repository, and one 6px Data Blue bar per component. Deployments (GitHub), full width below both: the last successful production deploy in Lead (or "Never deployed to production"), the repository and the 30-day counts muted, and an "Open in GitHub" link. A product with only a repository shows the Deployments cell alone. A Facts cell summarises them and scrolls to the section.
- **Platform column:** on the products page when platform data exists: runtime (bold Ink when Failed or Unreachable) over "spec 73%" muted. It sits before the owner column and scrolls with the table.
- **Lifecycle pips:** four 7x3px pills (gates passed to G4) in Ink Secondary over Strong Hairline, plus the status words; no colour meaning, so they never compete with the signal.

## Do's and Don'ts

### Do:
- **Do** pair every health or flag colour with its icon and word, at every size.
- **Do** keep text on the seven steps: 13, 15, 17, 20, 28, 32, 48px.
- **Do** use Clear Blue only for focus, the current view and hovered figures, as a line or text colour.
- **Do** group related figures in one 16px panel divided by 1px hairlines.
- **Do** make every figure a link to the products behind it, with Clear Blue on hover.
- **Do** keep motion to one pass (rings 900ms, bars 600ms, state changes 150 to 250ms on `cubic-bezier(0.16, 1, 0.3, 1)`) and turn it off under reduced motion.
- **Do** take colours from the tokens so print can switch the palette to light.

### Don't:
- **Don't** use the health signal colours for decoration, branding or emphasis.
- **Don't** use all-caps or letter-spaced labels.
- **Don't** use Inria Serif anywhere except the one title word.
- **Don't** cast shadows from panels; only floating previews and tooltips lift.
- **Don't** give lifecycle status a colour; it is pips and words.
- **Don't** show draft state as a watermark or a header chip; it is stated in the footer.
- **Don't** recolour or restyle the argenx wordmark, or imitate the brand icon set, "Strings" or "Infinity Loop" line graphics, which are not in this project.
- **Don't** introduce new data colours for non-data content; the overlap of Link Blue with Data Blue is an open question, not a precedent.
