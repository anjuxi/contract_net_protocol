import unittest;
from agents import ManagerAgent;
from protocol import Proposal, Task, evaluate_proposals, score_proposals;
from simulation import build_warehouse, make_transport_task;


class TestEvaluate(unittest.TestCase):
    # 只测打分逻辑，不涉及 Agent。
    def test_capacity_false_is_filtered(self):
        # 硬约束不满足的标书，评标时直接出局。
        proposals = [
            Proposal("甲", eta=5, cost=5, success_rate=0.9, plan="快", capacity_ok=False),
            Proposal("乙", eta=10, cost=8, success_rate=0.9, plan="慢"),
        ];
        self.assertEqual(evaluate_proposals(proposals).agent_name, "乙");

    def test_lower_eta_wins_when_other_fields_equal(self):
        # 其他指标打平时，耗时短的排前面。
        proposals = [
            Proposal("甲", eta=20, cost=5, success_rate=0.9, plan="A"),
            Proposal("乙", eta=10, cost=5, success_rate=0.9, plan="B"),
        ];
        self.assertEqual(score_proposals(proposals)[0][0].agent_name, "乙");

    def test_empty_proposals_return_none(self):
        self.assertIsNone(evaluate_proposals([]));


class TestContractNet(unittest.TestCase):
    # 每个用例重开仓库，避免上一轮的电量和坐标影响结果。
    def setUp(self):
        self.agvs = build_warehouse();
        self.manager = ManagerAgent("调度中心");
        self.manager.register(*self.agvs);

    def test_basic_tender_closes_contract(self):
        # 正常招标要选出 AGV-1，并且授标、执行、回执的消息都发出来。
        task = make_transport_task("T-1001", (20, 20), (80, 60), weight=40, cargo="电机");
        result = self.manager.run(task);
        self.assertTrue(result.success);
        self.assertEqual(self.manager.round_log[0]["winner"], "AGV-1");
        performatives = {message.performative for message in self.manager.sent};
        self.assertTrue({"CFP", "PROPOSE", "REFUSE", "AWARD", "REJECT", "INFORM"} <= performatives);

    def test_overweight_task_fails_fast(self):
        # 全员超载时一份标书都收不到，应该一轮就结束。
        task = make_transport_task("T-1003", (10, 10), (90, 90), weight=120);
        result = self.manager.run(task);
        self.assertFalse(result.success);
        self.assertEqual(len(self.manager.round_log), 1);
        refused_names = {item["agent"] for item in self.manager.round_log[0]["refused"]};
        self.assertEqual(refused_names, {"AGV-1", "AGV-2", "AGV-3"});

    def test_offline_agent_is_treated_as_timeout(self):
        # 离线 Agent 按超时处理，不能拖住整轮。
        self.agvs[2].online = False;
        task = make_transport_task("T-1004", (20, 20), (80, 60), weight=40);
        self.manager.run(task);
        reasons = [item["reason"] for item in self.manager.round_log[0]["refused"]];
        self.assertTrue(any("离线" in reason for reason in reasons));

    def test_failed_contractor_triggers_retender(self):
        # 中标者失败后，第二轮要排除它，由别人接手。
        task = make_transport_task("T-1002", (15, 70), (85, 20), weight=45);
        probes = [agv.bid(task, "probe") for agv in self.agvs];
        first_winner = evaluate_proposals([p for p in probes if p]);
        next(agv for agv in self.agvs if agv.name == first_winner.agent_name).injected_fault = True;
        result = self.manager.run(task);
        self.assertTrue(result.success);
        self.assertEqual(len(self.manager.round_log), 2);
        self.assertEqual(self.manager.round_log[0]["winner"], first_winner.agent_name);
        self.assertNotEqual(self.manager.round_log[1]["winner"], first_winner.agent_name);

    def test_recursive_subcontracting(self):
        # 组长接单后拆两段再招标，最后把两边结果汇总上报。
        agv_1, agv_2, agv_3 = self.agvs;
        agv_1.capabilities.add("整托");
        agv_1.subcontractors = [agv_2, agv_3];
        task = Task(
            task_id="T-2001",
            kind="整托",
            payload={"cargo": "整托成品"},
            subtasks=[
                make_transport_task("T-2001-1", (5, 5), (50, 50), weight=20, cargo="半托 A"),
                make_transport_task("T-2001-2", (90, 80), (95, 90), weight=15, cargo="半托 B"),
            ],
        );
        result = self.manager.run(task);
        self.assertTrue(result.success);
        self.assertEqual(self.manager.round_log[0]["winner"], "AGV-1");
        self.assertIn("半托 A", result.detail);
        self.assertIn("半托 B", result.detail);


if __name__ == "__main__":
    unittest.main(verbosity=2);
