"""Rebuild the labelled sample with the same renderer used by both API clients."""
import datetime,hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from guardian_reports import build_incident_pdf
frame=ROOT/'examples/V35_SIMULATION_TEST_FRAME.jpg'
ts=datetime.datetime(2026,10,14,10,10,12,tzinfo=datetime.timezone.utc).timestamp()
incident={'incident_id':'GX-SAMPLE-20261014-N04','timestamp':ts+2,'device_id':'SC001-N04','status':'CRITICAL','risk_score':82,'event':'SMOKE + HEAT ALARM','action':'Alert staff and follow the reviewed evacuation procedure','response_state':'ACKNOWLEDGED','data_source':'DEMO','local_event_id':'SC001-N04-DEMO-0001','camera_expected':True,'gateway_id':'SC001-GW01'}
report={'sensor_fusion':{'smoke_signal':88,'temperature_signal':79,'flame_signal':0,'manual_sos':0},'predictive_risk':84,'gateway_first_received_at':ts+1,'recommendation':'Review the source room in accordance with the approved site response plan. The demonstration image cannot establish actual fire conditions.'}
media=[{'id':1,'stored_path':str(frame),'source':'DEMO_SIMULATION','captured_at':ts,'capture_time_source':'DEVICE_CLOCK','capture_id':'SC001-N04-DEMO-0001-JPEG1','sha256':hashlib.sha256(frame.read_bytes()).hexdigest()}]
timeline=[{'action':'ACKNOWLEDGE','actor_name':'School response coordinator','created_at':ts+18,'version':1,'note':'Demonstration alert received. Assigned staff review and assembly procedure initiated for this drill.'}]
output=ROOT/'examples/Guardian-X_V35_SAMPLE_Incident_Report.pdf'
output.write_bytes(build_incident_pdf(incident,report,media,timeline,{'site':'Example Public School','customer':'School 001 - demonstration account','device_name':'Science laboratory / First floor'},ts+60))
print(output)
