import json
import sys
from urllib.request import Request, urlopen

url = sys.argv[1]
client = {
    'client_id': 1, 'limit_bal': 20000,
    'status': [2, 2, -1, -1, -2, -2],
    'payments': [0, 689, 0, 0, 0, 0]
}

request = Request(url + '/predict', data=json.dumps(client).encode(), headers={'Content-Type': 'application/json'})
with urlopen(request, timeout=5) as response:
    result = json.load(response)

print(result)
prob = result['probability']
ok = 0 <= prob <= 1 and result['version'] in ['A', 'B'] and result['decision'] == int(prob >= 0.5)
sys.exit(0 if ok else 1)
