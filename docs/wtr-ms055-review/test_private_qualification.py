"""Orchestration status tests, mocks only. No fabricated proof of source."""
import copy
import unittest
import run_private_qualification as q

def accepted(status):
    r={"status":status,"input_unchanged":True,"provider_calls":0,"source_writes":0,"activation_authorized":False}
    if status==q.COLD_STATUS:
        for k in ("provider_provenance_verified","actual_provider_cost_or_latency_verified","full_report_and_link_closure_verified","actual_provider_restore_verified","actual_provider_write_savings_verified"):r[k]=False
        for k in ("backup_parity","restored_parity","rollback_parity"):r[k]={"exact_original_schema_and_typed_row_parity":True}
        r["queries"]={k:{} for k in ("seven_first","seven_repeat","31_day",*("day_"+str(i) for i in range(1,8)))}
    elif status==q.REPLAY_STATUS:
        r.update(provider_provenance_verified=False,actual_provider_cost_or_latency_verified=False,actual_provider_write_savings_verified=False,
                 same_original_changes_in_transaction=True,projection_parity_during_and_after=True,rollback_parity={"exact_original_schema_and_typed_row_parity":True})
    elif status=="PRIVATE_LOCAL_P3_AUDIT_QUALIFICATION_PASS":
        r.update(provider_provenance_verified=False,actual_provider_cost_or_latency_verified=False)
    else:r.update(d1_provider_import_verified=False,historical_coverage_authorized=False)
    return r
class TestSequence(unittest.TestCase):
    def setUp(self):
        self.b=q.prior();self.calls=[];self.checks=[]
        self.stages=q.stages(self.b)
    def run_seq(self,modify=lambda name,r:r):
        def execute(name,kind):
            self.calls.append(name)
            return modify(name,accepted(next(x[2] for x in self.stages if x[0]==name)))
        return q.sequence(self.b,execute,lambda s:self.checks.append(copy.deepcopy(s)))
    def test_all_five(self):
        out=self.run_seq()
        self.assertEqual(self.calls,[x[0] for x in self.stages]);self.assertEqual(out["status"],"PRIVATE_QUALIFICATION_LOCAL_ONLY_PASS")
        self.assertEqual(len(self.checks),7);self.assertFalse(out["migration_authorized"])
    def test_cold_missing_rollback_blocks(self):
        def edit(name,r):
            if name=="cold-restore":r.pop("rollback_parity")
            return r
        self.assertEqual(self.run_seq(edit)["status"],"BLOCKED_PRIVATE_QUALIFICATION")
        self.assertEqual(self.calls,["cold-restore"])
    def test_cold_overclaim_blocks(self):
        def edit(name,r):
            if name=="cold-restore":r["actual_provider_restore_verified"]=True
            return r
        self.assertEqual(self.run_seq(edit)["status"],"BLOCKED_PRIVATE_QUALIFICATION")
        self.assertEqual(len(self.calls),1)
    def test_p3_overclaim_stops_before_seed(self):
        def edit(name,r):
            if name=="p3-audit":r["actual_provider_cost_or_latency_verified"]=True
            return r
        self.assertEqual(self.run_seq(edit)["status"],"BLOCKED_PRIVATE_QUALIFICATION")
        self.assertEqual(self.calls,["cold-restore","p3-audit"])
    def test_replay_parity_fail_stops_seed(self):
        def edit(name,r):
            if name=="p3-write-replay":r["projection_parity_during_and_after"]=False
            return r
        self.assertEqual(self.run_seq(edit)["status"],"BLOCKED_PRIVATE_QUALIFICATION")
        self.assertEqual(self.calls,["cold-restore","p3-audit","p3-write-replay"])
    def test_capacity_failure_retains_prior_pass(self):
        def edit(name,r):
            if name=="rolling-model":raise q.Blocked("STAGE_SPACE_BOUND")
            return r
        out=self.run_seq(edit);self.assertEqual(out["status"],"BLOCKED_PRIVATE_QUALIFICATION")
        self.assertEqual([x["status"] for x in out["stages"]],["PASS_LOCAL_ONLY"]*4+["BLOCKED_OR_FAILED"])
    def test_exact_pinned_children(self):
        q.verified(q.COLD,q.COLD_PIN);q.verified(q.REPLAY,q.REPLAY_PIN)
        for path,pin in self.b.PINS.values():q.verified(path,pin)
if __name__=="__main__":unittest.main(verbosity=2)
