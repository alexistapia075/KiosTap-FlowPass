"""Owner scope, public campaigns and the client install entry points."""
import base64
import io
import os
import tempfile
import time
import uuid
from PIL import Image
from fastapi.testclient import TestClient

TMP = tempfile.TemporaryDirectory()
os.environ.update(MESA_DATA_DIR=TMP.name, MESA_PRODUCTION='0', MESA_LEGACY_BEARER_AUTH='1')
import server


def test_map_campaign():
    client=TestClient(server.app)
    bid=uuid.uuid4().hex
    token=uuid.uuid4().hex+uuid.uuid4().hex
    with server.connection() as db:
        db.execute('INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)',(bid,bid,'Café',server.now()))
        db.execute('INSERT INTO users(id,email,display_name,password_hash) VALUES(?,?,?,?)',(bid,bid+'@example.invalid','Demo','test'))
        db.execute('INSERT INTO memberships(business_id,user_id,role,active) VALUES(?,?,?,1)',(bid,bid,'owner'))
        db.execute('INSERT INTO sessions(token_hash,user_id,expires_at,mfa_verified) VALUES(?,?,?,0)',(server.digest(token),bid,int(time.time())+3600))
    url='/api/businesses/'+bid+'/place'
    auth={'Authorization':'Bearer '+token}
    photo='/api/places/'+bid+'/picture'
    place=dict(address='Centro',category='Café',lat=19,lng=-99,menu=True,queue=False,booking=False)
    assert client.put(url,json=place).status_code in (401,403)
    def save():
        return client.put(url,json=place,headers=auth)
    def public():
        return next(p for p in client.get('/api/places').json() if p['slug']==bid)
    response=save()
    assert response.status_code==200,response.text
    assert 'business_id' not in public()
    assert public()['marketing']['week']==[None]*7
    img=io.BytesIO()
    Image.new('RGB',(10,10)).save(img,'PNG')
    m=place['marketing']=dict(active=True,message='2 por 1',week=[dict(start='18:00',end='01:00')]+[None]*6,
                              image=base64.b64encode(img.getvalue()).decode())
    assert save().status_code==200
    assert public()['marketing']['message']=='2 por 1'
    assert client.get(photo).headers['content-type']=='image/webp'
    m.pop('image')
    m['active']=False
    assert save().status_code==200
    assert 'message' not in public()['marketing']
    assert client.get(photo).status_code==404
    assert client.get(url,headers=auth).json()['marketing']['hasImage']
    m.update(active=True,image='invalid')
    assert save().status_code==422
    m.update(image='',expires='2020-01-01')
    assert save().status_code==422
    m.pop('expires')
    assert save().status_code==200
    assert client.get(photo).status_code==404
    assert client.delete(url,headers=auth).status_code==200
    assert not any(p['slug']==bid for p in client.get('/api/places').json())
    assert client.get('/cliente.webmanifest').json()['start_url']=='/cliente'
    for path in ['/cliente','/mi-local','/explorar','/explore.js','/install-client.js']:
        assert client.get(path).status_code==200
