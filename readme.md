# Contract Net Protocol in Python

A compact implementation of the Contract Net Protocol (CNP) with an AGV warehouse demo. The protocol layer uses only the standard library, so `python main.py` works right after cloning. The four-step flow follows [this write-up](https://blog.csdn.net/qq_67069922/article/details/171152757): call for proposals, bidding, award, and execution with feedback. A failed execution goes back to tender.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-stdlib-brightgreen)

## Overview

CNP dates back to 1980 and still shows up in industrial scheduling code. Unlike a star topology, the manager does not push work down: it broadcasts the task and its constraints, and agents decide for themselves whether to bid. Unlike an auction, the award is not decided by price alone; capability, delivery time and resource use all count.

What is implemented:

- Manager and contractor roles. Any agent can switch hats, which is how recursive subcontracting works.
- Hard constraints (payload, battery) are filtered during bidding; time, energy and self-assessed success rate feed the weighted score.
- A failed winner is excluded and the manager runs another tender round.
- Offline agents are treated as timeouts, so one silent node cannot stall the round.
- Every message is logged, and the tests assert against that log.

What is not: transport is an in-process function call rather than a real message bus; there is no FIPA ACL serialization, no protection against malicious bids, and no depth limit on subcontracting.

```mermaid
sequenceDiagram
    participant M as Manager
    participant A as Contractor A
    participant B as Contractor B
    M->>A: CFP (task, constraints)
    M->>B: CFP (task, constraints)
    A-->>M: PROPOSE (eta, cost, success rate)
    B-->>M: REFUSE (payload limit)
    M->>M: Score proposals
    M->>A: AWARD
    M->>B: REJECT
    A-->>M: INFORM (result)
    Note over M,A: On FAILURE the manager excludes A and re-tenders
```

## Dependencies

Python 3.10 or newer, no third-party packages:

| Module | Used for |
| --- | --- |
| `dataclasses` | Messages, proposals, tasks, results |
| `unittest` | Tests |
| `uuid` / `time` | Conversation ids, timestamps, elapsed time |

## Project structure

```
合同网协议/
├── protocol.py     Protocol data structures and scoring
├── agents.py       ManagerAgent and ContractorAgent
├── simulation.py   AGV warehouse model
├── main.py         Four demo scenarios
├── test_cnp.py     Unit tests
├── readme.md       English documentation
└── readme_CN.md    Chinese documentation
```

`protocol.py` does not depend on the simulation layer. To model another domain, implement `ContractorAgent` and leave the manager alone.

## Usage

Run the demo:

```bash
python main.py
```

It prints four scenarios: a normal tender, a retender after the winner breaks down, a round where every bid is refused, and recursive subcontracting for an integrated pallet job. Each round shows who refused, the bids, the scores, and the winner.

Run the tests:

```bash
python test_cnp.py
```

Plugging in your own agent:

```python
from agents import ManagerAgent, ContractorAgent
from protocol import ExecutionResult

class MyWorker(ContractorAgent):
    # A contractor that only accepts inspection jobs.
    def __init__(self, name):
        super().__init__(name, capabilities=["质检"]);

    def _do_work(self, task):
        return ExecutionResult(True, f"{self.name} 完成质检");

manager = ManagerAgent("调度中心").register(MyWorker("QC-1"))
```

Scoring weights live in `V_评标权重` in `protocol.py`; raise `cost` if your business cares more about energy than delivery time. Timeouts are currently simulated with `online = False`, so a real network transport needs a collection timer around `_collect`. Subcontracting depth is also unbounded at the moment, which is fine for a demo but worth capping in production.

## Contributing

Open an issue if something looks off. For larger changes, describe the approach first. If you change protocol behavior, add or update a case in `test_cnp.py`.

## Contact

谙弆悕博士（Ailan Anjuxi）

- Email: anjuxi.ME@outlook.com
- SIP: sip:anjuxi@sip.linphone.org

> © 2026 谙弆悕博士（Ailan Anjuxi），All rights reserved.
