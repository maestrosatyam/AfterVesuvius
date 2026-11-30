# make_figures.py -- MIT License, Copyright (c) 2026 Satyam Dwivedi
# Reads public CT and public m7 surface-prediction chunks (level 4) of PHerc0125 and writes label-free figures plus a run log.
import sys, json, hashlib, datetime, platform, urllib.request, urllib.error, numpy as np, numcodecs, PIL
from PIL import Image
B="https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/"
V="PHerc0125/volumes/20250821151825-9.362um-1.2m-113keV-masked.zarr/"
P="PHerc0125/representations/predictions/surfaces/20250821151825-surface-20260413222639-surface-m7-L0-th0.2.zarr/"
L=4
LOG=[]
def meta(base):
    return json.load(urllib.request.urlopen(B+base+f"{L}/.zarray",timeout=30))
def chunk(label,base,m,idx):
    rel=base+f"{L}/"+"/".join(map(str,idx))
    try: raw=urllib.request.urlopen(B+rel,timeout=60).read()
    except urllib.error.HTTPError as e:
        if e.code in (403,404): LOG.append({"input":label,"key":rel,"present":False}); return None
        raise
    LOG.append({"input":label,"key":rel,"present":True,"stored_bytes":len(raw)})
    c=m['compressor']
    if c is not None: raw=numcodecs.get_codec(c).decode(raw)
    return np.frombuffer(bytes(raw),dtype=np.uint8).reshape(m['chunks'])
def region(label,base,z0,z1,y0,y1,x0,x1):
    m=meta(base); ch=m['chunks']; out=np.zeros((z1-z0,y1-y0,x1-x0),np.uint8)
    for iz in range(z0//ch[0],(z1-1)//ch[0]+1):
      for iy in range(y0//ch[1],(y1-1)//ch[1]+1):
        for ix in range(x0//ch[2],(x1-1)//ch[2]+1):
            c=chunk(label,base,m,(iz,iy,ix))
            if c is None: continue
            zz=slice(max(z0,iz*ch[0]),min(z1,(iz+1)*ch[0])); yy=slice(max(y0,iy*ch[1]),min(y1,(iy+1)*ch[1])); xx=slice(max(x0,ix*ch[2]),min(x1,(ix+1)*ch[2]))
            out[zz.start-z0:zz.stop-z0, yy.start-y0:yy.stop-y0, xx.start-x0:xx.stop-x0]=c[zz.start-iz*ch[0]:zz.stop-iz*ch[0], yy.start-iy*ch[1]:yy.stop-iy*ch[1], xx.start-ix*ch[2]:xx.stop-ix*ch[2]]
    return out
Z=656
ct=region("ct_volume",V,Z,Z+1,0,525,0,525)[0]
pr=region("m7_prediction",P,Z,Z+1,0,525,0,525)[0]
pos=pr>0; out_scan=pos&(ct==0)
bz,by,bx=656,340,208
z0,z1,y0,y1,x0,x1=bz-16,bz+16,by-16,by+16,bx-16,bx+16
cb=region("ct_volume",V,z0,z1,y0,y1,x0,x1); pb=region("m7_prediction",P,z0,z1,y0,y1,x0,x1)
posb=pb>0; outb=posb&(cb==0)
def gray(a):
    nz=a[a>0]
    lo,hi=(np.percentile(nz,1),np.percentile(nz,99)) if nz.size else (0,1)
    return np.clip((a.astype(float)-lo)/(hi-lo+1e-9),0,1)
g=gray(ct); rgb=np.stack([g,g,g],-1)
def save(arr,name,scale=2):
    im=Image.fromarray(arr); im=im.resize((im.width*scale,im.height*scale),Image.NEAREST); im.save(name)
save((rgb*255).astype(np.uint8),"fig1_ct_slice.png")
o=rgb.copy(); o[pos&(ct>0)]=[1,0.15,0.15]; o[out_scan]=[1,0.9,0.1]
save((o*255).astype(np.uint8),"fig2_ct_with_surface_prediction.png")
o3=rgb*0.6; o3[out_scan]=[1,0.1,0.8]
save((o3*255).astype(np.uint8),"fig3_prediction_outside_scan.png")
ist=datetime.timezone(datetime.timedelta(hours=5,minutes=30))
now=datetime.datetime.now(ist)
def sha(p): return hashlib.sha256(open(p,"rb").read()).hexdigest()
log={
 "run_id":"fig-"+now.strftime("%Y%m%dT%H%M%S")+"IST",
 "stamp_ist":now.strftime("%Y-%m-%d %H:%M:%S IST"),
 "code":{"file":"make_figures.py","sha256":sha(__file__)},
 "versions":{"python":platform.python_version(),"numpy":np.__version__,"pillow":PIL.__version__,"numcodecs":numcodecs.__version__},
 "bucket":"vesuvius-challenge-open-data (anonymous HTTPS, public)",
 "inputs":{"ct_volume_zarr":V,"m7_prediction_zarr":P,"pyramid_level":L,
           "slice":{"z":Z,"y":"0..524","x":"0..524"},
           "box":{"z":[z0,z1],"y":[y0,y1],"x":[x0,x1],"note":"32x32x32 at level 4 around level-0 X 3328, Y 5433, Z 10496"}},
 "chunk_requests":LOG,
 "chunk_request_count":len(LOG),"chunks_present":sum(1 for c in LOG if c["present"]),"chunks_absent":sum(1 for c in LOG if not c["present"]),
 "counts":{"slice_positives":int(pos.sum()),"slice_positives_where_ct_zero":int(out_scan.sum()),
           "slice_pct_positives_where_ct_zero":round(100*out_scan.sum()/max(1,pos.sum()),2),
           "box_positives":int(posb.sum()),"box_positives_where_ct_zero":int(outb.sum()),
           "box_pct_positives_where_ct_zero":round(100*outb.sum()/max(1,posb.sum()),2),
           "box_ct_nonzero_fraction":round(float((cb>0).mean()),4),
           "prediction_values":[int(v) for v in np.unique(pr)]},
 "notes":["absent chunks are read as the zarr fill value 0","level 4 is a coarse view; the prediction pyramid uses nearest-neighbour downsampling"],
 "outputs":{n:sha(n) for n in ("fig1_ct_slice.png","fig2_ct_with_surface_prediction.png","fig3_prediction_outside_scan.png")}}
json.dump(log,open("run_log.json","w"),indent=1)
print(json.dumps(log["counts"]),log["run_id"],log["chunk_request_count"],log["code"]["sha256"])
