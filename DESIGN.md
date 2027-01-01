# Design System: Plasma

Semantic design system for the Plasma site, README hero and logo lockup.
Synthesised from the Google Stitch taste-design / design-md skills
(installed 2027-01-01, pinned commit in the workspace STITCH-SKILLS.md)
and applied to a developer tool whose whole pitch is a ~1 MB binary:
the page must practise what the binary preaches.

## 1. Visual Theme & Atmosphere

A printed datasheet that happens to be interactive. Warm paper, ink-black
rules, one signal red, monospace only where data lives. Density is
"Daily App Balanced" (5/10) in the hero and "Cockpit Dense" (8/10) in
tables and terminal frames; variance is "Offset Asymmetric" (7/10) —
left-aligned hero, offset feature index, no centred anything; motion is
"Fluid CSS" (5/10) — spring-feel reveals, a blinking cursor, chaptered
video, never decoration for its own sake. The atmosphere is a man page
typeset by someone who cares: PLASMA(1), figure numbers, spec strips,
an honesty box. Anti-AI-slop is the brand: if it looks generated, it is
wrong, because the product's claim is measured reality.

## 2. Color Palette & Roles

- **Datasheet Paper** (#F4F1EA) — primary background surface, warm off-white
- **Terminal Ink** (#111110) — primary text, masthead, terminal frames; never pure black
- **Signal Red** (#C8102E) — the single accent: chapter numbers, key hints,
  the one underline, denied states, focus rings. Saturation is deliberate;
  it appears in small doses only
- **Pencil Grey** (#55524A) — secondary text, captions, metadata (AA on paper)
- **Rule Tan** (#CFC9B8) — hairline dividers inside tables and index rows
- **Terminal Paper** (#EDE9DF) — text on ink surfaces

Maximum one accent. No gradients anywhere — including the logo mark,
which is flat ink with a red orb in every rendition (site header,
favicons, OG card, README hero: one mark everywhere). No glass, no
glow shadows, no purple/blue AI palette.

## 3. Typography Rules

- **Display/Body:** Space Grotesk (400/500/700, self-hosted subset woff2,
  ~10 KB per weight, OFL) — track-tight headlines, hierarchy by weight and
  size, body 17px/1.6, max 62ch. Headlines are sentence case, not screaming
  mono caps; the datasheet voice comes from labels, not from shouting
- **Mono:** system mono stack (SF Mono / Cascadia / Menlo / Consolas) —
  code, install commands, spec numbers, table data, key hints, masthead.
  Numbers always tabular
- **Banned:** Inter, generic serifs, monospace body copy (the v1 site's
  main readability failure), gradient text, "LABEL // YEAR" formatting

## 4. Component Stylings

* **Buttons:** square corners, 2px ink border, grotesk 700 uppercase labels.
  One primary (ink fill) per view; hover inverts or goes signal red;
  active presses translateY(1px). No outer glow, no pill shapes
* **Cards:** banned as a default. Features are editorial index rows
  (border-top hairline, big grotesk title, mono key chip, offset column).
  Elevation only for the terminal frame: flat ink block, hard offset
  shadow (10px, 16% ink) like a pasted figure in a printed manual
* **Install bar:** ink block, mono command scrolls horizontally on mobile
  (never break-all), paper COPY button that flips red "Copied"
* **Tabs:** bordered strip, selected tab ink-filled with red under-rule;
  proper tablist semantics (aria-controls, roving tabindex, arrow/Home/
  End keys). Every code panel carries its own Copy button that reports
  failure honestly instead of faking success
* **Tables:** mono numerals, hairline rows, 3px ink header rule; size
  comparison gets proportional data bars, not icons
* **Terminal figure:** real recording only (preview.mp4 chapters from the
  CI PTY cast), chapter bar in paper/red burned into the video, FIG.
  caption stating exactly what was recorded and what the video/GIF weigh

## 5. Layout Principles

Asymmetric split hero (5fr text / 7fr terminal), max-width 1280px,
CSS grid, no flexbox percentage math. Spec strip is four measured numbers
with mono labels — never repeat the hero number. Sections carry man-page
headings (numbered, letterspaced, hairline rule, italic-grey gloss).
Mobile (<900px): single column, masthead collapses to one line (middle
spec hidden; under 640px the github.com/ host hides too), install
command scrolls with a fade cue, spec strip 2×2, feature-row key chips
pin beside their titles, tabs become a single scrollable row, and the
comparison table reflows to labelled two-column rows (Plasma /
lazydocker) instead of scrolling sideways. Touch targets ≥44px, no
horizontal page scroll.
Full-height hero is banned; content pulls the reader down.

Conversion: the hero's one primary button is Star on GitHub (the
install bar above it already carries the curl action); a closing star
strip follows the Honesty box so "read before you star" has somewhere
to land.

## 6. Motion & Interaction

Transform/opacity only. Scroll reveals run 420ms with a spring-feel
cubic-bezier(0.22, 1, 0.36, 1); feature-index rows stagger 60ms. The
keyboard simulation has a perpetual blinking cursor and instant
selection moves (terminals don't ease); denied state shakes once.
Preview video autoplays muted/looped with poster, pauses off-screen,
has a chapter/pause bar (click a chapter to inspect that screen), and
respects prefers-reduced-motion (poster + controls instead). Chapter
transitions crossfade 0.35s; terminal content itself never eases.
The asciinema player for FIG. 02 (248 KB vendor JS/CSS) lazy-loads via
IntersectionObserver only when scrolled near — the masthead weight
claim (HTML + fonts + 0 trackers) stays honest under DevTools. Copy button, tabs and simulation all give immediate
visible feedback. No scroll arrows, no "scroll to explore".

## 7. Anti-Patterns (Banned)

- No gradients, glassmorphism, neon glow, purple/blue AI palette
- No generic 3-equal-card feature rows, no icon-in-rounded-square tiles
- No Inter, no mono body text, no pure black, no emoji as UI
- No fabricated metrics or fake UI: every number measured and sourced,
  the simulation is labelled a simulation, terminal footage is the real
  binary against a real daemon
- No AI copywriting clichés ("elevate", "seamless", "unleash", "next-gen")
- No centred hero, no overlapping text/image, no stock imagery
- No webfont CDNs or trackers — self-hosted subset fonts only, page
  weight printed in the masthead like a datasheet
