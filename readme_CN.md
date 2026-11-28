# 合同网协议 Python 实现

合同网协议（Contract Net Protocol，CNP）的一个 Python 实现，附 AGV 仓库调度场景。协议层只用标准库，克隆下来就能跑。流程和[这篇博文](https://blog.csdn.net/qq_67069922/article/details/171152757)一致：管理者发招标公告、承包商投标或拒绝、管理者评标授标、中标者执行并回传结果，失败则重新招标。

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![依赖](https://img.shields.io/badge/依赖-标准库-brightgreen)

## 项目介绍

CNP 是 1980 年提出的多智能体任务委派协议。它和星型调度的区别在于不硬派活：管理者把任务和约束广播出去，Agent 自己判断接不接。和市场拍卖的区别在于评标不只看钱，能力、工期、资源消耗都要算进去。

这个实现覆盖了协议里比较关键的几块：

- 管理者、承包商两个角色，同一个 Agent 可以换角色，递归分包就是这么做的；
- 载重、电量这类硬约束在投标阶段就过滤掉，耗时、耗电、成功率进加权评分；
- 中标者执行失败会被排除，管理者重开一轮招标；
- 离线的 Agent 按超时跳过，不会把整轮招标卡住；
- 所有消息留在日志里，测试直接读日志断言。

没做的部分也说清楚：消息在进程内同步投递，没有真正的网络层和 FIPA ACL 序列化；没有防恶意投标；分包层数没有上限。

```mermaid
sequenceDiagram
    participant M as 管理者
    participant A as 承包商 A
    participant B as 承包商 B
    M->>A: CFP（任务与约束）
    M->>B: CFP（任务与约束）
    A-->>M: PROPOSE（耗时、成本、成功率）
    B-->>M: REFUSE（载重不足）
    M->>M: 归一化加权评标
    M->>A: AWARD
    M->>B: REJECT
    A-->>M: INFORM（执行结果）
    Note over M,A: 执行失败时排除 A 并重新招标
```

## 依赖说明

Python 3.10 及以上，没有第三方包：

| 模块 | 用途 |
| --- | --- |
| `dataclasses` | 消息、标书、任务、执行结果 |
| `unittest` | 测试 |
| `uuid` / `time` | 会话编号、时间戳、耗时统计 |

## 项目结构

```
合同网协议/
├── protocol.py     协议数据结构与评标规则
├── agents.py       管理者 Agent 与承包商 Agent
├── simulation.py   AGV 仓储场景
├── main.py         四个演示场景
├── test_cnp.py     单元测试
├── readme.md       英文说明
└── readme_CN.md    中文说明
```

`protocol.py` 不依赖场景层。换业务只要实现自己的 `ContractorAgent`，管理者不用动。

## 使用说明

跑演示：

```bash
python main.py
```

输出四个场景：正常招标、中标后故障重招标、全员拒标流标、整托任务递归分包。每轮会打印谁拒标、谁投了多少、得分多少、谁中标。

跑测试：

```bash
python test_cnp.py
```

接自己的 Agent：

```python
from agents import ManagerAgent, ContractorAgent
from protocol import ExecutionResult

class MyWorker(ContractorAgent):
    # 只接质检任务的承包商。
    def __init__(self, name):
        super().__init__(name, capabilities=["质检"]);

    def _do_work(self, task):
        return ExecutionResult(True, f"{self.name} 完成质检");

manager = ManagerAgent("调度中心").register(MyWorker("QC-1"))
```

评标权重在 `protocol.py` 的 `V_评标权重`，更看重成本就把 cost 调高。超时目前拿 `online = False` 模拟，接真实通信时得在收标处补计时器；分包深度也建议加个上限，现在是能拆就一直拆。

## 贡献指南

有问题直接开 issue，改动大一点先聊下思路。改协议行为记得同步补 `test_cnp.py` 的用例。

## 联系作者

谙弆悕博士（Ailan Anjuxi）

- 📫 邮箱：anjuxi.ME@outlook.com

- 📞 SIP 电话：sip:anjuxi@sip.linphone.org

  

> © 2026 谙弆悕博士（Ailan Anjuxi），All rights reserved.
