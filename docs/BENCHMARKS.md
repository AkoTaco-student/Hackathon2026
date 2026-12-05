# Benchmarks

Generated 05 Dec 2026 13:01 with `python scripts/benchmark.py --with-model`. Raw numbers: `benchmarks/results/`.

## 1. Masking (personal data removed before the rules, the AI or the Desk see a message)

600 synthetic messages in EN/FR/DE/IT, each with 2–4 planted personal details and 1–3 things that must stay visible for the community. A detail counts as masked when its value no longer appears in the output.

| Personal data | Planted | Masked | Recall |
|---|---|---|---|
| name salutation | 200 | 200 | 100 % |
| name signature | 209 | 209 | 100 % |
| street | 209 | 209 | 100 % |
| place | 189 | 189 | 100 % |
| ahv | 215 | 215 | 100 % |
| card | 203 | 203 | 100 % |
| email | 198 | 198 | 100 % |
| own phone | 184 | 184 | 100 % |
| birthdate | 207 | 207 | 100 % |
| **all** | | | **100 %** |

| Must stay visible | Total | Kept | Keep-rate |
|---|---|---|---|
| scam link | 240 | 240 | 100 % |
| scam iban | 235 | 235 | 100 % |
| amount | 233 | 233 | 100 % |
| brand | 257 | 257 | 100 % |
| scammer phone | 245 | 245 | 100 % |

Speed: median 0.167 ms per message (p95 0.253 ms).

**Free-form set (the honest number).** The generated messages above use phrasings the masking rules were tuned on. 20 hand-written member messages with natural, varied phrasing (`benchmarks/pii_freeform.json`): **38/39 personal details masked (97 %)**, 18/18 community indicators kept (100 %). Measured blind, before this set was used to improve the rules: **23/39 (59 %)**: treat that as the expected rate on messages nobody has seen yet.

Still visible: `+41 22 310 00 00`.
Wrongly hidden: nothing.

## 2. Encryption

Scheme: ECDH-ES P-256 + HKDF-SHA256 + AES-256-GCM (SSEV1), one key-wrap per recipient.

| Check | Result |
|---|---|
| Round trips (0–64 KB, two recipients) | 200/200 decrypt correctly |
| One bit flipped in the header | 68/68 refused |
| One bit flipped in the ciphertext | 65/65 refused |
| One bit flipped in the authentication tag | 67/67 refused |
| Opened with a key it was not sealed to | 50/50 refused |
| Plaintext visible inside the envelope | 0/50 |
| Hub policy: valid envelope accepted | yes |
| Hub policy: replayed envelope refused | yes |
| Hub policy: stale timestamp (10 min) refused | yes |
| Hub policy: future timestamp (10 min) refused | yes |
| Hub policy: envelope for the Desk key sent to the hub refused | yes |
| Hub policy: evidence the hub could read refused | yes |
| Hub policy: garbage refused | yes |

| Size | Encrypt | Decrypt | Throughput | Overhead |
|---|---|---|---|---|
| 1 KB | 0.11 ms | 0.1 ms | 9.0 MB/s | 509 bytes |
| 100 KB | 0.22 ms | 0.19 ms | 472.2 MB/s | 511 bytes |
| 1024 KB | 1.06 ms | 1.03 ms | 985.8 MB/s | 512 bytes |
| 5120 KB | 4.8 ms | 4.64 ms | 1092.9 MB/s | 512 bytes |

Browser ↔ Python interoperability of the same envelopes is covered by `tests/test_crypto_interop.py`; the live attacks (replay, tamper, rogue certificates, unsigned Desk requests) by `scripts/sentinel.sh attack`.

## 3. Risk assessment

81 labelled messages: the held-out set `benchmarks/messages_heldout.json` (written for this benchmark, incl. hard genuine messages and scams without links) and the 30 scenario texts. Text only; one fresh member per message. *Flagged* = Suspicious, Very likely or Can't judge yet (the member is told to be careful); AUC = chance a random scam scores higher than a random genuine message; Brier = calibration error of score/100 (lower is better).

Model: Apertus 8B · TCS fine-tune (adapter 83bd7ca8131c) on mps, server http://127.0.0.1:8090/v1, online: True.

**all**

| System | Scams flagged | Very likely | Genuine falsely flagged | Precision | AUC | Brier | To an expert |
|---|---|---|---|---|---|---|---|
| rules only | 45/51 (88 %) | 18/51 | 8/30 (27 %) | 85 % | 0.889 | 0.191 | 18 |

**held-out**

| System | Scams flagged | Very likely | Genuine falsely flagged | Precision | AUC | Brier | To an expert |
|---|---|---|---|---|---|---|---|
| rules only | 22/28 (79 %) | 6/28 | 8/24 (33 %) | 73 % | 0.837 | 0.21 | 16 |

**scenario**

| System | Scams flagged | Very likely | Genuine falsely flagged | Precision | AUC | Brier | To an expert |
|---|---|---|---|---|---|---|---|
| rules only | 23/23 (100 %) | 12/23 | 0/6 (0 %) | 100 % | 1.0 | 0.157 | 2 |

Rules only: scams shown as *No indications found*: H01, H08, H16, H19, H25, H26. Genuine messages flagged: L17.

Caveat: small, hand-written sets (the held-out set has no overlap with the scenario, but we do not have the training data, so similar wording may have been seen in training). Treat differences of one or two messages as noise.
