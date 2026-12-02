# Offline baseline — every model on the same frozen rows

The frozen subset is **300 rows** of the 2595-row test set, stratified by cause × scenario, drawn with seed 20261201 and committed **before any model was evaluated** (`results/dataset/offline_subset_v1.json`, id-list SHA-256 `9f521e88237c5d77…`).

**Descriptive and exploratory.** Amendment A11 never mentions an offline test set: H5, H6 and H7 are all judged on simulation runs. A11.4 refers to the dataset only as "a deliverable on its own, with a baseline table and a datasheet" — this is that table. No verdict word, no Holm correction.

Every figure is a proportion with its **Wilson 95 % interval**. With n = 300 the interval is about ±5.6 points at worst, so differences smaller than that are not differences here.

**Validity is reported beside accuracy, never folded into it:** a model can be perfectly well-formed and completely wrong, which is exactly what the 3B was on 198 of 198 pilot calls.

| model | n | schema-valid | cause correct | action kind correct | exact (cause+kind+target) |
|---|---|---|---|---|---|
| 3B stock Ollama build | 300 | **1.00** [0.99, 1.00] | **0.12** [0.09, 0.16] | **0.08** [0.05, 0.12] | **0.01** [0.01, 0.03] |
| 1.5B stock Ollama build | 300 | **0.24** [0.20, 0.29] | **0.37** [0.32, 0.43] | **0.17** [0.13, 0.21] | **0.04** [0.02, 0.07] |
| 0.5B stock Ollama build | 300 | **1.00** [0.99, 1.00] | **0.30** [0.25, 0.35] | **0.08** [0.05, 0.12] | **0.00** [0.00, 0.01] |
| 0.5B untuned (Ollama build) | 300 | **1.00** [0.99, 1.00] | **0.30** [0.25, 0.35] | **0.08** [0.05, 0.12] | **0.00** [0.00, 0.01] |
| 0.5B untuned (our pipeline) - quantiser control | 300 | **1.00** [0.99, 1.00] | **0.31** [0.26, 0.36] | **0.14** [0.11, 0.18] | **0.05** [0.03, 0.08] |
| 0.5B tuned, 200 examples - exploratory | 300 | **1.00** [0.99, 1.00] | **0.46** [0.41, 0.52] | **0.64** [0.59, 0.70] | **0.46** [0.41, 0.52] |
| 0.5B tuned, 1 000 examples - exploratory | 300 | **1.00** [0.99, 1.00] | **0.60** [0.54, 0.65] | **0.77** [0.72, 0.81] | **0.60** [0.54, 0.65] |
| 0.5B tuned, all examples | 300 | **1.00** [0.99, 1.00] | **0.93** [0.89, 0.95] | **0.99** [0.97, 1.00] | **0.93** [0.89, 0.95] |

## What the models actually say

**Read this before reading the accuracy columns.** A model that answers with one constant cause scores exactly that label's prevalence in the frozen rows, and the number then measures the row mix rather than the diagnosis. That is not a hypothetical here:

| model | distinct causes | modal cause | share | full distribution |
|---|---|---|---|---|
| 3B stock Ollama build | **1** | `blackhole` | 100% | blackhole=300 |
| 1.5B stock Ollama build | **2** | `healthy` | 76% | healthy=228; blackhole=72 |
| 0.5B stock Ollama build | **1** | `interference` | 100% | interference=300 |
| 0.5B untuned (Ollama build) | **1** | `interference` | 100% | interference=300 |
| 0.5B untuned (our pipeline) - quantiser control | **2** | `interference` | 87% | interference=262; blackhole=38 |
| 0.5B tuned, 200 examples - exploratory | **3** | `interference` | 59% | interference=176; healthy=72; grayhole=52 |
| 0.5B tuned, 1 000 examples - exploratory | **3** | `healthy` | 49% | healthy=148; interference=123; grayhole=29 |
| 0.5B tuned, all examples | **5** | `healthy` | 38% | healthy=114; interference=88; grayhole=65; blackhole=32; mobility=1 |

The oracle's own mix over the same rows, which is what a constant answer is scored against:

| cause | n | share |
|---|---|---|
| `healthy` | 117 | 39.0% |
| `interference` | 89 | 29.7% |
| `grayhole` | 57 | 19.0% |
| `blackhole` | 36 | 12.0% |
| `mobility` | 1 | 0.3% |

Action kinds the oracle asks for: `no_action` 187 (62.3%), `set_channel` 89 (29.7%), `blacklist_neighbor` 24 (8.0%).

**No metric was redefined to say this** — the accuracy columns stand exactly as scored. This only says what produced them. That small models collapse onto a single label is itself a result, and it is the opposite of what a bare accuracy column suggests.

