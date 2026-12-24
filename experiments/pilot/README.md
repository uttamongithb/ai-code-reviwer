# Accuracy pilot

**Question:** among AI-written patches that pass the visible tests, can PatchProof identify the ones that are wrong?

**Answer so far: not reliably.** On the test split it flagged 5 of 15 wrong patches and 9 of 73 correct ones. That difference could be luck.

> These results come from PatchProof 0.2.0, which gave each patch a verdict. Because of them, version 0.3 has no verdict. To rerun the experiment, first check out commit `d0f4df7`. `evaluate.py report` works in any version.

## Result

The threshold was chosen on the calibration split and committed before the test split was run.

| Test split, threshold 0.55 | Wrong patches flagged | Correct patches flagged | Probability by luck alone |
|---|---|---|---|
| All checks | 5 of 15 = 33% (15% to 58%) | 9 of 73 = 12% (7% to 22%) | 0.058 |
| Only "no test runs this changed line" | 5 of 15 = 33% (15% to 58%) | 9 of 73 = 12% (7% to 22%) | 0.058 |
| Only the share of breaks caught | 0 of 15 = 0% (0% to 20%) | 2 of 73 = 3% (1% to 9%) | 1.000 |
| Trust every patch that passes | 0 of 15 | 0 of 73 | |

Ranges are 95% intervals. The luck column is a one-sided Fisher exact test. Both treat patches as independent, but several wrong patches share a task, so the real uncertainty is larger.

- **Strong does not mean correct.** 10 of 74 patches rated Strong were wrong (14%). Without PatchProof, 15 of 88 were wrong (17%).
- **Deliberate breaks added nothing here.** Every correct detection came from finding a changed line that no test runs, which an ordinary coverage tool can also do.
- **Calibration looked better than the test:** 11 of 22 wrong and 11 of 75 correct patches flagged. This is why the two splits are kept apart.
- Every patch got a Strong or Weak verdict. The median time was 20 seconds per patch, and the slowest took 160 seconds.
- Seven patches were run twice, in a trial before the full run. All seven got the same verdict both times.

## What the flags and misses look like

**Detections (5):**

- In three (`13-b8c4bf77`, `32-2b30f0cc`, `76-2a59f687`), at least one untested line that PatchProof named really is wrong.
- In two (`114-a8a84330`, `114-b03ed85d`), the untested line only handles an empty list. The mistake is elsewhere, so those detections were lucky.

**Misses (10):** `43-1983fb33`, `49-164456ae`, `49-ff69bf9a`, `58-bf6a8bf2`, `76-3de2ab5f`, `76-bac3d8f5`, `86-313a8ba0`, `89-de155e0a`, `104-0c4a1233`, `118-aa449ffa`. Most are wrong because of something the code does not handle. For example, `58-bf6a8bf2` never sorts its result. PatchProof breaks code that exists, so it cannot see code that is missing.

**False alarms (9):** `13-72ad9c63`, `21-0d539d50`, `40-3bb82409`, `75-8d06fe75`, `89-751161ed`, `102-e0ebdf23`, `114-1eab4d7c`, `137-71f5d862`, `156-3c8a5f24`. Each has a correct line that no visible test runs, often an input check. The report is true, but it says the tests are incomplete, not that the patch is wrong.

## Method

1. Take one published solution per task from each of 11 AI models, for the 164 HumanEval tasks.
2. Remove unrelated extras such as demo code, then merge identical solutions: 1,389 different candidates.
3. Run the original HumanEval tests (**visible**) and the extra EvalPlus inputs (**hidden**).
4. Review every patch that passes the visible tests but fails a hidden one.
5. Keep every wrong patch and one correct patch per task, chosen by hash. Split by task.
6. Run PatchProof on each patch. The repository holds an unwritten function and the visible tests. PatchProof never receives the label or the hidden tests.
7. Choose the threshold on the calibration split, freeze it, then run the test split once.

| Candidates | Count |
|---|---|
| Fail the visible tests | 792 |
| Timed out | 24 |
| Correct | 511, of which 148 used |
| Wrong | 37, all used |
| Disputed | 25, not used |

Another 44 solutions had no usable code. The reasons for each disputed label are in [`review.json`](review.json).

## Limits

- **These are small, standalone functions, not bug fixes in real repositories.** The result may not carry over in either direction.
- The visible tests are part of the repository, and no patch changes them. Checks 2 and 3 therefore had nothing to find.
- The models are from 2023 or earlier, and HumanEval is public, so its tasks may have been in their training data.
- Tasks 38 and 50 are missing by mistake. The clean-up in step 2 removes a helper function that their visible tests need, so every solution failed. This was found after the test run.
- One reviewer checked the labels. One was corrected from disputed to wrong after the calibration run had started, but before it had produced any verdict.
- "Correct" means that the patch passes every hidden input. Those patches were not reviewed by hand.
- Fifteen wrong patches in the test split are too few to measure a small effect.
- PatchProof 0.2.0 could count a break as caught when a test failed only because it ran without the other tests. This was fixed later, and the pilot was not rerun.
- The runs used a Podman-based stand-in for Docker without its memory, CPU, and process limits. Networking was still off.

## Decision

- PatchProof is described as an evidence report. No claim is made that its verdict predicts correctness.
- The default threshold stays at 0.8 and stays marked as uncalibrated. The value chosen here did not help on the test split.
- No rule was changed in response to these results.
- The next experiment should use bug fixes from real repositories. It is now done: see the [real-bug report](../real_bugs/README.md).

## Files

- `labels.csv`: the 185 patches used, with task, split, label, and source models.
- `results-calibration.csv`, `results-test.csv`: one row per patch.
- `threshold.json`: the frozen threshold.

Print the numbers again from these files:

```bash
python evaluate.py report
```

Run everything again from this folder, with PatchProof installed and Docker running. It took about 85 minutes here. Copy this folder first, because steps 3 to 5 overwrite the saved files.

```bash
WORK=/tmp/patchproof-pilot
python build_dataset.py "$WORK"
docker run --rm --network none --read-only --tmpfs /tmp \
  -v "$WORK:/data" -v "$PWD/label.py:/label.py:ro" python:3.12-slim python /label.py
python select_patches.py "$WORK"
python run_patchproof.py "$WORK" calibration
python evaluate.py calibrate "$WORK"
python run_patchproof.py "$WORK" test
python evaluate.py test "$WORK"
```

## Sources

- Solutions: [EvalPlus release v0.1.0](https://github.com/evalplus/evalplus/releases/tag/v0.1.0), Apache-2.0.
- Hidden inputs: [HumanEvalPlus v0.1.10](https://github.com/evalplus/humanevalplus_release/releases/tag/v0.1.10).
- Tasks and visible tests: [HumanEval](https://github.com/openai/human-eval), MIT.

The solutions are downloaded, not copied into this repository.
