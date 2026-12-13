import json
from pathlib import Path
import subprocess
import sys
import unittest

scripts = Path(__file__).resolve().parents[1]/"skills/chinese-writer/scripts"
sys.path.insert(0,str(scripts))
from express_client import ExpressClient, delivery_input, scene_arguments, scene_tools
from writer import prepare, dispatch, prompt


class PublicPackage(unittest.TestCase):
    def test_barrage(self):
        ctx=dict(scene="弹幕",request="接话",reply_to=1,turns=[dict(name="甲",text="很快")])
        allowed=["edit","reply"]
        body=prepare(ctx,"chat",allowed,"auto")
        self.assertNotIn("回复序号",json.loads(body["task"]))
        client=ExpressClient()
        client.express=lambda **kwargs:kwargs
        call=dict(type="tool_use",name="reply_chinese",input=dict(intent="接话"))
        req=dispatch(client,dict(context=ctx,call=call),allowed)
        self.assertNotIn("reply_to",req)
        self.assertEqual(ctx["reply_to"],1)
        ctx["turns"].append(dict(name="乙",text="好慢"))
        with self.assertRaises(ValueError):
            dispatch(client,dict(context=ctx,call=call),allowed)

    def test_prompt(self):
        obj = prompt(dict(scene="小说", request="接着写。"))
        self.assertFalse(obj["local_model_called"])
        self.assertEqual([m["role"] for m in obj["messages"]],["system","user"])
        self.assertNotIn("tools",obj)
        with self.assertRaises(ValueError):
            prompt(dict(scene="小说", request="写", turns=""))

    def test_dispatch(self):
        client=ExpressClient()
        client.express=lambda **kwargs:kwargs
        context=dict(scene="评论",request="回他",speaker="我",reply_to=1,
                     turns=[dict(name="甲",text="要出门吗")])
        call=dict(type="tool_use",name="reply_chinese",input=dict(intent="说今天不去"))
        msg=dict(context=context,call=call)
        ans=dispatch(client,msg,["reply"])
        self.assertEqual(ans["turns"], context["turns"])
        self.assertNotIn("request",ans)
        self.assertIn("request",context)
        with self.assertRaises(ValueError):
            dispatch(client,msg,["edit"])
        call["input"]["url"]="http://localhost:1"
        with self.assertRaises(ValueError):
            dispatch(client,msg,["reply"])

    def test_loopback(self):
        for url in ("https://example.org","http://user@localhost:8800","http://127.0.0.1:8/start"):
            with self.assertRaises(ValueError):
                ExpressClient(url)
        self.assertEqual(ExpressClient().url,"http://127.0.0.1:8790")

    def test_prepare(self):
        item = dict(scene="群聊", request="回第二句。", speaker="我",reply_to=2,
                    turns=[{"name":"A","text":"早"},{"name":"B","text":"到了吗"}])
        for protocol in ("chat","messages","responses"):
            r=prepare(item,protocol,["edit","reply"],"auto")
            self.assertEqual(len(r["tools"]),2)
            self.assertEqual(json.loads(r["task"])["回复序号"],2)
        with self.assertRaises(ValueError):
            prepare(dict(item,url="http://example.org"),"chat",["reply"],"auto")

    def test_authorization(self):
        command=dict(type="function_call",name="reply_chinese",arguments='{"intent":"说我在楼下"}')
        with self.assertRaises(ValueError):
            scene_arguments(command,scene="聊天")
        command["arguments"]='{"intent":"你好","reply_to":1}'
        with self.assertRaises(ValueError):
            scene_arguments(command,scene="聊天",allowed=("reply",))
        command["arguments"]='{"intent":"你好","intent":"明天"}'
        with self.assertRaises(ValueError):
            scene_arguments(command,scene="聊天",allowed=("reply",))

    def test_preserve_source(self):
        c=ExpressClient()
        def no_network(**kwargs):
            self.fail("must skip this response")
        c.express=no_network
        item=dict(choices=[dict(finish_reason="stop",message=dict(role="assistant",content="正文"))])
        self.assertIs(c.refine(item,structured=True)[0],item)
        for text in ("{\"a\":1}", "<think>...","~~~py\npass\n~~~"):
            item["choices"][0]["message"]["content"]=text
            self.assertEqual(c.refine(item)[0],item)
        item["choices"][0]["message"]["content"]="周四，先不发。"
        c.express=lambda **k:dict(status="edited",text="现在发。")
        self.assertIs(c.refine(item,keep=["周四"])[0],item)

    def test_cli(self):
        command=[sys.executable,str(scripts/"writer.py"),"prepare"]
        out=subprocess.run(command,input=json.dumps(dict(scene="说明",request="写个例子")).encode(),capture_output=True)
        self.assertEqual(json.loads(out.stdout)["tools"][0]["function"]["name"],"edit_chinese")
        bad=subprocess.run(command,input=b'{"scene":"1","scene":"2"}',capture_output=True)
        self.assertNotEqual(bad.returncode,0)
        self.assertEqual(json.loads(bad.stdout)["status"],"invalid_request")


if __name__ == "__main__":
    unittest.main()
