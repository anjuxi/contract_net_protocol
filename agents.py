import time;
from dataclasses import asdict;
from protocol import (
    Message,
    Proposal,
    ExecutionResult,
    V_最大重招标次数,
    make_conversation_id,
    score_proposals,
);


class Agent:
    # 公共基类，目前只有名字和收件箱，收件箱留着事后回放。
    def __init__(self, name):
        self.name = name;
        self.inbox = [];

    def receive(self, message):
        self.inbox.append(message);


class ManagerAgent(Agent):
    # 管理者。一次 run 对应一次完整招标，内部可能含多轮重试。
    def __init__(self, name, conversation_prefix="cnp"):
        super().__init__(name);
        self.conversation_prefix = conversation_prefix;
        self.sent = [];  # 经手的全部消息，演示时直接打印。
        self.contractors = {};
        self.round_log = [];  # 每轮的投标和结果，测试靠它断言。

    def register(self, *contractor_list):
        # 支持一次登记多个，也支持链式调用。
        for contractor in contractor_list:
            self.contractors[contractor.name] = contractor;
        return self;

    def _record(self, performative, sender, receiver, conversation_id, content):
        # 消息落到发件箱，同时投进对方收件箱。全在进程内完成，没有真的消息队列。
        message = Message(performative, sender, receiver, conversation_id, content);
        self.sent.append(message);
        target = self.contractors.get(receiver);
        if target is not None:
            target.receive(message);
        return message;

    def _send(self, performative, receiver, conversation_id, content):
        # 管理者自己发的消息，发送方固定是自己。
        return self._record(performative, self.name, receiver, conversation_id, content);

    def _collect(self, task, conversation_id, excluded):
        # 按登记顺序逐个发 CFP。离线的直接记超时，不阻塞整轮招标。
        proposals = [];
        refused = [];
        for name, agent in self.contractors.items():
            self._send("CFP", name, conversation_id, {"task": asdict(task)});
            if name in excluded:
                refused.append({"agent": name, "reason": "上一轮执行失败，本轮不参与"});
                continue;
            if not agent.online:
                refused.append({"agent": name, "reason": "离线超时，管理者不再等待"});
                continue;
            proposal = agent.bid(task, conversation_id);
            if proposal is None:
                self._send("REFUSE", name, conversation_id, {"reason": agent.last_refuse_reason});
                refused.append({"agent": name, "reason": agent.last_refuse_reason});
                continue;
            self._record("PROPOSE", name, self.name, conversation_id, asdict(proposal));
            proposals.append(proposal);
        return proposals, refused;

    def _award(self, task, conversation_id, best, proposals):
        # 中标通知和落选通知一起发，避免落选方一直等回执。
        for proposal in proposals:
            if proposal.agent_name == best.agent_name:
                self._send("AWARD", best.agent_name, conversation_id, {"task_id": task.task_id});
            else:
                self._send("REJECT", proposal.agent_name, conversation_id, {"reason": "综合评分低于中标方"});

    def run(self, task):
        # 四步走完一轮。执行失败就把中标者拉黑，下一轮它连标书都不用投。
        excluded = [];
        for attempt in range(V_最大重招标次数 + 1):
            conversation_id = make_conversation_id(self.conversation_prefix, task.task_id);
            proposals, refused = self._collect(task, conversation_id, excluded);
            scored = score_proposals(proposals);
            round_info = {
                "attempt": attempt + 1,
                "conversation_id": conversation_id,
                "proposals": [asdict(p) for p in proposals],
                "refused": refused,
                "scores": [(p.agent_name, s) for p, s in scored],
                "winner": None,
                "result": None,
            };
            if not scored:
                # 没人能接就收手，别对着空气反复招标。
                round_info["result"] = "没有有效标书，本轮流标";
                self.round_log.append(round_info);
                return ExecutionResult(False, f"{task.task_id} 招标失败：没有承包商能承接");
            best = scored[0][0];
            round_info["winner"] = best.agent_name;
            self._award(task, conversation_id, best, proposals);
            result = self.contractors[best.agent_name].execute(task);
            round_info["result"] = result.detail;
            self.round_log.append(round_info);
            if result.success:
                self._send("INFORM", best.agent_name, conversation_id, {"detail": result.detail});
                return result;
            self._send("FAILURE", best.agent_name, conversation_id, {"detail": result.detail});
            excluded.append(best.agent_name);
        return ExecutionResult(False, f"{task.task_id} 连续多轮执行失败，合同终止");


class ContractorAgent(Agent):
    # 承包商。默认只能接“通用”任务，子类用 capabilities 声明自己的活。
    def __init__(self, name, capabilities=None):
        super().__init__(name);
        self.capabilities = set(capabilities or ["通用"]);
        self.online = True;  # 离线等同于投标超时。
        self.available = True;  # 手头有没有活。
        self.last_refuse_reason = "";
        self.subcontractors = [];  # 分包时挂下一层的候选承包商。

    def bid(self, task, conversation_id):
        # 先过能力和负载，再让子类报价。
        if task.kind not in self.capabilities:
            self.last_refuse_reason = f"不具备 {task.kind} 能力";
            return None;
        if not self.available:
            self.last_refuse_reason = "当前负载已满";
            return None;
        return self._make_proposal(task);

    def _make_proposal(self, task):
        # 默认标书很保守，实际场景基本都要覆盖。
        return Proposal(self.name, 1.0, 1.0, 0.9, "按标准流程执行");

    def _do_work(self, task):
        # 真正干活的地方，基类只模拟瞬时完成。
        return ExecutionResult(True, f"{self.name} 完成 {task.task_id}");

    def _subcontract(self, task, started):
        # 承包商切角色：子任务重新招标，逐层往下拆。
        child_manager = ManagerAgent(f"{self.name}-分包管理员", conversation_prefix="sub");
        child_manager.register(*self.subcontractors);
        details = [];
        for subtask in task.subtasks:
            outcome = child_manager.run(subtask);
            if not outcome.success:
                return ExecutionResult(False, f"子任务 {subtask.task_id} 分包失败：{outcome.detail}");
            details.append(outcome.detail);
        return ExecutionResult(True, "；".join(details), round(time.time() - started, 3));

    def execute(self, task):
        # 有子任务就分包，没有就自己干。分包失败不抛异常，原样往上报。
        started = time.time();
        self.available = False;
        if task.subtasks:
            result = self._subcontract(task, started);
        else:
            result = self._do_work(task);
        result.elapsed = round(time.time() - started, 3);
        self.available = True;
        return result;
