# Questions for the TCS challenge briefing

## What is the intended deployment scope?

1. Is the target a shared Swiss platform between independent SMEs, a TCS-operated service for TCS customers, or an internal TCS platform connecting business units/branches?
2. Who owns and operates the central hub? TCS, a public authority, a consortium, or each participating organisation?
3. Is there already a SIEM, SOC, threat-intelligence platform, Cyber Security Hub or customer service that the prototype should integrate with?
4. Which organisations are allowed to see a collective warning, and who decides whether an indicator is shared beyond its originator?

## Data and privacy

5. Which signals can be shared: normalised IOCs, alert metadata, logs, screenshots, packet captures or short video evidence?
6. Should the hub see plaintext event details, or is the goal that only an AI/analysis service can decrypt them?
7. Must all data stay in Switzerland? Are hosted AI providers permitted? What data categories are prohibited from external inference?
8. What retention, deletion, access logging, identity and incident-response rules apply?

## Technology and evaluation

9. Is MQTT or an existing API preferred? Are there existing message brokers or data schemas?
10. Can TCS provide synthetic datasets or a scenario to replay?
11. How should success be measured: detection time, false-positive rate, number of organisations correlated, network overhead, evidence integrity, analyst response time or ease of onboarding?
12. Is multimodal evidence packaging a useful need, or should the prototype focus entirely on structured event metadata?

## The key clarification to get first

**Are we solving cross-organisation Swiss threat intelligence sharing, or secure threat coordination inside TCS and its customers?**

Keep event schema and pipeline tenant-neutral until this answer is known.
