import time;
import uuid;
from dataclasses import dataclass, field;
from typing import Optional;

# 失败重招标的上限。两三轮还没人干成就该人工介入了，继续重试只是刷消息。
V_最大重招标次数 = 2;
# 评标权重，和为 1。偏重按时交付就把 eta 调高，偏省钱就调 cost。
V_评标权重 = {"eta": 0.5, "cost": 0.3, "success_rate": 0.2};
V_协议版本 = "cnp-1.0";


@dataclass
class Message:
    # 一条协商消息。performative 沿用 FIPA ACL 的叫法，方便和别的框架对照。
    performative: str;
    sender: str;
    receiver: str;
    conversation_id: str;
    content: dict;
    timestamp: float = field(default_factory=time.time);
    version: str = V_协议版本;


@dataclass
class Proposal:
    # 标书。管理者只看得到这些字段，承包商内部怎么算的不需要暴露。
    agent_name: str;
    eta: float;  # 预计耗时，单位由场景自己定义。
    cost: float;  # 预计资源消耗。
    success_rate: float;  # 自评成功率，0 到 1。
    plan: str;  # 执行方案，给人看的。
    capacity_ok: bool = True;  # 硬约束标记，评标前先过滤 False。


@dataclass
class Task:
    # 招标任务。subtasks 非空时，中标的承包商会转成管理者继续往下招标。
    task_id: str;
    kind: str;
    payload: dict;
    deadline: float = 0.0;
    subtasks: list = field(default_factory=list);
    parent_id: str = "";  # 子任务回指父任务，出问题能顺藤摸瓜。


@dataclass
class ExecutionResult:
    # 执行结果。成功失败共用一个结构，管理者只认 success。
    success: bool;
    detail: str;
    elapsed: float = 0.0;


def make_conversation_id(prefix, task_id):
    # 同一次招标的所有消息共用一个会话编号，重试时换新的，日志不会搅在一起。
    return f"{prefix}-{task_id}-{uuid.uuid4().hex[:6]}";


def score_proposals(proposals):
    # 加权评分的实现。先扔掉硬约束不满足的，再对耗时和成本做极值归一化。
    # 归一化是必要的，否则秒和电量百分比量级不同，某一项会直接吃掉总分。
    valid = [p for p in proposals if p.capacity_ok];
    if not valid:
        return [];
    etas = [p.eta for p in valid];
    costs = [p.cost for p in valid];
    span_eta = max(etas) - min(etas);
    span_cost = max(costs) - min(costs);
    scored = [];
    for proposal in valid:
        # 耗时、成本越低越好，成功率越高越好。
        eta_score = 1.0 if span_eta == 0 else 1.0 - (proposal.eta - min(etas)) / span_eta;
        cost_score = 1.0 if span_cost == 0 else 1.0 - (proposal.cost - min(costs)) / span_cost;
        total = (
            V_评标权重["eta"] * eta_score
            + V_评标权重["cost"] * cost_score
            + V_评标权重["success_rate"] * proposal.success_rate
        );
        scored.append((proposal, round(total, 4)));
    scored.sort(key=lambda item: item[1], reverse=True);
    return scored;


def evaluate_proposals(proposals) -> Optional[Proposal]:
    # 取加权分最高的那份，没人投就返回 None，管理者据此流标。
    scored = score_proposals(proposals);
    if not scored:
        return None;
    return scored[0][0];
