from agents import ManagerAgent;
from protocol import Task, evaluate_proposals;
from simulation import build_warehouse, make_transport_task;

V_分隔线 = "——" * 50;


def print_header(title):
    # 场景之间留点空白，输出不至于糊成一片。
    print(f"\n{V_分隔线}");
    print(title);
    print(V_分隔线);


def show_round(manager):
    # 把招标记录摊开打印，方便对着四步流程核对。
    for round_info in manager.round_log:
        print(f"第 {round_info['attempt']} 轮招标，会话编号 {round_info['conversation_id']}！");
        for item in round_info["refused"]:
            print(f"  {item['agent']} 放弃投标：{item['reason']}！");
        for proposal in round_info["proposals"]:
            print(
                f"  {proposal['agent_name']} 投标：{proposal['eta']} 秒，"
                f"耗电 {proposal['cost']}%，自评成功率 {proposal['success_rate']}！"
            );
        for name, score in round_info["scores"]:
            print(f"  评标得分：{name} {score} 分！");
        if round_info["winner"]:
            print(f"  中标承包商：{round_info['winner']}！");
        print(f"  本轮结果：{round_info['result']}！");
    print(f"  这一轮协商共发了 {len(manager.sent)} 条消息！");


def demo_basic_tender():
    # 正常情况：三台车都符合载重，按综合分挑一台。
    print_header("场景一：三台 AGV 抢一张转运单");
    manager = ManagerAgent("调度中心");
    agvs = build_warehouse();
    manager.register(*agvs);
    task = make_transport_task("T-1001", (20, 20), (80, 60), weight=40, cargo="电机总成");
    result = manager.run(task);
    show_round(manager);
    print(f"最终结果：{result.detail}！");


def demo_retender():
    # 让预定中标者先坏一次，看管理者怎么排除它、换人接手。
    print_header("场景二：中标车半路故障，重新招标");
    manager = ManagerAgent("调度中心", conversation_prefix="retry");
    agvs = build_warehouse();
    manager.register(*agvs);
    task = make_transport_task("T-1002", (15, 70), (85, 20), weight=45, cargo="减速器");
    # 先空跑一遍投标，判断正常情况下谁会中标，再给这位注入故障。
    probes = [agv.bid(task, "probe") for agv in agvs];
    winner = evaluate_proposals([proposal for proposal in probes if proposal]);
    winner_agv = next(agv for agv in agvs if agv.name == winner.agent_name);
    winner_agv.injected_fault = True;
    print(f"预演结果：{winner.agent_name} 本来是中标者，现在模拟它途中故障！");
    result = manager.run(task);
    show_round(manager);
    print(f"最终结果：{result.detail}！");


def demo_no_bidder():
    # 120kg 超过所有车的载重上限，标书一份都收不到。
    print_header("场景三：全员拒标，任务流标");
    manager = ManagerAgent("调度中心", conversation_prefix="empty");
    agvs = build_warehouse();
    manager.register(*agvs);
    task = make_transport_task("T-1003", (10, 10), (90, 90), weight=120, cargo="整机机架");
    result = manager.run(task);
    show_round(manager);
    print(f"最终结果：{result.detail}！");


def demo_subcontract():
    # AGV-1 多挂一项“整托”能力，接单后切管理者身份，把两段路再招标。
    print_header("场景四：整托任务分包给两台 AGV");
    manager = ManagerAgent("调度中心", conversation_prefix="lead");
    agv_1, agv_2, agv_3 = build_warehouse();
    agv_1.capabilities.add("整托");
    agv_1.subcontractors = [agv_2, agv_3];
    manager.register(agv_1, agv_2, agv_3);
    main_task = Task(
        task_id="T-2001",
        kind="整托",
        payload={"cargo": "整托成品"},
        subtasks=[
            make_transport_task("T-2001-1", (5, 5), (50, 50), weight=20, cargo="半托 A"),
            make_transport_task("T-2001-2", (90, 80), (95, 90), weight=15, cargo="半托 B"),
        ],
    );
    result = manager.run(main_task);
    show_round(manager);
    print(f"最终结果：{result.detail}！");


def main():
    # 四个场景依次跑，最后给个总结。
    demo_basic_tender();
    demo_retender();
    demo_no_bidder();
    demo_subcontract();
    print(f"\n{V_分隔线}");
    print("✅ 四个场景跑完了，招标、投标、评标、执行、重招标都走过一遍！");


if __name__ == "__main__":
    main();
