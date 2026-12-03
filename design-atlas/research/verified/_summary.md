# Design atlas — research summary

Every row of `sources.tsv` (738) was opened with Playwright (1440×900, retries with longer waits and a stealthier browser profile, curl fallback) and recorded in `verified/<category>.jsonl`. `_extra.jsonl` has 53 more resources found while reading, and each one was actually opened. Each record has English fields plus `what_ru` / `steal_ru` in Russian. Screenshots: 646 files, ~20 MB, in `shots/`.

- **ok** — the page loaded and was read.
- **partial** — the page loaded only in part, or the URL redirected to a generic page. Details are in `status`.
- **failed** — the page could not be read. The reason is in `status`: Cloudflare/Vercel/Akamai bot checks, a host this environment can't reach, a domain for sale or parked, or a 404.

Where a URL had moved, the new address was found by web search, opened, and recorded in `url` (for example Junk Charts, Alberto Cairo, the Vignelli Canon, Presentation Zen, the Tufte PowerPoint essay, and the TED slide guide).

## Counts per category

| Category | Rows | ok | partial | failed |
|---|---:|---:|---:|---:|
| 3d | 73 | 60 | 5 | 8 |
| _extra | 53 | 52 | 1 | 0 |
| color | 40 | 35 | 2 | 3 |
| creative-coding | 58 | 47 | 5 | 6 |
| dataviz | 62 | 50 | 1 | 11 |
| illustration | 28 | 22 | 0 | 6 |
| inspiration | 93 | 72 | 2 | 19 |
| motion-app | 29 | 25 | 1 | 3 |
| motion-principles | 29 | 27 | 0 | 2 |
| photo | 18 | 11 | 1 | 6 |
| presentation | 41 | 33 | 5 | 3 |
| studio | 74 | 53 | 8 | 13 |
| thinking | 57 | 44 | 6 | 7 |
| type | 53 | 49 | 1 | 3 |
| video-code | 11 | 11 | 0 | 0 |
| web-animation | 72 | 70 | 0 | 2 |
| **Total (sources.tsv, без _extra)** | **738** | **609** | **37** | **92** |

Most failures come from big news and stock sites (NYT, Bloomberg, FT, Economist, Unsplash, Pexels, Pixabay, LoC) and from Awwwards and CSS Design Awards, which this environment's network cannot reach. They are worth checking by hand in a normal browser.

## 30 most inspiring finds

1. **Bartosz Ciechanowski — Moon** (ciechanow.ski): the benchmark for explanatory visuals. One 3D model gains one variable per step.
2. **Paper Shaders** (shaders.paper.design): fluted glass, liquid metal, halftone and grain gradients. These are the current premium textures, available as React components.
3. **ColorFlow mesh gradients** (colorflow.ls.graphics): free mesh gradients blended in OKLab, with grain and chromatic aberration, exportable to video. They avoid the "AI gradient" look.
4. **Giorgia Lupi — Data Humanism** (giorgialupi.com/philosophy): a manifesto for hand-made, human data visuals.
5. **Rauno — Invisible Details of Interaction Design** (rauno.me): the rules behind motion that feels right, such as spatial origin, frequency versus novelty, and interruptibility.
6. **Emil Kowalski — Great Animations**: test every animation by interrupting it; use clip-path reveals instead of fades.
7. **Material 3 Expressive motion**: springs instead of easing curves, with separate spatial and effects springs.
8. **The Vignelli Canon** (free RIT PDF): one or two typefaces, a strict grid and a single red accent. A complete rulebook in one booklet.
9. **Stripe Press** (stripe.press): books shown as 3D objects in painted landscapes. A model for presenting a product as an artefact.
10. **Studio Dumbar/DEPT**: identity systems designed for motion and sound, with oversized numerals.
11. **Kurzgesagt**: research-first scripts plus flat vector art with inner gradients and glow.
12. **The SPA Studios — Klaus**: 2D drawings lit to look volumetric. A recipe for premium 2D motion.
13. **Maxime Heckel — Shades of Halftone / Shading Motion**: halftone and motion-trail shaders for stylised motion.
14. **Codrops — What the Rain Saw** (Dec 2026): a live, painterly Three.js scene built around one frozen second.
15. **Spline — Hasselblad 500 EL**: a clickable exploded-view product model, with the full process documented.
16. **Gapminder Tools**: Rosling's animated bubbles. Animating data over time and narrating it live still works best.
17. **The Pudding — The Afterlife of Pi**: an abstract subject turned into a character; strong editorial type.
18. **Parametric Press — Your Personal Carbon History**: data personalised to the viewer's birth year as an opener.
19. **RAWGraphs**: unusual charts (bump, alluvial, beeswarm) exported as editable SVG for designers.
20. **Harmonizer / OKLCH picker (Evil Martians)**: OKLCH palettes with equal contrast across hues.
21. **Radix Colors**: 12-step scales mapped to UI roles. The tinted greys make decks warmer.
22. **Laws of UX**: each principle is one geometric emblem plus one line, a ready format for "principles" slides.
23. **rawpixel / Getty / Public Domain Review**: public-domain engravings and old masters as a human alternative to AI imagery.
24. **Turtletoy / Generative Hut / inconvergent**: plotter-style line art and differential growth. Feels hand-made.
25. **eBoy — Synthetica** (2026): a dense satirical pixel panorama of tech culture, good for a trends-talk opener.
26. **Typewolf cheatsheet + Kovodstvo + Glavred**: proper punctuation and editing in both English and Russian.
27. **type.today / Brownfox / Contrast Foundry / ParaType**: the strongest sources of Cyrillic typefaces.
28. **Sequoia business plan + Airbnb 2009 teardown + YC "better pitch deck"**: the canonical pitch skeleton plus legibility rules.
29. **Frame Set / Colors of Motion**: sentence search over film frames, and film colour barcodes for cinematic palettes.
30. **Cosmos (with the "Hide AI" filter) and Are.na**: reference-gathering tools that keep AI images out of moodboards.
