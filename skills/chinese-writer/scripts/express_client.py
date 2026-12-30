"""Standard library client for a local final-expression tool.

The host owns the conversation history, permitted actions, and endpoint.
"""
from copy import deepcopy
import json
from math import isfinite
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

NAME = "express_chinese"
DEFAULT_URL = "http://127.0.0.1:8790"
TALK = ("聊天","群聊","评论","弹幕","角色","游戏","文学","影视")
PROSE = ("写作","小说","随笔","工作","说明","技术")
SCENES = TALK + PROSE
MODES = ("edit","reply","write")
DESCRIPTION = (
    "生成可直接展示的中文。需要保留既定答案、承诺、事实或立场时用 edit，给完整草稿。"
    "自由接话或评论用 reply，原创写作用 write。这两种只写意图，留空草稿。"
    "仅提交公开内容，不含推理过程。工具结果直接交给用户。"
)
FIELDS = {
    "mode":{"type":"string","enum":list(MODES)},
    "scene":{"type":"string","enum":list(SCENES)},
    "draft":{"type":"string","description":"edit 的完整自然语言答复，其他模式给空字符串。"},
    "intent":{"type":"string","description":"简述给谁说、想表达什么、有什么要求。edit 可留空。"},
    "keep":{"type":"array","items":{"type":"string"},
            "description":"确实需要逐字保留的片段，不需要时传空数组。"},
}


def tool_schema(protocol="chat"):
    """Tool definition for Chat Completions, Responses or Messages."""
    params=dict(type="object",properties=deepcopy(FIELDS),required=list(FIELDS),additionalProperties=False)
    spec=dict(name=NAME,description=DESCRIPTION,parameters=params,strict=True)
    if protocol=="chat":
        return {"type":"function","function":spec}
    if protocol=="responses":
        return {"type":"function",**spec}
    if protocol=="messages":
        return dict(name=NAME,description=DESCRIPTION,input_schema=params)
    raise ValueError("Unknown tool protocol")


SPLIT={
    "edit":("edit_chinese","你已决定说什么。交给编辑器润色完整答案，保持事实、立场和语义。","draft",
            "拟发出的全部正文。不带任务说明和聊天记录。"),
    "reply":("reply_chinese","允许自由接话、评论、弹幕或扮演角色时，按意图生成一句话。","intent",
             "要求和说话意图，说明不能改变的事实与限制。不要代写对话。"),
    "write":("write_chinese","用户要原创片段或作品时，请作者直接动笔。","intent",
             "完整创作要求，包括人物、事件、视角、篇幅与限制。"),
}


def delivery_instruction(style="required"):
    """Instructions for the ordinary API model, independent of any particular evaluation."""
    common=("你在替用户拟一条可以直接交给对方的正文。先分清谁在说话、谁在听，按用户指定的立场说。"
            "历史中出现的问题只代表有人问过。没有明确依据的答复、办妥的事情、承诺和原因都不要编造。"
            "关于措辞、字数、不能提及的事项、交付形式的要求，遵守即可，不要写进正文。"
            "只交正文需要的内容。保留原有的否定、条件、不确定性和具体限制。")
    if style=="direct":
        return common+"直接写最终正文，不加引言、标签或说明。"
    if style not in ("auto","required"):
        raise ValueError("Unknown delivery style")
    call=("可以直接交正文，也可以调用一次工具。" if style=="auto" else
          "只调用一次提供的工具，不要输出其他文字。")
    return (call+common+"宿主已给工具传入历史、说话人和回复对象。"
            "已知要说的内容、有事实或立场要传达时，用 edit_chinese，draft 只填完整正文。"
            "接梗、调侃等可以自由发挥的回话可用 reply_chinese。委托原创可用 write_chinese。"
            "后两种在 intent 里写意图和约束。只选择实际提供的工具。")


def delivery_input(scene,request,turns=(),speaker="我",reply_to=None):
    if scene not in SCENES or not isinstance(request,str) or not request.strip():
        raise ValueError("Supply the scene and writing task")
    if reply_to is not None and (type(reply_to) is not int or not 1<=reply_to<=len(turns)):
        raise ValueError("Invalid recipient")
    body={"场景":scene,"任务":request}
    if turns:
        body.update(我方称呼=speaker,既往消息=[{"序号":i,"来自":t["name"],"内容":t["text"]}
                                                   for i,t in enumerate(turns,1)])
        if reply_to:
            body["回复序号"]=reply_to
    return json.dumps(body,ensure_ascii=False,separators=(",",":"))


def scene_tools(allowed=("edit",),protocol="chat"):
    """The host picks the capabilities before sending the upstream request."""
    if (not isinstance(allowed,(tuple,list)) or not allowed or any(k not in SPLIT for k in allowed)
            or len(set(allowed))!=len(allowed)):
        raise ValueError("Expected explicitly permitted methods")
    result=[]
    for k in allowed:
        name,desc,key,hint=SPLIT[k]
        params=dict(type="object",properties={key:{"type":"string","description":hint}},
                    required=[key],additionalProperties=False)
        spec=dict(name=name,description=desc,parameters=params,strict=True)
        if protocol=="chat":
            result.append({"type":"function","function":spec})
        elif protocol=="responses":
            result.append({"type":"function",**spec})
        elif protocol=="messages":
            result.append(dict(name=name,description=desc,input_schema=params))
        else:
            raise ValueError("Unknown tool protocol")
    return result


class Unavailable(RuntimeError):
    """Safe to report without any request body or credentials."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def _strict(pairs):
    data=dict(pairs)
    if len(data)!=len(pairs):
        raise ValueError("Duplicate key")
    return data


def _invalid(_):
    raise ValueError("Non-finite number")


def parse(value):
    return json.loads(value,object_pairs_hook=_strict,parse_constant=_invalid)


def _loopback(url):
    parts=urlsplit(url)
    if (parts.scheme!="http" or parts.hostname not in ("localhost","127.0.0.1","::1")
            or parts.username is not None or parts.password is not None or not parts.port
            or parts.path not in ("","/") or parts.query or parts.fragment or "\\" in url
            or any(ord(c)<33 or ord(c)>126 for c in url)):
        raise ValueError("Use a local HTTP port")
    host="[::1]" if parts.hostname=="::1" else parts.hostname
    return f"http://{host}:{parts.port}"


def _function(call):
    if not isinstance(call,dict):
        raise ValueError("Expected one tool call")
    kind=call.get("type")
    if kind=="tool_use":
        name,args=call.get("name"),call.get("input")
    elif kind in ("function_call","function"):
        fn=call if kind=="function_call" else call.get("function")
        if not isinstance(fn,dict):
            raise ValueError("Invalid function call")
        name,args=fn.get("name"),fn.get("arguments")
        if not isinstance(args,str) or len(args)>210000:
            raise ValueError("Expected serialized arguments")
        try:
            args=parse(args)
        except (ValueError,RecursionError):
            raise ValueError("Malformed function arguments") from None
    else:
        raise ValueError("Unsupported tool type")
    return name,args


def scene_arguments(call,*,scene,allowed=("edit",),keep=()):
    """Only one data field comes from the model. Never accept routing or history from it."""
    name,args=_function(call)
    scene_tools(allowed)
    mode=next((k for k in allowed if name==SPLIT[k][0]),None)
    if mode is None or scene not in SCENES or not isinstance(args,dict):
        raise ValueError("Unrecognized or unauthorized action")
    key=SPLIT[mode][2]
    if set(args)!={key} or not isinstance(args[key],str) or not args[key].strip():
        raise ValueError("Provide exactly the required text argument")
    if (mode=="reply" and scene not in TALK or mode=="write" and scene not in ("写作","小说","随笔")
            or not isinstance(keep,(tuple,list)) or any(not isinstance(s,str) or not s.strip() for s in keep)):
        raise ValueError("Incompatible permissions")
    if mode=="edit" and any(s not in args[key] for s in keep):
        raise ValueError("Upstream draft omitted a protected span")
    return dict(mode=mode,scene=scene,keep=list(keep),**args)


def tool_arguments(call):
    name,args=_function(call)
    if (name!=NAME or not isinstance(args,dict) or set(args)!=set(FIELDS)
            or args.get("mode") not in MODES or args.get("scene") not in SCENES
            or not all(isinstance(args[k],str) for k in ("draft","intent"))
            or not isinstance(args["keep"],list) or not all(isinstance(s,str) for s in args["keep"])):
        raise ValueError("Unknown tool or invalid arguments")
    return deepcopy(args)


def eligible(text):
    if not isinstance(text,str) or not text.strip() or len(text)>100000:
        return False
    t=text.strip()
    if any(mark in t.casefold() for mark in (
            "<think", "</think", "<analysis", "<tool_call", "<|", "|>", chr(96)*3, "~~~", "<?xml")):
        return False
    if t.startswith(("{","[","<")):
        return False
    try:
        json.loads(t)
    except (ValueError,RecursionError):
        return True
    return False


def _protected_terms(keep, *, draft=None):
    """Validate host-owned literal constraints before exposing text to a backend."""
    if (not isinstance(keep, (list, tuple)) or
            any(not isinstance(term, str) or not term.strip() for term in keep)):
        raise ValueError("Expected non-empty protected strings")
    if draft is not None and any(term not in draft for term in keep):
        raise ValueError("Draft omitted a protected span")
    return list(keep)


def _edit_decision(answer, draft, keep):
    """Trust a compatible local service only as a source of candidate edits."""
    status, candidate = answer.get("status"), answer.get("text")
    if status == "edited":
        if not eligible(candidate) or any(candidate.count(term) != draft.count(term) for term in keep):
            return dict(status="fallback", text=draft, reason="invalid_edit")
        return answer
    if status in ("fallback", "unchanged", "bypass") and candidate == draft:
        return answer
    return dict(status="fallback", text=draft, reason="unexpected_edit_decision")


def _visible(response):
    """Find one unannotated final text block. Never extract from tools or thoughts."""
    if not isinstance(response,dict) or response.get("error") or response.get("incomplete_details"):
        return
    if "choices" in response:
        if response.get("object","chat.completion")!="chat.completion":
            return
        choices=response["choices"]
        if not isinstance(choices,list) or len(choices)!=1 or not isinstance(choices[0],dict):
            return
        choice=choices[0]
        if choice.get("finish_reason")!="stop" or choice.get("logprobs") or "delta" in choice:
            return
        msg=choice.get("message")
        if (not isinstance(msg,dict) or msg.get("role")!="assistant"
                or any(msg.get(k) for k in ("tool_calls","function_call","refusal","audio","annotations"))):
            return
        return msg,"content"
    if response.get("type")=="message" and response.get("role")=="assistant":
        if response.get("stop_reason")!="end_turn":
            return
        parts=response.get("content")
        if not isinstance(parts,list) or any(not isinstance(b,dict) or
                b.get("type") not in ("text","thinking","redacted_thinking") for b in parts):
            return
        items=[b for b in parts if b.get("type")=="text"]
        if len(items)==1 and not items[0].get("citations"):
            return items[0],"text"
        return
    if response.get("object")!="response" or response.get("status")!="completed":
        return
    out=response.get("output")
    if not isinstance(out,list) or any(not isinstance(x,dict) or x.get("type") not in
                                       ("message","reasoning") for x in out):
        return
    messages=[m for m in out if m["type"]=="message"]
    if len(messages)!=1:
        return
    message=messages[0]
    if (message.get("role")!="assistant" or message.get("status")!="completed"
            or message.get("phase") not in (None,"final_answer")):
        return
    parts=message.get("content")
    if isinstance(parts,list) and len(parts)==1 and isinstance(parts[0],dict):
        part=parts[0]
        if part.get("type")=="output_text" and not part.get("annotations") and not part.get("logprobs"):
            return part,"text"


class ExpressClient:
    def __init__(self,url=DEFAULT_URL,*,timeout=180.):
        if not isfinite(timeout) or not 0<timeout<=900:
            raise ValueError("Invalid timeout")
        self.url=_loopback(url)
        self.timeout=timeout
        self.opener=build_opener(ProxyHandler({}),NoRedirect())

    def express(self, **kwargs):
        """Return the full decision. status=silent means deliberately send nothing."""
        mode = kwargs.get("mode")
        keep = []
        if mode == "edit":
            draft = kwargs.get("draft")
            if not isinstance(draft, str) or not draft.strip():
                raise ValueError("Supply a complete draft")
            keep = _protected_terms(kwargs.get("keep", ()), draft=draft)
        elif mode in ("reply", "write"):
            keep = _protected_terms(kwargs.get("keep", ()))
        body=json.dumps(kwargs,ensure_ascii=False,allow_nan=False).encode("utf-8")
        if len(body)>768*1024:
            raise ValueError("Oversize expression request")
        request=Request(self.url+"/v1/express",data=body,headers={"Content-Type":"application/json"})
        try:
            with self.opener.open(request,timeout=self.timeout) as r:
                raw=r.read(1024*1024+1)
            if len(raw)>1024*1024:
                raise Unavailable("response_limit")
            answer=parse(raw)
        except HTTPError as exc:
            exc.close()
            if exc.code in (400,413,422):
                raise ValueError("invalid_expression_request") from None
            raise Unavailable("local_http_failure") from None
        except (OSError,URLError,ValueError,RecursionError):
            raise Unavailable("local_service_unavailable") from None
        if not isinstance(answer,dict) or not isinstance(answer.get("text"),str):
            raise Unavailable("malformed_local_response")
        if mode == "edit":
            return _edit_decision(answer, draft, keep)
        if mode in ("reply", "write") and answer.get("status") in ("ok", "direct", "edited"):
            if any(term not in answer["text"] for term in keep):
                return dict(status="invalid", text="", reason="requested_term_missing")
        return answer

    def execute(self,call,*,allowed=MODES,**host):
        """Pass one function call, with trusted context supplied by the host."""
        params=tool_arguments(call)
        if params["mode"] not in allowed or set(host).intersection(FIELDS):
            raise ValueError("Method not authorized by host")
        return self.express(**params,**host)

    def execute_scene(self,call,*,scene,allowed=("edit",),keep=(),**host):
        """Use scene_tools with a trusted local context. The default is editing only."""
        params=scene_arguments(call,scene=scene,allowed=allowed,keep=keep)
        if set(host).intersection(FIELDS):
            raise ValueError("Cannot override tool arguments")
        return self.express(**params,**host)

    def refine(self,response,*,scene="说明",intent="",keep=(),structured=False,**host):
        """Return (response, report). Supply decoded JSON from a completed API request.

        Use structured=True for schema outputs, including plain strings.
        Usage metadata always describes the upstream model.
        """
        if structured:
            return response,dict(status="bypass",reason="structured_output")
        result=deepcopy(response)
        slot=_visible(result)
        if not slot or not eligible(slot[0].get(slot[1])):
            return response,dict(status="bypass",reason="not_a_visible_text_answer")
        container,key=slot
        draft=container[key]
        try:
            keep = _protected_terms(keep, draft=draft)
        except ValueError:
            return response,dict(status="fallback",reason="invalid_protected_spans")
        if "output_text" in result and result["output_text"]!=draft:
            return response,dict(status="bypass",reason="multiple_text_representations")
        try:
            report=self.express(mode="edit",draft=draft,intent=intent,scene=scene,keep=keep,**host)
        except (Unavailable,ValueError):
            return response,dict(status="fallback",reason="expression_failed")
        report = _edit_decision(report, draft, keep)
        if report.get("status")=="edited":
            container[key]=report["text"]
            if "output_text" in result:
                result["output_text"]=report["text"]
            return result,report
        return response,report
