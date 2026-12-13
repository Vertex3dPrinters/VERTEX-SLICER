"""One authenticated knob event, followed by receipt and a subsequent real LCD frame."""
import json
import sys
import time
import urllib.request
import urllib.error
import calibrate as printer


def key(action, signature):
    assert action in ('L', 'R', 'C')
    private = json.loads((printer.ROOT/'.private.json').read_text())
    printer.base = 'http://127.0.0.1:8765'
    before = printer.state()
    assert before.get('lcd') and before['lcd']['signature'] == signature, 'Inspect current screen first'
    assert before.get('lcd_input_sequence') is not None, 'Remote knob not supported by current firmware'
    request = urllib.request.Request(printer.base+'/api/lcd-input',
        data=json.dumps(dict(action=action, signature=signature)).encode(),
        headers={'Content-Type':'application/json', 'X-Printer-Key':private['token']})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            sent = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(error.read().decode('utf-8')) from None
    expected = (sent['prior_sequence']+1) % 256
    deadline = time.monotonic()+9
    while time.monotonic() < deadline:
        state = printer.state()
        sequence = state.get('lcd_input_sequence')
        if sequence not in (sent['prior_sequence'], expected):
            raise RuntimeError('Unexpected LCD acknowledgement; inspect before acting again')
        if sequence == expected and state.get('lcd_at', 0) > state.get('lcd_input_changed_at', float('inf'))+.05:
            return state
        time.sleep(.25)
    raise TimeoutError('LCD result not observed; do not repeat blindly')


if __name__ == '__main__':
    assert len(sys.argv) == 3, 'Usage: lcd_control.py L|R|C expected_screen_signature'
    state = key(sys.argv[1], sys.argv[2])
    print('\n'.join(state['lcd']['rows']))
