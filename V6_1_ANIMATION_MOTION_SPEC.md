# V6.1 Animation and Motion Spec

The Atlas motion system was audited and left unchanged: route reveal is 30 × 26ms; camera fit 900ms; focus 1100ms; camera-step animation 700ms with 690ms cadence; sheet settling uses the existing 380 stiffness, 0.86 damping, 0.3 rubber band and 0.12s projected velocity. The dashboard retains its existing 120/140ms button transitions, 180ms camera easing, and reduced-motion handling.

GPS progress uses the existing screen content flow and state text; it does not add a competing animation framework. The changed build was installed and visually inspected on Pixel; no frame-time profiler run was performed.
