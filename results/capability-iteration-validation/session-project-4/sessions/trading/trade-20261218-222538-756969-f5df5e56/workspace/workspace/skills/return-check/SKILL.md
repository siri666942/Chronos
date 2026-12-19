---
name: return-check
description: Use when a Session needs to calculate a simple close-to-close return.
---

# Close-to-close return

When useful, calculate `(later_close / earlier_close) - 1` with the workspace Tool `price-return`. The capability is optional; the decision must still follow the supplied market evidence and position rules.
