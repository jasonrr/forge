# Keep Web Home clear of the status bar and float Track controls
> Superseded in part (2027-01-01): [Mobile and Peek activity](2027-01-01-mobile-peek-activity.md) removes Overview from narrow navigation and puts activity in the Working row. The wide sidebar stays.

## Problem

On iPad the first line can sit under the system blur. On narrow tracks the status disclosure reserves two lines even when closed. Opaque controls interrupt the conversation and a model label inside the field crowds the input.

## Chosen approach

Jason approved the [phone layout](2026-12-29-track-glass-mockup/phone.html) and [tablet header spacing](2026-12-29-track-glass-mockup/tablet.html). Apply the device's top inset once across Web Home, including the rail and Settings, at every width. Preserve side and bottom clearance and keyboard handling. Zero inset keeps normal spacing.

Center the mark, status, shortened detail and disclosure together on one line. Keep an accessible tap target. Expand the detail below using the available width. Keep progress and Needs you reachable.

Float the Track input and bottom tabs over scrolling content with Home's tinted glass, clear gaps and no backing panel. Center the existing muted 11px model and context line below the whole input, above navigation. Blur behind the label for readability. Keep the last message, questions and actions scrollable clear of the controls. Follow the Dec 23 Home glass and Dec 28 compact Track decisions and the Home lessons on inset emulation, focus rings and narrow Peek.

## Cut and why

Keep current labels, icons, navigation order and wide Overview. The mockups illustrate placement and treatment. No device-specific offsets or extra menu.

## Open questions

None.

## Deviations

- T1 commit 5cbb4239 — deviation: none — not fixed: none
- T2 commit a560cf52 — deviation: none — not fixed: none
