from __future__ import annotations

import asyncio

from .esl import ESL

_ANSWER = "CHANNEL_ANSWER"
_HANGUP = "CHANNEL_HANGUP_COMPLETE"


def parse_nodes(value: str) -> list[tuple[str, int]]:
    """解析 `host:port,host:port` 为节点列表。"""
    nodes: list[tuple[str, int]] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        host, _, port = part.rpartition(":")
        if not host or not port:
            raise ValueError(f"非法 FS 节点 {part!r}，应为 host:port")
        nodes.append((host, int(port)))
    return nodes


class FSPool:
    """多 FreeSWITCH 节点：合并事件流 + 按 call_id 路由 API 命令。

    每个节点两条 ESL 连接（事件 + 命令，命令连接独立避免帧竞争）。
    call_id→节点 由 CHANNEL_ANSWER 事件来源维护，挂断时清理；单节点
    掉线只影响其自身通话，其余节点继续服务（与 Kamailio OPTIONS 摘除配合）。
    """

    def __init__(self, nodes: list[tuple[str, int]], password: str = "ClueCon"):
        self._nodes = nodes
        self._password = password
        self._events: dict[tuple[str, int], ESL] = {}
        self._api: dict[tuple[str, int], ESL] = {}
        self._call_node: dict[str, tuple[str, int]] = {}

    async def connect(self) -> None:
        for node in self._nodes:
            ev = ESL(node[0], node[1], self._password)
            await ev.connect()
            await ev.subscribe(_ANSWER, _HANGUP)
            self._events[node] = ev
            api = ESL(node[0], node[1], self._password)
            await api.connect()
            self._api[node] = api

    async def events(self):
        """合并所有节点的事件流；退出时取消各泵任务。"""
        queue: asyncio.Queue[dict] = asyncio.Queue()
        tasks = [
            asyncio.create_task(self._pump(node, esl, queue))
            for node, esl in self._events.items()
        ]
        try:
            while True:
                yield await queue.get()
        finally:
            for t in tasks:
                t.cancel()

    async def _pump(self, node: tuple[str, int], esl: ESL, queue: asyncio.Queue) -> None:
        async for event in esl.events():
            uuid = event.get("Unique-ID")
            name = event.get("Event-Name")
            if name == _ANSWER and uuid:
                self._call_node[uuid] = node
            elif name == _HANGUP and uuid:
                self._call_node.pop(uuid, None)
            await queue.put(event)

    async def api(self, call_id: str, command: str) -> str:
        node = self._call_node.get(call_id)
        if node is None:
            raise RuntimeError(f"通话 {call_id} 未关联到任何 FreeSWITCH 节点")
        return await self._api[node].api(command)
