import sys
import json
sys.path.insert(0, 'src')
from archimate_impact import ArchimateImpactAnalyzer

a = ArchimateImpactAnalyzer()

r = a.analyze_infrastructure_failure('AppServer')
if 'infrastructure' in r:
    s = r['impact_summary']
    print(f"1. OK direct={s['direct_count']} procs={s['processes_count']} sev={s['severity']}")
else:
    print(f"1. FAIL {json.dumps(r)}")

r = a.analyze_application_failure('Loan Management')
if 'application' in r:
    s = r['impact_summary']
    print(f"2. OK svcs={s['services_affected']} procs={s['processes_affected']}")
else:
    print(f"2. FAIL {json.dumps(r)}")

r = a.find_supporting_applications('Loan Application Processing')
if 'business_process' in r:
    s = r['summary']
    print(f"3. OK primary={s['primary_count']} supporting={s['supporting_count']}")
else:
    print(f"3. FAIL {json.dumps(r)}")

r = a.analyze_user_dependencies('Loan Officer')
if 'role' in r:
    s = r['summary']
    print(f"4. OK primary={s['primary_count']} infra={s['infrastructure_count']}")
else:
    print(f"4. FAIL {json.dumps(r)}")

a.close()
