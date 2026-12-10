# Landing page design brief

Self-authored under explicit creative delegation ("change anything if you feel
it better"). Built only from images already in `frontend/src/assets`.

## Intent

- **Vibe:** field documentary, night watch, calm authority. References: a
  nature documentary's night-vision sequence, a ranger's field notebook.
- **Range:** editorial and photographic, not premium-minimal SaaS. No
  cartoon art.
- **Structure:** distinct scenes, not one continuous camera flight. Each
  scene behaves differently.
- **Assets:** `tiger.webp` (hero and close), `poachers.webp` (tension),
  `trespasser-bg.webp` (the detection lens). Images with baked text or
  watermarks are cropped or left out.
- **Next step for the visitor:** one action, labelled **Enter Sentinel**
  everywhere.
- **What they should believe by the end:** Sentinel sees and hears what
  rangers cannot, and says where to go.

## Journey and feeling curve

| Scene | Beat | Feeling, and what causes it | Device |
| --- | --- | --- | --- |
| Hero | Recognition | Awe. A tiger in layered depth; foreground leaves pass faster than the headline, which sits between planes | Layered parallax with pointer depth |
| Aperture | Tension | Unease. A narrow slit opens onto an armed man in the forest while two short lines land | Clip-path reveal |
| Lens | Turn (**peak**) | Revelation, then control. The scene is dark; the visitor's cursor is Sentinel's eye and lights up detections. At the end the eye floods the whole frame | Pinned pointer lens (signature move) |
| Fusion | Substance | Confidence. Camera and microphone traces draw in and meet at one verdict | SVG path drawing |
| Pipeline | Range | Momentum. Four capabilities travel sideways past the reader | Pinned horizontal pan |
| Proof | Trust | Honesty. Live counts from this reserve, or a plain "quiet so far" | Count-up on real data only |
| Close | Commitment | Resolve. The camera closes on the tiger's eyes and holds on one button | Pinned zoom that holds |

**Peak:** "You move your mouse over a pitch-black forest and the poachers light
up in boxes, then the whole scene switches to Sentinel's view." It gets the
largest scroll span (260vh).

**Tell-someone sentence:** It's the site where you shine the AI's eye across
a dark forest and find the poachers yourself.

**Signature move:** the detection lens. It is a circle that follows the
pointer, clipping a second "Sentinel view" layer (bright, high-contrast,
labelled boxes) over the dark scene. On touch it follows the scroll along a
path instead.

## Rules held

- No scroll cue, no section counters, no em dashes in visible text, no
  gradient text or neon glow, no invented statistics (proof numbers come from
  `/api/stats` and `/api/analytics`; the lens boxes are labelled as an
  illustrative scene).
- Alignment varies by scene: lead, trail, lead, split, centre, lead, centre.
- Motion uses `transform`, `opacity` and `clip-path` only.
- `prefers-reduced-motion`: every scene renders its finished composition with
  no scroll-linked movement; the lens stays parked over the figures.
- Phones: the pan becomes a vertical stack and the lens follows the scroll.
