# Real-bug experiment

**Question:** on bug fixes from real projects, can PatchProof tell wrong AI-written patches from correct ones when both pass the visible tests?

**Answer: no.** It flagged correct patches more often than wrong ones.

> These results come from PatchProof 0.2.0, which gave each patch a verdict. Because of them, version 0.3 has no verdict. To rerun the experiment, first check out commit `d0f4df7`. `evaluate.py report` works in any version.

## Result

66 AI-written patches for 10 bugs in sympy, pytest, pylint, and seaborn. The plan and labels were [committed before the run](PLAN.md), and nothing was tuned.

| | Wrong patches flagged | Correct patches flagged |
|---|---|---|
| All checks | 17 of 30 = 57% (39% to 73%) | 26 of 35 = 74% (58% to 86%) |
| Without deliberate breaks | 11 of 30 = 37% (22% to 54%) | 25 of 35 = 71% (55% to 84%) |
| Trust every patch that passes | 0 of 30 | 0 of 35 |

Ranges are 95% intervals. They treat patches as independent, but patches for the same bug are related, so the real uncertainty is larger. One more correct patch was Inconclusive because no deliberate break could be made.

- **A Strong verdict was not a good sign.** 13 of 22 patches rated Strong were wrong (59%). Among all 65 patches with a Strong or Weak verdict, 30 were wrong (46%).
- **The regression and weakened-test checks found nothing.** Both passed on all 66 patches. Every patch was chosen because it passes the visible tests, and changes to the developers' own test files were removed.
- **Time:** median 180 seconds per patch, slowest 927 seconds, with two running at once.

## Why it fails

**A more complete fix adds more code that the visible test does not run.** PatchProof flags that code. A half fix never adds the missing part, so there is nothing to flag.

Example: `seaborn-3187` has a bug in two places, and the visible test covers one. All four correct patches fixed both places and were flagged for the second. A wrong patch, `seaborn-3187-00d1f4`, fixed only the first and was rated Strong.

A follow-up after the results (`explain.py`) checked whether the hidden tests run the lines that were flagged as untested:

| Patches flagged for untested lines | Hidden tests run at least one of those lines |
|---|---|
| 25 correct | 12 |
| 11 wrong | 4 |

So this explains about half of the false alarms. The other 13 correct patches have extra lines that no developer test runs either.

**This setup makes the problem worse.** Hiding a test for part of the fix guarantees that some correct code is untested. With complete visible tests there would be fewer false alarms, but also fewer wrong patches to catch.

## Deliberate breaks

The rule written before the run keeps them in the verdict: the difference between wrong and correct flags is -18 points with them and -35 without them. That is a weak reason to keep them, because both are negative.

Among patches with no untested lines, breaks flagged 6 of 19 wrong and 1 of 10 correct. A gap that large happens by luck about 21% of the time, so this is a hint worth testing, not a finding.

## Method

1. Take bugs from SWE-bench Verified and Lite whose real fix comes with at least two failing tests.
2. Show PatchProof one of those tests, or a few with the same purpose, and hide the others. Keep a bug only if its report implies what the hidden tests check. [`bugs.json`](bugs.json) lists the 10 bugs, the rejected ones with reasons, and the split of tests.
3. Collect published patches from AI systems on the SWE-bench leaderboard. Remove stray scripts and changes to the developers' test files, then merge identical patches.
4. Run every developer test on each patch in a container. **Wrong** passes everything visible and fails a hidden test. **Correct** passes everything.
5. Take up to 4 wrong and 4 correct patches per bug, in hash order.
6. Read every wrong patch and its failure. Three were disputed and removed, and one bug was rejected. This happened before PatchProof was run.
7. Run PatchProof on the original code plus the visible tests.

## Limits

- Only 10 bugs in 4 projects, and 6 of the bugs are in sympy.
- Wrong patches were searched for, so their share here says nothing about how often AI patches are wrong.
- Only the test files that the developers changed were run, not each project's full test suite.
- One reviewer judged whether the hidden tests were fair. Correct patches were not reviewed by hand.
- `sympy-14248` has no correct patches. Some patches published as resolved for it failed a developer test here.
- PatchProof 0.2.0 could count a break as caught when a test failed only because it ran without the other tests. This was found and fixed after the experiment. Rerunning the 8 `pytest-7490` patches with the fix changed none of their caught counts. The other 58 patches were not rerun.
- These are well-known public bugs, so the AI systems may have seen the fixes in training.
- The runs used a Podman-based stand-in for Docker without its memory, CPU, and process limits. Networking was still off.

## Decision

- **PatchProof makes no claim about whether a patch is correct.** A Weak verdict means that part of the change is untested. It does not mean that the patch is wrong.
- No rule or threshold was changed in response to these results.

## Files

- `PLAN.md`, `bugs.json`: the plan, bugs, and review decisions.
- `labels.csv`: patches with their label, failed hidden tests, and source systems.
- `results.csv`, `untested_lines.csv`: one row per patch.

Print the numbers again with `python evaluate.py report`.

Run everything again from this folder, with PatchProof installed and Docker running. It takes several hours. Copy the `experiments` folder first, because these steps overwrite the saved files.

```bash
WORK=/var/tmp/patchproof-real-bugs
python build_dataset.py "$WORK"
python run_patchproof.py "$WORK"
python evaluate.py collect "$WORK"
python explain.py "$WORK"
```

New leaderboard entries can change which patches are chosen.

## Sources

- Bugs and tests: [SWE-bench Verified](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified) and [SWE-bench Lite](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite).
- Patches and published results: [SWE-bench experiments](https://github.com/SWE-bench/experiments).

The patches are downloaded, not copied into this repository.
