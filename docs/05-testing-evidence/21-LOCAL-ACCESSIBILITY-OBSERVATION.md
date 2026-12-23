# Local accessibility observation — synthetic queues

On 11 December 2026, a one-off Chromium and axe-core 4.10.3 scan examined the
empty synthetic analyst case queue and reviewer approval queue at a 320 × 800
viewport. It used the application changes through revision
`63e5e862f323af548433f8d70d3965dfa1bb06b6` in an isolated Windows rehearsal
checkout. The checker was installed only in that checkout; npm reported one
package added and nine changed, so this observation is not a clean-lock CI run.
It reported no violations under the selected WCAG 2.x A/AA tags, with seven
`color-contrast` checks incomplete on each page. This is not proof of WCAG
conformance.

For the incomplete default-state navigation text, a follow-up read Chromium's
computed foreground and ancestor background colors. The five sidebar links and
disclosure summary used `rgb(217, 233, 242)` on `rgb(7, 26, 54)`, giving a
calculated contrast ratio of approximately 13.96:1. The disclosure's small text
used `rgb(168, 220, 228)` on the same background, approximately 11.59:1. The
inspected ancestor chains had opacity 1 and no background image. These are color
calculations for the sampled default state, not a visual inspection of hover,
focus, selected states, or other viewports.

The separate focus-outline regression reproduced 1.64:1 on white before the
change and passed a 3:1 threshold for the two queue filters afterward. Six local
keyboard and narrow-screen browser checks passed on the rebuilt synthetic portal.
Their scope is limited to the exercised controls. The selected 3:1 non-text
contrast threshold follows [W3C's explanation of WCAG 2.2 criterion 1.4.11](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html).

Screen-reader use, zoom, other pages and data states, additional contrast pairs,
and independent accessibility review remain open. The local scan reported one
OpenTelemetry deprecation warning; it did not perform an assistive-technology
audit.

A later one-off 200% CSS-zoom simulation at a 640-pixel viewport found that the
analyst case queue required horizontal page scrolling (680 pixels of content);
the reviewer queue passed that check. After constraining the case-filter select,
both queue checks passed: the filters were reachable by Tab and no horizontal
page overflow was detected in the tested empty state. Two regression scenarios
were added to the browser evidence gate. CSS zoom does not reproduce all browser
zoom behavior; testing actual browser zoom, populated states and other pages
remains open.
