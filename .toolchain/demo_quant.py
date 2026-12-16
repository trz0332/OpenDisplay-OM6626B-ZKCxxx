from PIL import Image, ImageDraw, ImageFilter
import math, pathlib

W,H=122,250
# colorful test photo: gradient sky, sun, hills, text
img=Image.new('RGB',(W,H))
d=ImageDraw.Draw(img)
for y in range(H):
    t=y/H
    d.line([(0,y),(W,y)], fill=(int(120+100*t), int(180-80*t), int(255-120*t)))
d.ellipse([(20,20),(60,60)], fill=(255,220,80))
d.polygon([(0,H),(0,150),(40,110),(80,160),(122,120),(122,H)], fill=(60,140,70))
d.rectangle([(10,200),(112,235)], fill=(255,255,255))
d.text((16,208),'OD 122x250',fill=(0,0,0))

PAL=[(0,0,0),(255,255,255),(255,255,0),(200,0,0)]
def near(r,g,b):
    best=0;bd=1e18
    for i,(pr,pg,pb) in enumerate(PAL):
        dd=(r-pr)**2+(g-pg)**2+(b-pb)**2
        if dd<bd: bd=dd;best=i
    return best

def quantize(src, dither):
    px=src.load(); out=Image.new('RGB',(W,H)); op=out.load()
    err=[[0,0,0] for _ in range(W*H)]
    for y in range(H):
        for x in range(W):
            i=y*W+x; r,g,b=px[x,y]
            if dither and x+1<W: r+=err[i+1][0]*0; pass
            if dither:
                r=min(255,max(0,r+err[i][0])); g=min(255,max(0,g+err[i][1])); b=min(255,max(0,b+err[i][2]))
            k=near(r,g,b); op[x,y]=PAL[k]
            if dither:
                er=r-PAL[k][0]; eg=g-PAL[k][1]; eb=b-PAL[k][2]
                def push(xx,yy,f):
                    if 0<=xx<W and 0<=yy<H:
                        j=yy*W+xx; err[j][0]+=er*f; err[j][1]+=eg*f; err[j][2]+=eb*f
                push(x+1,y,7/16); push(x-1,y+1,3/16); push(x,y+1,5/16); push(x+1,y+1,1/16)
    return out

plain=quantize(img,False); fs=quantize(img,True)
canvas=Image.new('RGB',(W*3+20,H),(255,255,255))
canvas.paste(img,(0,0)); canvas.paste(plain,(W+10,0)); canvas.paste(fs,(W*2+20,0))
canvas.save(r'D:/Seafile/OM6626B/toolbox/demo_quantize.png')
print('saved', canvas.size)
