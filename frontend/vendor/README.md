# Component sources

These components are integrated into FlowNotes. Their upstream license notices are kept next to each source.

- [Motion Primitives — AnimatedGroup](https://github.com/ibelick/motion-primitives/tree/120f64f6ca60348e251f929e9c81f11ccbe45eda)
- [React Bits — CountUp](https://github.com/DavidHDev/react-bits/tree/c58b18c20c0ef0e22a22b01fec3ae2ff59f5d5e3)
- [Magic UI — BorderBeam](https://github.com/magicuidesign/magicui/tree/56da040f33c58a697d7c39bff9ea1d5eb50646d3), adapted to the application's CSS without Tailwind utility classes.

Rebuild the local asset with `npm ci` and `npm run build` in `frontend/`. FlowNotes serves the built asset locally and does not need Node at runtime.
