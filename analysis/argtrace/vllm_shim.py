# find_common_prefix는 vLLM 0.19.1(Apache-2.0, https://github.com/vllm-project/vllm)의 vllm/tool_parsers/utils.py에서 복사했다. NOTICE.md 참고.
"""방법 (b): vLLM 0.19.1 gemma4 파서 파일을 수정 없이(vendor/ 원본 그대로) 로드하기 위한 최소 스텁.

스텁 목록(전부 파서 로직 밖의 의존성):
  regex                                  -> 설치돼 있으면 실제 regex, 없으면 re (패턴이 re 호환)
  vllm.logger.init_logger                -> logging.getLogger
  vllm.entrypoints.chat_utils.make_tool_call_id -> 고정 문자열 생성기
  vllm.entrypoints.openai.*.protocol     -> dataclass 몇 개 (ChatCompletionRequest, DeltaMessage, ToolCall, FunctionCall 등)
  vllm.tokenizers.TokenizerLike          -> object
  vllm.tool_parsers.abstract_tool_parser -> ToolParser 기본 클래스(생성자·vocab·adjust_request만) — 원본 41~70행과 같은 동작
  vllm.tool_parsers.utils.find_common_prefix -> 원본 32~52행 복사 (스트리밍 경로에서만 사용)
  vllm.reasoning.abs_reasoning_parsers.ReasoningParser -> 생성자·vocab만 (원본 25~40행과 같은 동작)
실제로 로직이 있는 파일(gemma4_tool_parser.py, gemma4_reasoning_parser.py, basic_parsers.py)은 vendor/에서 바이트 그대로 exec 한다.
"""
import importlib.util, logging, os, sys, types
from dataclasses import dataclass, field
from functools import cached_property

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(HERE, "vendor")


def _mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


@dataclass
class FunctionCall:
    name: str = ""
    arguments: str = ""


@dataclass
class ToolCall:
    function: FunctionCall = None
    type: str = "function"
    id: str = ""


@dataclass
class ExtractedToolCallInformation:
    tools_called: bool = False
    tool_calls: list = field(default_factory=list)
    content: str | None = None


class _Any:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def model_dump(self, **kw):
        return dict(self.__dict__)


class DeltaMessage(_Any):
    def __init__(self, content=None, reasoning=None, tool_calls=None, **kw):
        super().__init__(content=content, reasoning=reasoning, tool_calls=tool_calls, **kw)


class ChatCompletionRequest(_Any):
    def __init__(self, tools=None, tool_choice="auto", **kw):
        super().__init__(tools=tools, tool_choice=tool_choice, skip_special_tokens=True, **kw)


class ToolParser:
    def __init__(self, tokenizer, tools=None):
        self.prev_tool_call_arr, self.current_tool_id = [], -1
        self.current_tool_name_sent, self.streamed_args_for_tool = False, []
        self.model_tokenizer, self.tools = tokenizer, tools

    @cached_property
    def vocab(self):
        return self.model_tokenizer.get_vocab()

    def adjust_request(self, request):
        return request


class ReasoningParser:
    def __init__(self, tokenizer, *a, **k):
        self.model_tokenizer = tokenizer

    @cached_property
    def vocab(self):
        return self.model_tokenizer.get_vocab()


def find_common_prefix(s1, s2):
    p = ""
    for i in range(min(len(s1), len(s2))):
        if s1[i] != s2[i]:
            break
        p += s1[i]
    return p


class FakeTokenizer:
    """특수 토큰 id만 가진 가짜 토크나이저 (파서 생성자가 vocab에서 id를 찾기 때문)."""
    _V = {"<|tool_call>": 48, "<tool_call|>": 49, "<|channel>": 50, "<channel|>": 51,
          '<|"|>': 52, "<|turn>": 105, "<turn|>": 106, "<|tool_response>": 107}

    def get_vocab(self):
        return dict(self._V)


def _load(path_name, mod_name):
    spec = importlib.util.spec_from_file_location(mod_name, os.path.join(VENDOR, path_name))
    m = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = m
    spec.loader.exec_module(m)
    return m


_LOADED = {}


def load():
    if _LOADED:
        return _LOADED
    if os.environ.get("ARGTRACE_REAL"):
        # 방법 (a): 설치된 실제 vllm 0.19.1 패키지의 클래스를 그대로 사용 (스텁 없음)
        import vllm.tool_parsers.gemma4_tool_parser as _t
        import vllm.reasoning.gemma4_reasoning_parser as _r
        _LOADED.update(tool=_t, reasoning=_r)
        return _LOADED
    try:
        import regex  # noqa
    except ImportError:
        import re as _re
        sys.modules["regex"] = _re
    for n in ["vllm", "vllm.entrypoints", "vllm.entrypoints.openai", "vllm.entrypoints.openai.chat_completion",
              "vllm.entrypoints.openai.responses", "vllm.reasoning", "vllm.tool_parsers"]:
        _mod(n)
    _mod("vllm.logger", init_logger=logging.getLogger)
    _mod("vllm.entrypoints.chat_utils", make_tool_call_id=lambda: "call_stub")
    _mod("vllm.entrypoints.openai.chat_completion.protocol", ChatCompletionRequest=ChatCompletionRequest)
    _mod("vllm.entrypoints.openai.responses.protocol", ResponsesRequest=_Any)
    _mod("vllm.entrypoints.openai.engine", )
    _mod("vllm.entrypoints.openai.engine.protocol", DeltaFunctionCall=_Any, DeltaMessage=DeltaMessage,
         DeltaToolCall=_Any, ExtractedToolCallInformation=ExtractedToolCallInformation,
         FunctionCall=FunctionCall, ToolCall=ToolCall)
    _mod("vllm.tokenizers", TokenizerLike=object)
    _mod("vllm.tool_parsers.abstract_tool_parser", Tool=object, ToolParser=ToolParser)
    _mod("vllm.tool_parsers.utils", find_common_prefix=find_common_prefix)
    _mod("vllm.reasoning.abs_reasoning_parsers", ReasoningParser=ReasoningParser)
    _LOADED["tool"] = _load("gemma4_tool_parser.py", "vllm.tool_parsers.gemma4_tool_parser")
    _LOADED["basic"] = _load("basic_parsers.py", "vllm.reasoning.basic_parsers")
    _LOADED["reasoning"] = _load("gemma4_reasoning_parser.py", "vllm.reasoning.gemma4_reasoning_parser")
    return _LOADED


def parse_nonstream(raw, tools=None):
    """실제 Gemma4ToolParser.extract_tool_calls(비스트리밍; 하네스 경로) -> [(name, args_dict)], content"""
    import json
    L = load()
    p = L["tool"].Gemma4ToolParser(FakeTokenizer())
    out = p.extract_tool_calls(raw, ChatCompletionRequest(tools=tools or [1]))
    return [(c.function.name, json.loads(c.function.arguments)) for c in out.tool_calls], out.content


def parse_args(args_str):
    return load()["tool"]._parse_gemma4_args(args_str)


def serve_pipeline(raw):
    """vLLM 비스트리밍 서빙 경로 재현: reasoning parser -> (content에서) tool parser. -> (reasoning, content, calls)"""
    L = load()
    rp = L["reasoning"].Gemma4ReasoningParser(FakeTokenizer())
    reasoning, content = rp.extract_reasoning(raw, ChatCompletionRequest())
    calls = []
    if content:
        calls, content = parse_nonstream(content)
    return reasoning, content, calls
