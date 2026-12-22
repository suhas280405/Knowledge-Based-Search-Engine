"""Exercise a deployed demo with two isolated, disposable synthetic workspaces."""
import argparse
import time
import uuid
import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', help='HTTPS frontend origin, without a trailing slash')
    args = parser.parse_args()
    if not args.base.startswith('https://'):
        parser.error('An HTTPS origin is required')
    client = httpx.Client(base_url=args.base.rstrip('/'), timeout=110, follow_redirects=False, trust_env=False)
    sessions = []
    try:
        for _ in range(2):
            started = time.monotonic()
            response = client.post('/sessions')
            print('create_session', response.status_code, round(time.monotonic() - started, 1), flush=True)
            response.raise_for_status()
            sessions.append(response.json())
        a, b = sessions
        ha = {'Authorization': 'Bearer ' + a['token']}
        hb = {'Authorization': 'Bearer ' + b['token']}
        filename = 'demo-check-' + uuid.uuid4().hex[:8] + '.txt'
        started = time.monotonic()
        response = client.post('/documents/upload', headers=ha,
                               files={'file': (filename, b'The Falcon project manager is Priya Sen.', 'text/plain')})
        print('upload', response.status_code, round(time.monotonic() - started, 1), flush=True)
        response.raise_for_status()
        doc = response.json()['document_id']
        response = client.get('/documents/list/' + a['user_id'], headers=hb)
        print('cross_workspace_denial', response.status_code, flush=True)
        assert response.status_code == 403
        started = time.monotonic()
        response = client.post('/generate-answer', headers=ha,
            params={'user_id': a['user_id'], 'provider': 'google'},
            json={'messages': [{'role': 'user', 'content': 'Who manages the Falcon project?'}]})
        print('answer', response.status_code, round(time.monotonic() - started, 1), flush=True)
        response.raise_for_status()
        payload = response.json()
        assert 'Priya Sen' in payload['messages'][-1]['content'] and payload['citations'] and payload['sources']
        print('answer_and_citations', 'passed', flush=True)
        response = client.delete('/documents/' + a['user_id'] + '/' + doc, headers=ha)
        print('delete', response.status_code, flush=True)
        response.raise_for_status()
        response = client.get('/documents/list/' + a['user_id'], headers=ha)
        response.raise_for_status()
        assert response.json()['documents'] == []
        print('deletion_visibility', 'passed', flush=True)
    finally:
        for session in sessions:
            try:
                result = client.delete('/sessions/current', headers={'Authorization': 'Bearer ' + session['token']})
                print('end_session', result.status_code, flush=True)
            except httpx.HTTPError:
                print('end_session unavailable; expiry cleanup will retry', flush=True)
        client.close()


if __name__ == '__main__':
    main()
