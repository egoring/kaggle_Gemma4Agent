# summarize previous range_counts.json compactly
import json
d = json.load(open('~/kaggle/gemma4-agent/results/external_survey/range_counts.json'))
for k, v in d.items():
    print(k, 'rows', v['rows'], 'files', v['files_ok'], '/', v['files_total'], 'comp', v['comp_rows'], 'resolved', v['resolved'],
          'dataset', v.get('dataset_field'), 'lic', v['license'][:4], 'lang', v['language'][:3], 'exit', list(v['exit_status'].items())[:3])
