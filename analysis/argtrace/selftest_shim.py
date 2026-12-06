import sys
sys.path.insert(0, "~/kaggle/gemma4-agent/analysis/argtrace")
import vllm_shim as v
D = '<|"|>'
print(v.parse_nonstream('<|tool_call>call:f{a:%sx%s,b:%s y%s}<tool_call|>' % (D, D, D, D)))
raw = '<|tool_call>call:run{file_path:%sscripts/v.py`,skill_name:%snav%s}<tool_call|>' % (D, D, D)
print(v.parse_nonstream(raw))
print(v.serve_pipeline('<|channel>thought\nhmm<tool_call>' ))
print(v.serve_pipeline('<|channel>thought\nhmm<|tool_call>call:f{a:%sx%s}<tool_call|>' % (D, D)))
print(v.serve_pipeline('<|channel>thought\nhmm<channel|><|tool_call>call:f{a:%sx%s}<tool_call|>' % (D, D)))
