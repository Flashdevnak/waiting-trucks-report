import base64,json,time,unittest
from provider_prepare import *
def jwt(exp):
    b=base64.urlsafe_b64encode(json.dumps({"exp":exp}).encode()).decode().rstrip("=")
    return "header."+b+".signature"
class Test(unittest.TestCase):
    def test_schema(self):
        p=plan()
        self.assertEqual((p["table_count"],p["ddl_count"],p["schema_sha256"]),(27,36,PLAN_SHA))
    def test_source_probe(self):
        n=1798884000; requests=[]
        def fake(method,url,token,body=None):
            requests.append((method,url,body))
            if len(requests)==1:return {"database":{"Hostname":SOURCE_HOST}}
            if len(requests)==2:return {"jwt":jwt(n+600)}
            self.assertEqual(body["requests"][0]["stmt"]["sql"],"BEGIN")
            self.assertEqual(body["requests"][-2]["stmt"]["sql"],"ROLLBACK")
            self.assertEqual(body["requests"][-1]["type"],"close")
            ok={"type":"ok","response":{"result":{"rows":[]}}}
            def one(v):return {"type":"ok","response":{"result":{"rows":[[{"type":"integer","value":str(v)}]]}}}
            return {"baton":None,"results":[ok,one(4),one(38),one(1),ok,ok]}
        result=source_probe("TEST_ONLY",fake,n)
        self.assertEqual(result["status"],"SOURCE_READONLY_CONNECTION_PASS")
        self.assertIn("authorization=read-only&expiration=10m",requests[1][1])
        self.assertFalse(result["seed_scope_certified"])
    def test_bad_hostname(self):
        with self.assertRaisesRegex(Blocked,"WRONG_SOURCE"):
            source_probe("TEST",lambda *a:{"database":{"Hostname":"other.example"}})
    def test_long_token_rejected(self):
        def fake(method,url,token,body=None):
            return {"database":{"Hostname":SOURCE_HOST}} if method=="GET" else {"jwt":jwt(1798884000+86400)}
        with self.assertRaisesRegex(Blocked,"TOKEN_EXPIRATION_UNVERIFIED"):source_probe("TEST",fake,1798884000)
    def test_target_reuse_blocked(self):
        sent=[]
        def fake(method,url,token,body=None):
            sent.append(method)
            return {"success":True,"result":[{"name":TARGET,"file_size":0}]}
        with self.assertRaisesRegex(Blocked,"TARGET_ALREADY_EXISTS_STOP"):prepare_target("0"*32,"TEST",fake)
        self.assertEqual(sent,["GET"])
    def test_empty_target_full_mock(self):
        p=plan();calls=[]
        def response(rows):return {"success":True,"result":[{"success":True,"results":x} for x in rows]}
        def fake(method,url,token,body=None):
            calls.append((method,url,body))
            if len(calls)==1:return {"success":True,"result":[]}
            if len(calls)==2:return {"success":True,"result":{"name":TARGET,"uuid":"00000000-0000-0000-0000-000000000000"}}
            if len(calls)==3:return {"success":True,"result":{"name":TARGET}}
            if len(calls)==4:return response([[]])
            if len(calls)==5:
                self.assertEqual(len(body["batch"]),37);return response([[]]*37)
            keys=("cid","name","type","notnull","dflt_value","pk","hidden")
            return response([[{"type":e["type"],"name":e["name"]} for e in p["entries"]]]+
                [[dict(zip(keys,x)) for x in p["columns"][t]] for t in p["tables"]]+
                [[{"n":int(t=="ms_route_latest_meta")}] for t in p["tables"]]+[[{"ready":0}]])
        self.assertEqual(prepare_target("0"*32,"TEST",fake)["status"],"EMPTY_D1_SCHEMA_VERIFIED")
        self.assertEqual(len(calls),6)
if __name__=="__main__":unittest.main()
