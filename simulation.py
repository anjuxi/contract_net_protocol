from agents import ContractorAgent;
from protocol import Task, ExecutionResult, Proposal;

V_每米耗电 = 0.05;  # 每走一米掉多少电，按百分比算。
V_基础装卸耗时 = 4.0;  # 取货加卸货的固定时间，跟距离无关。
V_空闲能耗占比 = 0.2;  # 空驶按两成成本计入，不然标书之间拉不开差距。


class AGV(ContractorAgent):
    # 一台搬运小车。载重和电量决定它能不能接，位置和速度决定它报价多少。
    def __init__(self, name, position, battery=100.0, payload_limit=50.0, speed=1.2):
        super().__init__(name, capabilities=["搬运"]);
        self.position = position;
        self.battery = battery;
        self.payload_limit = payload_limit;
        self.speed = speed;
        self.injected_fault = False;  # 演示用的故障开关，打开后下一次执行必失败。
        self.traveled = 0.0;  # 累计里程，跑完看一眼。

    @staticmethod
    def distance(point_a, point_b):
        # 巷道横平竖直，曼哈顿距离最贴近实际。
        return round(abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1]), 2);

    @staticmethod
    def read_task(task):
        # 任务参数缺字段会直接 KeyError，这是故意的，早失败好排查。
        payload = task.payload;
        return payload["pickup"], payload["dropoff"], payload["weight"];

    def bid(self, task, conversation_id):
        # 载重和电量是硬约束，过不了就拒，别让评标层再筛一遍。
        if task.kind != "搬运":
            # 非搬运任务交给基类做能力匹配，避免误读任务参数。
            return super().bid(task, conversation_id);
        pickup, dropoff, weight = self.read_task(task);
        if weight > self.payload_limit:
            self.last_refuse_reason = f"载重不足：需要 {weight}kg，上限 {self.payload_limit}kg";
            return None;
        distance = self.distance(self.position, pickup) + self.distance(pickup, dropoff);
        if distance * V_每米耗电 > self.battery:
            self.last_refuse_reason = "剩余电量不够跑完全程";
            return None;
        return super().bid(task, conversation_id);

    def _make_proposal(self, task):
        # 空驶一段、载货一段，折成耗时和耗电。成功率简单按电量线性折算。
        if task.kind != "搬运":
            # 分包类任务不跑路线，报个统筹价就行。
            eta = round(2.0 + len(task.subtasks), 2);
            plan = f"接单后拆分 {len(task.subtasks)} 个子任务再招标";
            return Proposal(self.name, eta, 0.5, 0.9, plan);
        pickup, dropoff, weight = self.read_task(task);
        empty_distance = self.distance(self.position, pickup);
        loaded_distance = self.distance(pickup, dropoff);
        total_distance = empty_distance + loaded_distance;
        eta = round(total_distance / self.speed + V_基础装卸耗时, 2);
        cost = round((empty_distance * V_空闲能耗占比 + loaded_distance) * V_每米耗电, 2);
        success_rate = round(min(0.99, 0.8 + self.battery / 500), 2);
        plan = f"空驶 {empty_distance}m 取货，再走 {loaded_distance}m 送达";
        return Proposal(self.name, eta, cost, success_rate, plan);

    def _do_work(self, task):
        # 扣电量、挪坐标。注意故障注入只生效一次，免得测试里反复翻车。
        pickup, dropoff, weight = self.read_task(task);
        if self.injected_fault:
            self.injected_fault = False;
            return ExecutionResult(False, f"{self.name} 途中驱动故障，任务未完成");
        distance = self.distance(self.position, pickup) + self.distance(pickup, dropoff);
        self.battery = round(max(0.0, self.battery - distance * V_每米耗电), 2);
        self.position = dropoff;
        self.traveled = round(self.traveled + distance, 2);
        cargo = task.payload.get("cargo", "物料");
        return ExecutionResult(True, f"{self.name} 送达{cargo}，行驶 {distance}m，剩余电量 {self.battery}%");


def build_warehouse():
    # 三台 AGV 的初始状态照搬博文的例子：一台离得近、一台载重高、一台载重不够。
    agv_1 = AGV("AGV-1", (10, 10), battery=85.0, payload_limit=60.0, speed=1.5);
    agv_2 = AGV("AGV-2", (35, 30), battery=70.0, payload_limit=80.0, speed=1.2);
    agv_3 = AGV("AGV-3", (60, 60), battery=95.0, payload_limit=30.0, speed=1.0);
    return [agv_1, agv_2, agv_3];


def make_transport_task(task_id, pickup, dropoff, weight, cargo="物料"):
    # 生成一张搬运单，字段固定成 AGV 能直接读的格式。
    payload = {"pickup": pickup, "dropoff": dropoff, "weight": weight, "cargo": cargo};
    return Task(task_id=task_id, kind="搬运", payload=payload);
