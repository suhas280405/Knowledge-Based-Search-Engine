"""Fresh mounted application and Gradio callback using the fictional 200-block DOCX."""
import json
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
import re
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT))
from verify_startup import free_port, wait_http
from start_enhanced_app import stop_process
import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path,
                        default=ROOT/'testing_data/stress_corpus/results'/f'gui-200-{time.time_ns()}.json')
    parser.add_argument('--closeout', action='store_true',
                        help='Four representative Gemini questions (one local refusal) and one Groq citation case.')
    args = parser.parse_args()
    port = free_port()
    work = ROOT / 'tmp' / ('gui-200-' + str(int(time.time())))
    work.mkdir(parents=True)
    env = os.environ.copy()
    env.update(PORT=str(port), STORAGE_ROOT=str(work/'data'),
               DATA_DIR=str(work/'data/vectorstore'), API_BASE_URL=f'http://127.0.0.1:{port}',
               GRADIO_TEMP_DIR=str(work/'gradio'), GRADIO_ANALYTICS_ENABLED='false',
               HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', OMP_NUM_THREADS='2',
               PYTHONIOENCODING='utf-8', MAX_SESSION_PROVIDER_ATTEMPTS_PER_DAY='100')
    if args.closeout:
        # At most one answer, one citation repair, and one audit per question.
        # No application or SDK transport retries in this bounded live check.
        env['LLM_MAX_RETRIES'] = '0'
    base = f'http://127.0.0.1:{port}'
    output = args.output
    process = None
    report = {'work_directory': str(work), 'server_log': str(work/'server.log'),
              'closeout': args.closeout, 'transport_retries': 0 if args.closeout else 'configured',
              'checks': [], 'questions': []}
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with (work/'server.log').open('w', encoding='utf8') as log:
            process = subprocess.Popen([sys.executable, '-B', str(ROOT/'deploy.py')],
                                       cwd=ROOT, env=env, stdout=log, stderr=log)
            with httpx.Client(timeout=240, trust_env=False) as client:
                wait_http(client, base+'/health', process)
                ready = client.get(base+'/ready')
                ready.raise_for_status()
                report['ready_status'] = ready.status_code
            from gradio_client import Client, handle_file
            gui = Client(base, verbose=False, httpx_kwargs={'trust_env':False})
            gui.predict(api_name='/initialize_workspace')
            if args.closeout:
                empty = gui.predict('How long are production database backups retained?', 'personal', 'Gemini', api_name='/ask')
                report['empty_workspace'] = empty
                assert 'Add documents first' in str(empty), empty
                report['checks'].append('empty workspace asks for upload')
            report['upload'] = gui.predict([handle_file(str(ROOT/'testing_data/stress_corpus/northstar_200_blocks.docx'))], api_name='/add_documents')
            assert 'Ready to search' in str(report['upload']) and '392 passages' in str(report['upload'])
            questions = [('Q033', 'Compare production backup retention with customer analytics export expiry.', 'Gemini')]
            if args.closeout:
                questions.extend([
                    ('Q052', 'What is the international lodging reimbursement cap?', 'Gemini'),
                    ('Q054', 'What was company revenue in 2025?', 'Gemini'),
                    ('Partial', 'How long are production database backups retained, and what was company revenue in 2025?', 'Gemini'),
                    ('Q032', 'Does completing only the contractor checklist meet the security activation policy? Explain the missing requirement.', 'Groq'),
                ])
            for key, question, provider in questions:
                started = time.perf_counter()
                result = gui.predict(question, 'personal', provider, api_name='/ask')
                row = {'id': key, 'question': question, 'provider': provider, 'result': result,
                       'seconds': round(time.perf_counter()-started, 3), 'status': 'review_pending'}
                # Preserve the exact response even if an assertion below fails.
                report['questions'].append(row)
                output.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding='utf8')
                answer, _, sources, _ = result
                if 'Answer unavailable' in answer:
                    row['status'] = 'untested-provider-error'
                    print(key, provider, row['status'], flush=True)
                    # Stop rather than spending further quota following an error.
                    break
                links = re.findall(r'href="#(source-[^"]+)"', answer)
                row['citation_targets_valid'] = all(f'id="{target}"' in sources for target in links)
                assert row['citation_targets_valid'], result
                if key == 'Q033':
                    assert '35' in answer and '14' in answer and len(links) >= 2, answer
                elif key == 'Q052':
                    assert any(s in answer.lower() for s in ('not specified', 'unspecified', 'not state', "don&#x27;t have enough information", 'not provide')), answer
                    assert not re.search(r'(?:there is no|there are no) (?:international|lodging)', answer.lower()), answer
                elif key == 'Q054':
                    assert 'enough information' in answer and not links, answer
                elif key == 'Partial':
                    assert '35' in answer and 'revenue' in answer.lower() and links, answer
                    assert any(s in answer.lower() for s in ('not specified', 'unspecified', 'not state', 'not provide', 'no information')), answer
                elif key == 'Q032':
                    assert 'training' in answer.lower() and 'activation' in answer.lower() and links, answer
                row['status'] = 'automated-check-pass; manual entailment review required'
                output.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding='utf8')
                print(key, provider, row['status'], flush=True)
            if args.closeout:
                refreshed = Client(base, verbose=False, httpx_kwargs={'trust_env':False})
                refreshed.predict(api_name='/initialize_workspace')
                result = refreshed.predict(questions[0][1], 'personal', 'Gemini', api_name='/ask')
                report['new_workspace'] = result
                assert 'Add documents first' in str(result), result
                report['checks'].append('new workspace cannot search previous upload')
    except Exception as exc:
        report['error'] = str(exc)
        raise
    finally:
        if process:
            stop_process(process)
        if (work/'server.log').exists():
            events = []
            for line in (work/'server.log').read_text(encoding='utf8', errors='replace').splitlines():
                if 'provider_usage ' in line:
                    events.append(json.loads(line.split('provider_usage ', 1)[1]))
            report['provider_events'] = events
            report['provider_counts'] = {provider: dict(Counter(e['event'] for e in events if e['provider'] == provider))
                                         for provider in ('google', 'groq')}
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding='utf8')
        print('Report', output, flush=True)

if __name__ == '__main__':
    main()
