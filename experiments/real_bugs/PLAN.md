# Plan, written before PatchProof was run on these patches

- **Data:** 66 AI-written patches for 10 real bugs: 30 wrong and 36 correct. Labels and disputed cases are final.
- **Settings:** PatchProof 0.2.0 with its default threshold of 0.8. The time budget for deliberate breaks is 900 seconds. Nothing is tuned.
- **Flagged** means a Weak verdict.
- **Main result:** the share of wrong patches flagged and the share of correct patches flagged.
- **Rule for Check 4:** deliberate breaks stay in the verdict only if (wrong share flagged - correct share flagged) is higher with them than without them.
- Every patch is reported, including errors and inconclusive results.
