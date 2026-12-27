# Which quantity did the customer commit to?

A rental team has 11 lights. A message contains both 10 and 12. Should the system flag a shortage?

| Customer message | Decision |
| --- | --- |
| “We will take 10 lamps. Could 12 fit the same budget?” | Enough for 10 |
| “Change the order from 10 to 12.” | Short by one |
| “Still deciding between 10 and 12.” | Ask for confirmation |

[Try the interactive example](https://xfiction-lab.shigis.chatgpt.site/#orders) · [Read the failure analysis](FINDINGS.md) · [Inspect all 20 cases](cases.jsonl) · [Tests](tests/test_orders.py)

![Flow · Propose the order quantity, verify the quote, score the decision](media/flow.svg)

## Run the evaluation

From the repository root, use Python 3.11+ with the standard library. The default run is offline and requires no API key.

```sh
python demo.py
python demo.py --failures
python demo.py --json
python -m unittest discover -s tests -v
```

The public suite has ten English and ten Lithuanian requests. It compares two deliberately simple rules. The reader receives only the customer text. The evaluator keeps inventory and the answer key separate.

| Reader | Exact quantity or correct review | Shortages flagged | False shortages |
| --- | --- | --- | --- |
| Last number mentioned | 7/20 | 4/6 | 11 |
| Commitment rule | 18/20 | 4/6 | 0 |

**The better score hides two missed shortages.** Both involve an addition to an existing order. The total is implicit, and the evidence check requires a direct quote containing the final number. [See the trade-off](FINDINGS.md).

## Engineering note · One comma, one false shortage

“Imam 10 lempų, ar 12 kainuotų tiek pat?” The original rule treated the price question as an order for 12. The revised reader keeps the exact commitment to 10 across punctuation changes and still accepts explicit revisions. [Read the debugging note](https://github.com/Shigiss/xfiction-agent-lab/blob/main/notes/comma.md) or run `python -m unittest discover -s tests -k price_question -v`.

## Compare local language models

With an Ollama server on loopback and local models already installed, pass one or more names. Substitute model tags available on your machine.

```sh
python demo.py --model qwen3:4b --model gemma3:4b --failures
python demo.py --model qwen3:4b --json > scores.json
```

The optional reader requests JSON at temperature zero. It sends a prompt and a synthetic sentence to the local server. It never requests model downloads. The tests exercise this adapter with a simulated server response. The table above measures only the offline rules.

```mermaid
flowchart TD
    T[Customer message] --> R[Rule or local model]
    T --> V{Verbatim evidence and valid quantity?}
    R -->|Quantity and quote| V
    V -->|Invalid or undecided| H[Hold for human review]
    V -->|Valid| S[Compare with stock]
    S --> M[Score exact answers and shortage alerts]
    H --> M
    K[Independent answer key] --> M
```

## What the scores mean

- **Exact** requires the correct quantity or a deliberate review on an undecided request. A malformed response always scores as a miss, even when review was expected.
- **Shortages flagged** counts alerts on cases where the reference quantity exceeds stock. A wrong quantity can trigger the right alert, so inspect the exact score too.
- **False shortages** counts alerts on orders that fit or require clarification. The JSON report includes the proposed quantity, quote and validation error per example.
- **Limits** include a small number vocabulary, one item per request and no support for arithmetic evidence. The rules were developed on these fixtures. These scores measure regression behavior. Real-world accuracy remains unknown.

The XFiction page is a separate stock simulation with preset interpretations. [Earlier local model experiments](FINDINGS.md) used different data. No customer orders or private repositories are included.

[Share image](media/social-preview.png) · [XFiction Agent Lab](https://shigiss.github.io/xfiction-agent-lab/) · [Sigitas Pečiukaitis](https://github.com/Shigiss)
