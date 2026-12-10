# Design: Spotter

The world is inherited from the author's workout tracking app (`docs/Workout tracking app design/`), with one change: titles in a regal serif.

## Mood
Late-evening gym, dark and calm; colour arrives as soft light at the top of main pages, never as decoration on controls.

## Colour (dark)
- Ground `#0e1519`, raised ground `#131b20`, card `#18232b`, line `rgba(241,239,235,.10)`.
- Text `#f1efeb`, strong `#faf8f5`, muted `rgba(241,239,235,.62)`.
- Gold `#e5b986` (current, today, primary figures), green `#8aa882` (done, clean), red `#c2564b` (fault, missed), blue `#2478b8` (info, right arm in charts), plum `#c49ad0` (left arm in charts).
- Header light: three radial gradients of `#2478b8`, `#c2564b`, `#e5b986` fading into the ground; positions rotated per main page. Sub-pages are flat.

## Colour (light)
- Ground `#f4f1ec`, card `#fbfaf7`, line `rgba(14,21,25,.12)`, text `#0e1519`, muted `rgba(14,21,25,.62)`.
- Gold darkens to `#9a6a2f` for text use; green `#4e7146`; red `#a8423a`; header light at lower opacity.

## Type
- Titles: **Cormorant Garamond** 600/700 (OFL). Large, tight tracking (-0.01em), never with a label above or below.
- Body: **Archivo** 400/500/600.
- Labels, figures, data: **Martian Mono** 400/500, uppercase labels tracked +0.12em at 11px.

## Shape
- Main cards: corners 4px / 14px asymmetric (`border-radius: 4px 14px 4px 14px`).
- Rows, chips, dots: 3px. Primary buttons: full pill, cream on dark (ink on light).

## Motion
- 150–220 ms ease-out state changes. One authored moment: the rep counter tick and the cue flash in the live session.

## Components
- Week strip (done/today/missed/future), set rows (mono figures), chips, pill buttons, fusion strip (four inputs → decisions), rep feed rows with R/L marks.
