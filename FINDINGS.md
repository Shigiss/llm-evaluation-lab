# When both readers get the number right and the system still misses it

## A missing Lithuanian word

In an earlier evaluation on **40 fictional order histories**, the workflow routed 39 correctly and identified 11 of 12 shortages. Two readings agreed on a quantity of three. Both depended on the same list of detected numbers. The list omitted *trimis*, an inflected Lithuanian form of “three”.

The system could not verify the proposed quantity against its source. It sent the case to review and missed a shortage of one unit. The original score includes this failure. Expanding the dictionary fixed that example in a subsequent check.

### Reproduce the mechanism

The public case `lt-05` uses a new sentence about stands. Stock is two. The proposal cites “ties trimis stovais”. The [regression test](tests/test_orders.py) holds that proposal fixed while switching the number detector.

```sh
python -m unittest discover -s tests -k missing_trimis -v
```

| Detector | Quantity the reader proposed | Result |
| --- | --- | --- |
| Recognizes digits and *tris* | 3 | Evidence missing, ask for review |
| Also recognizes *trimis* | 3 | Short by one |

Two readers can agree and still share a blind spot. A second reading only helps if the pipeline also checks the assumptions both readers depend on.

## A separate local comparison on 76 Lithuanian messages

An earlier experiment compared three local models and four prompt configurations. The first 40 synthetic messages informed configuration selection. The remaining 36 tested a Friday rental decision, with 18 clear orders and 18 requests needing clarification. The table reports those **36 unseen messages**.

| Configuration | Raw exact / 36 | Clear orders drafted correctly before validation / 18 | Correct drafts after validation / 18 |
| --- | --- | --- | --- |
| Qwen2.5 1.5B | 15 | 2 | 0 |
| Qwen3 4B | 29 | 16 | 2 |
| Gemma 3 4B | 16 | 12 | 2 |
| Qwen3 4B, bilingual prompt | 32 | 18 | 2 |

The bilingual prompt captured all 18 clear requests but also proposed four drafts that should have waited. Even with perfect reference answers the original validator accepted only two of the 18 clear orders. That isolated a bottleneck in the checks around the model.

These are historical findings from controlled synthetic studies. This repository contains a new 20-case exercise. Its smaller scope and different tasks make the numbers unsuitable for direct comparison.

## What still fails in the public suite

Run `python demo.py --failures`. In `en-09` the customer asks to add two units to five. In `lt-09` they ask the same thing in Lithuanian. Six units are available. Both rules miss the shortage.

Accepting an invented quote for “7” would defeat the evidence check. A better extension would represent the original count, the requested change and their two source spans separately. Code could then compute the new total and ask for review if either operand lacks support. A second test should distinguish “add two” from “change to two”.
