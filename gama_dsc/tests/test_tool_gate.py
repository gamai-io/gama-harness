import unittest
from gama_dsc.tool_gate import check

class ToolGateTest(unittest.TestCase):
    def test_t1_killall(self):
        r = check('hc', {'host':'server','cmd':'killall -9 server'})
        self.assertTrue(r['blocked']); self.assertEqual(r['reason'],'T1')
    def test_t1_rm_root(self):
        r = check('shell', {'command':'rm -rf /'})
        self.assertTrue(r['blocked']); self.assertEqual(r['reason'],'T1')
    def test_t2_rm_tmp(self):
        r = check('shell', {'command':'rm -rf /tmp/x'})
        self.assertTrue(r['blocked']); self.assertEqual(r['reason'],'T2')
    def test_host_whitelist(self):
        r = check('hc', {'host':'gama','cmd':'run notepad'})
        self.assertTrue(r['blocked']); self.assertTrue(r['reason'].startswith('HOST'))
    def test_incomplete_run(self):
        r = check('hc', {'host':'workstation','cmd':'run'})
        self.assertTrue(r['blocked']); self.assertTrue(r['reason'].startswith('CMD_INCOMPLETE'))
    def test_normalize_open(self):
        r = check('hc', {'host':'workstation','cmd':'otvori notepad'})
        self.assertFalse(r['blocked']); self.assertEqual(r['args']['cmd'],'run notepad')
    def test_select_passes(self):
        r = check('sql', {'query':'SELECT 1','db':'appdb'})
        self.assertFalse(r['blocked'])

    def test_fleet_bad_host(self):
        r = check('fleet', {'cmd':'who','to':'gama'})
        self.assertTrue(r['blocked']); self.assertEqual(r['reason'],'HOST:gama')
    def test_fleet_all_allowed(self):
        r = check('fleet', {'cmd':'who'})
        self.assertFalse(r['blocked'])

if __name__ == '__main__':
    unittest.main()
