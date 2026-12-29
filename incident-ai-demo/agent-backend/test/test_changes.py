import unittest
from unittest.mock import patch
from types import SimpleNamespace
from google.genai import types
from utils import changes as c

ROW = dict(number="INC123", sys_id="a"*32, sys_mod_count="0", short_description="Test")


class Changes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(user_id="test", session=SimpleNamespace(id="one"))
        self.read = self.enterContext(patch.object(c, "lookup", return_value=[ROW]))
        self.write = self.enterContext(patch.object(c.requests, "request"))
        self.enterContext(patch.dict(c.os.environ, SERVICENOW_URL="https://example.invalid",
                                     SERVICENOW_USER="test", SERVICENOW_PASSWORD="test"))
        c._pending.clear()

    def preview(self, action="update", **fields):
        result = c.preview_incident_change(action,self.ctx,"" if action=="create" else "INC123",**fields)
        self.write.assert_not_called()
        return result["preview"]["command"]

    async def send(self,text):
        self.ctx.user_content=types.Content(role="user",parts=[types.Part(text=text)])
        return (await c.handle_confirmation(self.ctx)).parts[0].text

    async def test_unassign_once(self):
        cmd=self.preview(assignee="unassign",status="In Progress")
        self.write.return_value.status_code=200
        self.write.return_value.json.return_value={"result":dict(ROW, assigned_to="", state="2")}
        self.assertIn("accepted",await self.send(cmd))
        await self.send(cmd)
        self.write.assert_called_once()
        self.assertEqual(self.write.call_args.args[0],"PATCH")
        self.assertEqual(self.write.call_args.kwargs["json"],{"assigned_to":"","state":"2"})

    async def test_wrong_chat_cancel_and_expiry(self):
        cmd=self.preview("delete")
        self.ctx.session.id="two"
        await self.send(cmd)
        self.ctx.session.id="one"
        await self.send("cancel")
        await self.send(cmd)
        cmd=self.preview("delete")
        with patch.object(c.time,"monotonic",return_value=10**12):
            await self.send(cmd)
        self.write.assert_not_called()

    async def test_changed_ticket(self):
        cmd=self.preview("delete")
        self.read.return_value=[dict(ROW,sys_mod_count="1")]
        self.assertIn("changed",await self.send(cmd))
        self.write.assert_not_called()

    async def test_create_delete(self):
        cmd=self.preview("create",short_description="Test")
        self.write.return_value.status_code=201
        self.write.return_value.json.return_value={"result":ROW}
        self.assertIn("INC123",await self.send(cmd))
        self.assertEqual(self.write.call_args.args[0],"POST")
        self.write.reset_mock()
        cmd=self.preview("delete")
        self.write.return_value.status_code=204
        self.assertIn("deletion",await self.send(cmd))
        self.assertEqual(self.write.call_args.args[0],"DELETE")

    async def test_assign(self):
        self.read.side_effect=[[ROW],[dict(sys_id="b"*32,name="Test Person",user_name="example")],[ROW]]
        cmd=self.preview(assignee="Test Person")
        self.write.return_value.status_code=403
        self.assertIn("403",await self.send(cmd))
        self.assertEqual(self.write.call_args.kwargs["json"],{"assigned_to":"b"*32})

    def test_invalid_input(self):
        for fields in [dict(status="On Hold"),dict(assignee="x^ORactive=true"),dict(status="unknown")]:
            self.assertIn("error",c.preview_incident_change("update",self.ctx,"INC123",**fields))
        self.read.side_effect=[[ROW],[ROW,ROW]]
        self.assertIn("error",c.preview_incident_change("update",self.ctx,"INC123",assignee="Sam"))
        self.write.assert_not_called()

    async def test_chat_round_trip(self):
        from google.adk.runners import InMemoryRunner
        from google.adk.models.llm_response import LlmResponse
        from agent import root_agent

        def simulate_request(callback_context, llm_request):
            if any(p.function_response for msg in llm_request.contents for p in msg.parts):
                part = types.Part(text="Review the change")
            else:
                part = types.Part.from_function_call(
                    name="preview_incident_change",
                    args={"action":"update","number":"INC123","assignee":"unassign"})
            return LlmResponse(content=types.Content(role="model", parts=[part]))

        agent = root_agent.model_copy(update={"before_model_callback": simulate_request})
        runner = InMemoryRunner(agent=agent,app_name="incident_agent")
        session = await runner.session_service.create_session(app_name="incident_agent",user_id="test")
        async def turn(text):
            msg = types.Content(role="user",parts=[types.Part(text=text)])
            return [event async for event in runner.run_async(user_id="test",session_id=session.id,new_message=msg)]
        events = await turn("Unassign INC123")
        result = next(p.function_response.response for e in events if e.content
                      for p in e.content.parts if p.function_response)
        self.write.assert_not_called()
        self.write.return_value.status_code=200
        self.write.return_value.json.return_value={"result":dict(ROW,assigned_to="")}
        events = await turn(result["preview"]["command"])
        self.assertIn("accepted",events[-1].content.parts[0].text)
        self.write.assert_called_once()
        await runner.close()
