#!/usr/bin/env python3
"""Compare a default and time-budgeted Headroom against identical synthetic text.

Run against isolated v0.45.0 services with warmed ONNX, one default and one
with the recommended CPU budgets in README.md. An optional intermediate port
uses only HEADROOM_KOMPRESS_TIME_BUDGET_SECONDS=1.5. Never use production endpoints.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import time
from urllib.request import Request, urlopen


def compress(port, text):
    fields = [text] if isinstance(text, str) else text
    messages = [{'role': 'tool', 'tool_call_id': f'headroom_{idx}', 'content': field}
                for idx, field in enumerate(fields)]
    data = {'model': 'gpt-4o', 'messages': messages,
            'config': {'mode': 'lossy_inline', 'target_ratio': .5, 'protect_recent': 0,
                       'protect_analysis_context': False, 'compress_user_messages': True}}
    req = Request(f'http://127.0.0.1:{port}/v1/compress', data=json.dumps(data).encode(),
                  headers={'Content-Type': 'application/json'})
    t = time.monotonic()
    with urlopen(req, timeout=45) as response:
        result = json.load(response)
    return time.monotonic()-t, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('default_port', type=int)
    cli.add_argument('budgeted_port', type=int)
    cli.add_argument('--single-budget-port', type=int, help='Compare multi-field batches against only the Kompress time cap')
    cli.add_argument('--variant', default='fixture-1', help='Change on repeat runs to avoid the engine cache')
    args = cli.parse_args()
    if 8787 in (args.default_port, args.budgeted_port, args.single_budget_port):
        cli.error('Use isolated ports, not production port 8787.')
    prose = '\n'.join(f'Synthetic chapter {i}. The contributor proposed a library for parsing structured text. '
                      f'The design has {i%19+3} cases to inspect and careful details for each case. '
                      'Discuss outcomes, bounds, and important constraints.' for i in range(380))
    def run(port):
        with ThreadPoolExecutor(3) as pool:
            return list(pool.map(lambda i: compress(port, f'{args.variant}/{i}\n'+prose), range(3)))
    stock, tuned = run(args.default_port), run(args.budgeted_port)
    for label, group in [('Default', stock), ('Budgeted', tuned)]:
        print(label, 'parallel prose seconds:', [round(x[0], 3) for x in group], flush=True)
        assert all(x[1]['messages'][0]['tool_call_id']=='headroom_0' and not x[1]['ccr_hashes'] for x in group)
    assert max(t for t, _ in stock) >= 10, 'stock did not reproduce the slow path'
    assert max(t for t, _ in tuned) < 5, 'budgeted path still too slow'
    logs = '\n'.join(f'2025-01-01 12:{i%60:02}:00 INFO synthetic worker {i%11} request completed id-{i} in {i%47}ms'
                     for i in range(1500))
    marker = '2025-01-01 12:59:00 ERROR diagnostic code FIXTURE-4102 could not write test report'
    t,res = compress(args.budgeted_port, logs+'\n'+marker+' '+args.variant)
    assert t<5 and 0<res['tokens_after']<res['tokens_before'] and 'FIXTURE-4102' in res['messages'][0]['content']
    print(f'Budgeted logs: {t:.3f} s, {res["tokens_before"]} → {res["tokens_after"]} tokens; unique error retained.')
    if args.single_budget_port:
        def batch(port):
            def one(i):
                fields = [prose[:17_000+j*4_500]+f'\nsection {j} run {args.variant}/{i}\n' +
                          '\n'.join(f'Note from synthetic assembly {k}: use correct implementation number {i*j+k}.'
                                    for k in range(20)) for j in range(7)]
                elapsed, result = compress(port, fields + [logs+'\n'+marker])
                assert len(result['messages']) == 8 and not result['ccr_hashes']
                assert 'FIXTURE-4102' in result['messages'][-1]['content']
                assert result['tokens_after'] < result['tokens_before']
                return elapsed
            with ThreadPoolExecutor(3) as pool:
                return list(pool.map(one,range(3)))
        one_cap, all_caps = batch(args.single_budget_port), batch(args.budgeted_port)
        print('Multi-field batches, per-pass cap only:', [round(t,3) for t in one_cap], flush=True)
        print('Multi-field batches, all budgets:', [round(t,3) for t in all_caps], flush=True)
        assert max(all_caps) < 8, 'multi-field compression leaves too little headroom for CPA'


if __name__=='__main__':
    main()
