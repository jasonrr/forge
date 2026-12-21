"""A stand-in Codex app-server for tests: JSON-RPC over WebSocket on a Unix socket (as codex app-server --listen unix://
serves it), answering from the `server` state of one case of tests/contract/inbox/cases.json ("codex_client"), and
recording every message the client sends. It fails closed: a method outside the contract's table, or params whose keys
differ from it, gets an error answer and is kept in .bad. Meanings of the state keys: the README's "Cases" line."""
import json
import threading

from websockets.sync.server import unix_serve

CONTRACT = {  # the contract's table: every method a client may send, with every key of its params
    "initialize": {"clientInfo", "capabilities"}, "thread/read": {"threadId"},
    "thread/turns/list": {"threadId", "limit"}, "turn/start": {"threadId", "input"},
    "turn/steer": {"threadId", "expectedTurnId", "input"}, "turn/interrupt": {"threadId", "turnId"},
    "thread/resume": {"threadId"},
    "thread/queue/add": {"threadId", "clientUserMessageId", "input"}}
OTHER = 50  # the id of the unrelated request of this server (a file change approval), which nobody may answer


class Fake:
    def __init__(self, path, state, thread):
        self.state = dict(state)  # a copy: "then" and "other_request" change it, and a case runs more than once
        self.thread, self.seen, self.bad, self.asked = thread, [], [], set()
        self.server = unix_serve(self.handle, str(path))
        self.loop = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.loop.start()

    def close(self):
        self.server.shutdown()
        self.loop.join(5)

    def reply(self, ws, message):
        """The answer to a request, after the notifications the case asks for."""
        for n in range(self.state.get("noise", 0)):
            ws.send(json.dumps({"method": "thread/status/changed", "params": {"threadId": self.thread, "n": n}}))
        ws.send(json.dumps(message))

    def handle(self, ws):
        for raw in ws:
            message = json.loads(raw)
            self.seen.append(message)
            method, ident = message.get("method"), message.get("id")
            if method is None:  # the client's answer to a request of this server
                if (set(message) != {"id", "result"} or not isinstance(message["result"], dict)
                        or set(message["result"]) != {"decision"} or ident not in self.asked):
                    self.bad.append(message)
                elif not self.state.get("unresolved"):
                    ws.send(json.dumps({"method": "serverRequest/resolved",
                                        "params": {"threadId": self.thread, "requestId": ident}}))
                continue
            if message == {"method": "initialized"}:
                continue
            params = message.get("params")
            if (method not in CONTRACT or ident is None or set(message) != {"id", "method", "params"}
                    or not isinstance(params, dict) or set(params) != CONTRACT[method]):
                self.bad.append(message)
                if ident is not None:
                    ws.send(json.dumps({"id": ident, "error": {"code": -32600, "message": "not in the contract"}}))
                continue
            if method == self.state.get("drop"):
                ws.close()  # took the request, and goes without an answer
                return
            if method in self.state.get("silent", ()):
                continue
            if method == "thread/read" and self.state.pop("other_request", False):
                ws.send(json.dumps({"id": OTHER, "method": "item/fileChange/requestApproval", "params": {
                    "threadId": self.thread, "turnId": self.state.get("turn"), "itemId": "patch-1"}}))
            if method in self.state.get("errors", {}):
                text = self.state["errors"][method].replace("<thread>", self.thread)
                self.reply(ws, {"id": ident, "error": {"code": -32600, "message": text}})
                continue
            self.reply(ws, {"id": ident, "result": self.result(method, params)})
            if method == "thread/read" and "then" in self.state:
                self.state.update(self.state.pop("then"))
            if method == "thread/resume":
                for index, request in enumerate(self.state.get("pending", [])):
                    self.asked.add(index)
                    ws.send(json.dumps({"id": index, "method": "item/commandExecution/requestApproval", "params": {
                        "threadId": self.thread, "turnId": self.state.get("turn"), **request}}))

    def result(self, method, params):
        status = self.state["status"]
        if method == "initialize":
            return {"userAgent": "fake"}
        if method in ("thread/read", "thread/resume"):
            flags = {"activeFlags": self.state.get("flags", [])} if status == "active" else {}
            return {"thread": {"id": params["threadId"], "status": {"type": status, **flags}, "turns": []}}
        if method == "thread/turns/list":
            turn = self.state.get("turn")
            done = "inProgress" if status == "active" else "completed"
            rows = [{"id": turn, "status": self.state.get("turn_status", done), "items": []}] if turn else []
            return {"data": rows, "nextCursor": None}
        if method == "turn/start":
            return {"turn": {"id": "t-new", "status": "inProgress", "items": []}}
        if method == "turn/steer":
            return {"turnId": params["expectedTurnId"]}
        if method == "thread/queue/add":
            return {"queuedSubmission": {"id": "q-1", "input": params["input"],
                                         "clientUserMessageId": params["clientUserMessageId"]}}
        return {}  # turn/interrupt
