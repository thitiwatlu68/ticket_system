"""Design-only v2 contract. Does not register routes or migrate a database."""
import copy
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'docs' / 'task-02'
current = json.loads((OUT/'openapi-current.json').read_text(encoding='utf-8-sig'))
target = {'openapi': '3.1.0', 'info': {'title': 'Smart Order TARGET DESIGN — not deployed', 'version': '2.0.0-design',
    'description': 'Planned additions only. Existing v1 endpoints remain in openapi-current.json; this document is not a live server contract.'},
    'paths': {}, 'components': {'securitySchemes': copy.deepcopy(current['components']['securitySchemes']), 'schemas': {}},
    'x-implementation': 'planned'}
schemas = target['components']['schemas']
schemas['Error'] = current['components']['schemas']['ApiErrorResponse']


def obj(properties, required=None):
    return {'type': 'object', 'properties': properties, 'required': required or list(properties), 'additionalProperties': False}


def positive():
    return {'type': 'integer', 'minimum': 1}


def enum(*values):
    return {'type': 'string', 'enum': list(values)}


def ref(name):
    return {'$ref': '#/components/schemas/' + name}


schemas['PaymentNoticeRequest'] = obj({'bill_id': positive(), 'method': enum('cash','qr'), 'claimed_amount_satang': positive()})
schemas['PaymentNoticeResponse'] = obj({'notice_id': positive(), 'bill_id': positive(), 'status': enum('awaiting_verification'),
                                      'message': {'type':'string'}, 'confirmed': {'type':'boolean','const':False}})
schemas['ConfirmPaymentRequest'] = obj({'notice_id': positive(), 'amount_satang': positive(), 'method':enum('cash','qr'),
                                       'cash_tendered_satang': positive(), 'expected_version': positive()},
                                      ['amount_satang','method','expected_version'])
schemas['ConfirmPaymentResponse'] = obj({'payment_id': positive(), 'bill_id':positive(), 'received_satang':positive(),
    'balance_satang': {'type':'integer','minimum':0}, 'change_satang': {'type':'integer','minimum':0},
    'payment_status': enum('partially_paid','paid'), 'version':positive()})
schemas['BillCloseRequest'] = obj({'expected_version':positive()})
schemas['BillCloseResponse'] = obj({'bill_id':positive(), 'status':enum('closed'), 'receipt_no':{'type':'string'},
    'balance_satang':{'type':'integer','const':0}, 'sessions':{'type':'array','items':obj({'session_id':positive(),'status':enum('open','awaiting_clear')})}})
schemas['ClearResponse'] = obj({'session_id':positive(),'table_id':positive(),'status':enum('closed'),'table_status':enum('available')})
schemas['MoveRequest'] = obj({'target_table_id':positive(),'reason':{'type':'string','minLength':2,'maxLength':200}})
schemas['MoveResponse'] = obj({'session_id':positive(),'from_table_id':positive(),'to_table_id':positive()})
schemas['MergeRequest'] = obj({'source_bill_ids':{'type':'array','minItems':1,'uniqueItems':True,'items':positive()},
    'expected_version':positive(),'reason':{'type':'string','minLength':2,'maxLength':200}})
schemas['MergeResponse'] = obj({'bill_id':positive(),'merged_bill_ids':{'type':'array','items':positive()},
    'total_satang':{'type':'integer','minimum':0},'version':positive()})
schemas['SplitRequest'] = obj({'items':{'type':'array','minItems':1,'items':obj({'order_item_id':positive(),'quantity':positive()})},
    'expected_version':positive(),'reason':{'type':'string','minLength':2,'maxLength':200}})
schemas['SplitResponse'] = obj({'source_bill_id':positive(),'new_bill_id':positive(),
    'source_total_satang':{'type':'integer','minimum':0},'new_total_satang':positive(),'version':positive()})
schemas['CancelRequest'] = obj({'reason':{'type':'string','minLength':2,'maxLength':200},
                              'reason_code':enum('customer_request','out_of_stock','duplicate','other')})
schemas['CancelResponse'] = obj({'order_item_id':positive(),'session_id':positive(),'status':enum('cancelled')})
schemas['IngredientRequest'] = obj({'availability':enum('available','out'),'reason':{'type':'string','maxLength':200}},['availability'])
schemas['IngredientResponse'] = obj({'ingredient_id':positive(),'availability':enum('available','out')})
schemas['NoticeReviewRequest'] = obj({'reason':{'type':'string','minLength':2,'maxLength':200}})
schemas['NoticeReviewResponse'] = obj({'notice_id':positive(),'status':enum('rejected')})


def endpoint(method,path,request,response,roles,description,*,created=False,idempotent=False):
    parameters = [{'name':name,'in':'path','required':True,'schema':positive()} for name in __import__('re').findall(r'\{(\w+)\}',path)]
    if idempotent:
        parameters.append({'name':'Idempotency-Key','in':'header','required':True,
                           'schema':{'type':'string','minLength':8,'maxLength':100},
                           'description':'Same actor + same key + same canonical request replays result; different request is 409.'})
    code = '201' if created else '200'
    operation = {'operationId':method+'_'+path.strip('/').replace('/','_').replace('{','').replace('}',''),
        'summary':description,'description':description+' (DESIGN ONLY, not deployed)', 'x-implementation':'planned', 'x-roles':roles,
        'security':[{'CustomerSession':[]}] if roles==['customer'] else ([{'StaffJWT':[]},{'CustomerSession':[]}] if 'customer' in roles else [{'StaffJWT':[]}]),
        'parameters':parameters,'responses':{code:{'description':'Planned response','content':{'application/json':{'schema':ref(response)}}}}}
    for error in ('400','401','403','404','409'):
        operation['responses'][error]={'description':{'400':'Invalid input','401':'Credential invalid','403':'Role denied','404':'Outside scope or missing','409':'State/version/payment conflict'}[error],
                                        'content':{'application/json':{'schema':ref('Error')}}}
    if request:
        operation['requestBody']={'required':True,'content':{'application/json':{'schema':ref(request)}}}
    target['paths'].setdefault(path,{})[method]=operation


endpoint('post','/api/v2/sessions/current/payment-notices','PaymentNoticeRequest','PaymentNoticeResponse',['customer'],
         'Customer reports payment; remains on customer bill awaiting staff verification',created=True)
endpoint('post','/api/v2/bills/{bill_id}/payments','ConfirmPaymentRequest','ConfirmPaymentResponse',['front_staff'],
         'Staff manually verifies cash/bank receipt and confirms full or partial payment; no bank integration',created=True,idempotent=True)
endpoint('post','/api/v2/payment-notices/{notice_id}/reject','NoticeReviewRequest','NoticeReviewResponse',['front_staff'],
         'Staff rejects notice with a reason; does not modify confirmed payment')
endpoint('post','/api/v2/bills/{bill_id}/close','BillCloseRequest','BillCloseResponse',['front_staff'],
         'Close only when balance zero and all non-cancelled items served; generate receipt once; eligible sessions await clearing')
endpoint('post','/api/v2/sessions/{session_id}/clear',None,'ClearResponse',['front_staff'],
         'Clear awaiting_clear physical session, revoke QR and free table')
endpoint('post','/api/v2/sessions/{session_id}/move','MoveRequest','MoveResponse',['front_staff'],
         'Move open round to free active table, preserve item ages and QR, audit source/target')
endpoint('post','/api/v2/bills/{bill_id}/merge','MergeRequest','MergeResponse',['front_staff'],
         'Merge unpaid open source bills into target, preserve charges and orders, reject pending notices or confirmed payments')
endpoint('post','/api/v2/bills/{bill_id}/split','SplitRequest','SplitResponse',['front_staff'],
         'Split quantities into a new bill without duplicating cooking items, preserve sum, source must retain items',created=True)
endpoint('post','/api/v2/order-items/{item_id}/cancel','CancelRequest','CancelResponse',['customer','front_staff','kitchen','owner'],
         'Pending only; customer own session; kitchen may cancel out_of_stock; reject PAYMENT_LOCKED if confirmed money exists')
endpoint('patch','/api/v2/ingredients/{ingredient_id}/availability','IngredientRequest','IngredientResponse',['kitchen','owner'],
         'Binary ingredient switch, atomic transition log, refresh affected customer menus')

(OUT/'openapi-target.json').write_text(json.dumps(target,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Generated design-only target contract:',len(target['paths']),'paths')
