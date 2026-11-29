# V6.1 Design System Audit

Audited Android Atlas and the existing HTML dashboard without redesigning either.

- Android keeps Inter, its blue-led Atlas palettes, map-first composition, floating controls, glass surfaces, and PEEK/HALF/FULL sheet architecture.
- Existing sheet interaction constants recorded in the UI audit: 34dp top corners; spring stiffness 380 / damping 0.86; rubber band 0.3; velocity projection 0.12s.
- Existing map route reveal remains 30 frames at 26ms per frame; camera fit/focus timings remain 900ms/1100ms, with 700ms steps and 690ms cadence for camera-step animation.
- Dashboard remains `server/static/index.html`, using its existing tokens, 2:1 wide layout, responsive stacking below 800px, reduced-motion support, and existing short button/camera transitions.
- V6.1 code changes add GPS status and cancel affordances within existing screen rows. No redesign or replacement system was introduced.

This is source-level preservation evidence. The combined-data build was manually inspected on Pixel; no automated pixel-diff comparison was run.
