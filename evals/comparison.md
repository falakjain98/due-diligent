## Each run, with 95% bootstrap intervals

| metric | baseline | tokenizer | dedupe | chunks150 | vector-only |
|---|---|---|---|---|---|
| hit_rate | 98% [94%, 100%] | 98% [94%, 100%] | 100% [100%, 100%] | 98% [94%, 100%] | 98% [94%, 100%] |
| keyword_hit_20 | 73% [61%, 86%] | 92% [84%, 98%] | 92% [84%, 98%] | 92% [84%, 98%] | 0% [0%, 0%] |
| accuracy | 93% [85%, 98%] | 92% [84%, 97%] | 93% [85%, 98%] | 93% [85%, 98%] | 92% [84%, 97%] |
| numeric_accuracy | 90% [77%, 100%] | 90% [77%, 100%] | 90% [77%, 100%] | 90% [77%, 100%] | 90% [77%, 100%] |
| written_accuracy | 95% [87%, 100%] | 92% [84%, 100%] | 95% [87%, 100%] | 95% [87%, 100%] | 92% [84%, 100%] |
| citation_support | 91% [84%, 98%] | 90% [82%, 96%] | 88% [79%, 95%] | 92% [85%, 98%] | 92% [85%, 98%] |

## Change vs baseline, in percentage points (paired, 95% interval)

A change is only clearly real if its interval doesn't include 0. p is McNemar's exact test (yes/no metrics only); fixed/broken count the questions that flipped.

| metric | tokenizer | dedupe | chunks150 | vector-only |
|---|---|---|---|---|
| hit_rate | 0 [+0, +0], +0/-0, p=1.00 | +2 [+0, +6], +1/-0, p=1.00 | 0 [+0, +0], +0/-0, p=1.00 | 0 [+0, +0], +0/-0, p=1.00 |
| keyword_hit_20 | +18 [+6, +31], +10/-1, p=0.01 | +18 [+6, +31], +10/-1, p=0.01 | +18 [+6, +31], +10/-1, p=0.01 | -73 [-86, -61], +0/-36, p=0.00 |
| accuracy | -1 [-5, +3] | 0 [-3, +3] | 0 [-3, +3] | -1 [-4, +2] |
| numeric_accuracy | 0 [+0, +0], +0/-0, p=1.00 | 0 [+0, +0], +0/-0, p=1.00 | 0 [+0, +0], +0/-0, p=1.00 | 0 [+0, +0], +0/-0, p=1.00 |
| written_accuracy | -3 [-13, +8] | 0 [-8, +8] | 0 [-8, +8] | -3 [-11, +5] |
| citation_support | -2 [-7, +2] | -4 [-8, -0] | +1 [-5, +8] | +1 [-7, +9] |
