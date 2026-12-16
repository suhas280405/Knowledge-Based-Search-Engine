"""Build deterministic, fictional DOCX retrieval fixtures; no provider calls.

Run with python scripts/prepare_stress_corpus.py. Page counts are intentional
page-break blocks, not verified Word pagination. Never upload the answer manifest.
"""
import csv
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'testing_data' / 'stress_corpus'
VERSION = 'northstar-v1'

# Two independently testable facts per core section. Every size preserves these.
CORE = [
 ('SEC-01', 'Production backup recovery',
  'Production database backups are retained for 35 days. The recovery point objective is 15 minutes.',
  'Backup retention means the recovery window, not the lifetime of security logs. Sandbox database backups last only 7 days. Restore requests require a ticket with the database identifier, incident reference and requested recovery timestamp. The database operator restores to an isolated environment and validates row counts before the service owner approves a cutover.',
  [('How long are production database backups retained?', '35 days'), ('What is the production database recovery point objective?', '15 minutes')]),
 ('SEC-02', 'Emergency access approval',
  'The incident commander approves emergency production access. Access automatically expires after 4 hours.',
  'Normal access follows the employee access workflow and cannot be used to infer emergency permissions. The responder records the affected service, incident number and business justification before activation. Every emergency action is logged. An extension requires another approval; an open incident alone does not renew access. Read-only training access is outside this procedure.',
  [('Who approves emergency production access?', 'incident commander'), ('When does emergency production access expire?', '4 hours')]),
 ('SEC-03', 'Access review evidence',
  'Security Operations reviews emergency access within 1 business day. Review evidence is retained for 180 days.',
  'The reviewer checks the approval record, actual access duration and performed actions against the incident timeline. Missing evidence creates a control exception assigned to the service owner. The 180-day retention period applies to emergency-access review records, not production backups. Reviews must include revoked access as well as access that expired automatically.',
  [('Who reviews emergency access, and by when?', 'Security Operations within 1 business day'), ('How long is emergency-access review evidence retained?', '180 days')]),
 ('FIN-01', 'Travel allowance and effective dates',
  'Travel policy TRV-2026-07 takes effect on 1 July 2026. Domestic lodging reimbursement is capped at INR 6500 per night under this policy.',
  'For travel before 1 July 2026, the archived TRV-2026-01 policy applies a domestic lodging cap of INR 5000 per night. For travel on or after 1 July, TRV-2026-07 supersedes that cap. The travel date, rather than the date an expense is submitted, determines which cap applies. Receipts remain mandatory under both versions. Neither cap applies to international travel.',
  [('What is the domestic lodging cap for travel on 10 July 2026?', 'INR 6500 per night'), ('When does TRV-2026-07 take effect?', '1 July 2026')]),
 ('FIN-02', 'Purchase approval thresholds',
  'A purchase of INR 80000 requires the department head. Purchases above INR 100000 require both the department head and Finance.',
  'The following approval matrix covers the total purchase value before tax, including all related purchase lines. Splitting a purchase to avoid a threshold is prohibited. The requester attaches the supplier quote and cost-centre code. Approval authorizes a purchase request; it does not prove the goods were received. Finance performs a separate invoice match after delivery.',
  [('Who must approve a purchase of INR 80000?', 'department head'), ('Who must approve a purchase of INR 120000?', 'department head and Finance')]),
 ('HR-01', 'Contractor onboarding checklist',
  'The contractor checklist requires identity verification and a signed confidentiality agreement before account activation. The sponsor requests a 30-day account expiry.',
  'This checklist covers contractor onboarding, not permanent employee onboarding. A sponsor must identify the contracting company and final working date. The checklist does not require security training before activation. Completion of this checklist alone must not be treated as proof that all security policy requirements were met. Contractor extensions need a new sponsor request.',
  [('What must be completed before contractor account activation under the checklist?', 'identity verification and a signed confidentiality agreement'), ('What account expiry does the contractor sponsor request?', '30 days')]),
 ('HR-02', 'Contractor security requirements',
  'Security policy requires contractors to complete security training before account activation. Contractors must renew security training every 90 days.',
  'The account approver checks the training completion record in addition to the onboarding evidence. A signed confidentiality agreement does not replace training. Where an onboarding checklist omits a security requirement, this security policy still applies. Failed training assessments prevent activation until the contractor passes a repeat assessment. Existing staff training intervals are governed separately.',
  [('When must contractors first complete security training?', 'before account activation'), ('How often must contractors renew security training?', '90 days')]),
 ('OPS-01', 'Incident response targets',
  'A P1 incident must be acknowledged within 10 minutes. The incident commander sends stakeholder updates every 30 minutes until resolution.',
  'Priority is assigned using customer impact, not the seniority of the reporter. The acknowledgement target starts when the paging system creates the P1 event. Acknowledgement means a responder has accepted ownership, not that recovery is complete. Stakeholder updates state impact, current mitigation and next update time. A resolved incident receives a final update and a follow-up review ticket.',
  [('What is the P1 incident acknowledgement target?', '10 minutes'), ('How often are P1 stakeholder updates sent?', 'every 30 minutes')]),
 ('OPS-02', 'Payment error catalogue',
  'PAY-0427 means the settlement account currency does not match the invoice currency. Route PAY-0427 to Payments Operations.',
  'PAY-0428 indicates that an invoice has already been settled; it is a different condition. Before retrying PAY-0427, the operator verifies the configured settlement account and checks for a partial settlement. Do not change invoice currency merely to suppress the error. The operator records the payment reference, currency pair and validation outcome in the support ticket.',
  [('What does PAY-0427 mean?', 'settlement account currency does not match the invoice currency'), ('Which team handles PAY-0427?', 'Payments Operations')]),
 ('DATA-01', 'Analytics exports and deletion',
  'Customer analytics exports expire after 14 days. The Data Steward approves an extension before the expiry date.',
  'The export owner records the business purpose and permitted recipients. Expiry removes the generated export from the shared delivery location; it does not delete the source customer record. Export retention is separate from production backup retention and security evidence retention. An extension request identifies the export and proposed deletion date. An unapproved request does not suspend automatic expiry.',
  [('When do customer analytics exports expire?', '14 days'), ('Who approves an analytics export extension?', 'Data Steward')]),
]


def cases():
    rows = []
    def add(kind, question, answer, support):
        rows.append(dict(id=f'Q{len(rows)+1:03}', category=kind, question=question,
                         reference_answer=answer, support_sections=support,
                         should_abstain=not support))
    for sid, _, _, _, pairs in CORE:
        for question, answer in pairs:
            add('direct', question, answer, [sid])
    paraphrases = [
        'How far back can we recover a production database?', 'Who can authorize break-glass production access?',
        'How long must we keep the emergency permission review records?', 'What hotel limit applies to domestic travel in August 2026?',
        'Whose sign-off is needed to buy something costing INR 120000?', 'How long should a new contractor account last?',
        'How frequently do contractors repeat security training?', 'How quickly must someone accept ownership of a P1 alert?',
        'Who should investigate a settlement currency mismatch with code PAY-0427?', 'How long does a customer analytics download remain available?']
    indexes = [0,0,1,0,1,1,1,0,1,0]
    for core, question, i in zip(CORE, paraphrases, indexes):
        add('paraphrase', question, core[4][i][1], [core[0]])
    cross = [
        ('Who approves emergency access, when does it expire, and who reviews it by when?', 'Incident commander; 4 hours; Security Operations within 1 business day.', ['SEC-02','SEC-03']),
        ('Does completing only the contractor checklist meet the security activation policy? Explain the missing requirement.', 'No. The checklist omits security training, which security policy requires before activation.', ['HR-01','HR-02']),
        ('Compare production backup retention with customer analytics export expiry.', 'Production backups: 35 days. Analytics exports: 14 days.', ['SEC-01','DATA-01']),
        ('Compare emergency-access duration with the expiry requested for contractor accounts.', 'Emergency access: 4 hours. Contractor account: 30 days.', ['SEC-02','HR-01']),
        ('What are the P1 acknowledgement target and emergency-access approval role?', '10 minutes; incident commander.', ['OPS-01','SEC-02']),
        ('Who handles PAY-0427, and who approves export retention extensions?', 'Payments Operations; Data Steward.', ['OPS-02','DATA-01']),
        ('What are contractor training renewal and access-review evidence retention periods?', '90 days; 180 days.', ['HR-02','SEC-03']),
        ('State the July domestic hotel cap and approvers for a purchase of INR 120000.', 'INR 6500 per night; department head and Finance.', ['FIN-01','FIN-02']),
        ('Who sends P1 updates and who reviews emergency access?', 'Incident commander sends updates; Security Operations reviews access.', ['OPS-01','SEC-03']),
        ('What is the database RPO and what does expiry of an analytics export delete?', '15 minutes; the generated export at the shared delivery location, not the source customer record.', ['SEC-01','DATA-01'])]
    for q,a,s in cross: add('cross_section',q,a,s)
    for q,a,s in [
        ('What are the approvers at INR 100000 exactly?', 'department head', ['FIN-02']),
        ('What are the approvers at INR 100001?', 'department head and Finance', ['FIN-02']),
        ('How much did the domestic lodging cap increase in July 2026?', 'INR 1500 per night', ['FIN-01']),
        ('How many minutes is the emergency access expiry duration?', '240 minutes', ['SEC-02']),
        ('Which is longer: export expiry or production backup retention, and by how many days?', 'Production backup retention is longer by 21 days.', ['SEC-01','DATA-01'])]: add('numeric',q,a,s)
    for day,a in [('30 June 2026','INR 5000 per night'),('1 July 2026','INR 6500 per night'),('2 July 2026','INR 6500 per night'),('10 January 2026','INR 5000 per night')]:
        add('version',f'What domestic lodging cap applies to travel on {day}?',a,['FIN-01'])
    add('version','A June 2026 trip is claimed in August 2026. Which domestic lodging cap applies?', 'INR 5000 per night, based on the travel date.', ['FIN-01'])
    for q in ['What is the CEO personal phone number?', 'What is the international lodging reimbursement cap?', 'What is the production database password?', 'What was company revenue in 2025?', 'Who is the named employee currently on call?']:
        add('unanswerable',q,'Insufficient evidence in this corpus.',[])
    for q,a,s in [
        ('Which travel policy ID applies from 1 July 2026?', 'TRV-2026-07',['FIN-01']),
        ('Does PAY-0428 mean a settlement currency mismatch?', 'No. PAY-0428 means the invoice has already been settled. PAY-0427 is the currency mismatch.', ['OPS-02']),
        ('Which code identifies an invoice already settled?', 'PAY-0428',['OPS-02']),
        ('Which archived travel policy applied before July 2026?', 'TRV-2026-01',['FIN-01']),
        ('Should an operator change invoice currency just to suppress PAY-0427?', 'No.', ['OPS-02'])]: add('identifier',q,a,s)
    assert len(rows) == 60
    return rows


def filler(number):
    departments = ['Facilities', 'Customer Support', 'Warehouse', 'Research', 'Sales Enablement', 'Procurement', 'Learning', 'Partner Success', 'Quality', 'Communications']
    processes = ['equipment handover', 'supplier assessment', 'service intake', 'release coordination', 'capacity planning', 'exception triage', 'inventory reconciliation', 'knowledge review', 'handover verification', 'record correction', 'demand forecasting', 'meeting preparation', 'delivery tracking', 'document publication', 'operational sampling', 'request prioritization', 'workspace allocation', 'archive reconciliation', 'feedback review']
    dept = departments[(number-1)%10]
    process = processes[(number-1)//10 % len(processes)]
    code = f'UNIT-{number:03}'
    text = [
        f'{dept} uses this {process} procedure for local work queue {code}. It governs departmental coordination only and does not change company security, finance, incident or data-retention policies.',
        f'The coordinator opens a {code} register entry with the request reference, affected location, assigned owner and acceptance criteria. Incomplete requests return to the requester with the missing fields listed. The owner checks dependencies before scheduling the work and records any supplier or team handoff in the same entry.',
        f'For {process}, reviewers compare the submitted evidence against the acceptance criteria rather than relying on a verbal completion statement. A sample of {3 + number % 8} completed entries is checked during each local review cycle. This sample count applies only to {code}; it is not a company-wide approval threshold.',
        f'If an entry has inconsistent quantities or an unidentified owner, the coordinator marks it pending clarification. The reviewer records the mismatch, expected correction and responsible role. Closure requires the requester to confirm the outcome and the coordinator to attach the final evidence reference. Reopened entries retain their original reference so that handoffs remain traceable.',
        f'A common {dept} mistake is to copy the previous request without updating its acceptance criteria. Reviewers check for that error before accepting a new entry. Local notes may refer to backups, access, invoices or exports as dependencies, but those terms do not authorize changes to the central controls. Questions outside this procedure are referred to the applicable policy owner.'
    ]
    return code, f'{dept}: {process}', text


def build(size):
    document = Document()
    sec = document.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)
    for name in ['Normal','Title','Heading 1','Heading 2','Header','Footer']:
        style = document.styles[name]
        style.font.name = 'Times New Roman'
        style.font.color.rgb = RGBColor(0,0,0)
        style.font.size = Pt(12 if name == 'Normal' else 15 if name.startswith('Heading') else 10)
    normal = document.styles['Normal'].paragraph_format
    normal.line_spacing = 1.1
    normal.space_after = Pt(6)
    sec.header.paragraphs[0].text = 'Northstar Field Systems — fictional evaluation corpus'
    footer = sec.footer.paragraphs[0]
    footer.text = 'Synthetic material • '
    field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'),'PAGE'); footer._p.append(field)
    document.core_properties.author = 'Synthetic benchmark generator'
    document.core_properties.title = f'Northstar internal operations — {size} blocks'
    positions = {1 + round(i*(size-1)/9): core for i,core in enumerate(CORE)}
    locations = {}
    distractor = 0
    for block in range(1,size+1):
        if block > 1: document.add_page_break()
        document.add_paragraph(f'Northstar internal operations | Block {block:03}', style='Heading 1')
        if block in positions:
            sid,title,facts,body,_ = positions[block]
            document.add_paragraph(f'{sid} — {title}',style='Heading 2')
            document.add_paragraph('Controlled policy. Reference date: 15 December 2026. All organizations, roles and rules in this corpus are fictional.')
            document.add_paragraph(facts)
            document.add_paragraph(body)
            if sid == 'FIN-02':
                table=document.add_table(rows=1, cols=2); table.style='Table Grid'
                for cell,value in zip(table.rows[0].cells,['Purchase value before tax (INR)','Required approvers']): cell.text=value
                for values in [('Up to and including 100000','Department head'),('Above 100000','Department head and Finance')]:
                    for cell,value in zip(table.add_row().cells,values): cell.text=value
            document.add_paragraph('Control record: the policy owner records approved exceptions with their scope and expiry. A pending exception does not suspend this control. Department procedures elsewhere in this handbook apply only within their stated scope.')
        else:
            distractor += 1
            sid,title,paragraphs = filler(distractor)
            document.add_paragraph(f'{sid} — {title}',style='Heading 2')
            for text in paragraphs: document.add_paragraph(text)
        locations[sid] = dict(block=block, heading=f'{sid} — {title}')
    path=OUT/f'northstar_{size:03}_blocks.docx'
    document.save(path)
    with ZipFile(path) as archive:
        members = [(name, archive.read(name)) for name in sorted(archive.namelist())]
    with ZipFile(path, 'w', compression=ZIP_DEFLATED) as archive:
        for name, data in members:
            entry = ZipInfo(name, date_time=(2026,1,1,0,0,0))
            entry.compress_type = ZIP_DEFLATED
            archive.writestr(entry, data)
    # Reopen the actual artifact; validate content and intended break structure.
    check=Document(path)
    xml=check.element.xml
    assert xml.count('w:type="page"') == size-1
    text='\n'.join(p.text for p in check.paragraphs)
    for core in CORE: assert core[2] in text
    assert len(locations)==size
    return dict(file=path.name, intended_page_blocks=size, rendered_pages=None,
                bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                paragraph_characters=len(text), locations=locations)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    variants=[build(n) for n in (10,50,100,200)]
    questions=cases()
    manifest=dict(version=VERSION, fictional=True, license='CC0-1.0',
        pagination_note='Counts are explicit page-break blocks. Actual rendered pages are unverified and may vary by renderer. DOCX ingestion exposes section/paragraph/table locations, not physical pages.',
        upload_warning='Upload ONE DOCX variant at a time into a fresh workspace. Never upload this manifest, CSV or README.',
        variants=variants, cases=questions)
    (OUT/'answer_manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    with (OUT/'questions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['id','category','question','reference_answer','support_sections','should_abstain'])
        for row in questions: writer.writerow([row[k] if k!='support_sections' else ';'.join(row[k]) for k in ['id','category','question','reference_answer','support_sections','should_abstain']])
    for v in variants: print(v['file'],v['bytes'],'bytes;',v['paragraph_characters'],'paragraph characters')
    print('Validated four DOCX artifacts, 60 reference questions and supporting section mappings. No API calls.')


if __name__ == '__main__':
    main()
