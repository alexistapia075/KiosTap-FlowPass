# V67 — Operator dark theme

Fixes modal dialogs and the detached mobile cart, including quantity controls and service selection. Mesas and Inventario now restore the existing operator theme preference. The preference applies before paint, propagates across tabs, and remains usable in memory when storage is denied. Screen-only overrides preserve layout and printed QR posters.

Validation: 18 navigation/operator/readiness pytest checks passed; 5 offline runtime regressions passed; theme preference Node checks passed (saved values, invalid values, storage events, clearing preference, aria-pressed, denied storage). CSS cascade checked against the complete stylesheets for 11 modal, cart, tables and inventory surfaces. JavaScript syntax and git diff checks passed.

Limitation: Chromium could not launch in the execution sandbox; a visual authenticated browser walkthrough remains unverified. FlowPass and the separate offline shell are outside this theme patch.
