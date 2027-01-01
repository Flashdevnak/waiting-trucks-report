import unittest,copy,subprocess
from private_batch import *
def fixture(kind):
    status="PRIVATE_LOCAL_P3_AUDIT_QUALIFICATION_PASS" if kind=="p3" else "LOCAL_SEED_CAPACITY_MODEL_PASS"
    # Synthetic CHILD STATUS only. Never use fake receipt or data.
    return dict(status=status,activation_authorized=False,input_unchanged=True,
                provider_calls=0,source_writes=0,provider_provenance_verified=False,
                actual_provider_cost_or_latency_verified=False,d1_provider_import_verified=False,
                historical_coverage_authorized=False)
class TestBatch(unittest.TestCase):
    def run_case(self,f):
        calls=[];checkpoints=[]
        def e(name,kind):calls.append(name);return f(name,kind)
        out=batch(e,lambda x:checkpoints.append(copy.deepcopy(x)))
        self.assertFalse(out['migration_authorized']);self.assertEqual(out['production_release'],'HOLD')
        self.assertFalse(out['historical_coverage_verified']);return out,calls,checkpoints
    def test_success_order(self):
        o,c,p=self.run_case(lambda _,k:fixture(k))
        self.assertEqual(c,[s[0] for s in STAGES]);self.assertEqual(o['status'],'PRIVATE_BATCH_LOCAL_ONLY_PASS');self.assertEqual(len(p),5)
    def test_fail_first(self):
        o,c,_=self.run_case(lambda _,k:dict(status='BLOCKED'))
        self.assertEqual(c,['p3-audit']);self.assertEqual(o['status'],'BLOCKED_PRIVATE_BATCH')
    def test_fail_second_preserves_first(self):
        o,c,_=self.run_case(lambda name,k:fixture(k) if name=='p3-audit' else dict(status='BLOCKED'))
        self.assertEqual(c,['p3-audit','initial-seed']);self.assertEqual(o['stages'][0]['status'],'PASS_LOCAL_ONLY')
    def test_fail_last(self):
        o,c,_=self.run_case(lambda name,k:fixture(k) if name!='rolling-model' else dict(status='BLOCKED'))
        self.assertEqual(len(c),3);self.assertEqual(o['status'],'BLOCKED_PRIVATE_BATCH')
    def test_reject_activation(self):
        o,c,_=self.run_case(lambda _,k:{**fixture(k),'activation_authorized':True});self.assertEqual(len(c),1)
    def test_reject_unknown_write(self):
        for value in (None,1,False,'0'):
            o,c,_=self.run_case(lambda _,k:{**fixture(k),'source_writes':value});self.assertEqual(len(c),1)
    def test_reject_coverage_overclaim(self):
        o,c,_=self.run_case(lambda _,k:{**fixture(k),'historical_coverage_authorized':True});self.assertEqual(len(c),2)
    def test_timeout(self):
        def f(*_):raise subprocess.TimeoutExpired('synthetic',1)
        o,c,_=self.run_case(f);self.assertEqual(len(c),1)
    def test_pins_and_json(self):
        self.assertTrue(pin('a'*64));self.assertFalse(pin('a'*63))
        with self.assertRaises(Blocked):load_json('{"a":1,"a":2}')
if __name__=='__main__':unittest.main()
