import os, tempfile, unittest
from gama_dsc.tool_receipt import ReceiptLedger

class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False); self.tmp.close()
        self.led = ReceiptLedger(self.tmp.name, key=b'k'*32)
        self.led.require_signature = False  # harness import may load GTL_REQUIRE_SIGNATURE=1 from env

    def tearDown(self):
        try: os.unlink(self.tmp.name)
        except Exception: pass

    def test_record_verify_and_no_raw_args(self):
        rec = self.led.record('hc', {'host':'workstation','secret':'abc123'}, {'ok':True}, ok=True)
        self.assertTrue(self.led.verify(rec['id'])['ok'])
        self.assertTrue(rec.get('chain'))
        raw = open(self.tmp.name,'rb').read()
        self.assertNotIn(b'abc123', raw)

    def test_chain_continuity(self):
        a = self.led.record('t', {'x':1}, {'ok':True})
        b = self.led.record('t', {'x':2}, {'ok':True})
        self.assertEqual(b['seq'], a['seq']+1)
        self.assertEqual(b['prev'], a['hash'])
        self.assertEqual(b['prev_chain'], a['chain'])

    def test_tamper_detected(self):
        rec = self.led.record('t', {'x':1}, {'ok':True})
        rec2 = dict(rec); rec2['payload'] = dict(rec['payload']); rec2['payload']['extra'] = {'tampered': 1}
        self.assertFalse(self.led.verify(rec2)['hash_ok'])

    def test_find_for_matches_args(self):
        rec = self.led.record('hc', {'host':'workstation','cmd':'who'}, {'ok':True})
        found = self.led.find_for('hc', {'host':'workstation','cmd':'who'}, 0)
        self.assertEqual(found['id'], rec['id'])
        self.assertIsNone(self.led.find_for('hc', {'host':'server','cmd':'who'}, 0))

    def test_find_for_respects_since(self):
        rec = self.led.record('hc', {'host':'workstation','cmd':'who'}, {'ok':True})
        self.assertIsNone(self.led.find_for('hc', {'host':'workstation','cmd':'who'}, rec['ts'] + 10))

    def test_signature_and_result_binding(self):
        from gama_dsc.sigil import generate_keypair, load_private, load_public
        import hashlib
        d = tempfile.mkdtemp()
        priv, pub = os.path.join(d,'k.pem'), os.path.join(d,'k.pub')
        generate_keypair(priv, pub)
        self.led.sign_key = load_private(priv); self.led._pub = load_public(pub)
        self.led.key_id = hashlib.sha256(self.led._pub.public_bytes_raw().hex().encode()).hexdigest()[:16]
        rec = self.led.record('hc', {'host':'workstation','cmd':'who'}, {'ok':True})
        self.assertTrue(rec.get('signature'))
        self.assertTrue(self.led.verify(rec['id'], result={'ok':True})['signature_ok'])
        self.assertFalse(self.led.verify(rec['id'], result={'ok':False})['result_ok'])
        bad = dict(rec); bad['signature'] = dict(rec['signature']); bad['signature']['sig'] = 'AAAA'
        self.assertFalse(self.led.verify(bad, result={'ok':True})['signature_ok'])

    def test_rotation_keeps_old_verifiable(self):
        import gama_dsc.tool_receipt as tr
        d = tempfile.mkdtemp()
        old_env = {k: os.environ.get(k) for k in ('GTL_SIGN_KEY', 'GTL_SIGN_PUB', 'GTL_KEYS_DIR')}
        try:
            os.environ['GTL_SIGN_KEY'] = os.path.join(d, 'cur.pem')
            os.environ['GTL_SIGN_PUB'] = os.path.join(d, 'cur.pub')
            os.environ['GTL_KEYS_DIR'] = os.path.join(d, 'keys')
            led = tr.ReceiptLedger(os.path.join(d, 'r.db'), auto_sign=True)
            a = led.record('t', {'x':1}, {'ok':True}); old = led.key_id
            rot = led.rotate(); self.assertTrue(rot['ok']); self.assertNotEqual(rot['key_id'], old)
            self.assertTrue(led.verify(a['id'])['ok'])
            self.assertIn(old, led.keys()); self.assertIn(rot['key_id'], led.keys())
            b = led.record('t', {'x':2}, {'ok':True})
            self.assertEqual(b['signature']['key_id'], rot['key_id'])
        finally:
            for k, v in old_env.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v

    def test_require_signature_fail_closed(self):
        import gama_dsc.tool_receipt as tr
        d = tempfile.mkdtemp()
        led = tr.ReceiptLedger(os.path.join(d,'r.db'))
        led.require_signature = True
        out = led.record('t', {'x':1}, {'ok':True})
        self.assertEqual(out.get('error'), 'E_SIGNING_UNAVAILABLE')
        unsigned = {'id':'u1','hash':'h','prev':None,'prev_chain':'','seq':1,'ts':0,
                    'payload':{'kind':'tool_call','inputs':{},'sources':[],'tools':['t'],
                               'result_hash':None,'inference':None,'extra':{},'prev':None}}
        self.assertFalse(led.verify(unsigned)['ok'])

if __name__ == '__main__': unittest.main()
