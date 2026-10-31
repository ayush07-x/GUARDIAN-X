"""Guardian-X V35 branded incident/evidence export; shared by web and Android."""
from pathlib import Path
from xml.sax.saxutils import escape
import io, datetime
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, KeepTogether, PageBreak
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
ROOT=Path(__file__).resolve().parent
NAVY=colors.HexColor('#07182F');BLUE=colors.HexColor('#007AA8');RED=colors.HexColor('#DB3655');MUTED=colors.HexColor('#55657A');LINE=colors.HexColor('#DCE5EE');PALE=colors.HexColor('#F0F5FA')
for name,file in [('GX','GuardianSans.ttf'),('GXBold','GuardianSans-Bold.ttf')]:
    if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(ROOT/'assets/fonts'/file)))
pdfmetrics.registerFontFamily('GX',normal='GX',bold='GXBold',italic='GX',boldItalic='GXBold')
BODY=ParagraphStyle('body',fontName='GX',fontSize=9,leading=14,textColor=NAVY,spaceAfter=7,wordWrap='CJK')
SMALL=ParagraphStyle('small',parent=BODY,fontSize=7.5,leading=11,textColor=MUTED)
LABEL=ParagraphStyle('label',parent=SMALL,fontName='GXBold',fontSize=7,textColor=BLUE,spaceAfter=3)
HEADING=ParagraphStyle('heading',parent=BODY,fontName='GXBold',fontSize=11,leading=16,textColor=BLUE,spaceBefore=12,spaceAfter=8,keepWithNext=True)
TITLE=ParagraphStyle('title',parent=BODY,fontName='GXBold',fontSize=25,leading=31,spaceAfter=8)
IST=datetime.timezone(datetime.timedelta(hours=5,minutes=30))
def p(value,style=BODY):return Paragraph(escape(str(value if value is not None else 'Not recorded')).replace('\n','<br/>'),style)
def stamp(value):
    try:return datetime.datetime.fromtimestamp(float(value),IST).strftime('%d %b %Y  %H:%M:%S IST') if value else 'Not recorded'
    except (ValueError,TypeError,OverflowError,OSError):return 'Not recorded'
def _frame(canvas,doc):
    w,h=A4;canvas.saveState();canvas.setFillColor(NAVY);canvas.rect(0,h-98,w,98,fill=1,stroke=0)
    canvas.setFillColor(BLUE);canvas.rect(0,h-101,w*.7,3,fill=1,stroke=0);canvas.setFillColor(RED);canvas.rect(w*.7,h-101,w*.3,3,fill=1,stroke=0)
    canvas.drawImage(str(ROOT/'assets/guardian-x-brand-v31.png'),38,h-85,width=63,height=72,preserveAspectRatio=True,anchor='c',mask='auto')
    canvas.setFillColor(colors.white);canvas.setFont('GXBold',21);canvas.drawString(116,h-43,'GUARDIAN-X')
    canvas.setFillColor(colors.HexColor('#90DCFF'));canvas.setFont('GX',9);canvas.drawString(117,h-62,'Verified Detect Guide')
    canvas.setFillColor(colors.HexColor('#BFCDDF'));canvas.setFont('GX',6.5);canvas.drawRightString(w-40,h-83,'INCIDENT INTELLIGENCE / EVIDENCE RECORD')
    canvas.setStrokeColor(LINE);canvas.line(40,47,w-40,47);canvas.setFillColor(MUTED);canvas.setFont('GX',7)
    canvas.drawString(40,33,'CONFIDENTIAL / Authorized customer and response team')
    canvas.drawRightString(w-40,33,f'GUARDIAN-X / {doc.page:02d}');canvas.restoreState()
def _table(rows,widths,header=False):
    data=[[p(cell,LABEL if i==0 and header else BODY) for cell in row] for i,row in enumerate(rows)]
    t=Table(data,colWidths=widths,repeatRows=1 if header else 0,hAlign='LEFT',splitByRow=1)
    styles=[('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),6),('LINEBELOW',(0,0),(-1,-1),.4,LINE),('ROWBACKGROUNDS',(0,0),(-1,-1),[colors.white,PALE])]
    if header:styles.append(('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DFEAF3')))
    t.setStyle(TableStyle(styles));return t

def _photo(item,width,max_height=215):
    try:
        image=Image(str(item['stored_path']));scale=min(width/image.imageWidth,max_height/image.imageHeight)
        image.drawWidth=image.imageWidth*scale;image.drawHeight=image.imageHeight*scale;image.hAlign='CENTER';return image
    except Exception:return p('Image file unavailable. Evidence metadata is retained.',SMALL)

def _caption(item):
    label='Received by server (camera clock unavailable)' if item.get('capture_time_source')=='SERVER_RECEIVED' else 'Camera-reported capture'
    return label+': '+stamp(item.get('captured_at'))+'\nSource: '+str(item.get('source','UNKNOWN'))+' / Media #'+str(item.get('id','-'))

def build_incident_pdf(incident,report,media,timeline,context,generated_at):
    out=io.BytesIO();width=A4[0]-80
    doc=SimpleDocTemplate(out,pagesize=A4,leftMargin=40,rightMargin=40,topMargin=121,bottomMargin=65,
        title='Guardian-X Incident '+str(incident['incident_id']),author='Guardian-X',pageCompression=1)
    source=incident.get('data_source','UNKNOWN');demo='SIMULATION - NOT PHYSICAL EVIDENCE' if source=='DEMO' else 'OPERATIONAL INCIDENT RECORD'
    story=[p(demo,LABEL),p('Incident report',TITLE),p(incident['incident_id'],SMALL),Spacer(1,3)]
    rows=[['SITE / FACILITY',context.get('site','Unassigned site')],['CUSTOMER',context.get('customer','Unassigned customer')],
          ['ROOM / NODE',context.get('device_name',incident['device_id'])+' / '+incident['device_id']],
          ['GATEWAY',incident.get('gateway_id') or 'Not recorded'],['SERVER RECEIVED',stamp(incident.get('timestamp'))],
          ['ALARM / RESPONSE',str(incident.get('event') or incident.get('status','Not recorded'))+' / '+str(incident.get('response_state','OPEN'))]]
    story.extend([_table(rows,[125,width-125]),p('01 / Incident photograph',HEADING)])
    if media:
        story.extend([_photo(media[0],width,210),Spacer(1,6),p('Evidence 01 / '+_caption(media[0]),SMALL)])
    else:
        message='Awaiting camera upload. Alarm and response do not wait for a photograph.' if incident.get('camera_expected') else 'No photograph is attached to this incident at report generation time.'
        story.append(_table([['EVIDENCE STATUS',message]],[125,width-125]))
    story.append(p('Exported '+stamp(generated_at)+' / Photographs available at export: '+str(len(media)),SMALL))
    trace='Local event: '+str(incident.get('local_event_id') or 'Legacy / not supplied')+' / Source: '+source
    if media and media[0].get('capture_id'):trace+='\nCapture ID: '+media[0]['capture_id']
    if media and media[0].get('sha256'):trace+='\nJPEG SHA-256: '+media[0]['sha256']
    if report.get('gateway_first_received_at'):trace+='\nGateway received (device clock): '+stamp(report['gateway_first_received_at'])
    story.extend([Spacer(1,8),p('EVENT TRACE',LABEL),p(trace,SMALL)])
    story.append(p('Times: IST (UTC+05:30). Camera time is device-reported; server receipt is distinct. Photos support human review and do not independently verify a fire. This operational record is not a fire-safety certificate or automatic all-clear.',SMALL))
    story.extend([PageBreak(),p('Assessment & response',TITLE),p(incident['incident_id'],SMALL),p('02 / Recorded event',HEADING),p(incident.get('event') or 'No event description recorded'),p('Recorded action: '+str(incident.get('action') or 'Not recorded'))])
    story.append(_table([['SIGNAL','RECORDED VALUE']]+[[str(k).replace('_',' ').title(),str(v)] for k,v in (report.get('sensor_fusion') or {}).items()]+[
        ['Risk index (0-100)',str(incident.get('risk_score','Not recorded'))],['Predictive risk index',str(report.get('predictive_risk','Not recorded'))]], [width*.5,width*.5],True))
    story.append(p('Saved sensor assessment, not current live readings. Risk index is not a probability or a sensor-health percentage.',SMALL))
    story.extend([p('03 / Review notes',HEADING),p(incident.get('ai_explanation') or report.get('ai_explanation') or 'No additional analysis was saved with this record.'),p(report.get('recommendation') or 'Follow the site-approved emergency procedure and instructions of the responsible team.')])
    story.append(p('04 / Response timeline',HEADING))
    if not timeline:story.append(p('No response updates recorded.'))
    for event in timeline:
        story.append(KeepTogether([p(str(event.get('action','UPDATE')).replace('_',' ')+' / '+str(event.get('actor_name','Unknown responder')),HEADING),p(stamp(event.get('created_at'))+' / Revision '+str(event.get('version','-')),SMALL)]))
        story.append(p(event.get('note') or 'No note supplied.'))
    for index,item in enumerate(media[1:],2):
        story.extend([PageBreak(),p('Additional evidence',TITLE),p(incident['incident_id']+' / '+context.get('site','Unassigned site'),SMALL),p(f'Evidence {index:02d} / '+incident['device_id'],HEADING),_photo(item,width,340),Spacer(1,10),p(_caption(item),BODY)])
        if item.get('sha256'):story.append(p('SHA-256: '+item['sha256'],SMALL))
    doc.build(story,onFirstPage=_frame,onLaterPages=_frame);return out.getvalue()
